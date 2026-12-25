# 緑背景の画像から、パーツを抜き出す(共通の処理)。透明度は緑っぽさから決め、色は「緑と混ざった分」を差し引いて本来の色に戻す。
# python key_unmix.py 入力画像 出力PNG [元絵の幅 高さ]
import os, sys, numpy as np, cv2
from PIL import Image
def _background(gr, start=30, width=150, flood_th=60, flood_px=10):
    bg = gr > start + .8 * width
    if flood_px:
        conn = gr > flood_th; k = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        for _ in range(int(flood_px)):
            nb = cv2.dilate(bg.astype(np.uint8), k).astype(bool) & conn
            if (nb == bg).all(): break
            bg = nb | bg
    return bg

def inside_weight(gr, start=30, width=150, band=3, flood_th=60, flood_px=10):
    """背景の緑から band px より内側を 1 にする重み。
    緑のスカートや緑の瞳など、絵の中の緑は背景と輪郭線で隔てられているので、
    緑っぽさだけで透明にしたり緑を抑えたりしない。背景に接する縁(band px)だけを従来どおり抜く。
    毛先のすき間のような細い緑(純粋な緑まで届かない)は、背景から緑っぽさ flood_th 以上の画素を伝って
    flood_px px までを背景の続きとみなす(輪郭線で隔てられた服の緑には届かない)。"""
    if band is None or not (gr > start + .8 * width).any(): return np.zeros(gr.shape, np.float32)
    bg = _background(gr, start, width, flood_th, flood_px)
    d = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 3)
    t = np.clip((d - band) / 2.0, 0, 1)
    return (t * t * (3 - 2 * t)).astype(np.float32)

# ---------------------------------------------------------------- 緑のにじみを戻す
SPILL = os.environ.get('LD_SPILL', '1') != '0'      # False(環境変数 LD_SPILL=0)で、にじみ直しを切る(前の抜き方と同じ結果になる)
INNER_RAW = os.environ.get('LD_INNER_RAW', '0') == '1'   # True(環境変数 LD_INNER_RAW=1)で、縁より内側を元の絵の色のままにする。標準は False(前と同じで、緑がかった髪・服の緑を抑える)
SPILL_BAND = 7       # 背景から何 px 内側までを直すか(長い辺 1152 の時。大きさに比例させる)

def _ycc(im):
    y = im @ np.array([.299, .587, .114], np.float32)
    return y, np.stack([(im[..., 2] - y) * .564, (im[..., 0] - y) * .713], -1)

def _rgb(y, c):
    r = y + c[..., 1] / .713; b = y + c[..., 0] / .564
    return np.stack([r, (y - .299 * r - .114 * b) / .587, b], -1)

