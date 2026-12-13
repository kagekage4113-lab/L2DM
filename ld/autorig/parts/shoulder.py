"""肩に掛かる布(振り分けの SHOULDER。白い肩掛け、ケープ、マントなど)の形を読み、肩の固定区間と、左右の自由端、
格子を作る(ロードマップ ID 16)。

キャラ名や部品名では分けない。絵の形だけで決める:
  1. 布が左右の何枚かに分かれていれば(前の打ち合わせが開いている等)、一枚ずつ扱う。
  2. 肩の固定区間: 各一枚の上の輪郭のうち、いちばん高い所から左右へ、傾きが slope_max(既定 1 = 45 度)より
     ゆるい間。肩の線は曲がっていてよい(上の輪郭をそのままなぞる)。傾きが急になった所から先は、垂れ下がる横の縁。
     スカートの腰のように「上の数行を水平な帯で止める」のではない(企画書の「腰固定の流用」を避ける)。
  3. 固定の厚み: ld_rig の anchor の高さから(無ければ高さの 8%)。肩の輪郭からこの厚みだけ下までを固定。
  4. 自由端: 固定区間の両端から下へたどった左右の輪郭の下端。全体の中心(anchor の x、無ければ布全体の中央)に
     近い方を「内側の端」、遠い方を「外側の端」と呼ぶ。
  5. 格子: 上の辺 = 肩の固定線、下の辺 = 裾、左右の辺 = 布の輪郭 の 4 本から Coons 面で作る(スカートと同じ作り方)。
     上の 2 行(肩の輪郭と固定線)を固定。透明な所をまたぐつなぎは切る。
肩の固定区間がはっきりしないとき(平らな所が短い、anchor の高さが合わない)は review にし、
fixed_override で固定区間の x の範囲を手で渡せる。

返す座標はすべて画像ローカル(左上原点、右 +X、下 +Y、px)。
"""
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from ..mask import PartError, components
from .skirt import _smooth, _movmin, _at, _dilate, _inside_ratio, _inside_pt

VERSION = 1


@dataclass
class Panel:
    index: int
    bbox: tuple                     # (x0, y0, x1, y1)
    shoulder: np.ndarray            # (K, 2) 肩の輪郭(固定区間の上の縁)
    fixed: np.ndarray               # (K, 2) 肩の固定線(輪郭から band だけ下)
    fixed_x: tuple                  # 固定区間の x の範囲
    left: np.ndarray                # (K, 2) 左の縁(固定線の左端 → 左の自由端)
    right: np.ndarray
    hem: np.ndarray                 # (K, 2) 裾
    ends: dict                      # {'left': (x, y), 'right': (x, y)}
    inner: str                      # 'left' / 'right' / ''(布が中心をまたぐ一枚なら両方とも外側)
    grid: np.ndarray                # (R+2, C+1, 2) 行 0 = 肩の輪郭、行 1 = 固定線、最後の行 = 裾
    fixed_rows: int
    links: list
    cut_links: list
    info: dict = field(default_factory=dict)


@dataclass
class ShoulderResult:
    width: int
    height: int
    threshold: float
    band: float
    center_x: float
    panels: list
    status: str = 'ready'
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


def _runs(ok):
    """True が続く区間 [(start, end)](end を含む)"""
    out, s = [], None
    for i, v in enumerate(ok):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append((s, i - 1)); s = None
    if s is not None:
        out.append((s, len(ok) - 1))
    return out


