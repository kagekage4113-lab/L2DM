"""衣装(インナー)を脚の原型に合わせる(InnerWear C1)。

どの衣装・どの脚にも同じ式。衣装名・キャラ名で分けない。
  - 拡大率は縦横同じ(衣装の形を変えない)。
  - 縦: 衣装の股の下端を、脚の股(左右に分かれ始める行)より DELTA だけ下に置く。
  - 横と拡大率: 衣装の腰の帯(上端から股までの BAND の行)の本体の左右の縁を、
    同じ行の脚の外側の縁より MARGIN だけ外に置く。左右の縁のずれの平均がいちばん小さい拡大率を選ぶ。
  - 飾り(フリルの先・リボン)は合わせに使わない(はみ出してよい)。
DELTA と MARGIN は、基準の衣装 P01 を標準の脚 L01 に原本のまま重ねた位置から測った値
(tools/innerwear_fit.py --calibrate で測り直せる)。
座標はすべて脚の原型の画像(leg.png、原本の 1/2)の画素。
"""
import os, json
import numpy as np, cv2
from PIL import Image
from . import registry

DELTA = .0045        # 衣装の股の下端 − 脚の股 (脚の高さに対する割合。+ は下)
MARGIN = .0023       # 衣装の腰の縁 − 脚の外側の縁 (腰の幅に対する割合。+ は外)
BAND = .35
SIDE_FRAC = .6       # brief の腰の横の縁のうち、上端から裾の外の角までのこの割合を腰に沿わせる。角の近くは脚の出口へ曲がり始めるので沿わせない
                     # (基準の P01 を L01 に描いた位置でも、角の近くは脚の縁より内側にある)
S_RANGE = (.4, 2.5)
OK_DEV = 2.0         # 合格: 腰ずれの平均がこの画素以下(脚の画像=原本の1/2の画素)
OK_CROTCH_X = 4.     # 合格: 股の横ずれがこの画素以下
OK_PX = 20           # 合格: 突出・肌の見えがそれぞれこの画素以下
TOL_PX = 3           # はみ出しを数える時の許し(leg.png の画素)。採点の前に決めておく


def load_garment(meta):
    im = np.asarray(Image.open(registry.path(meta, 'image')).convert('RGBA')).astype(np.float32) / 255
    body = np.asarray(Image.open(registry.path(meta, 'mask')).convert('L')) > 127
    H, W = body.shape
    lm = {k: (None if p is None else np.array([p[0] * W, p[1] * H], np.float32)) for k, p in meta['landmarks'].items()}
    deco = (im[..., 3] > .5) & ~cv2.dilate(body.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    return dict(meta=meta, rgba=im, body=body, deco=deco, lm=lm, type=meta.get('shape', 'brief'))


RASTER_H = 840        # 輪郭だけの原型(試験形状)を絵にする時の高さ(画素)。画像の原型の脚とだいたい同じ


def leg_rgba(meta):
    """脚の原型の絵(RGBA、0〜1)。画像が無く輪郭だけの原型(試験形状)は、輪郭を塗って灰色の脚の絵にする。
    輪郭の枠(x 0〜aspect、y 0〜1)がそのまま画像の不透明の枠になる(legs.fit の u,v と同じ)。"""
    if meta.get('mask'):
        return np.asarray(Image.open(registry.path(meta, 'mask')).convert('RGBA')).astype(np.float32) / 255
    from . import legs
    C = legs.load_contour(meta); Hh = RASTER_H; Ww = int(round(C['aspect'] * Hh)) + 1
    pt = lambda P: [(float(u) * C['aspect'] * Hh, float(v) * Hh) for u, v in P]
    cy = float(C['crotch'][1])
    inL = [q for q in C['innerLeft'] if q[1] >= cy]; inR = [q for q in C['innerRight'] if q[1] >= cy]
    poly = pt(C['outerLeft']) + pt(inL[::-1]) + pt([C['crotch']]) + pt(inR) + pt(C['outerRight'][::-1])
    m = np.zeros((Hh + 1, Ww), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(poly) * 4).astype(np.int32)], 255, lineType=cv2.LINE_AA, shift=2)
    a = (m.astype(np.float32) / 255)
    return np.dstack([np.full_like(a, .8), np.full_like(a, .7), np.full_like(a, .65), a])


def leg_space(meta):
    """脚の原型の画像と、行ごとの外側の縁、股の行、腰の幅。股は legs.contour_from_mask と同じ測り方。"""
    from . import legs
    im = leg_rgba(meta)
    m = im[..., 3] > .5
    rows = np.flatnonzero(m.any(1)); y0, y1 = int(rows.min()), int(rows.max())
    C = legs.contour_from_mask(meta) if meta.get('mask') else legs.load_contour(meta)
    crotch = y0 + float(C['crotch'][1]) * (y1 - y0)
    L = np.full(m.shape[0], np.nan, np.float32); R = L.copy()
    for y in rows:
        xs = np.flatnonzero(m[y]); L[y], R[y] = xs[0], xs[-1]
    hipw = float(np.nanmedian((R - L)[y0:int(crotch)])) if crotch > y0 else float(R[y0] - L[y0])
    # 股の横の位置: 股のすぐ下の数行で、左右の脚の間(すき間か暗い線)の真ん中
    cx = []
    for y in range(int(round(crotch)), min(y1, int(round(crotch)) + 6)):
        xs = np.flatnonzero(m[y])
        if len(xs) < 2: continue
        gaps = np.flatnonzero(np.diff(xs) > 1)
        if len(gaps): i = gaps[np.argmin(np.abs(xs[gaps] - (xs[0] + xs[-1]) / 2))]; cx.append((xs[i] + xs[i + 1]) / 2)
    crotch_x = float(np.median(cx)) if cx else float((L[int(crotch)] + R[int(crotch)]) / 2)
    return dict(meta=meta, rgba=im, mask=m, top=y0, bottom=y1, crotch=crotch, crotch_x=crotch_x, L=L, R=R, hipw=hipw, H=float(y1 - y0))


def side_rows(g):
    """左右それぞれ、腰に沿う縁の行(garment.png の y の範囲)。
    brief: 上端〜裾の外の角(その下の縁は脚の出口で、腰には沿わない)。shorts: 上端〜上端から股までの BAND(その下は膨らみ)。"""
    lm = g['lm']; top = float(lm['waistCenter'][1]); cr = float(lm['crotchBottom'][1])
    band = top + BAND * (cr - top)
    if g['type'] == 'shorts': return (top, band), (top, band)
    l, r = lm.get('hemLeftOuter'), lm.get('hemRightOuter')
    e = lambda p: top + SIDE_FRAC * ((float(p[1]) if p is not None else band) - top)
    return (top, e(l)), (top, e(r))


def band_edges(g):
    """腰の帯の行(garment.png の y)と本体の左右の縁。左右とも腰に沿う行だけ。"""
    (a, b), (c, d) = side_rows(g)
    body = g['body']; out = []
    for y in range(int(np.ceil(max(a, c))), int(min(b, d)) + 1):
        xs = np.flatnonzero(body[y])
        if len(xs): out.append((y, xs[0], xs[-1]))
    return np.array(out, np.float32)


