# v23: 目頭・目じりの外(跳ね)は、目じりの点を中心に「まぶたの線の傾きが変わった角度」だけ回して動かす(形は保つ)。内側 BAND px でつなぐ
import eyesim as E, eyesim_v21 as V, numpy as np, cv2
NS = 5; BAND = 6.0; ANG_MAX = np.radians(60)
E.write_curve = V.write_v21
orig = E.render_layer
def mk(smile_trim):
    def rl(img, mode, cv, T, smile, e, variant, **k):
        H, W = img.shape[:2]; py, px = np.mgrid[0:H, 0:W].astype(np.float32)
        sat = lambda v: np.clip(v, 0, 1); ss = lambda t: t * t * (3 - 2 * t)
        u = cv[:, 0][None].repeat(H, 0); lo = cv[:, 1][None].repeat(H, 0); up0 = cv[:, 2][None].repeat(H, 0)
        if mode in (0, 1):
            s = orig(img, mode, cv, T, smile, e, 'old', **k); s[..., 3] *= sat(lo - u); return s
        if mode != 2: return orig(img, mode, cv, T, smile, e, 'old', **k)
        th = 1 - .45 * T
        sx = px.copy(); sy = up0 + (py - u) / th          # 内側: 列ごと
        for side in ('a', 'b'):
            xc = e['xa'] if side == 'a' else e['xb']; sgn = -1 if side == 'a' else 1
            xi = xc - sgn * NS
            s0 = (cv[xc, 2] - cv[xi, 2]) / (xc - xi); s1 = (cv[xc, 0] - cv[xi, 0]) / (xc - xi)
            dth = np.clip(np.arctan(s1) - np.arctan(s0), -ANG_MAX, ANG_MAX)
            P0 = np.array([xc, cv[xc, 2]]); P1 = np.array([xc, cv[xc, 0]])
            dx = px - P1[0]; dy = (py - P1[1])
            c, s_ = np.cos(-dth), np.sin(-dth)
            rx = c * dx - s_ * dy; ry = s_ * dx + c * dy               # 逆に回す
            rsx = P0[0] + rx; rsy = P0[1] + ry / th
            # 外ほど回転(1)、内側 BAND px で列ごとの変形(0)へ
            t = sat((sgn * (px - xc) + BAND) / BAND)
            region = (sgn * (px - xc) > -BAND)
            sx = np.where(region, sx * (1 - t) + rsx * t, sx); sy = np.where(region, sy * (1 - t) + rsy * t, sy)
        closing = ss(sat((T - .7) / .3)) * (1 - smile)
        a = 1 - closing * sat(((u - py) - 5) / 6)
        if smile_trim:
            sm = sat(smile * T * 2); a *= 1 - sm * sat(((u - py) - 4) / 3.)
        s = cv2.remap(img, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0); s[..., 3] *= np.clip(a, 0, 1); return s
    return rl