def _panel(m, k, band, center_x, cols, rows, slope_max, min_fixed, inset, link_inside, hem_window, fixed_override, warnings):
    H, W = m.shape
    ys = np.flatnonzero(m.any(1)); t0, t1 = int(ys[0]), int(ys[-1])
    xs = np.flatnonzero(m.any(0)); x0, x1 = int(xs[0]), int(xs[-1])
    L0, Wm = t1 - t0 + 1, x1 - x0 + 1
    cols_x = np.arange(x0, x1 + 1)
    topc = np.array([np.flatnonzero(m[:, x])[0] if m[:, x].any() else t1 for x in cols_x], float)
    botc = np.array([np.flatnonzero(m[:, x])[-1] + 1 if m[:, x].any() else t0 for x in cols_x], float)
    rws = np.arange(t0, t1 + 1)
    lo = np.array([np.flatnonzero(m[y])[0] if m[y].any() else -1 for y in rws], float)
    hi = np.array([np.flatnonzero(m[y])[-1] + 1 if m[y].any() else -1 for y in rws], float)
    for i in range(len(rws)):
        if lo[i] < 0:
            lo[i], hi[i] = lo[i - 1], hi[i - 1]
    review = []
    # 肩の固定区間: 上の輪郭の傾きがゆるい所。いちばん高い所を含む区間
    sw = max(1, int(round(0.02 * Wm)))
    ts = _smooth(topc, sw)
    slope = np.abs(np.gradient(ts))
    flat = slope <= slope_max
    if fixed_override is not None:
        fa = int(np.clip(round(fixed_override[0] - x0), 0, Wm - 1)); fb = int(np.clip(round(fixed_override[1] - x0), 0, Wm - 1))
        how = 'manual'
    else:
        top_cols = np.flatnonzero(topc <= topc.min() + 0.5)
        runs = [r for r in _runs(flat) if any(r[0] <= c <= r[1] for c in top_cols)]
        if not runs:
            runs = [max(_runs(flat) or [(int(top_cols[0]), int(top_cols[0]))], key=lambda r: r[1] - r[0])]
        fa, fb = max(runs, key=lambda r: r[1] - r[0])
        how = 'auto'
        if (fb - fa + 1) < min_fixed * Wm:
            review.append(f'一枚目 {k}: 肩の平らな所が横幅の {100*(fb-fa+1)/Wm:.0f}% しかありません。肩の固定区間を手で指定してください(fixed_override)')
    sx = cols_x[fa:fb + 1] + 0.5
    sy = ts[fa:fb + 1]
    # 端の 1 列は横の縁の角にかかるので、輪郭の生の値で絵の中に入れる
    shoulder = np.stack([sx, np.maximum(sy, topc[fa:fb + 1]) + inset * 0.5], 1)
    fixed = shoulder + np.array([0.0, band])
    # 固定線の端が絵の外なら、絵の中に入るまで内へ寄せる
    for e, step in ((0, 1), (-1, -1)):
        for _ in range(int(Wm)):
            if _inside_pt(m, fixed[e]) and _inside_pt(m, fixed[e] + (inset * step, 0.0)):
                break
            fixed[e, 0] += step
    fl, fr = fixed[0], fixed[-1]

    def row_at(y):
        return int(np.clip(round(y - t0), 0, len(rws) - 1))
    sr = max(1, int(round(0.02 * L0)))
    lo_s, hi_s = _smooth(lo, sr) + inset, _smooth(hi, sr) - inset
    il0, ir0 = row_at(fl[1]), row_at(fr[1])
    # 左右の縁: 固定線の端から、いちばん外へ張り出した行まで(同じなら最初の行。0.01 px 以内は同じとみなす)
    il = int(np.flatnonzero(lo_s[il0:] <= lo_s[il0:].min() + 1e-2)[-1]) + il0
    ir = int(np.flatnonzero(hi_s[ir0:] >= hi_s[ir0:].max() - 1e-2)[-1]) + ir0
    # 張り出しが固定線の高さのまま(下へ向かって細くなる布)なら、縁の一番下の行まで
    if il - il0 < 2:
        il = len(rws) - 1
    if ir - ir0 < 2:
        ir = len(rws) - 1
    left = np.stack([np.minimum(lo_s[il0:il + 1], fl[0]) if il0 == 0 else lo_s[il0:il + 1], rws[il0:il + 1] + 0.5], 1)
    right = np.stack([hi_s[ir0:ir + 1], rws[ir0:ir + 1] + 0.5], 1)
    left[0] = fl; right[0] = fr
    if len(left) < 2 or len(right) < 2:
        raise PartError(f'肩の布: 一枚目 {k} の固定線より下の縁が取れません(形が小さすぎます)')
    hw = max(1, int(round(hem_window * Wm)))
    hem_y = _smooth(_movmin(botc, hw), max(1, hw // 2)) - inset
    hx = np.linspace(left[-1, 0], right[-1, 0], 96)
    hem = np.stack([hx, np.interp(hx, cols_x + 0.5, hem_y)], 1)
    hem[0] = left[-1]; hem[-1] = right[-1]
    # Coons 面
    C, R = int(cols), int(rows)
    u = np.linspace(0, 1, C + 1); v = np.linspace(0, 1, R + 1)
    T = _at(fixed, u); B = _at(hem, u); Lc = _at(left, v); Rc = _at(right, v)
    P00, P10, P01, P11 = T[0], T[-1], B[0], B[-1]
    G = np.zeros((R + 1, C + 1, 2))
    for j, vv in enumerate(v):
        for i, uu in enumerate(u):
            G[j, i] = ((1 - vv) * T[i] + vv * B[i] + (1 - uu) * Lc[j] + uu * Rc[j]
                       - ((1 - uu) * (1 - vv) * P00 + uu * (1 - vv) * P10 + (1 - uu) * vv * P01 + uu * vv * P11))
    top_edge = _at(shoulder, u)
    top_edge[:, 1] = np.minimum(top_edge[:, 1], G[0, :, 1] - 1.0)
    top_edge[:, 0] = G[0, :, 0]
    grid = np.concatenate([top_edge[None], G], 0)
    # つなぎ(スカートと同じ判定)
    md = _dilate(m, 1)
    links, cut = [], []
    nr, nc = grid.shape[:2]
    for j in range(nr):
        for i in range(nc):
            for (jj, ii, kind) in ((j, i + 1, 'h'), (j + 1, i, 'v')):
                if jj >= nr or ii >= nc:
                    continue
                outer = (kind == 'v' and i in (0, nc - 1)) or (kind == 'h' and j in (0, nr - 1))
                need = 0.5 if outer else link_inside
                r_in = _inside_ratio(md if outer else m, grid[j, i], grid[jj, ii])
                (links if r_in >= need else cut).append(((j, i), (jj, ii), kind) if r_in >= need else ((j, i), (jj, ii), kind, round(r_in, 3)))
    gx = np.clip(np.floor(grid[..., 0]).astype(int), 0, W - 1); gy = np.clip(np.floor(grid[..., 1]).astype(int), 0, H - 1)
    outside = int((~md[gy, gx]).sum())
    areas = []
    for j in range(nr - 1):
        for i in range(nc - 1):
            q = np.array([grid[j, i], grid[j, i + 1], grid[j + 1, i + 1], grid[j + 1, i]])
            areas.append(0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]))
    areas = np.array(areas)
    flipped = int((areas <= 0).sum()) if np.median(areas) > 0 else int((areas >= 0).sum())
    outline = np.concatenate([grid[0], grid[1:, -1], grid[-1, ::-1], grid[::-1, 0][1:]], 0)
    img = Image.new('L', (W, H), 0); ImageDraw.Draw(img).polygon([tuple(p) for p in outline], fill=1)
    poly = np.asarray(img, bool)
    cover = float((poly & m).sum() / max(1, m.sum()))
    if outside:
        review.append(f'一枚目 {k}: 格子の点が絵の外に {outside} 個あります')
    if flipped:
        review.append(f'一枚目 {k}: 裏返った四角形が {flipped} 個あります')
    if cover < 0.9:
        review.append(f'一枚目 {k}: 格子が絵の {cover*100:.1f}% しか覆っていません')
    ends = {'left': tuple(float(v_) for v_ in left[-1]), 'right': tuple(float(v_) for v_ in right[-1])}
    mid = 0.5 * (x0 + x1 + 1)
    if x0 < center_x < x1 + 1 and abs(mid - center_x) < 0.25 * Wm:
        inner = ''                  # 中心をまたぐ一枚: 両端とも外側
    else:
        inner = 'right' if mid < center_x else 'left'
    warnings += review
    info = dict(bbox=[x0, t0, x1 + 1, t1 + 1], fixed_x=[round(float(fixed[0, 0]), 1), round(float(fixed[-1, 0]), 1)],
                fixed_share=round(float(fixed[-1, 0] - fixed[0, 0]) / Wm, 3), fixed_how=how,
                ends={kk: [round(v_, 1) for v_ in vv] for kk, vv in ends.items()}, inner=inner or '(中心をまたぐ一枚: 両端とも外側)',
                vertices=int(nr * nc), vertices_outside=outside, links=len(links), cut_links=len(cut), flipped_quads=flipped,
                cover_ratio=round(cover, 4), min_quad_area=round(float(np.abs(areas).min()), 2))
    return Panel(index=k, bbox=(x0, t0, x1 + 1, t1 + 1), shoulder=shoulder, fixed=fixed,
                 fixed_x=(float(fixed[0, 0]), float(fixed[-1, 0])), left=left, right=right, hem=hem, ends=ends, inner=inner,
                 grid=grid, fixed_rows=2, links=links, cut_links=cut, info=info), bool(review)


