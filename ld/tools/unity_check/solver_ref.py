# 全身の解き(ld/rig/solver.py・pose.py)の答え合わせの材料を作り、決まりを守っているかを数える。solver_check.sh から使う。
#   python3 solver_ref.py make <出力フォルダ>     … 骨(rig_*.json)・目標の列(in.txt)・Python の答え(py.txt)を書き、可動域・飛び・足のずれを数える
#   python3 solver_ref.py compare <フォルダ>      … C# の答え(cs.txt)と比べる
#   python3 solver_ref.py draw <出力フォルダ>     … 棒人間の連続画像(Pillow が要る)
import glob, json, math, os, random, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
RIG = os.path.join(HERE, '..', '..', 'rig')
sys.path.insert(0, RIG)
import solver as V
import pose as Q
POSES = os.path.join(RIG, 'poses.json')
CHARS = os.environ.get('LD_CHARS') or os.path.join(HERE, '..', '..', '..', 'chars')
DT = 1 / 60


def r8(v):
    """1/8 画素にそろえる(C# は骨を float で読むので、どちらでもぴったり同じ数になるように)"""
    return round(v * 8) / 8


def skeleton(cx, neck, chin, top, hip, chest, sh, el, wr, ft, leg=None, clav=20, swap=False, jit=None, drop=(), limits=None, size=(864, 1152)):
    """画面の左側の点から、左右対称の骨の一覧を作る(jit で左右を少しずつ変える)。人の右手=画面の左(swap で名前を逆に)"""
    j = jit or (lambda: 0.0)
    b = []

    def add(n, p, h, t):
        if n in drop:
            return
        o = dict(name=n, parent=p, head=[r8(h[0]), r8(h[1])], tail=[r8(t[0]), r8(t[1])], width=30.0)
        k = next((k for k in (limits or {}) if n.endswith(k)), None)
        if k:
            o['limits'] = limits[k]
        b.append(o)
    mid = hip - (hip - chest) * .45
    add('Hips', '', (cx, hip), (cx, mid))
    add('Spine', 'Hips', (cx, mid), (cx, chest))
    add('Chest', 'Spine', (cx, chest), (cx, neck))
    add('Neck', 'Chest', (cx, neck), (cx, chin))
    add('Head', 'Neck', (cx, chin), (cx, top))
    for s, m in (('Right', 1), ('Left', -1)):
        if swap:
            s = 'Left' if s == 'Right' else 'Right'
        f = lambda p: (cx + m * (p[0] - cx) + j(), p[1] + j())
        S, E, W, T = f(sh), f(el), f(wr), f(ft)
        add(s + 'Shoulder', 'Chest', f((cx - clav, sh[1] - 5)), S)
        add(s + 'UpperArm', s + 'Shoulder', S, E)
        add(s + 'LowerArm', s + 'UpperArm', E, W)
        add(s + 'Hand', s + 'LowerArm', W, T)
        if leg:
            H, K, A, O = map(f, leg)
            add(s + 'UpperLeg', 'Hips', H, K)
            add(s + 'LowerLeg', s + 'UpperLeg', K, A)
            add(s + 'Foot', s + 'LowerLeg', A, O)
    return dict(schema=1, image=dict(w=size[0], h=size[1]), bones=b)


# 妖夢の腕は arm_layout.json の支点、それ以外の点は立ち絵から目で読んだ点(確かめ用。本物は ld.py rig が測る)
YOUMU = dict(cx=430, neck=310, chin=275, top=100, hip=575, chest=440, sh=(364.6, 341.4), el=(334.8, 463.4), wr=(282.9, 584), ft=(250, 640),
             leg=[(388, 600), (372, 825), (362, 1005), (362, 1085)])
MOKOU = dict(cx=430, neck=390, chin=350, top=120, hip=690, chest=560, sh=(359, 367), el=(330, 478), wr=(283, 619), ft=(262, 690))
CHIBI = dict(cx=430, neck=560, chin=530, top=180, hip=760, chest=650, sh=(365, 585), el=(330, 670), wr=(300, 750), ft=(285, 800),
             leg=[(400, 780), (395, 900), (392, 1010), (392, 1060)])
DEPTH = {'UpperLeg': dict(flex=[0, 90]), 'LowerLeg': dict(flex=[0, 130]), 'Head': dict(yaw=[-40, 40], pitch=[-20, 25]), 'Neck': dict(rot=[-20, 20], twist=[-20, 20], flex=[-5, 10]), 'Chest': dict(twist=[-15, 15])}


