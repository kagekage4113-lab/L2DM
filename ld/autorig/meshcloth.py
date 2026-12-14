"""つまめる布(網目の布)。Unity の LDMeshCloth.cs と同じ計算を Python に写したもの(確かめる用)。

今の OpenekoCloth は、網の点がそれぞれ「元の形へ戻るばね(行き過ぎて戻る)」で引かれ、つまむと全体に速さを
足すだけなので、触るとプリンのように全体がぷるんと揺れる。ここでは次のようにする:

  1) 絵の上の四角い網(透明なマスは使わない)の点どうしを、縦横・ななめ・1 つとばしでつなぐ。
     つなぎは「元の長さより伸びない」だけを守る(縮むのは自由 = 布はたるむ・寄る)。
     縮みを許すので、どこから動かしても元の形へまっすぐ戻れる(途中で折れたまま固まる形が無い)。
  2) 点を動かすのは、重さ・体の動きの反動・指 と、元の形へ戻る「行き過ぎないばね」(臨界より強く止める)。
  3) 腰(肩)の固定線より上は体と一緒に動く。固定線の下は、少しの幅でなじませる。
  4) 固定点からの「引きひも」: 自由な点は、同じ絵のかたまりの固定点から、元の距離より遠くへは垂れない。
  5) つまむ: いちばん近い点を指に合わせ、まわりの点(指の腹の広さ。絵の幅に対する割合)も距離に応じて
     指について来る。裾をつまんで上げると、裾が弧を描いて持ち上がり、上の布は寄ってたるむ。
  6) 透明なすき間をはさんだ別の絵のかたまり(左右に分かれたケープなど)どうしはつながない。
  7) 描く順番: 元より上へ持ち上がった三角形ほど手前に描く(めくれた裾が上に来る)。

キャラ名や部品名では分けない。固定線と中心の x は、形の解析(skirt.py / shoulder.py)の結果を JSON で渡す。
座標は部品のローカル(Unity と同じ、上が +Y。100px = 1)。つなぎの直し方は、左右の順番で結果が変わらない
ように、すべてのつなぎを同時に直して平均する(Jacobi)。
"""
import math

import numpy as np

VERSION = 1


class Settings:
    """Inspector で触れる値(LDMeshCloth.cs と同じ名前・同じ初期値)。"""

    def __init__(self):
        self.gravity = 25.0           # 重さ(下へ引く強さ。ローカル単位/秒²。100px = 1)
        self.motion_gain = 1.0        # 体の動きの伝わり方(1 = 物理どおり。0 = 体にぴったりついて行く)
        self.air_drag = 2.5           # 空気の抵抗(1 秒あたり。大きいほど、ふわっと・すぐ止まる)
        self.wind = 2.0               # 風の強さ(横へ押す強さ。ローカル単位/秒²。0 = 風なし)
        self.wind_speed = 1.0         # 風の移り変わりの速さ(1 = ふつう)
        self.wind_wave = 1.5          # 風の波の細かさ(絵の幅にいくつ波があるか。大きいほど裾が細かく波打つ)
        self.stretch = 1.0            # 縦横の伸びにくさ(1 = 伸びない)
        self.shear = 0.5              # ななめの伸びにくさ
        self.bend = 0.08              # 1 つとばしの伸びにくさ(折れ目の付きにくさ)
        self.tether = 1.0             # 固定点からの引きひも(1 = 元の距離より遠くへは垂れない。0 = 使わない)
        self.restore_seconds = 1.0    # 元の形へ戻る速さ(秒。0 = 戻さない)
        self.restore_damping = 1.2    # 元の形へ戻るときの止まり方(1 以上 = 行き過ぎない。プリンのように揺れない)
        self.grab_radius = 0.4        # つまんだ時に一緒に上がる横の広さ(絵の幅に対する割合)。上の布へは、なだらかに縮めて配る
        self.lift_follow = 0.1        # つまんだ時の形へ寄せる強さ(1 回の計算ごと。大きいほど形が固く、小さいほど布まかせ)
        self.pin_fade = 0.06          # 固定線の下で、固定から自由へなじませる幅(絵の高さに対する割合)
        self.settle_seconds = 2.0     # 作った直後に、重さで落ち着かせる時間(秒)。落ち着いた形を「描いた形」として見せる
        self.settle_max_seconds = 10.0  # 落ち着かせる時間の上限(秒)。settle_seconds の後も、まだ動いていれば止まるまで続ける
        self.settle_speed = 0.005     # 落ち着いたとみなす速さ(ローカル単位/秒)。止まり切らないまま「描いた形」にすると、動かし始めに垂れて戻る
        self.substeps = 10            # 1 フレームを何回に分けて計算するか
        self.iterations = 6           # つなぎを直すくり返し回数
        self.relax = 1.5              # 直しの強め(1〜1.9。大きいほど早く伸びが消える)
        self.max_speed = 40.0         # 点の速さの上限(ローカル単位/秒。暴れ防止)
        self.quiet_speed = 0.05       # この速さ(ローカル単位/秒)より遅い状態が続いたら「止まった」とみなす
        self.quiet_seconds = 0.3      # 止まったとみなすまでの時間(秒)
        self.snap_seconds = 0.4       # 止まった後、描いた形へすべるように戻る速さ(秒。計算の小さな行き詰まりを残さない)
        self.alpha_threshold = 0.1    # 不透明とみなす境目
        # 脚との接触(試作。既定はオフ。オフ・脚のデータが無いときは今まで通りの計算)
        self.leg_contact = False      # 脚との接触: 布の横の端が、脚の外側の縁より内へ入らないようにする
        self.contact_strength = 0.7   # 強さ(1 回の直しで、入り込んだ分のどれだけを押し戻すか)
        self.contact_margin = 0.03    # 余白(脚の縁から布までのすき間。ローカル単位。100px = 1)。描いた形がこれより近い所は、描いた形のすき間まで
        self.contact_friction = 0.15  # 摩擦(脚に触れている点の、縦の速さを減らす割合)
        self.contact_max_speed = 6.0  # 押し戻す速さの上限(ローカル単位/秒。100px = 1。fps によらない。強い動きのときは一時的に入り込んでよい)
        self.contact_give_stretch = 0.05  # 伸びでゆるめる境目(布の縦横のつなぎがこの割合まで伸びた所は、接触で押さない)
        self.pinch_relax = 0.9        # つまみ中の緩和(つまんだ所の近くで、接触を弱める割合)
        self.pinch_relax_seconds = 0.3  # 離した後、接触を元の強さへ戻す時間(秒)
        self.show_contact = False     # 判定を表示(図・シーンビューに脚の縁と、触れている点を描く)
        self.min_part_share = 0.02    # これより小さい絵のかたまり(全体の画素に対する割合)は、かたまりとして数えない


