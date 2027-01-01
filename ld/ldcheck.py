# -*- coding: utf-8 -*-
"""届いた画像を、組み立ての前に自動で点検する。だめな画像に気づくのが早いほど、頼み直しが少なくて済む。

  python ldcheck.py ../chars/名前            登録してある画像を全部
  python ldcheck.py ../chars/名前 C1 M01     番号を選んで
  python ldcheck.py ../chars/名前 C1=別の画像.png   登録する前の画像を試す

判定は OK / 注意(使えるが、仕上がりに影響しそう) / 頼み直し。数だけで決め、キャラの名前や種類は見ない。
もとにした考え: still2rig-psd (MIT、Copyright (c) 2026 Yuki Shindo)。受け取った絵を、ずれ・欠け・余りの数で確かめてから使う所。測り方は LD の物。
"""
import json, os, sys
import numpy as np, cv2
from PIL import Image
import ldlib as L, ldmap

OK, NOTE, REDO = 'OK', '注意', '頼み直し'
LIMIT = dict(縦横の比=.03, 背景の汚れ=.02, 線のずれ=(2.5, 4.5), 倍率=.06, 移動=24, 頭の残り=.10, 消し残り=(.35, .6), 後ろ髪の穴=(.04, .15))
P = os.path.join


def frame(im):
    """外側 2% の枠のうち、緑でも透明でもない割合"""
    a = np.array(im.convert('RGBA')).astype(np.int16); h, w = a.shape[:2]; t = max(2, round(.012 * min(h, w))); e = np.ones((h, w), bool); e[t:-t, t:-t] = False
    r, g, b, al = (a[..., i][e] for i in range(4)); return e, float(((al > 30) & ~((g > r + 50) & (g > b + 50))).mean())

def pieces(path):
    """緑でない所のまとまり [(x0,y0,x1,y1,画素)]。2% より小さい切れ端は数えない"""
    im = Image.open(path); w = min(im.width, 900); im = im.convert('RGBA').resize((w, round(im.height * w / im.width)), Image.BILINEAR); a = np.array(im).astype(np.int16)
    m = ((a[..., 3] > 100) & ~((a[..., 1] > a[..., 0] + 40) & (a[..., 1] > a[..., 2] + 40))).astype(np.uint8); m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)); return m

def bands(v, gap):
    """1列の有る・無しを、gap 以上の空きで区切る"""
    i = np.flatnonzero(v)
    if not len(i): return []
    c = np.flatnonzero(np.diff(i) > gap); return list(zip(np.r_[i[0], i[c + 1]].tolist(), (np.r_[i[c], i[-1]] + 1).tolist()))

def similar(ref, k, r, say, hidden=False):
    """立ち絵との位置合わせ。hidden: 隠れていた所が多い絵(後ろ髪)は、内側の線が立ち絵に無いので、大きく外れた時だけ知らせる"""
    f = L.fit_similarity(ref, k)
    if f is None: say(REDO, '形を読み取れません(ほとんど緑か、全部塗られています)'); return
    d0, d1, s, dx, dy = f[:5]; u = ref.W / 864; r['線のずれpx'] = round(d0 / u, 2); r['合わせた後px'] = round(d1 / u, 2); r['倍率'] = round(float(s), 3); r['移動'] = [int(dx), int(dy)]
    lo, hi = LIMIT['線のずれ']
    if d1 / u > hi: say(REDO, f'形が立ち絵と合いません(合わせても線が {d1 / u:.1f}px ずれる)。描き直されています')
    elif hidden: pass
    elif d0 > 1.5 * d1 and (abs(s - 1) > LIMIT['倍率'] or max(abs(dx), abs(dy)) > LIMIT['移動'] * u): say(REDO, f'位置か大きさが立ち絵と違います(倍率 {s:.2f}、移動 {int(dx)},{int(dy)}px)')
    elif d1 / u > lo: say(NOTE, f'線が平均 {d1 / u:.1f}px ずれています')

def leftover(ref, k, m, ly=.0):
    """m(ほかの部品の場所)の中で、立ち絵と同じ絵がそのまま残っている割合"""
    m = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if m.sum() < 400: return 0.
    amp = np.abs(ref.rgb - cv2.blur(ref.rgb, (9, 9))).max(-1); q = m & (amp > .05)      # 線や影のある所だけで比べる(無地は、描き足した服と偶然同じ色になる)
    return float(((k[..., 3] > .9) & (np.abs(k[..., :3] - ref.rgb).max(-1) < .5 * amp))[q].mean()) if q.sum() > 60 else 0.

