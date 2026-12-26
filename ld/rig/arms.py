"""腕を体の絵から切り離して、肩から先を1本の部品にする(LD_claude/Rig/arms/README.md)。

  python -m rig.arms <キャラのフォルダ> [--parts <Layout と Parts のあるフォルダ>] [--rig <rig フォルダ>] [--unity <Unityプロジェクト>]      (ld/ の中で)

キャラ名で分ける処理は無い。体の絵に描いてある「袖と胴の境目の線」を、腕と胴のすき間の一番上から肩の上まで絵の中でたどって切る。
  1) すき間(透けている所)の一番上を探す  2) そこから肩の外形まで、暗い線・色の境目に沿う道を選ぶ
  3) 線は胴に残し、線のふちの混ざった画素は「線の色と透け」に分け直す(元の姿勢では元の絵と同じに見える)
  4) 胴に隠れている腕の内側を、すぐ下の見えている縁(太さ・線・影の色)から続けて描き足す。胴の後ろに置くので、立ち姿では見えない
切れるのは、腕が胴の後ろを通っていて、すき間が見えている絵だけ。そうでない絵は理由を書いて何もしない。

出力 rig/generated/arms/:  arm_L.png・arm_R.png(手前)、under_L.png・under_R.png(胴の後ろ。描き足しを含む)、body_rest.png(腕を除いた体)、arms.json
座標は元絵の画素(y 下向き)。L/R は画面の左右。
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rig.legs import Layers, runs   # noqa: E402

VERSION = 1
SIDES = {'L': 'Right', 'R': 'Left'}     # 画面の左右 → 骨の左右(キャラ本人)


class No(Exception):
    """この絵では切り離せない(理由つき)"""


def over(top, bot):
    """0〜1 の RGBA(掛けていない色)を重ねる"""
    a = top[..., 3:] + bot[..., 3:] * (1 - top[..., 3:])
    c = top[..., :3] * top[..., 3:] + bot[..., :3] * bot[..., 3:] * (1 - top[..., 3:])
    return np.concatenate([c / np.maximum(a, 1e-6), a], -1)


def lum(c):
    return c[..., 0] * .299 + c[..., 1] * .587 + c[..., 2] * .114


def fill_rgb(img, solid=.98):
    """透けている所へ、一番近い濃い画素の色を伸ばす(縁の計算で背景の色が混ざらないように)"""
    i = ndi.distance_transform_edt(img[..., 3] < solid, return_distances=False, return_indices=True)
    return img[..., :3][i[0], i[1]]


# ================================================================ 境目を探す
def find_gap(M, S, E, w):
    """腕と胴のすき間。行ごとの (腕の内側の端, 胴の端)。外が x の小さい方。すき間の一番上から下へ"""
    rows, y = [], int(E[1] + .1 * w)
    axis = lambda q: S[0] + (E[0] - S[0]) * (q - S[1]) / (E[1] - S[1])
    top = None
    for q in range(int(E[1] + .45 * w), int(S[1]), -1):
        rs = runs(M[q])
        k = next((i for i, r in enumerate(rs) if r[0] - .1 * w <= axis(q) < r[1] + .1 * w), None)
        if k is None or k + 1 >= len(rs):
            if top is not None:
                break
            continue
        a, b = rs[k][1], rs[k + 1][0]
        if rs[k][1] - rs[k][0] > 1.9 * w or b - a > 1.5 * w:
            continue
        rows.append((q, int(a), int(b)))
        top = q
    if len(rows) < .12 * w:
        raise No('腕と胴の間に、すき間が見えていない')
    return np.array(rows[::-1])


def seam_path(rgb, alpha, G, S, w):
    """すき間の一番上 G から、肩の外形まで上へたどる道。行ごとの x"""
    L = lum(rgb)
    s = max(1., w / 60)
    dark = np.clip(ndi.gaussian_filter(L, 4 * s) - ndi.gaussian_filter(L, .6 * s), 0, None)        # まわりより暗い細い線
    grad = np.hypot(ndi.gaussian_filter(L, s, order=(0, 1)), .5 * ndi.gaussian_filter(L, s, order=(1, 0)))     # 色の境目(白い袖と黒い服など)
    f = np.clip(dark / .10, 0, 1) + .6 * np.clip(grad / .12, 0, 1)
    cost = 1 / (.12 + f)
    y1 = int(G[1])
    x0, x1 = int(S[0] - .55 * w), int(max(S[0], G[0]) + 1.1 * w)
    ys = np.arange(y1, max(0, int(S[1] - 1.6 * w)), -1)
    X = np.arange(x0, x1)
    want = S[0] + .15 * w
    D = np.where(np.abs(X - G[0]) <= .03 * w + 1, 0., 1e9)
    back, best = [], None
    for q in ys[1:]:
        c = [D]
        for d in (-1, 1, -2, 2):
            r = np.roll(D, d)
            r[:d] = 1e9 if d > 0 else r[:d]
            if d < 0:
                r[d:] = 1e9
            c.append(r + .35 * abs(d))
        c = np.array(c)
        j = c.argmin(0)
        # すき間と肩を結ぶ線から離れるほど損にする(服の飾りの線へ寄り道しない)
        mid = G[0] + (want - G[0]) * (y1 - q) / max(1., y1 - S[1] + .4 * w)
        D = c.min(0) + cost[q, X] * (1 + 2.5 * np.clip((X - mid) / w - .12, 0, None) + .5 * np.clip((mid - X) / w - .12, 0, None))
        back.append(j)
        out = alpha[q, X] < .5
        e = D + 6 * np.abs(X - want) / w
        e[~out] = 1e9
        k = int(e.argmin())
        if e[k] < 1e8 and (best is None or e[k] < best[0]):
            best = (e[k], len(back) - 1, k)
        D = np.where(out, 1e9, D)
        if out.all():
            break
    if best is None:
        raise No('肩の外形まで、境目をたどれない')
    _, n, k = best
    xs = [X[k]]
    for t in range(n, -1, -1):
        k -= (0, -1, 1, -2, 2)[back[t][k]]
        xs.append(X[k])
    xs = np.array(xs[::-1], float)
    yy = ys[:len(xs)]
    on = f[yy, np.clip(np.round(xs).astype(int), 0, L.shape[1] - 1)]
    return np.stack([ndi.gaussian_filter1d(xs, 1.2 * s), yy], 1), float((on > .35).mean())


def shade_color(px):
    """腕の絵の影の色。明るさで2つに分けた暗い方。差が小さい絵は、少し暗くした色"""
    if len(px) < 20:
        raise No('描き足す色の手がかりが少ない')
    v = lum(px)
    a, b = np.percentile(v, 15), np.percentile(v, 85)
    for _ in range(12):
        z = np.abs(v - a) < np.abs(v - b)
        if z.all() or not z.any():
            break
        a, b = v[z].mean(), v[~z].mean()
    if b - a < .03 or not z.any() or z.all():
        return np.median(px, 0) * .82
    return np.median(px[z], 0)


def bits(a, least):
    """本体から離れた小さなかけら"""
    n, k = ndi.label(a > 0, np.ones((3, 3)))
    c = np.bincount(n.ravel(), minlength=k + 1)
    return (n > 0) & (c[n] < least)


# ================================================================ 切り分けと描き足し
def split(body, whole, S, E, w):
    """canon(外 = x の小さい方)の絵で、1本の腕を切り分ける。
    body: 体の絵 0〜1 RGBA、whole: 体の絵にひじから先を重ねた物。返り値: 体の残り、手前の腕、後ろの腕、調べた事"""
    H, W = body.shape[:2]
    alpha, rgb = body[..., 3], fill_rgb(body)
    gap = find_gap(alpha > .5, S, E, w)
    G = np.array([(gap[0, 1] + gap[0, 2]) / 2, gap[0, 0]], float)
    path, on = seam_path(rgb, alpha, (gap[0, 2] + .02 * w, gap[0, 0]), S, w)
    if on < .75:
        raise No('袖と胴の境目の線が、途中で見えなくなっている(線に乗っている割合 %.2f)' % on)
    if len(path) < .5 * w:
        raise No('境目の線が短すぎる')
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    # 行ごとの境目の x。道より上は胴、すき間より下はすき間の真ん中
    cut = np.full(H, -1.)
    cut[path[:, 1].astype(int)] = path[:, 0]
    cut[gap[:, 0]] = (gap[:, 1] + gap[:, 2]) / 2
    last = gap[-1]
    slope = np.polyfit(gap[:, 0], (gap[:, 1] + gap[:, 2]) / 2, 1)[0]
    q = np.arange(last[0] + 1, H)
    cut[q] = (last[1] + last[2]) / 2 + np.clip(slope, -.6, .1) * (q - last[0])
    low = E[1] + 1.2 * w                                    # 体の絵の腕はひじの下まで
    side = (xx < cut[:, None]) & (yy < low)
    # 境目の道を細かい点にして、画素ごとの距離と一番近い所を測る
    k = np.arange(len(path))
    kk = np.linspace(0, len(path) - 1, len(path) * 5)
    fine = np.stack([np.interp(kk, k, path[:, 0]), np.interp(kk, k, path[:, 1])], 1)
    d, near = cKDTree(fine).query(np.stack([xx.ravel(), yy.ravel()], 1), distance_upper_bound=.5 * w)
    d, at = np.minimum(d, .5 * w).reshape(H, W), np.round(kk[np.minimum(near, len(kk) - 1)]).astype(int).reshape(H, W)
    # 肩の先の角は胴に残す(腕を上げた時に、腕の角が肩の上へ突き出ない)
    #   袖と胴の色が違う服(ベストなど)では、袖の色のかけらが胴に残るので、角も腕に入れる
    e = np.hypot(xx - path[-1, 0], yy - path[-1, 1])
    z = (e > .08 * w) & (e < .4 * w) & (alpha > .98) & (yy > path[-1, 1])
    a, b = z & side, z & ~side
    if a.sum() > 9 and b.sum() > 9 and np.linalg.norm(np.median(rgb[a], 0) - np.median(rgb[b], 0)) < .15:
        side &= e > .10 * w
    # 線は胴に残す。線のふちの混ざった画素を、線の色と透けに分ける
    h = max(2.5, .05 * w)
    band = side & (d < h) & (yy <= G[1] + 1) & (alpha > 0)
    deep = side & (d >= h) & (alpha > .98)
    i = ndi.distance_transform_edt(~deep, return_distances=False, return_indices=True)
    F = rgb[i[0], i[1]]
    # 線の色: 道のすぐ横で一番暗い色を、道に沿ってならす
    L = lum(rgb)
    col = np.zeros((len(path), 3))
    for q, (x, y) in enumerate(path):
        x, y, r = int(round(x)), int(round(y)), 2
        z = L[max(y - r, 0):y + r + 1, max(x - r, 0):x + r + 1]
        a, b = np.unravel_index(z.argmin(), z.shape)
        col[q] = rgb[max(y - r, 0) + a, max(x - r, 0) + b]
    col = ndi.gaussian_filter1d(col, .05 * w, axis=0, mode='nearest')
    B = col[at]
    v = B - F
    m = np.clip(((rgb - F) * v).sum(-1) / np.maximum((v * v).sum(-1), 1e-4), 0, 1)
    m = np.where(band, m, 0) * (np.linalg.norm(v, axis=-1) > .06)
    # 線の濃さを、道に沿ってならす(袖のしわなどが線に混ざって、ふちが毛羽立たないように)
    dk = np.floor(d * 2).astype(int)
    nb = int(h * 2) + 2
    T = np.zeros((len(path), nb))
    win = max(3, int(.12 * w))
    for q in range(nb):
        z = band & (dk == q)
        v1 = [[] for _ in range(len(path))]
        for k, g1 in zip(at[z], m[z]):
            v1[k].append(g1)
        for k in range(len(path)):
            c = [g1 for r1 in v1[max(0, k - win):k + win + 1] for g1 in r1]
            T[k, q] = np.median(c) if c else (T[k, q - 1] if q else 1)
    T = np.minimum.accumulate(T, 1)
    m = np.where(band, ndi.map_coordinates(T, [at.astype(float), np.clip(d * 2 - .5, 0, nb - 1)], order=1, mode='nearest'), 0)
    hw = max(.5, float(np.median((T > .5).sum(1))) / 2)
    m[m < .06] = 0
    rest = body.copy()
    rest[side] = 0
    rest[band] = np.concatenate([B[band], (m * alpha)[band][:, None]], 1)
    # すき間の一番上: 腕の線と胴の線が1つに重なった角が、胴に小さなとげで残る。胴の縁を上の道から下の縁へなめらかにつなぐ
    j = gap[:, 0] < G[1] + .35 * w
    ey = np.concatenate([path[::-1, 1], gap[j, 0][1:]])
    ex = ndi.gaussian_filter1d(np.concatenate([path[::-1, 0], gap[j, 2][1:] + hw]), .06 * w, mode='nearest')
    lim = np.full(H, -1e6)
    j = (ey >= G[1] - .1 * w) & (ey < G[1] + .3 * w)
    lim[ey[j].astype(int)] = ex[j] - hw - .4
    rest[..., 3] *= np.clip(xx - lim[:, None] + .5, 0, 1)
    # 腕(ひじから先も入れた1本)
    arm_in = side | ((whole[..., 3] > 0) & (body[..., 3] < .02) & (yy > E[1])) | (np.abs(whole - body).max(-1) > .004)
    full = np.where(arm_in[..., None], whole, 0)
    full[band] = np.concatenate([F[band], alpha[band][:, None]], 1)
    front = full.copy()
    front[..., 3] *= np.where(band, np.clip(d - hw - .5, 0, 1), 1)
    info0 = dict(d=d, hw=hw, band=band)
    full, front = [np.where(bits(a[..., 3], .02 * w * w)[..., None], 0, a) for a in (full, front)]
    rest = np.where(bits(rest[..., 3], .02 * w * w)[..., None], 0, rest)
    P = pivot(full, S, E, w, path[-1])
    under, info = extend(full, front, rest, P, E, w, gap, path, side, h, info0)
    # 肩の付け根のあたりは、手前に描かない(胴の後ろにあるので立ち姿は同じ。腕を上げた時に、袖の端が胴の上へ乗らない)
    u = (np.array(E) - P) / np.hypot(*(np.array(E) - P))
    front[..., 3] *= np.clip((xx - P[0]) * u[0] + (yy - P[1]) * u[1] - .25 * w, 0, 1)
    # 縁の薄い画素は手前の絵だけに置く(2枚重ねて濃くならないように)
    thin = (front[..., 3] > 0) & (front[..., 3] < .995) & (full[..., 3] < .995) & (front[..., 3] > .9 * full[..., 3])
    under[thin, 3] = 0
    info.update(shoulder=[float(P[0]), float(P[1])], on=round(on, 3), gap=[float(G[0]), float(G[1])], path=path)
    return rest, front, under, info


def outer_edge(full, S, E, w, t0, t1):
    """上腕の外側の縁: 骨の線からの距離(外が負)の真ん中の値"""
    u = (E - S) / np.hypot(*(E - S))
    v = []
    for t in np.arange(t0, t1, 1.5):
        for o in np.arange(0, 1.4 * w, .5):
            x, y = S + u * t + np.array([-u[1], u[0]]) * o
            if full[int(round(y)), int(round(x)), 3] < .5:
                v.append(o)
                break
    return float(np.median(v)) if len(v) > 5 else .42 * w


def pivot(full, S, E, w, T):
    """肩の回る点。上腕の外側の縁が、どの角度でも肩の先 T を通るように、肩の先からの距離を上腕の外側の太さにそろえる"""
    S, E = np.array(S, float), np.array(E, float)
    P = S.copy()
    for _ in range(4):
        R = outer_edge(full, P, E, w, .15 * w, .9 * w)
        dx = P[0] - T[0]
        if abs(dx) >= R:
            break
        P[1] = np.clip(T[1] + math.sqrt(R * R - dx * dx), S[1] - .3 * w, S[1] + .3 * w)
    return P


def extend(full, front, rest, S, E, w, gap, path, side, h, near):
    """胴に隠れている腕の内側と肩を、見えている所から続けて描き足す"""
    H, W = full.shape[:2]
    S, E = np.array(S, float), np.array(E, float)
    u = (E - S) / np.hypot(*(E - S))
    n = np.array([u[1], -u[0]])                             # 体の側
    if n[0] < 0:
        n = -n
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    t = (xx - S[0]) * u[0] + (yy - S[1]) * u[1]
    o = (xx - S[0]) * n[0] + (yy - S[1]) * n[1]
    # 見えている内側の縁(すき間の横)
    g = gap[:max(6, int(.6 * w))]
    gt = (g[:, 1] - S[0]) * u[0] + (g[:, 0] - S[1]) * u[1]
    go = (g[:, 1] - S[0]) * n[0] + (g[:, 0] - S[1]) * n[1]
    k = np.clip(-np.polyfit(gt, go, 1)[0], -.02, .10) if len(g) > 12 else .04
    tG, oG = gt[0], float(np.median(go[:8]) + k * (np.median(gt[:8]) - gt[0]))
    inner = lambda q: oG + k * np.clip(tG - q, 0, None)
    # 外側の縁: 描かれている所はそのまま。無い所(飾りの下など)は続ける
    A = full[..., 3] > .5
    top = path[-1]
    tE = (top[0] - S[0]) * u[0] + (top[1] - S[1]) * u[1]
    edge = [(q, o[A & (np.abs(t - q) < 1)].min()) for q in np.arange(max(tE, 0) + 2, max(tE, 0) + .8 * w, 2) if (A & (np.abs(t - q) < 1)).any()]
    outer = float(np.median([e[1] for e in edge[:12]])) if edge else -oG
    # 形: 肩は丸い端
    R0 = inner(0.)
    Ro = min(-outer if outer < 0 else R0, R0)              # 肩の上へ回ってくる側は、外側の太さの円より外へ出さない
    ang = np.arctan2(-t, o) / (math.pi / 2)                # 0 = 体の側、1 = 骨の先
    Rt = np.where(t < 0, R0 + (Ro - R0) * np.clip(ang * 1.5, 0, 1), R0)
    shape_d = np.minimum(inner(t) - o, np.where(t < 0, Rt - np.hypot(t, o), 1e6))
    shape_d = np.where(t < max(tE, 0) + 2, np.minimum(shape_d, o - outer), shape_d)
    ext = (shape_d > -.5) & (t < tG + 2) & (t > -R0) & ~A
    solid = rest[..., 3] > .97
    ext &= solid                                            # 立ち姿で胴に隠れる所だけ
    # 色: 腕の絵の影の色1色。上げた腕の下側に付く影として、切り口の線がそのまま影の形になる
    L = lum(full)
    lw = ndi.gaussian_filter(np.where(A, L, 0), .08 * w) / np.maximum(ndi.gaussian_filter(A.astype(np.float32), .08 * w), 1e-3)
    cutd = ndi.distance_transform_edt(~ext)
    fill = shade_color(full[A & (L > lw - .06) & (t < tG + .3 * w) & (cutd < .8 * w)][:, :3])
    # 線: 見えている内側の縁の、縁からの距離ごとの暗さを写す
    prof = []
    for q, a, _ in g[2:]:
        prof.append(full[int(q), max(a - 9, 0):a][::-1, :3])
    prof = np.median(np.array([p for p in prof if len(p) == 9]), 0)
    base = np.median(prof[6:], 0)
    lin = prof[lum(prof).argmin()]
    wt = np.clip((lum(base[None]) - lum(prof)) / max(float(lum(base[None])[0] - lum(lin[None])[0]), 1e-3), 0, 1)
    wt[int(wt.argmin()):] = 0
    wt[:int(np.argmax(wt))] = 1
    dd = np.clip(shape_d, 0, 8)
    ww = np.interp(dd, np.arange(9), wt)
    col = fill * (1 - ww[..., None]) + lin * ww[..., None]
    # すき間の一番上は、腕の線と胴の線が重なっていた所。続きの線が途切れないように、腕の縁に線を通す
    gs = ndi.gaussian_filter1d(go.astype(float), .04 * w, mode='nearest')
    edge_o = np.where(t < tG, inner(t), np.interp(t, gt, gs))
    lwid = max(1.2, float((wt > .5).sum()))
    z = (t > tG - .06 * w) & (t < tG + .16 * w) & (full[..., 3] > 0)
    k = np.where(z, np.clip(o - edge_o + lwid, 0, 1), 0)[..., None]
    for a in (full, front):
        a[..., :3] = a[..., :3] * (1 - k) + lin * k
    under = full.copy()
    k = np.where(near['band'], np.clip(near['hw'] + 1 - near['d'], 0, 1), 0)[..., None]      # 影の形のふちをなめらかに
    under[..., :3] = under[..., :3] * (1 - k) + fill * k
    e = ext
    under[e] = np.concatenate([col[e], np.clip(shape_d + .5, 0, 1)[e][:, None]], 1)
    # 切り口の画素(線だった所)も、続きの色で埋める
    hole = (under[..., 3] < .99) & ndi.binary_closing(under[..., 3] > .9, iterations=int(h) + 1) & (rest[..., 3] > .02)
    i = ndi.distance_transform_edt(under[..., 3] < .99, return_distances=False, return_indices=True)
    under[hole] = np.concatenate([under[i[0], i[1]][hole][:, :3], np.ones((hole.sum(), 1))], 1)
    return under, dict(width=[round(outer, 2), round(oG, 2)], ext=int(e.sum()))


def separate(ly, rig):
    """1体分。返り値: 体の残り(全体の大きさ)、腕の一覧、できなかった理由"""
    B = {b['name']: b for b in rig['bones']}
    get = lambda n: ly.canvas(ly.get(n)).astype(np.float32) / 255 if ly.get(n) else None
    body = get('body')
    arms, why = [], {}
    for sd, bn in SIDES.items():
        if bn + 'UpperArm' not in B or bn + 'LowerArm' not in B:
            why[sd] = '腕の骨が無い'
            continue
        fore = get('forearm_' + sd)
        if fore is None:
            why[sd] = 'ひじから先の絵が無い(袖の先が描かれていない)'
            continue
        m = sd == 'R'
        fl = (lambda a: a[:, ::-1]) if m else (lambda a: a)
        fx = lambda p: (ly.W - p[0], p[1]) if m else (p[0], p[1])
        U, F = B[bn + 'UpperArm'], B[bn + 'LowerArm']
        try:
            rest, front, under, info = split(fl(body), over(fl(fore), fl(body)), fx(U['head']), fx(U['tail']), U['width'])
        except No as e:
            why[sd] = str(e)
            continue
        body = fl(rest)
        info['path'] = np.array([fx(p) for p in info['path']])
        info['gap'] = list(fx(info['gap']))
        info['shoulder'] = list(fx(info['shoulder']))
        arms.append(dict(id=sd, bone=bn, front=fl(front), under=fl(under), info=info))
    return body, arms, why


# ================================================================ 書き出し
def save(a, box, f):
    x0, y0, x1, y1 = box
    a = a[y0:y1, x0:x1].copy()
    a[..., :3] = fill_rgb(a, .02)                           # 透けた所にも縁の色を入れておく(ふちに黒が出ない)
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(f)


def write(parts, rig_dir, out):
    ly, rig = Layers(parts), json.load(open(os.path.join(rig_dir, 'rig.json'), encoding='utf-8'))
    rest, arms, why = separate(ly, rig)
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith('.png'):
            os.remove(os.path.join(out, f))
    B, it = {b['name']: b for b in rig['bones']}, ly.get('body')
    J = dict(version=VERSION, name=rig['name'], image=[ly.W, ly.H], arms=[], failed=why)
    if arms:
        x, y, h, w = it['x'], it['y'], *it['im'].shape[:2]
        save(rest, (x, y, x + w, y + h), os.path.join(out, 'body_rest.png'))
        J['body'] = dict(box=[x, y, w, h], order=it['order'])
        legs = os.path.join(rig_dir, 'generated', 'legs', 'body_rest.png')      # 脚を分けた体からも、腕を除く
        if os.path.exists(legs):
            q = np.asarray(Image.open(legs).convert('RGBA')).astype(np.float32) / 255
            r = rest[y:y + h, x:x + w]
            was = ly.canvas(it)[y:y + h, x:x + w].astype(np.float32) / 255
            if q.shape == r.shape:
                ch = np.abs(was - r).max(-1) > .002
                q = np.where(ch[..., None], r, q)
                save(q, (0, 0, w, h), os.path.join(out, 'body_rest_legs.png'))
    for a in arms:
        m = a['id'] == 'R'                                  # 右側は、外が左になるように反転した絵で入れる(部品を x -1 で置く)
        full, front = (a['under'], a['front']) if not m else (a['under'][:, ::-1], a['front'][:, ::-1])
        soft = front[..., 3] > full[..., 3]
        full = np.where(soft[..., None], front, full)       # 形を測る絵: 縁の薄い画素も入れる
        ys, xs = np.nonzero(full[..., 3] > 0)
        p = 14                                              # 重なりの線に使う余白
        box = (max(xs.min() - p, 0), max(ys.min() - p, 0), min(xs.max() + p + 1, ly.W), min(ys.max() + p + 1, ly.H))
        save(full, box, os.path.join(out, 'arm_%s.png' % a['id']))
        save(front, box, os.path.join(out, 'front_%s.png' % a['id']))
        fx = lambda q: [round(float(ly.W - q[0] if m else q[0]), 2), round(float(q[1]), 2)]
        U, F, K = B[a['bone'] + 'UpperArm'], B[a['bone'] + 'LowerArm'], B[a['bone'] + 'Hand']
        J['arms'].append(dict(id=a['id'], bone=a['bone'], mirror=m, topLeft=[int(box[0]), int(box[1])], size=[int(box[2] - box[0]), int(box[3] - box[1])], shoulder=fx(a['info']['shoulder']), elbow=fx(U['tail']),
                              wrist=fx(F['tail']), hand=fx([(K['head'][0] + K['tail'][0]) / 2, (K['head'][1] + K['tail'][1]) / 2]), width=U['width'], on=a['info']['on']))
    # 肩の回る点をそろえた骨の表(全身リグは腕を切り離した時、こちらを使う)
    for a in arms:
        for n, k in ((a['bone'] + 'UpperArm', 'head'), (a['bone'] + 'Shoulder', 'tail')):
            if n in B:
                B[n][k] = [round(float(q), 1) for q in a['info']['shoulder']]
    if arms:
        json.dump(rig, open(os.path.join(out, 'rig.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(J, open(os.path.join(out, 'arms.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for a in J['arms']:
        print('%s 画面%s の腕: 切り離した(境目の線に乗った割合 %.2f)' % (J['name'], '左' if a['id'] == 'L' else '右', a['on']))
    for k, v in why.items():
        print('%s 画面%s の腕: 切り離せない。%s' % (J['name'], '左' if k == 'L' else '右', v))
    return J


def main(argv):
    a, opt = list(argv), {}
    for k in ('--parts', '--rig', '--out'):
        if k in a:
            i = a.index(k)
            opt[k[2:]] = a[i + 1]
            del a[i:i + 2]
    if len(a) != 1:
        raise SystemExit(__doc__)
    d = a[0]
    parts = opt.get('parts') or os.path.join(d, 'out', 'unity')
    if not os.path.exists(os.path.join(parts, 'Layout', 'rough_layout.json')):
        raise SystemExit(f'{d}: 組み立てた部品(out/unity)がまだ無い。先に python ld.py build')
    rig = opt.get('rig') or os.path.join(d, 'rig')
    write(parts, rig, opt.get('out') or os.path.join(rig, 'generated', 'arms'))


if __name__ == '__main__':
    main(sys.argv[1:])
