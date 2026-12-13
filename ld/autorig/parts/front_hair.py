"""前髪の一束(例: hair_front_1)と、動かさない土台(hair_front_base)の接合域を求める。

前髪の束は上の数 px で透明から不透明へ切り替わり(フェードイン)、土台は同じ高さで不透明から透明へ切り替わる(フェードアウト)。
この重なりを「接合域」とし、次の 2 本の線を列ごとに求める:
  固定線: 土台が十分に見えている(アルファ >= strong)いちばん下の行。ここより上の束は動かさない
  終わりの線: 土台が少しでも見えている(アルファ >= weak)いちばん下の行。固定線からここまでで、動きを 0 から徐々に入れる
土台が束の下に無い列は、束の上端を固定線にする。

座標はキャンバス(全体画像)の px(左上原点、下 +Y)。髪の束ごとのばらつき(位相差)は ID 12 の話なので、ここでは入れない。
"""
from dataclasses import dataclass, field

import numpy as np

from ..mask import PartError, components

VERSION = 1


@dataclass
class Junction:
    x0: int
    x1: int                     # 束のある列の範囲 [x0, x1)
    top: np.ndarray             # 列ごとの束の上端(行)
    strong: np.ndarray          # 列ごとの固定線(行)
    end: np.ndarray             # 列ごとの終わりの線(行)
    tip_y: float                # 束のいちばん下
    pivot: tuple                # 曲げの中心(固定線の中央)
    status: str = 'ready'
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


def _smooth(x, r):
    if r <= 0 or len(x) < 3:
        return np.asarray(x, float)
    k = np.ones(2 * r + 1) / (2 * r + 1)
    return np.convolve(np.pad(np.asarray(x, float), r, mode='edge'), k, mode='valid')


def junction(strand_u8, base_u8, threshold=0.1, strong=0.5, weak=0.1, min_pixels=30):
    s = np.asarray(strand_u8); b = None if base_u8 is None else np.asarray(base_u8)
    if s.ndim != 2 or s.size == 0:
        raise PartError('前髪: 束のアルファが2次元の画像ではありません')
    ms = s.astype(np.float32) / 255.0 > threshold
    if not ms.any():
        raise PartError('前髪: 束に閾値を超える画素がありません(空の画像)')
    lab, sizes = components(ms)
    main_sz = max(sizes)
    if main_sz < min_pixels:
        raise PartError(f'前髪: いちばん大きい絵のかたまりが {main_sz} 画素しかありません(ノイズだけの画像とみなします)')
    warnings = []; status = 'ready'
    # 小さいかたまり(本体の 2% 未満)はノイズとして除く。それ以外は同じ束の別の毛先として残す
    keep = [i + 1 for i, n in enumerate(sizes) if n >= 0.02 * main_sz]
    drop = [n for n in sizes if n < 0.02 * main_sz]
    if drop:
        warnings.append(f'小さい絵のかたまり {len(drop)} 個はノイズとみなしました({drop} 画素)')
    if len(keep) > 1:
        warnings.append(f'束が {len(keep)} 個のかたまりに分かれています(離れた毛先)。同じ動きをさせます')
    ms = np.isin(lab, keep)
    xs = np.flatnonzero(ms.any(0)); x0, x1 = int(xs[0]), int(xs[-1]) + 1
    cols = np.arange(x0, x1)
    top = np.array([np.flatnonzero(ms[:, x])[0] if ms[:, x].any() else -1 for x in cols], float)
    # 束が無い列(かたまりの間)は左右から埋める
    good = top >= 0
    top = np.interp(cols, cols[good], top[good])
    ys = np.flatnonzero(ms.any(1)); tip_y = float(ys[-1] + 1)
    strong_l = top.copy(); end_l = top.copy()
    covered = 0
    if b is None:
        status = 'review'
        warnings.append('土台(hair_front_base)が無いので、束の上端を固定線にしました')
    else:
        if b.shape != s.shape:
            raise PartError(f'前髪: 束 {s.shape} と土台 {b.shape} の大きさが違います(同じキャンバスの画像を渡してください)')
        bf = b.astype(np.float32) / 255.0
        for k, x in enumerate(cols):
            col = ms[:, x]
            st = np.flatnonzero(col & (bf[:, x] >= strong)); wk = np.flatnonzero(col & (bf[:, x] >= weak))
            if len(st):
                strong_l[k] = st[-1] + 1; covered += 1
            if len(wk):
                end_l[k] = max(wk[-1] + 1, strong_l[k])
            else:
                end_l[k] = strong_l[k]
        if covered == 0:
            status = 'review'
            warnings.append('束の下に土台がありません。束の上端を固定線にしました')
    r = max(1, int(round(0.03 * len(cols))))
    strong_s = _smooth(strong_l, r); end_s = np.maximum(_smooth(end_l, r), strong_s)
    L = tip_y - float(np.median(top))
    fixed = float(np.median(strong_s - top))
    if fixed > 0.6 * L:
        status = 'review'
        warnings.append(f'固定域が束の長さの {fixed / L * 100:.0f}% あります。動く部分が短すぎないか見てください')
    pivot = (float((x0 + x1) / 2.0), float(np.interp((x0 + x1) / 2.0, cols + 0.5, strong_s)))
    info = dict(columns=int(len(cols)), columns_over_base=int(covered), length_px=round(L, 2),
                fixed_px_median=round(fixed, 2), fade_px_median=round(float(np.median(end_s - strong_s)), 2),
                fixed_ratio=round(fixed / max(1e-9, L), 4), components=sizes)
    return Junction(x0=x0, x1=x1, top=top, strong=strong_s, end=end_s, tip_y=tip_y, pivot=pivot,
                    status=status, warnings=warnings, info=info)