def unspill(im, bg, B, band=SPILL_BAND):
    """背景の近くで、色合いだけが緑へ寄った所を戻す。
    JPEG は明るさを細かく、色合いを粗く残すので、背景の緑が輪郭線を越えて内側の数 px までにじむ(肌がカーキ色、白が黄緑に見える)。
    明るさは信じ、色合いは「近くの、背景から離れた、同じくらいの明るさの所」の色 F から取る。
    直すのは F から背景の緑へ向かう向きのずれだけ。緑の服や髪は、内側も同じ緑なので F も緑になり、ずれ 0 で変わらない。
    戻り値: (直した絵, 直した割合 0〜1)"""
    H, W = bg.shape; k = max(1., max(H, W) / 1152.); D = band * k
    d = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 5); m = (~bg) & (d <= D)
    t_map = np.zeros((H, W), np.float32)
    if not m.any(): return im, t_map
    y, c = _ycc(im); cb = _ycc(np.asarray(B, np.float32)[None])[1][0]
    trust = np.clip((d - 1.2 * k) / (D + 2 * k - 1.2 * k), 0, 1) ** 3      # 背景から離れた所ほど信じる
    iy, ix = np.nonzero(m); n = len(iy); P = c[iy, ix]; Y = y[iy, ix]
    sw = np.full(n, 1e-6, np.float32); sF = np.zeros((n, 2), np.float32); nw = np.full(n, 1e-6, np.float32); nF = np.zeros((n, 2), np.float32); nY = np.zeros(n, np.float32); R = int(np.ceil(D * 1.7)); st = max(1, int(round(k)))
    for dy in range(-R, R + 1, st):
        for dx in range(-R, R + 1, st):
            r2 = dx * dx + dy * dy
            if r2 > R * R: continue
            jy, jx = iy + dy, ix + dx; ok = (jy >= 0) & (jy < H) & (jx >= 0) & (jx < W)
            jy = np.where(ok, jy, 0); jx = np.where(ok, jx, 0); w = trust[jy, jx] * ok
            q = np.flatnonzero(w > 1e-3)
            if not len(q): continue
            F = c[jy[q], jx[q]]; w0 = w[q] * np.exp(-r2 / (2 * (.8 * D) ** 2)) * (y[jy[q], jx[q]] > 60); nw[q] += w0; nF[q] += w0[:, None] * F; nY[q] += w0 * y[jy[q], jx[q]]
            v = cb - F; e = P[q] - F; t = (e * v).sum(1) / np.maximum((v * v).sum(1), 1.); perp = ((e - t[:, None] * v) ** 2).sum(1)
            w = w[q] * np.exp(-r2 / (2 * (.8 * D) ** 2) - (y[jy[q], jx[q]] - Y[q]) ** 2 / (2 * 20. ** 2) - perp / (2 * 6. ** 2)) * (t > -.06)
            sw[q] += w; sF[q] += w[:, None] * F
    F = sF / sw[:, None]; conf = np.clip(sw / .02, 0, 1)[:, None]; dk = np.clip((115 - Y) / 45, 0, 1)[:, None]
    # 輪郭線のような暗い所は、まわりが全部にじんでいて手本が無い。すぐ内側の塗りの色を、暗く薄くした色にする(肌の線は茶、紺の服の線は紺)
    near = nF / np.maximum(nY, 1e-3)[:, None] * np.clip(nw / .02, 0, 1)[:, None]
    F = F * conf + P * (1 - conf)
    v = cb - F; t = np.clip(((P - F) * v).sum(1) / np.maximum((v * v).sum(1), 1.), 0, 1); fade = np.clip((D - d[iy, ix]) / (1.5 * k), 0, 1)[:, None]
    light = P - t[:, None] * v                       # 明るい所: 緑の向きのずれだけを引く(元の色むらは残る)
    q = _ycc(im[iy, ix])[1]; cap = .16 * Y; g = (q @ cb) / np.linalg.norm(cb)                # g: 色合いが緑へどれだけ寄っているか
    line = .7 * near * Y[:, None]; line = line * np.minimum(1, cap / np.maximum(np.linalg.norm(line, axis=1), 1e-3))[:, None]
    lg = (line @ cb) / np.linalg.norm(cb); near_line = np.clip((g - lg) / 6, 0, 1)[:, None]  # 暗い所: 線の色より緑へ寄っている分だけ、線の色にそろえる
    dim = P * (1 - near_line) + line * near_line
    out = im.copy(); new = light * (1 - dk) + dim * dk; new = P + (new - P) * fade
    rb = im[iy, ix][:, [0, 2]].mean(1); Yn = Y - .65 * dk[:, 0] * fade[:, 0] * np.clip(Y - rb, 0, None) * near_line[:, 0]     # 線に混ざった緑の明るさも引く(線が薄くならない)
    out[iy, ix] = _rgb(Yn, new).clip(0, 255); t_map[iy, ix] = np.linalg.norm(new - P, axis=1) / np.linalg.norm(cb)
    return out, t_map

