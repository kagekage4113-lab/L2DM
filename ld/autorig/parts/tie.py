"""ネクタイ・スカーフ(結び目 + 下へ広がる布)の形を読む: 結び目(固定域)、くびれ、中心線、幅、裾、下の端。

髪とは別の処理(枝分かれの判定や、束ごとのばらつきは入れない)。キャラ名では分岐しない。
根元(結び目)は ld_rig の anchor に近い方の端とする。anchor が無ければ上。
下の端の尖りを根元と取り違えないよう、根元の向きを決めてから、その向きで上下をそろえて解析する。

返す座標はすべて画像ローカル(左上原点、右 +X、下 +Y、px)。
"""
from dataclasses import dataclass, field

import numpy as np

from ..mask import PartError, components

VERSION = 1


@dataclass
class TieResult:
    width: int
    height: int
    threshold: float
    root_side: str                  # 'top' / 'bottom'(結び目がある側)
    centerline: np.ndarray          # (N, 2) 等弧長。先頭が結び目の端、末尾が裾
    s: np.ndarray
    half_left: np.ndarray           # 中心線から左右の輪郭まで(横方向に測る)px
    half_right: np.ndarray
    nodes: np.ndarray
    node_s: np.ndarray
    knot_rows: tuple                # 結び目の行の範囲(画像の y、上端 〜 くびれ)
    neck_y: float                   # くびれの行(画像の y、行の中心)
    neck_width: float
    fixed_length: float             # 結び目の端からくびれまでの中心線の長さ px
    length: float
    root: tuple
    tip: tuple                      # 裾のいちばん先(根元から最も遠い所)
    hem: np.ndarray                 # (K, 2) 裾の線(列ごとの、根元から最も遠い絵の端)
    left_edge: np.ndarray           # (R, 2) くびれから下の左の輪郭
    right_edge: np.ndarray
    status: str = 'ready'
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)
    tails: list = field(default_factory=list)   # 結び目の下が分かれているときの、尾ごとの中心線(左から順)


def _row_runs(row):
    d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _edge_depth(tm):
    """各画素の、輪郭からの深さ(4 近傍で削っていって何回目に消えるか)。"""
    d = np.zeros(tm.shape, np.int32); cur = tm.copy()
    while cur.any():
        d[cur] += 1
        e = cur.copy()
        e[1:] &= cur[:-1]; e[:-1] &= cur[1:]; e[:, 1:] &= cur[:, :-1]; e[:, :-1] &= cur[:, 1:]
        e[0] = False; e[-1] = False; e[:, 0] = False; e[:, -1] = False
        cur = e
    return d


def _tail_line(tm, center_weight=4.0):
    """尾 1 本の中心線。尾の上端の画素から、絵の中だけを通って一番遠い先端までの道を、輪郭から離れるほど安くして探す。
    輪や穴があっても、道は絵の中だけを通る。髪の処理(枝分かれの判定など)は使わない。
    返す: (中心線 (N, 2) 等弧長, 弧長, 絵の中の割合)"""
    import heapq
    H, W = tm.shape
    depth = _edge_depth(tm)
    rows = np.flatnonzero(tm.any(1)); r0 = int(rows[0])
    starts = [(r0, int(x)) for x in np.flatnonzero(tm[r0])]
    nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    INF = float('inf')
    cost = np.full((H, W), INF); geo = np.full((H, W), INF); prev = {}
    heap = []
    for (y, x) in starts:
        cost[y, x] = 0.0; geo[y, x] = 0.0; heapq.heappush(heap, (0.0, y, x))
    while heap:
        c, y, x = heapq.heappop(heap)
        if c > cost[y, x]:
            continue
        for dy, dx in nb:
            yy, xx = y + dy, x + dx
            if 0 <= yy < H and 0 <= xx < W and tm[yy, xx]:
                step = (1.4142 if dy and dx else 1.0)
                nc = c + step * (1.0 + center_weight / depth[yy, xx])
                if nc < cost[yy, xx] - 1e-12:
                    cost[yy, xx] = nc; geo[yy, xx] = geo[y, x] + step; prev[(yy, xx)] = (y, x)
                    heapq.heappush(heap, (nc, yy, xx))
    # 先端: 根元から絵の中を通って一番遠い所(同じなら下、さらに同じなら左右の中央に近い所)
    g = np.where(np.isfinite(geo), geo, -1.0)
    ys, xs = np.nonzero(g >= g.max() - 1.0)
    cxm = float(np.nonzero(tm)[1].mean())
    k = int(np.lexsort((np.abs(xs + 0.5 - cxm), -ys))[0])
    node = (int(ys[k]), int(xs[k])); path = [node]
    while node in prev:
        node = prev[node]; path.append(node)
    path = np.array(path[::-1], float)
    pts = np.stack([path[:, 1] + 0.5, path[:, 0] + 0.5], 1)
    pts = np.vstack([[pts[0, 0], float(r0)], pts])
    if len(pts) >= 7:   # 階段状の道を少しならす(ならしすぎると角を切って外に出る)
        r = 2
        pts[1:-1, 0] = _smooth(pts[:, 0], r)[1:-1]; pts[1:-1, 1] = _smooth(pts[:, 1], r)[1:-1]
    cl, s = _resample(pts, 1.0)
    xi = np.clip(np.floor(cl[:, 0]).astype(int), 0, W - 1); yi = np.clip(np.floor(cl[:, 1]).astype(int), 0, H - 1)
    return cl, s, float(tm[yi, xi].mean())