def solve(g, leg, delta=DELTA, margin=MARGIN):
    """衣装 → 脚の画像 の変換 (s, tx, ty)。leg.png の x = tx + s·u、y = ty + s·v(u,v は garment.png の画素)。"""
    bd = band_edges(g); cr = float(g['lm']['crotchBottom'][1])
    target_cr = leg['crotch'] + delta * leg['H']; m = margin * leg['hipw']
    best = None
    for s in np.arange(S_RANGE[0], S_RANGE[1], .0025):
        ty = target_cr - s * cr
        Y = np.clip(np.round(ty + s * bd[:, 0]).astype(int), leg['top'], leg['bottom'])
        LL, RR = leg['L'][Y] - m, leg['R'][Y] + m
        # 横: 左右の縁のずれの平均が 0 になる tx(中央をそろえる)
        tx = float(np.mean(((LL - s * bd[:, 1]) + (RR - s * bd[:, 2])) / 2))
        el, er = tx + s * bd[:, 1] - LL, tx + s * bd[:, 2] - RR
        err = float(np.mean(np.abs(el)) + np.mean(np.abs(er))) / 2
        if best is None or err < best['err']:
            best = dict(s=float(s), tx=tx, ty=float(ty), err=err, 左の縁=float(np.mean(el)), 右の縁=float(np.mean(er)))
    return best


