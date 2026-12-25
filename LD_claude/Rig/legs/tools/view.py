"""脚・首・背骨を曲げた絵を Python で描く道具(ld/rig の計算。Unity の計算と同じかは rig_core_check.sh で比べる)"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'ld'))
from rig import bones as B, hinge as H   # noqa: E402,F401


def grid(alpha, step=6, thr=.02):
    """LDArmMeshMath.BuildGrid と同じ升目(頂点・三角形)"""
    h, w = alpha.shape
    nx, ny = (w + step - 1) // step, (h + step - 1) // step
    xs, ys = np.minimum(np.arange(nx + 1) * step, w - 1), np.minimum(np.arange(ny + 1) * step, h - 1)
    big = np.zeros((ny, nx), bool)
    for j in range(ny):
        for i in range(nx):
            big[j, i] = alpha[ys[j]:ys[j + 1] + 1, xs[i]:xs[i + 1] + 1].max() > thr * 255
    k = big.copy()
    k[1:] |= big[:-1]; k[:-1] |= big[1:]; k[:, 1:] |= big[:, :-1]; k[:, :-1] |= big[:, 1:]
    vid, X, T = {}, [], []

    def V(i, j):
        if (i, j) not in vid:
            vid[i, j] = len(X); X.append((xs[i], ys[j]))
        return vid[i, j]
    for j, i in zip(*np.nonzero(k)):
        if xs[i + 1] <= xs[i] or ys[j + 1] <= ys[j]:
            continue
        a, b, c, d = V(i, j), V(i + 1, j), V(i, j + 1), V(i + 1, j + 1)
        T += [(a, b, c), (b, d, c)]
    return np.array(X, float), np.array(T, int)


def draw(size, tex, G, P, tris, keys=None, scale=1., off=(0, 0)):
    """曲げた網目を描く。tex: RGBA(uint8)、G: 絵の中の頂点、P: 今の頂点。keys: 三角形の重なりの順(同じ値は1枚として描く)。戻り値は premultiplied の float RGBA"""
    W, Hh = size
    out = np.zeros((Hh, W, 4), np.float32)
    T4 = tex.astype(np.float32) / 255
    T4 = np.dstack([T4[..., :3] * T4[..., 3:], T4[..., 3]])
    Q = (P - np.asarray(off)) * scale - .5
    keys = np.zeros(len(tris), int) if keys is None else np.asarray(keys)
    A, D = tris, None
    a, b, c = Q[A[:, 0]], Q[A[:, 1]], Q[A[:, 2]]
    D = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    for k in np.unique(keys):
        ids = np.full((Hh, W), -1, np.int32)
        for t in np.flatnonzero(keys == k):
            if abs(D[t]) < 1e-9:
                continue
            tri = Q[tris[t]]
            if tri[:, 0].max() < 0 or tri[:, 1].max() < 0 or tri[:, 0].min() > W or tri[:, 1].min() > Hh:
                continue
            cv2.fillConvexPoly(ids, np.round(tri * 16).astype(np.int32), int(t), cv2.LINE_8, 4)
        yy, xx = np.nonzero(ids >= 0)
        if not len(yy):
            continue
        t = ids[yy, xx]
        ax, ay, bx, by, cx, cy = a[t, 0], a[t, 1], b[t, 0], b[t, 1], c[t, 0], c[t, 1]
        l1 = ((bx - xx) * (cy - yy) - (cx - xx) * (by - yy)) / D[t]
        l2 = ((cx - xx) * (ay - yy) - (ax - xx) * (cy - yy)) / D[t]
        uv = (l1[:, None] * G[tris[t, 0]] + l2[:, None] * G[tris[t, 1]] + (1 - l1 - l2)[:, None] * G[tris[t, 2]] - .5).astype(np.float32)
        n = 4096
        m = (len(uv) + n - 1) // n
        pad = np.full((m * n, 2), -9, np.float32); pad[:len(uv)] = uv
        s = cv2.remap(T4, pad[:, 0].reshape(m, n), pad[:, 1].reshape(m, n), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(-1, 4)[:len(uv)]
        out[yy, xx] = s + out[yy, xx] * (1 - s[:, 3:])
    return out


def over(dst, src):
    return src + dst * (1 - src[..., 3:])


def on(img, bg=(226, 232, 240)):
    b = np.array(bg, np.float32) / 255
    return (np.clip(img[..., :3] + b * (1 - img[..., 3:]), 0, 1) * 255).round().astype(np.uint8)


class Part:
    """1枚の絵 + 関節の列"""

    def __init__(self, tex, box, chain, step=6):
        self.tex, self.o = tex, np.array(box[:2], float)
        self.G, self.T = grid(tex[..., 3], step)
        self.c = chain.fit_lengths().bind(self.G + self.o, self.T)
        rank = np.concatenate([[0], np.cumsum([1 if s.child_on_top else -1 for s in chain.settings])])
        self.key = rank[self.c.pieces[self.c.tris]].sum(1)

    def pose(self, rot):
        return self.c.pose(rot)

    def draw(self, size, rot, scale=1., off=(0, 0), M=None):
        P = self.c.pose(rot)
        if M is not None:
            P = P @ M[:2, :2].T + M[:2, 2]
        return draw(size, self.tex, self.G, P, self.c.tris, self.key, scale, off)
