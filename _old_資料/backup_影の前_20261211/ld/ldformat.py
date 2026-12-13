# -*- coding: utf-8 -*-
"""依頼の形 v2(まとめて頼む形)の画像を、いままでの1枚ずつの形(R01〜R06, A1〜, S1〜)に直して gemini/_sheet/ に置く。
  C1 … 体(ネクタイ・スカートを消し、脚は裾の少し上まで)      → R01
  C2 … 飾り・揺れもの・胸の目印(同じキャンバス、重ならない物) → A1, A2 …, S1, S2 …, 胸の目印の座標
  H01 … 髪シート(後ろ髪・前髪・左右の横髪)                    → R04, R05, R06
  首(R02)・顔の土台(R03) … 頼んでいなければ、整えた立ち絵(R00)から作る
ここから先は、いままでの処理がそのまま使える。"""
import os, numpy as np, cv2
from PIL import Image
import ldlib as L
from key_unmix import key_unmix

GREEN = np.array([0, 255, 0], np.uint8)

def save_on_green(layer, path):
    """RGBA(0〜1) を緑背景の画像にして保存(Gemini の画像と同じ形にする)"""
    a = layer[..., 3:]; rgb = layer[..., :3] * a + (GREEN / 255.) * (1 - a)
    Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(path)

def mask_raw(raw, m, path):
    """Gemini の画像から、m の所だけ残して、ほかを緑にして保存"""
    out = np.zeros_like(raw) + GREEN
    m = cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    out[m] = raw[m]; Image.fromarray(out).save(path)

