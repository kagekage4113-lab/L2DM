"""身ぶり(手を振る・ピースなど)の、1つの時刻の値を出す。Unity の LDGesture.cs と同じ計算。割り付けは poses.json の gestures(入れ方は gesture_import.py)"""
import math
import struct

AXES = ('arm elbow wrist arm2 elbow2 wrist2 yaw pitch headRoll lean hipsX lift shrug gazeX gazeY lidL lidR smileL smileR brow browIn side grip '
        'curl0 curl1 curl2 curl3 curl4 fan0 fan1 fan2 fan3 fan4').split()
DEEP_FROM, DEEP_KEEP = 90.0, 0.6        # 前腕を外から上へ起こす時、この角度(度)より先は、曲げをこの割合に浅くする


def single(v):
    """C# は割り付けの数字を float で持つので、同じ所で丸める(終わりのコマが1つずれないように)"""
    return struct.unpack('f', struct.pack('f', v))[0]


def neutral(a):
    return 1.0 if a in ('lidL', 'lidR') else 0.0


def palm(hand):
    """手のひらの側が見える手の絵か(手首を曲げてよい向きが、手の甲の絵と左右逆になる)"""
    return bool(hand) and hand not in ('rest', 'default', 'original')


class Run:
    def __init__(s, g, upper, flex, upper2, flex2):
        s.g, s.t, s.leaving, s.wait, s.line = g, 0.0, False, 0.0, {}
        for t in g['tracks']:
            a, k = t['axis'], t['keys']
            if a not in AXES or len(k) < 2:
                continue
            x, y = [0.0], [neutral(a)]
            for i in range(len(k) // 2):
                q = single(k[2 * i + 1])
                if a in ('arm', 'arm2'):
                    q = -q + (6 - (upper if a == 'arm' else upper2)) * min(1.0, abs(q) / 40)
                elif a in ('elbow', 'elbow2'):
                    r = flex if a == 'elbow' else flex2
                    q += (-2 - r) * min(1.0, abs(q) / 75)
                    if q + r < -DEEP_FROM:
                        q = -DEEP_FROM + (q + r + DEEP_FROM) * DEEP_KEEP - r
                x.append(single(k[2 * i]))
                y.append(q)
            x.append(single(g['seconds']))
            y.append(neutral(a))
            m = [0.0] * len(x)
            for i in range(1, len(x) - 1):
                h0, h1 = x[i] - x[i - 1], x[i + 1] - x[i]
                if h0 <= 0 or h1 <= 0:
                    continue
                p, q = (y[i] - y[i - 1]) / h0, (y[i + 1] - y[i]) / h1
                if p * q > 0:
                    m[i] = 2 * p * q / (p + q)
            s.line[a] = (x, y, m)
        s.sample()

    def at(s, a, t):
        if a not in s.line:
            return neutral(a)
        x, y, m = s.line[a]
        n = len(x)
        if t <= x[0]:
            return y[0]
        if t >= x[-1]:
            return y[-1]
        i = 0
        while i < n - 2 and t > x[i + 1]:
            i += 1
        h = x[i + 1] - x[i]
        if h <= 0:
            return y[i + 1]
        u = (t - x[i]) / h
        w = 1 - u
        return y[i] + (y[i + 1] - y[i]) * (u * u * (3 - 2 * u)) + h * u * w * (w * m[i] - u * m[i + 1])

    def sample(s):
        s.v = {a: s.at(a, s.t) for a in AXES}

    @property
    def has_arms(s):
        return 'arm' in s.line

    @property
    def stays(s):
        return s.g.get('stayTo', 0) > s.g.get('stayFrom', 0)

    @property
    def hand(s):
        h = ''
        for q in s.g.get('hands', []):
            if s.t >= single(q['t']):
                h = q['hand'] or ''
        return h

    def step(s, dt, hold):
        """dt 秒進める。hold: 待つ所で待つ。終わったら False"""
        a, b = single(s.g.get('stayFrom', 0)), single(s.g.get('stayTo', 0))
        if s.stays and hold and not s.leaving and s.t + dt >= a:
            L = b - a
            s.wait = max(1e-9, s.t + dt - a) if s.wait <= 0 else s.wait + dt
            s.t = a + L * (.5 - .5 * math.cos(math.pi * s.wait / (2 * L)))
        else:
            s.t += dt
        end = s.t >= single(s.g['seconds'])
        if end:
            s.t = single(s.g['seconds'])
        s.sample()
        return not end
