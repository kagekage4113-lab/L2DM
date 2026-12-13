"""スカート(腰の帯 + 裾へ広がる布)の形を読み、腰の固定帯と、左右の輪郭から裾へ広がる格子を作る。

髪とは別の処理(枝分かれの判定や、束ごとのばらつきは入れない)。キャラ名では分岐しない。
腰は ld_rig の anchor に近い方の端とする(無ければ上)。帯の太さは anchor の高さから決める(無ければ高さの 8%)。

格子: 上の辺 = 腰の固定線、下の辺 = 裾、左右の辺 = 布の輪郭 の 4 本の曲線から、Coons 面で内側の点を作る。
       さらに一番上に、絵の上端(帯の上の縁)の線を足す。上の 2 本の線が固定(動かさない)。
透明な所をまたぐつなぎ(例: 裾の切れ込みをまたぐ横のつなぎ)は「切る」と記録し、つながない。

返す座標はすべて画像ローカル(左上原点、右 +X、下 +Y、px)。
"""
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from ..mask import PartError, components

VERSION = 1


@dataclass
class SkirtResult:
    width: int
    height: int
    threshold: float
    root_side: str
    band: float                     # 帯の太さ px
    top_edge: np.ndarray            # (C+1, 2) 格子の一番上の線(絵の上端)
    waist: np.ndarray               # (K, 2) 腰の固定線
    hem: np.ndarray                 # (K, 2) 裾の線(フリルの切れ目に入らない高さ)
    left: np.ndarray                # (K, 2) 左の輪郭(腰 → 裾)
    right: np.ndarray
    grid: np.ndarray                # (R+2, C+1, 2) 格子の点。行 0 = 上端、行 1 = 腰の固定線、最後の行 = 裾
    fixed_rows: int                 # 固定する行の数(上から)
    links: list                     # [(a, b, kind)] つなぐ点の組。a, b は (行, 列)。kind = 'h' 横 / 'v' 縦
    cut_links: list                 # 透明な所をまたぐので切ったつなぎ
    status: str = 'ready'
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


def _smooth(x, r):
    if r <= 0 or len(x) < 3:
        return np.asarray(x, float)
    k = np.ones(2 * r + 1) / (2 * r + 1)
    xp = np.pad(np.asarray(x, float), r, mode='edge')
    return np.convolve(xp, k, mode='valid')


def _movmin(x, r):
    xp = np.pad(np.asarray(x, float), r, mode='edge')
    return np.array([xp[i:i + 2 * r + 1].min() for i in range(len(x))])


def _movmax(x, r):
    xp = np.pad(np.asarray(x, float), r, mode='edge')
    return np.array([xp[i:i + 2 * r + 1].max() for i in range(len(x))])


def _nearest_inside_in_row(m, p, reach):
    """p と同じ高さの行で、いちばん近い絵の上の点(画素の中心)。reach px 以内に無ければ None。"""
    y = int(np.floor(p[1]))
    if not (0 <= y < m.shape[0]):
        return None
    xs = np.flatnonzero(m[y])
    if xs.size == 0:
        return None
    d = np.abs(xs + 0.5 - p[0]); k = int(np.argmin(d))
    return None if d[k] > reach else np.array([xs[k] + 0.5, p[1]])


