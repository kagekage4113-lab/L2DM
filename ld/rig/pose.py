# 姿勢(悩むポーズなど)を「目標の組」で保存し、名前や感情から呼び出して全身の解き(solver.py)へ渡す。
#   Unity の LDPose.cs と同じ計算。姿勢は poses.json に、体の大きさに対する割合で書く(どのキャラにも同じ姿勢が使える)。
import json
from solver import DEG, HandGoal, smooth01

NUM = ('headRoll', 'yaw', 'pitch', 'lean', 'hipsX', 'hipsY', 'hipsRoll')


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
        s.a = [0.0] * 7
        s.b = [0.0] * 7
        s.wa = s.wb = 0.0               # 姿勢を指定している強さ(ふだんは 0)
        s.t, s.dur = 1.0, 0.0
        s.ca, s.ta = [0.0, 0.0], [0.0, 0.0]
        s.h = [HandGoal(), HandGoal()]
        s.pose, s.hold = None, 0.0

    def now(s):
        k = smooth01(s.t)
        return [x + (y - x) * k for x, y in zip(s.a, s.b)], s.wa + (s.wb - s.wa) * k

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
        s.pose = pose
        s.b = [float(p.get(n, 0.0)) for n in NUM]
        hs = [hand_goal(p.get('left')), hand_goal(p.get('right'))]
        if mirror:
            hs.reverse()
            s.b = [-v if n in ('headRoll', 'yaw', 'lean', 'hipsX', 'hipsRoll') else v for n, v in zip(NUM, s.b)]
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
            o.contact = s.ca[i] + (h.contact - s.ca[i]) * k
            o.turn = s.ta[i] + (h.turn - s.ta[i]) * k
            o.blend = s.t
