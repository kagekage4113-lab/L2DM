"""全キャラを可動域の端まで曲げて、崩れを数える。
   python3 check_all.py <作業フォルダ> <キャラ…>     (キャラは chars の中の名前か「名前:部品のフォルダ:rig のフォルダ」)
   脚: 股の範囲(4点)× 膝 -140〜140 度 × 足首 ±20 度の全部で、裏返り・面積の比・支点のずれ(膝から先が骨と同じ所へ動くか)
   見えてくる所: 組み直しただけで絵が変わる画素、曲げた時の細い穴(幅6px より細く、まわりを絵に囲まれた透明)、内側の衣装の筒・服に隠れるはずの付け根が見える画素
   太さ: 膝の上下の太さの比の最小・最大。首・背骨: 端まで曲げた時の裏返り、首と襟のすき間"""
import itertools
import math
import sys
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import thick
import view as V
from avatar import Avatar, places


def holes(a, thin=6):
    """まわりを絵に囲まれた透明の中で、細い物の画素数"""
    see = (a < .5).astype(np.uint8)
    n, lab = cv2.connectedComponents(see, connectivity=4)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    out = np.zeros_like(see)
    for i in range(1, n):
        if i in edge:
            continue
        m = (lab == i).astype(np.uint8)
        if cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3).max() <= thin / 2:
            out |= m
    return int(out.sum())


def one(args):
    name, work = args
    try:
        return run(name, work)
    except Exception as e:                       # 1体の失敗で全部を止めない
        import traceback
        return places(name)[0], None, traceback.format_exc()[-400:]


def run(name, work):
    A = Avatar(name, work)
    R = dict(flips=0, area=9., tip=0., poses=0)
    for k, (p, q) in A.legs.items():
        l, s = q['limits'], A.out(k)
        hips, knees, feet = np.linspace(*l['hip'], 4), sorted({float(np.clip(v, *l['knee'])) for v in range(-140, 141, 20)}), sorted({l['foot'][0], 0., l['foot'][1]})
        c = p.c
        for h, kn, f in itertools.product(hips, knees, feet):
            r = np.radians([s * h, kn, s * f]); P = c.pose(r); n, m = c.flips(P)
            R['flips'] += n; R['area'] = min(R['area'], m); R['poses'] += 1
            # 膝から先・足首から先の、関節から遠い点が、骨と同じ所へ動いているか
            o, w = c.J[0].copy(), 0.
            for j in range(3):
                w += r[j]
                d = c.J[j + 1] - c.J[j] if j < 2 else c.F[2]
                far = (c.pieces == j + 1) & ((c.P0 - c.J[j]) @ d / np.hypot(*d) > 3.2 * c.half[j])
                far &= np.abs((c.P0 - c.J[j]) @ [-d[1], d[0]]) / np.hypot(*d) < 1.5 * c.half[j]
                if j < 2:
                    far &= (c.J[j + 1] - c.P0) @ d / np.hypot(*d) > 3.2 * c.half[j + 1]
                if far.any():
                    v = c.P0[far] - c.J[j]; e = np.stack([o[0] + math.cos(w) * v[:, 0] - math.sin(w) * v[:, 1], o[1] + math.sin(w) * v[:, 0] + math.cos(w) * v[:, 1]], 1)
                    R['tip'] = max(R['tip'], float(np.abs(e - P[far]).max()))
                o = o + np.array([math.cos(w) * d[0] - math.sin(w) * d[1], math.sin(w) * d[0] + math.cos(w) * d[1]])
    if A.legs:
        cut = (0, int(min(q['joints'][0][1] for _, q in A.legs.values())), A.ls.W, A.ls.H)      # 股関節から下だけを描く
        R['rest'] = int((np.abs(A.draw(scale=1., crop=cut) - A.draw(scale=1., crop=cut, force=True)).max(2) > 16 / 255).sum())
        s = min(1., 1100 / A.ls.H)
        base = holes(A.draw(scale=s, crop=cut)[..., 3]); worst, at = 0, ''
        full = any(q['limits']['knee'][1] for _, q in A.legs.values())
        lo, hi = min(q['limits']['hip'][0] for _, q in A.legs.values()), max(q['limits']['hip'][1] for _, q in A.legs.values())
        for h in (lo, 0, hi / 2, hi):
            for kn in ((-140, -90, 0, 60, 90, 140) if full else (0,)):
                n = holes(A.draw(A.pose(h, kn), scale=s, crop=cut)[..., 3]) - base
                if n > worst: worst, at = n, f'(股{h:g} 膝{kn:g})'
        R['hole'] = f'{worst}{at}'
        if full:
            t = [thick.ratio(p.c, p.tex[..., 3], q['box'], 1, sg * math.radians(d)) for p, q in A.legs.values() if q['limits']['knee'][1] for d in (30, 60, 90, 120, 140) for sg in (1, -1)]
            R['thick'] = (min(min(r.values()) for r in t), max(max(r.values()) for r in t))
    n = 0
    for x in (-10, -5, 5, 10):
        for p in [v for k, v in A.bent.items() if k != 'neck'] + ([A.cut] if A.cut else []):
            n += p.c.flips(p.c.pose(np.radians([x, x])))[0]
    R['spine'] = n
    if 'neck' in A.bent:
        c = A.bent['neck'].c
        R['neck'] = sum(c.flips(A.neck(np.radians([x, x])))[0] for x in (-15, -7, 7, 15))
        if A.w is not None:
            R['gap'] = []
            for on in (0., 1.):
                A.collar = on
                R['gap'].append([gap(A, d) for d in (0, 30, -30)])
    return A.name, R, {k: q['limits']['hip'] for k, (_, q) in A.legs.items()}


