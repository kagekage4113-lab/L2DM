"""Unity の揺れスクリプトを Python に写したもの(比較・試験用。Unity の代わりに数値で確かめる)。

写した元(ld/unity):
- Sway/Runtime/OpenekoSwayCore.cs  SwaySpriteMesh.Analyze / AlignHairWeights / 三角形 / PxToLocal
- Sway/Runtime/OpenekoHair.cs      Build / Step / Deform / PreventFolds(手塗りの重みなし)
- Scripts/LDSwayBend.cs            旧方式(網を根元のまわりに曲げる)
- 曲線対応版(このフォルダの C# 追加分と同じ考え方): 節を中心線に沿って置き、網の点の「根元からの位置」を中心線への射影で決める

Unity の Sprite は1枚のテクスチャ全体(rect = 0,0,w,h)、pivot は中央、PPU 100 を前提にする(LD の取り込み設定)。
ここの値は Unity で実際に動かした結果ではない。式をそのまま写した再現である。
"""
import math

import numpy as np

TOP, BOTTOM, LEFT, RIGHT = 0, 1, 2, 3
MAX_HZ = 15.0


# ---------------------------------------------------------------- 小さな関数(SwayMath / Mathf)
def clamp01(x):
    return min(1.0, max(0.0, x))


def smoothstep(a, b, t):
    t = clamp01(t); t = -2.0 * t * t * t + 3.0 * t * t
    return b * t + a * (1.0 - t)


def round_to_int(x):
    """Mathf.RoundToInt(偶数への丸め)。"""
    return int(round(x))


def stiffness_to_hz(s):
    return 0.6 * 12.0 ** clamp01(s)


def damping_to_zeta(d):
    return 0.04 + (0.9 - 0.04) * clamp01(d)


def rot2(v, deg):
    r = math.radians(deg); c, s = math.cos(r), math.sin(r)
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def angle_of(v):
    return math.degrees(math.atan2(v[1], v[0]))


def delta_angle(a, b):
    d = (b - a) % 360.0
    if d > 180.0:
        d -= 360.0
    return d


class DotNetRandom:
    """System.Random(seed) の旧アルゴリズム(Unity / Mono と同じ)。NextDouble だけ。"""

    def __init__(self, seed):
        MBIG, MSEED = 2147483647, 161803398
        sa = [0] * 56
        subtraction = MBIG if seed == -2147483648 else abs(seed)
        mj = MSEED - subtraction; sa[55] = mj; mk = 1
        for i in range(1, 55):
            ii = (21 * i) % 55; sa[ii] = mk; mk = mj - mk
            if mk < 0:
                mk += MBIG
            mj = sa[ii]
        for _ in range(1, 5):
            for i in range(1, 56):
                sa[i] -= sa[1 + (i + 30) % 55]
                if sa[i] < 0:
                    sa[i] += MBIG
        self.sa, self.inext, self.inextp, self.MBIG = sa, 0, 21, MBIG

    def next_double(self):
        self.inext = 1 if self.inext + 1 >= 56 else self.inext + 1
        self.inextp = 1 if self.inextp + 1 >= 56 else self.inextp + 1
        r = self.sa[self.inext] - self.sa[self.inextp]
        if r == self.MBIG:
            r -= 1
        if r < 0:
            r += self.MBIG
        self.sa[self.inext] = r
        return r * (1.0 / self.MBIG)


# ---------------------------------------------------------------- 設定
class HairSettings:
    """OpenekoHairSettings(プリセット 1 = 横髪・もみあげ)。"""

    def __init__(self, preset=1):
        self.strength = 1.0; self.root_side = TOP; self.auto_root = True; self.alpha_threshold = 0.1; self.pinned_fade = 0.15
        self.root_hardness = 4.0; self.breeze_speed = 0.35; self.seed = 1
        if preset != 1:
            raise NotImplementedError('いまは横髪のプリセットだけ写してある')
        self.pinned_range = 0.1; self.stiffness = 0.45; self.damping = 0.32; self.tip_bounce = 0.45; self.air_drag = 0.22
        self.motion_gain = 2.4; self.droop = 0.6; self.max_swing = 0.3; self.breeze = 0.015; self.bend = 0.4
        self.strands = 1; self.joints = 6; self.variation = 0.2; self.grid_cols = 6; self.grid_rows = 16

    def softness(self, t):
        t = clamp01(t)
        return clamp01(t * t)     # DefaultCurve: (0,0, 接線0) → (1,1, 接線2) のエルミート補間はちょうど t²

    def mobility(self, t):
        if t <= self.pinned_range:
            return 0.0
        return smoothstep(0.0, 1.0, clamp01((t - self.pinned_range) / max(0.0001, self.pinned_fade)))


