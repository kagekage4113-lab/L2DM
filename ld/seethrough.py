# -*- coding: utf-8 -*-
"""See-through(絵1枚を自動で層に分け、隠れた所も描き足す公開の道具)の結果 PSD を、LD の素材として受け取る。

使い方(ld/ の中で):
  python seethrough.py ../chars/名前 結果.psd 立ち絵.png     新しいキャラ。gemini/ に R01〜R09 と A・S の絵を作り、spec.json を書く
  python ld.py build ../chars/名前                           いつもの「作る」
See-through: https://github.com/shitagaki-lab/see-through (コード Apache-2.0。重みの条件は Hugging Face のモデルのページ)。ここには、そのコードも重みも入っていない。

層の名前だけで、どの部品に使うかを決める(キャラの名前では分けない)。結果の PSD は立ち絵を正方形に広げて縮めた物なので、立ち絵の大きさと位置へ戻してから置く。
足りない物(See-through は描かない): 口の5つの形(R10)。Gemini に顔シート(F01)か R10 を頼む。無ければ、閉じた口だけで組み立つ。
"""
import json
import os
import shutil
import struct
import sys
import zlib

import cv2
import numpy as np

# 層の名前(See-through の V3 の札) → LD の部品。同じ部品に来た層は、PSD の下から順に重ねる
ROLE = {'back hair': 'R04', 'front hair': 'R05', 'face': 'R03', 'nose': 'R03', 'ears': 'R03', 'neck': 'R02', 'irides': 'R07', 'eyelash': 'R08', 'eyebrow': 'R09',
        'topwear': 'R01', 'handwear': 'R01', 'legwear': 'R01', 'footwear': 'R01'}
SKIP = ('eyewhite', 'mouth', 'eye_close', 'mouth_close', 'mouth_open', 'eyes')      # 白目・閉じた口は LD が作る
ACC = {'headwear': ('hat', '頭の飾り', False), 'earwear': ('earring', '耳の飾り', False), 'eyewear': ('glasses', 'めがね', False), 'tail': ('tails', 'しっぽ', False), 'wings': ('wings', '羽', False), 'objects': ('object', '持ち物', False)}
SWAY = {'bottomwear': ('skirt', 'スカート'), 'neckwear': ('tie', '胸元の飾り')}
ALIAS = {'hairf': 'front hair', 'hairb': 'back hair', 'eyebg': 'eyewhite', 'hair_front': 'front hair', 'hair_back': 'back hair'}


