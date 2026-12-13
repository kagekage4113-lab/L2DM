"""根元が一つで、下で幾つかの房に分かれる部品(長い後ろ髪の房、毛先が割れた横髪など)の枝を見つけ、枝ごとの重みを作る。

キャラ名や部品名では分けない。どの部品でも、絵の形だけで次のように決める(ロードマップ ID 13・14):
  1. 根元: 部品の上端の数行(切り口)。
  2. 道: 根元から絵の中だけを通る最短の道。輪郭から離れるほど通りやすくする(=細線化した芯の代わり。
     穴や細いすき間があっても、道は絵の中だけを通る)。
  3. 毛先の候補: 根元からの道のりが近くの画素より長い所(道のりの山)。
  4. 枝: 長い候補から順に道をたどり、すでに取った枝の体(芯から輪郭までの太さの円)に入るまでの長さを
     「その枝だけの長さ」とする。それが一番長い枝の min_branch 倍に足りない候補は短い枝として捨てる。
     枝の数は決めておかない。
  5. 重み: 画素ごとに、各枝の芯までの絵の中の道のりから、近い枝ほど重くなるように割り振る(道のりの逆数、合計 1)。
     根元の共通の所では、どの枝の芯も同じ所を通るので重みは自然に分け合い、つなぎ目に裂け目が出ない。
     手で塗った重み(override)がある画素は、そのまま使う。
"""
from dataclasses import dataclass, field

import numpy as np

from ..mask import PartError, components


@dataclass
class Branch:
    index: int
    tip: tuple                       # (x, y) 画像ローカル
    path: np.ndarray                 # (N, 2) 根元から毛先まで、等弧長(1 px)
    s: np.ndarray                    # 弧長
    length: float
    own_from: float                  # この枝だけの所が始まる弧長(分かれ目)
    own_length: float
    parent: int                      # 分かれ出た枝の番号(最初の枝は -1)
    inside_ratio: float
    margin: float                    # own_length ÷ 捨てる境目の長さ(1 に近いほど、取るか捨てるか微妙)
    own_px: np.ndarray = None        # この枝だけの所の画素 (M, 2) = (y, x)
    width_at_split: float = 0.0      # その枝だけの所の太さ px


@dataclass
class BranchResult:
    width: int
    height: int
    threshold: float
    branches: list
    dropped: list                    # 捨てた短い枝 [dict(tip, own_length, margin)]
    single_axis_inside: float        # 枝に分けず、部品全体を 1 本の芯で見たときの絵の中の割合(谷をまたぐか)
    geo: np.ndarray = None           # 根元からの道のり (H, W)。絵の外は -1
    status: str = 'ready'
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


def _smooth(x, r):
    if r <= 0 or len(x) < 3:
        return np.asarray(x, float)
    k = np.ones(2 * r + 1) / (2 * r + 1)
    xp = np.pad(np.asarray(x, float), r, mode='edge')
    return np.convolve(xp, k, mode='valid')


def _resample(pts, step=1.0):
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    n = max(2, int(np.floor(s[-1] / step)) + 1)
    ss = np.linspace(0.0, s[-1], n)
    return np.stack([np.interp(ss, s, pts[:, 0]), np.interp(ss, s, pts[:, 1])], 1), ss


def _inside(m, pts):
    H, W = m.shape
    xi = np.clip(np.floor(pts[:, 0]).astype(int), 0, W - 1); yi = np.clip(np.floor(pts[:, 1]).astype(int), 0, H - 1)
    return m[yi, xi]