def _arc(poly):
    seg = np.hypot(*np.diff(poly, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    return s / max(1e-9, s[-1])


def _at(poly, t):
    s = _arc(poly)
    return np.stack([np.interp(t, s, poly[:, 0]), np.interp(t, s, poly[:, 1])], -1)


def _dilate(m, r=1):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            sh = np.zeros_like(m)
            ys = slice(max(0, dy), m.shape[0] + min(0, dy)); yd = slice(max(0, -dy), m.shape[0] + min(0, -dy))
            xs = slice(max(0, dx), m.shape[1] + min(0, dx)); xd = slice(max(0, -dx), m.shape[1] + min(0, -dx))
            sh[yd, xd] = m[ys, xs]; out |= sh
    return out


def _inside_ratio(m, p, q, n=11):
    t = np.linspace(0, 1, n)[:, None]
    pts = p * (1 - t) + q * t
    xi = np.clip(np.floor(pts[:, 0]).astype(int), 0, m.shape[1] - 1)
    yi = np.clip(np.floor(pts[:, 1]).astype(int), 0, m.shape[0] - 1)
    return float(m[yi, xi].mean())


def _inside_pt(m, p):
    x, y = int(np.floor(p[0])), int(np.floor(p[1]))
    return 0 <= y < m.shape[0] and 0 <= x < m.shape[1] and bool(m[y, x])


def analyze(alpha_u8, threshold=0.1, anchor_img=None, cols=8, rows=6, min_pixels=50, band=None,
            link_inside=0.85, hem_window=0.03, inset=1.5, slit_depth=0.15):
    """alpha_u8: 切り抜きのアルファ(uint8)。anchor_img: ld_rig の sway.anchor(画像ローカル、任意)。
    cols / rows: 格子の横・縦の分割数(腰から裾まで)。band: 帯の太さ px(省略時は anchor から)。
    link_inside: つなぎの線の何割以上が絵の上なら「つなぐ」とするか。hem_window: 裾のフリルをならす幅(横幅の割合)。
    slit_depth: 裾の切れ込み(スリット)とみなす深さ(高さの割合)。フリルの浅い切れ目と違い、深い切れ込みは裾の線で
    渡ってしまい、その中に入った動く点は同じ高さで近い側の布へ寄せ、切れ込みをまたぐつなぎは切る。"""
    a = np.asarray(alpha_u8)
    if a.ndim != 2 or a.size == 0:
        raise PartError('スカート: アルファが2次元の画像ではありません')
    H, W = a.shape
    mask_all = a.astype(np.float32) / 255.0 > threshold
    if not mask_all.any():
        raise PartError(f'スカート: 閾値 {threshold} を超える画素がありません(空の画像)')
    lab, sizes = components(mask_all)
    main = int(np.argmax(sizes)) + 1
    if sizes[main - 1] < min_pixels:
        raise PartError(f'スカート: いちばん大きい絵のかたまりが {sizes[main - 1]} 画素しかありません(ノイズだけの画像とみなします。最小 {min_pixels})')
    mask = lab == main
    warnings = []
    others = sorted([s for i, s in enumerate(sizes) if i + 1 != main], reverse=True)
    if others:
        warnings.append(f'本体と離れた絵のかたまりが {len(others)} 個あります({others} 画素)。格子には使いません')

    ys = np.flatnonzero(mask.any(1)); top, bot = int(ys[0]), int(ys[-1])
    root_side = 'top'
    if anchor_img is not None:
        ay = float(anchor_img[1])
        root_side = 'top' if abs(ay - top) <= abs(ay - (bot + 1)) else 'bottom'
    m = mask if root_side == 'top' else mask[::-1]
    anc = None if anchor_img is None else (float(anchor_img[0]), float(anchor_img[1]) if root_side == 'top' else H - float(anchor_img[1]))

    ys = np.flatnonzero(m.any(1)); t0, t1 = int(ys[0]), int(ys[-1])
    L0 = t1 - t0 + 1
    xs_all = np.flatnonzero(m.any(0)); x0, x1 = int(xs_all[0]), int(xs_all[-1])
    Wm = x1 - x0 + 1
    rws = np.arange(t0, t1 + 1)
    lo = np.array([np.flatnonzero(m[y])[0] if m[y].any() else -1 for y in rws], float)
    hi = np.array([np.flatnonzero(m[y])[-1] + 1 if m[y].any() else -1 for y in rws], float)
    for i in range(len(rws)):
        if lo[i] < 0:
            lo[i], hi[i] = lo[i - 1], hi[i - 1]
    cols_x = np.arange(x0, x1 + 1)
    topc = np.array([np.flatnonzero(m[:, x])[0] if m[:, x].any() else t1 for x in cols_x], float)
    botc = np.array([np.flatnonzero(m[:, x])[-1] + 1 if m[:, x].any() else t0 for x in cols_x], float)

    # 帯の太さ
    status = 'ready'
    if band is None:
        if anc is not None and x0 <= anc[0] <= x1:
            # 列の番号を丸めると左右反転で別の列を拾うことがあるので、列の中心の間で補間する
            band = float(anc[1] - np.interp(anc[0], cols_x + 0.5, topc))
            if not (2.0 <= band <= 0.25 * L0):
                warnings.append(f'anchor から求めた帯の太さ {band:.1f} px が範囲外なので、高さの 8% にしました')
                band = 0.08 * L0
        else:
            band = 0.08 * L0
    band = float(band)
    sr = max(1, int(round(0.02 * L0)))
    lo_s, hi_s = _smooth(lo, sr) + inset, _smooth(hi, sr) - inset
    # 腰の帯の上の縁: 上端が高い列(帯の上の縁)に 2 次曲線を当てはめる。端の列は横の輪郭なので使わない
    flat = topc <= t0 + 0.5 * band
    if flat.sum() < 3:
        flat = topc <= np.percentile(topc, 20)
    fx = cols_x[flat] + 0.5; fy = topc[flat]
    q = np.polyfit(fx, fy, 2) if len(fx) >= 3 else np.array([0.0, 0.0, float(t0)])
    qf = lambda x: np.polyval(q, x)
    xa, xb = float(fx.min()), float(fx.max())

    def row_at(y):
        return int(np.clip(round(y - t0), 0, len(rws) - 1))
    # 腰の線の両端: ならした輪郭は、帯の角が急に曲がる所では絵の外へふくらむので、その行の本当の輪郭より外へは出さない
    rl, rr = row_at(qf(xa) + band), row_at(qf(xb) + band)
    wl = float(max(lo_s[rl], lo[rl] + inset)); wr = float(min(hi_s[rr], hi[rr] - inset))
    for _ in range(3):   # 端の点の高さは端の x で決まるので、その高さの行で確かめ直す
        rl, rr = row_at(qf(wl) + band), row_at(qf(wr) + band)
        wl = float(max(wl, lo[rl] + inset)); wr = float(min(wr, hi[rr] - inset))
    wx = np.linspace(wl, wr, 64)
    waist = np.stack([wx, qf(wx) + band], 1)
    # 裾: 列ごとの下端。フリルの切れ目に入らないよう、近くの列の中で一番高い下端を使う(移動最小)
    hw = max(1, int(round(hem_window * Wm)))
    base = _movmin(botc, hw)
    # 深い切れ込み(スリット): 近くの両側より大きく上がっている所は、両側の裾の高さで渡す(閉じる処理)
    # 両側にもっと低い裾がある所を、低い方の側の高さまで埋める(水をためるのと同じ)。浅い所は埋めない
    closed = np.minimum(np.maximum.accumulate(base), np.maximum.accumulate(base[::-1])[::-1])
    deep = (closed - base) > slit_depth * L0
    slit_cols = int(deep.sum())
    hem_y = _smooth(np.where(deep, closed, base), max(1, hw // 2)) - inset
    # 左右の輪郭: 腰の線から、いちばん幅が広い行まで
    il0 = row_at(waist[0, 1]); ir0 = row_at(waist[-1, 1])
    # 同じ幅の行が続くときは最初の行。小数の誤差で左右反転の答えが変わらないよう、0.01 px 以内は同じとみなす
    il = int(np.flatnonzero(lo_s[il0:] <= lo_s[il0:].min() + 1e-2)[0]) + il0
    ir = int(np.flatnonzero(hi_s[ir0:] >= hi_s[ir0:].max() - 1e-2)[0]) + ir0
    left = np.stack([lo_s[il0:il + 1], rws[il0:il + 1] + 0.5], 1)
    right = np.stack([hi_s[ir0:ir + 1], rws[ir0:ir + 1] + 0.5], 1)
    left[0] = waist[0]; right[0] = waist[-1]
    # 裾の両端を左右の輪郭の下端にそろえる
    hx = np.linspace(left[-1, 0], right[-1, 0], 96)
    hem = np.stack([hx, np.interp(hx, cols_x + 0.5, hem_y)], 1)
    hem[0] = left[-1]; hem[-1] = right[-1]
    if len(left) < 2 or len(right) < 2:
        raise PartError('スカート: 腰より下の左右の輪郭が取れません(形が小さすぎます)')

    # Coons 面
    C, R = int(cols), int(rows)
    u = np.linspace(0, 1, C + 1); v = np.linspace(0, 1, R + 1)
    T = _at(waist, u); B = _at(hem, u); Lc = _at(left, v); Rc = _at(right, v)
    P00, P10, P01, P11 = T[0], T[-1], B[0], B[-1]
    G = np.zeros((R + 1, C + 1, 2))
    for j, vv in enumerate(v):
        for i, uu in enumerate(u):
            G[j, i] = ((1 - vv) * T[i] + vv * B[i] + (1 - uu) * Lc[j] + uu * Rc[j]
                       - ((1 - uu) * (1 - vv) * P00 + uu * (1 - vv) * P10 + (1 - uu) * vv * P01 + uu * vv * P11))
    # 一番上の線: 腰の固定線と同じ x で、絵の上端
    tx = G[0, :, 0]
    top_edge = np.stack([tx, np.minimum(np.maximum(qf(tx), np.interp(tx, cols_x + 0.5, topc)) + inset + 0.5, G[0, :, 1] - 1.0)], 1)
    # 帯の角が斜めに欠けている絵では、端の点が絵の外に出る。そのときは真下の腰の点へ向かって、絵に入るまで下げる
    snapped = 0
    for i in range(len(tx)):
        p0 = top_edge[i].copy(); p1 = G[0, i].copy()
        if _inside_pt(m, p0):
            continue
        for tt in np.linspace(0, 1, 41)[1:]:
            q_ = p0 + (p1 - p0) * tt
            if _inside_pt(m, q_) and _inside_pt(m, q_ + (0.0, 1.0)):
                top_edge[i] = q_; snapped += 1
                break
        else:
            # 腰の点の真上にも絵が無い(帯の角が斜めに切れている): 腰の点の 1 px 上を、中央へ向かって絵に入るまで寄せる
            cx = float(np.mean(tx)); q_ = p1 - (0.0, 1.0)
            step = 1.0 if cx > q_[0] else -1.0
            for _ in range(int(band) + 1):
                if _inside_pt(m, q_):
                    break
                q_ = q_ + (step, 0.0)
            top_edge[i] = q_; snapped += 1
    grid = np.concatenate([top_edge[None], G], 0)
    fixed_rows = 2
    # 切れ込みの中に入った動く点は、同じ高さで近い側の布へ寄せる(切れ込みがあるときだけ)
    moved_into_cloth = 0
    if slit_cols:
        reach = 0.5 * Wm
        for j in range(fixed_rows, grid.shape[0]):
            for i in range(grid.shape[1]):
                if _inside_pt(m, grid[j, i]):
                    continue
                q_ = _nearest_inside_in_row(m, grid[j, i], reach)
                if q_ is not None:
                    grid[j, i] = q_; moved_into_cloth += 1

    # 点が絵の中か(1 px の余裕)
    md = _dilate(m, 1)
    gx = np.clip(np.floor(grid[..., 0]).astype(int), 0, W - 1); gy = np.clip(np.floor(grid[..., 1]).astype(int), 0, H - 1)
    inside_v = md[gy, gx]
    if not inside_v.all():
        status = 'review'
        warnings.append(f'格子の点が絵の外に {int((~inside_v).sum())} 個あります')
    # つなぎ: 透明な所をまたぐものは切る
    links, cut, concave = [], [], []
    nr, nc = grid.shape[:2]
    for j in range(nr):
        for i in range(nc):
            for (jj, ii, kind) in ((j, i + 1, 'h'), (j + 1, i, 'v')):
                if jj >= nr or ii >= nc:
                    continue
                # 外周のつなぎ(左右の端の縦、裾の横)は輪郭をなぞるので、輪郭がへこんでいる所では少し外に出る。
                # 外周は半分以上が絵の上ならつなぐ(切ると角の点がぶら下がる)。内側は link_inside で判定
                outer = (kind == 'v' and i in (0, nc - 1)) or (kind == 'h' and j == nr - 1)
                need = 0.5 if outer else link_inside
                # 外周は輪郭の上を通るので 1 px の余裕を見る。内側は元の絵そのもので判定
                r_in = _inside_ratio(md if outer else m, grid[j, i], grid[jj, ii])
                if r_in >= need:
                    links.append(((j, i), (jj, ii), kind))
                    if r_in < link_inside:
                        concave.append(((j, i), (jj, ii), kind, round(r_in, 3)))
                else:
                    cut.append(((j, i), (jj, ii), kind, round(r_in, 3)))
    # 四角形の裏返り(点の並びの向き)
    areas = []
    for j in range(nr - 1):
        for i in range(nc - 1):
            q = np.array([grid[j, i], grid[j, i + 1], grid[j + 1, i + 1], grid[j + 1, i]])
            areas.append(0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]))
    areas = np.array(areas)
    flipped = int((areas <= 0).sum()) if np.median(areas) > 0 else int((areas >= 0).sum())
    if flipped:
        status = 'review'; warnings.append(f'裏返った四角形が {flipped} 個あります')
    # 覆い方: 格子の外周で囲んだ範囲と絵の重なり
    outline = np.concatenate([grid[0], grid[1:, -1], grid[-1, ::-1], grid[::-1, 0][1:]], 0)
    img = Image.new('L', (W, H), 0); ImageDraw.Draw(img).polygon([tuple(p) for p in outline], fill=1)
    poly = np.asarray(img, bool)
    cover = float((poly & m).sum() / max(1, m.sum())); spill = float((poly & ~m).sum() / max(1, poly.sum()))
    if cover < 0.9:
        status = 'review'; warnings.append(f'格子が絵の {cover*100:.1f}% しか覆っていません')

    def back(p):
        p = np.asarray(p, float).copy()
        if root_side == 'bottom':
            p[..., 1] = H - p[..., 1]
        return p
    info = dict(components=sizes, main_pixels=int(sizes[main - 1]), band=round(band, 2), waist_width=round(float(wr - wl), 2),
                hem_width=round(float(right[-1, 0] - left[-1, 0]), 2), cover_ratio=round(cover, 4), spill_ratio=round(spill, 4),
                vertices=int(nr * nc), vertices_outside=int((~inside_v).sum()), links=len(links), cut_links=len(cut),
                outline_links_on_concave_edge=[[list(c[0]), list(c[1]), c[2], c[3]] for c in concave],
                flipped_quads=flipped, top_edge_points_lowered=snapped,
                slit_columns=slit_cols, points_moved_out_of_slit=moved_into_cloth, min_quad_area=round(float(np.abs(areas).min()), 2))
    return SkirtResult(width=W, height=H, threshold=threshold, root_side=root_side, band=band,
                       top_edge=back(top_edge), waist=back(waist), hem=back(hem), left=back(left), right=back(right),
                       grid=back(grid), fixed_rows=fixed_rows, links=links, cut_links=cut,
                       status=status, warnings=warnings, info=info)
