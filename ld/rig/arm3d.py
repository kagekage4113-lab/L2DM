"""立体の腕: 2D の体に、3D の腕と手を付けるための素材を、キャラの絵から自動で作る(LD_claude/Rig/arm3d/README.md)。

  python ld/rig/arm3d.py build <Unityプロジェクト>/Assets/LD/<名前> [<chars/名前>]      1体分を作る
  python ld/rig/arm3d.py poses                                                       姿勢の一覧(poses.py の書き方)を Unity 用の JSON にする

キャラ名で分ける処理は無い。使う絵は、腕が体と分かれたキャラ(Arms/L・R)ならその腕、1枚のキャラなら rig.arms が切り離した腕(chars/<名前>/rig/generated/arms)。
絵から自動で測る物: 肩・ひじ・手首の場所、袖の輪郭(袖は絵を貼った筒にする)、袖の終わり、肌の色と影の色、体の丸み(腕が体の前か後ろかを画素ごとに決める)。
腕と手の形は、どのキャラも ld/rig/arm3d/ld_arm3d.json(MakeHuman の CC0 の体から取り出した物)を、そのキャラの腕の長さに合わせて使う。

出力 <Rig>/arm3d/: arm3d.json、arm_L.png・arm_R.png、shoulder_L.png・shoulder_R.png(肩の布の絵)、depth.png。1枚のキャラは body_rest.png と rig.json も。
座標は「元絵の画素 × scale」、x は右、y は上(元絵の y の符号を逆にした物)、z は手前。L/R は画面の左右、right/left はキャラ本人の左右。"""
import hashlib
import json
import os
import shutil
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WIDE = 1728.     # 線の太さなどは、この幅の絵での画素で決めてある。小さい絵は scale 倍して同じに扱う


def unit(v):
    return v / np.linalg.norm(v)


def side_of(v):
    return np.array([-v[1], v[0]])


def mirror(a, cx):
    """左右を逆に描いてある腕(鏡の部品)を、画面の正しい側の向きへ返す"""
    for k in ('S', 'E', 'W'):
        a[k] = np.array([2 * cx - a[k][0], a[k][1]])
    a['o'] = (2 * cx - a['o'][0] - a['pic'].shape[1], a['o'][1])
    a['pic'] = a['pic'][:, ::-1].copy()


def fade(mask, r=3):
    return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), r)


