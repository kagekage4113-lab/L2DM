"""絵1枚のまま、顔を左右・上下へ向ける(LD リグ)。向きの違う絵が無いキャラ用。

使い方(ld/ の中で):
  python -m rig.onepic ../chars/<名前>                          # rig/generated/faceturn.json を作る
  python -m rig.onepic ../chars/<名前> --install ../unity_test  # Assets/LD/<名前>/ へ入れる(Unity: メニュー LD > 17)
  python -m rig.onepic ../chars/<名前> --sheet 出力.png          # 左右と上下の連続画像

しくみ: 頭を「絵から測った大きさの球」、髪を「その上にかぶさる丸い屋根」と見て、回した時の動きを部品ごとの升目に書く。
  - 手前にある物(鼻・目・前髪)ほど大きく動き、向いた側は縁へ向かって細くなり、反対側は開く。髪と帽子の外の形は、頭のてっぺんでは動かさない
  - 書き出す形は、向き別の絵から作る faceturn.py と同じ。Unity では同じ LDFaceTurn が動かす
  - 向き別の絵(rig/parts/whole/yaw+30.png など)があるキャラでは、その向きは絵の方を使い、無い向き(上下など)だけをここで作る
キャラの名前で分ける処理は無い。長さは全部、そのキャラの絵から測る。

動きの式と割合は iki (https://github.com/zeikar/iki、MIT License、Copyright (c) 2026 Zeikar)の
packages/editor/src/auto-rig/projection.ts から移した。変えた所: LD の部品と座標(下向きの y)に合わせた、帽子・飾り・耳の動かし方を足した、
斜め(左右と上下を同時)の細かい補正は入れていない。条文は LD_claude/Rig/one_picture/LICENSE-iki.txt。
"""
import argparse
import tempfile
from pathlib import Path

import cv2
import numpy as np

try:
    from . import faceturn as ft, keyform as kf
except ImportError:
    import faceturn as ft
    import keyform as kf

# 向ける角度(度)。大きくするほど、正面の絵に描かれていない所が足りなくなる
YAW, DOWN, UP = 28., 14., 12.
# 左右は YAW から始めて、離れて開くすき間か、網目のつぶれが出るキャラだけ、2度ずつ YAW_MIN まで狭める(どこまで崩れないかは、絵によって違う)
YAW_MIN, GAP, FLAT = 20., 6e-3, .42                     # GAP: すき間の画素数の上限(頭の半径の2乗に対する割合)、FLAT: 升目の面積がここより小さくつぶれたら狭める
# iki の SHAPE の値(頭の半径 R、目からあごまでの高さ hh に対する割合)
S = dict(nose=1.25, mouth=.92, nose_skin=.6, front=1.06, eyes=1.35, cheek=.4, chin=.8, jaw_fade=.19, far_hold=.4, lean=1.4, shell=.35, edge_far=.35, edge_near=.1,
         lock_hang=.45, pivot=.31, nose_nod=1.08, mouth_nod=.88, cheek_down=.55, slant=.4, crown_down=.4, crown_up=1.5, nape=.25, near_from=-.6, sink=.6, dome_min=1.3)
CELLS = dict(eye=5, brow=4, mouth=3, default=22)     # 部品の長い辺を何升に割るか


