# -*- coding: utf-8 -*-
"""組み立てた層と PSD の行き来。お絵かきソフトで部品を直して、そのまま戻せるようにする。

  python ldpsd.py export ../chars/名前 [出力.psd]    out/layers を、描く順に重ねた PSD にする(標準: chars/名前/out/名前.psd)
  python ldpsd.py import ../chars/名前 直した.psd     直した層だけを chars/名前/手直し/ に置く。次の組み立てから、毎回その層に差し替わる
  python ldpsd.py clear  ../chars/名前 [層の名前…]    手直しを外す(消さずに 手直し/_使わない/ へ移す)

層の名前(hair_front_1 など)で戻す先を決めるので、ソフトの中で名前を変えない。新しく足した層は使わず、名前を知らせる。
もとにした考え: still2rig-psd (MIT、Copyright (c) 2026 Yuki Shindo)。名前の変わらない層を、全部そろえた PSD で渡す所。書き出しと読み戻しは作り直した。
"""
import json, os, re, struct, sys, time
import numpy as np
from PIL import Image

GROUP = '見本'                                              # この文字で始まる層は、読み戻さない
P = os.path.join


def packbits(row):
    """PackBits で1行を縮める"""
    n = len(row)
    if n == 0: return b''
    cut = np.flatnonzero(row[1:] != row[:-1]) + 1; s = np.r_[0, cut]; e = np.r_[cut, n]; out = bytearray(); raw = row.tobytes(); lit = 0
    def flush(a, b):
        while a < b: k = min(128, b - a); out.append(k - 1); out.extend(raw[a:a + k]); a += k
    for a, b in zip(s.tolist(), e.tolist()):
        if b - a < 3: continue
        flush(lit, a); lit = b
        while b - a > 1: k = min(128, b - a); out.append(257 - k); out.append(raw[a]); a += k
        flush(a, b)
    flush(lit, n); return bytes(out)


def channel(a):
    rows = [packbits(r) for r in a]; return struct.pack('>H', 1) + struct.pack(f'>{len(rows)}H', *map(len, rows)) + b''.join(rows)