def warp(g, T, shape):
    """衣装を脚の画像の上へ置いた (色と透明, 本体, 飾り)。"""
    M = np.array([[T['s'], 0, T['tx']], [0, T['s'], T['ty']]], np.float32)
    h, w = shape[:2]
    prem = g['rgba'].copy(); prem[..., :3] *= prem[..., 3:]
    p = cv2.warpAffine(prem, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    a = p[..., 3:]; rgba = np.dstack([np.where(a > 1e-4, p[..., :3] / np.maximum(a, 1e-4), 0), a])
    body = cv2.warpAffine(g['body'].astype(np.float32), M, (w, h), flags=cv2.INTER_LINEAR) > .5
    deco = cv2.warpAffine(g['deco'].astype(np.float32), M, (w, h), flags=cv2.INTER_LINEAR) > .5
    return rgba, body, deco


HUG_SMOOTH = .04     # 腰に沿わせるずらし量を縦にならす幅(衣装の高さに対する割合)。レース・フリルの凸凹を追わない
HUG_FADE = .08       # 沿わせる行の下端から、ずらしを 0 へ戻す行数(衣装の高さに対する割合)
HUG_WARN = .12       # 1 行のずらしが本体の幅のこの割合を超えたら「形が合わない」(要確認)


def hug_rows(g, T):
    """左右それぞれ、腰に沿わせる行(脚の画像の y の範囲)。"""
    y = lambda v: T['ty'] + T['s'] * v
    return tuple((y(a), y(b)) for a, b in side_rows(g))


def hug(g, leg, T, rgba, body, deco, margin=MARGIN):
    """置いた衣装の左右の縁を、行ごとに横へずらして(脚の外側の縁 + MARGIN)に沿わせる。縦は動かさない。
    行の中は、左の縁と右の縁の間を一次式で伸び縮み、縁より外(飾り)は縁と同じだけ動く。
    ずらしは縦になめらかにし、沿わせる行の下では 0 へ戻す(脚の出口・股の形は変えない)。"""
    H, W = body.shape; m = margin * leg['hipw']
    rows = np.flatnonzero(body.any(1))
    if not len(rows): return rgba, body, deco, dict(最大のずらし率=0.)
    gh = float(rows.max() - rows.min())
    el = np.full(H, np.nan, np.float32); er = el.copy()
    for yy in rows:
        xs = np.flatnonzero(body[yy]); el[yy], er[yy] = xs[0], xs[-1]
    dL = np.zeros(H, np.float32); dR = np.zeros(H, np.float32); wL = np.zeros(H, np.float32); wR = np.zeros(H, np.float32)
    fade = max(2., HUG_FADE * gh)
    for side, (a, b), d, w, e, tgt in (('L', hug_rows(g, T)[0], dL, wL, el, leg['L'] - m), ('R', hug_rows(g, T)[1], dR, wR, er, leg['R'] + m)):
        for yy in rows:
            if not (np.isfinite(e[yy]) and np.isfinite(tgt[yy])): continue
            if yy < a - 1: continue
            k = 1. if yy <= b else max(0., 1 - (yy - b) / fade)
            if k <= 0: continue
            d[yy] = tgt[yy] - e[yy]; w[yy] = k
    sig = max(1., HUG_SMOOTH * gh)
    def smooth(d, w):
        num = cv2.GaussianBlur((d * (w > 0)).reshape(-1, 1), (1, 0), sigmaX=0, sigmaY=sig).ravel()
        den = cv2.GaussianBlur((w > 0).astype(np.float32).reshape(-1, 1), (1, 0), sigmaX=0, sigmaY=sig).ravel()
        return np.where(den > 1e-3, num / np.maximum(den, 1e-3), 0) * w
    dL, dR = smooth(dL, wL), smooth(dR, wR)
    X = np.arange(W, dtype=np.float32)[None, :].repeat(H, 0); mx = X.copy()
    worst = 0.
    for yy in rows:
        if dL[yy] == 0 and dR[yy] == 0: continue
        a0, b0 = el[yy], er[yy]; a1, b1 = a0 + dL[yy], b0 + dR[yy]
        if not (b1 - a1 > 2 and b0 - a0 > 2): continue
        worst = max(worst, abs(dL[yy]) / (b0 - a0), abs(dR[yy]) / (b0 - a0))
        x = X[yy]; mx[yy] = np.where(x < a1, x - dL[yy], np.where(x > b1, x - dR[yy], a0 + (x - a1) * (b0 - a0) / (b1 - a1)))
    my = np.arange(H, dtype=np.float32)[:, None].repeat(W, 1)
    prem = rgba.copy(); prem[..., :3] *= prem[..., 3:]
    p = cv2.remap(prem, mx, my, cv2.INTER_LINEAR, borderValue=0)
    al = p[..., 3:]; out = np.dstack([np.where(al > 1e-4, p[..., :3] / np.maximum(al, 1e-4), 0), al])
    rb = cv2.remap(body.astype(np.float32), mx, my, cv2.INTER_LINEAR) > .5
    rd = cv2.remap(deco.astype(np.float32), mx, my, cv2.INTER_LINEAR) > .5
    return out, rb, rd, dict(最大のずらし率=round(float(worst), 3), 形が合わない=bool(worst > HUG_WARN))


def measure_fit(g, leg, T, body, deco, margin=MARGIN):
    """採点(脚の画像の画素、許し TOL_PX は先に決めた値)。左右それぞれ、腰に沿う縁の行(side_rows)だけで測る。
    腰ずれ: 本体の外の縁と(脚の外側の縁 + MARGIN)の差の平均と最大。股ずれ: 股の下端と目標の差。
    突出: 本体が(脚 + MARGIN + 許し)より外に出た画素。shorts の膨らみ(帯より下)は数えない。
    肌の見え: 脚の外側の縁が本体より(許し以上)外に出た画素(衣装が細すぎて腰の肌がのぞく)。"""
    m = margin * leg['hipw']
    prot = skin = 0; dev = []
    for side, (a, b) in zip('LR', hug_rows(g, T)):
        for y in range(max(int(np.ceil(a)), leg['top']), min(int(b), leg['bottom']) + 1):
            xs = np.flatnonzero(body[y])
            if not len(xs) or not np.isfinite(leg['L'][y]): continue
            if side == 'L':
                e, t = xs[0], leg['L'][y] - m; dev.append(e - t)
                prot += int(max(0, t - TOL_PX - e)); skin += int(max(0, e - (t + TOL_PX)))
            else:
                e, t = xs[-1], leg['R'][y] + m; dev.append(e - t)
                prot += int(max(0, e - (t + TOL_PX))); skin += int(max(0, (t - TOL_PX) - e))
    dev = np.abs(np.array(dev, np.float32)) if dev else np.zeros(1, np.float32)
    cr = T['ty'] + T['s'] * float(g['lm']['crotchBottom'][1])
    # 股の横ずれ: 衣装の股の下端の真ん中(本体の一番下の行の中央) − 脚の股の横の位置。腰に沿わせた後の本体で測る
    rows_b = np.flatnonzero(body.any(1)); crx = None
    if len(rows_b):
        # 股の下端から少し上の数行(下端の 1 行はレース・フリルの凸凹で左右にぶれる)
        yb = int(min(rows_b.max(), round(cr))); cs = []
        for y in range(yb - int(.03 * leg['H']), yb - 1):
            xs = np.flatnonzero(body[y])
            near = xs[np.abs(xs - leg['crotch_x']) < .25 * leg['hipw']] if len(xs) else xs
            if len(near): cs.append((near.min() + near.max()) / 2 - leg['crotch_x'])
        if cs: crx = float(np.median(cs))
    return dict(股の横ずれpx=None if crx is None else round(crx, 2), 腰ずれ平均px=round(float(dev.mean()), 2), 腰ずれ最大px=round(float(dev.max()), 2),
                股ずれpx=round(float(cr - (leg['crotch'] + DELTA * leg['H'])), 2), 突出px=prot, 肌の見えpx=skin,
                飾りpx=int(deco.sum()))


def padded_leg(leg, pad):
    """脚の画像のまわりに pad 画素の余白をつけた脚(衣装が脚の外へ出ても切れないように)。"""
    sh = lambda a: np.concatenate([np.full(pad, np.nan, np.float32), a + pad, np.full(pad, np.nan, np.float32)])
    return dict(leg, rgba=np.pad(leg['rgba'], ((pad, pad), (pad, pad), (0, 0))), mask=np.pad(leg['mask'], pad),
                top=leg['top'] + pad, bottom=leg['bottom'] + pad, crotch=leg['crotch'] + pad, crotch_x=leg['crotch_x'] + pad, L=sh(leg['L']), R=sh(leg['R']), pad=pad)


def shift(T, pad):
    return dict(T, tx=T['tx'] + pad, ty=T['ty'] + pad)


def place(g, leg, T, do_hug=True):
    """衣装を置く(拡大・平行移動 → 腰に沿わせる)。leg は padded_leg のもの、T は余白なしの変換。"""
    pad = leg.get('pad', 0)
    rgba, body, deco = warp(g, shift(T, pad), leg['mask'].shape)
    info = dict(最大のずらし率=0., 形が合わない=False)
    if do_hug:
        rgba, body, deco, info = hug(g, leg, shift(T, pad), rgba, body, deco)
    return rgba, body, deco, info


def fit(g, leg):
    """衣装を脚に合わせる。返り値: (色と透明, 本体, 飾り, 変換, 数値)。leg は padded_leg のもの。
    腰に沿わせた方が腰ずれが大きくなる時は、沿わせない(拡大と移動だけ)。"""
    p = leg.get('pad', 0)
    lu = dict(leg, top=leg['top'] - p, bottom=leg['bottom'] - p, crotch=leg['crotch'] - p, crotch_x=leg['crotch_x'] - p,
              L=leg['L'][p:len(leg['L']) - p] - p, R=leg['R'][p:len(leg['R']) - p] - p) if p else leg
    T = solve(g, lu)
    iso = place(g, leg, T, do_hug=False); hg = place(g, leg, T, do_hug=True)
    mi = measure_fit(g, leg, shift(T, p), iso[1], iso[2]); mh = measure_fit(g, leg, shift(T, p), hg[1], hg[2])
    use_hug = mh['腰ずれ平均px'] <= mi['腰ずれ平均px'] and mh['突出px'] + mh['肌の見えpx'] <= mi['突出px'] + mi['肌の見えpx']
    r, mm = (hg, mh) if use_hug else (iso, mi)
    return r[0], r[1], r[2], T, dict(mm, 腰に沿わせた=bool(use_hug), **r[3]) if use_hug else dict(mm, 腰に沿わせた=False, 最大のずらし率=hg[3]['最大のずらし率'], 形が合わない=hg[3]['形が合わない'])


def verdict(mm):
    """採点の前に決めた基準(OK_DEV, OK_PX, HUG_WARN)で 合格 / 要確認 と理由。"""
    why = []
    if mm['腰ずれ平均px'] > OK_DEV: why.append(f"腰の縁が脚の縁から平均 {mm['腰ずれ平均px']}px ずれる")
    if mm['突出px'] > OK_PX: why.append(f"腰の縁が脚の外へ {mm['突出px']}px 出る")
    if mm['肌の見えpx'] > OK_PX: why.append(f"腰の肌が {mm['肌の見えpx']}px のぞく")
    if mm.get('股の横ずれpx') is not None and abs(mm['股の横ずれpx']) > OK_CROTCH_X: why.append(f"股の位置が脚の股から横に {mm['股の横ずれpx']}px ずれる(骨盤の傾きなど)")
    if mm.get('形が合わない'): why.append(f"腰に沿わせるのに本体の幅の {int(mm['最大のずらし率'] * 100)}% ずらす(衣装の形と脚の形が合わない)")
    return ('合格', '') if not why else ('要確認', '、'.join(why))


def compose(leg_rgba, garment_rgba):
    a = garment_rgba[..., 3:]; la = leg_rgba[..., 3:]
    oa = a + la * (1 - a)
    rgb = (garment_rgba[..., :3] * a + leg_rgba[..., :3] * la * (1 - a)) / np.maximum(oa, 1e-6)
    return np.dstack([rgb, oa])


# ---------------------------------------------------------------- キャラの脚へ(C2)
ORDER_IW = 10.2      # 描く順: 体(10)の上、肩掛け(10.5)・前のスカート(11)・体の手前(12)の下
HOLE_EDGE = .02     # 穴を数える時、原型の脚の縁からこの幅(腰の幅に対する割合)の内側だけを見る
GAP_NEAR = .25      # 股より下で脚の間のすき間とみなす区間: 中心が股の真下から腰の幅のこの割合以内
HOLE_BELOW = .1     # 穴を数える行: 衣装の上端から、衣装の下端のこの割合(脚の高さに対する)下まで
VIS_OK = 20          # 自動で使う条件: 止まった絵で、スカートなどの上の層に隠れずに見える衣装の画素がこれ以下(元の絵に無いものを足さない)


def _leg_to_char(leg_meta, fit_):
    """脚の原型の画像(leg.png の画素) → キャラの画素 の変換(拡大 k と平行移動)。
    legs.fit の式: X = ox + dx + s·aspect·u、Y = oy + s·v、u,v は脚の外枠(画像の不透明の枠)で 0〜1。
    腰より上は左右の脚で分けられないので、左右の dx の平均を使い、回転は使わない。"""
    im = leg_rgba(leg_meta)[..., 3] > .5
    rows = np.flatnonzero(im.any(1)); cols = np.flatnonzero(im.any(0))
    y0, y1, x0 = int(rows.min()), int(rows.max()), int(cols.min())
    k = fit_['s'] / float(y1 - y0)
    return dict(k=k, X0=fit_['ox'] + float(np.mean(fit_['dx'])) - k * x0, Y0=fit_['oy'] - k * y0)


def _body_edges(ba, bodyc):
    """行ごとの実際の体の左右の縁(衣装の本体の中心を含む、体のひと続きの範囲)。無い行は nan。"""
    H, W = ba.shape
    L = np.full(H, np.nan, np.float32); R = L.copy(); n = 0
    for y in np.flatnonzero(bodyc.any(1)):
        xs = np.flatnonzero(bodyc[y]); c = int((xs[0] + xs[-1]) / 2)
        if not ba[y, c]: continue
        row = ba[y]; l = c
        while l > 0 and row[l - 1]: l -= 1
        r = c
        while r < W - 1 and row[r + 1]: r += 1
        L[y], R[y] = l, r; n += 1
    return (L, R) if n else None


def _char_metrics(g, Tc, out, bodyc, ba, upper, legc, hipw_c, leg_h, allow=None):
    """キャラの上での検査。
    見える: 止まった絵で上の層(スカートなど)に隠れずに見える衣装。
    肌/突出: 衣装の本体の横の縁を沿わせる行で、体の縁との差(TOL_PX を許す)。
    穴: 原型の脚の形(縁から少し内側)の中で、衣装の上端から股の少し下までに、体も衣装も無い所。
        股より下で体の脚が左右とも見えている行は、2本の脚の間(元の絵どおりのすき間)を数えない。
        スカートが上がると、衣装と脚の間のすき間として見える(体の脚が現行のままで、スカートの中に腰が無い時など)。
        縁の細いずれ(原型と採用した脚の曲げの差)は数えない。
    allow: (左, 右) の行ごとの画素。衣装を横に広げた(widen)行は、広げた分だけ体の外へ出てよい(突出に数えない)。"""
    H, W = ba.shape
    ga = out[..., 3] > .5
    visible = ga & ~upper
    hr = hug_rows(g, Tc)
    ya = int(min(hr[0][0], hr[1][0])); yb = int(max(hr[0][1], hr[1][1]))
    skin = prot = 0
    for y in range(max(0, ya), min(H, yb + 1)):
        xs = np.flatnonzero(bodyc[y])
        if not len(xs): continue
        row = ba[y]; cxr = int((xs[0] + xs[-1]) / 2)
        if not row[cxr]: continue
        l = cxr
        while l > 0 and row[l - 1]: l -= 1
        r = cxr
        while r < W - 1 and row[r + 1]: r += 1
        skin += max(0, xs[0] - l - TOL_PX) + max(0, r - xs[-1] - TOL_PX)
        aL, aR = (float(allow[0][y]), float(allow[1][y])) if allow is not None else (0., 0.)
        prot += max(0, l - xs[0] - TOL_PX - aL) + max(0, xs[-1] - r - TOL_PX - aR)
    hole = 0; holem = np.zeros((H, W), bool)
    gy = np.flatnonzero(ga.any(1))
    if len(gy):
        er = max(2, int(round(HOLE_EDGE * hipw_c)))
        inner = cv2.erode(legc.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * er + 1, 2 * er + 1))).astype(bool)
        band = np.zeros((H, W), bool); band[gy.min():min(H, int(gy.max() + HOLE_BELOW * leg_h)) + 1] = True
        k_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * er + 1, 2 * er + 1))
        holem = inner & band & ~ba & ~ga
        # 股より下で、体の左右の脚が両方ある行は、その2本の内側の間(太ももの間のすき間)を数えない。
        # 脚の間が空いているのは元の絵どおりで、原型の脚の内側の線と、採用した脚の内側の線の差でしかない
        cx_ = Tc['tx'] + Tc['s'] * float(g['lm']['crotchBottom'][0]); cy_ = Tc['ty'] + Tc['s'] * float(g['lm']['crotchBottom'][1])
        cxi = int(round(cx_))
        bo = cv2.morphologyEx(ba.astype(np.uint8), cv2.MORPH_OPEN, k_).astype(bool)   # 脚の間の細い線・点は脚に数えない
        for y in range(max(0, int(np.ceil(cy_))), H):
            if not holem[y].any(): continue
            # 体の無い区間のうち、左右とも体(脚)に挟まれて、股の真下に一番近いもの = 2本の脚の間
            row = bo[y]; d = np.diff(np.r_[1, row.astype(np.int8), 1])
            st = np.flatnonzero(d == -1); en = np.flatnonzero(d == 1)          # 体の無い区間 [st, en)
            gaps = [(a, b) for a, b in zip(st, en) if a > 0 and b < W]
            if not gaps: continue
            a, b = min(gaps, key=lambda ab: abs((ab[0] + ab[1]) / 2 - cx_))
            if abs((a + b) / 2 - cx_) <= GAP_NEAR * hipw_c: holem[y, a:b] = False
        # 体の縁に沿った細いすき間(採用した脚と原型の曲げの差)は数えない: 縁の幅より太い所だけ
        k_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * er + 1, 2 * er + 1))
        holem = cv2.morphologyEx(holem.astype(np.uint8), cv2.MORPH_OPEN, k_).astype(bool)
        hole = int(holem.sum())
    return dict(見えるmask=visible, 穴mask=holem, 肌=int(skin), 突出=int(prot), 穴=hole)


