# -*- coding: utf-8 -*-
"""LD の一括処理の部品。画像はすべて「元絵と同じ大きさ」の float RGBA(0〜1)で扱う。
方針: 生成したパーツと元絵の画素は混ぜない。元絵は「位置・大きさ・線の場所を測る」ためだけに使う。"""
import os, glob, json, math
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from key_unmix import key_unmix

# ---------------------------------------------------------------- 読み書き
def load_rgba(p):
    return np.array(Image.open(p).convert('RGBA')).astype(np.float32) / 255

def save_rgba(x, p):
    os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
    Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8)).save(p)

def raw_files(gdir, rid):
    fs = []
    for f in sorted(os.listdir(gdir)) if os.path.isdir(gdir) else []:
        if f.upper().startswith(rid.upper()) and f.lower().rsplit('.', 1)[-1] in ('png', 'jpg', 'jpeg', 'webp'):
            fs.append(os.path.join(gdir, f))
    return fs

def over(a, b):
    """a の上に b を重ねる(どちらも RGBA)"""
    ab = b[..., 3:]; aa = a[..., 3:]
    out_a = ab + aa * (1 - ab)
    out_c = (b[..., :3] * ab + a[..., :3] * aa * (1 - ab)) / np.maximum(out_a, 1e-6)
    return np.dstack([out_c, out_a])

def bbox(a, th=0.1):
    ys, xs = np.nonzero(a > th)
    if len(xs) == 0: return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1

# ---------------------------------------------------------------- 緑抜き・位置合わせ
def key(path, W, H, **kw):
    return clean_fringe(key_unmix(np.array(Image.open(path).convert('RGB')), W, H, **kw).astype(np.float32) / 255)

def clean_fringe(k, solid=.95, lift=.18):
    """縁(半透明)の画素で、すぐ内側の不透明な色より明らかに明るい物(緑が抜けて灰色・白っぽく残った物)を、内側の色にする。
    暗い髪の毛束のすき間の白い点・暗い輪郭線の外の明るいふちを消す。明るいパーツ(肌など)の縁は、そのまま。"""
    a = k[..., 3]; s = a > solid
    if not s.any(): return k
    from scipy import ndimage as ndi
    _, (iy, ix) = ndi.distance_transform_edt(~s, return_indices=True)
    Ci = k[..., :3][iy, ix]
    lum = lambda x: x @ np.array([.299, .587, .114], np.float32)
    bad = (a > 0.01) & ~s & (lum(k[..., :3]) > lum(Ci) + lift)
    out = k.copy(); out[..., :3][bad] = Ci[bad]
    return out

