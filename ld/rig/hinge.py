"""関節で絵の網目を曲げる共通の部品の Python 版。考え方と式は Unity の LDRigHinge.cs(LDRigJoint)・LDRigChain.cs と同じ
(同じ答えになるかは unity_check/rig_core_check.sh で比べる)。座標は絵の画素(y 下向き)、回転はラジアンで画面の時計回りが正。"""
import math
import numpy as np
from .bones import ARC, HINGE, BendSetting, kind

MIN_SQUEEZE, ROUND_IN, ARC_EPS, ARC_TIGHT, SHARE = .35, math.radians(20), 1e-4, 1.1, .95
FULL_FROM, FULL_TO, FULL_LEN, FULL_IN = math.radians(10), math.radians(130), 3., .3   # 深く曲げた時の肉: ふくらみ始める曲げ、全部ふくらむ曲げ、関節から片側へ消えるまでの長さ(太さの半分の倍)、内側のふくらみは外側の何倍か
ROOT_INWARD = math.radians(40)   # 腕・脚の付け根で体へつながる向き: 骨の反対の向きから体の中心の側へ


def smooth(t):
    return t * t * (3 - 2 * t)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.hypot(*v)


class Joint:
    """1つの関節の、今の姿勢での値"""

    def __init__(self, piv, u, f, rot, half, setting: BendSetting, length, room=math.inf):
        self.p = np.asarray(piv, float)
        self.U, self.F = _unit(u), _unit(f)
        a0 = math.atan2(self.U[0] * self.F[1] - self.U[1] * self.F[0], self.U @ self.F) % (2 * math.pi)
        a = min(max(a0 + rot, math.radians(10)), math.radians(350))
        self.s0, self.c0, self.s1, self.c1 = math.sin(a0 / 2), math.cos(a0 / 2), math.sin(a / 2), math.cos(a / 2)
        self.g = self.s0 / self.s1
        self.oU = np.array([self.U[1], -self.U[0]])
        self.oF = np.array([-self.F[1], self.F[0]])
        c, s = math.cos(a - a0), math.sin(a - a0)
        self.F1 = np.array([c * self.F[0] - s * self.F[1], s * self.F[0] + c * self.F[1]])
        self.oF1 = np.array([-self.F1[1], self.F1[0]])
        self.convex = a < math.pi
        self.b0, self.b1 = math.pi - a0, math.pi - a
        self.arc = 0.
        self.squeeze = max(setting.squeeze, 0.)
        self.L = max(length, .2) * half
        self.th2 = abs(math.pi - a) / 2
        self.R = max(setting.round, 0.) * smooth(min(abs(a - a0) / ROUND_IN, 1.))
        self.T = self.R * math.tan(self.th2)
        self.half = half
        self.fat = max(setting.full, 0.) * smooth(min(max((abs(a - a0) - FULL_FROM) / (FULL_TO - FULL_FROM), 0.), 1.))
        if setting.bend == ARC:
            b = min(max(abs(self.b0), abs(self.b1)), math.radians(150))
            need = math.tan(b / 2) * half
            self.arc = max(max(length, .2) * half / 2, min(need / (1 - MIN_SQUEEZE), room), need * ARC_TIGHT)

    def is_child(self, P):
        B = P - self.p
        return B @ self.F > B @ self.U

    def map(self, R0, P, ease=1.):
        """R0: 基準姿勢の点、P: 今の点(先の関節で動いた後)、ease: 伸び縮みの効き(0 = 骨と一緒に固く動くだけ)"""
        B, Q, ch = R0 - self.p, P - self.p, self.is_child(R0)
        al = np.where(ch, B @ self.F, B @ self.U)
        sd = np.where(ch, B @ self.oF, B @ self.oU)
        alq = np.where(ch, Q @ self.F, Q @ self.U)
        sdq = np.where(ch, Q @ self.oF, Q @ self.oU)
        al1, sd1 = self._bow(al, sd) if self.arc > 0 else self._butt(al, sd)
        return self._put(ch, alq + (al1 - al) * ease, sdq + (sd1 - sd) * ease)

    def _butt(self, al, sd):
        r, d = sd / self.s0, al + sd * self.c0 / self.s0
        if self.fat > 0:   # 深く曲げた時の肉: 外側へふくらませ、内側も少し押し出す(関節から離れるほど消える)
            sd = sd * (1 + np.where((sd > 0) == self.convex, 1, FULL_IN) * self.fat * (1 - smooth(np.clip(d / (FULL_LEN * self.half), 0, 1))))
            r = sd / self.s0
        Dx, Dy = r * (-self.g * self.c1 + self.c0), r * (self.g * self.s1 - self.s0)
        cap = self.squeeze * np.abs(sd)
        over = (Dx > 0) & (Dx > cap)
        Dy = np.where(over, Dy * cap / np.where(over, Dx, 1), Dy)
        Dx = np.where(over, cap, Dx)
        ln = np.where(Dx > 0, np.maximum(self.L, Dx * 1.5 / (1 - MIN_SQUEEZE)), self.L)
        k = 1 - smooth(np.clip(d / ln, 0, 1))
        al1, sd1 = al + Dx * k, sd + Dy * k
        m = np.abs(sd1)
        if self.T > 0:
            ac = -sd1 * self.c1 / self.s1
            at = ac + self.T * m
            on = (m > 0) & ((sd1 > 0) == self.convex) & (al1 < at)
            ov = np.minimum(al1 - ac, 0)
            ph = np.minimum(1, (at - (al1 - ov)) / np.maximum(at - ac, 1e-6)) * self.th2
            m2 = m - self.R * m + self.R * m * np.cos(ph)
            al1 = np.where(on, at - self.R * m * np.sin(ph) + ov, al1)
            sd1 = np.where(on, np.where(sd1 > 0, m2, -m2), sd1)
        return al1, sd1

    def _bow(self, al, sd):
        A = self.arc
        if abs(self.b0) < ARC_EPS:
            t, s = (A - al) / A, sd
        else:
            rho = A / math.tan(self.b0 / 2)
            sg = 1 if rho > 0 else -1
            dx, dy = A - al, (sd + rho) * sg
            t, s = np.arctan2(dx, dy) * sg / (self.b0 / 2), np.hypot(dx, dy) * sg - rho
        if abs(self.b1) < ARC_EPS:
            a1, s1 = A - t * A, s
        else:
            rho, ph = A / math.tan(self.b1 / 2), t * self.b1 / 2
            a1, s1 = A - (rho + s) * np.sin(ph), (rho + s) * np.cos(ph) - rho
        inn = al < A
        return np.where(inn, a1, al), np.where(inn, s1, sd)

    def rigid(self, child, P):
        Q = P - self.p
        return np.where(child[:, None], self._put(child, Q @ self.F, Q @ self.oF), P)

    def _put(self, ch, al, sd):
        c = self.p + al[:, None] * self.F1 + sd[:, None] * self.oF1
        p = self.p + al[:, None] * self.U + sd[:, None] * self.oU
        return np.where(ch[:, None], c, p)


