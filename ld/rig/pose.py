# 姿勢(悩むポーズなど)を「目標の組」で保存し、名前や感情から呼び出して全身の解き(solver.py)へ渡す。
#   Unity の LDPose.cs と同じ計算。姿勢は poses.json に、体の大きさに対する割合で書く(どのキャラにも同じ姿勢が使える)。
import json
import math
from solver import DEG, HandGoal, clamp, smooth01

NUM = ('headRoll', 'yaw', 'pitch', 'lean', 'hipsX', 'hipsY', 'hipsRoll')
N = 9                                   # 上の7つと、左足の横・右足の横
BEAT = dict(headRoll=0.0, lean=0.0, hipsX=0.0, leftFootX=0.0, rightFootX=0.0, leftArm=16.0, leftElbow=0.0, leftWrist=0.0, rightArm=16.0, rightElbow=0.0, rightWrist=0.0)
MOVE = dict(bpm=120.0, loops=0, bounce=0.0, stepLift=.07, alternate=True, elbowLag=.16, wristLag=.34, wristDrag=.45, headLag=.14)


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    if d.get('schema') != 1:
        raise ValueError('poses.json: 知らない形です')
    return d['poses']


def load_motions(path):
    """人の動きの記録(mocap.py が作る motions)。名前 → 中身"""
    return {m['name']: m for m in json.load(open(path, encoding='utf-8')).get('motions', []) if len(m['leftArm']) > 1 and m['loopFrom'] < len(m['leftArm']) - 1}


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


def motion_at(m, k, f):
    """記録の f コマ目(小数)の値。並びは線を引っぱる点(mocap.py が、線が元の値を通るように決めてある)なので、速さも速さの変わり方も切れない"""
    v, lf = m.get(k) or [], m['loopFrom']
    n = len(v)
    if n < 2:
        return 0.0
    if lf < 0:
        f = min(f, n - 1)
    g = int(math.floor(f))
    t = f - g
    a, b, c, d = (v[0 if i < 0 else i if i < n else n - 1 if lf < 0 else lf + (i - lf) % (n - lf)] for i in range(g - 1, g + 3))
    return ((1 - t) ** 3 * a + (3 * t ** 3 - 6 * t * t + 4) * b + (-3 * t ** 3 + 3 * t * t + 3 * t + 1) * c + t ** 3 * d) / 6