def sleeve(a, n=20, step=6.):
    """袖の輪郭を腕に沿って測る。ひじより先まである袖は、ひじで折れた線に沿って測る。戻り値は、絵を貼る筒"""
    pic = a['pic']; h, w = pic.shape[:2]
    d1 = a['E'] - a['S']; ln = np.linalg.norm(d1); d1 = d1 / ln; d2 = unit(a['W'] - a['E'])
    y, x = np.mgrid[0:h, 0:w]; px = np.stack([x + a['o'][0], -(y + a['o'][1])], -1).astype(float); A = pic[..., 3] > .5
    p1, p2 = px - a['S'], px - a['E']; lower = (p2 @ (d1 + d2)) > 0
    t = np.where(lower, ln + p2 @ d2, p1 @ d1); cr = np.where(lower, p2 @ side_of(d2), p1 @ side_of(d1))
    r, g, b = pic[..., 0], pic[..., 1], pic[..., 2]; skin = A & (r - b > .045) & (r > .75) & (g > .6)
    at = np.arange(t[A].min(), t[A].max(), step); end = None
    for q in at:
        m = A & (abs(t - q) < 4)
        if q > .3 * ln and m.sum() > 20 and (skin & m).sum() / m.sum() > .5:
            k = A & (t > q - 4) & (t < q + .12 * ln)      # 袖口の金色の線なども肌の色に見える。その先まで肌が続く所だけを、袖の終わりにする
            if (skin & k).sum() / k.sum() > .5: end = q; break
    if end is None: end = at[-1]
    rows = []
    for q in np.arange(at[0] + 2, end + 4, step):
        m = A & (abs(t - q) < 3)
        if q > end - 16: m &= ~skin
        if m.sum() >= 15: rows.append((q, cr[m].min(), cr[m].max()))
    # となりの輪より急に細い・太い所は、絵の切れ目やしわの線の測り違いなので、前後の輪とならす
    M = np.array(rows); n_ = len(M)
    for c in (1, 2):
        v = np.array([np.median(M[max(0, i - 3):i + 4, c]) if 3 <= i < n_ - 3 else M[i, c] for i in range(n_)]); M[:, c] = [v[max(0, i - 1):i + 2].mean() if 1 <= i < n_ - 2 else v[i] for i in range(n_)]
    rows = [tuple(m) for m in M]
    P, T, I = [], [], []
    for q, l, r_ in rows:
        o, d = (a['S'] + d1 * q, d1) if q <= ln else (a['E'] + d2 * (q - ln), d2)
        for i in range(n):
            u = 2 * np.pi * i / n; hw = (r_ - l) / 2; c = o + d * max(0, at[0] + 14 - q) + side_of(d) * ((l + r_) / 2 + np.cos(u) * max(1, min(hw - 6, (q - at[0]) * 3)))   # 絵のふちの線を避けて読む
            P.append([(l + r_) / 2 + np.cos(u) * hw, np.sin(u) * hw * .95]); T.append([(c[0] - a['o'][0]) / w, 1 - (-c[1] - a['o'][1]) / h])
    for j in range(len(rows) - 1):
        for i in range(n): p, q = j * n + i, j * n + (i + 1) % n; I += [p, q, p + n, q, q + n, p + n]
    c = pic[A & (t > end - 40) & (t < end - 8) & ~skin][:, :3]; c = np.median(c, 0) if len(c) > 30 else np.ones(3); inside = c * [.64, .64, .75]      # 袖口の内側: 袖口の色を暗くする
    k = pic[skin][:, :3]
    if len(k) < 200: base, shade = np.array([1., .945, .902]), np.array([.972, .80, .765])
    else:
        L = k.sum(1); base = np.median(k[L > np.percentile(L, 45)], 0); lo = k[(L < np.percentile(L, 16)) & (L > np.percentile(L, 4))]; shade = np.median(lo, 0)
        # 影がほとんど描かれていない肌は、手の丸みが見えるだけの影を作る(赤みを残して少し暗く)
        want = base * [.965, .845, .835]; shade = np.minimum(shade, want)
    return dict(n=n, q=[r[0] for r in rows], ring=np.array(P).ravel(), uv=np.array(T).ravel(), tri=I, end=float(end), half=float(np.median([(r[2] - r[1]) / 2 for r in rows])), skin=base, shade=shade, inside=inside)


def classes(px):
    """絵の色を、明るい所と影の2つの真ん中の色にまとめる"""
    v = px @ [.299, .587, .114]; px = px[v > .6 * np.percentile(v, 90)] if (v > .6 * np.percentile(v, 90)).mean() > .5 else px; v = px @ [.299, .587, .114]      # 線の暗い画素を除く
    a, b = np.percentile(v, 15), np.percentile(v, 85)
    for _ in range(12):
        z = abs(v - a) < abs(v - b)
        if z.all() or not z.any(): return np.median(px, 0)[None]
        a, b = v[z].mean(), v[~z].mean()
    return np.array([np.median(px[z], 0), np.median(px[~z], 0)])


