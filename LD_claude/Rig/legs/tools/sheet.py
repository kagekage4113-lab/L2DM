"""確認用の一覧の絵。 python3 sheet.py <作業フォルダ> <出力フォルダ> <キャラ…>
   脚.jpg(立ち・開く・膝)、首と背骨.jpg、襟.jpg(補正の前と後)、膝の太さ.jpg(0〜140度)"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

import view as V
from avatar import Avatar, label


def fit(im, w, h):
    s = min(w / im.shape[1], h / im.shape[0])
    im = np.asarray(Image.fromarray(im).resize((max(1, int(im.shape[1] * s)), max(1, int(im.shape[0] * s))), Image.LANCZOS))
    o = np.full((h, w, 3), (226, 232, 240), np.uint8)
    y, x = (h - im.shape[0]) // 2, (w - im.shape[1]) // 2
    o[y:y + im.shape[0], x:x + im.shape[1]] = im
    return o


def one(a):
    name, work = a
    A, R = Avatar(name, work), {}
    W, H = A.ls.W, A.ls.H
    if A.legs:
        full = any(q['limits']['knee'][1] for _, q in A.legs.values())
        P = [('立ち姿', {}), ('外へ開く', A.pose(45, 0))] + ([('歩幅', {k: (v[0] * (1 if k == 'L' else .3), v[1], v[2]) for k, v in A.pose(20, -35).items()}), ('腰を落とす', A.pose(40, -80, 20)), ('片脚を上げる', {k: v for k, v in A.pose(15, 95).items() if k == 'L'}), ('深く曲げる', A.pose(20, 140))] if full else [('内へ寄せる', A.pose(-15, 0))])
        s = 520 / H
        R['full' if full else 'part'] = np.hstack([label(fit(V.on(A.draw(p, scale=s)), 300 if full else 240, 400), f'{A.name} {t}' if i == 0 else t) for i, (t, p) in enumerate(P)])
    n, w = np.array(A.sk['Neck'].head), A.sk['Chest'].width * .8 + 30
    s = 300 / (2 * w)
    box = tuple(int(v) for v in (n[0] - w, n[1] - w * 1.1, n[0] + w, n[1] + w * .9))
    c, u = np.array(A.sk['Spine'].head), w * 1.5
    box2, s2 = tuple(int(v) for v in (c[0] - u, c[1] - u * 1.2, c[0] + u, c[1] + u * .8)), 300 / (2 * u)
    R['neck'] = np.hstack([label(fit(V.on(A.draw(nk=(d, d), scale=s, crop=box)), 220, 220), t) for d, t in ((0, A.name), (15, '首30度'), (-15, '首-30度'))] +
                          [label(fit(V.on(A.draw(sp=(d, d), nk=(e, e), scale=s2, crop=box2)), 220, 220), t) for d, e, t in ((10, 0, '背骨20度'), (-10, 0, '背骨-20度'), (7, -9, '組み合わせ'))])
    if A.w is not None:
        k = A.J['neck']; h = k['half'] * 3.4; b = tuple(int(v) for v in (k['cx'] - h, k['top'][0] - h, k['cx'] + h, k['top'][0] + h)); r = []
        for d in (15, -15):
            for on in (0., 1.):
                A.collar = on
                r.append(label(fit(V.on(A.draw(nk=(d, d), scale=260 / (2 * h), crop=b), (120, 220, 120)), 230, 230), f'{A.name} {d * 2}度 ' + ('補正の後' if on else '補正の前')))
        R['collar'] = np.hstack(r)
    q = A.legs.get('L')
    if q and q[1]['limits']['knee'][1]:
        p, q = q; J, h = np.array(q['joints'][1]), q['half'][1] * 5.2; b = tuple(int(v) for v in (J[0] - h, J[1] - h, J[0] + h, J[1] + h))
        R['knee'] = np.hstack([label(fit(V.on(p.draw((230, 230), np.radians([0, d, 0]), 230 / (2 * h), b[:2])), 230, 230), (A.name + ' ' if d == 0 else '') + f'膝{d}度') for d in (0, 30, 60, 90, 120, 140)])
    return R


def stack(X, col=1):
    if not X: return None
    X = X + [np.full_like(X[0], 255)] * (-len(X) % col)
    return np.vstack([np.hstack(X[i:i + col]) for i in range(0, len(X), col)])


if __name__ == '__main__':
    work, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        Z = list(ex.map(one, [(c, work) for c in sys.argv[3:]]))
    for key, name, col in (('full', '脚_膝の見えるキャラ', 1), ('part', '脚_膝が絵の外のキャラ', 2), ('neck', '首と背骨', 2), ('collar', '襟のすき間', 2), ('knee', '膝の太さ', 1)):
        im = stack([z[key] for z in Z if key in z], col)
        if im is not None: Image.fromarray(im).save(os.path.join(out, name + '.jpg'), quality=88)