LOCK = {'LowerLeg': dict(rot=[0, 0]), 'Foot': dict(rot=[0, 0])}     # 膝から先が絵の外


def rigs():
    out = [('妖夢の寸法', skeleton(**YOUMU)), ('妹紅の寸法(脚なし)', skeleton(**MOKOU)), ('頭の大きい体', skeleton(**CHIBI)),
           ('奥行きの絵あり', skeleton(limits=DEPTH, **YOUMU)), ('左右の名前が逆', skeleton(swap=True, **YOUMU)),
           ('手・足・肩の骨なし', skeleton(drop=('LeftHand', 'RightHand', 'LeftFoot', 'RightFoot', 'LeftShoulder', 'RightShoulder'), **YOUMU)),
           ('背骨が1本', None), ('膝から先が絵の外', skeleton(limits=LOCK, **YOUMU))]
    r = skeleton(**YOUMU)
    r['bones'] = [b for b in r['bones'] if b['name'] != 'Spine']
    for b in r['bones']:
        b['parent'] = 'UpperChest' if b['name'] == 'Neck' else b['parent']     # 無い骨(UpperChest・Spine)が親と書いてある
    out[6] = (out[6][0], r)
    R = random.Random(11)
    for i in range(12):
        u = R.uniform
        neck, tor, w = u(250, 500), u(150, 330), u(45, 95)
        al, ll, a0 = u(.7, 1.25) * tor, u(.8, 1.9) * tor, u(-5, 40)
        a1, sp = a0 + u(-12, 25), u(-3, 9)
        p = lambda o, a, l: (o[0] - l * math.sin(math.radians(a)), o[1] + l * math.cos(math.radians(a)))
        sh = (430 - w, neck + u(10, 35))
        el = p(sh, a0, al * .5)
        wr = p(el, a1, al * .5)
        H = (430 - w * u(.4, .7), neck + tor + 20)
        K = p(H, sp, ll * .52)
        A = p(K, sp + u(-9, 7), ll * .48)
        out.append(('でたらめな体%d' % (i + 1), skeleton(430, neck, neck - u(20, 45), neck - u(120, 320), neck + tor, neck + tor * u(.4, .6), sh, el, wr, p(wr, a1 + u(-10, 10), al * .2),
                   leg=[H, K, A, p(A, 0, ll * .15)], jit=lambda: R.uniform(-5, 5), limits=DEPTH if i % 4 == 3 else None)))
    for f in sorted(glob.glob(os.path.join(CHARS, '*', 'rig', 'rig.json'))):       # 絵から測った本物の骨(あれば)
        r = json.load(open(f, encoding='utf-8'))
        if len(r['bones']) > 5:
            for b in r['bones']:
                b['head'], b['tail'] = [r8(v) for v in b['head']], [r8(v) for v in b['tail']]
            out.append((os.path.basename(os.path.dirname(os.path.dirname(f))), r))
    return out


