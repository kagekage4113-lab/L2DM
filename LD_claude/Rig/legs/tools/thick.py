"""膝(や足首)の上下の太さが、まっすぐの時の何倍かを測る。
   まっすぐの絵の外側・内側の縁をたどり、同じ計算で曲げて、骨に垂直な線の上での縁から縁までを測る(隠れて見えない縁も数える)"""
import math

import numpy as np


def edges(alpha, box, a, b, half, reach=3.4, ds=.05):
    """関節 a から b(骨の先)へ向かう線に沿った、両側の縁の点。alpha: 部品の絵、box: 左上。戻り値 t(half の倍), 点(+側), 点(-側)"""
    d = np.subtract(b, a) / np.hypot(*np.subtract(b, a))
    n = np.array([-d[1], d[0]])
    T, E = [], [[], []]
    hh, ww = alpha.shape
    for t in np.arange(0, reach, ds):
        c = np.add(a, d * t * half)
        pts = []
        for sg in (1, -1):
            r = np.arange(0, 3 * half, .25)
            q = c + np.outer(r * sg, n) - box[:2]
            ix, iy = np.floor(q).astype(int).T
            ok = (ix >= 0) & (iy >= 0) & (ix < ww) & (iy < hh)
            v = np.zeros(len(r), bool)
            v[ok] = alpha[iy[ok], ix[ok]] >= 128
            if not v[0]:
                break
            pts.append(c + n * sg * r[len(v) if v.all() else int(np.argmin(v))])
        if len(pts) == 2:
            T.append(t); E[0].append(pts[0]); E[1].append(pts[1])
    return np.array(T), np.array(E[0]), np.array(E[1]), d, n


def ratio(chain, alpha, box, joint, rot, at=(.25, .5, .75, 1., 1.5, 2., 2.5)):
    """関節 joint を rot(ラジアン)曲げた時の、上側・下側の太さの比 {(上/下, t): 比}"""
    J, half = chain.J[joint], chain.half[joint]
    out = {}
    sides = [('上', chain.J[joint - 1]), ('下', chain.J[joint] + chain.F[joint])]
    S = [edges(alpha, box, J, e, half) for _, e in sides]
    pts = np.vstack([np.vstack([s[1], s[2]]) for s in S])
    import copy
    c = copy.copy(chain)
    c.bind(pts)
    r = [0.] * len(chain.J)
    r[joint] = rot
    Q = c.pose(r)
    k = 0
    parts = []
    for s in S:
        m = len(s[0])
        parts.append((Q[k:k + m], Q[k + m:k + 2 * m])); k += 2 * m
    cs, sn = math.cos(rot), math.sin(rot)
    R = np.array([[cs, -sn], [sn, cs]])
    for i, (nm, _) in enumerate(sides):
        T, e1, e2, d, n = S[i]
        if i == 1:
            d, n = R @ d, R @ n
        for t in at:
            w0 = np.hypot(*(np.array([np.interp(t, T, e1[:, q]) for q in (0, 1)]) - [np.interp(t, T, e2[:, q]) for q in (0, 1)]))
            w = 0.
            # 外側 = 曲げた時に伸びる側(画面で時計回りに曲げると、上側の骨の進む向きに対して決まる)
            for sg, own, other in ((1, parts[i][0], parts[1 - i]), (-1, parts[i][1], parts[1 - i])):
                outer = (sg * rot > 0) == (i == 0)
                v = cross(own, J, d, n * sg, half, t)
                if v is None and outer:      # 角の丸みで縁がここまで来ていない時は、つながっている相手の側の縁
                    v = max([q for q in (cross(E, J, d, n * sg, half, t) for E in other) if q is not None], default=0.)
                if v is None:                # 内側で、折りたたんだ相手の中に入っている所は、途切れず続いているので元の太さとみなす
                    e = e1 if sg > 0 else e2
                    d0, n0 = S[i][3], S[i][4]
                    v = float((np.array([np.interp(t, T, e[:, q]) for q in (0, 1)]) - J) @ n0) * sg / half
                w += v * half
            out[nm, t] = w / w0
    return out


def cross(E, J, d, n, half, t):
    """縁 E が、骨に垂直な線(関節から t の所)を切る横の位置(half の倍)。切らなければ None"""
    al, sd = (E - J) @ d / half, (E - J) @ n / half
    x = np.flatnonzero((al[:-1] - t) * (al[1:] - t) <= 0)
    if not len(x):
        return None
    f = (t - al[x]) / np.where(al[x + 1] == al[x], 1, al[x + 1] - al[x])
    return float((sd[x] + f * (sd[x + 1] - sd[x])).max())