def swing(x, settle):
    """腕の移り方: 出だしはなめらかで、止まる前に少し行き過ぎてから落ち着く(減衰するばねの応え)"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    a, z = 4.2, clamp(1 - .4 * settle, .5, .98)
    b = a * math.sqrt(1 - z * z) / z
    return 1 - math.exp(-a * x) * (math.cos(b * x) + a / b * math.sin(b * x)) * (1 - smooth01((x - .7) / .3))


CARRY = .1                              # 移り始めた時の腕の速さを、消すのにかける時間(秒)


class Player:
    """姿勢から姿勢へ、なめらかに移す。goal(solver.Goal)の中身を書き換える"""

    def __init__(s, solver, goal, motions=None):
        s.motions, s.clip, s.frame, s.since, s.last_dt = motions or {}, None, 0.0, 0.0, 0.0
        s.fu, s.ff, s.vu, s.vf, s.pu, s.pf = ([0.0, 0.0] for _ in range(6))      # 腕のつなぎ: 移り始めた時の角度と速さ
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
            if s.t < 1 and not s.going() and s.clip is None:
                s.lift[i] = up * math.sin(math.pi * q) * min(1.0, abs(d) / .1)
        return v, s.wa + (s.wb - s.wa) * k

    def going(s):
        return bool(s.clip is None and s.pose and s.pose.get('beats'))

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
            s.h[i] = HandGoal(4, upper=ru + (at(A, t) - ru) * s.size, flex=rf + (at(E, t - e) - rf) * s.size, turn=at(W, t - w_) * s.size - 18 * math.tanh(p['wristDrag'] * s.size * drag / 18))

    def record(s):
        """人の動きの記録の、今のコマの形を b と手の目標に書く"""
        p, c, f = s.pose, s.clip, s.frame
        sz, sg, calm, lf = s.size if c.get('beats', 0) > 0 else 1.0, -1 if s.mir else 1, p.get('calm', 0), c['loopFrom']
        amp = 1 - .65 * smooth01((s.since - calm) / calm) if calm > 0 and lf >= 0 else 1.0       # 長く続く時は、だんだん小さく

        def at(k):
            x, v = motion_at(c, k, f), (c.get(k) or [0.0])[max(0, lf):]
            return x if amp >= 1 else sum(v) / len(v) * (1 - amp) + x * amp
        feet = bool(c.get('leftFootX'))
        go = .4 if feet and not any(l is not None and not l.lock for l in s.v.legs) else 1.0      # 足先が絵に無いキャラは、踏みかえずに、その場でゆれるだけ
        s.b[0], s.b[3] = sg * (p.get('headRoll', 0.0) + sz * at('headRoll')), sg * (p.get('lean', 0.0) + sz * at('lean'))
        s.b[4], s.b[5] = sg * (p.get('hipsX', 0.0) + sz * go * at('hipsX')), p.get('hipsY', 0.0) + sz * max(0.0, at('hipsY'))      # 腰は、立った高さより上げない
        for i in range(2):
            side = 'left' if (i == 0) != s.mir else 'right'
            if feet:
                s.b[7 + i], s.lift[i] = sg * sz * at(side + 'FootX'), sz * max(0.0, at(side + 'FootLift'))
            m = s.v.arms[i]
            s.h[i] = HandGoal()
            if m is not None:
                ru, rf = m.rest_angles()
                s.h[i] = HandGoal(4, upper=ru + (at(side + 'Arm') - ru) * sz, flex=rf + (at(side + 'Elbow') - rf) * sz, turn=sz * at(side + 'Wrist'))

    def play(s, pose, mirror=False, seconds=None):
        """pose=None でふだんの姿勢へ戻す"""
        s.a, s.wa = s.now()
        k = smooth01(s.t)
        for i in range(2):
            s.ca[i] += (s.h[i].contact - s.ca[i]) * k
            s.ta[i] = s.g.hands[i].turn
            if s.v.arms[i] is not None:
                m = s.v.arms[i]
                s.fu[i], s.ff[i] = m.tu, m.tf
                s.vu[i], s.vf[i] = ((m.tu - s.pu[i]) / s.last_dt, (m.tf - s.pf[i]) / s.last_dt) if s.last_dt > 0 else (0.0, 0.0)
                f = s.v.chest_local(s.v.contact_point(i))
                s.g.hands[i].from_x, s.g.hands[i].from_y = f
        p = pose or {}
        s.pose, s.beat, s.mir = pose, 0.0, bool(mirror)
        s.frame, s.since, s.clip = 0.0, 0.0, s.motions.get(p.get('motion') or None)
        s.b = [float(p.get(n, 0.0)) for n in NUM] + [0.0, 0.0]
        hs = [hand_goal(p.get('left')), hand_goal(p.get('right'))]
        if mirror:
            hs.reverse()
            s.b = [-v if n in ('headRoll', 'yaw', 'lean', 'hipsX', 'hipsRoll') else v for n, v in zip(NUM, s.b)] + [0.0, 0.0]
        s.h = hs
        if s.going():
            s.lay(pose)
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
        s.since += dt
        if s.clip is not None:
            c = s.clip
            n = len(c['leftArm']) - max(0, c['loopFrom'])
            s.frame += dt * s.pose.get('motionSpeed', 1.0) * (n / (c['beats'] * 60 / s.pose.get('bpm', 120.0)) * s.tempo if c.get('beats', 0) > 0 else c['fps'])
            s.record()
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
        k, kw, st = smooth01(s.t), swing((s.t - .2) / .8, 0.0), s.pose.get('settle', .5) if s.pose else .3
        for i in range(2):
            h, o, m = s.h[i], g.hands[i], s.v.arms[i]
            o.mix = m is not None
            if m is not None:
                e = CARRY * (1 - math.exp(-s.since / CARRY))
                o.from_u, o.from_f, s.pu[i], s.pf[i] = s.fu[i] + s.vu[i] * e, s.ff[i] + s.vf[i] * e, m.tu, m.tf
            o.w_u, o.w_f = swing(s.t / .85, st), swing((s.t - .1) / .9, st)
            o.kind, o.x, o.y, o.anchor, o.along, o.outward = h.kind, h.x, h.y, h.anchor, h.along, h.outward
            q = g.feet[i]
            q.dx, q.dy, q.tilt = v[7 + i] * U, -s.lift[i] * U, 0.0
            q.planted = 1 - (min(1.0, s.lift[i] / .05) if s.lift[i] > 0 else 0.0)
            o.upper, o.flex = h.upper, h.flex
            o.contact = s.ca[i] + (h.contact - s.ca[i]) * k
            o.turn = s.ta[i] + (h.turn - s.ta[i]) * kw
            o.blend = s.t
        s.last_dt = dt
