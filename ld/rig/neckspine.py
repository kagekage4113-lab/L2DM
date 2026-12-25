"""首のしなり(LDRigNeck.cs と同じ計算)と、襟のすき間の補正(LDRigCollar.cs と同じ計算)。座標は元絵の画素(y 下向き)。

首のしなり: 人の首は、何個もの骨が少しずつ曲がって弧になり、頭は頭蓋骨の付け根(耳の下)で回る。あごの所で頭を回すと、首が途中で折れて見える。

襟のすき間の補正: 首を傾けると、首の縁が襟から離れて、間に後ろの髪や背景が見える。
襟はゆがめず、首の絵のほうを直す: 襟の上端から下では、首の縁を立ち姿の位置より内側へ動かさない(首の付け根が襟に付いたまま伸びる)。
襟より上へは、首の太さの半分ほどでなめらかに元の曲がりへ戻る。首の真ん中は動かさない。
"""
import numpy as np

from .solver import HEAD_UP, head_pivot

RAMP = 1.1        # 襟の上端から上へ、補正が消えるまでの高さ(首の太さの半分の倍)
REACH = .35       # 首の縁のまわりで襟を探す幅(同上)


def pivot_of(sk, up=HEAD_UP):
    """骨の集まり(bones.Skeleton)から"""
    e = [sk[n].head[1] for n in ('LeftEye', 'RightEye') if n in sk.index]
    return head_pivot(sk['Head'].head, sk['Head'].tail, sum(e) / len(e) if e else None, up)


def place(base, pivot, neck):
    """首の回転だけ傾いた後の、中心の位置"""
    c, s, dx, dy = np.cos(neck), np.sin(neck), pivot[0] - base[0], pivot[1] - base[1]
    return np.array([base[0] + c * dx - s * dy, base[1] + s * dx + c * dy])


def column(P0, base, pivot, now, turn):
    """首を1本の柱としてしならせる(LDRigNeck.Pose と同じ)。付け根はまっすぐ、上の端は頭と同じ向き。turn: 胸に比べた頭の傾き(ラジアン)"""
    base, pivot, now = (np.asarray(v, float) for v in (base, pivot, now))
    d = pivot - base
    L = np.hypot(*d)
    e = d / L
    u, w = (P0 - base) @ e / L, (P0 - base) @ np.array([-e[1], e[0]])
    v = np.clip(u, 0, 1)
    c, s = np.cos(turn), np.sin(turn)
    m1 = np.array([c * d[0] - s * d[1], s * d[0] + c * d[1]])
    k = lambda *q: sum(a[:, None] * b for a, b in q)
    C = k((2 * v**3 - 3 * v**2 + 1, base), (v**3 - 2 * v**2 + v, d), (-2 * v**3 + 3 * v**2, now), (v**3 - v**2, m1))
    T = k((6 * v**2 - 6 * v, base - now), (3 * v**2 - 4 * v + 1, d), (3 * v**2 - 2 * v, m1))
    T /= np.hypot(T[:, 0], T[:, 1])[:, None]
    return C + np.stack([-T[:, 1], T[:, 0]], 1) * w[:, None] + T * ((u - v) * L)[:, None]


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def collar(neck, box, body, joint, chin):
    """襟の上端と首の縁を測る。neck: 首の絵(濃さ 0〜255)、box: その左上、body: 首より手前の体の絵を重ねた濃さ(全体の大きさ)、
    joint: 首の付け根の点、chin: あごの付け根(頭の関節)の点。戻り値 dict(x0=縁, top=襟の上端, cx, half) を左右2つ(-1, +1)"""
    x0, y0 = int(box[0]), int(box[1])
    hh, ww = neck.shape
    y1, y2 = int(chin[1]), int(joint[1])

    def edge(y, s):
        r = y - y0
        if not 0 <= r < hh:
            return None
        xs = np.flatnonzero(neck[r] > 127)
        if not len(xs):
            return None
        c = int(round((joint[0] + (chin[0] - joint[0]) * np.clip((joint[1] - y) / max(joint[1] - chin[1], 1), 0, 1)) - x0))
        # 真ん中を含む連なりの端
        run = np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1)
        k = min(run, key=lambda q: max(q[0] - c, c - q[-1], 0))
        return x0 + (k[0] if s < 0 else k[-1] + 1)
    mid = (y1 + y2) // 2
    e = [edge(mid, s) for s in (-1, 1)]
    if None in e:
        return None
    half = (e[1] - e[0]) / 2
    out = []
    for s in (-1, 1):
        top = None
        for y in range(int(y1 - .2 * half), min(int(y2 + 3 * half), body.shape[0] - 3)):
            x = edge(y, s)
            if x is None:
                continue
            a, b = sorted((x - s * .1 * half, x + s * REACH * half))
            if (body[y:y + 3, max(int(a), 0):int(b) + 1] > 127).any(1).all():
                top = y
                break
        if top is None:
            top = y2
        x = edge(top, s)
        out.append(dict(side=s, top=float(top), x=float(x if x is not None else e[0 if s < 0 else 1])))
    c = (out[0]['x'] + out[1]['x']) / 2
    return dict(cx=float(c), half=float(max((out[1]['x'] - out[0]['x']) / 2, 1.)), top=[out[0]['top'], out[1]['top']], edge=[out[0]['x'], out[1]['x']])


def weights(P0, col):
    """頂点ごとの (左の強さ, 右の強さ)"""
    W = np.zeros((len(P0), 2))
    for i, s in enumerate((-1, 1)):
        v = smooth((P0[:, 1] - (col['top'][i] - RAMP * col['half'])) / (RAMP * col['half']))
        u = smooth((P0[:, 0] - col['cx']) * s / max((col['edge'][i] - col['cx']) * s, 1e-3))
        W[:, i] = v * u
    return W


def hold(P0, P, W, amount=1.):
    """首の縁が立ち姿より内側へ入った分を戻す(横だけ)"""
    dx = P[:, 0] - P0[:, 0]
    Q = P.copy()
    Q[:, 0] -= amount * (np.minimum(-dx, 0) * -W[:, 0] + np.minimum(dx, 0) * W[:, 1])
    return Q