def goals(R, s, frames):
    """目標の列。止まっている目標・なめらかに動く目標・急に飛ぶ目標を混ぜる"""
    U, g = s.U, V.Goal()
    nx, ny = s.J[-1]
    hx, hy = s.J[0]
    seg = []

    def pick():
        d = {}
        d['head'] = (nx + R.uniform(-.7, .7) * U, ny + R.uniform(-.3, .6) * U, R.choice([0, 0, 1, .5]))
        d['roll'] = (R.uniform(-45, 45), R.choice([.3, 1]))
        d['face'] = (R.uniform(-70, 70), R.uniform(-30, 30))
        d['hips'] = (R.uniform(-.5, .5) * U, R.uniform(-.3, 1) * U, R.choice([0, 0, 1]))
        d['hr'] = (R.uniform(-15, 15), R.choice([0, 0, 1]))
        d['lean'] = (R.uniform(-25, 25), R.choice([0, 0, 1]))
        d['hands'] = [(R.choice([0, 1, 1, 2, 4]), nx + R.uniform(-2.2, 2.2) * U, ny + R.uniform(-1.2, 2.5) * U, R.choice(['Head', 'Chest', 'OtherUpperArm', 'OtherLowerArm', 'OwnUpperLeg', 'Hips', 'ない骨']),
                       R.uniform(-.2, 1.2), R.uniform(-1, 1), R.choice([0, 0, .5, 1]), R.uniform(-30, 45), R.choice([1, 1, .6])) for _ in range(2)]
        d['feet'] = [(R.choice([0, 0, R.uniform(-.5, .5) * U]), R.choice([0, 0, -R.uniform(0, .5) * U]), R.choice([0, R.uniform(-15, 15)]), R.choice([1, 1, 0])) for _ in range(2)]
        return d
    a = pick()
    for f in range(frames):
        if f % 30 == 0:
            a, b, smooth = (pick() if f else a), pick(), R.random() < .5
        t = (f % 30) / 29 if smooth else 0.0
        L = lambda x, y: x + (y - x) * t
        g = V.Goal()
        g.head_x, g.head_y, g.head_pos_w = L(a['head'][0], b['head'][0]), L(a['head'][1], b['head'][1]), a['head'][2]
        g.head_roll, g.head_roll_w = L(a['roll'][0], b['roll'][0]), a['roll'][1]
        g.yaw, g.pitch = a['face']
        g.hips_dx, g.hips_dy, g.hips_w = L(a['hips'][0], b['hips'][0]), L(a['hips'][1], b['hips'][1]), a['hips'][2]
        g.hips_roll, g.hips_roll_w = a['hr']
        g.lean, g.lean_w = a['lean']
        for i in range(2):
            h, k = a['hands'][i], b['hands'][i]
            o = g.hands[i] = V.HandGoal(h[0], L(h[1], k[1]), L(h[2], k[2]), h[3], h[4], h[5], h[6], h[7])
            o.blend = h[8]
            o.upper, o.flex = L(h[5], k[5]) * 100 + 30, L(h[4], k[4]) * 160 - 90
            o.mix = h[6] == 1
            o.from_x, o.from_y = nx, ny + U * .5
            q = a['feet'][i]
            g.feet[i] = V.FootGoal(*q)
        seg.append(g)
    return seg


def pack(g):
    v = [g.head_x, g.head_y, g.head_pos_w, g.head_roll, g.head_roll_w, g.yaw, g.pitch, g.hips_dx, g.hips_dy, g.hips_w, g.hips_roll, g.hips_roll_w, g.lean, g.lean_w]
    for h in g.hands:
        v += [h.kind, h.x, h.y, h.anchor or '-', h.along, h.outward, h.contact, h.turn, h.from_x, h.from_y, h.blend, h.upper, h.flex, int(h.mix), h.from_u, h.from_f]
    for f in g.feet:
        v += [f.dx, f.dy, f.tilt, f.planted]
    return ' '.join(x if isinstance(x, str) else repr(float(x)) for x in v)


def answer(s):
    b = s.bones()
    v = [s.q[0] * s.U, s.q[1] * s.U] + [x for n in sorted(b) for x in (b[n]['rot'], b[n]['turn'], b[n]['flex'], b[n]['twist'], b[n]['scale'] * 100)]
    p = s.points()
    v += [c for n in sorted(p) if n in b for q in p[n] for c in q]
    return ' '.join('%.9g' % x for x in v)