def _graph(m, depth, center_weight):
    """絵の画素を 8 近傍でつないだ重み付きの辺。返す: (疎行列(通りやすさつき), 疎行列(長さだけ), 画素番号の表)
    通りやすさは「輪郭からの距離 ÷ 部品全体の輪郭からの距離の中央値」で測る。絵を拡大・縮小しても同じ道になるように。"""
    from scipy.sparse import csr_matrix
    H, W = m.shape
    idx = -np.ones((H, W), np.int64); ys, xs = np.nonzero(m); idx[ys, xs] = np.arange(len(ys))
    ref = max(1.0, float(np.median(depth[m])))
    rows, cols, wc, wl = [], [], [], []
    for dy, dx in ((0, 1), (1, -1), (1, 0), (1, 1)):
        y0, y1 = max(0, -dy), H - max(0, dy); x0, x1 = max(0, -dx), W - max(0, dx)
        a = idx[y0:y1, x0:x1]; b = idx[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        ok = (a >= 0) & (b >= 0)
        aa, bb = a[ok], b[ok]
        step = 1.4142135623730951 if dy and dx else 1.0
        db = depth[y0 + dy:y1 + dy, x0 + dx:x1 + dx][ok]; da = depth[y0:y1, x0:x1][ok]
        c = step * (1.0 + center_weight * ref / np.maximum(0.5, 0.5 * (da + db)))
        rows += [aa, bb]; cols += [bb, aa]; wc += [c, c]; wl += [np.full(len(aa), step)] * 2
    r = np.concatenate(rows); c_ = np.concatenate(cols)
    n = len(ys)
    return (csr_matrix((np.concatenate(wc), (r, c_)), shape=(n, n)),
            csr_matrix((np.concatenate(wl), (r, c_)), shape=(n, n)), idx, ys, xs)


def _meeting_point(path, y, x, m, idx, ys, xs, pred, G, depth, R):
    """(y, x) が、二つの道が両側から来てぶつかる所かどうか。
    半径 R の画素それぞれから根元の方へ、道のりで L だけさかのぼった所を、この道の同じ道のりの所と比べる。
    同じ房の中なら、二つの点は房の太さより近い。離れていれば、別の向きから来た道(ぶつかる所)とみなす。
    (格子の上では、隣り合う道が並んだまま合流しないことがあるので、合流点ではなく位置で比べる)"""
    H, W = m.shape
    gp = float(G[y, x])
    L = 3.0 * R + 6.0
    gpath = G[ys[path], xs[path]]
    k = int(np.argmin(np.abs(gpath - (gp - L))))
    py_, px_ = int(ys[path[k]]), int(xs[path[k]])
    lim = 2.0 * float(depth[py_, px_]) + R + 2.0
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            d = (dy * dy + dx * dx) ** 0.5
            y2, x2 = y + dy, x + dx
            if d == 0 or d > R or not (0 <= y2 < H and 0 <= x2 < W) or not m[y2, x2]:
                continue
            node = int(idx[y2, x2])
            while pred[node] >= 0 and G[ys[node], xs[node]] > gp - L:
                node = int(pred[node])
            if np.hypot(ys[node] - py_, xs[node] - px_) > lim:
                return True
    return False


def analyze(alpha_u8, threshold=0.1, min_branch=0.12, min_aspect=2.5, root_rows=0.02, center_weight=1.0, noise_ratio=0.02,
            ambiguous=(0.8, 1.25), min_pixels=30, hole_share=0.005, meet_radius=3, peak_radius=2):
    """alpha_u8: 部品のアルファ(uint8、根元が上)。min_branch: 枝として取る、その枝だけの長さの下限(一番長い枝に対する割合)。
    min_aspect: もう一つの下限。その枝だけの長さが、その枝の太さのこの倍より短いものは、毛先の割れ目として捨てる。
    hole_share: 絵に囲まれた透明な所(穴)を気にする大きさ(絵の画素に対する割合)。
    root_rows: 根元とみなす上端の行の厚さ(部品の高さに対する割合)。ambiguous: 境目に対してこの範囲の枝は「人が確かめる」。"""
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse.csgraph import dijkstra
    a = np.asarray(alpha_u8)
    if a.ndim != 2 or a.size == 0:
        raise PartError('枝: アルファが2次元の画像ではありません')
    H, W = a.shape
    mask_all = a.astype(np.float32) / 255.0 > threshold
    if not mask_all.any():
        raise PartError(f'枝: 閾値 {threshold} を超える画素がありません(空の画像)')
    lab, sizes = components(mask_all)
    main = int(np.argmax(sizes)) + 1
    if sizes[main - 1] < min_pixels:
        raise PartError(f'枝: いちばん大きい絵のかたまりが {sizes[main - 1]} 画素しかありません')
    m = lab == main
    warnings = []
    others = sorted([s for i, s in enumerate(sizes) if i + 1 != main], reverse=True)
    big_others = [s for s in others if s >= noise_ratio * sizes[main - 1]]
    status = 'ready'
    if big_others:
        status = 'review'
        warnings.append(f'本体と離れた大きな絵のかたまりが {len(big_others)} 個あります({big_others} 画素)。根元とつながっていないので枝にできません')

    depth = distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    gc, gl, idx, ys, xs = _graph(m, depth, center_weight)
    rows = np.flatnonzero(m.any(1)); top = int(rows[0]); L0 = int(rows[-1]) - top + 1
    band = max(1, int(round(root_rows * L0)))
    seeds = np.flatnonzero(ys < top + band)
    # 道(通りやすさつき)と、道のり(長さだけ)
    cost, pred, _src = dijkstra(gc, directed=False, indices=seeds, return_predecessors=True, min_only=True)
    geo = dijkstra(gl, directed=False, indices=seeds, min_only=True)
    G = np.full((H, W), -1.0); G[ys, xs] = np.where(np.isfinite(geo), geo, -1.0)
    # 道のりの山(8 近傍で一番長い所)を毛先の候補にする
    # 道のりの山: 半径 peak_radius の中で一番長い所(輪郭の階段の角が、1 画素の比べ方だと山に見えるので、少し広く比べる)
    r_ = int(peak_radius)
    Gp = np.pad(G, r_, constant_values=-1.0)
    peak = m.copy()
    for dy in range(-r_, r_ + 1):
        for dx in range(-r_, r_ + 1):
            if (dy or dx) and dy * dy + dx * dx <= r_ * r_ + r_:
                peak &= G >= Gp[r_ + dy:r_ + dy + H, r_ + dx:r_ + dx + W]
    peak &= G > band
    cy, cx = np.nonzero(peak)
    order = np.lexsort((cx, -cy, -G[cy, cx]))      # 長い順(同じなら下、さらに同じなら左)
    claimed = np.zeros((H, W), bool)
    yy, xx = np.mgrid[0:H, 0:W]
    cand, meetings = [], []
    for k in order:
        node = int(idx[cy[k], cx[k]]); path = [node]
        while pred[node] >= 0:
            node = int(pred[node]); path.append(node)
        path = path[::-1]
        # 道の出会う所(二つの道が両側から来てぶつかる所)は毛先ではない。房が輪になっていたり、上の端が
        # 根元の行に触れていたりすると、道のりの山がその途中にできる。すぐ近くの画素の道が、ずっと上で
        # はじめてこの道に合流するなら、出会う所とみなす
        if _meeting_point(path, int(cy[k]), int(cx[k]), m, idx, ys, xs, pred, G, depth, meet_radius):
            meetings.append((float(cx[k]) + 0.5, float(cy[k]) + 0.5)); continue
        py, px = ys[path], xs[path]
        seg = np.hypot(np.diff(px), np.diff(py)); s = np.concatenate(([0.0], np.cumsum(seg)))
        # 毛先から根元へたどって、取った枝の体に入る所 = 分かれ目
        inside_claim = claimed[py, px]
        j = len(path) - 1
        while j > 0 and not inside_claim[j]:
            j -= 1
        own_from = float(s[j]) if inside_claim[j] else 0.0
        jj = j if inside_claim[j] else 0
        # 枝の太さ: その枝だけの所の、芯から輪郭までの距離の中央値の 2 倍(分かれ目は太い幹の中にあるので使わない)
        cand.append(dict(py=py, px=px, s=s, own_from=own_from, own=float(s[-1] - own_from), tip=(float(px[-1]) + 0.5, float(py[-1]) + 0.5),
                         own_px=np.stack([py[jj:], px[jj:]], 1), width=float(2.0 * max(0.5, np.median(depth[py[jj:], px[jj:]]) - 0.5))))
        if not cand[-1]['own']:
            cand.pop(); continue
        # 取るか捨てるかは、一番長い枝が決まってから決める。ここでは長い順に体を塗る
        if len(cand) == 1 or cand[-1]['own'] >= min_branch * cand[0]['own'] * ambiguous[0]:
            for y_, x_ in zip(py, px):
                r = depth[y_, x_] + 0.5
                y0, y1 = max(0, int(y_ - r)), min(H, int(y_ + r) + 2); x0, x1 = max(0, int(x_ - r)), min(W, int(x_ + r) + 2)
                claimed[y0:y1, x0:x1] |= (yy[y0:y1, x0:x1] - y_) ** 2 + (xx[y0:y1, x0:x1] - x_) ** 2 <= r * r
        else:
            cand[-1]['skip'] = True
        if len(cand) > 400:
            break
    if not cand:
        raise PartError('枝: 根元から毛先への道が見つかりません')
    limit = min_branch * cand[0]['own']
    branches, dropped = [], []
    for c in cand:
        # 下限は二つ: 一番長い枝に対する長さと、分かれ目の太さに対する長さ。厳しい方で決める
        margin = min(c['own'] / max(1e-9, limit), c['own'] / max(1e-9, min_aspect * c['width'])) if branches else np.inf
        if c.get('skip') or margin < 1.0:
            if margin >= ambiguous[0]:
                dropped.append(dict(tip=[round(v, 1) for v in c['tip']], own_length=round(c['own'], 1), margin=round(margin, 3)))
            continue
        pts = np.stack([c['px'] + 0.5, c['py'] + 0.5], 1).astype(float)
        pts = np.vstack([[pts[0, 0], float(top)], pts])
        if len(pts) >= 7:
            pts[1:-1, 0] = _smooth(pts[:, 0], 2)[1:-1]; pts[1:-1, 1] = _smooth(pts[:, 1], 2)[1:-1]
        cl, s = _resample(pts, 1.0)
        branches.append(Branch(index=len(branches), tip=c['tip'], path=cl, s=s, length=float(s[-1]),
                               own_from=float(min(s[-1], c['own_from'])), own_length=c['own'], parent=-1,
                               inside_ratio=float(_inside(m, cl).mean()), margin=round(float(min(margin, 999.0)), 3),
                               own_px=c['own_px'], width_at_split=c['width']))
    # 親: 分かれ目の点にいちばん近い、先に取った枝
    for b in branches[1:]:
        p = b.path[int(np.searchsorted(b.s, b.own_from))]
        best, bd = -1, np.inf
        for q in branches[:b.index]:
            d = float(np.min(np.hypot(*(q.path - p).T)))
            if d < bd:
                best, bd = q.index, d
        b.parent = best
    # 左から右の順に番号を振り直す(毛先の x)。左右反転しても同じ並びになるように
    branches.sort(key=lambda b: (b.tip[0], b.tip[1]))
    remap = {b.index: i for i, b in enumerate(branches)}
    for b in branches:
        b.index = remap[b.index]; b.parent = remap.get(b.parent, -1)

    # 枝に分けずに 1 本の芯で見たとき(行ごとの中央): 透明な谷をまたぐか
    cen = []
    for y in range(top, int(rows[-1]) + 1):
        xs_ = np.flatnonzero(m[y])
        if len(xs_):
            cen.append((0.5 * (xs_[0] + xs_[-1] + 1), y + 0.5))
    cen = np.array(cen)
    single = float(_inside(m, cen).mean())
    for b in branches:
        if b.inside_ratio < 1.0:
            status = 'review'
            warnings.append(f'枝 {b.index} の芯が絵の外に出ています(絵の中 {b.inside_ratio*100:.1f}%)')
        if ambiguous[0] <= b.margin < ambiguous[1]:
            status = 'review'
            warnings.append(f'枝 {b.index} は、取るか捨てるかの境目に近い長さです(境目の {b.margin} 倍)。この枝だけ確かめてください')
    if dropped:
        status = 'review'
        warnings.append(f'境目に近い長さで捨てた短い枝が {len(dropped)} 本あります。この枝だけ確かめてください')
    # 穴: 絵に囲まれた透明な所。房が根元と下の両方でつながって輪になっていると、形だけでは、
    # 下の毛先がどちらの側を通って根元に来る枝なのか決まらない
    from scipy.ndimage import label as _label
    bgl, nbg = _label(~np.pad(m, 1))
    border = set(np.unique(np.concatenate([bgl[0], bgl[-1], bgl[:, 0], bgl[:, -1]])).tolist())
    holes = []
    for k_ in range(1, nbg + 1):
        if k_ in border:
            continue
        n_ = int((bgl == k_).sum())
        if n_ >= hole_share * m.sum():
            hy, hx = np.nonzero(bgl == k_)
            holes.append(dict(pixels=n_, bbox=[int(hx.min()) - 1, int(hy.min()) - 1, int(hx.max()) - 1, int(hy.max()) - 1]))
    if holes:
        status = 'review'
        warnings.append(f'絵に囲まれた透明なすき間(穴)が {len(holes)} 個あります。房が輪になっていて、どちら側を通る枝か形だけでは決まりません。穴の両側の房を確かめてください')
    if len(branches) >= 2 and single < 0.95:
        warnings.append(f'枝に分けずに 1 本の芯で見ると、芯の {100 - single*100:.1f}% が透明な谷の上を通ります(枝に分ける理由)')
    info = dict(components=sizes, main_pixels=int(sizes[main - 1]), branch_count=len(branches), limit_px=round(limit, 1),
                candidates=len(cand), meeting_points=len(meetings), root_rows=band, single_axis_inside=round(single, 4),
                branches=[dict(index=b.index, tip=[round(v, 1) for v in b.tip], length=round(b.length, 1),
                               own_from=round(b.own_from, 1), own_length=round(b.own_length, 1), parent=b.parent,
                               width_at_split=round(b.width_at_split, 1),
                               inside_ratio=round(b.inside_ratio, 4), margin=b.margin) for b in branches],
                dropped=dropped, holes=holes)
    return BranchResult(width=W, height=H, threshold=threshold, branches=branches, dropped=dropped,
                        single_axis_inside=single, status=status, warnings=warnings, info=info, geo=G)


def weights(alpha_u8, res, threshold=None, power=1.0, override=None):
    """画素ごとの枝の重み (K, H, W)、合計 1。絵の外は 0。
    各枝の「その枝だけの所」の芯から、絵の中だけを通る道のり D(透明な谷を越えない)を測り、
    重みを 1 / D^power に比例させる。power=1 のとき、二本の芯の間では道のりに比例してまっすぐ移り変わる
    (移り変わりの幅が、芯と芯の間いっぱいになり、一番なめらか)。芯の上ではその枝だけが 1、ほかの枝は 0。
    根元の共通の所は、どの枝からも遠いので重みを分け合う(引いても動かない所なので、裂け目は出ない)。
    override: 手で塗った重み (K, H, W)。どれかの枝に 0 より大きい値がある画素は、その値を正規化してそのまま使う。"""
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse.csgraph import dijkstra
    a = np.asarray(alpha_u8)
    th = res.threshold if threshold is None else threshold
    m = a.astype(np.float32) / 255.0 > th
    H, W = m.shape
    K = len(res.branches)
    if K == 0:
        return np.zeros((0, H, W))
    dep = distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    _, gl, idx, ys, xs = _graph(m, np.maximum(dep, 1.0), 0.0)
    D = np.full((K, len(ys)), np.inf)
    for b in res.branches:
        src = idx[b.own_px[:, 0], b.own_px[:, 1]]
        src = src[src >= 0]
        D[b.index] = dijkstra(gl, directed=False, indices=src, min_only=True)
    zero = D <= 0.0
    inv = np.where(np.isfinite(D), 1.0 / np.maximum(D, 1e-12) ** power, 0.0)
    on = zero.any(0)
    inv[:, on] = zero[:, on].astype(float)             # 芯の上: その枝だけ(二本の芯が重なる画素は等分)
    tot = inv.sum(0)
    lost = tot <= 0                                    # どの枝にも道がつながらない画素(本体から離れたかたまり)
    inv[:, lost] = 1.0; tot[lost] = K
    w = np.zeros((K, H, W))
    w[:, ys, xs] = inv / tot
    if override is not None:
        ov = np.asarray(override, float)
        tot = ov.sum(0)
        painted = tot > 0
        w[:, painted] = ov[:, painted] / tot[painted]
        w *= m[None]
    return w


def pull(res, w, branch, vec):
    """一本の枝の毛先を vec (dx, dy) だけ引いたときの、画素ごとの動き (H, W, 2)。
    進み具合は根元からの道のり(絵の中だけを通る)で測り、分かれ目では 0、毛先で 1。根元の共通の所は動かない。"""
    b = res.branches[branch]
    G = res.geo
    tip = (int(min(b.tip[1], G.shape[0] - 1)), int(min(b.tip[0], G.shape[1] - 1)))
    g0 = float(G[b.own_px[0, 0], b.own_px[0, 1]]); g1 = float(G[tip])
    fp = np.clip((G - g0) / max(1e-9, g1 - g0), 0.0, 1.0) * (G >= 0)
    amt = w[branch] * fp
    return np.stack([amt * vec[0], amt * vec[1]], -1)
