"""首・背骨を曲げた時の仕上げ(Unity の LDRigNeckSpine.cs の LDRigCollar と同じ計算)。座標は元絵の画素(y 下向き)。

襟のすき間の補正: 首を傾けると、首の縁が襟から離れて、間に後ろの髪や背景が見える。
襟はゆがめず、首の絵のほうを直す: 襟の上端から下では、首の縁を立ち姿の位置より内側へ動かさない(首の付け根が襟に付いたまま伸びる)。
襟より上へは、首の太さの半分ほどでなめらかに元の曲がりへ戻る。首の真ん中は動かさない。
"""
import numpy as np

RAMP = 1.1        # 襟の上端から上へ、補正が消えるまでの高さ(首の太さの半分の倍)
REACH = .35       # 首の縁のまわりで襟を探す幅(同上)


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