class Rules:
    """可動域を越えない・1コマで飛ばない・地面に残した足がずれない、を数える"""

    def __init__(s):
        s.over = s.jump = s.slip = s.slide = 0.0
        s.n = 0
        s.slips, s.up, s.palm = [], set(), set()

    def look(s, v, g, before):
        s.n += 1
        D, e = V.DEG, 0.0
        for j in range(v.N):
            e = max(e, v.lo[j] - v.q[j], v.q[j] - v.hi[j])
            if j >= 2:
                s.jump = max(s.jump, abs(v.q[j] - before[0][j]) / D / DT / v.P['body_speed'])
        for i in range(2):
            a, l = v.arms[i], v.legs[i]
            if a:
                fl = a.flex()
                if a.direct:                                       # 角度で動かした腕だけ、前腕を外から上へ起こせる。戻る途中もそのまま数える
                    s.up.add(i)
                elif fl >= min(a.flo, a.f0w):
                    s.up.discard(i)
                lo, hi = a.hlo, a.hhi
                if g.hands[i].kind == 4 and g.hands[i].palm:       # 手のひらが見える絵では、手首を曲げてよい向きが左右逆になる。手の甲の絵に戻る途中もそのまま数える
                    s.palm.add(i)
                elif lo <= a.turn <= hi:
                    s.palm.discard(i)
                if i in s.palm:
                    lo, hi = min(lo, -hi), max(hi, -lo)
                e = max(e, a.lo - a.tu, a.tu - a.hi, (min(a.flo, a.f0w, -a.P['elbow_up'] * D) if i in s.up else min(a.flo, a.f0w)) - fl, fl - a.fhi, lo - a.turn, a.turn - hi)
                s.jump = max(s.jump, abs(a.tu - before[1][i][0]) / D / DT / v.P['arm_speed'], abs(a.tf - before[1][i][1]) / D / DT / v.P['arm_speed'])
            if l:
                fl = l.f0 - l.rk
                e = max(e, l.lo - l.ru, l.ru - l.hi, abs(l.rk) if l.lock else abs(fl) - l.khi, l.alo - l.ra, l.ra - l.ahi)
                s.jump = max(s.jump, *[abs(x - y) / D / DT / v.P['leg_speed'] for x, y in zip((l.ru, l.rk, l.ra), before[2][i])])
        s.over = max(s.over, e / D)

    @staticmethod
    def keep(v):
        return (list(v.q), [(a.tu, a.tf) if a else None for a in v.arms], [(l.ru, l.rk, l.ra) if l else None for l in v.legs])


def _walk(job):
    """1体分: でたらめな目標の列(pose=False)か、姿勢の呼び出し(pose=True)"""
    i, r, pose = job
    rule, lines, ans = Rules(), [], []
    s = V.Solver(r['bones'])
    R = random.Random(100 + i + 1000 * pose)
    if not pose:
        lines.append('rig %d' % i)
        for g in goals(R, s, 300):
            for h, m in zip(g.hands, s.arms):       # 角度でつなぐ時の始まりは、今の腕の角度(本番と同じ)
                if m is not None:
                    h.from_u, h.from_f = m.tu, m.tf
            k = rule.keep(s)
            s.step(g, DT)
            rule.look(s, g, k)
            lines.append('step ' + pack(g))
            ans.append(answer(s))
    else:                                       # 途中で別の姿勢へ・左右の入れ替え・ふだんへ戻す
        ps, g = Q.load(POSES), V.Goal()
        pl = Q.Player(s, g, Q.load_gestures(POSES))
        lines.append('pose %d' % i)
        for _ in range(12):
            p = R.choice(ps + [None])
            mi, sec = R.random() < .4, R.choice([None, .2])
            pl.play(p, mi, sec)
            lines.append('play %s %d %s' % (p['name'] if p else '-', mi, -1 if sec is None else sec))
            for _ in range(R.choice([10, 40, 300]) if p and (p.get('beats') or p.get('gesture')) else R.choice([10, 40])):   # くり返す動きは1回り(4秒)より長くも見る
                b = rule.keep(s)
                pl.update(DT)
                s.step(g, DT)
                rule.look(s, g, b)
                lines.append('tick')
                ans.append(answer(s))
    return lines, ans, rule.n, rule.over, rule.jump


def _still(r):
    """何も目標が無い時の角度と、腰を動かして止めた時の、地面に残した足のずれ(胴の長さに対する %)"""
    s = V.Solver(r['bones'])
    for _ in range(20):
        s.step(V.Goal(), DT)
    b = s.bones().values()
    z, slip = max(max(abs(v['turn']) for v in b), max(abs(v['scale'] - 1) for v in b)), []
    if s.legs[0] is not None and not s.legs[0].lock_a and s.legs[0].hi > s.legs[0].lo:
        for dx, dy in ((0, .05), (0, .15), (0, 1), (.3, 0), (-.3, .1), (0, -.3)):
            s = V.Solver(r['bones'])
            g = V.Goal()
            g.hips_dx, g.hips_dy, g.hips_w = dx * s.U, dy * s.U, 1
            for _ in range(80):
                s.step(g, DT)
            for i in range(2):
                l, m = s.legs[i], s.m[i]
                hx, hy = s._at(0, s.hip[i])
                _, a = l.joints(m * hx, hy, m * s.A[0])
                slip.append(math.hypot(a[0] - l.A[0], a[1] - l.A[1]) / s.U * 100)
    return z, slip


