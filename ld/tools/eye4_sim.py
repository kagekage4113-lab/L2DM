# -*- coding: utf-8 -*-
"""目の描画の推定(Duet_Eye4 用)。LDFace.cs の WriteEyeCurve と LDFaceLayer.shader(白目・黒目・上まつ毛・下まつ毛・二重)を
Python で同じ式で計算し、書き出したデータ(out/unity の Parts・Layout・ld_face.json)から目を描く。
Unity で撮った絵ではない(Unity での見た目は、Unity で確かめること)。

    python tools/eye4_sim.py <キャラのフォルダ> <出力.png>
"""
import os, sys, json
import numpy as np, cv2
from PIL import Image

DEF = dict(thin=.45, trim=(5., 11.), lowerRaiseRate=.35, smileLift=.15, follow=.5)
# 姿勢: (名前, まぶた lid, 視線) 視線は 'min'/'max'(黒目が動ける端)か px
POSES = [('正面', 0., 0), ('視線 画面左', 0., 'min'), ('視線 画面右', 0., 'max'),
         ('25%', .25, 0), ('50%', .5, 0), ('75%', .75, 0), ('全閉', 1., 0)]


def load(cdir):
    U = os.path.join(cdir, 'out', 'unity')
    face = json.load(open(os.path.join(U, 'Layout', 'ld_face.json'), encoding='utf-8'))
    lay = json.load(open(os.path.join(U, 'Layout', 'rough_layout.json'), encoding='utf-8'))
    pos = {i['name']: (i['x'], i['y']) for i in lay['items']}
    def img(n):
        p = os.path.join(U, 'Parts', n + '.png')
        return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255 if os.path.exists(p) else None
    return face, lay, pos, img


def curve(e, lid, smile=0., raise_=0., d=DEF):
    w = e['w']; up = np.asarray(e['up'], np.float32); lo_ = np.asarray(e['lo'], np.float32); xa, xb = e['xa'], e['xb']
    Lo = lambda x: lo_[x] - raise_ * d['lowerRaiseRate'] * (lo_[x] - up[x])
    loA, loB = Lo(xa), Lo(xb)
    measured = e.get('closed') is not None and len(e['closed']) == w
    arcH = max(1, xb - xa) * d['smileLift']
    if measured: loA, loB = e['closed'][xa], e['closed'][xb]
    out = np.zeros((w, 4), np.float32)
    for x in range(w):
        up0, lo0, lo = up[x], lo_[x], Lo(x)
        k = np.clip((x - xa) / max(1, xb - xa), 0, 1); chord = loA + (loB - loA) * k
        arc = chord - arcH * 4 * k * (1 - k)
        closed = (e['closed'][x] if measured else chord) * (1 - smile) + arc * smile
        u = up0 + lid * (closed - up0); L = max(0., lid)
        lo = lo + L * smile * (closed - lo)
        lo = lo + (u - lo) * L ** 3
        lo = max(lo, u)
        out[x] = (u, lo, up0, lo0)
    return out


def _sat(v): return np.clip(v, 0, 1)