def armhole(rest, arm, a, half, out):
    """袖ぐり(袖が服に付く輪)を、体と腕の絵から測る。rest・arm: 絵の全体の大きさの RGBA(0〜1)、out: 外が左なら -1、右なら 1。
    戻り値: 肩の先 T、わきの下 B(y 上向き)、袖と服が同じ布か、体に残っている袖の切れ端(腕の側へ移す)"""
    H, W = rest.shape[:2]; S = a['S']; sx, sy = S[0], -S[1]; A = (rest[..., 3] > .5) | (arm[..., 3] > .5); R = rest[..., 3] > .5
    col = lambda M, x: np.nonzero(M[:, int(np.clip(x, 0, W - 1))])[0]
    tops = [c[c > sy - 3 * half].min() for c in (col(A, sx + d) for d in np.linspace(-.15, .15, 7) * half) if (c > sy - 3 * half).any()]; ty = float(np.median(tops)) if tops else sy - half
    # わきの下: 袖の太さの分だけ下の、胴の横の線
    side = []
    for y in np.arange(sy + 1.9 * half, sy + 2.9 * half, 2):
        x = np.nonzero(R[int(np.clip(y, 0, H - 1))])[0]
        if len(x): side.append(x.min() if out < 0 else x.max())
    bx = float(np.median(side)) if side else sx; by = sy + 1.35 * half; bx = float(np.clip(bx, sx - .5 * half, sx + .9 * half) if out < 0 else np.clip(bx, sx - .9 * half, sx + .5 * half))
    e = [x.min() if out < 0 else x.max() for x in (np.nonzero(R[int(y)])[0] for y in np.arange(by - .1 * half, by + .1 * half + 1)) if len(x)]
    if e and (np.median(e) - bx) * out < 0: bx = float(np.median(e))      # わきの下のくびれ
    T, B = np.array([sx, -ty]), np.array([bx, -by])
    yy, xx = np.mgrid[0:H, 0:W]; line = sx + (bx - sx) * np.clip((yy - ty) / max(by - ty, 1), 0, 1); o = (xx - line) * out      # 外へがプラス
    u = unit(a['E'] - a['S']); t = (xx - sx) * u[0] - (yy - sy) * u[1]
    sl = classes(arm[(arm[..., 3] > .95) & (t > .2 * half) & (t < 3 * half)][:, :3]); near = lambda p, k: np.min([np.linalg.norm(p - c, axis=-1) for c in k], 0)
    m = (rest[..., 3] > .95) & (o < -.1 * half) & (o > -.5 * half) & (yy > sy - .3 * half) & (yy < by); inner = classes(rest[m][:, :3]) if m.sum() > 50 else np.ones((1, 3)) * 9
    same = bool(min(np.linalg.norm(p - c) for p in inner for c in sl) < .12)
    # 体の絵に残っている袖の切れ端
    z = (rest[..., 3] > 0) & (o > 0) & (yy < by) & (abs(xx - sx) < 3 * half) & (yy > ty - half)
    e = [x.min() if out < 0 else x.max() for x in (np.nonzero(R[int(y)])[0] for y in np.arange(by + .65 * half, by + .9 * half, 2)) if len(x)]; x2 = float(np.median(e)) if e else bx      # わきの下のすぐ下の、胴の横の線
    low = ((xx - (bx + (x2 - bx) * np.clip((yy - by) / (.7 * half), 0, 1))) * out > .05 * half) & (yy >= by) & (yy < by + .65 * half) & (rest[..., 3] > 0) & (abs(xx - sx) < 3 * half); z |= low
    if z.any() and not same:
        # 違う布なら、袖と同じ色の所(とその線)だけを移す。フリルなど、服の側の飾りは残す
        lum = rest[..., :3] @ [.299, .587, .114]; dark = lum < .7 * (sl @ [.299, .587, .114]).min(); like = z & ~dark & (near(rest[..., :3], sl) < np.minimum(.3, near(rest[..., :3], inner))); other = z & ~dark & ~like
        like = cv2.morphologyEx(like.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        if like.any():
            d1 = cv2.distanceTransform((~like).astype(np.uint8), cv2.DIST_L2, 5); d2 = cv2.distanceTransform((~other).astype(np.uint8), cv2.DIST_L2, 5) if other.any() else np.full(d1.shape, 1e6, np.float32)
            z &= (like | (d1 + .1 * half < d2)) & (d1 < .3 * half)      # 飾りのふちの線は、飾りの側に残す
        else: z[:] = False
    if not same:
        # 袖が服の下から出る時は、輪を服のふちの少し内側に置く
        e = [x.min() if out < 0 else x.max() for x in (np.nonzero(R[int(y)])[0] for y in np.arange(sy - .4 * half, sy + .4 * half, 2)) if len(x)]
        if e and (np.median(e) - sx) * out < -.02 * half:
            x = float(np.median(e)) - out * .15 * half; c = np.nonzero(R[:, int(x)])[0]; c = c[c > sy - 3 * half]; T = np.array([x, -float(c.min()) if len(c) else -ty]); B = np.array([bx - out * .1 * half, -by])
    return T, B, same, z

FLANK = 12           # わきの下から、胸の横をたどる点の数


def flank(rest, B, h, out):
    """わきの下(袖ぐりの下の端)から、胴の横のふちを下へたどる。腕を上げた時に、ここが外と上へ引かれて、胸の横から上腕までがつながる(LDArm3DYoke)。
    rest: 体の絵の形(0〜1、元絵の画素 × scale)、B: わきの下(y 下向き)。戻り値は y 上向き"""
    H, W = rest.shape; x = float(B[0]); o = []; ys = np.arange(B[1], min(H - 1, B[1] + 2.1 * h), 2.)
    for y in ys:
        r = rest[int(y)] > .5; i = int(np.clip(x - out * .35 * h, 0, W - 1))
        if not r[i]: break
        while 0 < i < W - 1 and r[i + out] and abs(i - x) < .6 * h: i += out
        if len(o) and abs(i - x) > .12 * h: i = int(round(x + np.sign(i - x) * .12 * h))      # 切れ端やリボンで、急に飛ばないように
        x = float(i); o.append([x, y])
    if len(o) < 4: return []
    o = np.array(o); o[:, 0] = cv2.GaussianBlur(o[:, 0].astype(np.float32)[:, None], (1, 0), sigmaX=.1, sigmaY=.07 * h).ravel() if len(o) > 8 else o[:, 0]; o[0] = [B[0] * .5 + o[0, 0] * .5, B[1]]
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(o, axis=0), axis=1))]; u = np.linspace(0, t[-1], FLANK); return np.stack([np.interp(u, t, o[:, 0]), -np.interp(u, t, o[:, 1])], -1)


