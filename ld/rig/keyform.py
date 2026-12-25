"""向き違いの2枚の絵を網目でつなぐ(LD リグの「方法B キーフォームの補間」)。

使う所: 顔の左右・上下の向き、体の向き(faceturn.py)。どの部品・どのキャラにも同じ計算を使う(名前で分けない)。

1. 格子(Lattice)      部品の絵の上に置いた升目。節ごとに「この向きの時に何px動くか」を持つ(Live2D のワープと同じ考え)
2. 対応(register)     正面の絵の輪郭と線を、斜めの絵の輪郭と線に合わせて、格子の動きを決める
3. 間の値(delta_at)   頭を回した時の円の動きで間を埋める(端では絵のとおり、0 では動かない)
4. 描く(draw_mesh)    格子で曲げた絵を描く。Unity と同じ三角形の描き方(答え合わせ用)

座標はすべて立ち絵(キャンバス)の画素、y は下向き。画素 (i, j) の中心は (i + 0.5, j + 0.5)。
"""
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # 小さい行列をたくさん解くので、並べ過ぎると逆に遅い
import cv2   # noqa: E402
import numpy as np   # noqa: E402
import scipy.sparse as sp   # noqa: E402
from scipy.spatial import cKDTree   # noqa: E402


def imread(p):
    """日本語の道でも読める。BGRA の float ではなく uint8 で返す"""
    a = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise FileNotFoundError(p)
    if a.ndim == 2:
        a = cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
    if a.shape[2] == 3:
        a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
    return a


def imwrite(p, a):
    cv2.imencode('.png', a)[1].tofile(str(p))


# ------------------------------------------------------------------ 1. 格子
class Lattice:
    """x0,y0 = 左上の節、step = 升目の大きさ、nx,ny = 節の数。d = (ny, nx, 2) の動き(px)"""

    def __init__(self, x0, y0, step, nx, ny, d=None):
        self.x0, self.y0, self.step, self.nx, self.ny = float(x0), float(y0), float(step), int(nx), int(ny)
        self.d = np.zeros((self.ny, self.nx, 2)) if d is None else np.asarray(d, float).reshape(self.ny, self.nx, 2)

    @classmethod
    def around(cls, box, cells=12, margin=.12, min_step=4.):
        """部品の範囲 (x, y, w, h) のまわりに余白つきで作る。長い辺をおよそ cells 個に割る"""
        x, y, w, h = box
        step = max(min_step, max(w, h) * (1 + 2 * margin) / cells)
        nx = max(3, int(np.ceil(w * (1 + 2 * margin) / step)) + 1)
        ny = max(3, int(np.ceil(h * (1 + 2 * margin) / step)) + 1)
        return cls(x + w / 2 - (nx - 1) * step / 2, y + h / 2 - (ny - 1) * step / 2, step, nx, ny)

    def nodes(self):
        gx, gy = np.meshgrid(self.x0 + np.arange(self.nx) * self.step, self.y0 + np.arange(self.ny) * self.step)
        return np.stack([gx, gy], -1)

    def weights(self, p):
        """点 p(N,2) の 4 つの節の番号と重み。格子の外は端の升目の値で止める"""
        u = np.clip((p[:, 0] - self.x0) / self.step, 0, self.nx - 1)
        v = np.clip((p[:, 1] - self.y0) / self.step, 0, self.ny - 1)
        i = np.minimum(u.astype(int), self.nx - 2); j = np.minimum(v.astype(int), self.ny - 2)
        a, b = u - i, v - j
        k = j * self.nx + i
        idx = np.stack([k, k + 1, k + self.nx, k + self.nx + 1], 1)
        w = np.stack([(1 - a) * (1 - b), a * (1 - b), (1 - a) * b, a * b], 1)
        return idx, w

    def sample(self, p, d=None):
        p = np.asarray(p, float)
        idx, w = self.weights(p.reshape(-1, 2))
        q = (self.d if d is None else d).reshape(-1, 2)
        return (q[idx] * w[..., None]).sum(1).reshape(p.shape)

    def copy(self, d=None):
        return Lattice(self.x0, self.y0, self.step, self.nx, self.ny, self.d.copy() if d is None else d)

    def min_area(self, d=None):
        """曲げた後の升目の三角形の面積(元=1)の最小。0 以下なら裏返り"""
        q = self.nodes() + (self.d if d is None else d)
        return tri_ratio(q, self.step).min()


