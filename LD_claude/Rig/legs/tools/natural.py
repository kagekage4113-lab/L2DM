"""首の傾きと、正面の絵で自然に見える脚の動きを並べた絵を作る。
   python3 natural.py 首 <出力.jpg> <作業フォルダ> <角度,…> <大きさ px> <キャラ…>
   python3 natural.py 脚 <出力.jpg> <作業フォルダ> <キャラ…>          (キャラは avatar.places と同じ)
   脚: 両足は地面に置いたまま、腰の動きに合わせて脚を1本の棒として傾け、足首で足の裏を床に付ける"""
import math
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

import view as V
from avatar import Avatar, label


def neck(a):
    name, work, tilts, cell = a
    A = Avatar(name, work)
    w = max(A.sk['Chest'].width * .95 + 30, A.sk['Neck'].width * 2.6)
    s, (x, y) = cell / (2 * w), A.base
    box = tuple(int(v) for v in (x - w, y - 1.4 * w, x + w, y + .6 * w))
    r = [label(V.on(A.draw(scale=s, crop=box, **A.tilt(t))), f'{A.name} {t}度') for t in tilts]
    return np.asarray(Image.fromarray(np.hstack(r)).resize((cell * len(tilts), cell)))


def stand(A, d, feet, scale, crop, lift='', **k):
    """d: 腰のずれ(画素)、feet: {'L': 足首のずれ(画素)}、lift: 浮かせる脚"""
    box, size, res = (crop[0] - d[0], crop[1] - d[1], crop[2] - d[0], crop[3] - d[1]), (int((crop[2] - crop[0]) * scale), int((crop[3] - crop[1]) * scale)), None
    for _, n, im in A.layers(scale=scale, crop=box, force=True, **k):
        if n.startswith('leg_'):
            p, d_ = A.legs[n[-1]][0], np.array(d, float)
            c = p.c
            v0, v1 = c.J[2] - c.J[0], c.J[2] + np.array(feet.get(n[-1], (0, 0)), float) - c.J[0] - d_
            t, l0, l1 = math.atan2(v1[1], v1[0]) - math.atan2(v0[1], v0[0]), np.hypot(*v0), np.hypot(*v1)
            P = c.pose([t, 0, -t * (.3 if n[-1] in lift else 1)])
            P = P + (np.clip((P - c.J[0]) @ v1 / l1, 0, l0) * (l1 / l0 - 1))[:, None] * v1 / l1 + d_
            im = V.draw(size, p.tex, p.G, P, c.tris, p.key, scale, crop[:2])
        res = im if res is None else V.over(res, im)
    return res


def leg(a):
    name, work = a
    A = Avatar(name, work)
    J = [A.legs[k][0].c.J for k in 'LR']
    q, cx, ht = np.hypot(*(J[0][2] - J[0][0])), (J[0][0][0] + J[1][0][0]) / 2, A.ls.H
    crop = tuple(int(v) for v in (cx - .36 * ht, -.02 * ht, cx + .36 * ht, 1.02 * ht))
    s, r14 = 560 / (crop[3] - crop[1]), math.radians(14)
    D = lambda *x, **k: stand(A, *x, s, crop, **k)
    R = [('立つ', D((0, 0), {})), ('体重を左へ', D((-.09 * q, .004 * q), {}, sp=(1.5, 1.5), nk=(-1, -1))), ('体重を右へ', D((.09 * q, .004 * q), {}, sp=(-1.5, -1.5), nk=(1, 1))),
         ('横へ1歩', D((.07 * q, .012 * q), {'R': (.26 * q, 0)})), ('片足を開く', D((-.1 * q, .004 * q), {'R': (math.sin(r14) * q, -(1 - math.cos(r14)) * q)}, lift='R', sp=(1.5, 1.5), nk=(4, 4)))]
    return np.asarray(Image.fromarray(np.hstack([label(V.on(im), f'{A.name} {t}') for t, im in R])).resize((1980, 560)))


if __name__ == '__main__':
    kind, out, work = sys.argv[1:4]
    with ProcessPoolExecutor(4) as ex:
        rows = list(ex.map(neck, [(c, work, [int(v) for v in sys.argv[4].split(',')], int(sys.argv[5])) for c in sys.argv[6:]])) if kind == '首' else list(ex.map(leg, [(c, work) for c in sys.argv[4:]]))
    Image.fromarray(np.vstack(rows)).save(out, quality=90)