def ss(a, b, v):
    """a で 0、b で 1 のなめらかな値(a > b でもよい)"""
    t = np.clip((np.asarray(v, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Head:
    """絵から測った頭。高さはすべて「上がプラス」の h = eyeY - y(目の高さが 0、あごが -hh)"""

    def __init__(self, ch):
        self.ch = ch; f = next(i for i in ch.groups['face'] if i['show']); a = ch.group_image('face')[..., 3] >= 128
        eyes = [ch.center(g) for g in ('eye_L', 'eye_R') if g in ch.groups]
        self.ax = ch.ax; self.ey = float(np.mean([e[1] for e in eyes])) if eyes else f['y'] + a.shape[0] * .5
        self.chin = float(ch.chin); self.hh = max(8., self.chin - self.ey)
        # 顔の幅: 横へ飛び出した細い所(耳)を除く。あごのとがりは残す
        r = max(3, int(.42 * ch.R)); el = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        o = cv2.morphologyEx(np.pad(a.astype(np.uint8), r), cv2.MORPH_OPEN, el)[r:-r, r:-r] > 0
        low = int(self.ey + .62 * self.hh); o[low:] |= a[low:]
        w = np.zeros(ch.h)
        for y in np.nonzero(o.any(1))[0]:
            x = np.nonzero(o[y])[0]; w[y] = (x[-1] - x[0] + 1) / 2
        k = np.nonzero(w)[0]; w[:k[0]] = w[k[0]]; w[k[-1]:] = w[k[-1]]
        n = max(1, int(.08 * self.hh)); self.w = np.convolve(np.pad(w, n, mode='edge'), np.ones(2 * n + 1) / (2 * n + 1), 'same')[n:-n]
        self.R = float(self.half(.35 * self.hh)); self.R = self.R if self.R > .6 * ch.R else ch.R
        # 髪の屋根: 高さ = 中心の線での髪のてっぺん、幅 = 眉より上の外の形に合わせた楕円
        hair = np.zeros((ch.h, ch.w), bool)
        for g in ch.groups:
            if g in ('hair_front', 'hair_back'):
                hair |= ch.group_image(g)[..., 3] >= 128
        self.has = bool(hair.any()); self.bangs = 'hair_front' in ch.groups; c = int(round(self.ax)); col = np.nonzero(hair[:, max(0, c - 3):c + 4].any(1))[0]
        top = self.ey - col[0] if len(col) and self.has else 1.35 * self.R
        self.ry = max(S['dome_min'] * self.R, float(top)); E = np.zeros((2, ch.h))
        for y in np.nonzero(hair.any(1))[0]:
            x = np.nonzero(hair[y])[0]; E[0, y] = max(0, self.ax - x[0]); E[1, y] = max(0, x[-1] + 1 - self.ax)
        hs = np.arange(int(.45 * self.hh), int(self.ry - 4)); num = den = 0.
        for h in hs:
            y = int(self.ey - h)
            if 0 <= y < ch.h and E[0, y] and E[1, y]:
                q = np.sqrt(max(0, 1 - (h / self.ry) ** 2)); num += q * (E[0, y] + E[1, y]) / 2; den += q * q
        self.rx = max(self.R, num / den if den else 1.15 * self.R)
        m = max(1, int(.055 * self.hh))                                       # 外の形: 飛び出した毛先を除く(まわりの一番内側 → ならす)
        g = 1 + np.cos(np.pi * np.arange(-m, m + 1) / (m + 1)); self.E = []
        for e in E:
            e = cv2.erode(np.pad(e, m, mode='edge').astype(np.float32).reshape(-1, 1), np.ones((2 * m + 1, 1)))[:, 0]; self.E.append(np.convolve(e, g / g.sum(), 'same')[m:-m])
        self.fit = float(ss(S['dome_min'], 1.75, self.ry / self.R))           # 1 = 丸い屋根がちゃんとある
        self.wide = max(1., float(self.half(0))); self.taper = float(1 - ss(.5, 1, self.half(-self.hh) / self.wide))

    def half(self, h):
        y = np.clip(self.ey - np.asarray(h, float), 0, self.ch.h - 1.001); i = y.astype(int); return self.w[i] * (1 - (y - i)) + self.w[i + 1] * (y - i)

    def outline(self, side, h):
        y = np.clip(self.ey - np.asarray(h, float), 0, self.ch.h - 1.001); i = y.astype(int)
        v = [e[i] * (1 - (y - i)) + e[i + 1] * (y - i) for e in self.E]; return np.where(side < 0, v[0], v[1])

    # --- 髪の屋根の、高さごとの形
    def up(self, h):
        return np.clip(h / self.ry, 0, 1)

    def round(self, h):
        return np.sqrt(np.maximum(.01, 1 - self.up(h) ** 2))

    def reach(self, x, h):
        w = self.rx * self.round(h); return w + self.fit * (np.clip(self.outline(np.where(x < 0, -1, 1), h), .8 * w, 1.03 * w) - w)

    def held(self, x, h):
        w = self.rx * self.round(h); return w + (self.reach(x, h) - w) * ss(.1, .5, self.up(h))

    def cap(self, h):
        return self.fit * ss(.3, .8, self.up(h))


def rotate_row(u, r, w, sin, cos, far):
    """半径 r の円に乗った1段を回した時の、点 u(向く方がプラス)の動き。向こう側は見えなくなる前に縁までまっすぐ縮め、手前は伸びすぎないように止める"""
    u, r, w, far = np.broadcast_arrays(*(np.asarray(z, float) for z in (u, r, w, far))); t = u / r; end = np.maximum(1.02, w / r); fe = end - far / r
    at = lambda v: cos * v + sin * np.sqrt(np.maximum(0, 1 - v * v)); slope = lambda v: cos - sin * v / np.sqrt(np.maximum(1e-9, 1 - v * v))
    lo, hi = np.zeros_like(t), np.ones_like(t)
    for _ in range(30):
        m = (lo + hi) / 2; k = at(m) + slope(m) * (end - m) > fe; lo = np.where(k, m, lo); hi = np.where(k, hi, m)
    tc = np.clip(t, -1, 1); d = np.where(t <= lo, at(tc), at(lo) + (fe - at(lo)) * (t - lo) / (end - lo)) - t
    nf = S['near_from']; st = at(nf); steep = np.minimum(1 + .6 * sin, (st + end) / (nf + end)); v = np.maximum(t, -end)
    d = np.where(t < nf, st + steep * (v - nf) - v, d)
    return r * np.where(t >= end, -far / r, d)


class Turn:
    """左右。x = 軸からの横の位置、h = 目からの高さ、s = 向く側(+1 右 / -1 左)。返り値は向く方への動き(px)"""

    def __init__(self, H, angle):
        self.H = H; a = np.deg2rad(angle); self.sin, self.cos = np.sin(a), np.cos(a); R = H.R
        self.most = min(R * self.sin, .5 * self.cos * max(0., H.rx - S['front'] * R) / S['edge_far'])
        self.t = self.sin / (1 + self.sin ** 2)

    def hair_r(self, h):
        H = self.H; return H.R * S['front'] * (.75 + .25 * H.fit) * H.round(h) * (1 - .25 * self.sin ** 4) * (1 - .5 * H.up(h) ** 4)

    def hangs(self, h):
        hh = self.H.hh; return 1 - ss(-hh, -2.3 * hh, h)

    def edge(self, h):
        hh = self.H.hh; return self.most * (1 - ss(-.6 * hh, 1.1 * hh, h)) * self.hangs(h)

    def sweep(self, x, h):
        H = self.H; return .5 * H.R * self.t * ss(.35, 1, H.up(h)) * ss(1, .35, np.abs(x) / H.rx)

    def crown(self, x, h, below):
        H = self.H; w = H.held(x, h); u = np.clip(x / w, -1, 1); a = self.t * np.sqrt(np.maximum(0, 1 - H.up(h) ** 2))
        return below + H.cap(h) * (self.sweep(x, h) + a * w * (1 - u * u) / (1 + u * u) - below)

    def front(self, x, h, s):
        H = self.H; r = self.hair_r(h) * (1 - .3 * ss(0, -1.5 * H.hh, h))
        return self.crown(x, h, rotate_row(s * x, r, H.held(x, h), self.sin, self.cos, S['edge_far'] * self.edge(h)))

    def back(self, x, h, s):
        H = self.H; t = np.clip(np.abs(x) / H.reach(x, h), 0, 1); sh = S['shell'] + (1 - S['shell']) * ss(.55, .97, H.up(h)); side = np.where(s * x > 0, S['edge_far'], S['edge_near'])
        return self.crown(x, h, self.hair_r(h) * self.sin * sh * self.hangs(h) * (1 - t * t) ** 2 - side * self.edge(h) * ss(.4, 1, t))

    def roll(self, x, h, s):
        """向いた時の、頭のてっぺんの上下(上がプラス)"""
        H = self.H; d = self.sweep(x, h); return -H.cap(h) * d * (s * x + d / 2) / H.rx * min(1.4, H.ry / H.rx)

    def lock(self, x, x0, h, s):
        hh = self.H.hh; hang = 1 - S['lock_hang'] * ss(-hh, -1.9 * hh, h)
        return self.front(np.full_like(np.asarray(x, float), x0), h, s) * hang + ((self.cos - 1) * s * (x - x0) if s * x0 > 0 else 0)

    def skin(self, x, h, s):
        H = self.H; R, hh, sin = H.R, H.hh, self.sin; w = np.maximum(1., H.half(h)); u = s * x; t = np.clip(u / w, -1, 1); up = np.maximum(0, h + hh) / hh
        lead = (S['chin'] - S['cheek']) * H.taper; fwd = S['cheek'] + lead * np.exp(-up / S['jaw_fade']); lean = .5 * S['lean'] * sin * sin * ss(.3, .7, up)
        hold = S['far_hold'] * S['cheek'] * np.minimum(1, w / H.wide) * ss(.5, 1.15, up) * np.maximum(0, t) ** 2

        def falls(v):
            d = np.minimum(1, v / H.wide); return (1 - S['cheek']) * R * sin * d ** 2 * (1 + (1 - d) / 3)
        fw = falls(w); rise = np.minimum(1, R * (1 - fwd) * sin / np.maximum(1e-9, fw))
        own = R * (fwd - hold) * sin + rise * (fw - falls(np.minimum(w, np.abs(u)))) - lean * w * t * (1 - t * t)
        ac = np.abs(u) / H.wide; jw = ss(1, .6, ac) * ss(1 - S['pivot'], .3, up); own = own + H.taper * jw * (R * sin * (S['cheek'] + lead * ss(1, 0, ac)) - own)
        under = H.fit * ss(0, .45 * hh, h) if H.bangs else 0.
        return own + (self.front(x, h, s) - own) * under

    def face(self, x, h, s, nose):
        """鼻の先(nose = (横, 高さ))のまわりの肌を、鼻と一緒に少し先へ動かす"""
        own = self.skin(x, h, s)
        if nose is None:
            return own
        H = self.H; nx, nh = nose; at = float(self.skin(nx, nh, s)); lead = max(0., H.R * S['nose'] * self.sin - at); near = 1 - ss(.1, .7, np.abs(h - nh) / H.hh)
        land = lambda p: s * p + self.skin(p, h, s); w = H.half(h); mid = land(np.full_like(np.asarray(x, float), nx)); far = land(s * w); edge = np.where(s * (x - nx) > 0, far, land(-s * w)); gap = far - mid
        d = np.where(np.abs(edge - mid) < 1e-6, 1e-6, edge - mid)
        return own + np.where(gap > 0, np.minimum(S['nose_skin'] * lead * near, .125 * np.maximum(gap, 0)) * np.clip((edge - (s * x + own)) / d, 0, 1), 0)

    def feature(self, x0, s, r=1., flat=S['eyes']):
        """球に乗った小さい部品: 中心の動きと、横幅の割合"""
        R = self.H.R; u = s * x0; z = lambda q: np.sqrt(max(.05, 1 - (u / q) ** 2)) * q
        return u * self.cos + z(R) * r * self.sin - u, float(np.clip(self.cos - u / z(flat * R) * self.sin, .2, 1))


class Nod:
    """上下。down=True でうつむく。返り値は上への動き(px)"""

    def __init__(self, H, angle, down):
        self.H, self.down = H, down; self.a = -np.deg2rad(angle) if down else np.deg2rad(angle); self.extra = 0. if down else .3 * H.hh

    def point(self, h, z):
        return (h + S['pivot'] * self.H.hh) * (np.cos(self.a) - 1) + z * np.sin(self.a)

    def depth(self, x, h):
        H = self.H; rim = np.maximum(.95 * H.rx * H.round(h), H.held(x, h)); return 1 - np.minimum(1, np.abs(x) / rim) ** 2

    def free(self, x, h):
        H = self.H; u, d, c = H.up(h), self.depth(x, h), H.cap(h); ins = d ** (1 + .2 * c)
        if not self.down:
            return ins * (1 - u ** S['crown_up']) - .1 * c * u * u
        low = d * (1 - S['crown_down'] * u ** 3 - (1 - S['crown_down']) * u ** 10); return low + c * (ins * (1 - u ** 5) - low)

    def front(self, x, h):
        H = self.H; return np.sin(self.a) * (H.R * S['front'] + (0 if self.down else H.hh * .21 * (1 - H.up(h)))) * self.free(x, h)

    def back(self, x, h, cut=1.):
        H = self.H; return ss(.28, .9, H.up(h)) * self.front(x, h) - ss(-.45 * H.hh, -H.hh, h) * cut * S['nape'] * H.R * np.sin(self.a)

    def lock(self, x, h):
        hh = self.H.hh; return self.front(x, h) * (1 - S['lock_hang'] * ss(-hh, -1.9 * hh, h))

    def skin(self, x, h):
        H = self.H; v = np.clip((h + H.hh) / H.hh, 0, 1); rs = 1 + .08 * H.taper; chin = .68 if self.down else rs; mid = chin + (1 - chin) * v; t = np.minimum(1, np.abs(x) / H.wide)
        if self.down:
            side = 1 - S['cheek_down'] * t * t
        else:
            up = self.a; jaw = min(1.4, .09 * H.hh * H.wide / (max(1., float(H.half(-.85 * H.hh))) * H.R * np.tan(up))); ck = S['cheek_down'] + (1 - S['cheek_down']) * H.taper
            side = 1 - ck * (1 - .14 * H.taper * (1 - ss(.4, 1, v))) * t * t - jaw * H.taper * (1 - ss(.1, .68, v)) * t * (1 - t)
        ins = ss(0, .38, v - .9 * .32 * t * t) * (1 - ss(.12, .84, t)); own = self.point(h, mid * side * H.R + .72 * self.extra * ins * H.taper)
        under = ss(0, .45 * H.hh, h)
        return own + (side * self.front(x, h) - own) * under

    def feature(self, x0, x, h, r=None):
        """目・眉(r=None)は球の上。鼻・口は r の奥行き"""
        H = self.H; u = abs(x0); z = lambda q: np.sqrt(max(.05, 1 - (u / q) ** 2)) * q
        d = H.R * r if r else z(H.R) - S['slant'] * u / z(S['eyes'] * H.R) * np.sign(x0) * (x - x0)
        return self.point(h, d + self.extra)


# ------------------------------------------------------------------ 部品ごとの升目
def lattice(ch, g):
    k = ft.kind_of(g); return kf.Lattice.around(ch.box(g), CELLS.get(k, CELLS['default']), min_step=5.)


def stiff(ch, g, field, P=None):
    """帽子・飾り・耳: 付いている所の動きを、移動・横の縮みだけにまとめて、形を崩さずに動かす。返り値: 点 → 動き"""
    a = ch.group_image(g)[..., 3] >= 128; y, x = np.nonzero(a); k = np.random.default_rng(0).choice(len(x), min(4000, len(x)), replace=False); p = np.stack([x[k] + .5, y[k] + .5], 1); d = field(p)
    if P is not None:                                                # 頭に触れている所を重く見る
        w = np.where(P[y[k], x[k]], 1., .05)
    else:
        w = np.ones(len(k))
    c = (p * w[:, None]).sum(0) / w.sum(); m = (d * w[:, None]).sum(0) / w.sum(); q = p[:, 0] - c[0]
    kx = np.clip((w * q * (d[:, 0] - m[0])).sum() / max(1e-6, (w * q * q).sum()), -.12, .04); r = np.clip((w * q * (d[:, 1] - m[1])).sum() / max(1e-6, (w * q * q).sum()), -.06, .06)
    return lambda n: np.stack([m[0] + kx * (n[..., 0] - c[0]), m[1] + r * (n[..., 0] - c[0])], -1)


def nose_of(ch, H):
    """鼻の先: 目と口の間。顔の土台に描いてあるので、場所だけ決める"""
    if 'mouth' not in ch.groups:
        return None
    m = ch.center('mouth'); return float(m[0] - H.ax) * .5, -.58 * (m[1] - H.ey)


def key(ch, H, axis, sign, angle):
    """1つの向きのキー(faceturn.measure と同じ形)"""
    vert = axis == 'pitch'; T = Nod(H, angle, sign < 0) if vert else Turn(H, angle); nose = nose_of(ch, H); out = {}; C = lambda n: (n[..., 0] - H.ax, H.ey - n[..., 1]); z0 = lambda v: np.zeros_like(v)
    face_o = min(i['order'] for i in ch.groups['face'] if i['show']); head = np.zeros((ch.h, ch.w), bool)
    for g in ch.groups:
        if ft.kind_of(g) in ('face', 'hair_front', 'hair_back'):
            head |= ch.group_image(g)[..., 3] >= 128
    bottom = H.ey - ch.h; cut = lambda h: ss(bottom, max(-H.hh, bottom + 1), h)      # 紙の下の端で切れた髪は、切り口を動かさない

    def front(n):
        x, h = C(n); return np.stack([z0(x), -T.front(x, h)], -1) if vert else np.stack([sign * T.front(x, h, sign), -T.roll(x, h, sign)], -1)

    def back(n):
        x, h = C(n); return np.stack([z0(x), -T.back(x, h, cut(h))], -1) if vert else np.stack([sign * T.back(x, h, sign), -T.roll(x, h, sign)], -1)

    def skin(n):
        x, h = C(n); u = ss(0, .45 * H.hh, h)
        return np.stack([z0(x), -T.skin(x, h)], -1) if vert else np.stack([sign * T.face(x, h, sign, nose), -T.roll(x, h, sign) * (u if H.bangs else 0)], -1)
    for g in ch.groups:
        if g == 'neck':
            continue
        lat = lattice(ch, g); n = lat.nodes(); k = ft.kind_of(g); x, h = C(n); lo = min(i['order'] for i in ch.groups[g] if i['show'] and not i['shadow']) if any(i['show'] and not i['shadow'] for i in ch.groups[g]) else face_o + 1
        if k in ('eye', 'brow', 'mouth'):
            c = ch.center(g); x0, h0 = c[0] - H.ax, H.ey - c[1]
            if vert:
                r = S['mouth_nod'] if k == 'mouth' else None; d = T.feature(x0, x, h, r)
                if k == 'eye':                                       # 目は、中心の動きに、縦の縮みを足す
                    d = T.feature(x0, x, np.full_like(h, h0)) + (h - h0) * (np.cos(T.a) ** (4 if T.down else 1) - 1)
                lat.d = np.stack([z0(x), -d], -1)
            else:
                mv, w = (H.R * S['mouth'] * T.sin, T.cos) if k == 'mouth' else T.feature(x0, sign)
                lat.d = np.stack([sign * mv + (x - x0) * (w - 1), z0(x)], -1)
        elif k == 'face':
            lat.d = skin(n)
        elif k == 'hair_front':
            lat.d = front(n)
        elif k == 'hair_back':
            lat.d = back(n)
        elif g.startswith('hair_side'):
            x0 = float(ch.box(g)[0] + ch.box(g)[2] / 2 - H.ax); x0 = float(np.clip(x0, -H.R, H.R))
            lat.d = np.stack([z0(x), -T.lock(np.clip(x, -H.R, H.R), h)], -1) if vert else np.stack([sign * T.lock(x, x0, h, sign), z0(x)], -1)
        elif g.startswith('cheek'):
            lat.d = stiff(ch, g, skin)(n)
        else:                                                        # 帽子・リボン・飾り・獣の耳: 頭の手前なら前髪、奥なら後ろ髪の動きを、形を崩さずに
            b = g[:-5] if g.endswith('_back') and g[:-5] in ch.groups else g                  # 手前と奥に分けて持っている1つの物(帽子のつばなど)は、境目が切れないように一緒に動かす
            if b != g:
                lo = min([i['order'] for i in ch.groups[b] if i['show'] and not i['shadow']] or [lo])
            near = cv2.dilate(head.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
            lat.d = stiff(ch, b, front if lo > face_o else back, near if (near & (ch.group_image(b)[..., 3] >= 128)).sum() > 50 else None)(n)
        for _ in range(40):                                          # 裏返りかけた升目は、ならす
            if lat.min_area() > .2:
                break
            lat.d = cv2.blur(lat.d, (3, 3), borderType=cv2.BORDER_REPLICATE)
        out[g] = dict(lat=lat, source='onepic', fit=dict(hit=0., err=0., back=0.))
    if vert and not T.down and 'face' in out:                        # 見上げると頭は後ろへ倒れて沈む。あごが上がった分だけ首が伸びて見えないように、頭ごと下げる(紙の下の端で切れた髪の切り口は動かさない)
        rise = max(0., -float(out['face']['lat'].sample(np.array([H.ax, ch.chin - 2.]))[1])) * S['sink']
        for o in out.values():
            n = o['lat'].nodes(); o['lat'].d = o['lat'].d + np.stack([z0(n[..., 0]), rise * cut(H.ey - n[..., 1])], -1)
    if 'neck' in ch.groups:
        out['neck'] = dict(lat=ft.neck_lattice(ch, out, .3 if not vert else .2), source='between', fit=dict(hit=0., err=0., back=0.))
    return dict(angle=sign * angle, groups=out, held=True)


def make(ch, rig=None, yaw=None, down=DOWN, up=UP, log=print):
    """rig = 向き別の絵から作った物(あれば、その軸はそのまま使う)"""
    H = Head(ch); rig = rig or ft.Rig(ch, dict(yaw=[], pitch=[]))
    log(f'  頭の半径 {H.R:.0f}px・目からあご {H.hh:.0f}px・髪の屋根 横{H.rx:.0f} 高さ{H.ry:.0f}px')
    if not rig.keys['yaw']:
        a = float(yaw or YAW)
        while True:
            rig.cache.clear(); rig.keys['yaw'] = [key(ch, H, 'yaw', s, a) for s in (1, -1)]
            for i in (0, 1):
                ft.fill(rig, i, None, over=.5)                      # はみ出して見える方が多い続きの絵は敷かない
            if yaw or a <= YAW_MIN:
                break
            gap = max(max(ft.open_gaps(rig, i)) for i in (0, 1)); flat = min(v['min_area'] for v in ft.check(rig).values())
            if gap <= GAP * H.R ** 2 and flat >= FLAT:
                break
            log(f'  左右 {a:.0f}度ではすき間 {gap}px・つぶれ {flat:.2f} なので、狭める'); a = max(YAW_MIN, a - 2.)
        log(f'  左右 {a:.0f}度まで')
    if not rig.keys['pitch']:
        rig.keys['pitch'] = [key(ch, H, 'pitch', -1, down), key(ch, H, 'pitch', 1, up)]
    rig.cache.clear(); return rig


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('char'); ap.add_argument('--sheet'); ap.add_argument('--install', help='Unity プロジェクトのフォルダ'); ap.add_argument('--out', help='書き出す所(無ければ rig/generated)')
    ap.add_argument('--yaw', type=float, help='左右の角度。書かなければ、崩れない所まで自動で決める'); ap.add_argument('--down', type=float, default=DOWN); ap.add_argument('--up', type=float, default=UP)
    a = ap.parse_args(); ch = ft.Char(a.char); print(ch.dir.name); src = ft.load_sources(ch); rig = ft.make(ch, src) if src else None
    rig = make(ch, rig, a.yaw, a.down, a.up); out = Path(a.out) if a.out else (ch.dir / 'rig/generated' if not (ch.dir / 'Parts').is_dir() else Path(tempfile.mkdtemp())); ft.export(rig, out)
    print('  裏返りの最小の面積・1段の最大の動き:', {**ft.check(rig), **ft.check(rig, 'pitch')}); print('  離れて開いたすき間(左右の端まで10段):', [max(ft.open_gaps(rig, i)) for i in range(len(rig.keys['yaw']))])
    if a.install:
        ft.install(ch, out, a.install)
    if a.sheet:
        r1 = ft.sheet(rig, 7); r2 = ft.sheet(rig, 7, pitch=True); kf.imwrite(a.sheet, np.vstack([np.hstack(r1), np.hstack(r2)]))


if __name__ == '__main__':
    main()