def tri_ratio(q, step):
    a, b, c, e = q[:-1, :-1], q[:-1, 1:], q[1:, :-1], q[1:, 1:]
    cr = lambda o, s, t: (s[..., 0] - o[..., 0]) * (t[..., 1] - o[..., 1]) - (s[..., 1] - o[..., 1]) * (t[..., 0] - o[..., 0])
    return np.stack([cr(a, b, c), cr(e, c, b)], -1) / (step * step)


# ------------------------------------------------------------------ 2. 対応
def edge_points(rgba, origin=(0, 0), mask=None, max_points=6000, seed=0, low=30, high=80):
    """輪郭と線の点。返り値: 位置 P(N,2)・内側への向き N(N,2)・内側の色 C(N,3, Lab)・重み W(N)・輪郭か O(N)・線の両側の色の差 D(N)

    輪郭は内側だけ、中の線は両側をそれぞれ1点として持つ(相手の絵で隣に別の部品が来ても、内側の色で見分ける)。"""
    a = rgba[..., 3]
    rgb = rgba[..., :3].astype(np.float32)
    al = (a.astype(np.float32) / 255.)[..., None]
    # 透明な所は、近くの色で埋めてから線を取る(背景の色で偽の線が出ない)
    fill = _bleed(rgb, a)
    lab = cv2.cvtColor(np.clip(fill, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    lab = cv2.GaussianBlur(lab, (0, 0), 1.0)
    gx = np.stack([cv2.Sobel(lab[..., k], cv2.CV_32F, 1, 0) for k in range(3)], -1)
    gy = np.stack([cv2.Sobel(lab[..., k], cv2.CV_32F, 0, 1) for k in range(3)], -1)
    k = np.argmax(gx ** 2 + gy ** 2, -1)[..., None]
    gx, gy = np.take_along_axis(gx, k, -1)[..., 0], np.take_along_axis(gy, k, -1)[..., 0]
    e = cv2.Canny(np.clip(gx, -32000, 32000).astype(np.int16), np.clip(gy, -32000, 32000).astype(np.int16), low, high) > 0
    solid = a >= 128
    inner = cv2.erode(np.pad(solid.astype(np.uint8), 1), np.ones((3, 3), np.uint8), iterations=3)[1:-1, 1:-1] > 0
    e &= inner
    # 輪郭
    sa = cv2.GaussianBlur(np.pad(a.astype(np.float32), 2), (0, 0), 1.2)[2:-2, 2:-2]
    ax, ay = cv2.Sobel(sa, cv2.CV_32F, 1, 0), cv2.Sobel(sa, cv2.CV_32F, 0, 1)
    rim = solid & (cv2.erode(np.pad(solid.astype(np.uint8), 1), np.ones((3, 3), np.uint8))[1:-1, 1:-1] == 0)
    rows = []
    for m, sx, sy, out in ((rim, ax, ay, True), (e, gx, gy, False)):
        if mask is not None:
            m = m & (mask > 0)
        y, x = np.nonzero(m)
        n = np.stack([sx[y, x], sy[y, x]], 1); s = np.linalg.norm(n, axis=1)
        ok = s > 1e-3; y, x, n = y[ok], x[ok], n[ok] / s[ok, None]
        p = np.stack([x + .5, y + .5], 1).astype(np.float64)
        for sg in ((1,) if out else (1, -1)):
            nn = n * sg
            c = _pick(lab, p + nn * 3.)
            d = np.full(len(p), 99.) if out else np.linalg.norm(c - _pick(lab, p - nn * 3.), axis=1)
            rows.append((p, nn, c, np.full(len(p), 1. if out else .5), np.full(len(p), out), d))
    P, N, C, W, O, D = [np.concatenate(z) for z in zip(*rows)]
    if len(P) > max_points:
        i = np.random.default_rng(seed).choice(len(P), max_points, replace=False)
        P, N, C, W, O, D = P[i], N[i], C[i], W[i], O[i], D[i]
    return P + np.asarray(origin, float), N, C, W, O, D


def _pick(img, p):
    h, w = img.shape[:2]
    return img[np.clip(p[:, 1].astype(int), 0, h - 1), np.clip(p[:, 0].astype(int), 0, w - 1)]


def _bleed(rgb, a):
    """不透明な所の色を外へ広げる"""
    m = (a < 200).astype(np.uint8)
    if not m.any() or m.all():
        return rgb
    _, lb = cv2.distanceTransformWithLabels(m, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(m == 0)
    table = np.zeros((lb.max() + 1, 3), np.float32); table[lb[ys, xs]] = rgb[ys, xs]
    return np.where(m[..., None] > 0, table[lb], rgb)


def _smooth_matrix(nx, ny, bend, stretch):
    """曲げ(2階の差)と伸び(1階の差)を小さくする行列。全体の拡大・移動・傾きは曲げでは罰しない"""
    n = nx * ny; K = np.zeros((n, n)); id_ = np.arange(n).reshape(ny, nx)

    def add(cols, co, w):
        c = np.stack([z.ravel() for z in cols], 1); co = np.asarray(co, float)
        for a in range(len(co)):
            for b in range(len(co)):
                np.add.at(K, (c[:, a], c[:, b]), w * co[a] * co[b])
    add((id_[:, :-2], id_[:, 1:-1], id_[:, 2:]), (1, -2, 1), bend)
    add((id_[:-2], id_[1:-1], id_[2:]), (1, -2, 1), bend)
    add((id_[:-1, :-1], id_[:-1, 1:], id_[1:, :-1], id_[1:, 1:]), (1, -1, -1, 1), 2 * bend)
    add((id_[:, :-1], id_[:, 1:]), (-1, 1), stretch)
    add((id_[:-1], id_[1:]), (-1, 1), stretch)
    return K


def register(F, S, lat, radius=(40, 3), bend=(3000, 3), iters=36, pins=None, tangent=.12, color=30., stretch=.002, min_ratio=.08):
    """F(正面の点)を S(斜めの点)へ合わせる。lat.d の今の値から始めて、書き換えて返す。

    radius: 相手を探す広さ(px) 広い→狭い。bend: 網目の固さ 固い→柔らかい。
    pins: (点(N,2), 行き先(N,2), 強さ) 位置が分かっている点(目の中心など)。
    返り値: lat と、合い具合 {hit: 2px以内に相手がある割合, err: その平均の差, back: 斜め側から見た割合}"""
    F, S = thin(F, 3000), thin(near(S, F, lat, radius[0] * 1.6), 9000)
    Pf, Nf, Cf, Wf = F[:4]; Ps, Ns, Cs = S[:3]
    idx, w = lat.weights(Pf); nn = lat.nx * lat.ny
    scale = len(Pf) / 1000.; d0 = lat.d.reshape(-1, 2).copy()      # 固さは「最初の動きからの変わり方」に掛ける(頭の丸みを消さない)
    for it in range(iters):
        t = it / max(1, iters - 1)
        r = radius[0] * (radius[1] / radius[0]) ** t; al = bend[0] * (bend[1] / bend[0]) ** t
        u = (lat.d.reshape(-1, 2)[idx] * w[..., None]).sum(1); P = Pf + u
        # 探す時の「近さ」= 位置 + 線の向き + 内側の色
        kf = np.hstack([P / r, Nf * .8, Cf / color]); ks = np.hstack([Ps / r, Ns * .8, Cs / color])
        dist, j = cKDTree(ks).query(kf, distance_upper_bound=2.2, workers=-1)
        ok = np.isfinite(dist); jj = np.where(ok, j, 0)
        g = np.where(ok, Wf * np.exp(-.5 * np.where(ok, dist, 0) ** 2), 0.)
        q = Ps[jj] - Pf; n = Ns[jj]; ta = np.stack([-n[:, 1], n[:, 0]], 1)
        M = np.zeros((2 * nn, 2 * nn)); B = np.zeros(2 * nn)
        for dirv, ww in ((n, g), (ta, g * tangent)):
            cols = np.concatenate([idx, idx + nn], 1); co = np.concatenate([w * dirv[:, :1], w * dirv[:, 1:]], 1)
            rhs = (dirv * q).sum(1)
            A = sp.csr_matrix((co.ravel(), cols.ravel(), np.arange(0, 8 * len(q) + 1, 8)), shape=(len(q), 2 * nn))
            AW = A.multiply(ww[:, None]).tocsr()
            M += (AW.T @ A).toarray(); B += AW.T @ rhs
        if pins is not None and len(pins[0]):
            pi, pw = lat.weights(np.asarray(pins[0], float)); dq = np.asarray(pins[1], float) - np.asarray(pins[0], float)
            for k in range(len(dq)):
                for c in (0, nn):
                    M[np.ix_(pi[k] + c, pi[k] + c)] += pins[2] * scale * np.outer(pw[k], pw[k]); B[pi[k] + c] += pins[2] * scale * pw[k] * dq[k, 0 if c == 0 else 1]
        K = _smooth_matrix(lat.nx, lat.ny, al * scale, stretch * al * scale)
        for tries in range(8):
            G = M.copy(); G[:nn, :nn] += K; G[nn:, nn:] += K; G[np.arange(2 * nn), np.arange(2 * nn)] += 1e-6 * scale
            d = np.linalg.solve(G, B + np.concatenate([K @ d0[:, 0], K @ d0[:, 1]])).reshape(2, -1).T.reshape(lat.ny, lat.nx, 2)
            if lat.min_area(d) >= min_ratio:
                break
            K = K * 2.5          # 裏返りそうなら固くして解き直す
        lat.d = d
    return lat, fit_quality(F, S, lat, color)


def refine_flow(F, imf, ims, lat, rounds=3, bend=6., vis=None, max_move=10., gain=.998):
    """絵の模様(髪の筋・つや・柄)で、対応をもう一段合わせる。imf = 正面の絵、ims = 斜めの絵(どちらも立ち絵の大きさの RGBA)。

    今の動きで正面の絵を曲げ、斜めの絵とのずれを小さい窓ごとに測って(オプティカルフロー)、網目を解き直す。良くならなければ元に戻す。"""
    h, w = imf.shape[:2]; pf = premul(imf); idx, wt = lat.weights(F[0]); nn = lat.nx * lat.ny
    v, t = grid_mesh((lat.x0, lat.y0, (lat.nx - 1) * lat.step, (lat.ny - 1) * lat.step), lat.step / 2)
    G = gray_fill(ims)[0].astype(np.float32); sa = ims[..., 3] >= 128; dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    fa = (imf[..., 3] >= 128) if vis is None else (imf[..., 3] >= 128) & (vis > 0)

    def warp(d):
        c = np.zeros((h, w, 4), np.float32); draw_mesh(c, v + lat.sample(v, d), t, v, pf)
        m = np.zeros((h, w, 4), np.float32); draw_mesh(m, v + lat.sample(v, d), t, v, np.dstack([fa * 1.] * 4).astype(np.float32))
        a = c[..., 3:]; im = np.dstack([np.clip(c[..., :3] / np.maximum(a, 1e-3), 0, 255), a * 255]).astype(np.uint8)
        g = gray_fill(im)[0].astype(np.float32); k = (m[..., 0] > .9) & sa
        g = (g - g[k].mean()) * (G[k].std() / max(g[k].std(), 1e-3)) + G[k].mean() if k.sum() > 50 else g
        return np.clip(g, 0, 255), k

    def cost(g, k):
        return float(np.minimum(np.abs(g - G), 40)[k].mean()) + 40 * (1 - k.sum() / max(1, fa.sum())) if k.sum() > 50 else 99.
    g, k = warp(lat.d); best = cost(g, k); first = best; scale = len(F[0]) / 1000.
    K = _smooth_matrix(lat.nx, lat.ny, bend * scale, .002 * bend * scale)
    for _ in range(rounds):
        fl = dis.calc(g.astype(np.uint8), G.astype(np.uint8), None); p = F[0] + lat.sample(F[0])
        i = np.clip(p.astype(int), 0, [w - 1, h - 1]); f = fl[i[:, 1], i[:, 0]]; q = np.clip((p + f).astype(int), 0, [w - 1, h - 1])
        ok = k[i[:, 1], i[:, 0]] & sa[q[:, 1], q[:, 0]] & (np.abs(f).max(1) < max_move)
        r = np.abs(cv2.GaussianBlur(g, (0, 0), 1.5)[i[:, 1], i[:, 0]] - cv2.GaussianBlur(G, (0, 0), 1.5)[q[:, 1], q[:, 0]])
        ww = np.where(ok, np.exp(-(r / 14) ** 2), 0.) * F[3]
        A = sp.csr_matrix((wt.ravel(), idx.ravel(), np.arange(0, 4 * len(p) + 1, 4)), shape=(len(p), nn)); AW = A.multiply(ww[:, None]).tocsr()
        M = (AW.T @ A).toarray(); B = AW.T @ (p + f - F[0])
        hold = np.eye(nn) * .02 * scale                      # 模様の無い所は今の動きのまま
        for _ in range(8):
            d = np.linalg.solve(M + K + hold, B + (hold + K) @ lat.d.reshape(-1, 2)).reshape(lat.ny, lat.nx, 2)
            if lat.min_area(d) > .08:
                break
            K = K * 2.5
        g2, k2 = warp(d); c = cost(g2, k2)
        if c > best * gain:
            break
        best, lat.d, g, k = c, d, g2, k2
    return lat, (first, best)


def gray_fill(im):
    f = _bleed(im[..., :3].astype(np.float32), im[..., 3])
    return cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY), f


def match_color(im, ref):
    """斜めの絵の色を、正面の絵の同じ部品の色(平均と幅)にそろえる。描き直しで少し変わった色が、替わる時に目立たないように"""
    a, b = im[..., 3] >= 200, ref[..., 3] >= 200
    if a.sum() < 100 or b.sum() < 100:
        return im
    x = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32); y = cv2.cvtColor(ref[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32)
    for c in range(3):
        k = np.clip(y[b][:, c].std() / max(1., x[a][:, c].std()), .8, 1.25)
        x[..., c] = (x[..., c] - x[a][:, c].mean()) * k + y[b][:, c].mean()
    out = im.copy(); out[..., :3] = cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    return out


def thin(E, n, seed=0):
    if len(E[0]) <= n:
        return E
    i = np.random.default_rng(seed).choice(len(E[0]), n, replace=False)
    return tuple(z[i] for z in E)


def near(S, F, lat, r):
    q = F[0] + lat.sample(F[0]); a, b = q.min(0) - r, q.max(0) + r
    k = ((S[0] > a) & (S[0] < b)).all(1)
    return tuple(z[k] for z in S) if k.sum() > 20 else S


def nudge(lat, P, Q, reach, weight=20.):
    """点 P が Q へ行くように、今の動きへ「そのまわりだけの」なめらかな直しを足す。reach = 直しが届く広さ(px)"""
    idx, w = lat.weights(np.asarray(P, float)); nn = lat.nx * lat.ny; A = np.zeros((len(P), nn)); np.add.at(A, (np.arange(len(P))[:, None], idx), w)
    r = np.asarray(Q, float) - P - lat.sample(np.asarray(P, float)); d0 = lat.d.copy(); W = weight / len(P)
    M = W * A.T @ A + _smooth_matrix(lat.nx, lat.ny, 1., 0.) + np.eye(nn) / (reach / lat.step) ** 4
    v = np.linalg.solve(M, W * A.T @ r).reshape(lat.ny, lat.nx, 2)
    for k in (1., .8, .6, .4, .2, 0.):                       # 裏返る時は弱める
        lat.d = d0 + v * k
        if lat.min_area() > .12:
            break
    return lat


def fit_quality(F, S, lat, color=30., tol=2.):
    def one(A, B, move):
        P = A[0] + (lat.sample(A[0]) if move else 0); Q = B[0] + (0 if move else lat.sample(B[0]))
        d, j = cKDTree(np.hstack([Q, B[1] * 2, B[2] / 12])).query(np.hstack([P, A[1] * 2, A[2] / 12]), workers=-1)
        e = np.linalg.norm(P - Q[j], axis=1); ok = e < tol
        return float(ok.mean()), float(e[ok].mean()) if ok.any() else 9.
    h, e = one(F, S, True); b, _ = one(S, F, False)
    return {'hit': round(h, 3), 'err': round(e, 3), 'back': round(b, 3)}


def fit_box(box_f, box_s, lat):
    """最初の置き方: 範囲の四角どうしを合わせる(拡大と移動だけ)"""
    n = lat.nodes(); (x, y, w, h), (X, Y, W, H) = box_f, box_s
    lat.d = np.stack([X + (n[..., 0] - x) * W / w - n[..., 0], Y + (n[..., 1] - y) * H / h - n[..., 1]], -1)
    return lat


def alpha_box(rgba, origin=(0, 0), thr=128):
    y, x = np.nonzero(rgba[..., 3] >= thr)
    return (x.min() + origin[0], y.min() + origin[1], x.max() - x.min() + 1, y.max() - y.min() + 1)


# ------------------------------------------------------------------ 3. 間の値
def turn_weights(angle, key):
    """向き angle の時の (絵の動きに掛ける割合, 回る軸からの距離に掛ける割合)。度。

    頭を軸のまわりに回すと、点は x = x0*cos(θ) + z*sin(θ) と動く。端(key)での動きから奥行き z が決まるので、
    間はこの式でそのまま出せる。端では絵のとおり、0 では動かない。まっすぐ結ぶより、途中で顔が細くならない。"""
    if key == 0 or angle == 0:
        return 0., 0.
    a, k = np.deg2rad(angle), np.deg2rad(key)
    w = np.sin(a) / np.sin(k)
    return float(w), float(np.cos(a) - 1 - w * (np.cos(k) - 1))


def delta_at(p, d_key, angle, key, axis, vertical=False):
    """点 p の、向き angle での動き。d_key = 端での動き、axis = 回る軸の x(左右) か y(上下)"""
    w, c = turn_weights(angle, key)
    out = d_key * w
    k = 1 if vertical else 0
    out[..., k] = out[..., k] + (p[..., k] - axis) * c
    return out


# ------------------------------------------------------------------ 4. 描く
def grid_mesh(box, step):
    """絵の範囲 (x, y, w, h) に、画素のふちにそろえた升目を作る。頂点(N,2)と三角形(M,3)"""
    x, y, w, h = [float(v) for v in box]
    nx, ny = max(1, int(np.ceil(w / step))), max(1, int(np.ceil(h / step)))
    gx, gy = np.meshgrid(x + np.minimum(np.arange(nx + 1) * step, w), y + np.minimum(np.arange(ny + 1) * step, h))
    v = np.stack([gx.ravel(), gy.ravel()], 1)
    i = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)[None]).ravel()
    t = np.concatenate([np.stack([i, i + 1, i + nx + 1], 1), np.stack([i + nx + 2, i + nx + 1, i + 1], 1)], 1).reshape(-1, 3)
    return v, t