def write_psd(path, size, layers, flat):
    """layers: 下から順に [(名前, RGBA uint8(キャンバスの大きさ), 見せるか)]。flat: 重ねた絵(RGBA uint8)"""
    W, H = size; rec, body = b'', b''
    for name, im, show in layers:
        ys, xs = np.nonzero(im[..., 3]); t, l, b, r = (int(ys.min()), int(xs.min()), int(ys.max()) + 1, int(xs.max()) + 1) if len(ys) else (0, 0, 0, 0); c = im[t:b, l:r]
        ch = [(i, channel(c[..., k]) if len(ys) else struct.pack('>H', 0)) for i, k in ((-1, 3), (0, 0), (1, 1), (2, 2))]; u = name.encode('utf-16-be'); asc = name.encode('ascii', 'replace')[:31]
        luni = struct.pack('>I', len(u) // 2) + u; luni += b'\0' * (-len(luni) % 4); pas = bytes([len(asc)]) + asc; pas += b'\0' * (-len(pas) % 4)
        ex = struct.pack('>II', 0, 0) + pas + b'8BIMluni' + struct.pack('>I', len(luni)) + luni
        rec += struct.pack('>iiiiH', t, l, b, r, 4) + b''.join(struct.pack('>hI', i, len(d)) for i, d in ch) + b'8BIMnorm' + bytes([255, 0, 0 if show else 2, 0]) + struct.pack('>I', len(ex)) + ex; body += b''.join(d for _, d in ch)
    info = struct.pack('>h', len(layers)) + rec + body; info += b'\0' * (len(info) % 2)
    f = [[packbits(r) for r in flat[..., k]] for k in range(3)]                                        # 重ねた絵は、白の上に置いた RGB
    with open(path, 'wb') as fp:
        fp.write(b'8BPS' + struct.pack('>H6xHIIHH', 1, 3, H, W, 8, 3) + struct.pack('>II', 0, 0) + struct.pack('>I', len(info) + 8) + struct.pack('>I', len(info)) + info + struct.pack('>I', 0))
        fp.write(struct.pack('>H', 1) + b''.join(struct.pack(f'>{H}H', *map(len, c)) for c in f) + b''.join(b''.join(c) for c in f))


def rgba(path): return np.array(Image.open(path).convert('RGBA'))

def stack(cdir):
    """組み立てた層を、描く順(下から)に [(名前, 見せるか)]"""
    lay = P(cdir, 'out', 'layers'); js = P(cdir, 'out', 'unity', 'Layout', 'rough_layout.json')
    if not os.path.isdir(lay) or not os.path.exists(js): raise SystemExit('先に組み立ててください(ld.py build)')
    at = {i['name']: (i['order'], i['active']) for i in json.load(open(js, encoding='utf-8'))['items']}; names = [f[:-4] for f in sorted(os.listdir(lay)) if f.endswith('.png')]
    mouth = next((n for n in ('mouth_closed', 'mouth_flat') if n in names), None); known = sorted((n for n in names if n in at), key=lambda n: at[n][0]); mo = max([at[n][0] for n in known if n.startswith('mouth_')] or [140])
    key = lambda n: (at[n][0] if n in at else mo if n.startswith('mouth_') else 0, n); return [(n, n == mouth if n.startswith('mouth_') else at.get(n, (0, not n.startswith('shadow_')))[1]) for n in sorted(names, key=key)]

def over(a, b):
    """a の上に b(どちらも 0〜1)"""
    ba = b[..., 3:]; o = ba + a[..., 3:] * (1 - ba); return np.dstack([np.where(o > 0, (b[..., :3] * ba + a[..., :3] * a[..., 3:] * (1 - ba)) / np.maximum(o, 1e-6), 0), o])

def export(cdir, path=None):
    cdir = os.path.abspath(cdir); path = path or P(cdir, 'out', os.path.basename(cdir) + '.psd'); S = stack(cdir); layers = [(n, rgba(P(cdir, 'out', 'layers', n + '.png')), v) for n, v in S]; H, W = layers[0][1].shape[:2]
    ref = P(cdir, 'source', '立ち絵.png'); comp = np.zeros((H, W, 4), np.float32)
    for _, im, v in layers:
        if v: comp = over(comp, im.astype(np.float32) / 255)
    flat = (np.clip(comp[..., :3] * comp[..., 3:] + 1 - comp[..., 3:], 0, 1) * 255).round().astype(np.uint8)
    if os.path.exists(ref): layers.append((GROUP + '_立ち絵', rgba(ref), False))
    write_psd(path, (W, H), layers, flat); return path, len(S)


def read_layers(psd):
    """{名前: RGBA}。隠した層(見せない設定)も読む"""
    import seethrough; size, L_ = seethrough.read_psd(psd); return size, L_

def load_edits(cdir):
    """手直しの層 {名前: RGBA(0〜1)}。組み立てから呼ぶ"""
    d = P(cdir, '手直し')
    return {f[:-4]: rgba(P(d, f)).astype(np.float32) / 255 for f in sorted(os.listdir(d)) if f.endswith('.png')} if os.path.isdir(d) else {}

def imp(cdir, psd):
    """直した層だけを 手直し/ へ。戻り値: {直した層: 変わった画素}, 使わなかった名前, PSD に無い名前"""
    cdir = os.path.abspath(cdir); S = [n for n, _ in stack(cdir)]; size, L_ = read_layers(psd); base = rgba(P(cdir, 'out', 'layers', S[0] + '.png')); H, W = base.shape[:2]
    if size != (W, H): raise SystemExit(f'PSD の大きさが違います({size[0]}x{size[1]}、元は {W}x{H})。画像の大きさを変えずに保存してください')
    got, odd, d = {}, [], P(cdir, '手直し'); seen = set()
    for name, im in L_:
        if name.startswith(GROUP): continue
        if name not in S or name in seen: odd.append(name); continue
        seen.add(name); old = rgba(P(cdir, 'out', 'layers', name + '.png')); a, b = (x.astype(np.float32) for x in (old, im)); diff = (np.abs(a[..., 3] - b[..., 3]) > 2) | ((np.abs(a[..., :3] - b[..., :3]).max(-1) * b[..., 3] / 255) > 2)
        if diff.any(): os.makedirs(d, exist_ok=True); keep(d, name); Image.fromarray(im).save(P(d, name + '.png')); got[name] = int(diff.sum())
    return got, odd, [n for n in S if n not in seen]

def keep(d, name):
    """前の手直しを、消さずによける"""
    f = P(d, name + '.png')
    if os.path.exists(f): o = P(d, '_使わない'); os.makedirs(o, exist_ok=True); os.replace(f, P(o, f'{time.strftime("%m%d_%H%M%S")}_{name}.png'))

def clear(cdir, names=()):
    d = P(cdir, '手直し'); had = list(load_edits(cdir)); todo = [n for n in had if not names or n in names]
    for n in todo: keep(d, n)
    return todo


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'export': p, n = export(a[1], a[2] if len(a) > 2 else None); print(f'{n} 層を書き出しました: {p}')
    elif len(a) == 3 and a[0] == 'import':
        got, odd, lost = imp(a[1], a[2]); print('手直しに入れた層:', '、'.join(f'{k}({v}画素)' for k, v in got.items()) or 'なし(組み立てた層と同じでした)')
        if odd: print('使わなかった層(名前が組み立てに無い・重なっている):', '、'.join(odd))
        if lost: print('PSD に無かった層(今のまま使います):', '、'.join(lost))
        if got: print('もう一度組み立てると反映されます: python ld.py build', a[1])
    elif len(a) >= 2 and a[0] == 'clear': print('外した手直し:', '、'.join(clear(a[1], a[2:])) or 'なし')
    else: print(__doc__)