def check(cdir, rid, path, ref, spec, maps=None):
    """1枚を点検。戻り値: dict(番号, 判定, 理由=[...], 値={...})"""
    r, why, lv = {}, [], [OK]
    def say(level, text): why.append(text); lv.append(level)
    done = lambda: dict(番号=rid, 画像=os.path.basename(path), 判定=max(lv, key=(OK, NOTE, REDO).index), 理由=why, 値=r)
    try: im = Image.open(path); im.load()
    except Exception: say(REDO, '画像として開けません'); return done()
    r['大きさ'] = [im.width, im.height]; wide = rid in ('H01', 'F01') or rid == 'C2' and spec.get('five_images'); W, H = ref.W, ref.H
    if not wide:
        a = im.width / im.height / (W / H) - 1; r['縦横の比の差'] = round(a, 3)
        if abs(a) > LIMIT['縦横の比'] and rid != 'M01': say(REDO if abs(a) > .1 else NOTE, f'縦横の比が立ち絵と違います({im.width}x{im.height})')
    elif rid in ('H01', 'F01') and im.width <= im.height: say(NOTE, '横長の画像になっていません')
    if min(im.size) < .6 * min(W, H): say(NOTE, '画像が小さく、線がぼけます')
    if rid == 'M01':
        pr, log = [], {}
        try: l, ids = ldmap.read(path, ref, spec, pr, log); r.update(log['色分けの図'])
        except SystemExit as e: say(REDO, str(e).replace('M01: ', '')); return done()
        for p in pr: say(NOTE if '頼み直すと良くなります' in p else REDO, p.replace('M01: ', ''))
        if maps is not None: maps['M01'] = (l, ids)
        return done()
    e, dirty = frame(im); r['背景の汚れ'] = round(dirty, 3)
    if rid in ('H01', 'F01') and dirty > LIMIT['背景の汚れ']: say(NOTE, '背景が緑一色ではありません(端に別の色があります)')
    if rid in ('C1', 'R04'):
        k = L.key(path, W, H, strong_despill=not spec.get('green_in_character', False)); on = k[..., 3] > .5; r['残した広さ'] = round(float((on & ref.opaque).sum() / ref.opaque.sum()), 3)
        if (on & ~cv2.dilate(ref.opaque.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)).sum() > .25 * max(1, on.sum()): say(REDO, '立ち絵の外まで塗られています。背景が緑になっていないか、形が違います')
        similar(ref, k, r, say, rid == 'R04')
    if rid == 'C1' and on.any():
        ys = np.nonzero(ref.opaque.any(1))[0]; h = ys[-1] - ys[0]; top = np.nonzero(on.sum(1) > .03 * W)[0]; t = (top[0] - ys[0]) / h if len(top) else 1; r['上の端の高さ'] = round(float(t), 3)
        if t < LIMIT['頭の残り']: say(NOTE, '頭の高さまで何かが残っています(髪・顔・飾りの消し残り)')
        for n, lab, m in others(cdir, ref, spec, maps):
            v = leftover(ref, k, m); r.setdefault('消し残り', {})[lab] = round(v, 3); lo, hi = LIMIT['消し残り']
            if v > hi: say(REDO, f'{lab}が体に残っています({v * 100:.0f}%)')
            elif v > lo: say(NOTE, f'{lab}が少し体に残っています({v * 100:.0f}%)')
    if rid == 'R04' and on.any():
        if r['残した広さ'] > .85: say(REDO, '立ち絵がほとんどそのまま残っています。後ろ髪だけになっていません')
        if maps and 'M01' in maps:
            l, ids = maps['M01']; f = l == ids.index('FACE'); y = np.nonzero(f.any(1))[0]
            if len(y): f[y[0] + int(.55 * (y[-1] - y[0])):] = False; v = float((f & ~on).sum() / max(1, f.sum())); r['顔の後ろの抜け'] = round(v, 3); v > .15 and say(REDO if v > .5 else NOTE, f'顔の後ろの髪が {v * 100:.0f}% 抜けています')
            v = leftover(ref, k, l == ids.index('BODY')); r['体の消し残り'] = round(v, 3); v > LIMIT['消し残り'][1] and say(REDO, f'体や服が残っています({v * 100:.0f}%)')
        q = cv2.morphologyEx(on.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)); f = q.copy(); pad = np.pad(f, 1); cv2.floodFill(pad, None, (0, 0), 2); hole = float((pad[1:-1, 1:-1] == 0).sum() / max(1, q.sum())); r['穴'] = round(hole, 3); lo, hi = LIMIT['後ろ髪の穴']
        if hole > lo: say(REDO if hole > hi else NOTE, f'顔の後ろに穴があいています({hole * 100:.0f}%)')
    if rid == 'H01':
        m = pieces(path); n_, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8); big = [j for j in range(1, n_) if st[j, 4] > .012 * st[1:, 4].sum()]; cols = bands(m.sum(0) > 1, .004 * m.shape[1]); need = 4 if spec.get('side_hair', True) else 2
        r['髪の点数'] = len(cols); r['まとまり'] = len(big)
        if len(big) < need: say(REDO, f'髪が {len(big)} 点しか分かれていません({need} 点のはず)。くっついているか、足りません')
        if any(st[j, 0] <= 1 or st[j, 1] <= 1 or st[j, 0] + st[j, 2] >= m.shape[1] - 1 or st[j, 1] + st[j, 3] >= m.shape[0] - 1 for j in big): say(NOTE, '髪が画像の端で切れています')
    if rid == 'F01':
        m = pieces(path); best = None
        for g in (.05, .035, .025, .018, .012):                                                   # 段の空きの広さは絵によって違う
            b = bands(m.sum(1) > 0, g * m.shape[0]); b = [x for x in b if m[x[0]:x[1]].sum() > .01 * m.sum()]
            if len(b) == 3: best = b; break
            if best is None or abs(len(b) - 3) < abs(len(best) - 3): best = b
        if len(best) == 4: best = [best[0], (best[1][0], best[2][1]), best[3]]                      # 眉と二重が別の段になった物も、1つの段として読む
        n = [len([c for c in bands(m[a:b].sum(0) > 0, .018 * m.shape[1]) if m[a:b, c[0]:c[1]].sum() > 12]) for a, b in best]; r['段ごとの点数'] = n
        if len(n) != 3: say(NOTE, f'3段に分かれていません({len(n)} 段に見えます)')
        else:
            if n[0] != 4: say(NOTE, f'上の段(まつ毛・瞳)が {n[0]} 点です(4点のはず)')
            if not 2 <= n[1] <= 4: say(NOTE, f'中の段(眉・二重)が {n[1]} 点です(4点まで)')
            if n[2] != 5: say(NOTE, f'下の段(口)が {n[2]} 点です(5点のはず)')
    return done()