def flank_ink(rest, F, h, out):
    """flank の点ごとに、体の絵のふちに、もう輪郭線が描いてあるか(0〜1)。腕の下に隠れていた所は、線が無いことがある"""
    o = []; L = rest[..., :3].mean(-1)
    for x, y in F:
        y = int(round(-y)); x = int(round(x)); w = max(2, int(round(.03 * h))); xs = [int(np.clip(x - out * i, 0, rest.shape[1] - 1)) for i in range(-2 * w, 9 * w)]; xs = [i for i in xs if rest[y, i, 3] > .6]
        if len(xs) < 5 * w: o.append(0.); continue
        near, deep = L[y, xs[:3 * w]].min(), np.median(L[y, xs[4 * w:]]); o.append(float(np.clip((1 - near / max(deep, .02) - .2) / .3, 0, 1)))
    return np.convolve(np.pad(o, 1, mode='edge'), [.25, .5, .25], 'valid') if o else []


YOKE = (18, 12)      # 肩の布の網目: 胸から腕へ・上のふちから下のふちへ


def yoke(full, rest, arm, a, T, B, same, g, out, cut):
    """肩の布: 胸(違う布の服では袖ぐり)から上腕までを、元の絵のまま1枚の網目にする。腕を動かすと、胸の側は体に、腕の側は袖の輪に留めたまま、間が引っぱられて曲がる(LDArm3DYoke)。
    full・rest・arm: 絵の全体の大きさの RGBA(0〜1、scale 倍した後)。full は腕を切り離す前の絵。戻り値: 網目の点(y 上向き)、腕の側の2行が付く輪の番号、絵"""
    NS, NA = YOKE; H, W = full.shape[:2]; h = g['half']; S, E = a['S'] * [1, -1], a['E'] * [1, -1]; T, B = T * [1, -1], B * [1, -1]; lu = np.linalg.norm(E - S); d = (E - S) / lu; n = np.array([-d[1], d[0]]); n = n if n[0] * out > 0 else -n      # 下向きの座標。n: 腕の外側
    q = np.array(g['q']); near = int(np.nonzero(q <= min(.5 * lu, .72 * q[-1]))[0][-1]); far = min(len(q) - 2, int(np.searchsorted(q, q[near] + .2 * h))); t1, t2 = q[near], q[far]
    aa = arm[..., 3] > .5; seen = aa & ~(cut & (rest[..., 3] > .5))      # seen: 元の絵で見えている腕
    at = lambda m, p: m[np.clip(p[..., 1].round().astype(int), 0, H - 1), np.clip(p[..., 0].round().astype(int), 0, W - 1)]
    # 上のふち: 絵の輪郭を、首の側の肩の線から、腕の外側のふちまでたどる。えり・飾りの段差の手前から始める
    wide = (full if same else arm)[..., 3] > .15; x0 = S[0] - out * .95 * h if same else T[0] - out * .55 * h; start = None; last = None
    for x in np.arange(S[0], x0, -out * 2.):
        c = np.nonzero(wide[:, int(np.clip(x, 0, W - 1))])[0]; c = c[c > S[1] - 3 * h]
        if not len(c) or (same and last is not None and abs(c.min() - last) > 5): break
        last = float(c.min()); start = np.array([x, last])
    if start is None: start = T.copy()
    w = np.arange(-.3 * h, 2.4 * h, 1.); p = S + d * t2 + n * w[:, None]; end = p[np.nonzero(at(wide, p))[0].max()]
    cs = [c[:, 0, :].astype(float) for c in cv2.findContours(wide.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]]; c = min(cs, key=lambda c: np.linalg.norm(c - start, axis=1).min() + np.linalg.norm(c - end, axis=1).min())
    i, j = (int(np.argmin(np.linalg.norm(c - v, axis=1))) for v in (start, end)); ways = [np.roll(c, -i, 0)[:(j - i) % len(c) + 1], np.roll(c[::-1], -(len(c) - 1 - i), 0)[:(i - j) % len(c) + 1]]; up = min(ways, key=len)
    # 下のふち: 同じ布なら、元の絵で腕と胴が重なる線。違う布なら、服の下に隠れた袖のふちまで
    lo = [B] if same else []; w = np.arange(-2.4 * h, .6 * h, 1.)
    for t in np.arange(max(0, (B - S) @ d) + 6, t2 + 1, 4):
        p = S + d * t + n * w[:, None]; k = np.nonzero(at(seen if same else aa, p))[0]
        if len(k): lo.append(p[k.min()])
    lo = np.array(lo)
    lo[1 if same else 0:] += n * (2 if same else 6)      # 胴の色や、袖の絵のふちの線を拾わないよう、少し腕の側へ

    def ease(p, r):      # ふちのぎざぎざをならす(両端はそのまま)
        m = len(p); return np.array([p[max(0, j - min(r, j, m - 1 - j)):j + min(r, j, m - 1 - j) + 1].mean(0) for j in range(m)])

    def spread(p, cnt):      # 腕の側の2行(輪に留める行)は、輪の場所ちょうどに置く
        t = (p - S) @ d; j = int(np.argmin(abs(t - t1) + 1e3 * (np.arange(len(p)) < 2))); m = p[:j + 1]; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(m, axis=0), axis=1))]; u = np.linspace(0, L[-1], cnt - 1)
        o = np.stack([np.interp(u, L, m[:, 0]), np.interp(u, L, m[:, 1])], -1); o[-1] += d * (t1 - (o[-1] - S) @ d); e = o[-1] + d * (t2 - t1) + n * ((p[-1] - o[-1]) @ n); return np.vstack([o, e])
    up = spread(ease(up, 5), NS); lo = spread(ease(lo, 6), NS); z = np.linspace(0, 1, NA)[:, None]
    out_ = np.r_[np.zeros((1, 2)), np.diff(up, axis=0)]; out_[0] = out_[1]; nn = np.stack([out_[:, 1], -out_[:, 0]], -1) * (-out); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-9; up = up + nn * 2      # ふちの線が入るだけ外へ
    N, C = up[0], np.array([up[0][0] + out * .25 * h, .6 * up[0][1] + .4 * lo[0][1]]) if same else (up[0] + lo[0]) / 2; inner = N * (1 - z) ** 2 + 2 * z * (1 - z) * C + lo[0] * z ** 2
    s = np.linspace(0, 1, NS - 1); s = np.r_[s, 1][:, None, None]; zz = z[None]; P = np.zeros((NS, NA, 2)); m = NS - 1; o = up[m - 1] * (1 - z) + lo[m - 1] * z
    P[:] = (1 - s) * inner[None] + s * o[None] + (1 - zz) * up[:, None] + zz * lo[:, None] - ((1 - s) * (1 - zz) * up[0] + (1 - s) * zz * lo[0] + s * (1 - zz) * up[m - 1] + s * zz * lo[m - 1]); P[m] = up[m] * (1 - z) + lo[m] * z
    # 絵: 同じ布なら元の絵、違う布なら袖の絵。透明な所へ色を伸ばす
    p = (full if same else arm).copy()
    if not same: hid = (rest[..., 3] > .5) & ~seen; p[hid & (cv2.distanceTransform((full[..., 3] > .5).astype(np.uint8), cv2.DIST_L2, 5) < .07 * h), 3] = 0      # 服の下に隠れた袖が、服の外のふちからのぞかないように
    v = P.reshape(-1, 2); x, y = np.maximum(np.floor(v.min(0)).astype(int) - 4, 0); x2, y2 = np.minimum(np.ceil(v.max(0)).astype(int) + 5, (W, H)); p = p[y:y2, x:x2]; ok = p[..., 3] > .9
    _, lab = cv2.distanceTransformWithLabels((~ok).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); ys, xs = np.nonzero(ok); lut = np.zeros((lab.max() + 1, 3), np.float32); lut[lab[ys, xs]] = p[ys, xs, :3]; p[..., :3] = lut[lab]
    return P * [1, -1], [near, far], p, [int(x), int(y), int(x2 - x), int(y2 - y)]



