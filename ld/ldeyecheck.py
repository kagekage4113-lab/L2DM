# -*- coding: utf-8 -*-
"""白目・黒目の部位別判定(左右別)。

元絵(source/立ち絵.png)と、書き出したパーツを Unity と同じ式で正面に重ねた結果を、目のまわりで比べる。
- 白目の形: IoU、元絵の外に出た面積(はみ出し)、元絵から欠けた面積(欠け)。どこ(鼻側・目尻側・上・下)かも数える
- 白目の色: 両方で白目として見える共通部分(縁を除く)の色の差
- 黒目の形・位置: 正面で見える虹彩(瞳孔・ハイライト込み)の IoU と中心のずれ
- 正面の黒目の欠け: 元絵の黒目のうち、正面の合成で見えない割合(視線を動かした時に増える欠けは ldquality.py の gaze_test)
判定(基準との比較)は ldquality.py が行う。
キャラ名による特別扱いはしない。左右は画面から見た向き(L=画面左)。

合成側は書き出しデータ(Parts・Layout・ld_face.json)から LDFaceLayer.shader の式で計算した推定。Unity での撮影値ではない。
"""
import json, os, sys
import numpy as np, cv2
from PIL import Image

# 測るときの決まり(判定基準は ldquality.py の DEFAULTS / quality_limits.json)
MIN_WHITE_PX = 40      # 元絵の白目がこれ未満なら「要目視」(角度・髪で白目がほとんど見えない)
MIN_COLOR_PX = 25      # 白目の共通部分がこれ未満なら、白目の色は「測定不可」
IRIS_SELFCHECK = .60   # 合成の絵から同じ方法で黒目を取り出し、書き出しデータの黒目と比べた IoU。これ未満なら黒目は「要目視」(この絵柄では黒目の取り出しが不確か)
SOURCE = '書き出しデータ(Parts・Layout・ld_face.json)から LDFaceLayer.shader の正面の式で計算した推定。Unity での撮影値ではない'

# ------------------------------------------------------------------ 合成側(書き出しデータから、Unity の正面を推定)
def _load(cdir):
    out = os.path.join(cdir, 'out', 'unity')
    face = json.load(open(os.path.join(out, 'Layout', 'ld_face.json'), encoding='utf-8'))
    lay = json.load(open(os.path.join(out, 'Layout', 'rough_layout.json'), encoding='utf-8'))
    return face, lay, os.path.join(out, 'Parts')

def _part(parts_dir, it):
    im = Image.open(os.path.join(parts_dir, it.get('png', it['name']) + '.png')).convert('RGBA')
    sc = float(it.get('scale', 1) or 1)
    if abs(sc - 1) > 1e-6: im = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) / 255
    if it.get('flip'): a = a[:, ::-1]
    return a

def _band(e):
    """LDFaceLayer.shader _Mode 0/1 の切り抜き(正面: lid=0, smile=0 なので u=up0, lo=lo0)"""
    h, w = int(e['h']), int(e['w'])
    up = np.asarray(e['up'], np.float32)[:w]; lo = np.asarray(e['lo'], np.float32)[:w]
    py = np.arange(h, dtype=np.float32)[:, None]
    sat = lambda v: np.clip(v, 0, 1)
    return sat(py - up[None] + .5) * sat(lo[None] - py + .5) * sat(lo - up)[None]

def _window(a, ox, oy, w, h):
    """a の (ox,oy) から w×h を切り出す。はみ出した所は透明"""
    out = np.zeros((h, w) + a.shape[2:], np.float32)
    x0, y0 = max(0, ox), max(0, oy); x1, y1 = min(a.shape[1], ox + w), min(a.shape[0], oy + h)
    if x1 > x0 and y1 > y0: out[y0 - oy:y1 - oy, x0 - ox:x1 - ox] = a[y0:y1, x0:x1]
    return out