# ---------------- はみ出し: 体が衣装の外に出る所を見つけて、衣装を横に広げる ----------------
# ドロワーズなど脚の筒がある衣装(has_leg_tubes)だけを見る。脚の筒がある衣装は、原型の脚より太い脚(おしり・太もも)に当てると、体の縁が衣装の外に出る。
# 腰の帯だけを見る肌/突出では見つからないので、衣装の上端から裾の外の角までの行を全部見る。
OVER_TOP = .06       # はみ出しを数え始める行: 衣装の上端から、上端〜股のこの割合だけ下(帯の上端の、上着とのつなぎ目は数えない)
OVER_REACH = .2      # 衣装の本体の左右の端からこの割合(衣装の幅に対する)より外の体は数えない(腕・手)
OVER_TOL = 2         # 衣装の縁から、この画素までの体は数えない(縁のちらつき)
PUFF = .02           # 広げる時、体の縁より外に出すゆとり(衣装の幅に対する割合)
HILL = .3            # 広げる量を縦につなぐ余弦の山の半幅(衣装の高さに対する割合)。山を削らず、布がふくらむ形でつなぐ
JUMP = .04           # 体の外側の縁を股の行から上下へたどる時、1 行でこれ(衣装の幅に対する割合)より跳んだら止める(胴・腕につながる所)
WIDEN_WARN = .12     # 片側の広げが衣装の幅のこの割合を超えたら、衣装の作り直し(ふくらみを増やした絵)を勧める