def pockets(im, gr, bg, B, small=5):
    """指の間のような、細いすき間に残った背景。純粋な緑まで届かないので背景とみなされず、灰色や緑の塊で残る。
    背景とみなすのは、細くて(半径 small px まで)、色の向きが背景の緑とほぼ同じ(赤と青がほとんど無い)所だけ。緑の飾り・瞳・髪は、赤か青もそれなりにある。
    1) 線で囲まれて、背景とつながっていないすき間  2) 奥が細くなって、背景とつながっているすき間
    3) 暗い線にはさまれた、ごく細いすき間(線の色が混ざって緑が弱いので、色の条件をゆるめる)
    戻り値: 透明にする割合 0〜1"""
    k = max(1., max(gr.shape) / 1152.); m = ((gr > 25) & ~bg).astype(np.uint8); out = np.zeros(gr.shape, np.float32)
    n, lb, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    if n < 2: return out
    db = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 5)
    ratio = np.maximum(im[..., 0], im[..., 2]) / np.maximum(im[..., 1], 1); dark = im @ np.float32([.299, .587, .114]) < 100
    near = cv2.dilate(bg.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0; H, W = gr.shape
    def clear(s, q, pk): out[s] = np.maximum(out[s], np.where(q, np.clip((gr[s] - 25) / (.85 * pk - 25), 0, 1), 0))
    rad = lambda q: cv2.distanceTransform(np.pad(q, 1).astype(np.uint8), cv2.DIST_L2, 3).max()
    for i in range(1, n):
        x, yy, w, h, a = st[i]
        if a < 6 * k * k or a > 4000 * k * k: continue
        s = np.s_[max(0, yy - 2):min(H, yy + h + 2), max(0, x - 2):min(W, x + w + 2)]; q = lb[s] == i
        if (near[s] & q).any(): continue                                    # 背景とつながる所は 2) で見る
        r = rad(q)
        if r > small * k: continue
        pk = np.percentile(gr[s][q], 95)
        if pk < 45 or (pk < 100 and db[s][q].min() < 3.5 * k): continue      # 背景のすぐそばの弱い緑は、輪郭線ににじんだ色
        core = q & (gr[s] > .8 * pk); ring = (cv2.dilate(q.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & ~q
        if np.median(ratio[s][core]) > (.7 if a >= 12 * k * k and r <= 3 * k and dark[s][ring].mean() >= .8 else .57): continue
        clear(s, q, pk)
    g = (gr > 30) & ~bg & (ratio < .57); n, lb, st, _ = cv2.connectedComponentsWithStats((g & (db > 3.4 * k) & (out == 0)).astype(np.uint8), connectivity=8)
    for i in range(1, n):
        x, yy, w, h, a = st[i]
        if a < 7 * k * k or a > 4000 * k * k: continue
        e = int(round(5 * k)); s = np.s_[max(0, yy - e):yy + h + e, max(0, x - e):x + w + e]; q = lb[s] == i; pk = np.percentile(gr[s][q], 95)
        if pk < 60 or rad(q) > small * k: continue
        r = (cv2.dilate(q.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0) & ~g[s] & ~bg[s] & ~near[s]
        if r.sum() < 5 or np.median(ratio[s][r]) < .74 or (gr[s][r] > 45).mean() > .2: continue             # まわりも緑なら、緑の服や宝石の色むら
        r = cv2.dilate(q.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * e + 1, 2 * e + 1))) > 0      # 入口側も同じ割合で抜く(奥だけ透明にならないように)
        r = r & g[s]; _, l2 = cv2.connectedComponents(r.astype(np.uint8), connectivity=4); clear(s, r & np.isin(l2, np.unique(l2[q])), pk)
    return out

def key_unmix(rgb, W=None, H=None, start=30, width=150, solid_th=0.9, strong_despill=False, band=3, keep_from=15, keep_full=40, spill=None, inner_raw=None):
    """start/width: 緑っぽさがいくつから透明になり始め、どれだけで消え切るか。明るい色の縁に緑が残るときは start を下げる
    band: 背景から何 px までを縁として抜くか。None で従来どおり(画像全体を緑っぽさだけで抜く)
    inner_raw: 縁より内側を元の絵の色のままにするか。None なら INNER_RAW に従う
    spill: 縁の内側へにじんだ緑と、細いすき間の背景を直す(unspill・pockets)。None なら SPILL に従う
    keep_from/keep_full: 内側で、緑っぽさ(G-max(R,B))がいくつから元の色を残し始め、いくつで元の色のままにするか"""
    im = rgb.astype(np.float32)
    gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2])
    B = np.median(im[gr > 200], 0) if (gr > 200).any() else np.array([0, 255, 0], np.float32)   # 実際の背景の緑
    inner = inside_weight(gr, start, width, band)
    a = np.maximum(1 - np.clip((gr - start) / float(width), 0, 1), inner)
    raw = im; gr0 = gr
    if (SPILL if spill is None else spill) and band is not None and (gr > 200).any():
        bg = _background(gr, start, width)
        hole = pockets(im, gr, bg, B); a = np.minimum(a, 1 - hole); hb = bg | (hole > .6)
        im, _ = unspill(im, hb, B); gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2]); inner = np.where(hole > 0, 0, inner)
    # 混ざった色 P = a*C + (1-a)*B → C = (P - (1-a)B) / a
    # 不透明な所: 緑かぶりを抑える
    C = im.copy()
    C[..., 1] = np.minimum(C[..., 1], np.maximum(C[..., 0], C[..., 2]))
    if strong_despill:   # 緑が本来ない部品だけ: 緑を赤と青の平均まで抑える(緑の髪・服には使わない)
        C[..., 1] = np.minimum(C[..., 1], (C[..., 0] + C[..., 2]) / 2 + 4)
    # 縁(半透明)の色: 色合いは、すぐ内側の不透明な所から取る(暗い髪が紫に寄らない)。
    # 暗さだけは「緑と混ざった分を差し引いた色」から取る(細い暗い輪郭線が、内側の明るい色でまだらにならない)
    solid = a > solid_th
    if solid.any():
        from scipy import ndimage as ndi
        _, (iy, ix) = ndi.distance_transform_edt(~solid, return_indices=True)
        Ci = C[iy, ix]
        Cu = ((raw - (1 - a[..., None]) * B) / np.maximum(a[..., None], 0.25)).clip(0, 255)
        lum = lambda x: x[..., 0] * .299 + x[..., 1] * .587 + x[..., 2] * .114
        Cu_l = np.minimum(lum(Cu), Cu[..., 0] * .5 + Cu[..., 2] * .5 + 1e-3 + 255 * 0)   # 差し引いた色の明るさ(緑の残りは数えない)
        r = np.clip((Cu[..., 0] * .5 + Cu[..., 2] * .5) / np.maximum(Ci[..., 0] * .5 + Ci[..., 2] * .5, 1.0), 0.15, 1.0)
        edge = ~solid
        C[edge] = (Ci * r[..., None])[edge]
    # 背景から離れた内側の、はっきり緑の所だけは元の色のまま(緑の服・瞳の色を灰色にしない)。
    # 緑が少しかぶっただけの所(緑っぽさ keep_from 未満)は、これまでどおり緑かぶりを抑える
    k = np.clip((gr - keep_from) / float(keep_full - keep_from), 0, 1)
    keep = inner * k * k * (3 - 2 * k)
    C = C * (1 - keep[..., None]) + im * keep[..., None]
    if INNER_RAW if inner_raw is None else inner_raw:        # 背景から離れた内側は、元の絵の色のまま(緑がかった髪・服の色を抑えない)。標準は切ってある
        d = cv2.distanceTransform((~_background(gr0, start, width)).astype(np.uint8), cv2.DIST_L2, 5); t = np.clip((d - band) / 4., 0, 1)[..., None]; C = C * (1 - t) + raw * t
    if W:
        C = cv2.resize(C, (W, H), interpolation=cv2.INTER_LINEAR); a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return np.dstack([C.clip(0, 255), (a * 255).clip(0, 255)]).astype(np.uint8)
if __name__ == '__main__':
    src, dst = sys.argv[1:3]; W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (None, None)
    Image.fromarray(key_unmix(np.array(Image.open(src).convert('RGB')), W, H)).save(dst); print(dst)