def others(cdir, ref, spec, maps):
    """体に残っていてはいけない部品の場所。色分けの図があればその色の所、無ければ C2 に頼んだ部品の所"""
    if maps and 'M01' in maps:
        l, ids = maps['M01']; C = {c[0]: c[1] for c in ldmap.classes(spec)}; hair = np.isin(l, [i for i, n in enumerate(ids) if n in ('R04', 'R05', 'R06L', 'R06R')]); yield 'HAIR', '髪', hair
        yield 'FACE', '顔と首', l == ids.index('FACE')
        for i, n in enumerate(ids):
            if n[0] in 'AS': yield n, C[n], l == i
        return
    c2 = L.raw_files(P(cdir, 'gemini'), 'C2')
    if spec.get('five_images') or spec.get('separate_sway') or not c2: return
    k = L.key(c2[-1], ref.W, ref.H, strong_despill=not spec.get('green_in_character', False)); same = (np.abs(k[..., :3] - ref.rgb).max(-1) < .1) & (k[..., 3] > .9)
    yield 'C2', '飾り・揺れもの', cv2.morphologyEx(same.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0

def run(cdir, want=None, files=None):
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8')); src = P(cdir, 'source', '立ち絵.png')
    if not os.path.exists(src): return []
    ref = L.Ref(src); files = files or {}; maps, out = {}, []; order = (['M01'] if ldmap.enabled(spec) or 'M01' in files else []) + ['C1', 'R04', 'H01', 'F01']
    for rid in order:
        fs = [files[rid]] if rid in files else L.raw_files(P(cdir, 'gemini'), rid)[-1:]
        if not fs or ldmap.enabled(spec) and rid == 'H01' and rid not in files: continue
        if want and rid not in want:
            if rid == 'M01': maps['M01'] = ldmap.read(fs[0], ref, spec, [], {})
            continue
        out.append(check(cdir, rid, fs[0], ref, spec, maps))
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    files = dict(a.split('=', 1) for a in sys.argv[2:] if '=' in a); want = [a for a in sys.argv[2:] if '=' not in a] + list(files)
    for x in run(sys.argv[1], want or None, files):
        print(f"{x['番号']:4}{x['判定']}  " + ' / '.join(x['理由'])); print('      ', json.dumps(x['値'], ensure_ascii=False))
