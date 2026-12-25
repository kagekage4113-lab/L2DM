# 姿勢(悩むポーズなど)を「目標の組」で保存し、名前や感情から呼び出して全身の解き(solver.py)へ渡す。
#   Unity の LDPose.cs と同じ計算。姿勢は poses.json に、体の大きさに対する割合で書く(どのキャラにも同じ姿勢が使える)。
import json
import math
from solver import DEG, HandGoal, smooth01

NUM = ('headRoll', 'yaw', 'pitch', 'lean', 'hipsX', 'hipsY', 'hipsRoll')
N = 9                                   # 上の7つと、左足の横・右足の横
BEAT = dict(headRoll=0.0, lean=0.0, hipsX=0.0, leftFootX=0.0, rightFootX=0.0, leftArm=20.0, leftReach=.98, rightArm=20.0, rightReach=.98)


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    if d.get('schema') != 1:
        raise ValueError('poses.json: 知らない形です')
    return d['poses']


def find(poses, name):
    """名前・別名・感情の名前で探す(大文字小文字は区別しない)。無ければ None"""
    k = (name or '').strip().lower()
    for p in poses:
        if k and (p['name'].strip().lower() == k or k in [a.strip().lower() for a in p.get('keys', [])]):
            return p
    return None


def hand_goal(h):
    if not h or not h.get('anchor'):
        return HandGoal()
    return HandGoal(2, 0, 0, h['anchor'], h.get('along', 0.0), h.get('outward', 0.0), h.get('contact', 0.0), h.get('turn', 0.0))