def gap(A, deg):
    """首の縁と襟の間の、首・体・顔のどれも無い画素の数(左右の合計)"""
    k, H = A.J['neck'], A.ls.get('neck')['order']
    cx, hf = k['cx'], k['half']
    box = tuple(int(v) for v in (cx - 3 * hf, min(k['top']) - 2 * hf, cx + 3 * hf, max(k['top']) + 3 * hf))
    n = b = f = None
    for o, name, im in A.layers(nk=(deg / 2, deg / 2), scale=1., crop=box):
        a = im[..., 3]; bone = A.bone.get(name, '')
        if name == 'neck': n = a
        elif o > H and bone == 'Head': f = a if f is None else np.maximum(f, a)
        elif o > H: b = a if b is None else np.maximum(b, a)
    if b is None: return 0
    see = (1 - n) * (1 - b) * (1 - (f if f is not None else 0)) > .5
    c = 0
    for i, s in enumerate((-1, 1)):
        for y in range(int(k['top'][i]) - box[1], int(k['top'][i] + 2 * hf) - box[1]):
            x = np.arange(int(cx) - box[0], int(cx + s * 2.2 * hf) - box[0], s); hit = np.flatnonzero(b[y, x] > .5)
            if len(hit): c += int(see[y, x[:hit[0]]].sum())
    return c


if __name__ == '__main__':
    with ProcessPoolExecutor(4) as ex:
        Z = list(ex.map(one, [(c, sys.argv[1]) for c in sys.argv[2:]]))
    print('| キャラ | 股の範囲(左脚 / 右脚) | 姿勢の数 | 裏返り | 面積の比の最小 | 支点のずれ | 組み直した時に変わる画素 | 曲げた時の細い穴 | 膝の太さの比 | 背骨・首の裏返り | 襟のすき間 前(右へ・左へ30度) | 襟のすき間 後 |')
    print('|' + '---|' * 12)
    for n, r, l in Z:
        if r is None:
            print(f'| {n} | 失敗: {l} |'); continue
        g = r.get('gap')
        hip = lambda k: f"{l[k][0]:g}〜{l[k][1]:g}" if k in l else '動かさない'
        print(f"| {n} | {hip('L')} / {hip('R')} | {r['poses']} | {r['flips']} | {r['area']:.2f} | {r['tip']:.2f}px | {r.get('rest', '-')} | {r.get('hole', '-')} | "
              + ('%.2f〜%.2f' % r['thick'] if 'thick' in r else '膝は絵の外') + f" | {r['spine']}・{r.get('neck', '-')} | " + (f"{g[0][1]}・{g[0][2]} | {g[1][1]}・{g[1][2]}(立ち姿 {g[0][0]}) |" if g else '- | - |'))
