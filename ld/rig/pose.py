# 姿勢(悩むポーズなど)を「目標の組」で保存し、名前や感情から呼び出して全身の解き(solver.py)へ渡す。
#   Unity の LDPose.cs と同じ計算。姿勢は poses.json に、体の大きさに対する割合で書く(どのキャラにも同じ姿勢が使える)。
import json
import math
from solver import DEG, HandGoal, smooth01
import gesture as G

NUM = ('headRoll', 'yaw', 'pitch', 'lean', 'hipsX', 'hipsY', 'hipsRoll')
N = 9                                   # 上の7つと、左足の横・右足の横
BEAT = dict(headRoll=0.0, lean=0.0, hipsX=0.0, leftFootX=0.0, rightFootX=0.0, leftArm=16.0, leftElbow=0.0, leftWrist=0.0, rightArm=16.0, rightElbow=0.0, rightWrist=0.0)
MOVE = dict(bpm=120.0, loops=0, bounce=0.0, stepLift=.07, alternate=True, elbowLag=.16, wristLag=.34, wristDrag=.45, headLag=.14)


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    if d.get('schema') != 1:
        raise ValueError('poses.json: 知らない形です')
    return d['poses']


def load_gestures(path):
    return json.load(open(path, encoding='utf-8')).get('gestures', [])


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


LIFT = .11                              # 身ぶりで体を小さく弾ませる時の、沈む量(胴の長さが1)