def canvas(im, o, W, H):
    c = Image.new('RGBA', (W, H)); c.paste(im, (int(round(o[0])), int(round(o[1])))); return c


def body_depth(alpha, k=.5, top=.5):
    """体の絵に丸みの奥行きを付ける(ふちは 0、まん中ほど手前)"""
    d = cv2.distanceTransform((alpha > top).astype(np.uint8), cv2.DIST_L2, 5)
    if not (d > 0).any(): return d
    R = np.percentile(d[d > 0], 97); d = np.minimum(d, R); return k * np.sqrt(d * (2 * R - d))


def load_png(f):
    return Image.open(f).convert('RGBA')


def read_split(folder):
    """腕が体と分かれた絵のキャラ(Arms/L・R の arm_layout.json)"""
    out = {}; W = H = None
    for s in 'LR':
        j = json.load(open(f'{folder}/Arms/{s}/arm_layout.json', encoding='utf-8-sig')); W, H = j['width'], j['height']; p = lambda k: np.array([j[k]['x'], -j[k]['y']])
        out[s] = dict(S=p('shoulder'), E=p('elbow'), W=p('wrist'), o=(j['armTopLeft']['x'], j['armTopLeft']['y']), img=load_png(f'{folder}/Arms/{s}/arm.png'), flip=(j['shoulder']['x'] > W / 2) != (s == 'R'))   # 左右を逆に描いてある腕もある
    rig = json.load(open(folder + '/Rig/rig.json')); body = next(p for p in rig['parts'] if p['id'] == 'body'); box = body['variants'][0]['box']
    return W, H, out, load_png(folder + '/Parts/body.png'), box, None


