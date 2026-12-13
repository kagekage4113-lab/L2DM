# LDFace.cs の WriteEyeCurve と LDFaceLayer.shader を、Python で同じように計算して目を描く(Unity で見る前の確認用)
import json, sys, numpy as np, cv2
from PIL import Image

P_BUMP = 0.7
GAZE = [0]       # 黒目の横の動き(px)。+ で両目とも鼻の側へ     # 山なりの重み sin(pi k)^P (小さいほど、真ん中から広く動く)

def load(d):
    face = json.load(open(d + '/out/unity/Layout/ld_face.json', encoding='utf-8'))
    lay = json.load(open(d + '/out/unity/Layout/rough_layout.json', encoding='utf-8'))
    pos = {i['name']: (i['x'], i['y']) for i in lay['items']}
    L = lambda n: np.asarray(Image.open(d + '/out/unity/Parts/' + n + '.png').convert('RGBA')).astype(np.float32) / 255
    return face, pos, L

def write_curve(e, lid, smile, raise_, variant, lowerRaiseRate=.35, smileLift=.15):
    w = e['w']; up = np.array(e['up'], np.float32); lo_ = np.array(e['lo'], np.float32); xa, xb = e['xa'], e['xb']
    Lo = lambda x: lo_[x] - raise_ * lowerRaiseRate * (lo_[x] - up[x])
    loA, loB = Lo(xa), Lo(xb)
    out = np.zeros((w, 4), np.float32)
    if variant == 'old':
        for x in range(w):
            up0, lo0, lo = up[x], lo_[x], Lo(x)
            k = np.clip((x - xa) / max(1, xb - xa), 0, 1); chord = loA + (loB - loA) * k
            closed = chord + (lo - chord) * (1 - 2 * smile) - smile * smileLift * (lo0 - up0)
            u = up0 + lid * (closed - up0); lo = lo + max(0, lid) * smile * (closed - lo); lo = max(lo, u)
            out[x] = (u, lo, up0, lo0)
        return out
    sag = 0; eyeH = 0
    for x in range(xa, xb + 1):
        k0 = (x - xa) / max(1, xb - xa); sag = max(sag, Lo(x) - (loA + (loB - loA) * k0)); eyeH = max(eyeH, lo_[x] - up[x])
    arcH = sag + smileLift * eyeH
    for x in range(w):
        up0, lo0, lo = up[x], lo_[x], Lo(x)
        k = np.clip((x - xa) / max(1, xb - xa), 0, 1); chord = loA + (loB - loA) * k
        bump = max(0.0, float(np.sin(np.pi * k))) ** P_BUMP if xa <= x <= xb else 0.0
        arc = chord - arcH * 4 * k * (1 - k)
        closedT = lo + (arc - lo) * smile
        u = up0 + lid * bump * (closedT - up0)
        lo = lo + max(0, lid) * smile * (closedT - lo)
        lo = lo + (u - lo) * (max(0, lid) ** 3) * (1 - bump)     # 閉じきる時だけ、目頭・目じりのすき間を下から閉じる
        lo = max(lo, u)
        out[x] = (u, lo, up0, lo0)
    return out

def render_layer(img, mode, cv, T, smile, e, variant, thin=.45, trim=(5, 11), follow=.5):
    H, W = img.shape[:2]
    py, px = np.mgrid[0:H, 0:W].astype(np.float32)
    u = cv[:, 0][None, :].repeat(H, 0); lo = cv[:, 1][None, :].repeat(H, 0); up0 = cv[:, 2][None, :].repeat(H, 0); lo0 = cv[:, 3][None, :].repeat(H, 0)
    sx, sy = px.copy(), py.copy(); a = np.ones((H, W), np.float32)
    sat = lambda v: np.clip(v, 0, 1)
    z, wq = e['xa'] / W, e['xb'] / W
    if mode in (0, 1):
        a = sat(py - u + .5) * sat(lo - py + .5)
        if mode == 1:
            gx = float(np.clip(GAZE[0] if e['name'] == 'L' else -GAZE[0], e.get('gazeMinX', -99), e.get('gazeMaxX', 99)))   # GAZE[0]: + で寄り目
            ix, iy = e['irisX'], e['irisY']; sx = ix + (px - gx - ix); sy = iy + (py - iy)
    elif mode == 2:
        if variant == 'old':
            sy = up0 + (py - u) / (1 - thin * T)
            closing = (lambda t: t * t * (3 - 2 * t))(sat((T - .7) / .3)) * (1 - smile)
            a = 1 - closing * sat(((u - py) - trim[0]) / (trim[1] - trim[0]))
            outD = np.maximum(z * W - px, px - wq * W)
            a *= 1 - sat(outD / 6.0) * sat((T - .3) * 2)
        else:
            k = sat((px / W - z) / max(1e-4, wq - z)); bump = np.sin(np.pi * k) ** P_BUMP
            sy = up0 + (py - u) / (1 - thin * T * bump)
            closing = (lambda t: t * t * (3 - 2 * t))(sat((T - .7) / .3)) * (1 - smile) * bump
            a = 1 - closing * sat(((u - py) - trim[0]) / (trim[1] - trim[0]))
            outD = np.maximum(z * W - px, px - wq * W)
            a *= 1 - sat((outD + 2) / 3.0) * sat(smile * T * 2)
    elif mode == 3:
        sy = py - (lo - lo0); a = np.full((H, W), 1 - smile * T, np.float32)
    elif mode == 4:
        sy = py - follow * (u - up0); a = np.full((H, W), 1 - T, np.float32)
    s = cv2.remap(img, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    s[..., 3] *= np.clip(a, 0, 1)
    return s

POSES = {'開き': (0, 0, 0), 'ジト目': (.42, 0, .15), '眠い': (.6, 0, .1), 'まばたき': (1, 0, 0), 'にっこり': (1, 1, .3), '怒り': (.25, 0, .2)}

def draw(d, variant, poses=POSES, scale=3):
    face, pos, L = load(d)
    fb = L('face_base'); fx, fy = pos['face_base']
    rows = []
    for name, (lid, sm, rs) in poses.items():
        tiles = []
        for e in face['eyes']:
            x0, y0, w, h = int(e['x']), int(e['y']), e['w'], e['h']
            canvas = np.zeros((h, w, 3), np.float32) + fb[y0 - fy:y0 - fy + h, x0 - fx:x0 - fx + w, :3]
            cv = write_curve(e, lid, sm, rs, variant)
            for k, mode in (('white', 0), ('iris', 1), ('lower', 3), ('crease', 4), ('lash', 2)):
                if k not in e['layers']: continue
                img = L(f"eye_{k}_{e['name']}")
                lay = render_layer(img, mode, cv, max(0, lid), sm, e, variant)
                canvas = canvas * (1 - lay[..., 3:]) + lay[..., :3] * lay[..., 3:]
            tiles.append(canvas)
        hh = max(t.shape[0] for t in tiles)
        row = np.concatenate([np.pad(t, ((0, hh - t.shape[0]), (0, 4), (0, 0)), constant_values=1) for t in tiles], 1)
        rows.append(row)
    ww = max(r.shape[1] for r in rows)
    im = np.concatenate([np.pad(r, ((0, 4), (0, ww - r.shape[1]), (0, 0)), constant_values=1) for r in rows], 0)
    return Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((im.shape[1] * scale, im.shape[0] * scale), Image.LANCZOS)

if __name__ == '__main__':
    d = sys.argv[1]
    for v in ('old', 'new'):
        draw(d, v).save(f'/tmp/eyes_{v}.png')