def raster(v, t, uv, w, h):
    """三角形を塗り、各画素の絵の中の位置(uv, px)を返す。画素の中心が三角形に入れば塗る(Unity と同じ左上の決まり)"""
    U = np.full((h, w, 2), np.nan, np.float64)
    if not len(t):
        return U
    A, B, C = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    det = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
    lo = np.maximum(np.ceil(np.minimum(np.minimum(A, B), C) - .5 - 1e-6).astype(int), 0)
    hi = np.minimum(np.floor(np.maximum(np.maximum(A, B), C) - .5 + 1e-6).astype(int) + 1, [w, h])
    sz = np.maximum(hi - lo, 0); n = sz[:, 0] * sz[:, 1] * (np.abs(det) > 1e-9)
    k = np.repeat(np.arange(len(t)), n)                      # 三角形ごとの四角の中の画素をまとめて調べる
    if not len(k):
        return U
    r = np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)
    x = lo[k, 0] + r % sz[k, 0]; y = lo[k, 1] + r // sz[k, 0]
    X, Y = x + .5 - A[k, 0], y + .5 - A[k, 1]; e, f = (B - A)[k], (C - A)[k]; dk = det[k]
    l1 = (X * f[:, 1] - Y * f[:, 0]) / dk; l2 = (e[:, 0] * Y - e[:, 1] * X) / dk
    i = (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
    k, x, y, l1, l2 = k[i], x[i], y[i], l1[i, None], l2[i, None]
    a, b, c = uv[t[k, 0]], uv[t[k, 1]], uv[t[k, 2]]
    U[y, x] = a + l1 * (b - a) + l2 * (c - a)
    return U


def premul(rgba):
    a = rgba[..., 3:].astype(np.float32) / 255.
    return np.dstack([rgba[..., :3].astype(np.float32) * a, a])


def sample_img(pm, U):
    """掛け算済みの絵 pm から、位置 U(px) の色を拾う(線形)。絵の外は透明"""
    ok = np.isfinite(U[..., 0])
    m = np.where(ok[..., None], U, -9).astype(np.float32) - .5
    # 端数の丸めで元の画素からずれないように、ほぼ整数の所は整数にする
    r = np.round(m); m = np.where(np.abs(m - r) < 1e-4, r, m)
    return cv2.remap(pm, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)) * ok[..., None]