def read_cut(folder, char):
    """腕を絵から切り離したキャラ(rig.arms)"""
    d = char + '/rig/generated/arms'; J = json.load(open(d + '/arms.json')); W, H = J['image']; out = {}
    for a in J['arms']:
        p = lambda k: np.array([a[k][0], -a[k][1]]); out[a['id']] = dict(S=p('shoulder'), E=p('elbow'), W=p('wrist'), o=tuple(a['topLeft']), img=load_png(f"{d}/arm_{a['id']}.png"), flip=a['mirror'])
    if set(out) != {'L', 'R'}: raise SystemExit('両腕を切り離せていないので、立体の腕は付けられません: ' + str(J.get('failed')))
    return W, H, out, load_png(d + '/body_rest.png'), J['body']['box'], d


def meta(path, body, project):
    """Unity の .meta が無い時だけ作る。番号は場所の名前から決める(何度作っても同じ)"""
    if not os.path.exists(path + '.meta'): open(path + '.meta', 'w', encoding='utf-8', newline='\n').write('fileFormatVersion: 2\nguid: %s\n' % hashlib.md5(os.path.relpath(path, project).replace(os.sep, '/').encode()).hexdigest() + body)


TEXT = 'TextScriptImporter:\n  externalObjects: {}\n  userData: \n  assetBundleName: \n  assetBundleVariant: \n'


def plain(t):
    for a, b in (('sRGBTexture: 1', 'sRGBTexture: 0'), ('textureType: 8', 'textureType: 0'), ('spriteMode: 1', 'spriteMode: 0'), ('alphaIsTransparency: 1', 'alphaIsTransparency: 0')): t = t.replace(a, b)
    return t


def metas(folder):
    """置いた物の取り込みの設定。共通の物(腕の形・姿勢の一覧)も、Unity の Assets/OpenekoLD/Arm3D へ写す"""
    i = os.path.abspath(folder).replace(os.sep, '/').rfind('/Assets/')
    if i < 0: return
    project = os.path.abspath(folder)[:i]; d = project + '/Assets/OpenekoLD/Arm3D'; os.makedirs(d, exist_ok=True)
    for f in ('ld_arm3d.json', 'ld_arm3d_poses.json'): shutil.copy(f'{HERE}/arm3d/{f}', f'{d}/{f}'); meta(f'{d}/{f}', TEXT, project)
    out = os.path.abspath(folder) + '/Rig/arm3d'; like = folder + '/Parts/body.png.meta'
    if os.path.exists(f'{HERE}/arm3d/ld_arm3d_hands.json'):                 # 手の絵(arm3d_hands.py が作る)
        for f in ('ld_arm3d_hands.json', 'ld_arm3d_hands.png'): shutil.copy(f'{HERE}/arm3d/{f}', f'{d}/{f}')
        meta(f'{d}/ld_arm3d_hands.json', TEXT, project)
        if os.path.exists(like): meta(f'{d}/ld_arm3d_hands.png', plain(open(like, encoding='utf-8').read().split('\n', 2)[2]).replace('enableMipMap: 0', 'enableMipMap: 1'), project)
    for f in sorted(os.listdir(out)):
        if f.endswith('.json'): meta(f'{out}/{f}', TEXT, project)
        elif f.endswith('.png') and os.path.exists(like):
            t = open(like, encoding='utf-8').read().split('\n', 2)[2]      # 絵の取り込みの設定は、体の絵と同じ
            if f == 'depth.png':                                             # 色ではなく数字なので、色の変換をしない
                t = plain(t)
            meta(f'{out}/{f}', t, project)