def render(cdir, gaze=None):
    """書き出しデータを重ねる。返り値: canvas(H,W,4)、各層の見える量 vis[name](H,W)。
    gaze: {'L': dx, 'R': dx} 黒目を横に dx px ずらす(画面の向き)。"""
    face, lay, pdir = _load(cdir)
    H, W = int(lay['canvasH']), int(lay['canvasW'])
    eyes = {e['name']: e for e in face['eyes']}
    items = [it for it in lay['items'] if it.get('active', True)]
    items = sorted(enumerate(items), key=lambda t: (t[1].get('order', 0), t[0]))
    layers = []
    for _, it in items:
        try: a = _part(pdir, it)
        except FileNotFoundError: continue
        x, y = int(round(it['x'])), int(round(it['y']))
        nm = it['name']
        for kind in ('white', 'iris'):
            for sd, e in eyes.items():
                if nm != f'eye_{kind}_{sd}': continue
                band = _band(e); ex, ey = int(e['x']) - x, int(e['y']) - y
                h, w = band.shape
                sub = _window(a, ex, ey, w, h)
                if kind == 'iris':
                    dx = float((gaze or {}).get(sd, 0))
                    if dx:
                        M = np.float32([[1, 0, dx], [0, 1, 0]])
                        sub = cv2.warpAffine(sub, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
                    wit = next((t for t in lay['items'] if t['name'] == f'eye_white_{sd}'), None)
                    if wit is not None:   # 黒目は、白目の絵の形で切り抜く(シェーダの _WhiteTex)
                        wa = _part(pdir, wit); wx, wy = int(e['x']) - int(round(wit['x'])), int(e['y']) - int(round(wit['y']))
                        sub[..., 3] *= _window(wa, wx, wy, w, h)[..., 3]
                sub[..., 3] *= band
                a = sub; x, y = int(e['x']), int(e['y'])
        layers.append((nm, a, x, y))
    canvas = np.zeros((H, W, 4), np.float32)
    alphas = []
    for nm, a, x, y in layers:
        full = np.zeros((H, W, 4), np.float32)
        x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + a.shape[1]), min(H, y + a.shape[0])
        if x1 <= x0 or y1 <= y0: alphas.append((nm, np.zeros((H, W), np.float32))); continue
        full[y0:y1, x0:x1] = a[y0 - y:y1 - y, x0 - x:x1 - x]
        al = full[..., 3:]
        canvas[..., :3] = canvas[..., :3] * (1 - al) + full[..., :3] * al
        canvas[..., 3:] = canvas[..., 3:] * (1 - al) + al
        alphas.append((nm, full[..., 3]))
    # 見える量 = 自分のアルファ × 上に重なる層すべての (1-アルファ)
    vis = {}; cover = np.ones((H, W), np.float32)
    for nm, al in reversed(alphas):
        vis[nm] = al * cover if nm not in vis else vis[nm] + al * cover
        cover = cover * (1 - al)
    return canvas, vis, face

# ------------------------------------------------------------------ 元絵側の抽出(色 + まつ毛・黒目との位置関係)
def _lab(rgb):
    return cv2.cvtColor(np.ascontiguousarray(rgb, np.float32), cv2.COLOR_RGB2Lab)