def _sample(img, sx, sy):
    H, W = img.shape[:2]
    s = cv2.remap(img, sx.astype(np.float32) - .0, sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return s


def layer(img, mode, cv, T, e, gaze=0., smile=0., white=None, d=DEF, ink=True):
    """1つの層を、シェーダーと同じ式でずらして切り抜く。戻り値: RGBA(ストレート)"""
    H, W = img.shape[:2]
    py, px = np.mgrid[0:H, 0:W].astype(np.float32); py += .5; px += .5     # 画素の中心
    col = np.clip(px - .5, 0, W - 1).astype(int)
    u, lo, up0, lo0 = [cv[col, i] for i in range(4)]
    sx, sy = px.copy(), py.copy(); a = np.ones((H, W), np.float32)
    z, wq = e['xa'] / max(1, W), e['xb'] / max(1, W)
    if mode in (0, 1):
        a = _sat(py - u + .5) * _sat(lo - py + .5) * _sat(lo - u)
        if mode == 1:
            ix, iy = e['irisX'], e['irisY']
            sx = ix + (px - gaze - ix); sy = iy + (py - iy)
            if white is not None: a = a * white[..., 3]
    elif mode == 2:
        th = 1 - d['thin'] * T
        sy = up0 + (py - u) / th
        for xc, sgn in ((z * W, -1.), (wq * W, 1.)):      # 目頭・目尻の外(跳ね)を回して一緒に動かす
            xi = xc - sgn * 5.
            cc = cv[int(np.clip(xc, 0, W - 1))]; ci = cv[int(np.clip(xi, 0, W - 1))]
            s0 = (cc[2] - ci[2]) / (xc - xi); s1 = (cc[0] - ci[0]) / (xc - xi)
            dth = np.clip(np.arctan(s1) - np.arctan(s0), -1.047, 1.047)
            dx, dy = px - xc, py - cc[0]
            cs, sn = np.cos(-dth), np.sin(-dth)
            rsx = xc + cs * dx - sn * dy; rsy = cc[2] + (sn * dx + cs * dy) / th
            t = _sat((sgn * (px - xc) + 6.) / 6.)
            sx = sx + (rsx - sx) * t; sy = sy + (rsy - sy) * t
        closing = (lambda q: q * q * (3 - 2 * q))(_sat((T - .7) / .3)) * (1 - smile)
        a = 1 - closing * _sat(((u - py) - d['trim'][0]) / (d['trim'][1] - d['trim'][0]))
    elif mode == 3:
        sy = py - (lo - lo0); a = np.full((H, W), 1 - smile * T, np.float32)
    elif mode == 4:
        sy = py - d['follow'] * (u - up0); a = np.full((H, W), 1 - T, np.float32)
    shut = (lambda q: q * q * (3 - 2 * q))(_sat((T - .82) / (.99 - .82)))
    if mode == 3: a = a * (1 - shut)
    s = _sample(img, sx - .5, sy - .5)
    s[..., 3] *= np.clip(a, 0, 1)
    if mode == 2 and shut > 0 and wq > z and ink:      # 閉じ際だけ、まつ毛の中央の色でカーブをなぞる
        span = (wq - z) * W; mid = .5 * (z + wq) * W; t = (px - mid) / span
        cc = cv[int(np.floor(mid))]
        ink = img[int(np.clip(cc[2] - 1.5, 0, H - 1)), int(np.floor(mid))]
        color = ink[:3] if ink[3] > .3 else np.float32([.21, .13, .10])
        cap = _sat(span * (.5 - np.abs(t)) + .5)
        radius = np.maximum(.6, span * .083 * (1 - d['thin'])) * np.sqrt(_sat(1 - 4 * t * t))
        inkA = cap * _sat(radius + .5 - np.abs(py - u + .6))
        s[..., :3] = s[..., :3] * (1 - shut) + color * shut
        s[..., 3] = s[..., 3] * (1 - shut) + inkA * shut
    return s


def draw_eye(face, pos, img, e, lid, gaze, base=None):
    """1つの目を描く。戻り値: (RGB, 白目の見える量, 黒目の見える量, 白目の帯)"""
    x0, y0, w, h = int(e['x']), int(e['y']), e['w'], e['h']
    canvas = np.ones((h, w, 3), np.float32) if base is None else base.copy()
    cv = curve(e, lid)
    n = e['name']
    wh = img(f'eye_white_{n}')
    g = 0.
    if gaze == 'min': g = e.get('gazeMinX', 0)
    elif gaze == 'max': g = e.get('gazeMaxX', 0)
    else: g = float(gaze)
    vis = {}
    for k, mode in (('white', 0), ('iris', 1), ('lower', 3), ('crease', 4), ('lash', 2)):
        if k not in e['layers']: continue
        im = img(f'eye_{k}_{n}')
        if im is None: continue
        L = layer(im, mode, cv, max(0., lid), e, gaze=g, white=wh)
        vis[k] = L[..., 3]
        canvas = canvas * (1 - L[..., 3:]) + L[..., :3] * L[..., 3:]
    return canvas, vis


def face_base(cdir, pos, img, e, ref=None):
    """目のまわりの下地。顔の土台の層があればそれ、無ければ白"""
    fb = img('face_base'); x0, y0, w, h = int(e['x']), int(e['y']), e['w'], e['h']
    out = np.ones((h, w, 3), np.float32)
    if fb is not None and 'face_base' in pos:
        fx, fy = pos['face_base']
        sub = np.zeros((h, w, 4), np.float32)
        ya, xa = y0 - fy, x0 - fx
        Y0, X0 = max(0, ya), max(0, xa); Y1, X1 = min(fb.shape[0], ya + h), min(fb.shape[1], xa + w)
        if Y1 > Y0 and X1 > X0: sub[Y0 - ya:Y1 - ya, X0 - xa:X1 - xa] = fb[Y0:Y1, X0:X1]
        out = out * (1 - sub[..., 3:]) + sub[..., :3] * sub[..., 3:]
    return out


def sheet(cdir, poses=POSES, scale=4, ref_rgb=None):
    """姿勢ごとに両目を並べた絵(RGB, 0〜1)"""
    face, lay, pos, img = load(cdir)
    rows = []
    for name, lid, gz in poses:
        tiles = []
        for e in face['eyes']:
            base = face_base(cdir, pos, img, e)
            c, _ = draw_eye(face, pos, img, e, lid, gz, base)
            tiles.append(c)
        rows.append(tiles)
    return rows


if __name__ == '__main__':
    rows = sheet(sys.argv[1])
    out = []
    for tiles in rows:
        hh = max(t.shape[0] for t in tiles)
        out.append(np.concatenate([np.pad(t, ((0, hh - t.shape[0]), (0, 4), (0, 0)), constant_values=1) for t in tiles], 1))
    ww = max(r.shape[1] for r in out)
    im = np.concatenate([np.pad(r, ((0, 4), (0, ww - r.shape[1]), (0, 0)), constant_values=1) for r in out], 0)
    Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((im.shape[1] * 3, im.shape[0] * 3), Image.LANCZOS).save(sys.argv[2])