class Chain:
    """つながった関節の列(LDRigChain と同じ)"""

    def __init__(self, joints, body, tip, halves, settings, names=None):
        self.J = np.asarray(joints, float)
        n = len(self.J)
        self.half = [max(float(h), 1e-4) for h in halves]
        self.settings, self.names, self.fit = list(settings), names or [None] * n, [1.] * n
        nxt = np.vstack([self.J[1:], np.asarray(tip, float)[None]])
        self.F = nxt - self.J
        self.U = np.vstack([np.asarray(body, float)[None], self.J[:-1] - self.J[1:]])
        for j in range(n):
            if not self.F[j].any():
                self.F[j] = -self.U[j]
            if not self.U[j].any():
                self.U[j] = -self.F[j]

    @classmethod
    def from_bones(cls, sk, bones, pin_root):
        use = bones if pin_root else bones[1:]
        bs = [sk[b] for b in use]
        if pin_root:   # 付け根で体へつながる向き: 骨の反対の向きから体の中心の側へ傾ける(首など真ん中の骨は傾けない)
            g, t = np.subtract(bs[0].head, bs[0].tail), -sk.image_side(bs[0]) * ROOT_INWARD
            c, s = math.cos(t), math.sin(t)
            body = (c * g[0] - s * g[1], s * g[0] + c * g[1])
        else:
            body = np.subtract(sk[bones[0]].head, bs[0].head)
        st = [kind(b.name).bend if kind(b.name) else BendSetting() for b in bs]
        return cls([b.head for b in bs], body, bs[-1].tail, [b.width / 2 for b in bs], st, [b.name for b in bs])

    def _zone(self, j):
        s = self.settings[j]
        return s.length * self.half[j] * (.5 if s.bend == ARC else 1.)

    def fit_lengths(self):
        n = len(self.J)
        self.fit = [1.] * n
        for j in range(n - 1):
            d, z = float(np.hypot(*(self.J[j + 1] - self.J[j]))), self._zone(j) + self._zone(j + 1)
            if z > SHARE * d:
                for q in (j, j + 1):
                    self.fit[q] = min(self.fit[q], SHARE * d / z)
        return self

    def _room(self, j):
        n = len(self.J)
        return min([SHARE / 2 * float(np.hypot(*(self.J[q + 1] - self.J[q]))) for q in (j - 1, j) if 0 <= q < n - 1], default=math.inf)

    def _joints(self, rot):
        return [Joint(self.J[j], self.U[j], self.F[j], rot[j], self.half[j], self.settings[j], self.settings[j].length * self.fit[j], self._room(j))
                for j in range(len(self.J))]

    def bind(self, P0, tris=None):
        self.P0, n = np.asarray(P0, float), len(self.J)
        k = self._nearest(self.P0)
        self.forced = np.zeros((len(self.P0), n), int)
        self.pieces = np.zeros(len(self.P0), int)
        self.ease = np.ones((len(self.P0), n))
        for j, J in enumerate(self._joints([0.] * n)):
            c = J.is_child(self.P0)
            soft = self.settings[j].bend == ARC   # しなりは絵のどこでもなめらかにつながる式なので、持ち主の骨では分けない(胴の横の腕などに段を作らない)
            if not soft:
                self.forced[(k > j + 1) & ~c, j] = 1
                self.forced[(k < j) & c, j] = -1
            ch = (self.forced[:, j] > 0) | ((self.forced[:, j] == 0) & c)
            self.pieces[ch] = j + 1
            near = (self.settings[j].length * self.fit[j] + 1) * self.half[j]
            e = 1 - smooth(np.clip(np.hypot(*(self.P0 - self.J[j]).T) / near - 1, 0, 1))
            self.ease[:, j] = np.where((k == j) | (k == j + 1) | soft, 1., e)
        if tris is not None:
            rank = np.concatenate([[0], np.cumsum([1 if s.child_on_top else -1 for s in self.settings])])
            tris = np.asarray(tris).reshape(-1, 3)
            self.tris = tris[np.argsort(rank[self.pieces[tris]].sum(1), kind='stable')]
        return self

    def _nearest(self, P):
        n = len(self.J)
        D = []
        for k in range(n + 1):
            o = self.J[0 if k == 0 else k - 1]
            v = self.U[0] if k == 0 else self.F[k - 1]
            t = np.maximum((P - o) @ v / (v @ v), 0)
            if 0 < k < n:
                t = np.minimum(t, 1)
            D.append((((P - o) - t[:, None] * v) ** 2).sum(1))
        return np.argmin(np.array(D), 0)

    def pose(self, rot, start=None):
        """rot: 関節ごとの回転(親に比べた回転、ラジアン)。動かした頂点を返す。start: ほかの物が先に動かした後の頂点(その上に曲げを足す)"""
        P = (self.P0 if start is None else np.asarray(start, float)).copy()
        for j, J in reversed(list(enumerate(self._joints(rot)))):
            if rot[j] == 0:
                continue
            f = self.forced[:, j]
            P = np.where((f == 0)[:, None], J.map(self.P0, P, self.ease[:, j]), J.rigid(f > 0, P))
        return P

    def flips(self, P):
        """裏返った三角形の数(部分の境目をまたぐ物は除く)と面積の比の最小"""
        t = self.tris[(self.pieces[self.tris] == self.pieces[self.tris[:, :1]]).all(1)]

        def area(Q):
            a, b = Q[t[:, 1]] - Q[t[:, 0]], Q[t[:, 2]] - Q[t[:, 0]]
            return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        r = area(P) / area(self.P0)
        return int((~(r > 0)).sum()), float(r.min())

    def safe_angle(self, joint, limit, steps=12):
        """関節 joint だけを limit(ラジアン、符号つき)へ向けて曲げた時に、三角形が裏返らない一番大きい角度(limit まで、steps 段)"""
        ok, r = 0., [0.] * len(self.J)
        for i in range(1, steps + 1):
            r[joint] = limit * i / steps
            if self.flips(self.pose(r))[0]:
                break
            ok = r[joint]
        return ok