# ---------------------------------------------------------------- C2
def split_c2(path, ref, items, outdir, strong, log, problems):
    """items: [{id, pair}] を C2 の依頼文に書いた順(上から)。マゼンタの丸は胸の目印。"""
    raw = np.array(Image.open(path).convert('RGB').resize((ref.W, ref.H), Image.LANCZOS))
    r = raw.astype(int)
    mg = (r[..., 0] > 190) & (r[..., 2] > 190) & (r[..., 1] < 90)
    n, lab, st, cen = cv2.connectedComponentsWithStats(mg.astype(np.uint8))
    dots = sorted([tuple(map(float, cen[i])) for i in range(1, n) if st[i, 4] > 15], key=lambda p: p[0])
    raw2 = raw.copy(); raw2[cv2.dilate(mg.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0] = GREEN
    k = key_unmix(raw2, ref.W, ref.H, strong_despill=strong).astype(np.float32) / 255
    comps = [c for c in L.components(k[..., 3], th=.3, min_px=40)]
    used = set(); cx0 = ref.W / 2; got = {}
    for it in [i for i in items if i.get('pair')]:          # 左右1組: 中心に対して左右対称な2つ
        best = None
        for i, a in enumerate(comps):
            for j, b in enumerate(comps):
                if j <= i or i in used or j in used: continue
                d = abs((a['cx'] + b['cx']) / 2 - cx0) + abs(a['cy'] - b['cy']) + abs(a['area'] - b['area']) ** .5
                if (a['cx'] - cx0) * (b['cx'] - cx0) < 0 and (best is None or d < best[0]): best = (d, i, j)
        if best:
            used |= {best[1], best[2]}; a, b = comps[best[1]], comps[best[2]]
            sm, bg = (a, b) if a['area'] < b['area'] else (b, a)
            if bg['area'] > 1.3 * sm['area']:       # 大きい方が、別の物とくっついている → 小さい方を左右反転した形で切り分ける
                W_ = sm['mask'].shape[1]; xs = np.arange(W_); src = np.clip(np.round(2 * cx0 - xs).astype(int), 0, W_ - 1)
                mir = cv2.dilate(sm['mask'][:, src].astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
                part = bg['mask'] & mir; restm = bg['mask'] & ~mir
                ys, xs2 = np.nonzero(part); bg = dict(bg, mask=part, area=int(part.sum()), cx=xs2.mean(), cy=ys.mean())
                ys, xs2 = np.nonzero(restm)
                if len(ys) > 40: comps.append(dict(mask=restm, area=int(restm.sum()), cx=xs2.mean(), cy=ys.mean(), x0=xs2.min(), y0=ys.min(), w=xs2.max() - xs2.min() + 1, h=ys.max() - ys.min() + 1))
            got[it['id']] = [sm, bg]
    rest = sorted([c for i, c in enumerate(comps) if i not in used], key=lambda c: c['cy'])
    singles = [i for i in items if not i.get('pair')]
    big = sorted(rest, key=lambda c: -c['area'])[:len(singles)]           # 小さいかけらは、近い大きい物に入れる
    big = sorted(big, key=lambda c: c['cy'])
    for it, c in zip(singles, big): got[it['id']] = [c]
    for c in rest:
        if any(c is g for v in got.values() for g in v): continue
        near = min(got.items(), key=lambda kv: min(np.hypot(c['cx'] - g['cx'], c['cy'] - g['cy']) for g in kv[1]))
        near[1].append(c)
    for it in items:
        if it['id'] not in got: problems.append(f"C2: {it.get('label', it['id'])} が見つかりません"); continue
        m = np.zeros((ref.H, ref.W), bool)
        for c in got[it['id']]: m |= c['mask']
        mask_raw(raw, m, os.path.join(outdir, it['id'] + '.png'))
    log['C2'] = dict(部品の数=len(comps), 胸の目印=[[round(x), round(y)] for x, y in dots])
    if len(dots) not in (0, 2): problems.append(f'C2: 胸の目印(マゼンタの丸)が {len(dots)} 個でした(2個のはず)')
    return dots if len(dots) == 2 else None

# ---------------------------------------------------------------- H01 髪シート
def place_hair_sheet(path, ref, outdir, strong, body_top, log, problems):
    raw = np.array(Image.open(path).convert('RGB')); SH, SW = raw.shape[:2]
    k = L.key(path, SW, SH, strong_despill=strong)
    cells = L.sheet_cells(k)
    if [len(c) for c in cells] != [4]:
        problems.append(f'H01: 髪シートの並びが {[len(c) for c in cells]} でした([4] のはず)'); return False
    g = L._gray(ref.rgb); hair = ((g < .30) & (ref.rgba[..., 3] > .9)).astype(np.float32)
    hair[int(body_top):] = 0
    res = []
    for b in cells[0]:
        x0, y0, x1, y1 = b; x0, y0 = max(x0 - 4, 0), max(y0 - 4, 0); x1, y1 = min(x1 + 4, SW), min(y1 + 4, SH)
        p = k[y0:y1, x0:x1]; T = ((p[..., 3] > .5) & (L._gray(p[..., :3]) < .4)).astype(np.float32)
        best = None
        for s in np.arange(.4, 2.0, .01):
            t = cv2.resize(T, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            if t.shape[0] >= hair.shape[0] or t.shape[1] >= hair.shape[1]: continue
            rr = cv2.matchTemplate(hair, t, cv2.TM_CCOEFF_NORMED); _, mx, _, ml = cv2.minMaxLoc(rr)
            if best is None or mx > best[0]: best = (mx, s, ml)
        res.append((b, best))
    S = float(np.median([r[1][1] for r in res]))                 # 4つは同じ倍率のはず → まん中の値にそろえて、位置だけ探し直す
    names = [('R04', '後ろ髪'), ('R05', '前髪'), ('R06', '左横髪'), ('R06', '右横髪')]
    canv = {}
    hl = {}
    for (b, best), (rid, nm) in zip(res, names):
        x0, y0, x1, y1 = b; x0, y0 = max(x0 - 4, 0), max(y0 - 4, 0); x1, y1 = min(x1 + 4, SW), min(y1 + 4, SH)
        p = k[y0:y1, x0:x1]; T = ((p[..., 3] > .5) & (L._gray(p[..., :3]) < .4)).astype(np.float32)
        t = cv2.resize(T, None, fx=S, fy=S, interpolation=cv2.INTER_AREA)
        bx, by = best[2]; rx0, ry0 = max(bx - 30, 0), max(by - 30, 0)
        sub = hair[ry0:by + t.shape[0] + 30, rx0:bx + t.shape[1] + 30]
        rr = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED); _, mx, _, ml = cv2.minMaxLoc(rr)
        x, y = rx0 + ml[0], ry0 + ml[1]
        rs = cv2.resize(raw[y0:y1, x0:x1], None, fx=S, fy=S, interpolation=cv2.INTER_AREA if S < 1 else cv2.INTER_LINEAR)
        aa = cv2.resize(p[..., 3], None, fx=S, fy=S, interpolation=cv2.INTER_AREA)
        c = canv.setdefault(rid, np.zeros((ref.H, ref.W, 3), np.uint8) + GREEN)
        h, w = aa.shape; X1, Y1 = min(x + w, ref.W), min(y + h, ref.H)
        m = cv2.dilate((aa > .01).astype(np.uint8), np.ones((3, 3), np.uint8))[:Y1 - y, :X1 - x] > 0
        c[y:Y1, x:X1][m] = rs[:Y1 - y, :X1 - x][m]
        hl[nm] = dict(一致=round(mx, 3), x=int(x), y=int(y))
        if mx < .35: problems.append(f'H01: {nm}の一致が低い({mx:.2f})。置いた場所を確認してください')
    for rid, c in canv.items(): Image.fromarray(c).save(os.path.join(outdir, rid + '.png'))
    log['髪シート'] = dict(倍率=round(S, 3), **hl)
    return True

# ---------------------------------------------------------------- 首・顔の土台(R00 から作る)
def skin_color(ref, box):
    x0, y0, x1, y1 = box; c = ref.rgb[y0:y1, x0:x1]; a = ref.rgba[y0:y1, x0:x1, 3] > .9
    sk = a & (c[..., 0] > .8) & (c[..., 1] > .65) & (c[..., 2] > .55) & (c[..., 0] - c[..., 2] < .35)
    return np.median(c[sk], 0)

def face_box_from_skin(ref, body_top):
    rgb = ref.rgb; a = ref.rgba[..., 3]
    skin = (a > .9) & (rgb[..., 0] > .8) & (rgb[..., 1] > .65) & (rgb[..., 2] > .55) & (rgb[..., 0] - rgb[..., 2] < .35)
    skin[int(body_top):] = False
    n, lab, st, _ = cv2.connectedComponentsWithStats(skin.astype(np.uint8))
    i = 1 + int(np.argmax(st[1:, 4])); m = lab == i
    ys, xs = np.nonzero(m)
    return (int(np.percentile(xs, 1)), int(ys.min()), int(np.percentile(xs, 99)), int(ys.max())), m

def make_face_base(ref, skin_m, eyes_mask, mouth_y, body_top):
    """顔の肌: 顔の外形(見えている肌の凸包 + 前髪の下の額を楕円で延ばす)を決め、その中の「肌でない所」
    (目・眉・口・前髪の束・マイクなど)を周りの肌で塗りつぶす。あごの線(下の輪郭)は元の絵のまま残す。"""
    H, W = ref.H, ref.W
    ys, xs = np.nonzero(skin_m); fy0, fy1 = ys.min(), ys.max(); cx = (np.percentile(xs, 2) + np.percentile(xs, 98)) / 2
    hull = cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32))
    full = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(full, hull, 1); full = full.astype(bool)
    hx = np.nonzero(full.any(0))[0]; hw = (hx.max() - hx.min()) / 2; cx = (hx.max() + hx.min()) / 2
    eye_y = np.nonzero(eyes_mask)[0].mean() if eyes_mask is not None and eyes_mask.any() else fy0 + .35 * (fy1 - fy0)
    top_c = eye_y - .95 * (fy1 - eye_y)
    for x in range(int(hx.min()), int(hx.max()) + 1):          # 額: 楕円の上端まで
        col = np.nonzero(full[:, x])[0]
        if len(col) == 0: continue
        t = (x - cx) / hw; ytop = eye_y - (eye_y - top_c) * np.sqrt(max(0., 1 - t * t))
        if ytop < col.min(): full[int(ytop):col.min(), x] = True
    sc = np.median(ref.rgb[skin_m], 0)
    d_ = np.abs(ref.rgb - sc); skin_like = (d_.max(2) < .16) & (d_[..., 2] < .07) & (d_[..., 1] < .1) & (ref.rgba[..., 3] > .9)   # 白目の白は肌に入れない
    paint = full & ~skin_like
    if eyes_mask is not None: paint |= cv2.dilate(eyes_mask.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool) & full
    # あご・ほおの下の輪郭線は残す(口より下で、外形の縁から 4px 以内の、肌でない所)
    edge = full & ~cv2.erode(full.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    chin = np.zeros_like(full); chin[int(eye_y + .55 * (fy1 - eye_y)):] = True
    keep = edge & chin & ~(eyes_mask.astype(bool) if eyes_mask is not None else np.zeros_like(edge))
    paint &= ~keep
    img = (ref.rgb * 255).astype(np.uint8).copy()
    img[paint] = (sc * 255).astype(np.uint8)
    img = cv2.inpaint(img, (paint & ~cv2.erode(paint.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)).astype(np.uint8) | 0, 5, cv2.INPAINT_TELEA)
    big = cv2.inpaint((ref.rgb * 255).astype(np.uint8), paint.astype(np.uint8), 9, cv2.INPAINT_TELEA)
    img[paint] = big[paint]
    out = np.zeros((H, W, 4), np.float32); out[..., :3] = img / 255.
    out[..., 3] = full.astype(np.float32)
    # 外形の外側に輪郭線を1本(元の絵の、あごより上は髪に隠れているので、細い線を足しておく)
    return out

def make_neck(ref, face_m, body_alpha):
    """首: R00 の、あごの下〜襟の間に見えている肌(影も含む)。そのあと clean_neck が柱にする。"""
    rgb = ref.rgb; a = ref.rgba[..., 3]
    ys, xs = np.nonzero(face_m); fy1 = ys.max(); x0, x1 = np.percentile(xs, 15), np.percentile(xs, 85)
    warm = (a > .9) & (rgb[..., 0] > .45) & (rgb[..., 0] > rgb[..., 2] + .05) & (rgb[..., 1] > .3)
    m = np.zeros_like(warm); m[int(fy1) - 4:, int(x0):int(x1)] = True
    m &= warm & (body_alpha < .5) & ~face_m
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n <= 1: return None
    i = 1 + int(np.argmax(st[1:, 4])); m = lab == i
    out = np.zeros(rgb.shape[:2] + (4,), np.float32); out[..., :3] = rgb; out[..., 3] = m
    return out


# ---------------------------------------------------------------- 首・顔の土台(型を合わせる)
TPL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')

def face_from_template(ref, eyeL, eyeR, chin, skin, body_alpha):
    """型(templates/face_base.png・neck.png)を、目の中心と あごの位置に合わせて伸ばし、肌の色をそろえる。首は服の下まで延ばす。"""
    import json
    meta = json.load(open(os.path.join(TPL, 'face.json'), encoding='utf-8'))
    fb_t = L.load_rgba(os.path.join(TPL, 'face_base.png')); nk_t = L.load_rgba(os.path.join(TPL, 'neck.png'))
    tl, tr = np.array(meta['eyeL']), np.array(meta['eyeR']); tm = (tl + tr) / 2
    sx = (eyeR[0] - eyeL[0]) / (tr[0] - tl[0])
    em = (np.array(eyeL) + np.array(eyeR)) / 2
    sy = (chin - em[1]) / (meta['chin'] - tm[1])
    M = np.float32([[sx, 0, em[0] - sx * tm[0]], [0, sy, em[1] - sy * tm[1]]])
    warp = lambda t: cv2.warpAffine(t, M, (ref.W, ref.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    fb = warp(fb_t); nk = warp(nk_t)
    ratio = np.clip(np.array(skin) / np.array(meta['skin']), .6, 1.4)
    for x in (fb, nk): x[..., :3] = np.clip(x[..., :3] * ratio, 0, 1)
    # 首を上へも延ばす(顔の下に隠れる所まで。首の上の端の線が、あごの下に横線で見えないように)
    na = nk[..., 3] > .5
    for x in np.nonzero(na.any(0))[0]:
        col = np.nonzero(na[:, x])[0]; yt = col.min()
        src = min(yt + 5, col.max()); y0_ = max(0, int(yt - 0.35 * (meta['chin'] - tm[1]) * sy))
        nk[y0_:src, x] = nk[src, x]
    # 首を服の下まで延ばす(各列で、首の下の端から、その下の体の上の端 + 10px まで)
    na = nk[..., 3] > .5
    for x in np.nonzero(na.any(0))[0]:
        col = np.nonzero(na[:, x])[0]; yb = col.max()
        below = np.nonzero(body_alpha[yb:, x] > .5)[0]
        if len(below) == 0: continue
        y_to = min(ref.H - 1, yb + below[0] + 24)
        if y_to > yb: nk[yb + 1:y_to + 1, x] = nk[max(0, yb - 2), x]          # まっすぐ下へ(柱のまま)
    return fb, nk, dict(横の倍率=round(float(sx), 3), 縦の倍率=round(float(sy), 3))

def face_from_original(ref, eyeL, eyeR, skin, body_alpha, log, neck_vis=None, skin_m=None):
    """オペねこの元の素材(templates/orig_face.png・orig_neck.png)を、そのまま重ねる。
    合わせるのは 位置・大きさ・色だけ: 目の位置で大まかに合わせ、あごの線が R00 の線に一番重なる大きさ・位置を探す。"""
    import json
    meta = json.load(open(os.path.join(TPL, 'orig.json'), encoding='utf-8'))
    fo = L.load_rgba(os.path.join(TPL, 'orig_face.png')); no = L.load_rgba(os.path.join(TPL, 'orig_neck.png'))
    tl, tr = np.array(meta['eyeL']), np.array(meta['eyeR']); tm = (tl + tr) / 2
    em = (np.array(eyeL) + np.array(eyeR)) / 2; s0 = (eyeR[0] - eyeL[0]) / (tr[0] - tl[0])
    # あごの線(顔の外形の、目より下の部分。耳は除く)
    fa = (fo[..., 3] > .5).astype(np.uint8)
    edge = cv2.morphologyEx(fa, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    ys, xs = np.nonzero(edge)
    jaw = (ys > tm[1] + 0.35 * (meta['chin'] - tm[1])) & (np.abs(xs - tm[0]) < 0.85 * (tr[0] - tl[0]))
    jx, jy = xs[jaw].astype(np.float32), ys[jaw].astype(np.float32)
    def cost(sx, sy, dx, dy):
        X = em[0] + (jx - tm[0]) * sx + dx; Y = em[1] + (jy - tm[1]) * sy + dy
        ok = (X >= 0) & (X < ref.W - 1) & (Y >= 0) & (Y < ref.H - 1)
        return float(np.mean(np.minimum(ref.dt[Y[ok].astype(int), X[ok].astype(int)], 8))) if ok.sum() > 20 else 99
    # 元の顔の縦横比は崩さない(倍率は1つ)。あごの線が R00 の線に重なり、R00 で見えている肌を全部おおう倍率と位置を探す
    from scipy import ndimage as ndi
    S = ndi.binary_fill_holes(skin_m) if skin_m is not None else None
    sy_, sx_ = (np.nonzero(S) if S is not None else (np.array([]), np.array([])))
    fo_a = (fo[..., 3] > .5).astype(np.uint8)
    def total(s, dx, dy):
        c = cost(s, s, dx, dy)
        if S is None or len(sx_) == 0: return c, 0
        # 見えている肌の点が、顔の土台の外に出ている割合
        u = ((sx_ - em[0] - dx) / s + tm[0]).astype(int); v = ((sy_ - em[1] - dy) / s + tm[1]).astype(int)
        ok = (u >= 0) & (u < fo.shape[1]) & (v >= 0) & (v < fo.shape[0])
        inside = np.zeros(len(u), bool); inside[ok] = fo_a[v[ok], u[ok]] > 0
        miss = 1 - inside.mean()
        return c + 40 * miss, miss
    best = None
    for s in s0 * np.arange(.85, 1.25, .01):
        for dy in range(-16, 17, 2):
            t, miss = total(s, 0, dy)
            if best is None or t < best[0]: best = (t, s, 0, dy, miss)
    _, s, dx, dy, miss = best
    for dx_ in range(-5, 6):
        for dy_ in range(dy - 2, dy + 3):
            t, m_ = total(s, dx_, dy_)
            if t < best[0]: best = (t, s, dx_, dy_, m_)
    _, s, dx, dy, miss = best; sx = sy = s; c_ = cost(s, s, dx, dy)
    M = np.float32([[sx, 0, em[0] - sx * tm[0] + dx], [0, sy, em[1] - sy * tm[1] + dy]])
    warp = lambda t: cv2.warpAffine(t, M, (ref.W, ref.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    fb = warp(fo); nk = warp(no)
    fb[..., :3] = np.clip(fb[..., :3] * np.clip(np.array(skin) / np.array(meta['skin']), .6, 1.4), 0, 1)
    nk[..., :3] = np.clip(nk[..., :3] * np.clip(np.array(skin) / np.array(meta['skin']), .6, 1.4), 0, 1)
    # ほおの赤み・鼻の影など: R00 の見えている肌の色むら(肌の色との差)を、なめらかにして足す(形・線には触らない)
    if skin_m is not None:
        sc = np.median(ref.rgb[skin_m], 0)
        vis = cv2.erode(skin_m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
        diff = (ref.rgb - sc) * vis[..., None]
        wsum = cv2.GaussianBlur(vis, (0, 0), 3) + 1e-4
        blush = cv2.GaussianBlur(diff, (0, 0), 3) / wsum[..., None]
        reach = np.clip(cv2.GaussianBlur(vis, (0, 0), 4) * 2.5, 0, 1)        # 見えている肌の近くだけ
        fb[..., :3] = np.clip(fb[..., :3] + blush * reach[..., None] * (fb[..., 3:] > .5), 0, 1)
    # --- 鼻: 元の素材の鼻を消して、R00 の鼻をその位置に描く(元の素材の鼻は、R00 と位置が違う)
    if skin_m is not None:
        lum = lambda x: x @ np.array([.299, .587, .114], np.float32)
        chin_t = np.nonzero(fb[:, int(em[0]), 3] > .5)[0]; chin_y = chin_t.max() if len(chin_t) else em[1] + 100
        ey = int(em[1] + 0.25 * (chin_y - em[1])); my = int(em[1] + 0.62 * (chin_y - em[1])); cx = int(em[0]); w_ = int(.08 * (eyeR[0] - eyeL[0])) + 3
        from scipy import ndimage as ndi
        Sf = ndi.binary_fill_holes(skin_m)
        def darkest(img, inside=None):
            sub = lum(img[ey:my, cx - w_:cx + w_]).copy()
            if inside is not None: sub[~inside[ey:my, cx - w_:cx + w_]] = 9
            # 一番暗い所ではなく、暗いかたまりのうち一番上のもの(鼻は口より上。口を鼻と間違えない)
            ok = sub < 8
            if ok.any():
                thr = np.median(sub[ok]) - .1; cand = (sub < thr) & ok
                n_, lab_ = cv2.connectedComponents(cand.astype(np.uint8))
                if n_ > 1:
                    tops = [(np.nonzero(lab_ == i)[0].mean(), i) for i in range(1, n_) if (lab_ == i).sum() >= 2]
                    if tops:
                        i = min(tops)[1]; s2 = np.where(lab_ == i, sub, 9)
                        y, x = np.unravel_index(np.argmin(s2), s2.shape); return cx - w_ + x, ey + y
            y, x = np.unravel_index(np.argmin(sub), sub.shape); return cx - w_ + x, ey + y
        # 元の素材の鼻を消す
        tx, ty = darkest(fb[..., :3], fb[..., 3] > .9); loc = fb[max(0, ty - 12):ty + 13, max(0, tx - 12):tx + 13, :3]
        sk_loc = np.median(loc.reshape(-1, 3), 0)
        m = np.zeros(fb.shape[:2], np.uint8)
        win = np.zeros(fb.shape[:2], bool); win[max(0, ty - 10):ty + 11, max(0, tx - 7):tx + 8] = True
        m[win & (np.abs(fb[..., :3] - sk_loc).max(2) > .04)] = 1
        if m.any():
            m = cv2.dilate(m, np.ones((3, 3), np.uint8)); f8 = (fb[..., :3] * 255).astype(np.uint8)
            fb[..., :3] = np.where(m[..., None] > 0, cv2.inpaint(f8, m, 4, cv2.INPAINT_TELEA) / 255., fb[..., :3])
        # R00 の鼻を描く(鼻の線とハイライト: まわりの肌の色と違う所だけ)
        rx_, ry_ = darkest(ref.rgb, cv2.erode(Sf.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool))
        win = np.zeros(fb.shape[:2], bool); win[max(0, ry_ - 10):ry_ + 11, max(0, rx_ - 7):rx_ + 8] = True
        loc = ref.rgb[max(0, ry_ - 12):ry_ + 13, max(0, rx_ - 12):rx_ + 13]; sk_r = np.median(loc.reshape(-1, 3), 0)
        d_ = ref.rgb - sk_r; nm_ = win & skin_m.astype(bool) | (win & (lum(ref.rgb) < lum(sk_r[None, None, :])[0, 0] - .1))
        nm_ &= np.abs(d_).max(2) > .03
        fb[..., :3] = np.where(nm_[..., None], np.clip(fb[..., :3] + d_, 0, 1), fb[..., :3]); fb = fb.astype(np.float32)
        nose_log = dict(元の鼻=[int(tx), int(ty)], R00の鼻=[int(rx_), int(ry_)])
    else:
        nose_log = {}
    # --- あご: 元の素材のあごの線を、列ごとに R00 のあごの線の高さまで、なめらかに伸ばす(目より上は動かさない)
    jaw_log = {}
    if skin_m is not None:
        lum = lambda x: x @ np.array([.299, .587, .114], np.float32)
        y_start = int(em[1] + 0.7 * (chin_y - em[1]))
        def jaw_line(img, alpha=None):
            out = {}
            for x in range(int(em[0] - .9 * (eyeR[0] - eyeL[0])), int(em[0] + .9 * (eyeR[0] - eyeL[0])) + 1):
                col = lum(img[y_start:int(chin_y) + 25, x]) if alpha is None else lum(img[y_start:int(chin_y) + 25, x])
                if alpha is not None: col = np.where(alpha[y_start:int(chin_y) + 25, x] > .5, col, 1.0)
                dk = np.nonzero(col < .5)[0]
                if len(dk): out[x] = y_start + dk[0]
            return out
        jr = jaw_line(ref.rgb * ref.rgba[..., 3:] + (1 - ref.rgba[..., 3:]))
        jt = jaw_line(fb[..., :3], fb[..., 3])
        # R00 側は、そこが肌の下の端である列だけ(髪に隠れている列は使わない)
        xs_ = [x for x in jr if x in jt and skin_m[max(0, jr[x] - 3), x]]
        if len(xs_) > 10:
            X = np.array(xs_); D = np.array([jr[x] - jt[x] for x in xs_], np.float32)
            D = np.clip(cv2.medianBlur(D.reshape(1, -1).astype(np.float32), 5).ravel(), -10, 10)
            dyx = np.interp(np.arange(ref.W), X, D, left=0, right=0)
            dyx = cv2.GaussianBlur(dyx.reshape(1, -1).astype(np.float32), (0, 0), 4).ravel()
            Y, Xg = np.mgrid[0:ref.H, 0:ref.W].astype(np.float32)
            wy = np.clip((Y - em[1]) / max(1., chin_y + 4 - em[1]), 0, 1) ** 1.5
            fb = cv2.remap(fb.astype(np.float32), Xg, (Y - dyx[None, :] * wy).astype(np.float32), cv2.INTER_LINEAR)
            jaw_log = dict(あごの線を伸ばした最大px=round(float(np.abs(D).max()), 1), 合わせた列=len(xs_))
    # 首の太さと色は、R00 で見えている首に合わせる(元の首は、キャラによって太すぎ・細すぎになる)
    if neck_vis is not None and (neck_vis[..., 3] > .5).any():
        vm = neck_vis[..., 3] > .5; rows = np.nonzero(vm.any(1))[0]
        y_top, y_bot = rows.min(), rows.max()
        free = np.zeros((ref.H, ref.W), bool); free[y_top:y_bot + 1] = True
        free &= (body_alpha < .5) & ~(fb[..., 3] > .5)                  # 顔と体に隠れない所だけで比べる
        tcx = np.median(np.nonzero(vm)[1]); na0 = nk[..., 3]; ncx = np.median(np.nonzero(na0[y_top:y_bot + 1] > .5)[1])
        best = None
        for k in np.arange(.55, 1.25, .025):
            for dx in range(-8, 9, 2):
                M2 = np.float32([[k, 0, tcx - k * ncx + dx], [0, 1, 0]]); a2 = cv2.warpAffine(na0, M2, (ref.W, ref.H)) > .5
                sc = (a2 & vm & free).sum() - 1.5 * (a2 & ~vm & free).sum()
                if best is None or sc > best[0]: best = (sc, k, dx)
        _, k, dx = best
        M2 = np.float32([[k, 0, tcx - k * ncx + dx], [0, 1, 0]]); nk = cv2.warpAffine(nk, M2, (ref.W, ref.H), flags=cv2.INTER_LINEAR)
        ov = vm & (nk[..., 3] > .9)                                          # 同じ画素どうしで、高さごとに色の比をとる(下ほど影で赤い、なども合わせる)
        if ov.sum() > 50:
            g_ = np.clip(np.median(ref.rgb[ov], 0) / np.maximum(np.median(nk[..., :3][ov], 0), 1e-3), .6, 1.4)
            rr = np.tile(g_, (ref.H, 1)).astype(np.float32); have = np.zeros(ref.H, bool)
            for y in range(y_top, y_bot + 1):
                o_ = ov[y]
                if o_.sum() >= 3:
                    rr[y] = np.clip(np.median(ref.rgb[y][o_], 0) / np.maximum(np.median(nk[y, :, :3][o_], 0), 1e-3), .5, 1.5); have[y] = True
            idx = np.nonzero(have)[0]
            if len(idx):
                for c_ in range(3): rr[:, c_] = np.interp(np.arange(ref.H), idx, rr[idx, c_])
                rr = cv2.GaussianBlur(rr[:, None, :], (1, 9), 0, sigmaY=3)[:, 0, :]
            nk[..., :3] = np.clip(nk[..., :3] * rr[:, None, :], 0, 1)
            # 中の色は、R00 の首の色を高さごとに(なめらかに)。元の素材の V 字の影などは使わない(角ばって見えるため)
            rowc = np.zeros((ref.H, 3), np.float32); hv = np.zeros(ref.H, bool)
            vin = cv2.erode(vm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            for y in range(y_top, y_bot + 1):
                if vin[y].sum() >= 3: rowc[y] = np.median(ref.rgb[y][vin[y]], 0); hv[y] = True
            idx = np.nonzero(hv)[0]
            if len(idx) > 3:
                for c_ in range(3): rowc[:, c_] = np.interp(np.arange(ref.H), idx, rowc[idx, c_])
                rowc = cv2.GaussianBlur(rowc[:, None, :], (1, 0) if False else (1, 15), 0, sigmaY=5)[:, 0, :]
                lumk = nk[..., :3] @ np.array([.299, .587, .114], np.float32)
                inner = (nk[..., 3] > .5) & (lumk > .55)
                inner = cv2.erode(inner.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                soft = cv2.GaussianBlur(inner.astype(np.float32), (5, 5), 1.2)[..., None]
                nk[..., :3] = nk[..., :3] * (1 - soft) + rowc[:, None, :] * soft
        log_neck = dict(首の太さの倍率=round(k, 3))
    else:
        log_neck = {}
    # 首の上の端(元の素材の上の線)は、顔の下に隠れる所まで上へ延ばして消す。下は、首のまん中の高さの色で、襟の下まで
    na = nk[..., 3] > .5; ys_ = np.nonzero(na.any(1))[0]; ymid = int(ys_.min() + .45 * (ys_.max() - ys_.min()))
    fa_ = fb[..., 3] > .5
    pillar = na[min(ys_.max(), ys_.min() + 8)]                         # 首の柱の列(肩の部分は含めない)
    for x in np.nonzero(na.any(0))[0]:
        col = np.nonzero(na[:, x])[0]; yt = col.min(); src = min(yt + 6, col.max())
        fcol = np.nonzero(fa_[:, x])[0]; y_up = int(fcol.max() - 10) if len(fcol) else yt
        if pillar[x] and y_up < src: nk[max(0, y_up):src, x] = nk[src, x]
        yb = col.max(); below = np.nonzero(body_alpha[yb:, x] > .5)[0]
        if len(below) == 0: continue
        y_to = min(ref.H - 1, yb + below[0] + 24)
        if pillar[x] and y_to > ymid: nk[ymid:y_to + 1, x] = nk[ymid, x] if nk[ymid, x, 3] > .5 else nk[yb, x]
        elif y_to > yb: nk[yb + 1:y_to + 1, x] = nk[yb, x]
    # --- 首を描き直す: 柱の左右の端を1本のなめらかな線にし、中は R00 の首の色、縁に途切れない輪郭線(パリッと)
    nk, neck_line = redraw_neck(nk, ref, fb, body_alpha, neck_vis)
    # R00 で髪(太い暗い所)が見えている所には、首を出さない(あごの横で、柱の角が髪の前に出ないように)
    lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
    hairm = ((lum < .4) & (ref.rgba[..., 3] > .9)).astype(np.uint8)
    hairm = (cv2.GaussianBlur(hairm.astype(np.float32), (0, 0), 2.0) > .6) & ~(fb[..., 3] > .3) & ~(body_alpha > .3)   # 細い線は消え、縁はなめらか
    cut = hairm & (nk[..., 3] > 0)
    if False and cut.any():          # 柱の幅を R00 の首に合わせたので、髪の形では削らない(削ると縁がぎざぎざになる)
        soft = cv2.GaussianBlur(hairm.astype(np.float32), (0, 0), .7)
        nk[..., 3] *= 1 - soft
    neck_line['髪の所で削った画素'] = int(cut.sum())
    # あごより上(顔の下に隠れる所)は、顔の形の内側だけ(かしげた時に、柱の角があごの横へ出ない)
    fa_ = cv2.erode((fb[..., 3] > .5).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    keep_ = np.ones_like(fa_)
    for x in np.nonzero(fa_.any(0))[0]:
        jy = np.nonzero(fa_[:, x])[0].max()
        keep_[:jy - 3, x] = fa_[:jy - 3, x]
    nk[..., 3] *= cv2.GaussianBlur(keep_.astype(np.float32), (0, 0), .6)
    log_neck.update(neck_line)
    if skin_m is not None:
        fb = clip_face_to_ref(fb, ref, skin_m, (eyeL[1] + eyeR[1]) / 2)
    fb, jl = redraw_jaw(fb, ref, (eyeL[1] + eyeR[1]) / 2)
    log_neck.update(jl)
    log['顔の土台と首'] = dict(作り方='オペねこの元の素材を重ねた', 横の倍率=round(float(sx), 3), 縦の倍率=round(float(sy), 3), あごの線とのずれpx=round(float(c_), 2), 見えている肌がはみ出す割合=round(float(miss), 3), **nose_log, **jaw_log, **log_neck)
    return fb, nk

def clip_face_to_ref(fb, ref, skin_m, eye_y, start=.55):
    """耳より下(目〜あごの start より下)の行で、顔の土台を、R00 の顔の外形(肌 + すぐ外の輪郭線)の内側に収める。
    型の顔は R00 より少し広く、ほおの横で髪の上に はみ出していた。"""
    fb = fb.copy(); H, W = fb.shape[:2]
    m = fb[..., 3] > .5; ys = np.nonzero(m.any(1))[0]
    if not len(ys): return fb
    chin = ys.max(); y0 = int(eye_y + start * (chin - eye_y))
    lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
    from scipy import ndimage as ndi
    S = ndi.binary_fill_holes(skin_m.astype(bool))
    cx = int(np.median(np.nonzero(m[int(eye_y)])[0])) if m[int(eye_y)].any() else W // 2
    keep = np.ones((H, W), np.float32)
    for y in range(y0, chin + 1):
        sx = np.nonzero(S[y])[0]
        if not len(sx): continue
        # まん中を含む、ひと続きの肌
        if not S[y, cx]: continue
        l = cx
        while l - 1 >= 0 and S[y, l - 1]: l -= 1
        r = cx
        while r + 1 < W and S[y, r + 1]: r += 1
        k = 0
        while l - 1 >= 0 and lum[y, l - 1] < .55 and k < 4: l -= 1; k += 1       # すぐ外の輪郭線までは顔
        k = 0
        while r + 1 < W and lum[y, r + 1] < .55 and k < 4: r += 1; k += 1
        keep[y, :max(l, 0)] = 0; keep[y, r + 1:] = 0
    keep = cv2.GaussianBlur(keep, (0, 0), .6)
    fb[..., 3] *= np.where(np.arange(H)[:, None] >= y0, keep, 1)
    return fb

def redraw_jaw(fb, ref, eye_y):
    """あごの線(顔の下の輪郭)を、R00 のあごの線と同じ色・太さで引き直す。型の線は R00 より細く、点線のように見えるため。"""
    m = (fb[..., 3] > .5).astype(np.uint8); H, W = m.shape
    ys = np.nonzero(m.any(1))[0]
    if not len(ys): return fb, {}
    chin = ys.max(); y_from = int(eye_y + .3 * (chin - eye_y))
    dist = cv2.distanceTransform((fb[..., 3] > .02).astype(np.uint8), cv2.DIST_L2, 3)   # 半透明の縁も線の色にする(白い点が出ないように)
    band = (dist > 0) & (dist < 6); band[:y_from] = False
    # R00 のあごの線: その帯の、暗い画素
    lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
    outer = cv2.dilate(m, np.ones((5, 5), np.uint8)).astype(bool) & ~cv2.erode(m, np.ones((7, 7), np.uint8)).astype(bool)
    outer[:y_from] = False
    dk = outer & (lum < .4) & (ref.rgba[..., 3] > .9)
    dk2 = dk & (ref.rgb[..., 0] > ref.rgb[..., 2] + .04)        # 線は茶色。髪(灰色・紫がかった黒)は使わない
    if dk2.sum() >= 20: dk = dk2
    if dk.sum() < 20: return fb, {}
    lc = np.median(ref.rgb[dk], 0)
    # 太さ: あご先の近くの列で、縦に続く暗い画素の数
    xs_c = np.nonzero(m[chin])[0]; cx = int(np.median(xs_c)) if len(xs_c) else W // 2; ths = []
    for x in range(cx - 25, cx + 26, 5):
        col = np.nonzero(dk[:, x])[0]
        if len(col): ths.append(min(col.max() - col.min() + 1, 5))
    th = float(np.clip(np.median(ths) if ths else 2.0, 1.2, 3.5))
    # 外形をなめらかな曲線にして、4倍で描いて縮める(縁のガタガタと、線の途切れをなくす)
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)[:, 0, :].astype(np.float32); N = len(c)
    k = 5; pad = np.concatenate([c[-k:], c, c[:k]]); ker = np.ones(2 * k + 1, np.float32) / (2 * k + 1)
    cs_ = np.stack([np.convolve(pad[:, 0], ker, 'valid'), np.convolve(pad[:, 1], ker, 'valid')], 1)
    # あご先の近く(下から band px)は、左右それぞれ 2次の曲線に当てはめ直す(傾きが途中で変わって、ふくらんで見えないように)
    band = 28; yt = cs_[:, 1].max(); xt = float(cs_[np.argmax(cs_[:, 1]), 0])
    low = cs_[:, 1] >= yt - band
    for side in (-1, 1):
        s_ = low & (np.sign(cs_[:, 0] - xt) == side)
        if s_.sum() < 6: continue
        X = cs_[s_, 0] - xt; Yv = cs_[s_, 1]
        p = np.polyfit(X, Yv, 2)
        if p[0] > 0: p = np.polyfit(X, Yv, 1); p = np.array([0., p[0], p[1]])     # 上に凸(下にふくらむ形)だけにする
        fit = np.polyval(p, X)
        wgt = np.clip((Yv - (yt - band)) / 8.0, 0, 1)        # 範囲の上の端は、なめらかにつなぐ
        cs_[s_, 1] = Yv * (1 - wgt) + fit * wgt
    SS = 4
    big = np.zeros((H * SS, W * SS), np.uint8)
    cv2.fillPoly(big, [((cs_ + .5) * SS).astype(np.int32)], 255, cv2.LINE_AA)
    A = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    ramp = np.clip((np.arange(H) - (y_from - 8)) / 10.0, 0, 1)[:, None]          # 下の方だけ、新しい外形にする
    newA = fb[..., 3] * (1 - ramp) + A * ramp
    # 線: 下の方の曲線を、太さ 2×th で引き、新しい外形の内側だけ残す(内側に th の幅)
    sel = cs_[:, 1] >= y_from - 12
    line = np.zeros((H * SS, W * SS), np.uint8)
    if sel.any():
        idx = np.nonzero(sel)[0]
        # 輪(閉じた線)を、選ばれていない所で切って、ひと続きの線にする
        start = np.nonzero(~sel)[0]
        if len(start): order = np.roll(np.arange(N), -int(start[-1]) - 1)
        else: order = np.arange(N)
        pts = cs_[order][sel[order]]
        cv2.polylines(line, [((pts + .5) * SS).astype(np.int32)], False, 255, max(1, int(round(2 * th * SS))), cv2.LINE_AA)
    Ln = cv2.resize(line, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    Ln = np.clip((Ln - .1) / .8, 0, 1) * np.clip((np.arange(H) - (y_from - 12)) / 12.0, 0, 1)[:, None]
    out = fb.copy(); out[..., :3] = fb[..., :3] * (1 - Ln[..., None]) + lc * Ln[..., None]; out[..., 3] = newA
    return out, dict(あごの線の太さpx=round(th, 2), あごの線の色=[round(float(c), 2) for c in lc])

def redraw_neck(nk, ref, fb, body_alpha, neck_vis):
    """首(柱)を描き直す。元の素材の首は、上の方であごに向かって広がり、その輪郭線が切れ端になって飛び出していた。
    形: 各行の、まん中の列を含むひと続きの範囲の左右の端 → 上から下へなめらかに。色: いまの首の色(R00 に合わせた色)を高さごとに。
    輪郭線: R00 の首の輪郭線の色と太さを測り、左右の縁に1本の線で描く(4倍で描いて縮める。ぼかさない)。"""
    H, W = ref.H, ref.W
    a = nk[..., 3] > .5
    rows = np.nonzero(a.any(1))[0]
    if len(rows) < 10: return nk, {}
    cx = int(np.median(np.nonzero(a[rows[len(rows) // 2]])[0]))
    L_, R_, ys = [], [], []
    for y in rows:
        xs = np.nonzero(a[y])[0]
        if not a[y, cx]:
            continue
        # まん中の列を含むひと続きの範囲(離れた切れ端は捨てる)
        l = cx
        while l - 1 >= 0 and a[y, l - 1]: l -= 1
        r = cx
        while r + 1 < W and a[y, r + 1]: r += 1
        L_.append(l); R_.append(r + 1); ys.append(y)
    ys = np.array(ys); L_ = np.array(L_, np.float32); R_ = np.array(R_, np.float32)
    # 上の方の「あごへ向かう広がり」と切れ端を除くため、幅の中央値から大きく外れる行は、中央値の幅に寄せる
    wmed = np.median(R_ - L_); cm = np.median((L_ + R_) / 2)
    bad = np.abs((R_ - L_) - wmed) > .12 * wmed
    L_[bad] = cm - wmed / 2; R_[bad] = cm + wmed / 2
    # 柱の上端は、顔の中ほどまで(顔の下に隠れる。首をかしげても、あごの下に穴が開かない)
    fys = np.nonzero((fb[..., 3] > .5).any(1))[0]
    if len(fys):
        ytgt = int(fys.min() + .55 * (fys.max() - fys.min()))
        if ys.min() > ytgt:
            n_ = int(ys.min() - ytgt); top_i = np.argsort(ys)[:max(3, min(8, len(ys) // 6))]
            ys = np.concatenate([np.arange(ytgt, ys.min()), ys]); bad = np.concatenate([np.ones(n_, bool), bad])
            L_ = np.concatenate([np.full(n_, np.median(L_[top_i]), np.float32), L_]); R_ = np.concatenate([np.full(n_, np.median(R_[top_i]), np.float32), R_])
    # 柱の幅は、R00 で見えている首の幅を越えない(越えた所は、あごの横で髪の前に出る)
    if neck_vis is not None:
        vm_ = (neck_vis[..., 3] > .5) & ~(fb[..., 3] > .3) & ~(body_alpha > .3)
        bcols = np.nonzero((body_alpha > .3).any(1))[0]; btop = int(bcols.min()) if len(bcols) else H
        vr_ = np.nonzero(vm_.sum(1) > 4)[0]; vr_ = vr_[vr_ < btop]          # 襟より上(首だけが見えている行)
        if len(vr_) > 2:
            lefts = np.array([np.nonzero(vm_[y])[0].min() for y in vr_]); rights = np.array([np.nonzero(vm_[y])[0].max() for y in vr_])
            vl, vr = float(np.median(lefts)) - 1.5, float(np.median(rights)) + 1.5
            L_ = np.maximum(L_, vl).astype(np.float32); R_ = np.minimum(R_, vr).astype(np.float32)
    k = max(5, (len(ys) // 12) | 1)
    # 左右の縁は、なめらかな2次の曲線で引き直す(段差・くびれを残さない)。外れた行は使わない
    good = ~bad
    if good.sum() >= 6:
        L_ = np.polyval(np.polyfit(ys[good], L_[good], 2), ys).astype(np.float32)
        R_ = np.polyval(np.polyfit(ys[good], R_[good], 2), ys).astype(np.float32)
    # 中の色: 行ごとの、いまの首の色(中ほどの列)
    col = np.zeros((len(ys), 3), np.float32); have = np.zeros(len(ys), bool)
    for i, y in enumerate(ys):
        l, r = int(L_[i] + 3), int(R_[i] - 3)
        seg = nk[y, l:max(l + 1, r), :3][nk[y, l:max(l + 1, r), 3] > .9]
        if len(seg): col[i] = np.median(seg, 0); have[i] = True
    if have.any():
        hi = np.nonzero(have)[0]
        for i in np.nonzero(~have)[0]: col[i] = col[hi[np.argmin(np.abs(hi - i))]]
    col = cv2.GaussianBlur(col[:, None, :], (1, k), 0)[:, 0, :]
    # 輪郭線の色と太さ: R00 の首の見えている所のすぐ外の、暗い画素
    lc, th = np.array([.42, .24, .20], np.float32), 1.6
    if neck_vis is not None:
        vm = neck_vis[..., 3] > .5
        ring = cv2.dilate(vm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~vm
        lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
        dk = ring & (lum < .45) & (ref.rgba[..., 3] > .5) & (body_alpha < .5) & ~(fb[..., 3] > .5)
        if dk.sum() > 10:
            lc = np.median(ref.rgb[dk], 0)
            r_ = np.nonzero(vm.any(1))[0]; widths = []
            for y in r_[len(r_) // 4: 3 * len(r_) // 4]:
                for side in (-1, 1):
                    xs = np.nonzero(vm[y])[0]
                    if not len(xs): continue
                    x0 = xs.min() - 1 if side < 0 else xs.max() + 1; n = 0
                    while 0 <= x0 < W and lum[y, x0] < .5 and n < 6: n += 1; x0 += side
                    if n: widths.append(n)
            if widths: th = float(np.clip(np.median(widths) * .8, 1.2, 2.4))
    # 描く(4倍で描いて、縮める)
    SS = 4; y0, y1 = int(ys.min()), int(ys.max()) + 1
    canvas_a = np.zeros(((y1 - y0) * SS, W * SS), np.uint8)
    pts = np.concatenate([np.stack([L_ * SS, (ys - y0) * SS], 1), np.stack([R_[::-1] * SS, (ys[::-1] - y0) * SS], 1)]).astype(np.int32)
    cv2.fillPoly(canvas_a, [pts], 255, cv2.LINE_AA)
    line_a = np.zeros_like(canvas_a)
    for side in (L_, R_):
        p = np.stack([side * SS, (ys - y0) * SS + SS // 2], 1).astype(np.int32)
        cv2.polylines(line_a, [p], False, 255, int(round(th * SS)), cv2.LINE_AA)
    A = cv2.resize(canvas_a, (W, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    Ln = cv2.resize(line_a, (W, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    Ln = np.clip((Ln - .15) / .7, 0, 1)                               # 線の縁を少し締める(ぼけさせない)
    out = np.zeros_like(nk)
    rowcol = np.zeros((y1 - y0, 3), np.float32); rowcol[ys - y0] = col
    fill = np.repeat(rowcol[:, None, :], W, 1)
    # 中の色: R00 で見えている首は、その画素をそのまま使う(あごの影の形も一致する)。
    # 隠れている所(顔の下・襟の下)は、列ごとに、見えている一番上/一番下の色を延ばす
    if neck_vis is not None:
        lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
        rgb_ = ref.rgb
        vis = (neck_vis[..., 3] > .5) & (lum > .5) & (ref.rgba[..., 3] > .95) & (rgb_[..., 0] > rgb_[..., 2] + .06) & (rgb_[..., 0] > .7)   # 肌の色だけ(髪の縁の混ざった色は使わない)
        vis &= ~cv2.dilate((fb[..., 3] > .3).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)   # あごの線は使わない
        vis &= ~cv2.dilate((body_alpha > .3).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)   # 襟の線も使わない
        vis = cv2.erode(vis.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        V = vis[y0:y1]; R = ref.rgb[y0:y1]; F = np.zeros_like(fill); rowok = np.zeros(len(F), bool)
        # 行ごとに: 見えている画素はそのまま、無い所は同じ行の一番近い見えている画素の色(影の帯が端まで同じ高さで続く)
        for yy in range(len(F)):
            c = np.nonzero(V[yy])[0]
            if len(c) < 3: continue
            xs_ = np.arange(W); near = c[np.clip(np.searchsorted(c, xs_), 0, len(c) - 1)]
            near2 = c[np.clip(np.searchsorted(c, xs_) - 1, 0, len(c) - 1)]
            near = np.where(np.abs(near2 - xs_) < np.abs(near - xs_), near2, near)
            F[yy] = R[yy, near]; F[yy, V[yy]] = R[yy, V[yy]]; rowok[yy] = True
        got = np.zeros(V.shape, bool)
        if rowok.any():
            ok = np.nonzero(rowok)[0]
            for yy in np.nonzero(~rowok)[0]: F[yy] = F[ok[np.argmin(np.abs(ok - yy))]]   # 見えている行が無い所(顔の下・襟の下)は、近い行の色
            got[:] = True
        if got.any():
            soft = cv2.GaussianBlur(F, (0, 0), 1.2)
            keepv = cv2.GaussianBlur(V.astype(np.float32), (0, 0), 1.0)[..., None]
            fill = F * keepv + soft * (1 - keepv)
    out[y0:y1, :, :3] = fill * (1 - Ln[..., None]) + lc[None, None, :] * Ln[..., None]
    out[y0:y1, :, 3] = np.maximum(A, Ln * (A > 0.02))
    return out, dict(首の輪郭線の太さpx=round(th, 2), 首の輪郭線の色=[round(float(c), 2) for c in lc])

def hair_shadow(face, hairs, strength=.22, drop=5, blur=9):
    """前髪の下に、薄い影を落とす(顔の土台の色を少し暗く・赤く)"""
    a = np.zeros(face.shape[:2], np.float32)
    for h in hairs: a = np.maximum(a, h[..., 3])
    M = np.float32([[1, 0, 0], [0, 1, drop]]); a = cv2.warpAffine(a, M, (a.shape[1], a.shape[0]))
    a = cv2.GaussianBlur(a, (0, 0), blur) * (face[..., 3] > 0)
    f = face.copy(); tint = np.array([.92, .78, .80])
    f[..., :3] = f[..., :3] * (1 - strength * a[..., None]) + f[..., :3] * tint * (strength * a[..., None]) * 0 + 0
    f[..., :3] = f[..., :3] * (1 - (1 - tint) * strength * a[..., None])
    return f

def merge_visible(ref, fbl, skin_m, eyes, ba):
    """見えている所は R00 の画素をそのまま使う(位置も色も一致する)。型は、髪の下に隠れる所(額・こめかみ)だけに使う。
    首は、R00 で見えている首 + 上(顔の下)と下(襟の下)へ、まっすぐ延ばした柱。"""
    from scipy import ndimage as ndi
    H, W = ref.H, ref.W
    R = (ref.rgb * 255).astype(np.uint8)
    ys, xs = np.nonzero(skin_m); eye_y = np.nonzero(eyes)[0].mean() if eyes is not None and eyes.any() else ys.min() + .35 * (ys.max() - ys.min())
    # --- 顔: 目より下は、R00 の見えている肌の外形(凸包)。目より上は、型の形(前髪の下の額)
    fh = ys.max() - ys.min()
    hull = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hull, cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)), 1); hull = hull.astype(bool)
    upper = np.zeros((H, W), bool); upper[:int(eye_y)] = True
    hx = np.nonzero(hull[int(eye_y)])[0]; band = np.zeros((H, W), bool); band[:, max(0, hx.min() - 2):hx.max() + 3] = True
    tplA = (fbl[..., 3] > .5) & upper & band
    F = (hull & ~upper) | (hull & upper) | tplA
    sc = np.median(ref.rgb[skin_m], 0); d_ = np.abs(ref.rgb - sc)
    skin_like = (d_.max(2) < .2) & (d_[..., 2] < .09) & (ref.rgba[..., 3] > .9)
    paint = F & ~skin_like
    if eyes is not None: paint |= cv2.dilate(eyes.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool) & F
    # あご・ほおの輪郭線(目より下で、外形のすぐ外の暗い線)は R00 のまま残す
    outline = cv2.dilate((hull & ~upper).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool) & ~hull & ~upper & (ref.rgb.mean(2) < .6) & (ref.rgba[..., 3] > .3)
    jaw_in = hull & ~cv2.erode(hull.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~upper & (ref.rgb.mean(2) < .6)
    paint &= ~jaw_in
    big = cv2.inpaint(R, (paint & ~upper).astype(np.uint8), 6, cv2.INPAINT_TELEA)
    f = np.zeros_like(fbl)
    C = ref.rgb.copy()
    C[paint & ~upper] = big[paint & ~upper] / 255.
    C[paint & upper] = fbl[..., :3][paint & upper]                      # 目より上の、肌でない所(前髪・眉など)は型の色
    sm = paint & upper & ~(fbl[..., 3] > .5)                              # 型の外で肌でない所は、塗る
    if sm.any():
        big2 = cv2.inpaint(R, sm.astype(np.uint8), 6, cv2.INPAINT_TELEA); C[sm] = big2[sm] / 255.
    # 目の高さ(型と R00 の境目)を、上下 10px でなじませる
    yb_ = int(eye_y); bl = cv2.GaussianBlur(C, (1, 0) if False else (1, 21), 0, sigmaY=6)
    w_ = np.clip(1 - np.abs(np.arange(H) - yb_) / 10.0, 0, 1)[:, None, None]
    C = C * (1 - w_) + bl * w_
    f[..., :3] = C; f[..., 3] = F.astype(np.float32)
    f[..., :3][outline] = ref.rgb[outline]; f[..., 3][outline] = ref.rgba[..., 3][outline]
    vis_all = F | outline
    dark_edge = outline; low = ~upper
    # --- 首: R00 で見えている首(輪郭線も)+ まっすぐな柱
    nv = make_neck(ref, skin_m, ba)
    nk = np.zeros_like(fbl)
    if nv is not None:
        m = nv[..., 3] > .5
        m = cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ((ba < .5) | m) & ~F & (ref.rgba[..., 3] > .5) & (cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool))
        m &= ~(dark_edge & low) | m
        nk[..., :3] = ref.rgb; nk[..., 3] = m
        rows = np.nonzero(m.any(1))[0]; y_top, y_bot = rows.min(), rows.max()
        # 上へ: 一番上の数行の左右の端で、まっすぐな柱(顔の下に隠れる)
        xs_top = np.nonzero(m[min(y_top + 3, y_bot)])[0]
        y_up = int(max(0, eye_y))
        for x in range(xs_top.min(), xs_top.max() + 1):
            col = np.nonzero(m[:, x])[0]
            yt = col.min() if len(col) else y_top
            src = min(yt + 3, y_bot)
            nk[y_up:yt, x, :3] = ref.rgb[src, x]; nk[y_up:yt, x, 3] = 1
        # 下へ: 各列で、体(襟)の下に入る所まで
        for x in np.nonzero(m.any(0))[0]:
            col = np.nonzero(nk[:, x, 3] > .5)[0]; yb = col.max()
            below = np.nonzero(ba[yb:, x] > .5)[0]
            if len(below) == 0: continue
            y_to = min(H - 1, yb + below[0] + 24)
            nk[yb + 1:y_to + 1, x] = nk[max(0, yb - 1), x]
    return f, nk

# ---------------------------------------------------------------- 首の後ろの襟(首の穴の奥)
def _lum(c): return float(c @ np.array([.299, .587, .114]))

def collar_back(body, cx, ref=None, fbox=None):
    """首の後ろの襟。体の「首の穴」を、襟の裏の色で埋める。上の縁は、左右の襟の先を結ぶ曲線にし、輪郭線を引く
    (首をかしげた時に見えても、平らな切り口や途切れた線にならないように)。"""
    ba = body[..., 3] > .5; H, W = ba.shape; cx = int(round(cx))
    bt = L.bbox(body[..., 3], .5)[1]
    col = np.nonzero(ba[bt:, cx])[0]
    if len(col) == 0: return None
    yb = bt + col[0]                                   # 首の穴の一番下(V の底)
    m = np.zeros((H, W), bool); Ls, Rs = [], []
    for y in range(bt, yb + 1):
        l = np.nonzero(ba[y, :cx])[0]; r = np.nonzero(ba[y, cx:])[0]
        if len(l) == 0 or len(r) == 0: continue
        m[y, l.max():cx + r.min() + 1] = True; Ls.append((l.max(), y)); Rs.append((cx + r.min(), y))
    if not m.any() or not Ls: return None
    # 襟の先 = 穴の左右の、首のまわりの襟の一番高い所(穴の縁より少し外まで見る)
    lt0 = min(Ls, key=lambda p: p[1]); rt0 = min(Rs, key=lambda p: p[1])
    wh = rt0[0] - lt0[0]; mg = int(.35 * wh)
    win = np.zeros((H, W), bool); win[bt:bt + max(8, int(.6 * (yb - bt))), max(0, lt0[0] - mg):min(W, rt0[0] + mg)] = True
    bw = ba & win
    def top_pt(xa, xb):
        sub = bw[:, xa:xb]; ys_ = np.nonzero(sub.any(1))[0]
        if not len(ys_): return None
        y = int(ys_.min()); xs_ = np.nonzero(sub[y])[0] + xa; return (int(np.median(xs_)), y)
    lt = top_pt(max(0, lt0[0] - mg), cx) or lt0; rt = top_pt(cx, min(W, rt0[0] + mg)) or rt0
    w = rt[0] - lt[0]; ytop = min(lt[1], rt[1]); rise = .10 * w
    SS = 4; xs = np.linspace(lt[0], rt[0], 40); t = (xs - lt[0]) / max(w, 1)
    ycurve = lt[1] + (rt[1] - lt[1]) * t - rise * 4 * t * (1 - t)            # 首の後ろへ、少し上に膨らむ
    # 塗る範囲 = 曲線 と、首のまわりの襟(窓の中の体)を、ひとまとめに包んだ形。体と首の後ろなので、見えるのは首と襟のすき間だけ
    ys_b, xs_b = np.nonzero(bw)
    pts_all = np.concatenate([np.stack([xs, ycurve], 1), np.stack([xs_b, ys_b], 1).astype(np.float32), [[lt[0], yb + 2], [rt[0], yb + 2]]])
    hull = cv2.convexHull((pts_all * SS).astype(np.int32))
    big = np.zeros((H * SS, W * SS), np.uint8)
    cv2.fillConvexPoly(big, hull, 255, cv2.LINE_AA)
    A = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    A[:, :max(0, lt[0] - 1)] = 0; A[:, rt[0] + 2:] = 0                     # 左右の襟の先より外には出さない(髪の上に出ないように)
    A = np.maximum(A, cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32))
    # 色: 襟の色。白い襟なら少し影にした白、暗い襟なら暗く
    top = body[bt:bt + 30][..., :3][body[bt:bt + 30][..., 3] > .9]
    cc = np.median(top, 0); col_ = cc * (.82 if _lum(cc) > .6 else .5)
    # 輪郭線: 体の輪郭線の色と太さ
    lum = body[..., :3] @ np.array([.299, .587, .114], np.float32)
    dk = (body[..., 3] > .9) & (lum < .3); dk[:bt] = False; dk[bt + 60:] = False
    lc = np.median(body[..., :3][dk], 0) if dk.sum() > 20 else np.array([.2, .15, .15], np.float32)
    line = np.zeros((H * SS, W * SS), np.uint8)
    cv2.polylines(line, [np.stack([xs * SS, ycurve * SS + SS // 2], 1).astype(np.int32)], False, 255, int(1.6 * SS), cv2.LINE_AA)
    Ln = np.clip((cv2.resize(line, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - .15) / .7, 0, 1)
    out = np.zeros_like(body)
    out[..., :3] = col_ * (1 - Ln[..., None]) + lc * Ln[..., None]; out[..., 3] = np.maximum(A, Ln)
    return out

# ---------------------------------------------------------------- スカートの内側の影・脚のなじませ
def skirt_shadow(skirt, body, depth=28):
    """スカートの形を暗くした層(脚の後ろに置く)と、脚の上端を影になじませた体"""
    sa = skirt[..., 3] > .5
    col = np.median(skirt[..., :3][skirt[..., 3] > .9], 0) * .22
    sh = np.zeros_like(skirt); sh[..., :3] = col
    sh[..., 3] = cv2.erode(sa.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32)
    b = body.copy(); ba = b[..., 3] > .5
    ys, xs = np.nonzero(sa); y_top = ys.min(); y_bot = ys.max()
    low = ba.copy(); low[:y_top] = False                      # 脚 = スカートの上端より下で、画面の下の端につながっている所
    n, lab, st, _ = cv2.connectedComponentsWithStats(low.astype(np.uint8)); legs = np.zeros_like(ba)
    for i in range(1, n):
        if st[i, 1] + st[i, 3] >= b.shape[0] - 2: legs |= lab == i
    for x in np.unique(np.nonzero(legs[y_top:y_bot])[1]):
        col_y = np.nonzero(legs[:, x])[0]; col_y = col_y[(col_y > y_top + .5 * (y_bot - y_top))]
        if len(col_y) == 0: continue
        top = col_y.min()
        if top >= y_bot - 2: continue
        for k in range(depth):
            y = top + k
            if y >= b.shape[0]: break
            t = 1 - k / depth
            b[y, x, :3] = b[y, x, :3] * (1 - t * .85) + col * t * .85
    return sh, b

def extend_legs(skirt, body):
    """スカートの下の脚を、腰(スカートの上端)まで上へ延ばす。スカートが揺れても、下に何も無い所や黒い影が見えないように。
    左右の脚の外側の線は、見えている所の傾きのまま上へ。内側(股)は、上の方で左右がくっつく。色は、見えている一番上の行を横に伸び縮みさせて使う。"""
    b = body.copy(); H, W = b.shape[:2]
    sa = skirt[..., 3] > .5
    ys, xs = np.nonzero(sa)
    if not len(ys): return b, {}
    y_top, y_bot = int(ys.min()), int(ys.max())
    ba = b[..., 3] > .5; low = ba.copy(); low[:y_top] = False
    n, lab, st, cen = cv2.connectedComponentsWithStats(low.astype(np.uint8))
    legs = [i for i in range(1, n) if st[i, 1] + st[i, 3] >= H - 2 and st[i, 4] > 200]
    if len(legs) == 0: return b, {}
    legs.sort(key=lambda i: cen[i][0]); info = []
    for i in legs:
        m = lab == i; rows = np.nonzero(m.any(1))[0]; top = int(rows.min())
        # 縁の傾き: 見えている上の方 25 行
        rr = rows[(rows >= top + 6)]                      # フリルで切れた上端は使わない。見えている脚全体で傾きを測る
        if len(rr) < 5: continue
        l = np.array([np.nonzero(m[y])[0].min() for y in rr], np.float32); r = np.array([np.nonzero(m[y])[0].max() for y in rr], np.float32)
        pl = np.polyfit(rr, l, 1); pr = np.polyfit(rr, r, 1)
        yr = int(rr[0])
        ys_src = int(rr[len(rr) // 2])                       # 色の見本: 見えている脚の中ほどの行(上端はフリルの影)
        lr, rr_ = int(np.nonzero(m[ys_src])[0].min()), int(np.nonzero(m[ys_src])[0].max())
        left_leg = (lr + rr_) / 2 < W / 2
        # 太ももは、ほぼまっすぐ。外側だけ、上へ行くほど少し広がる(傾きは 0〜0.08)。見本の行の幅から上へつなぐ
        so = .06
        if left_leg: pl = np.array([so, lr - so * ys_src]); pr = np.array([0., rr_])
        else: pl = np.array([0., lr]); pr = np.array([-so, rr_ + so * ys_src])
        info.append(dict(m=m, top=top, pl=pl, pr=pr, yr=yr, lr=lr, rr=rr_, ys=ys_src))
    if not info: return b, {}
    cx = (np.mean([np.polyval(d['pl'], d['yr']) for d in info]) + np.mean([np.polyval(d['pr'], d['yr']) for d in info])) / 2
    y_hip = y_top + 6                                   # 腰(スカートの上端の少し下)まで
    y_crotch = int(y_hip + .35 * (info[0]['yr'] - y_hip))
    hull0 = cv2.convexHull(np.stack(np.nonzero(sa)[::-1], 1).astype(np.int32))
    hullm = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hullm, hull0, 1); hullm = hullm.astype(bool)
    src_row = {}
    for d in info:
        row = b[d['ys'], d['lr']:d['rr'] + 1].copy(); src_row[id(d)] = row
        for y in range(y_hip, min(d['ys'], y_bot + 1)):  # スカートの一番下の線まで
            lx = float(np.polyval(d['pl'], y)); rx = float(np.polyval(d['pr'], y))
            # 内側は、股の高さで中心に届くように寄せる
            inner_is_right = d['lr'] < cx
            if y < y_crotch + 40 and len(info) == 2:
                t = np.clip((y_crotch + 40 - y) / 40.0, 0, 1)
                if inner_is_right: rx = rx * (1 - t) + (cx + 1) * t
                else: lx = lx * (1 - t) + (cx - 1) * t
            x0, x1 = int(np.floor(lx)), int(np.ceil(rx))
            if x1 <= x0: continue
            xs_ = np.arange(x0, x1 + 1); u = (xs_ - lx) / max(rx - lx, 1)
            src = np.clip(np.round(u * (len(row) - 1)).astype(int), 0, len(row) - 1)
            xc = np.clip(xs_, 0, W - 1)
            ok = (xs_ >= 0) & (xs_ < W) & ((b[y, xc, 3] < .5) | (d['m'][y, xc] & hullm[y, xc]))   # 元の脚も、スカートの外形の中は塗り直す(すその影の線が、脚に残らないように)
            b[y, xs_[ok], :3] = row[src[ok], :3]; b[y, xs_[ok], 3] = 1.0
    # 延ばした所は、スカートの中だけ(外にはみ出さない)
    hull_ = cv2.convexHull(np.stack(np.nonzero(sa)[::-1], 1).astype(np.int32))
    grow = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(grow, hull_, 1); grow = grow.astype(bool)   # スカートの外形の中(すそのギザギザの間も含む)
    new = (b[..., 3] > .5) & ~ba
    b[new & ~grow, 3] = 0
    return b, dict(脚を延ばした画素=int((new & grow).sum()), 脚の本数=len(info))

def skirt_cast_shadow(skirt, body, ref, drop=6, strength=.38):
    """スカートが脚に落とす影を、スカートの層に入れる(スカートと一緒に動く)。脚には影を描かない。
    濃さは、R00 のすそのすぐ下の脚の暗さに合わせる。"""
    sa = skirt[..., 3]; H, W = sa.shape
    M = np.float32([[1, 0, 0], [0, 1, drop]])
    sh = cv2.GaussianBlur(cv2.warpAffine(sa, M, (W, H)), (0, 0), 3.0)
    sh = np.clip(sh - sa, 0, 1)
    legs = body[..., 3] > .5; ys = np.nonzero(sa > .5)[0]
    if not len(ys): return skirt
    legs[:int(ys.min() + .5 * (ys.max() - ys.min()))] = False
    sh *= legs
    # 濃さ: R00 で、影のある所と、その少し下の脚の明るさの比
    lum = ref.rgb @ np.array([.299, .587, .114], np.float32)
    zone = (sh > .3) & ref.opaque; below = np.roll(zone, 14, 0) & legs & (sh < .05) & ref.opaque
    if zone.sum() > 50 and below.sum() > 50:
        ratio = float(np.median(lum[zone]) / max(1e-3, np.median(lum[below])))
        strength = float(np.clip(1 - ratio, .1, .6)) / max(.3, float(np.percentile(sh[zone], 70)))
    col = np.median(skirt[..., :3][sa > .9], 0) * .25
    a_ = np.clip(sh * strength, 0, .7)
    out = skirt.copy()
    add = a_ * (1 - sa)
    out[..., :3] = (skirt[..., :3] * sa[..., None] + col * add[..., None]) / np.maximum(sa + add, 1e-6)[..., None]
    out[..., 3] = sa + add
    return out

def fill_chest(body, ref, neck_left, neck_right):
    """襟の V の内側(首の穴)のうち、首の柱より外の肌(胸・鎖骨のあたり)を、R00 の画素で体に入れる。
    首は体の後ろにあるので、首をかしげても、胸は動かない。上の端は、柱の外だけ(柱の中は首が見える)。"""
    b = body.copy(); ba = b[..., 3] > .5; H, W = ba.shape
    cx = int((neck_left + neck_right) / 2)
    bt = L.bbox(b[..., 3], .5)[1]
    col = np.nonzero(ba[bt:, cx])[0]
    if not len(col): return b, 0
    yb = bt + col[0]; hole = np.zeros((H, W), bool)
    for y in range(bt, yb + 1):
        l = np.nonzero(ba[y, :cx])[0]; r = np.nonzero(ba[y, cx:])[0]
        if len(l) == 0 or len(r) == 0: continue
        hole[y, l.max() + 1:cx + r.min()] = True
    rows = np.nonzero(hole.any(1))[0]
    if not len(rows): return b, 0
    yc = int(rows.min())                                # 左右の襟が両方そろう高さ
    X = np.arange(W)[None, :]; Y = np.arange(H)[:, None]
    outside = (X < neck_left) | (X > neck_right)
    fade = np.clip((Y - (yc + 14)) / 10.0, 0, 1)        # 柱の中は、襟の V の下の方だけ体にする(上は首が見える)
    a = hole & (ref.rgba[..., 3] > .9) & ~ba
    w = np.where(outside, 1.0, fade) * a
    b[..., :3] = np.where(w[..., None] > 0, ref.rgb, b[..., :3]); b[..., 3] = np.maximum(b[..., 3], w)
    return b, int((w > .5).sum())

def virtualize(cdir, spec, ref, strong, log, problems):
    """v2 の画像があれば、gemini/_sheet/ に R01〜/A〜/S〜 を作る。戻り値: 胸の目印 [(x,y),(x,y)] か None"""
    g = os.path.join(cdir, 'gemini'); out = os.path.join(g, '_sheet'); os.makedirs(out, exist_ok=True)
    first = lambda rid: (L.raw_files(g, rid) or [None])[-1]
    dots = None
    c1 = first('C1')
    if c1 and not L.raw_files(g, 'R01'):
        Image.open(c1).convert('RGB').resize((ref.W, ref.H), Image.LANCZOS).save(os.path.join(out, 'R01.png'))
    c2 = first('C2')
    if c2:
        items = [dict(id=a['id'], pair=a.get('pair'), label=a['label']) for a in spec.get('accessories', [])] + \
                [dict(id=s['id'], pair=False, label=s['label']) for s in spec.get('sway', [])]
        dots = split_c2(c2, ref, items, out, strong, log, problems)
    body_top = None
    if os.path.exists(os.path.join(out, 'R01.png')) or L.raw_files(g, 'R01'):
        bf = os.path.join(out, 'R01.png') if not L.raw_files(g, 'R01') else L.raw_files(g, 'R01')[-1]
        ba = L.key(bf, ref.W, ref.H, strong_despill=strong)[..., 3]; body_top = L.bbox(ba, .5)[1]
    else:
        ba = np.zeros((ref.H, ref.W), np.float32)
    h01 = first('H01')
    if h01 and not L.raw_files(g, 'R04'): place_hair_sheet(h01, ref, out, strong, body_top or ref.H * .45, log, problems)
    # 顔の土台・首を R00 から(頼んだ画像があればそちらを使う)
    if not L.raw_files(g, 'R03') or not L.raw_files(g, 'R02'):
        fbox, skin_m = face_box_from_skin(ref, body_top or ref.H * .45)
        eyes = None
        f01 = first('F01')
        if f01 and not L.raw_files(g, 'R08'):
            ok, slog, sp = L.face_sheet(f01, ref, fbox, out, strong); log['顔シート'] = slog; problems += sp
        parts = [os.path.join(out, r + '.png') for r in ('R07', 'R08', 'R09')]
        if all(os.path.exists(p) for p in parts):
            eyes = np.zeros((ref.H, ref.W), bool)
            for p in parts: eyes |= L.key(p, ref.W, ref.H, strong_despill=strong)[..., 3] > .15
            # 口の線(元の絵の口)も消す
            ml = L.find_mouth_line(ref, fbox, None)
            if ml['found']:
                mm = np.zeros_like(eyes); y = int((ml['yl'] + ml['yr']) / 2)
                mm[y - 6:y + 8, int(ml['x0']) - 4:int(ml['x1']) + 5] = True; eyes |= mm
        use_tpl = os.path.exists(os.path.join(TPL, 'face.json')) and os.path.exists(os.path.join(out, 'R07.png')) and spec.get('face_template', True)
        if use_tpl and not L.raw_files(g, 'R03'):
            ir = L.key(os.path.join(out, 'R07.png'), ref.W, ref.H, strong_despill=strong)[..., 3] > .5
            n_, lab_, st_, cen_ = cv2.connectedComponentsWithStats(ir.astype(np.uint8))
            cs = sorted([tuple(cen_[i]) for i in range(1, n_) if st_[i, 4] > 30], key=lambda c: -st_[[i for i in range(1, n_) if tuple(cen_[i]) == c][0], 4])[:2]
            cs = sorted(cs)
            ys_, xs_ = np.nonzero(skin_m); cxm = (cs[0][0] + cs[1][0]) / 2
            chin = float(ys_[np.abs(xs_ - cxm) < 8].max())
            sk = skin_color(ref, fbox)
            if os.path.exists(os.path.join(TPL, 'orig.json')) and spec.get('face_source', 'original') == 'original':
                fbl, nkl = face_from_original(ref, cs[0], cs[1], sk, ba, log, make_neck(ref, skin_m, ba), skin_m); tl = {}
            else:
                fbl, nkl, tl = face_from_template(ref, cs[0], cs[1], chin, sk, ba)
                fbl, nkl = merge_visible(ref, fbl, skin_m, eyes, ba)
            save_on_green(fbl, os.path.join(out, 'R03.png')); save_on_green(nkl, os.path.join(out, 'R02.png'))
            if tl: log['顔の土台と首'] = dict(作り方='型(オペねこ)を合わせた', **tl)
        if not L.raw_files(g, 'R03') and not os.path.exists(os.path.join(out, 'R03.png')):
            fbl = make_face_base(ref, skin_m, eyes, None, body_top)
            save_on_green(fbl, os.path.join(out, 'R03.png'))
            log['顔の土台'] = 'R00 から作った(頼んでいない)'
        if not L.raw_files(g, 'R02') and not os.path.exists(os.path.join(out, 'R02.png')):
            nk = make_neck(ref, skin_m, ba)
            if nk is not None: save_on_green(nk, os.path.join(out, 'R02.png')); log['首'] = 'R00 から作った(頼んでいない)'
    return dots