def build(folder, char=None):
    folder = folder.rstrip('/'); name = os.path.basename(folder)
    split = os.path.exists(folder + '/Arms/L/arm_layout.json')
    char = char or f'{REPO}/chars/{name}'
    if not split and not os.path.exists(char + '/rig/generated/arms/arms.json'): raise SystemExit(f'{name}: 腕を切り離した絵がありません。先に python -m rig.arms {char} を動かしてください。')
    W, H, arms, body, box, src = read_split(folder) if split else read_cut(folder, char)
    k = max(1, round(WIDE / W)); out = folder + '/Rig/arm3d'; os.makedirs(out, exist_ok=True)
    J = dict(schema=1, name=name, width=W, height=H, scale=k, cut=not split, center=[W * k / 2, -.35 * H * k], distance=4100., bodyBox=[float(v) for v in box], arms=[])
    body_ = canvas(body, box[:2], W, H); whole = body_ if split else canvas(load_png(folder + '/Parts/body.png'), box[:2], W, H); gone = np.zeros((H, W), bool); holes = {}
    for s, a in sorted(arms.items()):
        # 袖ぐりを測り、体に残った袖の切れ端は、腕の絵の側へ移す
        q = dict(S=a['S'].copy(), E=a['E'].copy(), W=a['W'].copy(), o=a['o'], pic=np.asarray(a['img']))
        if a['flip']: mirror(q, W / 2)
        im = canvas(Image.fromarray(q['pic']), q['o'], W, H); g = sleeve(dict(q, pic=q['pic'].astype(np.float32) / 255), step=max(2., 6 / k))
        T, B, same, z = armhole(np.asarray(body_, np.float32) / 255, np.asarray(im, np.float32) / 255, q, g['half'], -1 if s == 'L' else 1); holes[s] = (T * k, B * k, same)
        if split: continue
        if z.any(): m = np.asarray(im).copy(); m[z] = np.asarray(body_)[z]; gone |= z; a.update(q, img=Image.fromarray(m), o=(0, 0), flip=False)
        print(f'  {s}: 袖ぐり {np.round(T)}〜{np.round(B)}・同じ布 {same}・移した切れ端 {int(z.sum())}px')
    for s, a in sorted(arms.items()):
        im = a['img']; im = im.resize((im.width * k, im.height * k), Image.LANCZOS) if k > 1 else im
        b = dict(S=a['S'] * k, E=a['E'] * k, W=a['W'] * k, o=(a['o'][0] * k, a['o'][1] * k), pic=np.asarray(im, np.float32) / 255)
        if a['flip']: mirror(b, W * k / 2)
        t = sleeve(b); f = f'arm_{s}.png'
        big = lambda i: np.asarray(i.resize((W * k, H * k), Image.LANCZOS) if k > 1 else i, np.float32) / 255; one = canvas(Image.fromarray((b['pic'] * 255).round().astype(np.uint8)), b['o'], W * k, H * k); rest_ = np.asarray(body_).copy(); rest_[gone, 3] = 0
        full = Image.alpha_composite(whole.resize((W * k, H * k), Image.LANCZOS) if k > 1 else whole, one) if split else whole
        Y, rings, yp, yb = yoke(np.asarray(full, np.float32) / 255 if split else big(full), big(Image.fromarray(rest_)), np.asarray(one, np.float32) / 255, b, *holes[s], t, -1 if s == 'L' else 1, not split); Image.fromarray((yp * 255).round().astype('uint8')).save(f'{out}/shoulder_{s}.png')
        # 筒に貼る絵は、ふちの外へ色を伸ばしておく(ふちに背景の色が混ざらないように)
        p = b['pic']; solid = p[..., 3] > .9; _, lab = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        ys, xs = np.nonzero(solid); lut = np.zeros((lab.max() + 1, 3), np.float32); lut[lab[ys, xs]] = p[ys, xs, :3]
        Image.fromarray((np.dstack([lut[lab], np.ones_like(p[..., 3])]) * 255).round().astype('uint8')).convert('RGB').save(f'{out}/{f}')
        rb = big(Image.fromarray(rest_)); fl = flank(rb[..., 3], np.array(holes[s][1]) * [1, -1], t['half'], -1 if s == 'L' else 1); r4 = lambda v: [round(float(x), 4) for x in np.ravel(v)]
        J['arms'].append(dict(id=s, side='right' if s == 'L' else 'left', shoulder=r4(b['S']), elbow=r4(b['E']), wrist=r4(b['W']), texture=f, skin=r4(t['skin']), shade=r4(t['shade']), inside=r4(t['inside']), ringSize=t['n'], ringAt=r4(t['q']), ring=r4(t['ring']), ringUv=r4(t['uv']), tri=t['tri'], sleeveEnd=round(t['end'], 3), sleeveHalf=round(t['half'], 3), holeTop=r4(holes[s][0]), holeBottom=r4(holes[s][1]), sameCloth=holes[s][2], yokeRows=YOKE[0], yokeCols=YOKE[1], yoke=[round(float(v), 2) for v in Y.ravel()], yokeRings=rings, yokeBox=yb, inFront=split, flank=[round(float(v), 2) for v in np.ravel(fl)], flankInk=[round(float(v), 2) for v in flank_ink(rb, fl, t['half'], -1 if s == 'L' else 1)]))
    # 手を顔へ当てる姿勢の目印: 口の真ん中と、目から口までの長さ
    rj = json.load(open((src or folder + '/Rig') + '/rig.json', encoding='utf-8')); at = {p['id']: p['variants'][0]['box'] for p in rj['parts'] if p.get('variants')}; mid = lambda b: np.array([b[0] + b[2] / 2, -(b[1] + b[3] / 2)]) * k
    if 'mouth' in at and 'eye_white_L' in at: m = mid(at['mouth']); J['mouth'] = [round(float(v), 2) for v in m]; J['face'] = round(float(mid(at['eye_white_L'])[1] - m[1]), 2)
    # 体の丸み: 白黒(横 1024)。255 が depthMax
    m = Image.fromarray(np.where(gone, 0, np.asarray(body_)[..., 3]).astype(np.uint8)); z = body_depth(np.asarray(m.resize((W * k, H * k), Image.BILINEAR), np.float32) / 255, top=.8)
    J['depthMax'] = round(float(z.max()), 3); q = cv2.resize(z / max(z.max(), 1e-6), (1024, round(1024 * H / W)), interpolation=cv2.INTER_AREA); Image.fromarray((q * 255).round().astype('uint8')).save(out + '/depth.png')
    if src:
        for f in ('body_rest.png', 'body_rest_legs.png', 'rig.json'):
            if not os.path.exists(f'{src}/{f}'): continue
            if f.endswith('.json') or not gone.any(): shutil.copy(f'{src}/{f}', f'{out}/{f}'); continue
            p = np.asarray(load_png(f'{src}/{f}')).copy(); x, y = (int(round(v)) for v in box[:2]); p[gone[y:y + p.shape[0], x:x + p.shape[1]], 3] = 0; n_, lab, st, _ = cv2.connectedComponentsWithStats((p[..., 3] > 40).astype(np.uint8), connectivity=4); near_ = cv2.dilate(gone.astype(np.uint8), np.ones((9, 9), np.uint8))[y:y + p.shape[0], x:x + p.shape[1]] > 0; small = st[:, 4] < 150; p[(small[lab] | (lab == 0)) & near_, 3] = 0; Image.fromarray(p).save(f'{out}/{f}')
    json.dump(J, open(out + '/arm3d.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); metas(folder)
    print(f"{name}: 袖の終わり {[round(a['sleeveEnd']) for a in J['arms']]}、上腕 {[round(float(np.linalg.norm(np.subtract(a['elbow'], a['shoulder'])))) for a in J['arms']]}、肌 {J['arms'][0]['skin']}・影 {J['arms'][0]['shade']} → {out}")


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'build': build(*sys.argv[2:4])
    elif len(sys.argv) > 1 and sys.argv[1] == 'poses':
        sys.path.insert(0, HERE + '/arm3d'); import poses; poses.write(HERE + '/arm3d/ld_arm3d_poses.json')
    else: print(__doc__)