def analyze(alpha_u8, threshold=0.1, anchor_img=None, cols=6, rows=5, min_pixels=50, band=None, piece_share=0.1,
            slope_max=1.0, min_fixed=0.2, inset=1.5, link_inside=0.85, hem_window=0.03, fixed_override=None):
    """alpha_u8: 切り抜きのアルファ(uint8)。anchor_img: ld_rig の sway.anchor(画像ローカル、任意)。
    piece_share: 一番大きい一枚に対して、この割合以上の大きさのかたまりを別の一枚として扱う(小さいものは使わない)。
    slope_max: 肩とみなす上の輪郭の傾き(縦 ÷ 横)の上限。min_fixed: 肩の固定区間が横幅のこの割合より短いと review。
    fixed_override: {一枚目の番号: (x の始め, x の終わり)} 肩の固定区間を手で指定する(画像ローカル px)。"""
    a = np.asarray(alpha_u8)
    if a.ndim != 2 or a.size == 0:
        raise PartError('肩の布: アルファが2次元の画像ではありません')
    H, W = a.shape
    mask_all = a.astype(np.float32) / 255.0 > threshold
    if not mask_all.any():
        raise PartError(f'肩の布: 閾値 {threshold} を超える画素がありません(空の画像)')
    lab, sizes = components(mask_all)
    big = max(sizes)
    if big < min_pixels:
        raise PartError(f'肩の布: いちばん大きい絵のかたまりが {big} 画素しかありません')
    keep = [i + 1 for i, s in enumerate(sizes) if s >= max(min_pixels, piece_share * big)]
    small = sorted([s for i, s in enumerate(sizes) if i + 1 not in keep], reverse=True)
    warnings = []
    if small:
        warnings.append(f'小さな絵のかたまりが {len(small)} 個あります({small[:5]} 画素)。格子には使いません')
    # 左から順に一枚目、二枚目…
    keep.sort(key=lambda l: np.flatnonzero((lab == l).any(0))[0])
    allx = np.flatnonzero(np.isin(lab, keep).any(0))
    ally = np.flatnonzero(np.isin(lab, keep).any(1))
    top = int(ally[0]); L0 = int(ally[-1]) - top + 1
    center_x = float(anchor_img[0]) if anchor_img is not None else 0.5 * (allx[0] + allx[-1] + 1)
    status = 'ready'
    if band is None:
        band = 0.08 * L0
        if anchor_img is not None:
            b_ = float(anchor_img[1]) - top
            if 2.0 <= b_ <= 0.3 * L0:
                band = b_
            else:
                status = 'review'
                warnings.append(f'anchor の高さから求めた固定の厚み {b_:.1f} px が範囲外(2 px〜高さの 30%)なので、高さの 8% にしました。肩の位置を確かめてください')
    band = float(band)
    panels = []
    for k, l in enumerate(keep):
        p, rv = _panel(lab == l, k, band, center_x, cols, rows, slope_max, min_fixed, inset, link_inside, hem_window,
                       (fixed_override or {}).get(k), warnings)
        panels.append(p)
        if rv:
            status = 'review'
    info = dict(components=sizes, panels=len(panels), band=round(band, 2), center_x=round(center_x, 2),
                panel_info=[p.info for p in panels])
    return ShoulderResult(width=W, height=H, threshold=threshold, band=band, center_x=center_x, panels=panels,
                          status=status, warnings=warnings, info=info)
