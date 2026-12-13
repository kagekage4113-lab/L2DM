"""横髪(一本の束)の形を読む: 切り口(固定域)、中心線、幅、等弧長の節。

キャラ名・左右では分岐しない。根元は上(切り口が上にある、下へ垂れる束)を前提にする。
上から下へ行ごとに絵のある区間(ラン)をたどり、その中央をつないで平滑化する。
外接枠の中央を通る直線と違い、曲がった束でも中心線が絵の中を通る。

返す座標はすべて「画像ローカル」(切り抜きの左上が原点、右+X、下+Y、px)。
"""
from dataclasses import dataclass, field

import numpy as np

from ..mask import PartError, components

VERSION = 1


@dataclass
class StrandResult:
    width: int
    height: int
    threshold: float
    centerline: np.ndarray          # (N, 2) 等弧長(step px ごと)の点。先頭が根元(切り口)、末尾が毛先
    s: np.ndarray                   # (N,) 根元からの弧長 px
    half_left: np.ndarray           # (N,) 中心から左(進行方向に対して左 = 画像の +X 側…ではなく法線の負側)までの幅 px
    half_right: np.ndarray
    normal: np.ndarray              # (N, 2) 法線(右手側)
    inside: np.ndarray              # (N,) 中心線の点が絵の上にあるか
    nodes: np.ndarray               # (M, 2) 等弧長の節(根元・節・毛先)
    node_s: np.ndarray
    fixed_length: float             # 根元から固定する長さ px
    fixed_source: str
    length: float
    root: tuple
    tip: tuple
    status: str = 'ready'           # ready / review / fallback
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


def _runs(row):
    """1行の True の連続区間 [(a, b)](b は含む)。"""
    d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
    st = np.flatnonzero(d == 1); en = np.flatnonzero(d == -1) - 1
    return list(zip(st.tolist(), en.tolist()))


def _gauss_smooth(x, sigma):
    if sigma <= 0 or len(x) < 3:
        return x.copy()
    r = int(np.ceil(3 * sigma)); k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    xp = np.pad(x, r, mode='edge')
    return np.convolve(xp, k, mode='valid')