def bend_field(j, angle_deg, pin='junction'):
    """点 (x, y) → 曲げた後の点。pin='junction': 固定線より上は動かさず、終わりの線まで徐々に動きを入れる。
    pin='top': 束の上端から曲げる(土台を見ない場合)。曲げは固定線の中央を中心にした回転で、下ほど大きく回す。"""
    cols = np.arange(j.x0, j.x1) + 0.5
    th = np.deg2rad(angle_deg)
    if pin == 'junction':
        a_line, b_line, piv = j.strong, j.end, j.pivot
    else:
        a_line = j.top; b_line = j.top + 1.0
        piv = (j.pivot[0], float(np.interp(j.pivot[0], cols, j.top)))

    def f(x, y):
        x = np.asarray(x, float); y = np.asarray(y, float)
        ya = np.interp(x, cols, a_line); yb = np.interp(x, cols, b_line)
        t_len = np.clip((y - ya) / max(1.0, j.tip_y - float(np.median(a_line))), 0, 1)
        u = np.clip((y - ya) / np.maximum(1.0, yb - ya), 0, 1)
        fade = u * u * (3 - 2 * u)
        ang = th * t_len * fade
        dx, dy = x - piv[0], y - piv[1]
        c, s = np.cos(ang), np.sin(ang)
        return piv[0] + c * dx - s * dy, piv[1] + s * dx + c * dy
    return f


def warp_rgba(rgba, fmap, bbox, step=4):
    """bbox(x0, y0, x1, y1) の中を三角形の網で fmap に従って動かして描き直す(最も近い画素を取る)。"""
    H, W = rgba.shape[:2]
    out = np.zeros_like(rgba)
    x0, y0, x1, y1 = bbox
    gx = np.arange(x0, x1 + step, step, dtype=float); gy = np.arange(y0, y1 + step, step, dtype=float)
    GX, GY = np.meshgrid(gx, gy)
    DX, DY = fmap(GX, GY)
    for jj in range(len(gy) - 1):
        for ii in range(len(gx) - 1):
            for tri in (((jj, ii), (jj, ii + 1), (jj + 1, ii + 1)), ((jj, ii), (jj + 1, ii + 1), (jj + 1, ii))):
                src = np.array([[GX[t], GY[t]] for t in tri]); dst = np.array([[DX[t], DY[t]] for t in tri])
                bx0 = int(max(0, np.floor(dst[:, 0].min()))); bx1 = int(min(W, np.ceil(dst[:, 0].max()) + 1))
                by0 = int(max(0, np.floor(dst[:, 1].min()))); by1 = int(min(H, np.ceil(dst[:, 1].max()) + 1))
                if bx1 <= bx0 or by1 <= by0:
                    continue
                M = np.array([[dst[1, 0] - dst[0, 0], dst[2, 0] - dst[0, 0]], [dst[1, 1] - dst[0, 1], dst[2, 1] - dst[0, 1]]])
                if abs(np.linalg.det(M)) < 1e-9:
                    continue
                Mi = np.linalg.inv(M)
                px, py = np.meshgrid(np.arange(bx0, bx1) + 0.5, np.arange(by0, by1) + 0.5)
                l = Mi @ np.stack([px.ravel() - dst[0, 0], py.ravel() - dst[0, 1]])
                ok = (l[0] >= -1e-6) & (l[1] >= -1e-6) & (l[0] + l[1] <= 1 + 1e-6)
                if not ok.any():
                    continue
                sx = src[0, 0] + l[0] * (src[1, 0] - src[0, 0]) + l[1] * (src[2, 0] - src[0, 0])
                sy = src[0, 1] + l[0] * (src[1, 1] - src[0, 1]) + l[1] * (src[2, 1] - src[0, 1])
                sxi = np.clip(np.floor(sx).astype(int), 0, W - 1); syi = np.clip(np.floor(sy).astype(int), 0, H - 1)
                oy = py.ravel().astype(int)[ok]; ox = px.ravel().astype(int)[ok]
                out[oy, ox] = rgba[syi[ok], sxi[ok]]
    return out