def make(out):
    from multiprocessing import Pool
    os.makedirs(out, exist_ok=True)
    all_ = [r for _, r in rigs()]
    for i, r in enumerate(all_):
        json.dump(r, open('%s/rig_%d.json' % (out, i), 'w'), ensure_ascii=False)
    with Pool(min(4, os.cpu_count() or 1)) as pool:
        W = pool.map(_walk, [(i, r, False) for i, r in enumerate(all_)] + [(i, all_[i], True) for i in range(8)], chunksize=1)
        T = pool.map(_still, all_, chunksize=1)
    open(out + '/in.txt', 'w').write('\n'.join(x for w in W for x in w[0]) + '\n')
    open(out + '/py.txt', 'w').write('\n'.join(x for w in W for x in w[1]) + '\n')
    n, over, jump, z = sum(w[2] for w in W), max(w[3] for w in W), max(w[4] for w in W), max(t[0] for t in T)
    slip = sorted(x for t in T for x in t[1])
    print('   %d 体の骨、%d 姿勢' % (len(all_), n))
    print('   何も目標が無い時の角度のずれ 最大 %.6f 度' % z)
    print('   可動域からのはみ出し 最大 %.6f 度' % over)
    print('   1コマの角度の変化 速さの上限に対して 最大 %.4f 倍' % jump)
    print('   地面に残した足のずれ(腰を無理な所へ動かした時も含む、胴の長さに対して) 真ん中 %.3f%% 最大 %.2f%%' % (slip[len(slip) // 2], slip[-1]))
    ok = z < 1e-6 and over < 1e-6 and jump <= 1.0001 and slip[-1] < 3.0
    print('   合格' if ok else '   不合格')
    sys.exit(0 if ok else 1)


def _shaky(i, r, eps=1e-9):
    """目標を 1e-9 画素だけ動かして Python で解き直し、答えが 0.01 より変わる姿勢(同じくらい良い答えが2つある所。計算の端数だけで分かれる)"""
    A = []
    for e in (0, eps):
        s, R, J, o = V.Solver(r['bones']), random.Random(100 + i), random.Random(5), []
        for g in goals(R, s, 300):
            for h, m in zip(g.hands, s.arms):       # 角度でつなぐ時の始まりは、今の腕の角度(本番と同じ)
                if m is not None:
                    h.from_u, h.from_f = m.tu, m.tf
            g.hips_dx, g.head_x, g.head_y = g.hips_dx + e * J.random(), g.head_x + e * J.random(), g.head_y + e * J.random()
            s.step(g, DT)
            o.append([float(x) for x in answer(s).split()])
        A.append(o)
    return {i * 300 + k for k, (a, b) in enumerate(zip(*A)) if max(abs(x - y) for x, y in zip(a, b)) > .01}


def compare(out):
    P, C = [open('%s/%s.txt' % (out, n)).read().strip().split('\n') for n in ('py', 'cs')]
    if len(P) != len(C):
        print('   不合格: 行の数が違う %d %d' % (len(P), len(C)))
        sys.exit(1)
    worst, at, big, D = 0.0, -1, [], []
    for i, (p, c) in enumerate(zip(P, C)):
        a, b = p.split(), c.split()
        if len(a) != len(b):
            print('   不合格: %d 行目の数が違う' % i)
            sys.exit(1)
        d = max(abs(float(x) - float(y)) for x, y in zip(a, b))
        D.append(d)
        big += [i] if d > .01 else []
        if d > worst:
            worst, at = d, i
    print('   %d 姿勢: 角度(度)・縮み(%%)・関節の位置(画素)の差 最大 %.6f(%d 番目)、0.01 を越えた姿勢 %d' % (len(P), worst, at, len(big)))
    if big:                                     # 端数だけで答えが分かれる姿勢は、C# と Python の違いではないので除く
        J = [r for _, r in rigs()]
        two = set().union(*[_shaky(k, J[k]) for k in sorted({i // 300 for i in big}) if k < len(J)])
        print('   そのうち、目標を 1e-9 画素動かすだけで Python の答えも分かれる姿勢 %d' % len(two & set(big)))
        worst = max(d for i, d in enumerate(D) if i not in two)
    print('   合格(差 0.01 以内)' if worst <= .01 else '   不合格')
    sys.exit(0 if worst <= .01 else 1)


if __name__ == '__main__':
    if sys.argv[1] == 'draw':
        import solver_draw
        solver_draw.main(sys.argv[2])
    else:
        globals()[sys.argv[1]](sys.argv[2])
