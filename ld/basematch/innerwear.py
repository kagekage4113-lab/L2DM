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


def leg_space(meta):
    """脚の原型の画像と、行ごとの外側の縁、股の行、腰の幅。股は legs.contour_from_mask と同じ測り方。"""
    from . import legs
    im = np.asarray(Image.open(registry.path(meta, 'mask')).convert('RGBA')).astype(np.float32) / 255
    m = im[..., 3] > .5
    rows = np.flatnonzero(m.any(1)); y0, y1 = int(rows.min()), int(rows.max())
    C = legs.contour_from_mask(meta)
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
