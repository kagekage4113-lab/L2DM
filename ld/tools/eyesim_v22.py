# v22: まつ毛を1枚の網として変形。下がる量 d(x)=u-up0 を、目頭・目じりの外へ傾きのまま延ばす(跳ねも一緒に曲がる)
import eyesim as E, eyesim_v21 as V, numpy as np, cv2
EXT_N = 6          # 傾きを測る幅(px)
SLOPE_MAX = 2.0
def write_v22(e, lid, smile, raise_, variant, **k):
    out = V.write_v21(e, lid, smile, raise_, variant)
    xa, xb, w = e['xa'], e['xb'], e['w']
    d = out[:, 0] - out[:, 2]
    sa = np.clip((d[xa + EXT_N] - d[xa]) / EXT_N, -SLOPE_MAX, SLOPE_MAX)
    sb = np.clip((d[xb] - d[xb - EXT_N]) / EXT_N, -SLOPE_MAX, SLOPE_MAX)
    for x in range(w):
        if x < xa: dd = d[xa] + sa * (x - xa)
        elif x > xb: dd = d[xb] + sb * (x - xb)
        else: continue
        u = out[x, 2] + dd
        out[x, 0] = u; out[x, 1] = max(out[x, 1], u)
    return out
orig = E.render_layer
def mk(smile_trim):
    def rl(img, mode, cv, T, smile, e, variant, **k):
        H, W = img.shape[:2]; py, px = np.mgrid[0:H, 0:W].astype(np.float32)
        sat = lambda v: np.clip(v, 0, 1); ss = lambda t: t * t * (3 - 2 * t)
        u = cv[:, 0][None].repeat(H, 0); lo = cv[:, 1][None].repeat(H, 0); up0 = cv[:, 2][None].repeat(H, 0)
        if mode in (0, 1):
            s = orig(img, mode, cv, T, smile, e, 'old', **k); s[..., 3] *= sat(lo - u); return s
        if mode != 2: return orig(img, mode, cv, T, smile, e, 'old', **k)
        sy = up0 + (py - u) / (1 - .45 * T)
        closing = ss(sat((T - .7) / .3)) * (1 - smile)
        a = 1 - closing * sat(((u - py) - 5) / 6)
        if smile_trim:
            sm = sat(smile * T * 2); a *= 1 - sm * sat(((u - py) - 4) / 3.)
        s = cv2.remap(img, px, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0); s[..., 3] *= np.clip(a, 0, 1); return s
    return rl
E.write_curve = write_v22