class Ref:
    """元絵。位置合わせの物差しにだけ使う。"""
    def __init__(self, path):
        self.rgba = load_rgba(path); self.H, self.W = self.rgba.shape[:2]
        self.rgb = self.rgba[..., :3]; self.opaque = self.rgba[..., 3] > .5
        g = cv2.cvtColor((self.rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        E = cv2.Canny(g, 50, 130)
        self.dt = cv2.distanceTransform(255 - E, cv2.DIST_L2, 5)

def contour_points(a, y0=None, y1=None):
    m = (a > .5).astype(np.uint8)
    c = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    ys, xs = np.nonzero(c)
    if y0 is not None: s = (ys >= y0) & (ys < y1); ys, xs = ys[s], xs[s]
    return xs.astype(np.float32), ys.astype(np.float32)

def chamfer(ref, xs, ys, s=1.0, dx=0.0, dy=0.0, cx=0.0, cy=0.0):
    X = (xs - cx) * s + cx + dx; Y = (ys - cy) * s + cy + dy
    ok = (X >= 0) & (X < ref.W - 1) & (Y >= 0) & (Y < ref.H - 1)
    if ok.sum() < 20: return 99.0
    return float(np.mean(np.minimum(ref.dt[Y[ok].astype(int), X[ok].astype(int)], 15)))

def fit_similarity(ref, layer):
    """パーツの外形線を元絵の線に合わせる倍率と移動を探す。戻り値: (そのままの距離, 最良の距離, s, dx, dy, cx, cy)"""
    xs, ys = contour_points(layer[..., 3])
    if len(xs) < 30: return None
    if len(xs) > 4000:
        idx = np.linspace(0, len(xs) - 1, 4000).astype(int); xs, ys = xs[idx], ys[idx]
    cx, cy = float(xs.mean()), float(ys.mean())
    d0 = chamfer(ref, xs, ys, 1, 0, 0, cx, cy); best = (d0, 1.0, 0, 0)
    for s in np.arange(0.86, 1.141, 0.02):
        for dx in range(-60, 61, 4):
            for dy in range(-60, 61, 4):
                v = chamfer(ref, xs, ys, s, dx, dy, cx, cy)
                if v < best[0]: best = (v, s, dx, dy)
    _, s0, dx0, dy0 = best
    for s in np.arange(s0 - 0.02, s0 + 0.021, 0.005):
        for dx in range(dx0 - 4, dx0 + 5):
            for dy in range(dy0 - 4, dy0 + 5):
                v = chamfer(ref, xs, ys, s, dx, dy, cx, cy)
                if v < best[0]: best = (v, s, dx, dy)
    return d0, best[0], best[1], best[2], best[3], cx, cy

def apply_similarity(layer, s, dx, dy, cx, cy):
    H, W = layer.shape[:2]
    M = np.float32([[s, 0, cx - s * cx + dx], [0, s, cy - s * cy + dy]])
    return cv2.warpAffine(layer, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0)).clip(0, 1)

def align(ref, layer, name, log, allow=True):
    """元絵の大きさに拡大した後、まだずれていれば(GPT などで)倍率と位置だけ直す。そのままで十分なら触らない。"""
    r = fit_similarity(ref, layer)
    if r is None: log[name] = dict(note='外形線が少なく、位置は測れない'); return layer
    d0, d1, s, dx, dy, cx, cy = r
    rec = dict(そのままの線のずれpx=round(d0, 2), 合わせた後px=round(d1, 2), 倍率=round(s, 3), 移動=[int(dx), int(dy)])
    if allow and d0 > 2.0 and d1 < 0.5 * d0 and d1 < 2.0:   # 補正は「はっきり良くなる」ときだけ(隠れた輪郭が多いパーツで誤って動かさない)
        rec['補正した'] = True; log[name] = rec
        return apply_similarity(layer, s, dx, dy, cx, cy)
    rec['補正した'] = False; log[name] = rec
    return layer

# ---------------------------------------------------------------- 分ける(形と位置だけ。色では拾わない)
def components(a, th=0.3, min_px=15, dilate=0):
    m = (a > th).astype(np.uint8)
    if dilate: m = cv2.dilate(m, np.ones((dilate, dilate), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        if st[i, 4] >= min_px:
            out.append(dict(mask=(lab == i), x0=st[i, 0], y0=st[i, 1], w=st[i, 2], h=st[i, 3], area=st[i, 4], cx=cen[i][0], cy=cen[i][1]))
    return out

def mask_layer(layer, m, grow=2):
    if grow: m = cv2.dilate(m.astype(np.uint8), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8)) > 0
    o = layer.copy(); o[..., 3] *= m; return o

def split_lr(layer, cx):
    """左右に離れているパーツを、かたまりごとに画面の左右へ分ける。
    左右にまたがるかたまり(頭のてっぺんでくっついた横髪など)は、中心付近でいちばん薄い列で切る。"""
    a = layer[..., 3]; H, W = a.shape
    L = np.zeros((H, W), bool); R = np.zeros_like(L)
    X = np.arange(W)[None, :]
    for c in components(a, th=0.05, min_px=10):
        m = c['mask']; left = (m & (X < cx)).sum(); right = (m & (X >= cx)).sum()
        if min(left, right) > 0.15 * c['area']:
            lo, hi = int(cx - 40), int(cx + 40)
            col = (a * m)[:, lo:hi].sum(0); cut = lo + int(np.argmin(col))
            L |= m & (X < cut); R |= m & (X >= cut)
        else:
            (L if c['cx'] < cx else R)[m] = True
    return mask_layer(layer, L, 1), mask_layer(layer, R, 1)

def thin_line_alpha(path, W, H, line_color):
    """細い線(下まつ毛・二重)は緑に溶けて描かれるので、色は線の色に固定し、濃さだけを取る"""
    im = np.array(Image.open(path).convert('RGB')).astype(np.float32)
    gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2]); B = np.median(im[gr > 200], 0)
    v = line_color * 255 - B
    A = np.clip(((im - B) @ v) / (v @ v), 0, 1); A[gr > 215] = 0
    return cv2.resize(A, (W, H), interpolation=cv2.INTER_LINEAR)

# ---------------------------------------------------------------- 目
def line_color_of(layer):
    a = layer[..., 3]; c = layer[..., :3][a > .9]
    return np.median(c, 0) if len(c) else np.array([.1, .07, .03])