def _resample(poly, step):
    seg = np.hypot(*np.diff(poly, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    L = float(s[-1])
    n = max(2, int(np.floor(L / step)) + 1)
    ss = np.linspace(0.0, L, n)
    x = np.interp(ss, s, poly[:, 0]); y = np.interp(ss, s, poly[:, 1])
    return np.stack([x, y], 1), ss


def _inside(mask, pts):
    h, w = mask.shape
    ix = np.floor(pts[:, 0]).astype(int); iy = np.floor(pts[:, 1]).astype(int)
    ok = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
    out = np.zeros(len(pts), bool); out[ok] = mask[iy[ok], ix[ok]]
    return out


def _march(mask, p, d, max_len, step=0.25):
    """p から d の向きへ、絵の外に出るまでの距離。p が絵の外なら 0。"""
    h, w = mask.shape
    t = 0.0; last_in = 0.0
    while t <= max_len:
        x, y = p[0] + d[0] * t, p[1] + d[1] * t
        ix, iy = int(np.floor(x)), int(np.floor(y))
        if not (0 <= ix < w and 0 <= iy < h) or not mask[iy, ix]:
            break
        last_in = t; t += step
    return last_in + (step / 2 if last_in > 0 else 0.0)


def baseline_bbox_center_inside(mask, frame=None):
    """比較用: 外接枠の中央を通る縦の直線が、絵(mask)の中を通る割合。frame を渡すとその外接枠を使う。"""
    ys, xs = np.nonzero(mask if frame is None else frame)
    cx = (xs.min() + xs.max() + 1) / 2.0
    pts = np.stack([np.full(ys.max() - ys.min() + 1, cx), np.arange(ys.min(), ys.max() + 1) + 0.5], 1)
    return float(_inside(mask, pts).mean()), cx


def analyze(alpha_u8, threshold=0.1, step=1.0, n_nodes=8, pivot_img=None, min_pixels=30, edge_touch_px=2.0,
            noise_ratio=0.02, smooth_sigma=None, branch_warn=0.2):
    """alpha_u8: 切り抜きのアルファ(uint8, 行=Y)。pivot_img: 既存の支点(ld_rig hair.pivot)の画像ローカル座標(任意)。"""
    a = np.asarray(alpha_u8)
    if a.ndim != 2 or a.size == 0:
        raise PartError('横髪: アルファが2次元の画像ではありません')
    h, w = a.shape
    mask_all = a.astype(np.float32) / 255.0 > threshold
    if not mask_all.any():
        raise PartError(f'横髪: 閾値 {threshold} を超える画素がありません(空の画像)')
    lab, sizes = components(mask_all)
    main = int(np.argmax(sizes)) + 1
    if sizes[main - 1] < min_pixels:
        raise PartError(f'横髪: いちばん大きい絵のかたまりが {sizes[main - 1]} 画素しかありません(ノイズだけの画像とみなします。最小 {min_pixels})')
    mask = lab == main
    warnings = []
    others = sorted([s for i, s in enumerate(sizes) if i + 1 != main], reverse=True)
    noise = [s for s in others if s < noise_ratio * sizes[main - 1]]
    side = [s for s in others if s >= noise_ratio * sizes[main - 1]]
    if others:
        warnings.append(f'本体と離れた絵のかたまりが {len(others)} 個あります({others} 画素)。中心線には使わず、網では近い節に合わせて動きます')

    ys = np.flatnonzero(mask.any(1)); top, bot = int(ys[0]), int(ys[-1])
    centers = []; forks = []; prev = None; prev_run = None
    for y in range(top, bot + 1):
        runs = _runs(mask[y])
        if not runs:
            # 行が途切れた(細い所で絵が無い): 直前の中心を使う
            if prev is not None:
                centers.append((prev, y + 0.5))
            continue
        if prev is None:
            run = max(runs, key=lambda r: r[1] - r[0])
        else:
            ov = [r for r in runs if r[0] <= prev_run[1] + 1 and r[1] >= prev_run[0] - 1]
            cand = ov if ov else runs
            run = max(cand, key=lambda r: (r[1] - r[0], -abs((r[0] + r[1] + 1) / 2 - prev)))
            if len(ov) > 1:
                forks.append(dict(y=y, runs=[list(r) for r in ov], chosen=list(run)))
        c = (run[0] + run[1] + 1) / 2.0
        centers.append((c, y + 0.5)); prev = c; prev_run = run
    raw = np.array(centers, float)
    tip_x = float(raw[-1, 0])
    L0 = bot - top + 1
    sigma = smooth_sigma if smooth_sigma is not None else max(2.0, 0.03 * L0)
    sm = _gauss_smooth(raw[:, 0], sigma)
    # 毛先の近くは、ならす量を毛先へ向かって 0 まで減らす(細くとがった毛先で、ならした線が絵の外を横切らないように)
    k_tip = np.arange(len(raw))[::-1].astype(float)
    wt = np.clip(k_tip / (2.0 * sigma), 0.0, 1.0)
    raw[:, 0] = wt * sm + (1.0 - wt) * raw[:, 0]
    # 根元は切り口(上端の画素の縁)、毛先は下端の画素の縁まで延ばす
    # 毛先は平滑化前の最後の行の中央(細い毛先から外れないように)。縁ちょうどは外と判定されるので 0.001 px 内側
    poly = np.vstack([[raw[0, 0], float(top)], raw, [tip_x, float(bot + 1) - 1e-3]])
    cl, s = _resample(poly, step)
    L = float(s[-1])
    ins = _inside(mask, cl)
    # 法線(進行方向を下向きとして右手側 = 画像の -X 側… 向きは tangent を90°回したもの)
    t = np.gradient(cl, axis=0); t /= np.maximum(1e-9, np.linalg.norm(t, axis=1, keepdims=True))
    nrm = np.stack([-t[:, 1], t[:, 0]], 1)
    hl = np.array([_march(mask, p, -n, w + h) for p, n in zip(cl, nrm)])
    hr = np.array([_march(mask, p, n, w + h) for p, n in zip(cl, nrm)])
    node_s = np.linspace(0.0, L, max(2, n_nodes))
    nodes = np.stack([np.interp(node_s, s, cl[:, 0]), np.interp(node_s, s, cl[:, 1])], 1)

    # 固定域: 既存の支点が根元近くにあれば、そこまで。無ければ長さの 4%
    fixed_source = '長さの 4%(既定)'; fixed = 0.04 * L
    if pivot_img is not None:
        p = np.asarray(pivot_img, float)
        d = np.hypot(cl[:, 0] - p[0], cl[:, 1] - p[1]); i = int(np.argmin(d))
        if s[i] <= 0.25 * L and d[i] <= max(6.0, 0.5 * (hl[i] + hr[i]) + 2):
            fixed = float(s[i]); fixed_source = f'ld_rig の支点に最も近い中心線の点(距離 {d[i]:.1f} px)'
        else:
            warnings.append(f'ld_rig の支点が根元から遠い(弧長 {s[i]:.0f} px / 中心線から {d[i]:.1f} px)ので、固定域には使いません')
    fixed = max(fixed, 2.0 * step)

    # 外に出た区間
    out_sections = []; edge_touch = []
    md = mask.copy(); md[1:] |= mask[:-1]; md[:-1] |= mask[1:]; md[:, 1:] |= md[:, :-1].copy(); md[:, :-1] |= md[:, 1:].copy()
    ins_d = _inside(md, cl)
    i = 0
    while i < len(ins):
        if not ins[i]:
            j = i
            while j + 1 < len(ins) and not ins[j + 1]:
                j += 1
            # 2 px 以下で、輪郭から 1 px 以内にしか出ていない所は、輪郭をかすっただけとして別に記録する
            # (細い所や毛先の端で、画素の境目に中心線が乗るとこうなる)
            sec = [round(float(s[i]), 1), round(float(s[j]), 1)]
            if s[j] - s[i] <= edge_touch_px and ins_d[i:j + 1].all():
                edge_touch.append(sec)
            else:
                out_sections.append(sec)
            i = j + 1
        else:
            i += 1
    # 分かれ道: 2つ以上のランがある行のまとまりごとに、そこから下が別々のかたまりに分かれるかを見る
    # (穴で一時的に2つに見えるだけの所は、下でつながるので枝にしない)
    branch_info = []; fork_y = None
    groups = []
    for f in forks:
        if groups and f['y'] == groups[-1][1] + 1:
            groups[-1][1] = f['y']
        else:
            groups.append([f['y'], f['y']])
    for ya, _ in groups:
        sub = mask.copy(); sub[:ya] = False
        lab2, sz2 = components(sub)
        sig = [k for k in range(len(sz2)) if sz2[k] >= noise_ratio * sizes[main - 1]]
        if len(sig) >= 2:
            fork_y = ya
            for k in sorted(sig, key=lambda k: -sz2[k]):
                yy = np.flatnonzero((lab2 == k + 1).any(1))
                branch_info.append(dict(pixels=int(sz2[k]), rows=[int(yy[0]), int(yy[-1])], length=int(yy[-1] - ya + 1)))
            break
    for b in branch_info[1:]:
        if b['length'] >= branch_warn * L:
            warnings.append(f"毛先が枝分かれしています(y={fork_y}〜{b['rows'][1]}、{b['length']} px)。中心線は太い方の枝を通ります")
    inside_ratio = float(ins.mean())
    base_ratio, base_cx = baseline_bbox_center_inside(mask)
    base_all_ratio, base_all_cx = baseline_bbox_center_inside(mask, mask_all)
    status = 'ready'
    if out_sections:
        status = 'review'; warnings.append(f'中心線が絵の外に出た区間があります(弧長 px): {out_sections}')
    if any('枝分かれ' in x for x in warnings):
        status = 'review'
    info = dict(components=sizes, main_pixels=int(sizes[main - 1]), small_components=noise, side_components=side,
                smooth_sigma=round(float(sigma), 2), fork_rows=len(forks), fork_y=fork_y, branches=branch_info,
                inside_ratio=round(inside_ratio, 4), baseline_bbox_center_inside=round(base_ratio, 4), baseline_center_x=float(base_cx), baseline_all_alpha_inside=round(base_all_ratio, 4), baseline_all_alpha_center_x=float(base_all_cx),
                out_sections=out_sections, edge_touch_sections=edge_touch, mean_width=round(float(np.mean(hl + hr)), 2), max_width=round(float(np.max(hl + hr)), 2))
    return StrandResult(width=w, height=h, threshold=threshold, centerline=cl, s=s, half_left=hl, half_right=hr, normal=nrm,
                        inside=ins, nodes=nodes, node_s=node_s, fixed_length=fixed, fixed_source=fixed_source, length=L,
                        root=(float(cl[0, 0]), float(cl[0, 1])), tip=(float(cl[-1, 0]), float(cl[-1, 1])),
                        status=status, warnings=warnings, info=info)