def grab(img, q):
    """位置 q(N,2 px)の値を拾う(線形)。数が多くてもよい"""
    n = len(q); m = 4096; r = -(-n // m); z = np.full((max(r, 1) * m, 2), -9, np.float32); z[:n] = np.asarray(q) - .5; z = z.reshape(-1, m, 2)
    o = cv2.remap(img, z[..., 0], z[..., 1], cv2.INTER_LINEAR); return o.reshape((-1,) + o.shape[2:])[:n]


def over(dst, src, alpha=1.):
    """dst(掛け算済み)に src を重ねる"""
    if alpha != 1.:
        src = src * alpha
    dst *= 1 - src[..., 3:]
    dst += src
    return dst


def draw_mesh(c, q, t, uv, pm, alpha=1.):
    """網目(頂点 q、三角形 t、絵の中の位置 uv)で曲げた絵 pm を、c(掛け算済み)に重ねる。動く範囲だけ計算する"""
    if not len(t):
        return c
    H, W = c.shape[:2]; p = q[np.unique(t)]
    x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, [W, H])
    if x0 >= x1 or y0 >= y1:
        return c
    over(c[y0:y1, x0:x1], sample_img(pm, raster(q - [x0, y0], t, uv, x1 - x0, y1 - y0)), alpha)
    return c