def _garment_frame(g, Tc, bodyc):
    P = lambda k: None if g['lm'].get(k) is None else (Tc['tx'] + Tc['s'] * float(g['lm'][k][0]), Tc['ty'] + Tc['s'] * float(g['lm'][k][1]))
    cx, cy = P('crotchBottom'); top = Tc['ty'] + Tc['s'] * float(g['lm']['waistCenter'][1])
    rows = np.flatnonzero(bodyc.any(1)); gx = np.flatnonzero(bodyc.any(0))
    hl, hr = P('hemLeftOuter'), P('hemRightOuter')
    yl = hl[1] if hl else float(rows.max()); yr = hr[1] if hr else float(rows.max())
    return dict(cx=cx, cy=cy, top=top, yl=yl, yr=yr, gx0=int(gx.min()), gx1=int(gx.max()), gw=float(gx.max() - gx.min()), gh=float(rows.max() - rows.min()))


def overflow(g, Tc, out, bodyc, ba):
    """体が衣装の外に出る画素(はみ出し)。衣装の上端(帯のつなぎ目を除く)から、その側の裾の外の角の行まで。
    股より上は、衣装の中心を通る体の区間。股より下は、衣装に重なる左右の脚の区間。腕など離れた区間と、遠い所は数えない。
    返り値: (印 0 無し/1 腰・おしり/2 太ももの外側/3 太ももの内側, dict(腰, 太もも外, 太もも内, 計))。"""
    H, W = ba.shape
    m = np.zeros((H, W), np.uint8)
    if not bodyc.any(): return m, dict(腰=0, 太もも外=0, 太もも内=0, 計=0)
    F = _garment_frame(g, Tc, bodyc); cx, cy = F['cx'], F['cy']
    ga = cv2.dilate((out[..., 3] > .5).astype(np.uint8), np.ones((2 * OVER_TOL + 1,) * 2, np.uint8)).astype(bool)
    lo, hi = F['gx0'] - OVER_REACH * F['gw'], F['gx1'] + OVER_REACH * F['gw']
    for y in range(max(0, int(np.ceil(F['top'] + OVER_TOP * (cy - F['top'])))), min(H - 1, int(max(F['yl'], F['yr']))) + 1):
        d = np.diff(np.r_[0, ba[y].astype(np.int8), 0]); st = np.flatnonzero(d == 1); en = np.flatnonzero(d == -1)
        cov = ga[y]
        for a, b in zip(st, en):
            if b <= lo or a >= hi: continue
            if y < cy:
                if not (a <= cx < b or (cov[a:b].any() and b - a > 4)): continue
            elif not cov[a:b].any(): continue
            mid = (a + b) / 2
            for x in range(max(a, int(np.ceil(lo))), min(b, int(hi) + 1)):
                if cov[x]: continue
                left = x < cx if y < cy else mid < cx
                if (left and y > F['yl']) or ((not left) and y > F['yr']): continue
                m[y, x] = 1 if y < cy else (2 if (x < mid) == left else 3)
    keep = cv2.morphologyEx((m > 0).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    m[~keep] = 0
    c = dict(腰=int((m == 1).sum()), 太もも外=int((m == 2).sum()), 太もも内=int((m == 3).sum()))
    c['計'] = c['腰'] + c['太もも外'] + c['太もも内']
    return m, c


def widen(g, Tc, out, bodyc, decoc, ba, band=BAND):
    """体の縁が衣装の外に出ている行だけ、衣装の左右の縁を(体の縁 + PUFF)まで外へ広げる(縮めはしない)。縦は動かさない。
    腰の帯は腰に当てたまま(上端で 0、帯の下端で全部。なめらかに)。広げる量は余弦の山の包みで縦につなぐ。
    体の縁は股の行から上下へたどり、胴・腕へ跳ぶ所で止める。裾より下(フリル)は裾と同じだけ動く。
    行の中は、左の縁と右の縁の間を一次式で伸ばす(hug と同じ)。"""
    H, W = ba.shape
    if not bodyc.any(): return out, bodyc, decoc, dict(最大の広げ率=0., 作り直しを勧める=False, _allow=None)
    F = _garment_frame(g, Tc, bodyc); cx, cy, top = F['cx'], F['cy'], F['top']
    el = np.full(H, np.nan, np.float32); er = el.copy()
    for y in np.flatnonzero(bodyc.any(1)):
        xs = np.flatnonzero(bodyc[y]); el[y], er[y] = xs[0], xs[-1]
    lo, hi = F['gx0'] - OVER_REACH * F['gw'], F['gx1'] + OVER_REACH * F['gw']
    y_top, y_bot = max(0, int(np.ceil(top))), min(H - 1, int(max(F['yl'], F['yr'])))
    BL = np.full(H, np.nan, np.float32); BR = BL.copy()
    for y in range(y_top, y_bot + 1):
        if not np.isfinite(el[y]): continue
        d = np.diff(np.r_[0, ba[y].astype(np.int8), 0]); st = np.flatnonzero(d == 1); en = np.flatnonzero(d == -1) - 1
        rs = [(a, b) for a, b in zip(st, en) if b >= lo and a <= hi and bodyc[y, a:b + 1].any()]
        if rs: BL[y] = min(a for a, b in rs); BR[y] = max(b for a, b in rs)
    jump = JUMP * F['gw']; c0 = int(round(cy))
    for E in (BL, BR):
        ok = np.zeros(H, bool)
        for rng in (range(c0, y_top - 1, -1), range(c0, y_bot + 1)):
            prev = None
            for y in rng:
                if y < 0 or y >= H or not np.isfinite(E[y]): break
                if prev is not None and abs(E[y] - prev) > jump: break
                ok[y] = True; prev = E[y]
        E[~ok] = np.nan
    pad = PUFF * F['gw']
    dL = np.zeros(H, np.float32); dR = np.zeros(H, np.float32)
    for y in range(y_top, y_bot + 1):
        if not np.isfinite(el[y]): continue
        if y <= F['yl'] and np.isfinite(BL[y]) and BL[y] < el[y] - OVER_TOL: dL[y] = (BL[y] - pad) - el[y]
        if y <= F['yr'] and np.isfinite(BR[y]) and BR[y] > er[y] + OVER_TOL: dR[y] = (BR[y] + pad) - er[y]
    if not (dL.any() or dR.any()): return out, bodyc, decoc, dict(最大の広げ率=0., 作り直しを勧める=False, _allow=None)
    R = max(2., HILL * F['gh']); yy_ = np.arange(H, dtype=np.float32)
    def hill(d):
        a = np.abs(d); m = np.zeros(H, np.float32)
        for y in np.flatnonzero(a > 0):
            t = np.clip(np.abs(yy_ - y) / R, 0, 1); m = np.maximum(m, a[y] * .5 * (1 + np.cos(np.pi * t)))
        return m
    bend = top + band * (cy - top)
    wt = np.clip((yy_ - top) / max(1., bend - top), 0, 1); wt = wt * wt * (3 - 2 * wt)
    dL, dR = -hill(dL) * wt, hill(dR) * wt
    for d, yh in ((dL, F['yl']), (dR, F['yr'])):
        yh = int(min(H - 1, max(0, yh))); d[yh + 1:] = d[yh]
    X = np.arange(W, dtype=np.float32)[None, :].repeat(H, 0); mx = X.copy()
    worst = 0.
    for y in np.flatnonzero((out[..., 3] > .01).any(1)):
        if dL[y] == 0 and dR[y] == 0: continue
        if np.isfinite(el[y]): a0, b0 = float(el[y]), float(er[y])
        else:
            xs = np.flatnonzero(out[y, :, 3] > .5)
            if len(xs) < 3: continue
            a0, b0 = float(xs[0]), float(xs[-1])
        a1, b1 = a0 + dL[y], b0 + dR[y]
        if not (b1 - a1 > 2 and b0 - a0 > 2): continue
        if np.isfinite(el[y]): worst = max(worst, max(-dL[y], dR[y]) / max(1., F['gw']))
        x = X[y]; mx[y] = np.where(x < a1, x - dL[y], np.where(x > b1, x - dR[y], a0 + (x - a1) * (b0 - a0) / (b1 - a1)))
    my = np.arange(H, dtype=np.float32)[:, None].repeat(W, 1)
    prem = out.copy(); prem[..., :3] *= prem[..., 3:]
    p = cv2.remap(prem, mx, my, cv2.INTER_LINEAR, borderValue=0)
    al = p[..., 3:]; o2 = np.dstack([np.where(al > 1e-4, p[..., :3] / np.maximum(al, 1e-4), 0), al]).astype(np.float32)
    rb = cv2.remap(bodyc.astype(np.float32), mx, my, cv2.INTER_LINEAR) > .5
    rd = cv2.remap(decoc.astype(np.float32), mx, my, cv2.INTER_LINEAR) > .5
    return o2, rb, rd, dict(最大の広げ率=round(float(worst), 3), 作り直しを勧める=bool(worst > WIDEN_WARN), _allow=(np.ceil(-dL) + 1, np.ceil(dR) + 1))


SHORTEN_STEPS = (.9, .8, .7, .6, .5, .4)   # 裾を縮める率(股から裾までの長さに掛ける)。ゆるい順に試す。.4 より短いと別の衣装になる
TUBE_MIN = .15       # 股から裾までが衣装の高さのこの割合より長い時、脚の筒がある衣装とみなす


def has_leg_tubes(g):
    lm = g['lm']; cr = float(lm['crotchBottom'][1])
    hem = [float(lm[k][1]) for k in ('hemLeftOuter', 'hemLeftInner', 'hemRightInner', 'hemRightOuter') if lm.get(k) is not None]
    return bool(hem) and (max(hem) - cr) > TUBE_MIN * g['body'].shape[0]


def shorten(g, f):
    """股(crotchBottom)より下の行を、股へ向けて縦に f 倍へ縮めた衣装。股より上は同じ。印(landmarks)の裾も動かす。"""
    H, W = g['body'].shape
    cr = float(g['lm']['crotchBottom'][1])
    ys = np.arange(H, dtype=np.float32)
    src_y = np.where(ys <= cr, ys, cr + (ys - cr) / f).astype(np.float32)
    mx = np.tile(np.arange(W, dtype=np.float32), (H, 1)); my = np.tile(src_y[:, None], (1, W))
    prem = g['rgba'].copy(); prem[..., :3] *= prem[..., 3:]
    p = cv2.remap(prem, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    a = p[..., 3:]; rgba = np.dstack([np.where(a > 1e-4, p[..., :3] / np.maximum(a, 1e-4), 0), a]).astype(np.float32)
    rm = lambda m: cv2.remap(m.astype(np.float32), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0) > .5
    lm = {}
    for k, v in g['lm'].items():
        if v is None or float(v[1]) <= cr: lm[k] = v
        else: lm[k] = np.array([v[0], cr + (float(v[1]) - cr) * f], np.float32)
    return dict(g, rgba=rgba, body=rm(g['body']), deco=rm(g['deco']), lm=lm)


def run_char(body, upper_layers, leg_report, cfg, root=None):
    """キャラの脚に衣装を置く。返り値: (層 dict(innerwear=RGBA) か {}, 報告)。
    body: 脚を作った後の体の層。upper_layers: 衣装より手前の層(スカート・体の手前など)の一覧。
    leg_report: legs.run の報告(採用した脚・合わせた原型の変換)。cfg: spec の innerWear。
    脚の形: 採用した原型 → 推薦 → 合わせられた原型で縁のずれが一番小さいもの。どれを使ったかを報告に書く(採用と推薦を取り違えない)。"""
    mode = cfg.get('mode', 'off'); gid = cfg.get('id')
    H, W = body.shape[:2]
    gms, bad = registry.load_all('innerwear', root)
    if gid: gms = [m for m in gms if m['id'] == gid or m['id'] == f'iw_{gid}_v1']
    if not gms: return {}, dict(モード=mode, 判定='対象外', 理由=f'衣装の原型が無い({gid or "全部"})', 外した原型=bad)
    v = leg_report.get('結果', {}); sc = leg_report.get('採点', {})
    fits = {i: r['fit'] for i, r in sc.items() if isinstance(r, dict) and r.get('fit') and 'why' not in r}
    src = None
    for key in ('採用', '推薦'):
        i = v.get(key)
        if i in fits: src = (i, key); break
    if src is None and fits:
        i = min(fits, key=lambda j: fits[j].get('rms', 1e9)); src = (i, '縁のずれが一番小さい原型')
    if src is None: return {}, dict(モード=mode, 判定='対象外', 理由='衣装の位置の元になる脚の原型が無い(見えている脚に合う原型が無い)')
    lms = {m['id']: m for m in registry.load_all('leg', root)[0]}
    if src[0] not in lms or not (lms[src[0]].get('mask') or lms[src[0]].get('contour')):
        return {}, dict(モード=mode, 判定='対象外', 理由=f'原型 {src[0]} に脚の絵も輪郭も無い')
    lm = lms[src[0]]; C = _leg_to_char(lm, fits[src[0]])
    legmask = (leg_rgba(lm)[..., 3] > .5).astype(np.float32)
    leg = padded_leg(leg_space(lm), 120)
    adopted_legs = v.get('採用', 'current')
    ba = body[..., 3] > .5
    upper = np.zeros((H, W), bool)
    for u in upper_layers: upper |= u[..., 3] > .5
    def place(g):
        rgba, gb, gd, T, mm = fit(g, leg)
        # 余白つきの脚の画像 → キャラ
        p = leg['pad']; M = np.array([[C['k'], 0, C['X0'] - C['k'] * p], [0, C['k'], C['Y0'] - C['k'] * p]], np.float32)
        prem = rgba.copy(); prem[..., :3] *= prem[..., 3:]
        q = cv2.warpAffine(prem, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
        al = q[..., 3:]; out = np.dstack([np.where(al > 1e-4, q[..., :3] / np.maximum(al, 1e-4), 0), al]).astype(np.float32)
        bodyc = cv2.warpAffine(gb.astype(np.float32), M, (W, H)) > .5
        decoc = cv2.warpAffine(gd.astype(np.float32), M, (W, H)) > .5
        Tc = dict(s=C['k'] * T['s'], tx=C['X0'] + C['k'] * T['tx'], ty=C['Y0'] + C['k'] * T['ty'])
        hipw_c = C['k'] * leg['hipw']
        legc = cv2.warpAffine(legmask, np.array([[C['k'], 0, C['X0']], [0, C['k'], C['Y0']]], np.float32), (W, H)) > .5
        m0 = _char_metrics(g, Tc, out, bodyc, ba, upper, legc, hipw_c, C['k'] * leg['H'])
        # 採用した脚は、原型を見えている脚に合わせて少し曲げてある。原型に合わせた衣装の横の縁を、実際の体の縁へ行ごとに沿わせ直す
        # (原型への合わせと同じ hug。縦は動かさない)。はみ出し・肌の見えが減る時だけ使う
        edges = _body_edges(ba, bodyc)
        sw = 0.; hugged_c = False
        if edges is not None:
            o2, b2, d2, h2 = hug(g, dict(L=edges[0], R=edges[1], hipw=hipw_c), Tc, out, bodyc, decoc)
            m2 = _char_metrics(g, Tc, o2, b2, ba, upper, legc, hipw_c, C['k'] * leg['H'])
            if not h2.get('形が合わない') and m2['肌'] + m2['突出'] + m2['穴'] < m0['肌'] + m0['突出'] + m0['穴']:
                out, bodyc, decoc, m0 = o2, b2, d2, m2; sw = h2['最大のずらし率']; hugged_c = True
        # 体(おしり・太もも)が衣装の外に出ていたら、腰の帯は腰に当てたまま、衣装を横に広げて覆う。
        # はみ出しが減り、肌/突出/穴が OK_PX より増えない時だけ使う
        # brief(脚の筒が無い衣装)は、裾の外の角の横に脚の肌が出るのが元の形なので数えない(腰の横は肌/突出で見る)
        ov0 = overflow(g, Tc, out, bodyc, ba)[1] if has_leg_tubes(g) else dict(腰=0, 太もも外=0, 太もも内=0, 計=0)
        ov = ov0; wd = dict(最大の広げ率=0., 作り直しを勧める=False, 広げた=False)
        if cfg.get('widen', True) and ov0['計'] > OK_PX:
            o3, b3, d3, w3 = widen(g, Tc, out, bodyc, decoc, ba)
            _, ov3 = overflow(g, Tc, o3, b3, ba)
            m3 = _char_metrics(g, Tc, o3, b3, ba, upper, legc, hipw_c, C['k'] * leg['H'], allow=w3.pop('_allow'))
            if ov3['計'] < ov0['計'] and m3['肌'] + m3['突出'] + m3['穴'] <= m0['肌'] + m0['突出'] + m0['穴'] + OK_PX:
                out, bodyc, decoc, m0, ov = o3, b3, d3, m3, ov3; wd = dict(w3, 広げた=True)
            else: w3.pop('_allow', None)
        m0 = dict(m0, はみ出し=ov, はみ出し_広げる前=ov0, 広げ=wd)
        return out, bodyc, T, mm, m0, sw, hugged_c

    results = []; layers = {}
    for gm in gms:
        g0 = load_garment(gm)
        out, bodyc, T, mm, m0, sw, hugged_c = place(g0)
        # 脚の筒がある衣装(ドロワーズなど)で、裾が止まった絵でスカートの下に見える時は、股から下を縦に縮めて裾を中へ入れる。
        # 縮める率は見えなくなる一番ゆるい率(フリルの形は縮めて残す)。股より上(腰に沿う所)は変えない。
        shrink = 1.; tries = []
        if cfg.get('hemShorten', True) and int(m0['見えるmask'].sum()) > VIS_OK and has_leg_tubes(g0):
            for f in SHORTEN_STEPS:
                r_ = place(shorten(g0, f))
                tries.append(dict(率=f, 見える画素=int(r_[4]['見えるmask'].sum()), 肌=r_[4]['肌'], 突出=r_[4]['突出'], 穴=r_[4]['穴'], はみ出し=r_[4]['はみ出し']['計']))
                if int(r_[4]['見えるmask'].sum()) <= VIS_OK and r_[4]['肌'] + r_[4]['突出'] + r_[4]['穴'] + r_[4]['はみ出し']['計'] <= m0['肌'] + m0['突出'] + m0['穴'] + m0['はみ出し']['計'] + OK_PX:
                    out, bodyc, T, mm, m0, sw, hugged_c = r_; shrink = f; break
        g = g0
        visible = m0['見えるmask']; skin, prot, hole = m0['肌'], m0['突出'], m0['穴']
        ok_char = int(visible.sum()) <= VIS_OK
        vd, why = verdict(mm)
        res = dict(衣装=gm['id'], 型=g['type'], 脚の形=dict(原型=src[0], 選び方=src[1], 体の脚=adopted_legs),
                   原型への合わせ=dict(mm, 判定=vd, 理由=why),
                   キャラ=dict(拡大=round(C['k'] * T['s'], 4), 本体px=int(bodyc.sum()), 見える画素=int(visible.sum()), 穴px=hole,
                              体の縁に沿わせ直した=hugged_c, 沿わせのずらし率=sw, 裾を縮めた率=round(shrink, 3), 裾を縮めた試し=tries,
                              体の腰の肌がのぞくpx=int(skin), 体の外へ出るpx=int(prot),
                              はみ出しpx=m0['はみ出し'], 広げる前のはみ出しpx=m0['はみ出し_広げる前'], 横に広げた=m0['広げ']['広げた'],
                              最大の広げ率=m0['広げ']['最大の広げ率'], 作り直しを勧める=m0['広げ']['作り直しを勧める']))
        reasons = []
        if vd != '合格': reasons.append('原型への合わせ: ' + why)
        if not ok_char: reasons.append(f"止まった絵でスカートの外に {int(visible.sum())}px 見える(元の絵に無い)")
        if hole > OK_PX: reasons.append(f'衣装と脚の間に体の無い所が {hole}px ある(スカートが上がると見える。' + ('体の脚が現行のままで、スカートの中に腰が無い' if adopted_legs == 'current' else '脚の原型と体がずれている') + ')')
        if skin > OK_PX: reasons.append(f'体の腰の肌が衣装の横から {skin}px のぞく(脚の形が原型と違う)')
        if prot > OK_PX: reasons.append(f'衣装が体の外へ {prot}px 出る')
        ov = m0['はみ出し']
        if ov['計'] > OK_PX: reasons.append(f"体が衣装の外にはみ出す {ov['計']}px(腰 {ov['腰']}、太ももの外 {ov['太もも外']}、内 {ov['太もも内']})")
        if m0['広げ']['作り直しを勧める']: reasons.append(f"衣装を片側で幅の {m0['広げ']['最大の広げ率']:.0%} 広げた(ふくらみを増やした絵を勧める)")
        res['判定'] = '合格' if not reasons else '要確認'; res['理由'] = '、'.join(reasons)
        results.append(res); layers[gm['id']] = out
    rep = dict(モード=mode, 指定=gid, 結果=results)
    if mode == 'auto':
        if not gid:
            rep['採用'] = None; rep['推奨'] = sorted([r for r in results if r['判定'] == '合格'], key=lambda r: r['原型への合わせ']['腰ずれ平均px'])
            rep['推奨'] = [r['衣装'] for r in rep['推奨']]; rep['理由'] = '衣装の指定が無いので、合う順の提案だけ(採用はしない)'
            return {}, rep
        r = results[0]
        if r['判定'] == '合格':
            rep['採用'] = r['衣装']; return {'innerwear': layers[r['衣装']]}, rep
        rep['採用'] = None; rep['理由'] = '合わないので今まで通り(衣装の層を足さない): ' + r['理由']
        return {}, rep
    rep['採用'] = None
    return {f'innerwear_{k}': v for k, v in layers.items()}, rep


# ---------------- C3: 色の変更(生地の色ひとつ) ----------------
# Unity のシェーダー LD/InnerWear と同じ式(ld/unity/Shaders/LDInnerWear.shader)。ここは色見本と試験用。
# 明るさ L = 0.299R + 0.587G + 0.114B。陰影 s = L / 生地の明るさ(生地の画素の 75% 点)。
# 線: L が 生地の明るさ×LINE_HI より暗い所は元の絵を残し、×LINE_LO より暗ければ全部元の絵(間はなめらかに混ぜる)。
# 影の割合 r = (1 − s) / 影の深さ(生地 0、一番濃い影(5% 点)1、光る所は負)。
# 新しい明るさ = 基準 − r × 影の幅。影の幅 = max(色の明るさ × 影の深さ, MIN_SHADE)。基準 = max(色の明るさ, 影の幅 + FLOOR)。
#   白など明るい色では 影の幅 = 色の明るさ × 影の深さ なので、元の陰影の比がそのまま残る(白なら元の絵と同じ明るさ)。
#   黒など暗い色では、影の幅が MIN_SHADE より狭くならず、基準を影の幅ぶん持ち上げる(黒は濃い灰になる)ので、シワが消えない。
# 色相と彩度は指定の色。透明度は元の絵のまま。
LINE_LO, LINE_HI = .25, .5
MIN_SHADE = .12      # 暗い色でも残す影の幅(明るさ)
FLOOR = .02          # 一番濃い影の明るさの下限
SHADE_PCT = 5          # 影の深さ: 線を除いた生地の陰影 s の、この % 点


def color_params(rgba, mask=None):
    """衣装の絵から、色を変える時の数値(Unity へ渡す)。mask: 生地の範囲(無ければ不透明の所全部)。"""
    a = rgba[..., 3] > .5 if mask is None else (mask & (rgba[..., 3] > .5))
    L = rgba[..., :3].astype(np.float32) @ np.array([.299, .587, .114], np.float32)
    base = float(np.percentile(L[a], 75)) if a.any() else 1.
    s = L[a] / max(base, 1e-3)
    s = s[s > LINE_HI]
    depth = float(np.clip(1 - np.percentile(s, SHADE_PCT), .05, .8)) if len(s) else .3
    med = np.median(rgba[..., :3][a & (L > LINE_HI * base)], 0) if a.any() else np.ones(3)
    return dict(生地の明るさ=round(base, 4), 線の暗さ_下=LINE_LO, 線の暗さ_上=LINE_HI, 影の深さ=round(depth, 4),
                影の最小の幅=MIN_SHADE, 影の下限=FLOOR, 元の色='#%02X%02X%02X' % tuple(int(round(float(c) * 255)) for c in med))


def hex_rgb(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def _rgb2hsl(c):
    mx, mn = float(c.max()), float(c.min()); l = (mx + mn) / 2
    if mx - mn < 1e-6: return 0., 0., l
    d = mx - mn; s = d / (2 - mx - mn) if l > .5 else d / (mx + mn)
    r, g, b = c
    h = ((g - b) / d + (6 if g < b else 0)) if mx == r else ((b - r) / d + 2 if mx == g else (r - g) / d + 4)
    return h / 6, s, l


def _hsl2rgb(h, s, l):
    """h,s はひとつの値、l は配列。"""
    q = np.where(l < .5, l * (1 + s), l + s - l * s); p = 2 * l - q
    def ch(t):
        t = t % 1.
        return np.where(t < 1 / 6, p + (q - p) * 6 * t, np.where(t < .5, q, np.where(t < 2 / 3, p + (q - p) * (2 / 3 - t) * 6, p)))
    return np.stack([ch(h + 1 / 3), ch(h), ch(h - 1 / 3)], -1)


def recolor(rgba, params, color):
    """生地の色を color('#RRGGBB')に変えた絵。線・陰影・透明度を残す。color=None は元の絵のまま。"""
    if not color: return rgba.copy()
    rgb = rgba[..., :3].astype(np.float32)
    L = rgb @ np.array([.299, .587, .114], np.float32)
    base = params['生地の明るさ']; s = L / max(base, 1e-3)
    h, sat, lt = _rgb2hsl(hex_rgb(color))
    d = max(params['影の深さ'], 1e-3); amp = max(lt * d, params['影の最小の幅']); b0 = max(lt, amp + params['影の下限'])
    lo = np.clip(b0 - (1 - s) / d * amp, 0, 1)
    new = _hsl2rgb(h, sat, lo)
    w = np.clip((params['線の暗さ_上'] - s) / (params['線の暗さ_上'] - params['線の暗さ_下']), 0, 1)[..., None]
    out = rgba.astype(np.float32).copy(); out[..., :3] = new * (1 - w) + rgb * w
    return out


def unity_color_info(garment_id, color=None, root=None):
    """Unity の LDInnerWear に渡す数値(out/unity/Layout/innerwear_color.json)。キーは C# の JsonUtility で読める英字。
    color: spec の innerWear.color。書いてあれば Unity で最初からその色にする(書いていなければ元の絵の色のまま)。"""
    gm = {m['id']: m for m in registry.load_all('innerwear', root)[0]}[garment_id]
    g = load_garment(gm); p = color_params(g['rgba'], g['body'] | g['deco'])
    return dict(id=garment_id, baseLum=p['生地の明るさ'], lineLo=p['線の暗さ_下'], lineHi=p['線の暗さ_上'], depth=p['影の深さ'],
                minShade=p['影の最小の幅'], floor=p['影の下限'], originalColor=p['元の色'], color=(color or ''))