# ---------------------------------------------------------------- SwaySpriteMesh
class SpriteMesh:
    def __init__(self, alpha_topdown, cols, rows, side=TOP, auto_root=True, alpha_thr=0.1, ppu=100.0, flip_x=False, flip_y=False):
        a = np.asarray(alpha_topdown)
        self.h, self.w = a.shape
        self.pix = a[::-1]                                  # Unity は左下が原点
        self.ppu = ppu; self.pivot = (self.w / 2.0, self.h / 2.0); self.flip_x, self.flip_y = flip_x, flip_y
        self.side = side; self.cols = int(min(64, max(1, cols))); self.rows = int(min(64, max(1, rows)))
        W, H = float(self.w), float(self.h)
        self.along_is_rows = side in (TOP, BOTTOM)
        self.len_along = H if self.along_is_rows else W
        self.len_across = W if self.along_is_rows else H
        lc = (self.cols if self.along_is_rows else self.rows) + 1; self.line_count = lc
        thr = min(254, max(1, round_to_int(alpha_thr * 255.0)))
        self.thr = thr
        root = np.zeros(lc); tip = np.full(lc, self.len_along); valid = np.zeros(lc, bool)
        band_half = self.len_across / max(1, lc - 1) * 0.5
        fv = lv = -1
        for k in range(lc):
            if not auto_root:
                valid[k] = True; continue
            b = self.len_across * k / max(1, lc - 1)
            step = max(1.0, self.len_along / 512.0)
            first = last = -1.0
            aa = 0.0
            while aa <= self.len_along:
                hit = False
                for s in (-1, 0, 1):
                    bb = min(self.len_across - 0.5, max(0.0, b + s * band_half * 0.8))
                    if self.alpha_axis(aa, bb) >= thr:
                        hit = True; break
                if hit:
                    if first < 0:
                        first = aa
                    last = aa
                aa += step
            if first >= 0 and last - first >= 1:
                valid[k] = True; root[k] = first; tip[k] = last
                if fv < 0:
                    fv = k
                lv = k
        if auto_root:
            for k in range(lc):
                if valid[k]:
                    continue
                l = k - 1
                while l >= 0 and not valid[l]:
                    l -= 1
                r = k + 1
                while r < lc and not valid[r]:
                    r += 1
                if l >= 0 and r < lc:
                    f = (k - l) / (r - l); root[k] = root[l] + (root[r] - root[l]) * f; tip[k] = tip[l] + (tip[r] - tip[l]) * f
                elif l >= 0:
                    root[k], tip[k] = root[l], tip[l]
                else:
                    root[k], tip[k] = root[r], tip[r]
            r0, t0 = root.copy(), tip.copy()
            for k in range(lc):
                a0, a1 = max(0, k - 1), min(lc - 1, k + 1)
                root[k] = (r0[a0] + r0[k] * 2 + r0[a1]) * 0.25; tip[k] = (t0[a0] + t0[k] * 2 + t0[a1]) * 0.25
            self.across_min = fv / max(1, lc - 1); self.across_max = lv / max(1, lc - 1)
        else:
            self.across_min, self.across_max = 0.0, 1.0
        self.line_root, self.line_tip = root, tip
        n = (self.cols + 1) * (self.rows + 1)
        self.rest = np.zeros((n, 2)); self.along = np.zeros(n); self.across = np.zeros(n)
        maxlen = 0.0
        for j in range(self.rows + 1):
            for i in range(self.cols + 1):
                v = self.index(i, j)
                px, py = W * i / self.cols, H * j / self.rows
                self.rest[v] = self.px_to_local(px, py)
                a_, b_ = self.px_to_axis(px, py)
                k = i if self.along_is_rows else j
                ln = max(1.0, tip[k] - root[k])
                self.along[v] = clamp01((a_ - root[k]) / ln); self.across[v] = b_ / self.len_across if self.len_across > 0 else 0
                maxlen = max(maxlen, ln)
        self.length_local = max(0.0001, maxlen / ppu)
        self.along_dir = self.axis_dir(1, 0); self.across_dir = self.axis_dir(0, 1)
        self.tris = self.build_tris()
        self.deformed = self.rest.copy()

    def index(self, i, j):
        return j * (self.cols + 1) + i

    def alpha_px(self, px, py):
        x = min(self.w - 1, max(0, math.floor(px))); y = min(self.h - 1, max(0, math.floor(py)))
        return int(self.pix[y, x])

    def axis_to_px(self, a, b):
        W, H = self.w, self.h
        if self.side == BOTTOM:
            return b, a
        if self.side == LEFT:
            return a, b
        if self.side == RIGHT:
            return W - a, b
        return b, H - a

    def px_to_axis(self, px, py):
        W, H = self.w, self.h
        if self.side == BOTTOM:
            return py, px
        if self.side == LEFT:
            return px, py
        if self.side == RIGHT:
            return W - px, py
        return H - py, px

    def alpha_axis(self, a, b):
        return self.alpha_px(*self.axis_to_px(a, b))

    def px_to_local(self, px, py):
        x = (px - self.pivot[0]) / self.ppu; y = (py - self.pivot[1]) / self.ppu
        return np.array([-x if self.flip_x else x, -y if self.flip_y else y])

    def axis_to_local(self, a, b):
        return self.px_to_local(*self.axis_to_px(a, b))

    def axis_dir(self, da, db):
        d = self.axis_to_local(da * 10, db * 10) - self.axis_to_local(0, 0)
        n = np.linalg.norm(d)
        return d / n if n > 0 else np.array([0.0, -1.0])

    def root_at(self, b):
        f = clamp01(b / self.len_across if self.len_across > 0 else 0) * (self.line_count - 1)
        k0 = min(self.line_count - 1, max(0, math.floor(f))); k1 = min(self.line_count - 1, k0 + 1)
        return self.line_root[k0] + (self.line_root[k1] - self.line_root[k0]) * (f - k0)

    def tip_at(self, b):
        f = clamp01(b / self.len_across if self.len_across > 0 else 0) * (self.line_count - 1)
        k0 = min(self.line_count - 1, max(0, math.floor(f))); k1 = min(self.line_count - 1, k0 + 1)
        return self.line_tip[k0] + (self.line_tip[k1] - self.line_tip[k0]) * (f - k0)

    def align_hair_weights(self):
        root = float(self.line_root.min()); tip = float(self.line_tip.max()); ln = max(1.0, tip - root)
        self.line_root[:] = root; self.line_tip[:] = tip
        for j in range(self.rows + 1):
            for i in range(self.cols + 1):
                a_, _ = self.px_to_axis(self.w * i / self.cols, self.h * j / self.rows)
                self.along[self.index(i, j)] = clamp01((a_ - root) / ln)
        self.length_local = ln / self.ppu

    def cell_has_pixels(self, i, j):
        W, H = self.w, self.h
        x0, x1 = W * i / self.cols - 1, W * (i + 1) / self.cols + 1
        y0, y1 = H * j / self.rows - 1, H * (j + 1) / self.rows + 1
        sx = min(24, max(3, math.ceil((x1 - x0) / 2))); sy = min(24, max(3, math.ceil((y1 - y0) / 2)))
        for yy in range(sy + 1):
            for xx in range(sx + 1):
                if self.alpha_px(x0 + (x1 - x0) * xx / sx, y0 + (y1 - y0) * yy / sy) > 2:
                    return True
        return False

    def build_tris(self):
        t = []
        for j in range(self.rows):
            for i in range(self.cols):
                if not self.cell_has_pixels(i, j):
                    continue
                a, b, c, d = self.index(i, j), self.index(i + 1, j), self.index(i, j + 1), self.index(i + 1, j + 1)
                t += [(a, c, b), (b, c, d)]
        return np.array(t, int)