def label_parts(mask, min_share=0.02):
    """絵のかたまり(上下左右でつながった不透明な画素)に番号をつける。小さすぎるかたまりは -1。
    Unity でも同じ手順(上の行から、左から順に、4 方向の塗りつぶし)。mask は上が行 0。"""
    H, W = mask.shape
    lab = np.full((H, W), -1, np.int32)
    sizes = []
    for y0 in range(H):
        for x0 in np.flatnonzero(mask[y0] & (lab[y0] < 0)):
            if lab[y0, x0] >= 0:
                continue
            k = len(sizes); n = 0
            stack = [(y0, int(x0))]; lab[y0, x0] = k
            while stack:
                y, x = stack.pop(); n += 1
                for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and lab[yy, xx] < 0:
                        lab[yy, xx] = k; stack.append((yy, xx))
            sizes.append(n)
    total = max(1, sum(sizes))
    small = [k for k, n in enumerate(sizes) if n < min_share * total]
    if small:
        lab[np.isin(lab, small)] = -1
    return lab


def _smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / max(1e-9, e1 - e0)))
    return t * t * (3 - 2 * t)


class MeshCloth:
    def __init__(self, sm, center_x_img, fixed_lines, settings=None):
        """sm: unity_port.SpriteMesh(上が根元、四角い網)。center_x_img: 体の中心の x(画像 px。今は図と記録だけに使う)。
        fixed_lines: 固定線のリスト。各線は (K, 2) の画像 px(左上原点・下が +Y)。線より上は固定。
        空なら sm.along(根元からの割合)が 0.06 以下を固定にする。"""
        self.s = s = settings or Settings()
        self.sm = sm
        W, H = sm.w, sm.h
        C, R = sm.cols, sm.rows
        n = (C + 1) * (R + 1)
        self.n = n
        self.center_x_img = float(center_x_img)
        # 点の画像 px(左上原点)
        self.img = np.zeros((n, 2))
        for j in range(R + 1):
            for i in range(C + 1):
                self.img[sm.index(i, j)] = (W * i / C, H - H * j / R)
        # 描くマス(三角形)と、使う点。マスは三角形 2 枚ずつ(最初の頂点 = マスの左下)
        self.tris = np.asarray(sm.tris, int).reshape(-1, 3)
        active = np.zeros(n, bool)
        active[self.tris.ravel()] = True
        self.active = active
        cells = []
        for t in range(0, len(self.tris), 2):
            a = int(self.tris[t, 0])
            cells.append((a % (C + 1), a // (C + 1)))
        self.cells = cells
        rest = np.asarray(sm.rest, float)[:, :2].copy()
        self.rest = rest
        # 固定の重み(1 = 固定、0 = 自由)
        fade = max(1e-6, s.pin_fade * H)
        pin = np.zeros(n)
        lines = []
        for L in fixed_lines or []:
            L = np.asarray(L, float)
            lines.append(L[np.argsort(L[:, 0], kind='stable')])
        if lines:
            for v in range(n):
                x, y = self.img[v]
                best = None
                for L in lines:
                    if x < L[0, 0] - 1e-6 or x > L[-1, 0] + 1e-6:
                        continue
                    d = y - float(np.interp(x, L[:, 0], L[:, 1]))
                    best = d if best is None else min(best, d)
                if best is None:
                    continue
                pin[v] = 1.0 if best <= 0 else 1.0 - _smoothstep(0.0, fade, best)
        else:
            for v in range(n):
                t = sm.along[v]
                pin[v] = 1.0 if t <= 0.06 else 1.0 - _smoothstep(0.06, 0.21, t)
        pin[~active] = 1.0                                     # 描かない点は体と一緒に動く
        self.pin = pin
        self.inv = 1.0 - pin
        # 絵のかたまりの番号(点ごと): 点のまわり(マス 1 つ分)でいちばん近い不透明な画素のかたまり
        thr = max(1, min(254, int(round(s.alpha_threshold * 255))))
        lab = label_parts(np.asarray(sm.pix, np.uint8)[::-1] >= thr, s.min_part_share)
        rx, ry = W / C, H / R
        vlab = np.full(n, -1)
        for v in np.flatnonzero(active):
            x, y = self.img[v]
            xa, xb = max(0, int(x - rx)), min(W, int(x + rx) + 1)
            ya, yb = max(0, int(y - ry)), min(H, int(y + ry) + 1)
            win = lab[ya:yb, xa:xb]
            ys, xs = np.nonzero(win >= 0)
            if ys.size:
                d = (xs + xa + 0.5 - x) ** 2 + (ys + ya + 0.5 - y) ** 2
                k = int(np.argmin(d))
                vlab[v] = win[ys[k], xs[k]]
        self.vlab = vlab
        # つなぎ(a < b、kind 0 = 縦横、1 = ななめ、2 = 1 つとばし)。別のかたまりどうしはつながない
        cellset = set(cells)
        keys = set()

        def add(a, b, k):
            if vlab[a] >= 0 and vlab[b] >= 0 and vlab[a] != vlab[b]:
                return
            keys.add((min(a, b), max(a, b), k))
        for (i, j) in cells:
            a, b, c, d = sm.index(i, j), sm.index(i + 1, j), sm.index(i, j + 1), sm.index(i + 1, j + 1)
            add(a, b, 0); add(c, d, 0); add(a, c, 0); add(b, d, 0)
            add(a, d, 1); add(b, c, 1)
        for (i, j) in cells:
            if (i + 1, j) in cellset:
                add(sm.index(i, j), sm.index(i + 2, j), 2); add(sm.index(i, j + 1), sm.index(i + 2, j + 1), 2)
            if (i, j + 1) in cellset:
                add(sm.index(i, j), sm.index(i, j + 2), 2); add(sm.index(i + 1, j), sm.index(i + 1, j + 2), 2)
        links = sorted(keys)
        self.links = np.array([(a, b) for a, b, _ in links], int).reshape(-1, 2)
        self.kind = np.array([k for _, _, k in links], int)
        self.rest_len = np.linalg.norm(rest[self.links[:, 1]] - rest[self.links[:, 0]], axis=1)
        # 引きひも: 自由な点ごとに、同じかたまりの固定点のうち、同じ列(無ければいちばん近い)の点へ。
        # 同じ距離の点が複数あれば全部へ(左右反転しても同じになるように)
        fixed_idx = np.flatnonzero(active & (pin >= 1.0))
        tv, tt, tl = [], [], []
        for v in range(n):
            if not active[v] or pin[v] >= 1.0 or fixed_idx.size == 0:
                continue
            pool = fixed_idx
            if vlab[v] >= 0:
                same = pool[vlab[pool] == vlab[v]]
                if same.size:
                    pool = same
            col = pool[(pool % (C + 1)) == (v % (C + 1))]
            cand = col if col.size else pool
            d = np.linalg.norm(rest[cand] - rest[v], axis=1)
            for k in np.flatnonzero(d <= d.min() + 1e-9):
                tv.append(v); tt.append(int(cand[k])); tl.append(float(d[k]))
        self.tether_v = np.array(tv, int); self.tether_t = np.array(tt, int); self.tether_len = np.array(tl)
        self.length_local = max(1e-4, float(rest[active, 1].max() - rest[active, 1].min())) if active.any() else 1e-4
        self._follow_prep(thr)
        # 状態
        self.grab = -1; self.grab_xy = None; self.grab_w = None
        self.quiet_time = 0.0; self.speed = 0.0
        self.time = 0.0
        self.xn = self.img[:, 0] / max(1.0, W)                  # 横の位置(0〜1。風の波に使う)
        self.home = rest.copy()
        self.p = rest.copy(); self.q = rest.copy()
        self._settling = True
        n0 = int(round(max(0.0, s.settle_seconds) * 60))
        n1 = max(n0, int(round(max(0.0, s.settle_max_seconds) * 60)))
        for f in range(n1):
            self.step(1 / 60)
            if f + 1 >= n0 and self.speed < s.settle_speed:
                break
        self.settle_frames = f + 1 if n1 > 0 else 0
        self._settling = False
        self.home = self.p.copy()
        self.reset()

    # ---- 脚との接触(試作)
    def set_legs(self, legs):
        """legs: 脚ごとの dict(y[], left[], right[])。この部品の画像ローカル px(左上原点・下が +Y。y は小さい順)。
        行ごとの、脚の左右の縁。画面左の脚は左の縁、右の脚は右の縁が「外側の縁」。
        描いた形で外側の縁より外にある自由な点だけを、接触する点にする(脚の上・脚の間の布は押さない)。"""
        self.contact_v = np.zeros(0, int)
        self.legs_local = []
        if not legs or len(legs) != 2:
            return 0
        sm = self.sm
        a, b = sm.index(0, 0), sm.index(sm.cols, sm.rows)
        ix0, iy0 = self.img[a]; ix1, iy1 = self.img[b]
        rx0, ry0 = self.rest[a]; rx1, ry1 = self.rest[b]
        fx = (rx1 - rx0) / (ix1 - ix0); fy = (ry1 - ry0) / (iy1 - iy0)
        self._img2loc = (rx0, ix0, fx, ry0, iy0, fy)
        V, side, leg, gap = [], [], [], []
        for k, L in enumerate(legs):
            yi = np.asarray(L['y'], float)
            outer = np.asarray(L['left'] if k == 0 else L['right'], float)
            ly = ry0 + (yi - iy0) * fy; lx = rx0 + (outer - ix0) * fx
            o = np.argsort(ly)                              # np.interp は小さい順
            self.legs_local.append((ly[o], lx[o]))
            sd = -1 if k == 0 else 1
            for v in np.flatnonzero(self.active & (self.inv > 0)):
                x, y = self.img[v]
                if y < yi[0] or y > yi[-1]:
                    continue
                e = float(np.interp(y, yi, outer))
                d = (x - e) * sd                             # 外側へ何 px
                if d > 0:
                    V.append(v); side.append(sd); leg.append(k); gap.append(d * abs(fx))
        self.contact_give = np.ones(len(V))
        self.contact_v = np.array(V, int); self.contact_side = np.array(side, float)
        self.contact_leg = np.array(leg, int); self.contact_rest_gap = np.array(gap, float)
        self.relax_state = 0.0; self.relax_w = np.zeros(self.n)
        return len(V)

    def _contact_on(self):
        return self.s.leg_contact and not self._settling and getattr(self, 'contact_v', np.zeros(0)).size > 0

    def contact_over(self, p=None):
        """接触する点ごとの、脚の外側の縁(+ 余白)より内へ入り込んだ長さ(ローカル。入っていなければ負)。"""
        p = self.p if p is None else p
        v = self.contact_v
        S = self.rest[v] + (p[v] - self.home[v])
        e = np.empty(len(v))
        for k, (ly, lx) in enumerate(self.legs_local):
            m = self.contact_leg == k
            e[m] = np.interp(S[m, 1], ly, lx)
        gap = np.minimum(self.s.contact_margin, self.contact_rest_gap)
        return gap - self.contact_side * (S[:, 0] - e)

    def _contact(self, h):
        """入り込んだ点を、外へ押し戻す(強さの割合。1 回の上限 = 押し戻す速さの上限 × h)。つまんだ所の近く・布が伸びている所は弱める。"""
        s = self.s
        over = self.contact_over()
        m = over > 0
        if not m.any():
            return
        v = self.contact_v[m]
        k = s.contact_strength * (1.0 - s.pinch_relax * self.relax_w[v] * self.relax_state) * self.contact_give[m]
        push = np.minimum(over[m] * np.clip(k, 0.0, 1.0), s.contact_max_speed * h)
        self.p[v, 0] += self.contact_side[m] * push

    def _contact_give(self):
        """布のつなぎ(縦横)が伸びている所の点は、次の計算で接触をゆるめる(つなぎ・固定が先。布を伸ばしてまで押さない)。
        伸びが「伸びでゆるめる境目」の 4 割までは 1、境目で 0。"""
        s = self.s
        lim = max(1e-6, s.contact_give_stretch)
        m = self.kind == 0
        a, b = self.links[m, 0], self.links[m, 1]
        st = np.linalg.norm(self.p[b] - self.p[a], axis=1) / np.maximum(1e-9, self.rest_len[m]) - 1.0
        mx = np.zeros(self.n)
        np.maximum.at(mx, a, st); np.maximum.at(mx, b, st)
        t = np.clip((mx[self.contact_v] - 0.4 * lim) / (0.6 * lim), 0.0, 1.0)
        self.contact_give = 1.0 - t * t * (3 - 2 * t)

    def _contact_friction(self):
        s = self.s
        if s.contact_friction <= 0:
            return
        m = self.contact_over() > -1e-6
        v = self.contact_v[m]
        self.q[v, 1] += (self.p[v, 1] - self.q[v, 1]) * min(1.0, s.contact_friction)

    # ---- 見せる位置: 描いた形 + (今 − 落ち着いた形)。止まっていれば描いた形のまま
    def shown(self):
        return self.rest + (self.p - self.home)

    def reset(self):
        self.p = self.home.copy(); self.q = self.home.copy()
        if getattr(self, 'contact_v', np.zeros(0)).size:
            self.contact_give = np.ones(len(self.contact_v)); self.relax_state = 0.0
        self.grab = -1; self.grab_xy = None; self.quiet_time = 0.0

    # ---- つまむ
    def grab_nearest(self, xy_local, reach):
        d = np.linalg.norm(self.shown() - np.asarray(xy_local, float), axis=1)
        d[self.inv <= 1e-6] = np.inf
        v = int(np.argmin(d))
        if not np.isfinite(d[v]) or d[v] > reach:
            return -1
        self.grab = v
        # 持ち上げる形: 横は指から離れるほどなだらかに減り、縦は固定点(腰)からの近さに比べて減る。
        # 裾を上げた分を上の布へ少しずつ縮めて配るので、網が押しつぶされて裏返らない
        n = len(self.rest)
        dfix = np.full(n, np.inf)
        if self.tether_v.size:
            np.minimum.at(dfix, self.tether_v, self.tether_len)
        dfix[~np.isfinite(dfix)] = 0.0
        ramp = np.clip(dfix / dfix[v], 0.0, 1.0) if dfix[v] > 1e-9 else np.ones(n)
        Rx = max(1e-6, self.s.grab_radius * self.sm.w / self.sm.ppu)
        t = np.clip(np.abs(self.rest[:, 0] - self.rest[v, 0]) / Rx, 0.0, 1.0)
        w = ramp * (1.0 - t * t * (3 - 2 * t)) * (self.inv > 0)
        w[v] = 1.0
        self.grab_w = w
        if getattr(self, 'contact_v', np.zeros(0)).size:
            self.relax_w = w.copy(); self.relax_state = 1.0
        self.grab_base = self.p.copy()
        self.grab_start = self.p[v].copy()
        self.move_grab(self.shown()[v])
        return v

    def move_grab(self, xy_local):
        """指の位置(見えている位置で)。"""
        if self.grab >= 0:
            self.grab_xy = np.asarray(xy_local, float) - (self.rest[self.grab] - self.home[self.grab])
            self.quiet_time = 0.0

    def release(self):
        self.grab = -1; self.grab_xy = None

    def _hold(self):
        """持ち上げる形へ少し寄せる(1 回の計算ごとに 1 度)。つまんだ点は指の位置。"""
        if self.grab < 0:
            return
        tgt = self.grab_base + self.grab_w[:, None] * (self.grab_xy - self.grab_start)
        k = np.clip(self.grab_w * self.s.lift_follow, 0.0, 1.0) * self.inv
        self.p += (tgt - self.p) * k[:, None]
        self.p[self.grab] = self.grab_xy

    def _hold_point(self):
        """つなぎを直すたびに、つまんだ点だけ指の位置へ戻す。"""
        if self.grab >= 0:
            self.p[self.grab] = self.grab_xy

    # ---- つなぎを直す(Jacobi。伸びた時だけ。平均の数え方は伸び縮みで変えない)
    def _project(self):
        s = self.s
        p = self.p
        a, b = self.links[:, 0], self.links[:, 1]
        wa, wb = self.inv[a], self.inv[b]
        k = np.where(self.kind == 0, s.stretch, np.where(self.kind == 1, s.shear, s.bend))
        d = p[b] - p[a]
        L = np.linalg.norm(d, axis=1)
        ws = wa + wb
        use = (L > 1e-9) & (ws > 0) & (k > 0)
        on = use & (L > self.rest_len)
        c = np.zeros_like(L)
        c[on] = (L[on] - self.rest_len[on]) / L[on] * k[on] / ws[on]
        corr = d * c[:, None]
        acc = np.zeros_like(p); cnt = np.zeros(len(p))
        np.add.at(acc, a, corr * wa[:, None]); np.add.at(acc, b, -corr * wb[:, None])
        np.add.at(cnt, a, (use & (wa > 0)).astype(float)); np.add.at(cnt, b, (use & (wb > 0)).astype(float))
        m = cnt > 0
        p[m] += acc[m] / cnt[m, None] * s.relax
        if s.tether > 0 and self.tether_v.size:
            v, t = self.tether_v, self.tether_t
            d = p[v] - p[t]
            L = np.linalg.norm(d, axis=1)
            lim = self.tether_len * (2.0 - s.tether) if s.tether < 1 else self.tether_len
            over = L > lim
            corr = np.zeros((len(v), 2))
            corr[over] = -d[over] * ((L[over] - lim[over]) / L[over])[:, None]
            acc = np.zeros_like(p); cnt = np.zeros(len(p))
            np.add.at(acc, v, corr); np.add.at(cnt, v, 1.0)
            m = cnt > 0
            p[m] += acc[m] / cnt[m, None]
        self._hold_point()

    def step(self, dt, delta=None, gravity_dir=(0.0, -1.0)):
        """dt 秒すすめる。delta: 前のフレームのローカル → 今のローカル(2x3。体が動いた分、点を世界に残す)。
        gravity_dir: 世界の下向きを、今のローカルで表した単位ベクトル。"""
        s = self.s
        if dt <= 0:
            return
        if dt > 0.1:
            dt = 0.1
        if getattr(self, 'contact_v', np.zeros(0)).size and self.grab < 0 and self.relax_state > 0:
            # 離した後、つまみ中に弱めた接触を、なめらかに元の強さへ戻す
            self.relax_state *= math.exp(-dt / max(1e-6, s.pinch_relax_seconds))
        inv = self.inv
        if delta is not None:
            M = np.asarray(delta, float)
            for arr in (self.p, self.q):
                moved = arr @ M[:, :2].T + M[:, 2]
                arr += (moved - arr) * (s.motion_gain * inv)[:, None]
        windy = s.wind > 0 and not self._settling
        if windy:
            self.time += dt
        if not windy and not self._settling and delta is None and self.grab < 0 and self.quiet_time >= s.quiet_seconds and s.snap_seconds > 0:
            # 止まっている: 落ち着いた形へ、揺らさずにすべらせる(つなぎの計算はしない。落ち着いた形はつなぎを満たしている)
            self.p += (self.home - self.p) * (1.0 - math.exp(-dt / s.snap_seconds))
            self.q = self.p.copy()
            return
        S = max(1, int(s.substeps)); h = dt / S
        gd = np.array(gravity_dir, float)
        g = gd * s.gravity
        if windy:
            # 風: 重さと直角(横)に押す。ゆっくり左右に変わる強さ + 横に流れる細かい波
            t = self.time * s.wind_speed
            base = 0.6 * math.sin(2 * math.pi * 0.21 * t) + 0.4 * math.sin(2 * math.pi * 0.53 * t + 1.1)
            wave = 0.5 * np.sin(2 * math.pi * (1.3 * t - s.wind_wave * self.xn))
            side = np.array([-gd[1], gd[0]])
            g = g[None, :] + (s.wind * (base + wave))[:, None] * side[None, :]
        keep = math.exp(-s.air_drag * h)
        om = (1.0 / s.restore_seconds) if (s.restore_seconds > 0 and not self._settling) else 0.0
        vk = 1.0 / (1.0 + 2.0 * s.restore_damping * om * h)
        vmax = s.max_speed * h
        pin = self.pin
        for _ in range(S):
            v = (self.p - self.q) * keep
            if om > 0:
                v = v * vk - (self.p - self.home) * (om * om * h * h)
            sp = np.linalg.norm(v, axis=1)
            big = sp > vmax
            v[big] *= (vmax / sp[big])[:, None]
            self.q = self.p.copy()
            self.p = self.p + (v + g * h * h) * inv[:, None]
            self._hold()
            contact = self._contact_on()
            for _ in range(max(1, int(s.iterations))):
                if contact:
                    self._contact(h)
                self._project()
            if contact:
                self._contact_friction()
                self._contact_give()
            self.p += (self.rest - self.p) * pin[:, None]
            self.q += (self.rest - self.q) * pin[:, None]
        sp = float(np.abs(self.p - self.q).max()) / h
        self.speed = sp
        moving = windy or delta is not None or self.grab >= 0 or sp > s.quiet_speed
        self.quiet_time = 0.0 if moving else self.quiet_time + dt

    # ---- ほかの絵(落ち影・裏地)を布の動きに合わせる(Unity の LDMeshCloth.DisplacementAt と同じ)
    def _follow_prep(self, thr):
        """列(画素)ごとの裾(いちばん下の不透明な画素の真ん中。下から測る px)と、絵の無い列が使う近い列、
        描かない点が使う代わりの点(同じ列のいちばん近い使う点。無ければいちばん近い使う点)。"""
        sm = self.sm
        pix = np.asarray(sm.pix)                               # 下が行 0
        W = sm.w
        has = pix >= thr
        hem = np.full(W, -1.0)
        for c in range(W):
            ys = np.flatnonzero(has[:, c])
            if ys.size:
                hem[c] = ys[0] + 0.5
        cols = np.flatnonzero(hem >= 0)
        near = np.full(W, -1, int)
        if cols.size:
            for c in range(W):
                k = int(np.argmin(np.abs(cols - c)))           # 同じ距離なら左(小さい方)
                near[c] = cols[k]
        self.hem_py, self.hem_col = hem, near
        C, R = sm.cols, sm.rows
        proxy = np.arange(self.n)
        act = np.flatnonzero(self.active)
        for v in range(self.n):
            if self.active[v] or act.size == 0:
                continue
            i, j = v % (C + 1), v // (C + 1)
            same = act[(act % (C + 1)) == i]
            if same.size:
                dj = np.abs(same // (C + 1) - j)
                proxy[v] = int(same[np.lexsort((same // (C + 1), dj))[0]])   # 近い順、同じなら下(裾の側)
            else:
                d = np.linalg.norm(self.rest[act] - self.rest[v], axis=1)
                proxy[v] = int(act[np.argmin(d)])
        self.proxy = proxy

    def displacement_at(self, local, shown=None):
        """部品のローカル座標の点が、今どれだけ動いたか(ローカル)。裾より下の点は真上の裾の点の動き、
        絵の左右の外は、いちばん近い絵のある列の裾の動き。止まっていれば 0。"""
        sm = self.sm
        C, R = sm.cols, sm.rows
        W, H = float(sm.w), float(sm.h)
        S = self.shown() if shown is None else shown
        off = S - self.rest
        r0, r1 = self.rest[sm.index(0, 0)], self.rest[sm.index(C, R)]
        fx = (local[0] - r0[0]) / (r1[0] - r0[0])
        fy = (local[1] - r0[1]) / (r1[1] - r0[1])
        fx = min(1.0, max(0.0, fx))
        c = min(sm.w - 1, max(0, int(fx * W)))
        k = int(self.hem_col[c])
        if k >= 0:
            if k != c:
                fx = (k + 0.5) / W
            fy = max(fy, self.hem_py[k] / H)
        fy = min(1.0, max(0.0, fy))
        x, y = fx * C, fy * R
        i, j = min(int(x), C - 1), min(int(y), R - 1)
        u, v = x - i, y - j
        a, b = self.proxy[sm.index(i, j)], self.proxy[sm.index(i + 1, j)]
        cc, d = self.proxy[sm.index(i, j + 1)], self.proxy[sm.index(i + 1, j + 1)]
        if u + v <= 1.0:
            return off[a] * (1 - u - v) + off[b] * u + off[cc] * v
        return off[d] * (u + v - 1) + off[cc] * (1 - u) + off[b] * (1 - v)

    def draw_order(self):
        """描く順番: 元より上へ持ち上がった三角形ほど手前(後に描く)。同じなら元の順番。"""
        up = np.maximum(0.0, self.shown()[:, 1] - self.rest[:, 1])
        k = up[self.tris].mean(1)
        return self.tris[np.argsort(k, kind='stable')]

    def stretch_max(self, kinds=(0,)):
        """縦横のつなぎの、いちばん伸びた割合(縮みは数えない)。"""
        m = np.isin(self.kind, kinds)
        L = np.linalg.norm(self.p[self.links[m, 1]] - self.p[self.links[m, 0]], axis=1)
        return float(np.max(L / np.maximum(1e-9, self.rest_len[m]) - 1).clip(0)) if m.any() else 0.0


# ---------------------------------------------------------------- 後ろの布(体を囲むスカートの、脚の奥の側)
TIE_SHARE = 0.18     # 横の端を前の布に合わせる幅(その行の布の幅に対する割合)。LDMeshCloth.cs の tieShare と同じ


def tie_weights(back, share=TIE_SHARE):
    """後ろの布の点ごとの、前の布に合わせる強さ。行ごとに、その行の絵の左右の端ほど強い(1)、内側は 0。固定点は 0。"""
    R, act = back.rest, back.active
    C = back.sm.cols + 1
    w = np.zeros(len(R))
    for j in range(back.sm.rows + 1):
        idx = [v for v in range(j * C, j * C + C) if act[v]]
        if not idx:
            continue
        xs = R[idx, 0]
        lo, hi = xs.min(), xs.max()
        span = max(1e-6, hi - lo)
        for v in idx:
            t = min(1.0, min(R[v, 0] - lo, hi - R[v, 0]) / max(1e-9, share * span))
            w[v] = 1 - t * t * (3 - 2 * t)
    return w * (back.inv > 0)


class Tie:
    """後ろの布(脚の奥)の左右の端を、前の布の動きに合わせる(布が体を囲んでいるので、横の端は前と後ろでつながっている)。
    真ん中は前の布とは別に揺れる。毎フレーム: 前の布.step → apply → 後ろの布.step(LDMeshCloth.cs も同じ順)。
    合わせた後に後ろの布の計算でつなぎを直すので、端を引いても後ろの布は伸びない。
    offset: 後ろの布のローカル座標に足すと前の布のローカル座標になる量(ローカル単位)。"""

    def __init__(self, back, front, share=TIE_SHARE, offset=(0.0, 0.0)):
        self.b, self.f = back, front
        self.off = np.asarray(offset, float)
        self.w = tie_weights(back, share)
        self.idx = np.flatnonzero(self.w > 0)

    def apply(self):
        b = self.b
        D = np.array([self.f.displacement_at(b.rest[v] + self.off) for v in self.idx]).reshape(-1, 2)
        tgt = b.home[self.idx] + D
        k = self.w[self.idx, None]
        b.p[self.idx] += (tgt - b.p[self.idx]) * k
        b.q[self.idx] += (tgt - b.q[self.idx]) * k   # 速さも前の布に合わせる
        b.quiet_time = min(b.quiet_time, self.f.quiet_time)   # 前の布が動いている間は、後ろの布も「止まった」としない


# ---------------------------------------------------------------- 確認図(絵を網の形に貼って描く)
def render(cloth, rgba, pts=None, margin=None, scale=1.0, mesh=False, order=None):
    """rgba: 部品の絵(H, W, 4 uint8)。pts: 点の位置(ローカル。省略時は今の見せる位置)。
    order の順に、元の絵の三角形を今の三角形へ貼る。裏返った三角形(布の裏が見えている所)は少し暗くする。"""
    from PIL import Image, ImageDraw
    sm = cloth.sm
    H, W = sm.h, sm.w
    m = int(margin if margin is not None else 0.5 * max(W, H))
    P = cloth.shown() if pts is None else pts
    src = Image.fromarray(np.asarray(rgba, np.uint8), 'RGBA')
    out = Image.new('RGBA', (W + 2 * m, H + 2 * m), (0, 0, 0, 0))
    x = P[:, 0] * sm.ppu * (-1 if sm.flip_x else 1) + sm.pivot[0]
    y = H - (P[:, 1] * sm.ppu * (-1 if sm.flip_y else 1) + sm.pivot[1])
    dst = np.stack([x, y], -1) + m
    srcp = cloth.img
    tris = order if order is not None else (cloth.draw_order() if pts is None else cloth.tris)
    for t in tris:
        S = srcp[t]; D = dst[t]
        A = np.c_[D, np.ones(3)]
        try:
            M = np.linalg.solve(A, S)            # 出力の点 → 元の絵の点
        except np.linalg.LinAlgError:
            continue
        x0, y0 = np.floor(D.min(0)).astype(int) - 1
        x1, y1 = np.ceil(D.max(0)).astype(int) + 1
        x0 = max(0, x0); y0 = max(0, y0); x1 = min(out.width, x1); y1 = min(out.height, y1)
        if x1 <= x0 or y1 <= y0:
            continue
        a, d_ = M[0]; b, e = M[1]; c, f = M[2]
        c2 = a * x0 + b * y0 + c; f2 = d_ * x0 + e * y0 + f
        patch = src.transform((x1 - x0, y1 - y0), Image.AFFINE, (a, b, c2, d_, e, f2), resample=Image.BILINEAR)
        mask = Image.new('L', (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).polygon([tuple(q - (x0, y0)) for q in D], fill=255)
        pa = np.asarray(patch).copy()
        cs = (S[1, 0] - S[0, 0]) * (S[2, 1] - S[0, 1]) - (S[1, 1] - S[0, 1]) * (S[2, 0] - S[0, 0])
        cd = (D[1, 0] - D[0, 0]) * (D[2, 1] - D[0, 1]) - (D[1, 1] - D[0, 1]) * (D[2, 0] - D[0, 0])
        if cs * cd < 0:
            pa[..., :3] = (pa[..., :3].astype(np.float32) * 0.6).astype(np.uint8)
        pa[..., 3] = (pa[..., 3].astype(np.uint16) * np.asarray(mask) // 255).astype(np.uint8)
        out.alpha_composite(Image.fromarray(pa, 'RGBA'), (x0, y0))
    if mesh:
        dr = ImageDraw.Draw(out)
        for a_, b_ in cloth.links[cloth.kind == 0]:
            dr.line([tuple(dst[a_]), tuple(dst[b_])], fill=(80, 200, 255, 160), width=1)
        for v in np.flatnonzero(cloth.active & (cloth.pin >= 1)):
            xx, yy = dst[v]; dr.ellipse([xx - 2, yy - 2, xx + 2, yy + 2], fill=(255, 210, 0, 255))
    if scale != 1.0:
        out = out.resize((int(out.width * scale), int(out.height * scale)), Image.BILINEAR)
    return out, m