def _tails(m, neck_row, min_share):
    """くびれより下が、離れた幾つかの帯(尾)に分かれているか。分かれていれば尾ごとに中心線を引く。
    m: 根元が上になるようにした真偽の配列。返す: [dict(centerline, s, length, inside_ratio, pixels, mean_x, split_row)](左から)"""
    rows = np.flatnonzero(m.any(1))
    if not len(rows):
        return []
    last = int(rows[-1])
    # くびれから下へ 1 行ずつ、そこから下が離れた帯に分かれるかを見る(分かれ始める行が尾の根元)
    lab = None
    for cut in range(neck_row + 1, neck_row + 1 + int(0.6 * (last - neck_row))):
        sub = m.copy(); sub[:cut] = False
        if not sub.any():
            break
        lab_c, sizes = components(sub)
        total = float(sum(sizes))
        big = [k + 1 for k, n in enumerate(sizes) if n >= min_share * total]
        if len(big) >= 2:
            lab = lab_c; split_row = cut
            break
    if lab is None:
        return []
    out = []
    for k in big:
        tm = (lab == k)
        cl, s, ins = _tail_line(tm)
        out.append(dict(centerline=cl, s=s, length=float(s[-1]), inside_ratio=round(ins, 4), pixels=int(tm.sum()),
                        mean_x=float(np.nonzero(tm)[1].mean()), split_row=int(split_row)))
    out.sort(key=lambda d: d['mean_x'])
    return out


def _smooth(x, r):
    if r <= 0 or len(x) < 3:
        return np.asarray(x, float)
    k = np.ones(2 * r + 1) / (2 * r + 1)
    xp = np.pad(np.asarray(x, float), r, mode='edge')
    return np.convolve(xp, k, mode='valid')