# ---------------------------------------------------------------- 変換(2D のアフィン)
def trs(pos, deg, scale=1.0):
    r = math.radians(deg); c, s = math.cos(r) * scale, math.sin(r) * scale
    return np.array([[c, -s, pos[0]], [s, c, pos[1]], [0, 0, 1.0]])


def mpoint(m, p):
    return m[:2, :2] @ np.asarray(p) + m[:2, 2]


def mvec(m, v):
    return m[:2, :2] @ np.asarray(v)


# ---------------------------------------------------------------- OpenekoHair(標準 / 曲線対応版)
class Hair:
    """curve_local を渡すと曲線対応版(C# の LDAutoRig を付けた OpenekoHair)と同じ動き。"""

    def __init__(self, alpha, settings, l2w, curve_local=None, fixed_len_local=0.0, name='OpenekoHair'):
        self.s = s = settings; self.name = name
        self.sm = sm = SpriteMesh(alpha, s.grid_cols, s.grid_rows, s.root_side, s.auto_root, s.alpha_threshold)
        sm.align_hair_weights()
        dx = abs(sm.rest[1][0] - sm.rest[0][0]); dy = abs(sm.rest[sm.cols + 1][1] - sm.rest[0][1])
        self.across_limit = 0.4 * (dx if sm.along_is_rows else dy); self.along_limit = 0.4 * (dy if sm.along_is_rows else dx)
        self.curve = None
        S = int(min(12, max(1, s.strands))); J = int(min(12, max(2, s.joints)))
        p0 = min(0.9, max(0.0, s.pinned_range))
        if curve_local is not None:
            S = 1
            c = np.asarray(curve_local, float)
            seg = np.hypot(*np.diff(c, axis=0).T); cs = np.concatenate(([0.0], np.cumsum(seg)))
            self.curve, self.curve_s, self.curve_len = c, cs, float(cs[-1])
            p0 = min(0.9, max(p0, fixed_len_local / max(1e-9, self.curve_len)))
            # 網の点の「根元からの位置」を、中心線への射影で決める(AlignHairWeights の縦の値を上書き)
            for v in range(len(sm.rest)):
                sm.along[v] = self.project(sm.rest[v])[0] / self.curve_len
            sm.length_local = self.curve_len
        self.S, self.J, self.p0 = S, J, p0
        self.joint_s = np.array([p0 + (1 - p0) * j / (J - 1) for j in range(J)])
        nj = S * J
        self.restJ = np.zeros((nj, 2)); self.strand_len = np.zeros(S); self.freq = np.zeros(S); self.phase = np.zeros(S)
        rng = DotNetRandom(s.seed * 7919 + 13)
        for k in range(S):
            if self.curve is not None:
                for j in range(J):
                    self.restJ[k * J + j] = self.point_at(self.joint_s[j] * self.curve_len)
            else:
                acr = (sm.across_min + sm.across_max) * 0.5 if S == 1 else sm.across_min + (sm.across_max - sm.across_min) * (k + 0.5) / S
                bpx = acr * sm.len_across; root = sm.root_at(bpx); tip = sm.tip_at(bpx)
                for j in range(J):
                    self.restJ[k * J + j] = sm.axis_to_local(root + self.joint_s[j] * (tip - root), bpx)
            self.strand_len[k] = max(0.0001, np.sum(np.hypot(*np.diff(self.restJ[k * J:(k + 1) * J], axis=0).T)))
            self.freq[k] = 1 + s.variation * 0.35 * (rng.next_double() * 2 - 1)
            self.phase[k] = rng.next_double() * 100
        self.pos = np.array([mpoint(l2w, p) for p in self.restJ]); self.vel = np.zeros_like(self.pos)
        self.tprev = self.pos.copy(); self.tnow = self.pos.copy(); self.pred = self.pos.copy()
        self.soft = np.zeros(nj); self.fin = np.zeros_like(self.pos); self.jang = np.zeros(nj); self.sang = np.zeros(nj)
        nv = len(sm.rest)
        self.vk0 = np.zeros(nv, int); self.vk1 = np.zeros(nv, int); self.vw = np.zeros(nv)
        span = max(0.0001, sm.across_max - sm.across_min)
        for v in range(nv):
            if S == 1:
                continue
            x = (sm.across[v] - sm.across_min) / span * S - 0.5
            k0 = min(S - 1, max(0, math.floor(x))); k1 = min(S - 1, k0 + 1)
            w = 0.0 if x < 0 else clamp01(x - k0)
            self.vk0[v], self.vk1[v], self.vw[v] = k0, k1, smoothstep(0, 1, w)
        self.rest_angle = angle_of(mvec(l2w, (1, 0)))
        self.prev = l2w.copy(); self.offsets = np.zeros((nv, 2))

    # 中心線(ローカル)への射影: (弧長, 最寄り点)
    def project(self, p):
        c = self.curve; a = c[:-1]; d = c[1:] - a
        L2 = np.maximum(1e-18, (d * d).sum(1))
        t = np.clip(((p - a) * d).sum(1) / L2, 0, 1)
        q = a + d * t[:, None]; dist = np.hypot(*(q - p).T)
        i = int(np.argmin(dist))
        return self.curve_s[i] + t[i] * math.sqrt(L2[i]), q[i]

    def point_at(self, s_):
        return np.array([np.interp(s_, self.curve_s, self.curve[:, 0]), np.interp(s_, self.curve_s, self.curve[:, 1])])

    def joint_weight(self, i):
        return self.s.softness(self.joint_s[i % self.J])

    def step(self, dt, now):
        s = self.s; S, J = self.S, self.J
        if dt <= 0:
            return
        delta = now @ np.linalg.inv(self.prev); g = s.motion_gain
        for i in range(len(self.pos)):
            pc = mpoint(delta, self.pos[i]); vc = mvec(delta, self.vel[i])
            self.pos[i] = pc + (self.pos[i] - pc) * g; self.vel[i] = vc + (self.vel[i] - vc) * g
            tc = mpoint(delta, self.tprev[i]); self.tprev[i] = tc + (self.tprev[i] - tc) * g
        alongW = mvec(now, self.sm.along_dir); acrossW = mvec(now, self.sm.across_dir)
        scale = max(0.0001, np.linalg.norm(alongW))
        tilt = delta_angle(self.rest_angle, angle_of(mvec(now, (1, 0))))
        f_tip = stiffness_to_hz(s.stiffness); f_root = min(MAX_HZ, f_tip * s.root_hardness)
        z0 = damping_to_zeta(s.damping); drag = s.air_drag * 8.0; maxw = 0.0
        for k in range(S):
            rootW = mpoint(now, self.restJ[k * J])
            for j in range(J):
                i = k * J + j
                sf = self.soft[i] = self.joint_weight(i)
                p = mpoint(now, self.restJ[i])
                if j > 0 and s.droop > 0 and tilt != 0:
                    p = rootW + rot2(p - rootW, -tilt * s.droop * sf)
                # そよ風は試験では 0
                self.tnow[i] = p
                f = min(MAX_HZ, (f_root + (f_tip - f_root) * sf) * self.freq[k])
                maxw = max(maxw, f * math.pi * 2)
        steps = int(min(12, max(1, math.ceil(max(dt * 120, dt * maxw / 1.2)))))
        h = dt / steps
        for st in range(steps):
            fr = (st + 1) / steps
            for k in range(S):
                lenW = self.strand_len[k] * scale; maxdev = s.max_swing * lenW; i0 = k * J
                self.pred[i0] = self.tprev[i0] + (self.tnow[i0] - self.tprev[i0]) * fr
                for j in range(1, J):
                    i = i0 + j; sf = self.soft[i]
                    w = min(MAX_HZ, (f_root + (f_tip - f_root) * sf) * self.freq[k]) * math.pi * 2
                    ze = z0 * (1 + ((1 - 0.85 * s.tip_bounce) - 1) * sf)
                    tg = self.tprev[i] + (self.tnow[i] - self.tprev[i]) * fr
                    vt = (self.tnow[i] - self.tprev[i]) / dt
                    a = (tg - self.pos[i]) * (w * w) - (self.vel[i] - vt) * (2 * ze * w) - self.vel[i] * drag
                    self.vel[i] = self.vel[i] + a * h
                    p = self.pos[i] + self.vel[i] * h
                    off = p - tg; lim = maxdev * (0.2 + 0.8 * sf); n = np.linalg.norm(off)
                    if n * n > lim * lim:
                        p = tg + off / n * lim
                    self.pred[i] = p
                for j in range(1, J):
                    i = i0 + j
                    rl = np.linalg.norm(self.tnow[i] - self.tnow[i - 1]); d = self.pred[i] - self.pred[i - 1]; ln = np.linalg.norm(d)
                    self.pred[i] = self.pred[i - 1] + d * (rl / ln) if ln > 1e-7 else self.pred[i - 1] + (self.tnow[i] - self.tnow[i - 1])
                for j in range(J):
                    i = i0 + j
                    self.vel[i] = (self.pred[i] - self.pos[i]) / h; self.pos[i] = self.pred[i].copy()
        self.tprev[:] = self.tnow; self.prev = now.copy()

    def deform_by(self, k, u, rp):
        J = self.J; i0 = k * J
        if u <= 0:
            pr, pc, th = self.restJ[i0], self.fin[i0], self.jang[i0]
        else:
            a = min(math.floor(u), J - 2); f = clamp01(u - a)
            pr = self.restJ[i0 + a] + (self.restJ[i0 + a + 1] - self.restJ[i0 + a]) * f
            pc = self.fin[i0 + a] + (self.fin[i0 + a + 1] - self.fin[i0 + a]) * f
            th = self.jang[i0 + a] + (self.jang[i0 + a + 1] - self.jang[i0 + a]) * f
        return pc + rot2(rp - pr, th)

    def deform(self, now):
        s = self.s; S, J = self.S, self.J; sm = self.sm
        w2l = np.linalg.inv(now); bend = clamp01(s.bend)
        for k in range(S):
            i0 = k * J
            cur = np.array([mpoint(w2l, self.pos[i0 + j]) for j in range(J)])
            r0, rl = self.restJ[i0], self.restJ[i0 + J - 1]; c0, cl = cur[0], cur[-1]
            phi = delta_angle(angle_of(rl - r0), angle_of(cl - c0))
            for j in range(J):
                rigid = c0 + rot2(self.restJ[i0 + j] - r0, phi)
                self.fin[i0 + j] = rigid + (cur[j] - rigid) * bend
            for j in range(J - 1):
                rd = self.restJ[i0 + j + 1] - self.restJ[i0 + j]; cd = self.fin[i0 + j + 1] - self.fin[i0 + j]
                self.sang[i0 + j] = delta_angle(angle_of(rd), angle_of(cd))
            self.jang[i0] = self.sang[i0] * (1 - bend)
            for j in range(1, J - 1):
                self.jang[i0 + j] = (self.sang[i0 + j - 1] + self.sang[i0 + j]) * 0.5
            self.jang[i0 + J - 1] = self.sang[i0 + J - 2]
        s0 = self.joint_s[0]; inv = 1.0 / max(0.0001, 1 - s0)
        for v in range(len(sm.rest)):
            rp = sm.rest[v]; u = (sm.along[v] - s0) * inv * (J - 1)
            a = self.deform_by(self.vk0[v], u, rp); res = a
            if self.vk1[v] != self.vk0[v] and self.vw[v] > 0:
                res = a + (self.deform_by(self.vk1[v], u, rp) - a) * self.vw[v]
            disp = (res - rp) * s.mobility(sm.along[v]) * s.strength
            lim = s.max_swing * sm.length_local; n = np.linalg.norm(disp)
            if n > lim:
                disp = disp / n * lim
            self.offsets[v] = disp
        self.prevent_folds(s.max_swing * sm.length_local)

    def prevent_folds(self, max_off):
        sm = self.sm
        width = sm.cols if sm.along_is_rows else sm.rows; length = sm.rows if sm.along_is_rows else sm.cols
        across = 1 if sm.along_is_rows else sm.cols + 1; along = sm.cols + 1 if sm.along_is_rows else 1
        reverse = self.s.root_side in (TOP, RIGHT)
        start = length * along if reverse else 0
        if reverse:
            along = -along
        o = self.offsets; largest = 0.0

        def lim(v, nb, L):
            p = o[nb]; o[v, 0] = min(p[0] + L, max(p[0] - L, o[v, 0])); o[v, 1] = min(p[1] + L, max(p[1] - L, o[v, 1]))
        for row in range(length + 1):
            center = start + (width // 2) * across; end = start + width * across
            v = center - across
            while v >= start:
                lim(v, v + across, self.across_limit); v -= across
            v = center + across
            while v <= end:
                lim(v, v - across, self.across_limit); v += across
            v = start
            while v <= end:
                if row > 0:
                    lim(v, v - along, self.along_limit)
                largest = max(largest, float(o[v] @ o[v])); v += across
            start += along
        sc = max_off / math.sqrt(largest) if largest > max_off * max_off else 1.0
        sm.deformed = sm.rest + o * sc

    def update(self, dt, now):
        if dt > 0.1:
            self.pos = np.array([mpoint(now, p) for p in self.restJ]); self.vel[:] = 0; self.tprev = self.pos.copy(); self.prev = now.copy()
        else:
            self.step(dt, now)
        self.deform(now)
        return self.sm.deformed


# ---------------------------------------------------------------- LDSwayBend(旧方式)
class SwayBend:
    def __init__(self, alpha, l2w, anchor_local=None, grid=24, segments=4, strength=1.0, speed=1.0, softness=1.0,
                 idle_deg=0.0, idle_seconds=3.2, gravity_follow=0.7, inertia=40.0, max_deg=12.0, stiffness=40.0,
                 damping=6.0, curve=1.6, flare=0.0, twist=0.0, length=0.0, ppu=100.0):
        h, w = np.asarray(alpha).shape
        self.name = 'LDSwayBend'
        self.cfg = dict(strength=strength, speed=speed, softness=softness, idle=idle_deg, idle_s=idle_seconds, grav=gravity_follow,
                        inertia=inertia, maxdeg=max_deg, k=stiffness, c=damping, curve=curve, flare=flare, twist=twist, length=length)
        n = grid + 1; self.grid = grid
        pv = (w / 2.0, h / 2.0)
        self.rest = np.array([[(x / grid * w - pv[0]) / ppu, (y / grid * h - pv[1]) / ppu] for y in range(n) for x in range(n)])
        self.min_y, self.max_y = self.rest[:, 1].min(), self.rest[:, 1].max()
        tris = []
        for y in range(grid):
            for x in range(grid):
                i = y * n + x; tris += [(i, i + n, i + 1), (i + 1, i + n, i + n + 1)]
        self.tris = np.array(tris, int)
        self.anchor = np.array(anchor_local) if anchor_local is not None else np.array([0.0, self.max_y])
        self.ang = self.vel = 0.0; self.prev_pos = l2w[:2, 2].copy(); self.prev_vel = np.zeros(2)
        self.n = max(1, segments); self.seg = np.zeros(self.n); self.segv = np.zeros(self.n)
        self.t = 0.0; self.deformed = self.rest.copy()

    def update(self, dt, now):
        c = self.cfg
        dt = min(0.05, max(0.0001, dt)); self.t += dt
        pos = now[:2, 2]; v = (pos - self.prev_pos) / dt; acc = (v - self.prev_vel) / dt
        self.prev_pos = pos.copy(); self.prev_vel = v
        rot = delta_angle(0.0, angle_of(mvec(now, (1, 0))))
        idle = 0.0
        target = -rot * c['grav'] + idle
        accL = np.linalg.inv(now[:2, :2]) @ acc
        push = accL[0] * c['inertia'] * c['strength'] * 0.02
        ks, cs = c['k'] * c['speed'] ** 2, c['c'] * c['speed']; mx = c['maxdeg'] * max(0.3, c['strength'])
        a = -ks * (self.ang - target) - cs * self.vel - push
        self.vel += a * dt; self.ang += self.vel * dt; self.ang = min(mx, max(-mx, self.ang))
        n = self.n; self.seg[0] = self.ang
        sf = clamp01(c['softness'] * 0.3); soft = 1 + (0.18 - 1) * sf
        for j in range(1, n):
            kj, cj = ks * soft * 2.2, cs * math.sqrt(soft) * 1.2
            aj = -kj * (self.seg[j] - self.seg[j - 1]) - cj * self.segv[j] - push * sf * 0.5 * j / n
            self.segv[j] += aj * dt; self.seg[j] += self.segv[j] * dt; self.seg[j] = min(mx * 1.6, max(-mx * 1.6, self.seg[j]))
        an = self.anchor
        ln = c['length'] if c['length'] > 0 else max(0.01, an[1] - self.min_y)
        out = self.rest.copy()
        for i, b in enumerate(self.rest):
            d = an[1] - b[1]
            if d <= 0:
                continue
            k = clamp01(d / ln) ** c['curve']
            f = clamp01(d / ln) * (n - 1); i0 = min(n - 1, int(f)); i1 = min(n - 1, i0 + 1)
            r = math.radians(self.seg[i0] + (self.seg[i1] - self.seg[i0]) * (f - i0)) * k
            dx = b[0] - an[0]
            x = an[0] + dx * (1 + (math.cos(r) - 1) * c['twist']) + d * math.sin(r)
            y = an[1] - d * math.cos(r) + dx * math.sin(r) * c['twist']
            x += dx * abs(r) * c['flare'] * np.sign(dx * r)
            out[i] = (x, y)
        self.deformed = out
        return out