def split_lashes(lash_all, lower_alpha):
    """上下のまつ毛(片目ぶん): 一番大きいかたまり = 上まつ毛。その下の縁より下にあるかたまり = 下まつ毛"""
    comps = components(lash_all[..., 3], th=0.3, min_px=8)
    if not comps: return None, None
    up = max(comps, key=lambda c: c['area'])
    U = up['mask']; H, W = U.shape
    bottom = np.full(W, -1.0)
    xs = np.where(U.any(0))[0]
    for x in xs: bottom[x] = np.where(U[:, x])[0].max()
    upper_m = U.copy(); lower_m = np.zeros_like(U)
    for c in comps:
        if c is up: continue
        x = int(np.clip(round(c['cx']), xs.min(), xs.max()))
        (lower_m if c['cy'] > bottom[x] + 2 else upper_m)[c['mask']] = True
    upper = mask_layer(lash_all, upper_m, 1)
    lower = np.zeros_like(lash_all); lower[..., :3] = line_color_of(upper)
    lower[..., 3] = lower_alpha * (cv2.dilate(lower_m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    return upper, lower

def split_brow_crease(brow_all, crease_alpha, line_color):
    """眉と二重(片目ぶん): 一番上にある、幅の広いかたまり = 眉。それより下 = 二重"""
    comps = components(brow_all[..., 3], th=0.25, min_px=12)
    if not comps: return None, None
    wide = [c for c in comps if c['w'] >= 0.5 * max(cc['w'] for cc in comps)]
    brow = min(wide, key=lambda c: c['cy'])
    bm = np.zeros_like(brow['mask']); cm = np.zeros_like(bm)
    for c in comps:
        (bm if c['cy'] <= brow['cy'] + 0.5 * brow['h'] + 2 else cm)[c['mask']] = True
    b = mask_layer(brow_all, bm, 1)
    cr = np.zeros_like(brow_all); cr[..., :3] = line_color
    cr[..., 3] = crease_alpha * (cv2.dilate(cm.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    if cr[..., 3].max() < .2: cr = None
    return b, cr

def eye_curves(lash, iris, lower):
    """上まぶた = 上まつ毛の下の縁 / 下まぶた = 下まつ毛の上の縁と黒目の下端に当てた放物線。白目は2本の間(処理で作る)。"""
    H, W = lash.shape[:2]
    comps = components(lash[..., 3], th=.5, min_px=20)
    L = max(comps, key=lambda c: c['area'])['mask']
    up = np.full(W, np.nan)
    for x in np.where(L.any(0))[0]: up[x] = np.where(L[:, x])[0].max()
    irm = iris[..., 3] > .5; iy, ix = np.nonzero(irm)
    icx, icy, ibot = ix.mean(), iy.mean(), iy.max()
    # 目頭・目じり = 黒目の左右それぞれで、上まぶたの線がいちばん下まで下りてくる列
    upf = np.where(np.isfinite(up), up, -1.0); c = int(round(icx))
    xa = int(np.argmax(upf[:c])); xb = c + int(np.argmax(upf[c:]))
    # 下まぶた: 目頭・目じりを必ず通り(重みを大きく)、下まつ毛の上の縁と黒目の下端に沿う放物線
    pts = [(xa, up[xa], 20.0), (xb, up[xb], 20.0)]
    if lower is not None:
        lw = lower[..., 3] > .3
        for x in np.where(lw.any(0))[0]:
            if xa < x < xb: pts.append((x, np.where(lw[:, x])[0].min(), 1.0))
    for x in range(c - 3, c + 4): pts.append((x, ibot + 2, 2.0))
    pts = np.array(pts, np.float32)
    p = np.polyfit(pts[:, 0], pts[:, 1], 2, w=pts[:, 2])
    X = np.arange(W); lo = np.polyval(p, X)
    # 下まつ毛がある所は、白目の下の端を、下まつ毛の上の縁にそろえる(白目が下の線にかぶらない)
    if lower is not None:
        lw = lower[..., 3] > .3; fix = lo.copy(); has = np.zeros(W, bool)
        for x in np.where(lw.any(0))[0]:
            if xa < x < xb: fix[x] = min(lo[x], np.where(lw[:, x])[0].min() + 0.5); has[x] = True
        if has.any():
            k = np.ones(5) / 5; sm = np.convolve(np.pad(fix, 2, mode='edge'), k, 'valid')
            lo = np.where(has, np.minimum(lo, sm), lo)
    return dict(up=up, lo=lo, xa=xa, xb=xb, icx=icx, icy=icy)

def white_from_ref(cur, ref, lash, iris):
    """元の絵の白目(明るく色の薄い所)+黒目の範囲から、下まぶたの線と目頭・目じりを決め直す(白目を、元の絵と同じ広さにする)"""
    H, W = lash.shape[:2]
    lb = bbox(lash[..., 3], .3); ib = bbox(iris[..., 3], .5)
    if lb is None or ib is None: return cur
    x0, y0, x1, y1 = lb[0] - 6, lb[1], lb[2] + 6, max(lb[3], ib[3]) + 8
    rgb = ref.rgb; a = ref.rgba[..., 3]
    # 白目 = 明るい所 + 影になった白目(灰色〜うす紫。肌のような赤み・黄みが無い所)
    bright = (rgb.min(2) > .78) & (rgb.max(2) - rgb.min(2) < .12) & (a > .9)
    shade = (rgb.mean(2) > .45) & (rgb[..., 2] - rgb[..., 0] > -.04) & (rgb.max(2) - rgb.min(2) < .2) & (a > .9)
    bright |= shade
    reg = np.zeros((H, W), bool); reg[y0:y1, x0:x1] = True
    m = (bright | (iris[..., 3] > .5)) & reg & ~(lash[..., 3] > .5)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    k = lab[int(round(cur['icy'])), int(round(cur['icx']))]
    if k <= 0: return cur
    from scipy import ndimage as ndi
    m = ndi.binary_fill_holes(lab == k)
    xs = np.nonzero(m.any(0))[0]
    if len(xs) < 5: return cur
    lo = cur['lo'].copy(); up = cur['up']
    for x in xs: lo[x] = max(np.nonzero(m[:, x])[0].max() + 0.5, up[x] if np.isfinite(up[x]) else 0)
    xa, xb = int(xs.min()), int(xs.max())
    for x in range(W):
        if (x < xa or x > xb) and np.isfinite(up[x]): lo[x] = up[x]
    # なめらかに: 目頭〜目じりの間を、4次の式でならす(とがり・ぎざぎざを消す)。端は上まぶたへ戻す
    X = np.arange(xa, xb + 1); p = np.polyfit(X, lo[xa:xb + 1], 4); lo2 = lo.copy(); lo2[xa:xb + 1] = np.polyval(p, X)
    upf = np.where(np.isfinite(up), up, lo2); lo2 = np.maximum(lo2, upf)
    return dict(cur, lo=lo2, xa=xa, xb=xb, white_mask=m)

def make_white(lash, curve, H, W, ref=None, iris=None):
    """白目を作る: 上下のまぶたの間で、黒目の中心からまつ毛の線を越えずにつながる所。上側にうすい影。"""
    up = np.where(np.isfinite(curve['up']), curve['up'], np.inf); lo = curve['lo']
    Y = np.arange(H)[:, None]; X = np.arange(W)[None, :]
    m = (Y > up[None, :] - 3) & (Y < lo[None, :] + 1) & (X >= curve['xa']) & (X <= curve['xb'])
    wall = cv2.dilate((lash[..., 3] > .4).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    n, lab = cv2.connectedComponents((m & ~wall).astype(np.uint8))
    k = lab[int(round(curve['icy'])), int(round(curve['icx']))]
    if k > 0: m = (cv2.dilate((lab == k).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & m
    # 縁は、上下の線からの距離で、なめらかに(ぎざぎざにしない)
    upv = np.where(np.isfinite(up), up, 0)[None, :]; lov = lo[None, :]
    soft = np.clip(Y - (upv - 2) + .5, 0, 1) * np.clip(lov - Y + .5, 0, 1)
    reg = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    a = (soft * reg).astype(np.float32)
    d = np.clip((Y - np.where(np.isfinite(up), up, 0)[None, :]) / 7.0, 0, 1)          # 上まぶたから離れるほど白く
    top = np.array([0.80, 0.79, 0.84]); bot = np.array([0.98, 0.98, 0.99])
    col = top[None, None, :] * (1 - d[..., None]) + bot[None, None, :] * d[..., None]
    if ref is not None and curve.get('white_mask') is not None:
        # 元の絵(R00)の白目の色(上まつ毛の下の影も)をそのまま使う。黒目やまつ毛に隠れていた所は、周りの白目の色で埋める
        wm = curve['white_mask'] & ~(iris[..., 3] > .5 if iris is not None else False) & ~(lash[..., 3] > .3)
        R8 = (ref.rgb * 255).astype(np.uint8); fillm = (a > 0) & ~wm
        box = cv2.dilate(a.astype(np.uint8) if a.dtype != np.uint8 else a, np.ones((9, 9), np.uint8)) > 0
        src = R8.copy(); src[~wm & box] = 0
        # 白目は、元の絵の白目の明るい所の色1色で、ベタ塗り(影や混ざった色は使わない)
        px = ref.rgb[wm]
        if len(px) >= 10:
            lum = px @ np.array([.299, .587, .114], np.float32)
            white = np.median(px[lum >= np.percentile(lum, 60)], 0)
        else:
            white = bot
        col = np.broadcast_to(white[None, None, :], (H, W, 3)).copy()
    return np.dstack([col, a]).astype(np.float32)

# ---------------------------------------------------------------- 口
OPENEKO_FACE_W = 286.0
OPENEKO_MOUTH = {'mouth_a': (40, 28), 'mouth_i': (46, 13), 'mouth_u': (19, 19), 'mouth_o': (31, 30), 'mouth_joy': (46, 30)}
MOUTH_ORDER = ['mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_joy']   # 依頼文の並び(左から)

def find_mouth_line(ref, face_box, y_min=None):
    """元絵の閉じた口の線を探す(測るだけ)。見つからなければ顔の比率から推定。"""
    x0, y0, x1, y1 = face_box; fw, fh = x1 - x0, y1 - y0; cx = (x0 + x1) / 2
    sx0, sx1 = int(cx - 0.25 * fw), int(cx + 0.25 * fw); sy0, sy1 = int(y0 + 0.60 * fh), int(y0 + 0.92 * fh)
    if y_min is not None: sy0 = max(sy0, int(y_min))   # 目より下から探す
    sl = ref.rgb[sy0:sy1, sx0:sx1]; op = ref.opaque[sy0:sy1, sx0:sx1]
    skin = np.median(sl[op].reshape(-1, 3), 0)
    d = np.linalg.norm(sl - skin, axis=2) * op
    m = d > 0.11
    comps = [c for c in components(m.astype(np.float32), th=.5, min_px=4)]
    comps = [c for c in comps if c['w'] >= 3 * c['h'] or c['w'] > 0.08 * fw]
    if comps:
        keep = np.zeros_like(m)
        main = max(comps, key=lambda c: c['w'] - 2.0 * abs(c['cx'] + sx0 - cx))   # 幅が広く、顔の中心に近い線
        for c in comps:
            if abs(c['cy'] - main['cy']) < 8: keep |= c['mask']
        ys, xs = np.nonzero(keep); w = d[keep]
        cols = np.unique(xs); cy = np.array([np.average(ys[xs == c], weights=w[xs == c]) for c in cols])
        p = np.polyfit(cols, cy, 2) if len(cols) > 5 else np.polyfit(cols, cy, 1)
        xa, xb = cols.min(), cols.max(); xm = (xa + xb) / 2
        col = sl[keep]; dk = np.argsort(np.linalg.norm(col - skin, axis=1))[-max(1, len(col) // 3):]
        # 線の太さは、元の絵の線の太さを測る(まん中あたりの列で、線が何行あるか)
        mid = cols[(cols > xa + .25 * (xb - xa)) & (cols < xb - .25 * (xb - xa))]
        th_ = float(np.mean([(xs == c).sum() for c in mid])) if len(mid) else 2.0
        return dict(x0=float(xa + sx0), x1=float(xb + sx0), yl=float(np.polyval(p, xa) + sy0), ym=float(np.polyval(p, xm) + sy0),
                    yr=float(np.polyval(p, xb) + sy0), color=np.median(col[dk], 0).tolist(), thick=float(np.clip(th_ * 0.95, 1.2, 4.0)), found=True)
    w = 0.18 * fw; y = y0 + 0.74 * fh
    return dict(x0=cx - w / 2, x1=cx + w / 2, yl=y - 3, ym=y + 2, yr=y - 3, color=[.5, .32, .27], thick=2.0, found=False)

def curve_mouth(L, H, W, corner=0.0, sag_add=0.0):
    SS = 4; xm = (L['x0'] + L['x1']) / 2
    ox, oy = int(L['x0'] - 40), int(L['ym'] - 40); bw, bh = int(L['x1'] - L['x0'] + 80), 80
    img = np.zeros((bh * SS, bw * SS), np.float32)
    xs = np.linspace(L['x0'], L['x1'], 200)
    A = np.polyfit([L['x0'], xm, L['x1']], [L['yl'] - corner, L['ym'] + sag_add, L['yr'] - corner], 2); ys = np.polyval(A, xs)
    t = np.linspace(0, 1, len(xs)); th = L['thick'] * (0.45 + 0.55 * np.sin(np.pi * t) ** 0.6)
    for i in range(len(xs) - 1):
        cv2.line(img, (int((xs[i] - ox) * SS), int((ys[i] - oy) * SS)), (int((xs[i + 1] - ox) * SS), int((ys[i + 1] - oy) * SS)), 1.0, max(1, int(round(th[i] * SS))), cv2.LINE_AA)
    a = cv2.resize(img, (bw, bh), interpolation=cv2.INTER_AREA)
    o = np.zeros((H, W, 4), np.float32)
    y0, x0 = max(oy, 0), max(ox, 0); o[y0:oy + bh, x0:ox + bw, 3] = np.clip(a[y0 - oy:, x0 - ox:], 0, 1)[:H - y0, :W - x0]
    o[..., :3] = np.array(L['color'], np.float32)
    return o

def place_mouth(shape_rgba, target_wh, center_x, top_y):
    """切り出した口の形(小さい画像)を、目標の幅×高さ(比率は保つ)にして、中心x・上端y に置く"""
    h, w = shape_rgba.shape[:2]; tw, th = target_wh
    s = math.sqrt((tw / w) * (th / h))
    nw, nh = max(2, int(round(w * s))), max(2, int(round(h * s)))
    return cv2.resize(shape_rgba, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR).clip(0, 1), s

def split_mouth_sheet(sheet):
    """口5つを並べた画像から、左から順に5つ切り出す"""
    comps = components(sheet[..., 3], th=0.15, min_px=60, dilate=7)
    comps.sort(key=lambda c: c['area'], reverse=True)
    comps = sorted(comps[:5], key=lambda c: c['cx'])
    shapes = []
    for c in comps:
        x0, y0, w, h = c['x0'], c['y0'], c['w'], c['h']
        crop = sheet[y0:y0 + h, x0:x0 + w].copy(); crop[..., 3] *= c['mask'][y0:y0 + h, x0:x0 + w]
        b = bbox(crop[..., 3], .05); crop = crop[b[1]:b[3], b[0]:b[2]]
        shapes.append(crop)
    return shapes

# ---------------------------------------------------------------- 前髪
def split_front(front, face, cut_margin=4, hold=15, fade=30):
    """切り口 = 顔の肌が毛束の下から最初に見える高さ。その下の毛束のかたまりを左から順に束にする(数は問わない)。"""
    H, W = front.shape[:2]; A = front[..., 3]
    b = bbox(A, .02); bx0, by0, bx1, by1 = b
    vis = (face[..., 3] > .5) & (A < .1)
    rows = np.where(vis[:, bx0:bx1].any(1))[0]
    rows = rows[rows > by0]
    cutY = int(rows.min() + cut_margin) if len(rows) else int(by0 + 0.55 * (by1 - by0))
    Y = np.arange(H)[:, None] * np.ones((1, W))
    below = (A > .5) & (Y >= cutY + 12)               # 切り口のすぐ下では束どうしがつながっているので、少し下で分ける
    comps = [c for c in components(below.astype(np.float32), th=.5, min_px=600)]
    comps.sort(key=lambda c: c['cx'])
    fadeA = 1 - np.clip((Y - (cutY + hold)) / float(fade), 0, 1)
    base = front.copy(); base[..., 3] = A * fadeA
    chunks = []
    if comps:
        lab = np.zeros((H, W), np.int32)
        for i, c in enumerate(comps): lab[c['mask']] = i + 1
        _, (iy, ix) = ndi.distance_transform_edt(lab == 0, return_indices=True)
        near = lab[iy, ix]; zone = (Y >= cutY) & (A > .02)
        for i, c in enumerate(comps):
            ch = front.copy(); ch[..., 3] = A * zone * (near == i + 1) * np.clip((Y - cutY) / 10.0, 0, 1)   # 上の端はなじませる(土台と重なる。揺れても切れ目が線にならない)
            r = ch[cutY:cutY + 25, :, 3] > .3
            px = float(np.where(r)[1].mean()) if r.any() else float(c['cx'])
            chunks.append(dict(layer=ch, pivot=(px, float(cutY))))
    else:
        base = front.copy()
    return base, chunks, dict(cutY=cutY, hold=hold, fade=fade, count=len(chunks), front_box=b)

# ---------------------------------------------------------------- 首
def clean_neck(neck, face, rise=0.45):
    """首を「オペねこ型」に作り直す。正面で見えている所(あごの下〜襟)は Gemini の絵のまま使い、
    それより上(顔の下に隠れる所)は捨てて、首の左右の線をまっすぐ上へ伸ばした柱にする。
    柱の中はあごの下の影の色、左右に細い輪郭線。顔を傾けても、あごの線や影の帯が二重に出ない。"""
    H, W = neck.shape[:2]
    F = face[..., 3] > .5; na = neck[..., 3]
    Fd = cv2.dilate(F.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    vis = (na > .5) & ~Fd
    if vis.sum() < 100: return neck, 0
    ys = np.where(vis.any(1))[0]; vtop = int(ys.min())
    # 首の柱の左右: 見えている所の上の方(20px)の行の左右の端
    L_, R_ = [], []
    for y in range(vtop, min(vtop + 20, H)):
        xs = np.where(na[y] > .5)[0]
        if len(xs): L_.append(xs.min()); R_.append(xs.max())
    xl, xr = int(np.median(L_)), int(np.median(R_))
    fb = bbox(face[..., 3], .5); ytop = int(fb[1] + rise * (fb[3] - fb[1]))      # 柱の上端(顔の中ほど。顔の下に隠れる)
    # 色: あごのすぐ下の影の色 / 首の左右の輪郭線の色
    band = vis & (np.arange(H)[:, None] < vtop + 10) & (np.arange(W)[None, :] > xl + 4) & (np.arange(W)[None, :] < xr - 4)
    shadow = np.median(neck[..., :3][band], 0) if band.sum() > 10 else np.median(neck[..., :3][vis], 0)
    edge = vis & (cv2.morphologyEx((na > .5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0)
    ec = neck[..., :3][edge]; line = np.median(ec[ec.mean(1) <= np.percentile(ec.mean(1), 30)], 0) if len(ec) else shadow * .6
    out = neck.copy()
    keep = vis | ((na > .05) & ~Fd & (np.arange(H)[:, None] >= vtop))                   # 見えている所(と、その縁)だけ残す
    out[..., 3] *= keep
    # 柱(上端〜見えている所の少し下まで。見えている所とは、見えている側が上に来る)
    # 列ごとに「その列で首が見えている所」の少し下までつなぐ(あごがV字でも、すき間を作らない)
    kept = out[..., 3] > .5
    col = np.zeros((H, W), np.float32)
    for x in range(xl, xr + 1):
        ks = np.where(kept[:, x])[0]; yb = int(ks.min()) + 3 if len(ks) else vtop + 4
        col[ytop:yb, x] = 1
    colc = np.zeros((H, W, 3), np.float32); colc[...] = shadow
    lw = 2
    colc[:, xl:xl + lw] = line; colc[:, xr - lw + 1:xr + 1] = line
    pillar = np.dstack([colc, col])
    out = over(pillar, out)
    return out, int(col.sum())

# ---------------------------------------------------------------- 顔パーツシート(F01)
# 1段目: 左目のまつ毛 / 左の黒目 / 右の黒目 / 右目のまつ毛   2段目: 左の眉 / 左の二重 / 右の二重 / 右の眉   3段目: 口5つ
# 読み取ったパーツを元絵の位置に戻し、「R07〜R10 を1枚ずつ頼んだ時と同じ形の画像」(緑背景・元絵と同じ大きさ)を作る。
# そこから先は、いままでの処理がそのまま使える。
SHEET_LAYOUT = [4, 4, 5]
GREEN = np.array([0, 255, 0], np.uint8)

def _runs(v, gap):
    idx = np.where(v)[0]
    if len(idx) == 0: return []
    out = []; s = p = idx[0]
    for i in idx[1:]:
        if i - p > gap: out.append((s, p + 1)); s = i
        p = i
    out.append((s, p + 1)); return out

def sheet_cells(k):
    """緑を抜いたシートを 段 → 段の中を左から に切る。戻り値: 段ごとの箱のリスト"""
    a = k[..., 3] > .25
    rows = [r for r in _runs(a.sum(1) > 2, 15) if r[1] - r[0] > 6]
    cells = []
    for y0, y1 in rows:
        cols = [c for c in _runs(a[y0:y1].sum(0) > 0, 25) if c[1] - c[0] > 6]
        cells.append([(int(x0), int(y0), int(x1), int(y1)) for x0, x1 in cols])
    # 眉と二重が上下にずれて並ぶと、1段が2段に割れる。割れた隣の2段を足すと決まった数になる所は、1段にまとめる
    for _ in range(3):
        if len(cells) <= len(SHEET_LAYOUT): break
        for i in range(len(cells) - 1):
            if len(cells[i]) + len(cells[i + 1]) in SHEET_LAYOUT and len(cells[i]) not in SHEET_LAYOUT:
                m = sorted(cells[i] + cells[i + 1]); cells[i:i + 2] = [m]; break
            if len(cells[i]) + len(cells[i + 1]) == 4 and len(cells[i]) == 2:
                m = sorted(cells[i] + cells[i + 1]); cells[i:i + 2] = [m]; break
    return cells

def _gray(rgb): return rgb @ np.array([.299, .587, .114], np.float32)

def _match_dark(T0, dark_ref, region, scales):
    H, W = dark_ref.shape
    rx0, ry0, rx1, ry1 = [int(round(v)) for v in region]
    rx0, ry0 = max(rx0, 0), max(ry0, 0); rx1, ry1 = min(rx1, W), min(ry1, H)
    S = dark_ref[ry0:ry1, rx0:rx1]; best = None
    for s in scales:
        t = cv2.resize(T0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= S.shape[0] or t.shape[1] >= S.shape[1] or t.size < 30 or t.std() < 1e-4: continue
        r = cv2.matchTemplate(S, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, ml = cv2.minMaxLoc(r)
        if best is None or mx > best[0]: best = (float(mx), float(s), rx0 + ml[0], ry0 + ml[1])
    return best

def _match_rgb(part, s, rgb_ref, region):
    H, W = rgb_ref.shape[:2]
    rx0, ry0, rx1, ry1 = [int(round(v)) for v in region]
    rx0, ry0 = max(rx0, 0), max(ry0, 0); rx1, ry1 = min(rx1, W), min(ry1, H)
    t = cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    m = np.ascontiguousarray((t[..., 3:] > .6).astype(np.float32).repeat(3, 2))
    r = cv2.matchTemplate(np.ascontiguousarray(rgb_ref[ry0:ry1, rx0:rx1]), np.ascontiguousarray(t[..., :3]), cv2.TM_SQDIFF, mask=m)
    _, _, mn, _ = cv2.minMaxLoc(r)
    return rx0 + mn[0], ry0 + mn[1]

def _match_chamfer(part, s, ref, region):
    """細い線(二重)用: 線の画素が元絵の線(エッジ)に一番近くなる位置"""
    t = cv2.resize(part[..., 3], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ys, xs = np.nonzero(t > .3)
    if len(xs) < 5: return None
    rx0, ry0, rx1, ry1 = [int(round(v)) for v in region]; best = None
    for y in range(ry0, max(ry0 + 1, ry1 - t.shape[0])):
        for x in range(rx0, max(rx0 + 1, rx1 - t.shape[1])):
            X = xs + x; Y = ys + y
            ok = (X >= 0) & (X < ref.W) & (Y >= 0) & (Y < ref.H)
            if ok.mean() < .9: continue
            d = float(ref.dt[Y[ok], X[ok]].mean())
            if best is None or d < best[0]: best = (d, x, y)
    return best

def face_sheet(path, ref, face_box, outdir, strong=True):
    """シートを読み取り、outdir に R07/R08/R09/R10 の画像を作る。戻り値: (できたか, 記録, 問題のリスト)"""
    raw = np.array(Image.open(path).convert('RGB'))
    SH, SW = raw.shape[:2]
    k = key(path, SW, SH, strong_despill=strong)
    cells = sheet_cells(k); log = dict(段ごとの数=[len(c) for c in cells]); problems = []
    if [len(c) for c in cells] != SHEET_LAYOUT:
        problems.append(f'F01: シートの並びが {log["段ごとの数"]} でした({SHEET_LAYOUT} のはず)。頼み直してください')
        return False, log, problems
    H, W = ref.H, ref.W
    dark_ref = (1 - _gray(ref.rgb)) * ref.rgba[..., 3]
    fx0, fy0, fx1, fy1 = face_box; fw = max(fx1 - fx0, 1.3 * (fy1 - fy0)); mid = (fx0 + fx1) / 2
    def crop(b, pad=6):
        x0, y0, x1, y1 = b
        return max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, SW), min(y1 + pad, SH)
    def part(b):
        x0, y0, x1, y1 = crop(b); return k[y0:y1, x0:x1].copy()
    canv = {rid: np.zeros((H, W, 3), np.uint8) + np.array([0, 255, 0], np.uint8) for rid in ('R07', 'R08', 'R09')}
    def paste(rid, b, s, x, y):
        x0, y0, x1, y1 = crop(b)
        rr = cv2.resize(raw[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        aa = cv2.resize(k[y0:y1, x0:x1, 3], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        m = cv2.dilate((aa > .01).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        h, w = m.shape; x, y = int(x), int(y)
        X0, Y0 = max(x, 0), max(y, 0); X1, Y1 = min(x + w, W), min(y + h, H)
        if X1 <= X0 or Y1 <= Y0: return
        sub = m[Y0 - y:Y1 - y, X0 - x:X1 - x]
        canv[rid][Y0:Y1, X0:X1][sub] = rr[Y0 - y:Y1 - y, X0 - x:X1 - x][sub]
    # まつ毛: 暗さの形で、倍率と位置を探す(倍率は、まつ毛の幅が顔の幅の 15〜45% になる範囲)
    lash = {}
    for side, b in (('L', cells[0][0]), ('R', cells[0][3])):
        p_ = part(b); T0 = (1 - _gray(p_[..., :3])) * p_[..., 3]; wl = p_.shape[1]
        half = (fx0 - .05 * fw, fy0 + .2 * fw, mid + .05 * fw, fy0 + .8 * fw) if side == 'L' else (mid - .05 * fw, fy0 + .2 * fw, fx1 + .05 * fw, fy0 + .8 * fw)
        r = _match_dark(T0, dark_ref, half, np.arange(.15 * fw / wl, .45 * fw / wl, .004 * fw / wl))
        if r is None: problems.append(f'F01: {side}目のまつ毛の位置が見つかりません'); return False, log, problems
        sc, s, x, y = r
        sc, s, x, y = _match_dark(T0, dark_ref, (x - 15, y - 15, x + wl * s + 15, y + p_.shape[0] * s + 15), np.arange(s * .97, s * 1.03, s * .0025))
        lash[side] = (s, x, y, p_.shape[1] * s, p_.shape[0] * s)
        log['まつ毛_' + side] = dict(一致=round(sc, 3), 倍率=round(s, 4), x=int(x), y=int(y))
        if sc < .3: problems.append(f'F01: {side}目のまつ毛の一致が低い({sc:.2f})。置いた場所を確認してください')
        paste('R08', b, s, x, y)
    # 左右のまつ毛の倍率は、ほぼ同じはず。大きく違えば、一致の高い方の倍率の近くで、もう片方を探し直す
    sL, sR = lash['L'][0], lash['R'][0]
    if max(sL, sR) / max(1e-6, min(sL, sR)) > 1.15:
        good = 'L' if log['まつ毛_L']['一致'] >= log['まつ毛_R']['一致'] else 'R'; bad = 'R' if good == 'L' else 'L'
        sg = lash[good][0]; b = cells[0][0] if bad == 'L' else cells[0][3]
        p_ = part(b); T0 = (1 - _gray(p_[..., :3])) * p_[..., 3]
        half = (fx0 - .05 * fw, fy0 + .2 * fw, mid + .05 * fw, fy0 + .8 * fw) if bad == 'L' else (mid - .05 * fw, fy0 + .2 * fw, fx1 + .05 * fw, fy0 + .8 * fw)
        r = _match_dark(T0, dark_ref, half, np.arange(sg * .95, sg * 1.05, sg * .005))
        if r:
            sc, s, x, y = r; lash[bad] = (s, x, y, p_.shape[1] * s, p_.shape[0] * s)
            log['まつ毛_' + bad] = dict(一致=round(sc, 3), 倍率=round(s, 4), x=int(x), y=int(y), 探し直した=True)
            canv['R08'][:] = GREEN
            for side_, bb in (('L', cells[0][0]), ('R', cells[0][3])): paste('R08', bb, lash[side_][0], lash[side_][1], lash[side_][2])
    S = (lash['L'][0] + lash['R'][0]) / 2
    for side, b in (('L', cells[0][1]), ('R', cells[0][2])):
        s_, lx, ly, lw, lh = lash[side]
        x, y = _match_rgb(part(b), S, ref.rgb, (lx - 10, ly - 10, lx + lw + 10, ly + lh + 30))
        paste('R07', b, S, x, y); log['黒目_' + side] = dict(x=int(x), y=int(y))
    for side, b in (('L', cells[1][0]), ('R', cells[1][3])):          # 眉: まつ毛の上で探す
        s_, lx, ly, lw, lh = lash[side]; p_ = part(b)
        r = _match_dark((1 - _gray(p_[..., :3])) * p_[..., 3], dark_ref, (lx - .4 * lw, ly - 1.6 * lh, lx + 1.4 * lw, ly + .2 * lh), np.arange(S * .9, S * 1.1, S * .01))
        if r: paste('R09', b, r[1], r[2], r[3]); log['眉_' + side] = dict(一致=round(r[0], 3), x=int(r[2]), y=int(r[3]))
    for side, b in (('L', cells[1][1]), ('R', cells[1][2])):          # 二重: まつ毛のすぐ上、元絵の線に合わせる
        s_, lx, ly, lw, lh = lash[side]; p_ = part(b)
        r = _match_chamfer(p_, S, ref, (lx - .1 * lw, ly - .6 * lh, lx + 1.1 * lw, ly + .5 * lh))
        if r: paste('R09', b, S, r[1], r[2]); log['二重_' + side] = dict(線との距離px=round(r[0], 2), x=int(r[1]), y=int(r[2]))
    os.makedirs(outdir, exist_ok=True)
    for rid, c in canv.items(): Image.fromarray(c).save(os.path.join(outdir, rid + '.png'))
    y0 = max(min(b[1] for b in cells[2]) - 20, 0); y1 = min(max(b[3] for b in cells[2]) + 20, SH)
    Image.fromarray(raw[y0:y1]).save(os.path.join(outdir, 'R10.png'))
    return True, log, problems