class Player:
    """姿勢から姿勢へ、なめらかに移す。goal(solver.Goal)の中身を書き換える"""

    def __init__(s, solver, goal, gestures=()):
        s.v, s.g, s.gestures, s.act, s.act_side = solver, goal, gestures, None, 0
        s.a = [0.0] * N
        s.b = [0.0] * N
        s.beat, s.mir, s.lift = 0.0, False, [0.0, 0.0]
        s.tempo, s.size = 1.0, 1.0      # くり返す動きの速さと大きさ
        s.wa = s.wb = 0.0               # 姿勢を指定している強さ(ふだんは 0)
        s.t, s.dur = 1.0, 0.0
        s.ca, s.ta = [0.0, 0.0], [0.0, 0.0]
        s.raised = [False, False]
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
            if s.t < 1 and not s.going() and s.act is None:
                s.lift[i] = up * math.sin(math.pi * q) * min(1.0, abs(d) / .1)
        return v, s.wa + (s.wb - s.wa) * k

    def going(s):
        return bool(s.act is None and s.pose and s.pose.get('beats'))

    def lay(s, p):
        """足以外: 拍ごとの値を全部通る、速さも速さの変わり方も切れない1本の線(くり返しの3次スプライン)"""
        beats = [dict(BEAT, **x) for x in p['beats']]
        s.move = dict(MOVE, **{k: p[k] for k in MOVE if k in p})
        s.line = {}
        for k in BEAT:
            if k.endswith('FootX'):
                continue
            v = [x[k] for x in beats]
            if s.move['alternate']:
                o = k.replace('left', 'right') if k.startswith('left') else k.replace('right', 'left') if k.startswith('right') else k
                v = v + [x[o] if o != k else -x[k] for x in beats]
            n, c = len(v), list(v)
            for _ in range(40):
                for i in range(n):
                    c[i] = (6 * v[i] - c[(i + n - 1) % n] - c[(i + 1) % n]) / 4
            s.line[k] = c

    def at(s, k, t):
        c, g = s.line[k], math.floor(t)
        n, f, i = len(c), t - g, int(g) % len(c)
        return ((1 - f) ** 3 * c[(i + n - 1) % n] + (3 * f ** 3 - 6 * f * f + 4) * c[i] + (-3 * f ** 3 + 3 * f * f + 3 * f + 1) * c[(i + 1) % n] + f ** 3 * c[(i + 2) % n]) / 6

    def dance(s):
        """くり返す動きの、今の拍の形を b と手の目標に書く。腕は上腕 → ひじ → 手首の順に遅らせ、手先は前腕の振りに引きずらせる"""
        p, n, t, at = s.move, len(s.pose['beats']), s.beat, s.at
        bi = int(math.floor(t))
        f, sg = t - bi, (-1 if s.mir else 1) * s.size
        go = 1 if any(l is not None and not l.lock for l in s.v.legs) else .7      # 足先が絵に無いキャラは、その場でゆれるだけ
        c = math.cos(math.pi * t)
        s.b[:7] = [sg * at('headRoll', t - p['headLag']), 0.0, 0.0, sg * at('lean', t - .5 * p['headLag']), sg * go * at('hipsX', t), p['bounce'] * s.size * c * c, 0.0]
        x, y = dict(BEAT, **s.pose['beats'][bi % n]), dict(BEAT, **s.pose['beats'][(bi + 1) % n])
        t0, t1 = ((bi // n % 2, (bi + 1) // n % 2) if p['alternate'] else (0, 0))
        for i in range(2):
            own = (i == 0) != s.mir
            u = x['leftFootX' if own != (t0 == 1) else 'rightFootX'] * (-1 if t0 else 1)
            w = y['leftFootX' if own != (t1 == 1) else 'rightFootX'] * (-1 if t1 else 1)
            s.b[7 + i] = sg * (u + (w - u) * smooth01(f * 1.25))
            s.lift[i] = p['stepLift'] * math.sin(math.pi * min(1.0, f * 1.25)) * min(1.0, abs(w - u) * s.size / .1)
            m, side = s.v.arms[i], 'left' if own else 'right'
            s.h[i] = HandGoal()
            if m is None:
                continue
            ru, rf = m.rest_angles()
            A, E, W = side + 'Arm', side + 'Elbow', side + 'Wrist'
            e, w_ = p['elbowLag'], p['wristLag']
            drag = (at(A, t - w_) - at(E, t - w_ - e)) - (at(A, t) - at(E, t - e))      # 手先は、前腕の画面での向きを少し遅れて追う
            up, fl = ru + (at(A, t) - ru) * s.size, rf + (at(E, t - e) - rf) * s.size
            s.raised[i] = up - fl > (85 if s.raised[i] else 110)      # 前腕が上を向いている間は、手のひらを見せる手にする
            s.h[i] = HandGoal(4, upper=up, flex=fl, turn=at(W, t - w_) * s.size - 18 * math.tanh(p['wristDrag'] * s.size * drag / 18))
            s.h[i].palm = s.raised[i]

    def gesture(s):
        """身ぶりの、今の時刻の形を b と手の目標に書く"""
        q, m = s.act.v, 1 if s.act_side == 0 else -1
        s.b = [m * q['headRoll'], m * q['yaw'], q['pitch'], m * q['lean'], m * q['hipsX'], max(0.0, -q['lift']) * LIFT, 0.0, 0.0, 0.0]
        if not s.act.has_arms:
            return
        for i in range(2):
            a, own = s.v.arms[i], i == s.act_side
            s.h[i] = HandGoal()
            if a is None:
                continue
            k = '' if own else '2'
            ru, rf = a.rest_angles()
            s.h[i] = HandGoal(4, upper=ru + q['arm' + k], flex=rf + q['elbow' + k], turn=q['wrist' + k])
            s.h[i].palm = own and G.palm(s.act.hand)

    def begin(s, g, side):
        a, b = s.v.arms[side], s.v.arms[1 - side]
        s.act_side = side
        s.act = G.Run(g, *(a.rest_angles() if a else (0.0, 0.0)), *(b.rest_angles() if b else (0.0, 0.0)))

    def play(s, pose, mirror=False, seconds=None):
        """pose=None でふだんの姿勢へ戻す"""
        if pose is None and s.act is not None and s.act.has_arms and s.act.stays and not s.act.leaving:
            s.act.leaving = True                         # 待っている身ぶりをやめる時は、割り付けの残りで腕を下ろす
            return
        s.a, s.wa = s.now()
        k = smooth01(s.t)
        for i in range(2):
            s.ca[i] += (s.h[i].contact - s.ca[i]) * k
            s.ta[i] += (s.h[i].turn - s.ta[i]) * k
            if s.v.arms[i] is not None:
                s.g.hands[i].mix, s.g.hands[i].from_u, s.g.hands[i].from_f = getattr(s.v.arms[i], 'direct', False), s.v.arms[i].tu, s.v.arms[i].tf
                f = s.v.chest_local(s.v.contact_point(i))
                s.g.hands[i].from_x, s.g.hands[i].from_y = f
        p = pose or {}
        s.pose, s.beat, s.mir, s.act, s.raised = pose, 0.0, bool(mirror), None, [False, False]
        for g in s.gestures if p.get('gesture') else ():
            if g['name'] == p['gesture'] and g['seconds'] > 0:
                s.begin(g, 1 if p.get('gestureRight', True) != bool(mirror) else 0)
                break
        s.b = [float(p.get(n, 0.0)) for n in NUM] + [0.0, 0.0]
        hs = [hand_goal(p.get('left')), hand_goal(p.get('right'))]
        if mirror:
            hs.reverse()
            s.b = [-v if n in ('headRoll', 'yaw', 'lean', 'hipsX', 'hipsRoll') else v for n, v in zip(NUM, s.b)] + [0.0, 0.0]
        s.h = hs
        if s.act is not None:
            s.gesture()
        if s.going():
            s.lay(pose)
        s.wb = 1.0 if pose else 0.0
        s.dur = seconds if seconds is not None else float(p.get('blend', 0.45))
        s.t = 0.0 if s.dur > 0 else 1.0
        s.hold = float(p.get('hold', 0.0))

    def update(s, dt):
        if s.act is not None:
            if s.act.step(dt * s.pose.get('gestureSpeed', 1.0), s.hold <= 0):
                s.gesture()
            else:
                left, s.act, p = s.act.leaving, None, s.pose
                s.play(None if s.hold > 0 or left or p is None else dict(name=p['name'], keys=p.get('keys', []), blend=.25), False, .25)
        if s.t < 1:
            s.t = min(1.0, s.t + dt / s.dur)
        elif s.act is None and s.hold > 0 and s.pose is not None:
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
            o.upper, o.flex, o.palm = h.upper, h.flex, h.palm
            o.contact = s.ca[i] + (h.contact - s.ca[i]) * k
            o.turn = s.ta[i] + (h.turn - s.ta[i]) * k
            o.blend = s.t