def _resample(poly, step):
    seg = np.hypot(*np.diff(poly, axis=0).T)
    keep = np.concatenate(([True], seg > 1e-9))
    poly = poly[keep]; seg = np.hypot(*np.diff(poly, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    n = max(2, int(np.ceil(s[-1] / step)) + 1)
    ss = np.linspace(0, s[-1], n)
    return np.stack([np.interp(ss, s, poly[:, 0]), np.interp(ss, s, poly[:, 1])], 1), ss


def analyze(alpha_u8, threshold=0.1, anchor_img=None, n_nodes=8, min_pixels=30, noise_ratio=0.02,
            neck_search=(0.05, 0.6), waist_ratio=1.3, tail_share=0.08):
    """alpha_u8: 切り抜きのアルファ(uint8)。anchor_img: ld_rig の sway.anchor を画像ローカルにしたもの(任意)。
    neck_search: くびれを探す範囲(根元からの長さの割合)。waist_ratio: くびれより下の最大幅がくびれの何倍以上なら「くびれ」とみなすか。"""
    a = np.asarray(alpha_u8)
    if a.ndim != 2 or a.size == 0:
        raise PartError('ネクタイ: アルファが2次元の画像ではありません')
    H, W = a.shape
    mask_all = a.astype(np.float32) / 255.0 > threshold
    if not mask_all.any():
        raise PartError(f'ネクタイ: 閾値 {threshold} を超える画素がありません(空の画像)')
    lab, sizes = components(mask_all)
    main = int(np.argmax(sizes)) + 1
    if sizes[main - 1] < min_pixels:
        raise PartError(f'ネクタイ: いちばん大きい絵のかたまりが {sizes[main - 1]} 画素しかありません(ノイズだけの画像とみなします。最小 {min_pixels})')
    mask = lab == main
    warnings = []
    others = sorted([s for i, s in enumerate(sizes) if i + 1 != main], reverse=True)
    if others:
        warnings.append(f'本体と離れた絵のかたまりが {len(others)} 個あります({others} 画素)。形の解析には使いません')

    ys = np.flatnonzero(mask.any(1)); top, bot = int(ys[0]), int(ys[-1])
    # 根元の向き: anchor に近い端。無ければ上
    root_side = 'top'
    if anchor_img is not None:
        ay = float(anchor_img[1])
        root_side = 'top' if abs(ay - top) <= abs(ay - (bot + 1)) else 'bottom'
    m = mask if root_side == 'top' else mask[::-1]
    unflip = (lambda y: y) if root_side == 'top' else (lambda y: H - y)

    ys = np.flatnonzero(m.any(1)); t0, t1 = int(ys[0]), int(ys[-1])
    L0 = t1 - t0 + 1
    rows = np.arange(t0, t1 + 1)
    lo = np.array([np.flatnonzero(m[y])[0] if m[y].any() else -1 for y in rows])
    hi = np.array([np.flatnonzero(m[y])[-1] + 1 if m[y].any() else -1 for y in rows])
    # 途切れた行は前の行をそのまま使う
    for i in range(len(rows)):
        if lo[i] < 0:
            lo[i], hi[i] = lo[i - 1], hi[i - 1]
    width = (hi - lo).astype(float)
    ws = _smooth(width, max(1, int(round(0.02 * L0))))

    # くびれ(結び目の下端): 探す範囲の中で幅が最小の行。その下で十分に広がっていること
    i0 = int(np.floor(neck_search[0] * L0)); i1 = max(i0 + 2, int(np.ceil(neck_search[1] * L0)))
    i1 = min(i1, len(rows) - 1)
    cand = np.arange(i0, i1)
    status = 'ready'
    neck_i = int(cand[np.argmin(ws[cand])]) if len(cand) else 0
    # 同じ最小幅が続くときは、その真ん中
    flat = cand[np.abs(ws[cand] - ws[neck_i]) < 0.5]
    flat = flat[np.abs(flat - neck_i) <= max(2, 0.05 * L0)]
    neck_i = int(round(float(np.median(flat)))) if len(flat) else neck_i
    below_max = float(ws[neck_i:].max()); above_max = float(ws[:neck_i + 1].max()) if neck_i > 0 else ws[0]
    waist_ok = below_max >= waist_ratio * ws[neck_i] and above_max >= 1.05 * ws[neck_i]
    if not waist_ok:
        status = 'review'
        warnings.append(f'結び目の下のくびれがはっきりしません(くびれ幅 {ws[neck_i]:.1f} px、下の最大幅 {below_max:.1f} px、上の最大幅 {above_max:.1f} px)。'
                        '固定域は仮に長さの 10% にしました')
        neck_i = int(round(0.10 * L0))

    # 中心線: 行ごとの輪郭の中央を平滑化。くびれから下は布が広がるので、左右の輪郭の中央を使う
    cx = _smooth((lo + hi) / 2.0, max(2, int(round(0.04 * L0))))
    # 裾: 列ごとに、根元から最も遠い絵の端
    cols = np.flatnonzero(m.any(0))
    hem = np.array([[x + 0.5, float(np.flatnonzero(m[:, x])[-1] + 1)] for x in cols])
    far = hem[:, 1].max()
    tips = hem[hem[:, 1] >= far - 0.5]
    tip_x = float(np.mean(tips[:, 0]))
    # 裾の中央が中心線の延長から大きくずれるときは知らせる(尖りが片側にある)
    if abs(tip_x - cx[-1]) > 0.25 * max(1.0, width[-10:].mean() if len(width) >= 10 else width.mean()):
        warnings.append(f'裾のいちばん先(x={tip_x:.1f})が中心線の下の端(x={cx[-1]:.1f})から離れています。中心線は裾の先へ向けて曲げます')
    pts = np.stack([cx, rows + 0.5], 1)
    # 裾の先へなめらかにつなぐ(最後の 10% で中央から先端へ寄せる)
    nlast = max(2, int(round(0.10 * len(pts))))
    wgt = np.linspace(0, 1, nlast) ** 2
    pts[-nlast:, 0] = pts[-nlast:, 0] * (1 - wgt) + tip_x * wgt
    poly = np.vstack([[pts[0, 0], float(t0)], pts, [tip_x, far - 1e-3]])
    cl, s = _resample(poly, 1.0)
    L = float(s[-1])
    # 左右の幅(横方向に測る。布は横に広がるので法線ではなく行で測る)
    yi = np.clip(np.floor(cl[:, 1]).astype(int) - t0, 0, len(rows) - 1)
    hl = cl[:, 0] - lo[yi]; hr = hi[yi] - cl[:, 0]
    neck_y = rows[neck_i] + 0.5
    k_neck = int(np.argmin(np.abs(cl[:, 1] - neck_y)))
    fixed = float(s[k_neck])
    node_s = np.linspace(0, L, max(2, n_nodes))
    nodes = np.stack([np.interp(node_s, s, cl[:, 0]), np.interp(node_s, s, cl[:, 1])], 1)
    left = np.stack([lo[neck_i:].astype(float), rows[neck_i:] + 0.5], 1)
    right = np.stack([hi[neck_i:].astype(float), rows[neck_i:] + 0.5], 1)
    # 中心線が絵の中か
    xi = np.clip(np.floor(cl[:, 0]).astype(int), 0, W - 1); yy = np.clip(np.floor(cl[:, 1]).astype(int), 0, H - 1)
    inside = m[yy, xi]
    # 結び目(固定域)の中で外に出るのは、上の縁の切れ込み(襟の V など)を通るときだけで、そこは動かないので問題にしない
    free = s > fixed
    out_free = int((~inside & free).sum()); out_knot = int((~inside & ~free).sum())
    # くびれより下が分かれている(リボンの両端のように尾が何本もある)ときは、尾ごとに中心線を引く。
    # そのときは真ん中の 1 本の中心線はすき間を通るので、外に出ても問題にせず、尾の中心線で判定する
    tails = _tails(m, t0 + neck_i, tail_share)
    if tails:
        warnings.append(f'結び目の下(y={unflip(tails[0]["split_row"])})から {len(tails)} 本の尾に分かれています。尾ごとに中心線を引きました'
                        f'(長さ {[round(t["length"]) for t in tails]} px)')
        bad = [i for i, t in enumerate(tails) if t['inside_ratio'] < 1.0]
        if bad:
            status = 'review'
            for i in bad:
                warnings.append(f"尾 {i + 1}: 中心線が絵の外に出ています(絵の中の割合 {tails[i]['inside_ratio'] * 100:.1f}%)")
    elif out_free:
        status = 'review'; warnings.append(f'中心線が絵の外に出た点があります(固定域より先で {out_free} 点)')

    def back(p):
        p = np.asarray(p, float).copy()
        if p.ndim == 1:
            p[1] = unflip(p[1])
        else:
            p[:, 1] = unflip(p[:, 1])
        return p
    info = dict(components=sizes, main_pixels=int(sizes[main - 1]), neck_index=int(neck_i), neck_width=round(float(ws[neck_i]), 2),
                below_max_width=round(below_max, 2), above_max_width=round(float(above_max), 2), waist_found=bool(waist_ok),
                inside_ratio=round(float(inside.mean()), 4), inside_ratio_free=round(float(inside[free].mean()) if free.any() else 1.0, 4),
                outside_in_knot=out_knot, fixed_ratio=round(fixed / L, 4), hem_points=int(len(hem)),
                tip_count=int(len(tips)), tail_count=len(tails),
                tails=[dict(length=round(t['length'], 1), pixels=t['pixels'], inside_ratio=t['inside_ratio']) for t in tails])
    knot = (int(unflip(t0)), int(unflip(rows[neck_i] + 1))) if root_side == 'top' else (int(unflip(rows[neck_i] + 1)), int(unflip(t0)))
    return TieResult(width=W, height=H, threshold=threshold, root_side=root_side, centerline=back(cl), s=s,
                     half_left=hl, half_right=hr, nodes=back(nodes), node_s=node_s, knot_rows=tuple(sorted(knot)),
                     neck_y=float(unflip(neck_y)), neck_width=float(ws[neck_i]), fixed_length=fixed, length=L,
                     root=tuple(back(cl[0])), tip=tuple(back(cl[-1])), hem=back(hem), left_edge=back(left), right_edge=back(right),
                     status=status, warnings=warnings, info=info,
                     tails=[dict(t, centerline=back(t['centerline'])) for t in tails])