def read_psd(path):
    """PSD の層を下から順に [(名前, RGBA の uint8(キャンバスの大きさ))]。8bit・RGB の普通の層だけ(See-through の出力の形)"""
    b = open(path, 'rb').read(); u = lambda f, o: struct.unpack_from('>' + f, b, o)
    if b[:4] != b'8BPS' or u('H', 4)[0] != 1:
        raise ValueError('PSD ではないか、大きすぎる形(PSB)です')
    H, W, depth, mode = u('IIHH', 14)
    if depth != 8 or mode != 3:
        raise ValueError('8bit の RGB の PSD だけ読めます')
    o = 26; o += 4 + u('I', o)[0]; o += 4 + u('I', o)[0]; o += 4; n = u('I', o)[0]; o += 4
    if not n:
        return (W, H), []
    cnt = abs(u('h', o)[0]); o += 2; recs = []
    for _ in range(cnt):
        t, l, bt, r, nc = u('iiiiH', o); o += 18; ch = [u('hI', o + 6 * i) for i in range(nc)]; o += 6 * nc + 8; op, _, fl, _ = b[o:o + 4]; o += 4; ex = u('I', o)[0]; o += 4; end = o + ex
        p = o; p += 4 + u('I', p)[0]; p += 4 + u('I', p)[0]; k = b[p]; name = b[p + 1:p + 1 + k].decode('utf-8', 'replace'); p += (k + 4) // 4 * 4; kind = 0
        while p + 12 <= end:
            key, sz = b[p + 4:p + 8], u('I', p + 8)[0]; q = p + 12
            if key == b'luni':
                m = u('I', q)[0]; name = b[q + 4:q + 4 + 2 * m].decode('utf-16-be').rstrip('\0')
            elif key in (b'lsct', b'lsdk'):
                kind = u('I', q)[0]
            p = q + sz + (sz & 1)
        recs.append((name, t, l, bt, r, ch, op, not fl & 2, kind)); o = end
    out = []
    for name, t, l, bt, r, ch, op, vis, kind in recs:
        h, w = bt - t, r - l; px = np.zeros((max(h, 0), max(w, 0), 4), np.uint8); px[..., 3] = 255
        for cid, size in ch:
            d = b[o:o + size]; o += size
            if h <= 0 or w <= 0 or cid not in (0, 1, 2, -1) or len(d) < 2:
                continue
            c = struct.unpack('>H', d[:2])[0]; d = d[2:]
            if c == 0:
                a = np.frombuffer(d, np.uint8, h * w)
            elif c == 1:
                ln = struct.unpack(f'>{h}H', d[:2 * h]); p = 2 * h; row = []
                for s in ln:
                    row.append(unpack(d[p:p + s], w)); p += s
                a = np.frombuffer(b''.join(row), np.uint8)
            else:
                a = np.frombuffer(zlib.decompress(d), np.uint8)
                if c == 3:
                    a = np.cumsum(a.reshape(h, w), 1, dtype=np.uint8)
            px[..., 3 if cid == -1 else cid] = a.reshape(h, w)
        if kind or h <= 0 or w <= 0:
            continue
        im = np.zeros((H, W, 4), np.uint8); y0, x0, y1, x1 = max(t, 0), max(l, 0), min(bt, H), min(r, W)
        if y0 < y1 and x0 < x1:
            im[y0:y1, x0:x1] = px[y0 - t:y1 - t, x0 - l:x1 - l]; im[..., 3] = (im[..., 3].astype(np.uint16) * op // 255).astype(np.uint8)
        out.append((name, im))
    return (W, H), out


def unpack(s, w):
    """PackBits"""
    r = bytearray(); i = 0
    while i < len(s) and len(r) < w:
        k = s[i]; i += 1
        if k < 128:
            r += s[i:i + k + 1]; i += k + 1
        elif k > 128:
            r += s[i:i + 1] * (257 - k); i += 1
    return bytes(r[:w].ljust(w, b'\0'))


def tag(name):
    n = name.strip().lower().replace('_', ' ') if name.strip().lower() not in ALIAS and name.strip().lower() not in SKIP else name.strip().lower()
    for e in ('-l', '-r', ' l', ' r', '.l', '.r'):
        if n.endswith(e):
            n = n[:-2]
    return ALIAS.get(n, n)


def over(a, b):
    ba = b[..., 3:].astype(np.float32) / 255; aa = a[..., 3:].astype(np.float32) / 255; o = ba + aa * (1 - ba)
    return np.dstack([np.where(o > 0, (b[..., :3] * ba + a[..., :3] * aa * (1 - ba)) / np.maximum(o, 1e-6), 0), o * 255]).round().astype(np.uint8)


def back_to(im, W, H):
    """正方形に広げて縮めた物を、立ち絵の大きさと位置へ戻す"""
    S = max(W, H); pm = im.astype(np.float32); pm[..., :3] *= pm[..., 3:] / 255
    pm = cv2.resize(pm, (S, S), interpolation=cv2.INTER_AREA if S < im.shape[0] else cv2.INTER_LINEAR); x, y = (S - W) // 2, (S - H) // 2; pm = pm[y:y + H, x:x + W]
    return np.dstack([np.clip(pm[..., :3] / np.maximum(pm[..., 3:] / 255, 1e-4), 0, 255), pm[..., 3]]).round().astype(np.uint8)


def match(comp, ref):
    """重ねた絵と立ち絵の、近い画素の割合(色の差 32 未満)"""
    a, b = (x.astype(np.float32) for x in (comp, ref)); k = (a[..., 3] > 128) | (b[..., 3] > 128)
    d = np.maximum(np.abs(a[..., :3] * a[..., 3:] - b[..., :3] * b[..., 3:]).max(-1) / 255, np.abs(a[..., 3] - b[..., 3])); return float((d[k] < 32).mean())


def convert(cdir, psd, src=None):
    from PIL import Image
    os.makedirs(os.path.join(cdir, 'source'), exist_ok=True); g = os.path.join(cdir, 'gemini'); os.makedirs(g, exist_ok=True); ref_p = os.path.join(cdir, 'source', '立ち絵.png')
    if src:
        shutil.copy(src, ref_p)
    ref = np.array(Image.open(ref_p).convert('RGBA')); H, W = ref.shape[:2]; size, layers = read_psd(psd)
    if not layers:
        raise SystemExit('PSD に層がありません')
    if size[0] != size[1]:
        raise SystemExit(f'See-through の結果は正方形のはずですが、{size[0]}x{size[1]} でした。手で切り抜いた PSD は使えません')
    made, unknown, comp = {}, [], np.zeros((H, W, 4), np.uint8); acc, sway = [], []
    for name, im in layers:
        t = tag(name); im = back_to(im, W, H)
        if t not in ('eye_close', 'mouth_close', 'eye close', 'mouth close'):
            comp = over(comp, im)
        if t in SKIP or not (im[..., 3] > 100).any():
            continue
        if t in ROLE:
            r = ROLE[t]
        elif t in ACC:
            r = 'A' + str(list(ACC).index(t) + 1); acc.append((r, t)) if (r, t) not in acc else None
        elif t in SWAY:
            r = 'S' + str(list(SWAY).index(t) + 1); sway.append((r, t)) if (r, t) not in sway else None
        else:
            unknown.append(name); continue
        made[r] = over(made[r], im) if r in made else im
    if 'R03' not in made or 'R08' not in made:
        raise SystemExit('顔(face)か、まつ毛(eyelash)の層がありません。See-through の結果の PSD か確かめてください')
    for r, im in made.items():
        for f in os.listdir(g):                                      # 前に取り込んだ物だけ置き換える(Gemini の絵は消さない)
            if f == f'{r}_seethrough.png':
                os.remove(os.path.join(g, f))
        if r in ('R07', 'R08', 'R09'):                               # 目と眉は細い線を読むので、いつもの緑の背景で渡す
            a = im[..., 3:].astype(np.float32) / 255; im = np.dstack([im[..., :3] * a + np.array([0, 255, 0.]) * (1 - a)]).round().astype(np.uint8)
        Image.fromarray(im).save(os.path.join(g, f'{r}_seethrough.png'))
    sp = os.path.join(cdir, 'spec.json')
    if not os.path.exists(sp):
        vis = ref[ref[..., 3] > 200][:, :3].astype(int); green = float((vis[:, 1] - np.maximum(vis[:, 0], vis[:, 2]) > 25).mean()) if len(vis) else 0
        spec = dict(name=os.path.basename(os.path.abspath(cdir)), display=os.path.basename(os.path.abspath(cdir)), source='see-through', face_sheet=True, side_hair=False, human_ears=True, mouth_scale=1.0, green_in_character=green > .01,
                    accessories=[dict(id=r, part=ACC[t][0], label=ACC[t][1], pair=ACC[t][2], desc='See-through が分けた層。') for r, t in acc], sway=[dict(id=r, part=SWAY[t][0], label=SWAY[t][1], desc='See-through が分けた層。') for r, t in sway])
        json.dump(spec, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    m = match(comp, ref); print(f'取り込んだ部品: {" ".join(sorted(made))}' + (f'  使わなかった層: {"、".join(unknown)}' if unknown else ''))
    print(f'層を全部重ねた絵と立ち絵の一致: {m * 100:.1f}%' + ('' if m > .8 else '  ← 低いです。別の立ち絵の結果ではないか確かめてください'))
    if not [f for f in os.listdir(g) if f.upper().startswith(('R10', 'F01'))]:
        print('口の形(あ・い・う・え・お)は See-through では作れません。Gemini に R10 を1枚頼むと、口パクが付きます。')
    return m


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    convert(*sys.argv[1:4])