class Player:
    """姿勢から姿勢へ、なめらかに移す。goal(solver.Goal)の中身を書き換える"""

    def __init__(s, solver, goal):
        s.v, s.g = solver, goal
        s.a = [0.0] * N
        s.b = [0.0] * N
        s.beat, s.mir, s.lift = 0.0, False, [0.0, 0.0]
        s.tempo, s.size = 1.0, 1.0      # くり返す動きの速さと大きさ
        s.wa = s.wb = 0.0               # 姿勢を指定している強さ(ふだんは 0)
        s.t, s.dur = 1.0, 0.0
        s.ca, s.ta = [0.0, 0.0], [0.0, 0.0]
        s.h = [HandGoal(), HandGoal()]
        s.pose, s.hold = None, 0.0

    def now(s):
        k = smooth01(s.t)
        v = [x + (y - x) * k for x, y in zip(s.a, s.b)]
        up = s.pose.get('stepLift', .07) if s.pose else .07
        for i in range(2):              # 足は、外へ出る方を先に、片方ずつ動かす
            d, o, q = s.b[7 + i] - s.a[7 + i], s.b[8 - i] - s.a[8 - i], s.t
            if s.t < 1 and abs(d) > 1e-6 and abs(o) > 1e-6:
                q = min(1.0, max(0.0, 2 * s.t if (d > 0 if i == 0 else d < 0) else 2 * s.t - 1))
            v[7 + i] = s.a[7 + i] + d * smooth01(q)
            if s.t < 1 and not s.going():
                s.lift[i] = up * math.sin(math.pi * q) * min(1.0, abs(d) / .1)
        return v, s.wa + (s.wb - s.wa) * k

    def going(s):
        return bool(s.pose and s.pose.get('beats'))

    def dance(s):
        """くり返す動きの、今の拍の形を b と手の目標に書く。拍の8割で次の形に着いて、残りは止める"""
        p, n = s.pose, len(s.pose['beats'])
        i0 = int(math.floor(s.beat)) % n
        f, sg = s.beat - math.floor(s.beat), (-1 if s.mir else 1) * s.size
        x, y = dict(BEAT, **p['beats'][i0]), dict(BEAT, **p['beats'][(i0 + 1) % n])
        k = smooth01(f * 1.25)
        at = lambda key: x[key] + (y[key] - x[key]) * k
        go = 1 if any(l is not None and not l.lock for l in s.v.legs) else .7      # 足先が絵に無いキャラは、その場でゆれるだけ
        c = math.cos(math.pi * s.beat)
        s.b[:7] = [sg * at('headRoll'), 0.0, 0.0, sg * at('lean'), sg * go * at('hipsX'), p.get('bounce', 0.0) * s.size * c * c, 0.0]
        for i in range(2):
            side = 'left' if (i == 0) != s.mir else 'right'
            u, w = x[side + 'FootX'], y[side + 'FootX']
            s.b[7 + i] = sg * at(side + 'FootX')
            s.lift[i] = p.get('stepLift', .07) * math.sin(math.pi * min(1.0, f * 1.25)) * min(1.0, abs(w - u) * s.size / .1)
            m = s.v.arms[i]
            s.h[i] = HandGoal()
            if m is None:
                continue
            r = at(side + 'Reach') * (m.L1 + m.l2)
            rest = math.atan2(m.S[0] - m.W[0], m.W[1] - m.S[1]) / DEG
            an = (rest + (at(side + 'Arm') - rest) * s.size) * DEG
            s.h[i] = HandGoal(3, s.v.m[i] * (m.S[0] - r * math.sin(an)), m.S[1] + r * math.cos(an))

    def play(s, pose, mirror=False, seconds=None):
        """pose=None でふだんの姿勢へ戻す"""
        s.a, s.wa = s.now()
        k = smooth01(s.t)
        for i in range(2):
            s.ca[i] += (s.h[i].contact - s.ca[i]) * k
            s.ta[i] += (s.h[i].turn - s.ta[i]) * k
            if s.v.arms[i] is not None:
                f = s.v.chest_local(s.v.contact_point(i))
                s.g.hands[i].from_x, s.g.hands[i].from_y = f
        p = pose or {}
        s.pose, s.beat, s.mir = pose, 0.0, bool(mirror)
        s.b = [float(p.get(n, 0.0)) for n in NUM] + [0.0, 0.0]
        hs = [hand_goal(p.get('left')), hand_goal(p.get('right'))]
        if mirror:
            hs.reverse()
            s.b = [-v if n in ('headRoll', 'yaw', 'lean', 'hipsX', 'hipsRoll') else v for n, v in zip(NUM, s.b)] + [0.0, 0.0]
        s.h = hs
        s.wb = 1.0 if pose else 0.0
        s.dur = seconds if seconds is not None else float(p.get('blend', 0.45))
        s.t = 0.0 if s.dur > 0 else 1.0
        s.hold = float(p.get('hold', 0.0))

    def update(s, dt):
        if s.t < 1:
            s.t = min(1.0, s.t + dt / s.dur)
        elif s.hold > 0 and s.pose is not None:
            s.hold -= dt
            if s.hold <= 0:
                s.play(None)
        s.lift = [0.0, 0.0]
        if s.going():
            s.beat += dt * s.pose.get('bpm', 120.0) / 60 * s.tempo
            n = s.pose.get('loops', 0)
            if n > 0 and s.beat >= round(n) * len(s.pose['beats']):
                s.play(None)
            else:
                s.dance()
        v, w = s.now()
        g, U = s.g, s.v.U
        g.head_roll, g.yaw, g.pitch, g.lean = v[0], v[1], v[2], v[3]
        g.hips_dx, g.hips_dy, g.hips_roll = v[4] * U, v[5] * U, v[6]
        g.head_roll_w = 0.3 + 0.7 * w
        g.hips_w = g.hips_roll_w = g.lean_w = w
        k = smooth01(s.t)
        for i in range(2):
            h, o = s.h[i], g.hands[i]
            o.kind, o.x, o.y, o.anchor, o.along, o.outward = h.kind, h.x, h.y, h.anchor, h.along, h.outward
            q = g.feet[i]
            q.dx, q.dy, q.tilt = v[7 + i] * U, -s.lift[i] * U, 0.0
            q.planted = 1 - (min(1.0, s.lift[i] / .05) if s.lift[i] > 0 else 0.0)
            o.contact = s.ca[i] + (h.contact - s.ca[i]) * k
            o.turn = s.ta[i] + (h.turn - s.ta[i]) * k
            o.blend = s.t