def extract(rgb, alpha, roi, hint=None, eye_w=None, eye_rect=None):
    """目のまわり roi=(x0,y0,x1,y1) で、見えている白目と黒目を元の絵から取り出す。
    hint: 黒目の中心の手がかり(画面座標)。無くてもよい。返り値 dict(white, iris, info)"""
    x0, y0, x1, y1 = roi
    rgb = rgb[y0:y1, x0:x1]; a = alpha[y0:y1, x0:x1]
    h, w = rgb.shape[:2]
    lab = _lab(rgb); L = lab[..., 0]; ab = lab[..., 1:]
    # 肌: 目の下(roi の下 1/4)の明るい所の中央値
    low = lab[int(h * .78):, int(w * .2):int(w * .8)].reshape(-1, 3)
    low = low[low[:, 0] > 45]
    if len(low) < 10: low = lab.reshape(-1, 3)
    skin = np.median(low, 0)
    dskin = np.linalg.norm(lab - skin, axis=2)
    sab = skin[1:]; sn = np.linalg.norm(sab) + 1e-6
    proj = (ab @ (sab / sn))                     # 肌の色み(赤・黄)の方向の強さ
    chroma = np.linalg.norm(ab, axis=2)
    dark = L < min(48., skin[0] - 28)
    opaque = a > .5
    skin_c = float(np.hypot(skin[1], skin[2]))
    # 肌: 肌の色に近いか、肌と同じ色みで同じくらいの濃さ・明るさ(琥珀色・赤の黒目は色みが濃いので肌にしない)
    skin_i = (dskin < 8) | ((proj >= .5 * sn) & (np.abs(chroma - skin_c) < 10) & (L > skin[0] - 20))   # 黒目を探す時の肌
    skinlike = (dskin < 6) | (proj >= .5 * sn)   # 白目を探す時の肌(肌の色みがあれば肌)
    warm = skinlike
    # 黒目の手がかり: 肌より暗く、肌と違う色のかたまり(細い線=まつ毛・輪郭は開いて消す)
    D = opaque & (L < skin[0] - 18) & (dskin > 9)
    # 目の四角(LD が見つけた目の位置)の少し外までに限る。髪のかたまりを黒目と取り違えないため
    hx, hy = (w / 2, h / 2) if hint is None else (hint[0] - x0, hint[1] - y0)
    rect = np.zeros((h, w), bool)
    if eye_rect is not None:
        ex_, ey_, ew_, eh_ = eye_rect; mx_, my_ = .15 * ew_, .15 * eh_
        rect[max(0, int(ey_ - y0 - my_)):int(ey_ - y0 + eh_ + my_), max(0, int(ex_ - x0 - mx_)):int(ex_ - x0 + ew_ + mx_)] = True
    else: rect[:] = True
    # 黒目の色: 手がかりのまわりの暗い画素を 3 色にまとめ、その色に近い所だけを黒目の候補にする(赤い髪などを除く)
    Y_, X_ = np.mgrid[0:h, 0:w]
    rad = .15 * (eye_w or w * .6)
    disc = D & (np.hypot(X_ - hx, Y_ - hy) <= rad)
    if disc.sum() >= 12:
        smp = lab[disc].astype(np.float32)
        kk = min(3, len(smp))
        _, _, cen_ = cv2.kmeans(smp, kk, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, .5), 3, cv2.KMEANS_PP_CENTERS)
        dist = np.min(np.linalg.norm(lab[..., None, :] - cen_[None, None], axis=3), axis=2)
        D = D & (dist < 22)
    D &= rect
    r = max(2, int(round(.06 * (eye_w or w * .6))))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    op = cv2.morphologyEx(D.astype(np.uint8), cv2.MORPH_OPEN, k) > 0
    n, lab_, st, cen = cv2.connectedComponentsWithStats(op.astype(np.uint8))
    best, bs = 0, -1e9
    for i in range(1, n):
        if st[i, 4] < r * r: continue
        comp = lab_ == i
        s = -np.hypot(cen[i][0] - hx, cen[i][1] - hy) / w
        if comp[int(np.clip(hy, 0, h - 1)), int(np.clip(hx, 0, w - 1))]: s += 1
        s -= 2 * (st[i, 0] == 0 or st[i, 1] == 0 or st[i, 0] + st[i, 2] >= w or st[i, 1] + st[i, 3] >= h)   # roi の端に付く物(髪)は下げる
        if s > bs: best, bs = i, s
    if best:
        irisL = float(np.median(L[lab_ == best]))
    else:
        irisL = skin[0] - 40
    # 白目の候補: 肌の色み(赤・黄)が弱く、色が薄く(灰・うす紫・青みの影も可)、黒目より十分明るい
    hiL = float(np.percentile(L[opaque], 99)) if opaque.any() else 100.
    midL = max(45., (irisL + hiL) / 2 - 5)
    wc = opaque & ~skinlike & ~warm & ~dark & (L > midL) & (chroma < max(12., .25 * (hiL - irisL)))
    M = opaque & (dskin > 9) & ~wc
    info = dict(skin=[float(v) for v in skin], iris_L=irisL, white_minL=midL)
    if best == 0:
        return dict(white=np.zeros((h, w), bool), iris=np.zeros((h, w), bool), info=dict(info, ok=False, reason='黒目が見つからない'))
    core = lab_ == best
    cx0, cx1 = st[best, 0], st[best, 0] + st[best, 2] - 1
    cy0 = st[best, 1]; cwid = cx1 - cx0 + 1
    # 黒目の形: 白目より暗い線(黒目のふち・まつ毛)で囲まれた所を埋める。明るい下側やハイライトも黒目に入る
    Dk = opaque & ~skinlike & (L < midL - 5)
    Dc = cv2.morphologyEx(Dk.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))) > 0
    n3, lab3, st3, _ = cv2.connectedComponentsWithStats(Dc.astype(np.uint8))
    ids = np.unique(lab3[core & Dc]); ids = ids[ids > 0]
    ring = np.isin(lab3, ids) if len(ids) else core.copy()
    # 行ごとに、黒目の幅の中で、ふちの線の左端から右端までを黒目とする(下側が明るく、下のふちの線が無い絵でも埋まる)
    # 黒目の幅: まつ毛が乗る上の方を除き、かたまりの下 6 割の行の左右の端(中央値)から決める
    cys = np.nonzero(core.any(1))[0]
    rows_ = [y for y in cys if y >= cys.min() + .4 * (cys.max() - cys.min())]
    if len(rows_) >= 3:
        lo_x = np.median([np.nonzero(core[y])[0].min() for y in rows_]); hi_x = np.median([np.nonzero(core[y])[0].max() for y in rows_])
        cx0, cx1 = int(lo_x), int(hi_x); cwid = cx1 - cx0 + 1
    xa_, xb_ = int(max(0, cx0 - .15 * cwid)), int(min(w - 1, cx1 + .15 * cwid))
    iris = np.zeros((h, w), bool)
    for y in range(h):
        xs_ = np.nonzero(ring[y, xa_:xb_ + 1])[0] + xa_
        if len(xs_) >= 2 and xs_.max() - xs_.min() >= .3 * cwid:
            iris[y, xs_.min():xs_.max() + 1] = True
        elif len(xs_): iris[y, xs_] = True
    for x in range(xa_, xb_ + 1):   # 縦にも、黒目の幅の中で上端から下端までを埋める(下の明るい部分が白目と同じ色の行も)
        ys_ = np.nonzero(iris[:, x])[0]
        if len(ys_) >= 2: iris[ys_.min():ys_.max() + 1, x] = True
    iris = (iris & opaque & ~skin_i) | core
    # 白目 = 白目の候補のうち黒目以外で、黒目のそばにあり、黒目の上端より下にあるかたまり
    near = cv2.dilate(core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4 * r + 1, 4 * r + 1))) > 0
    wc2 = wc & ~iris
    n2, lab2, st2, cen2 = cv2.connectedComponentsWithStats(wc2.astype(np.uint8), connectivity=4)
    keep = np.zeros(n2, bool)
    for j in range(1, n2):
        if st2[j, 4] < 3: continue
        if cen2[j][1] < cy0: continue                         # まつ毛より上(髪・肌のつや)
        if not ((lab2 == j) & near).any(): continue           # 黒目から離れた白(髪・服)は白目ではない
        keep[j] = True
    white = keep[lab2]
    # 白目の上縁・下縁を放物線でつなぎ、その外の黒目(まつ毛・下まぶたの線)を除く
    cols = np.nonzero(white.any(0) & ~iris.any(0))[0]   # 黒目の無い列(黒目の両側)の白目だけで、まぶたの線を決める
    Y = np.arange(h)[:, None]
    if len(cols) >= 4:
        top = np.array([np.nonzero(white[:, c])[0].min() for c in cols], np.float64)
        bot = np.array([np.nonzero(white[:, c])[0].max() for c in cols], np.float64)
        # 白目の無い列(黒目の上)は、両側の白目の上縁・下縁を直線でつなぐ
        upl = np.interp(np.arange(w), cols, top); lol = np.interp(np.arange(w), cols, bot)
        if (cols < cx0).sum() >= 3 and (cols > cx1).sum() >= 3:   # 両側に白目があれば、上縁は山なり(放物線)でつなぐ
            near_c = np.abs(cols - (cx0 + cx1) / 2) <= 1.5 * cwid
            if near_c.sum() >= 6:
                p = np.polyfit(cols[near_c], top[near_c], 2)
                if p[0] > 0: upl = np.where((np.arange(w) >= cx0) & (np.arange(w) <= cx1), np.minimum(upl, np.polyval(p, np.arange(w))), upl)
        iris &= (Y >= upl[None] - 1)
        # 下: 白目の下縁の線より下は、黒目の幅の外(下まぶたの線)だけ除く
        xo = np.ones(w, bool); xo[max(0, cx0 - 2):cx1 + 3] = False
        iris &= ~((Y > lol[None] + 1) & xo[None])
    iris = cv2.morphologyEx(iris.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    n4, lab4, st4, _ = cv2.connectedComponentsWithStats(iris.astype(np.uint8))
    if n4 > 1: iris = lab4 == (1 + int(np.argmax(st4[1:, 4])))
    white &= ~iris
    info.update(ok=True, white_px=int(white.sum()), iris_px=int(iris.sum()))
    # 白目の色と黒目の色の差(抽出のしやすさ)
    if white.any() and iris.any():
        info['white_iris_dE'] = float(np.linalg.norm(np.median(lab[white], 0) - np.median(lab[iris], 0)))
    return dict(white=white, iris=iris, info=info)

# ------------------------------------------------------------------ 比べる
def _iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else None

def _regions(diff, src_white, src_iris, side):
    """差分の画素が、鼻側・目尻側・下・上のどこか(元絵の黒目の左右の端と、元絵の目の開いた所の上下の中ほどで分ける)"""
    out = dict(鼻側=0, 目尻側=0, 下=0, 上=0)
    if not diff.any(): return out
    ref = src_iris if src_iris.any() else src_white
    op = src_white | src_iris
    if not ref.any(): return out
    xs = np.nonzero(ref)[1]; ix0, ix1 = xs.min(), xs.max()
    ys_all = np.nonzero(op)[0]; cy = (ys_all.min() + ys_all.max()) / 2
    nose = +1 if side == 'L' else -1   # 画面左の目は、鼻が画面の右
    dy, dx = np.nonzero(diff)
    for x, y in zip(dx, dy):
        col = op[:, x]
        side_x = (x - (ix0 + ix1) / 2) * nose > 0   # 鼻の方か
        if not col.any(): out['鼻側' if side_x else '目尻側'] += 1; continue   # 元絵で目の無い列(目の外へ広がった所)
        c = (np.nonzero(col)[0].min() + np.nonzero(col)[0].max()) / 2
        if y > c + 1: out['下'] += 1          # その列の目の開いた所の中ほどより下
        elif x > ix1: out['鼻側' if nose > 0 else '目尻側'] += 1
        elif x < ix0: out['目尻側' if nose > 0 else '鼻側'] += 1
        else: out['上'] += 1
    return out

def _centroid(m):
    ys, xs = np.nonzero(m)
    return (float(xs.mean()), float(ys.mean())) if len(xs) else None

def measure(cdir, image_dir=None):
    """左右の目ごとに、白目と黒目を元絵と比べる。返り値 dict(source, eyes={L:..., R:...}, image)"""
    src_im = Image.open(os.path.join(cdir, 'source', '立ち絵.png')).convert('RGBA')
    canvas, vis, face = render(cdir)
    H, W = canvas.shape[:2]
    if src_im.size != (W, H): src_im = src_im.resize((W, H), Image.LANCZOS)
    src = np.asarray(src_im).astype(np.float32) / 255
    res = dict(source=SOURCE, eyes={})
    if not face.get('eyes'):
        for sd in ('L', 'R'): res['eyes'][sd] = dict(status='測定不可', notes=['書き出しデータに目が無い(ld_face.json の eyes が空)'])
        return res
    k3 = np.ones((3, 3), np.uint8); dl = lambda m: cv2.dilate(m.astype(np.uint8), k3) > 0
    tiles = []
    for e in face['eyes']:
        sd = e['name']
        ex, ey, ew, eh = int(e['x']), int(e['y']), int(e['w']), int(e['h'])
        mx, my = int(.35 * ew), int(.45 * eh)
        cw = vis.get(f'eye_white_{sd}', np.zeros((H, W))) > .5
        ci = vis.get(f'eye_iris_{sd}', np.zeros((H, W))) > .5
        # 比べる範囲: 目の四角を広げた所 + 合成で白目・黒目が見える所(元絵側を LD の白目だけで決めない)
        x0, y0, x1, y1 = ex - mx, ey - my, ex + ew + mx, ey + eh + my
        for m in (cw, ci):
            ys, xs = np.nonzero(m)
            if len(xs): x0, y0, x1, y1 = min(x0, xs.min() - 4), min(y0, ys.min() - 4), max(x1, xs.max() + 5), max(y1, ys.max() + 5)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        roi = (x0, y0, x1, y1)
        hint = (ex + e.get('irisX', ew / 2), ey + e.get('irisY', eh / 2))
        sx = extract(src[..., :3], src[..., 3], roi, hint, ew, (ex, ey, ew, eh))
        cx_ = extract(canvas[..., :3], canvas[..., 3], roi, hint, ew, (ex, ey, ew, eh))   # 自己チェック用
        cw_r, ci_r = cw[y0:y1, x0:x1], ci[y0:y1, x0:x1]
        selfw, selfi = _iou(cx_['white'], cw_r), _iou(cx_['iris'], ci_r)
        sw, si = sx['white'], sx['iris']
        r = dict(roi=list(roi), selfcheck=dict(white_iou=selfw, iris_iou=selfi), extract=sx['info'], notes=[])
        if not sx['info'].get('ok'):
            r.update(status='測定不可'); r['notes'].append('元絵: ' + sx['info'].get('reason', '取り出せない'))
            res['eyes'][sd] = r; continue
        r['status'] = '測定済み'
        if sw.sum() < MIN_WHITE_PX:
            r['status'] = '要目視'
            r['notes'].append(f'元絵の白目が小さい({int(sw.sum())}px)。角度や髪で隠れている可能性があり、白目の形は判定しない')
        # 白目の形。はみ出し・欠けは縁の 1px のぶれを数えず、黒目のある所(元絵・合成のどちらか)も除く(黒目のずれは黒目の項目で見る)
        irs = si | ci_r
        over = cw_r & ~dl(sw) & ~irs; miss = sw & ~dl(cw_r) & ~irs; ns = max(1, int(sw.sum()))
        r['white'] = dict(src_px=int(sw.sum()), out_px=int(cw_r.sum()), iou=_iou(sw, cw_r),
                          over_px=int(over.sum()), miss_px=int(miss.sum()), over=over.sum() / ns, miss=miss.sum() / ns,
                          over_where=_regions(over, sw, si, sd), miss_where=_regions(miss, sw, si, sd))
        if sw.sum() >= MIN_WHITE_PX and cw_r.sum() < .25 * sw.sum():
            r['notes'].append(f'合成の白目({int(cw_r.sum())}px)が元絵({int(sw.sum())}px)の 1/4 未満。白目が消えている可能性')
        # 白目の色(共通部分、縁を 1px 除く)
        cm = cv2.erode((sw & cw_r).astype(np.uint8), k3) > 0
        if cm.sum() >= MIN_COLOR_PX:
            d = np.linalg.norm(_lab(src[y0:y1, x0:x1, :3])[cm] - _lab(canvas[y0:y1, x0:x1, :3])[cm], axis=1)
            r['white_color'] = dict(px=int(cm.sum()), dE_median=float(np.median(d)), dE_p90=float(np.percentile(d, 90)))
        else:
            r['white_color'] = dict(px=int(cm.sum()), dE_median=None, reason=f'共通部分が少ない({int(cm.sum())}px)')
        # 黒目の形・位置(瞳孔・ハイライト込みで見えている所。まぶた・前髪で自然に隠れた所は元絵でも見えないので比べない)
        c1, c2 = _centroid(si), _centroid(ci_r)
        shift = None if c1 is None or c2 is None else (c2[0] - c1[0], c2[1] - c1[1])
        r['iris'] = dict(src_px=int(si.sum()), out_px=int(ci_r.sum()), iou=_iou(si, ci_r),
                         shift_px=None if shift is None else [round(shift[0], 1), round(shift[1], 1)],
                         shift=None if shift is None else float(np.hypot(*shift) / ew),
                         front_miss=float((si & ~dl(ci_r)).sum() / max(1, si.sum())))
        if selfi is None or selfi < IRIS_SELFCHECK:
            r['iris']['status'] = '要目視'
            r['notes'].append(f"黒目の取り出しが不確か(自己チェック IoU {0 if selfi is None else selfi:.2f})。黒目の形・ずれは目で確かめる")
        res['eyes'][sd] = r
        if image_dir:
            tiles.append(_tile(src[y0:y1, x0:x1], canvas[y0:y1, x0:x1], sw, cw_r, si, ci_r, over, miss))
    if image_dir and tiles:
        os.makedirs(image_dir, exist_ok=True)
        _save_sheet(tiles, os.path.join(image_dir, IMAGE))
        res['image'] = IMAGE
    return res

IMAGE = 'check_目_白目黒目.png'

def _where(d):
    tot = sum(d.values())
    t = [f'{k}' for k, v in sorted(d.items(), key=lambda t: -t[1]) if v and v >= .25 * tot]
    return '・'.join(t[:2]) if t else '-'

# ------------------------------------------------------------------ 確認画像
COL_OVER = (1., .35, 0.)     # はみ出し(合成にだけある): オレンジ
COL_MISS = (0., .55, 1.)     # 欠け(元絵にだけある): 青
COL_BOTH = (.85, .85, .85)   # 両方

def _tile(src, comp, sw, cw, si, ci, over, miss, S=5):
    def flat(img):
        a = img[..., 3:]; return img[..., :3] * a + (1 - a)
    s, c = flat(src), flat(comp)
    def outline(img, m, col):
        e = m & ~(cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
        o = img.copy(); o[e] = col; return o
    s_ = outline(outline(s, sw, (1, 0, 1)), si, (0, .8, 0))
    c_ = outline(outline(c, cw, (1, 0, 1)), ci, (0, .8, 0))
    dw = np.ones_like(s) * .15 + s * .25
    dw[sw | cw] = COL_BOTH; dw[over] = COL_OVER; dw[miss] = COL_MISS
    di = np.ones_like(s) * .15 + s * .25
    di[si & ci] = COL_BOTH; di[ci & ~si] = COL_OVER; di[si & ~ci] = COL_MISS
    row = [s, s_, c_, dw, di]
    big = [cv2.resize(t, (t.shape[1] * S, t.shape[0] * S), interpolation=cv2.INTER_NEAREST) for t in row]
    pad = np.ones((big[0].shape[0], 6, 3))
    return np.concatenate(sum([[b, pad] for b in big], [])[:-1], 1)

def _save_sheet(tiles, path):
    from PIL import ImageDraw
    Wm = max(t.shape[1] for t in tiles)
    head = 64
    rows = [np.pad(t, ((0, 10), (0, Wm - t.shape[1]), (0, 0)), constant_values=1) for t in tiles]
    im = np.concatenate([np.ones((head, Wm, 3))] + rows, 0)
    pil = Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(pil)
    try:
        from PIL import ImageFont
        f = None
        for p in ('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc', 'C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/msgothic.ttc'):
            if os.path.exists(p): f = ImageFont.truetype(p, 16); break
    except Exception: f = None
    txt = ('左から: 元絵 / 元絵から取り出した白目(紫の縁)と黒目(緑の縁) / 合成(書き出しデータから推定)の白目と黒目 / 白目の差 / 黒目の差\n'
           '白目の差: オレンジ=はみ出し 青=欠け 灰=白目(縁の1pxのずれと黒目の所は数えない)。黒目の差: オレンジ=合成だけ 青=元絵だけ 灰=両方\n'
           '合成は書き出しデータからの推定(Unity の撮影ではない)。上の段=画面左の目、下の段=画面右の目')
    d.multiline_text((6, 6), txt, fill=(0, 0, 0), font=f, spacing=6)
    pil.save(path)

if __name__ == '__main__':
    import pprint
    pprint.pprint(measure(sys.argv[1], image_dir=sys.argv[2] if len(sys.argv) > 2 else None), width=140)
