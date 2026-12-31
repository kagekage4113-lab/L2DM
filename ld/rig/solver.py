# 全身の解き(2D): 頭・両手・両足・腰の目標から、人の可動域の中で全身の骨の角度を決める。
#   Unity の LDRigSolverCore.cs と同じ計算(答え合わせ用。式を変える時は必ず両方を変え、solver_check.sh を通す)。
#   考え方は VR の全身 IK と同じ「目標を置くと体が付いてくる」形。市販品のコードは使っていない(すべてここで書いた式)。
#
# 座標: 元絵の画素、y は下向き。角度の「画面の回り」は、画面で時計回りが正。
# 可動域と「骨の値」は人の体の向き: 腕・脚は外へ上げる/開く向きが正、肘・膝は曲げが正、手首は親指側が正。体の真ん中の骨は時計回りが正
#   (R1 の LDRigBones と同じ向き。違うのは膝だけ: 正面で膝を外へ曲げるとすねは内へ回るので、画面の回り turn をそのまま使うこと)。
#   体の左右は名前(Left/Right)ではなく、絵の中の位置で決める(画面の左にある腕は、左へ上げるのが外)。
#
# 順番: 1) 胴(腰の位置と傾き・背骨・首・頭・肩の付け根)を、目標と可動域から一度に解く。足は地面に残す(脚の可動域を越える所まで腰は動かない)
#       2) 胴を少し遅れて付いて行かせる  3) 腕(今の LDArmIK と同じ式)  4) 脚(足首の位置を必ず守る)  5) 顔の向きを頭・首・背骨で分ける
import math

PI = math.pi
DEG = math.pi / 180.0


def wrap(a):
    a = math.fmod(a + PI, 2 * PI)
    if a < 0:
        a += 2 * PI
    return a - PI


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def smooth01(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def over(v, e):
    """0 を越えた分。越え始めだけなだらか(解く時に境目で止まらないように)"""
    return 0.0 if v <= 0 else v * v / (v + e)


def flex_of(l1, l2, d):
    """2本の骨の端から端までが d の時の、曲げの大きさ(0 でまっすぐ)"""
    return PI - math.acos(clamp((l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2), -1.0, 1.0))


def rot(x, y, a):
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


KNEE_SIDE = 4.   # 正面の絵だけの脚で、膝が画面の横へずれてよい角度(度)。人の膝は前後にしか曲がらない。ほんの少しだけ残すと、腰が下がった時に脚が棒に見えない。これより大きいとO脚に見える
HIP_SIDE = (-10., 25.)   # 正面の1枚の絵で、脚を内へ・外へ動かしてよい角度(度)。人の股関節は内転20・外転45度までだが、それより手前で脚がスカートの横から出て、体から離れて見える
HEAD_UP = .7      # 頭の回る中心の高さ(0 = あごの所、1 = 目の高さ)
EYE_RATIO = .25   # 目の位置が分からない時の、あごから頭のてっぺんまでに対する目の高さ


def head_pivot(chin, top, eye_y=None, up=HEAD_UP):
    """頭の回る中心(頭蓋骨の付け根、耳の下の高さ)。chin: rig.json の Head の点、top: 頭の先、eye_y: 目の高さ。LDRigNeck.HeadPivot と同じ"""
    h = chin[1] - top[1]
    t = EYE_RATIO if eye_y is None or abs(h) < 1e-6 else (chin[1] - eye_y) / h
    t = up * max(0., min(.6, t))
    return chin[0] + t * (top[0] - chin[0]), chin[1] + t * (top[1] - chin[1])


# 動きの設定(Unity では Inspector の項目)。長さは「胴の長さ」(腰から首の付け根まで)に対する割合
DEFAULTS = dict(
    # 体が付いてくる強さ
    head_pos=1.0, head_roll=1.0, hips_pos=1.5, hips_roll=3.0, leg_keep=6.0,
    aim_step=0.15, aim_turn=10.0,
    reach_pull=0.28, reach_start=1.0, reach_cap=0.3, balance=0.30,
    stiff_hips=0.15, stiff_hips_y=0.30, stiff_hips_roll=1.00, stiff_spine=0.15, stiff_neck=0.10, stiff_head=0.10, stiff_clav=0.08,
    # 腕(LDArmIK と同じ)
    arm_follow=0.06, arm_speed=600.0, elbow_up=110.0, direct_follow=.02, rest_snap=0.03, arm_min_scale=0.5, elbow_ext=5.0, hand_follow=0.08,
    # 胴
    body_follow=0.12, body_speed=240.0, hips_speed=4.0,
    # 脚
    leg_soft=0.05, knee_side=0.0, knee_forward=1.0, foot_tilt=10.0, foot_follow=0.08, foot_speed=6.0, leg_speed=600.0, knee_ext=5.0,
    # 可動域(rig.json に無い骨に使う標準。度)
    lim_neck=22.0, neck_share=0.5, head_up=HEAD_UP, lim_spine=12.0, lim_hips_roll=12.0, lim_clav_up=15.0, lim_clav_down=5.0,
    lim_face=15.0,
)
LIMITS = dict(UpperArm=(-40.0, 100.0), LowerArm=(0.0, 135.0), Hand=(-35.0, 20.0), UpperLeg=(-15.0, 45.0), LowerLeg=(0.0, 140.0), Foot=(-20.0, 20.0))
ITERS = 20


class HandGoal:
    """手の目標。kind: 0=ふだんの姿勢 1=画面の点(x,y) 2=体の場所(anchor の骨に沿って along、自分の側へ outward。骨の長さが 1) 4=腕の角度を直に(upper: 真下から外へ、flex: ひじの曲げ。マイナスで前腕を外から上へ。度)
    contact: 目標に当てる所(0=手首 1=指先)。turn: 手首の返し(度、親指側が正)。
    blend が 1 より小さい間は、from(胸に付いた点)から目標へ移る途中。"""
    __slots__ = ('kind', 'x', 'y', 'anchor', 'along', 'outward', 'contact', 'turn', 'from_x', 'from_y', 'blend', 'upper', 'flex', 'mix', 'from_u', 'from_f', 'w_u', 'w_f')

    def __init__(s, kind=0, x=0.0, y=0.0, anchor='', along=0.0, outward=0.0, contact=0.0, turn=0.0, upper=0.0, flex=0.0):
        s.kind, s.x, s.y, s.anchor, s.along, s.outward, s.contact, s.turn = kind, x, y, anchor, along, outward, contact, turn
        s.from_x = s.from_y = 0.0
        s.blend, s.upper, s.flex = 1.0, upper, flex
        s.mix, s.from_u, s.from_f = False, 0.0, 0.0      # mix: 手の位置ではなく、腕の角度のままでつなぐ
        s.w_u = s.w_f = 1.0                              # 上腕とひじの、移った割合(0〜1、少し行き過ぎてもよい)


class FootGoal:
    """足の目標。dx,dy: 元の足首の位置からのずれ(画素)。tilt: 足の傾き(度、画面の回り)。planted: 地面に残す強さ(1=残す。0=上げた足。腰を引き止めない)"""
    __slots__ = ('dx', 'dy', 'tilt', 'planted')

    def __init__(s, dx=0.0, dy=0.0, tilt=0.0, planted=1.0):
        s.dx, s.dy, s.tilt, s.planted = dx, dy, tilt, planted


class Goal:
    def __init__(s):
        s.head_x = s.head_y = 0.0      # 頭の付け根(Head の head)の目標(画素)
        s.head_pos_w = 0.0
        s.head_roll = 0.0              # 頭の傾き(度、画面の回り)
        s.head_roll_w = 0.3
        s.yaw = s.pitch = 0.0          # 顔の向き(度。右・下が正)
        s.hips_dx = s.hips_dy = 0.0    # 腰のずれ(画素)
        s.hips_w = 0.0
        s.hips_roll = 0.0
        s.hips_roll_w = 0.0
        s.lean = 0.0                   # 背骨を横へ曲げる(度)
        s.lean_w = 0.0
        s.hands = [HandGoal(), HandGoal()]
        s.feet = [FootGoal(), FootGoal()]


class Arm:
    """2本の骨の腕。LDArmIK.cs と同じ式(肩を寄せる上限の外は上腕を短く見せて届かせる)。座標は「画面左の腕の向き」にそろえてある"""

    def __init__(s, S, E, W, tip, lim_u, lim_f, lim_h, P):
        s.S, s.E, s.W, s.tip, s.P = S, E, W, tip, P
        s.L1 = math.hypot(E[0] - S[0], E[1] - S[1])
        s.L2w = math.hypot(W[0] - E[0], W[1] - E[1])
        s.au0 = math.atan2(E[1] - S[1], E[0] - S[0])
        s.af0w = math.atan2(W[1] - E[1], W[0] - E[0])
        s.f0w = -wrap(s.af0w - s.au0)
        s.lo, s.hi = lim_u[0] * DEG, lim_u[1] * DEG
        s.flo, s.fhi = min(lim_f[0], -P['elbow_ext']) * DEG, lim_f[1] * DEG
        s.lock = lim_f[0] == lim_f[1]
        if s.lock:                              # 肘を動かさない腕(絵がまだ無い)は、描かれた曲げのまま
            s.flo = s.fhi = s.f0w
        s.hlo, s.hhi = -lim_h[1] * DEG, -lim_h[0] * DEG       # 中では小指側を正に数える(LDArmIK と同じ)
        s.min_scale = P['arm_min_scale']
        s.tu = s.tf = s.turn = 0.0
        s.tk = 1.0
        s.direct = False                                    # 手首の目標ではなく、角度で動かしているか
        s.body_goal = False
        s.set_contact(0.0)

    def set_contact(s, c):
        """目標に当てる所(手首〜指先)を決め、肘からそこまでを1本の骨と見る"""
        x, y = s.W
        if c != 0.0 and s.tip is not None:
            hx, hy = rot(s.tip[0] - s.W[0], s.tip[1] - s.W[1], s.turn)
            x += c * hx
            y += c * hy
        s.C = (x, y)
        s.l2 = math.hypot(x - s.E[0], y - s.E[1])
        s.f0 = -wrap(math.atan2(y - s.E[1], x - s.E[0]) - s.au0)
        s.shift = s.f0 - s.f0w

    def angles_at(s, tx, ty, L1):
        vx, vy = tx - s.S[0], ty - s.S[1]
        d = math.hypot(vx, vy)
        l2, flo, fhi = s.l2, s.flo + s.shift, s.fhi + s.shift
        mag = flex_of(L1, l2, d)
        cur = s.f0 - s.tf
        fl = -mag if (mag <= -flo and cur < 0) else mag
        fl = clamp(fl, flo, fhi)
        ox, oy = L1 + l2 * math.cos(fl), -l2 * math.sin(fl)
        uu = wrap(math.atan2(vy, vx) - math.atan2(oy, ox) - s.au0)
        ok = True
        if not (s.lo <= uu <= s.hi):
            near = abs(wrap(uu - s.lo)) <= abs(wrap(uu - s.hi))
            inner = s.body_goal and tx > s.S[0]       # 体の場所への目標で、体の側にある: 体の前へ寄せて近づける(外へ回り込まない)
            near = near or inner
            ok = not near
            if abs(s.tu - s.lo) < DEG or inner:
                uu = s.lo
            elif abs(s.tu - s.hi) < DEG:
                uu = s.hi
            else:
                uu = s.lo if near else s.hi
            a1 = s.au0 + uu
            ex, ey = s.S[0] + L1 * math.cos(a1), s.S[1] + L1 * math.sin(a1)
            fl = clamp(-wrap(math.atan2(ty - ey, tx - ex) - a1), flo, fhi)
        return ok, uu, s.f0 - fl

    def angles(s, tx, ty):
        snap = s.P['rest_snap']
        if snap > 0 and math.hypot(tx - s.C[0], ty - s.C[1]) <= snap * (s.L1 + s.l2):
            return 0.0, 0.0, 1.0
        ok, u, f = s.angles_at(tx, ty, s.L1)
        km = s.min_scale
        if ok or km >= 1:
            return u, f, 1.0
        lo, hi = 1.0, -1.0
        for i in range(1, 17):
            kk = 1 - (1 - km) * i / 16.0
            if s.angles_at(tx, ty, s.L1 * kk)[0]:
                hi = kk
                break
            lo = kk
        if hi < 0:
            return u, f, 1.0
        for _ in range(12):
            m = 0.5 * (lo + hi)
            if s.angles_at(tx, ty, s.L1 * m)[0]:
                hi = m
            else:
                lo = m
        _, u, f = s.angles_at(tx, ty, s.L1 * hi)
        return u, f, hi

    def rest_angles(s):
        """描かれた姿勢の、上腕の向き(真下から外へ、度)と、ひじの曲げ(度)"""
        return s.au0 / DEG - 90, s.f0w / DEG

    def between(s, u, f, w_u, w_f, from_u, from_f):
        """前の角度から今の目標へ移る途中。行き過ぎても、可動域からは出さない"""
        return clamp(from_u + (u - from_u) * w_u, s.lo, s.hi), s.f0w - clamp(s.f0w - (from_f + (f - from_f) * w_f), min(s.flo, -s.P['elbow_up'] * DEG), s.fhi)

    def step_angles(s, upper, flex, turn_goal, w_u, w_f, from_u, from_f, dt):
        """腕の角度を直に決めて1コマ進める。前腕は、体の前へも、外から上へも曲がる"""
        P, s.direct = s.P, True
        if s.lock:
            return
        u = clamp((90 + upper) * DEG - s.au0, s.lo, s.hi)
        f = s.f0w - clamp(flex * DEG, min(s.flo, -P['elbow_up'] * DEG), s.fhi)
        u, f = s.between(u, f, w_u, w_f, from_u, from_f)      # 前の姿勢の角度から移る
        k = 1 - math.exp(-dt / P['direct_follow'])
        lim = P['arm_speed'] * DEG * dt if P['arm_speed'] > 0 else 1e9
        s.tu += clamp(k * (u - s.tu), -lim, lim)
        s.tf += clamp(k * (f - s.tf), -lim, lim)
        s.tk += k * (1 - s.tk)
        s.turn += k * (clamp(turn_goal, s.hlo, s.hhi) - s.turn)

    def step(s, tx, ty, turn_goal, dt, mix=False, w_u=1.0, w_f=1.0, from_u=0.0, from_f=0.0):
        P, s.direct = s.P, bool(mix)
        if math.hypot(tx - s.S[0], ty - s.S[1]) >= 1e-6:
            u, f, k1 = s.angles(tx, ty)
            if mix:
                u, f = s.between(u, f, w_u, w_f, from_u, from_f)
            lim = P['arm_speed'] * DEG * dt if P['arm_speed'] > 0 else 1e9
            k = 1 - math.exp(-dt / P['arm_follow']) if P['arm_follow'] > 0 else 1.0
            s.tu += clamp(k * wrap(u - s.tu), -lim, lim)
            s.tf += clamp(k * (f - s.tf), -lim, lim)
            s.tk += k * (k1 - s.tk)
            if s.tk < 1:
                half = 0.5 * -s.lo
                floor = 1 - (1 - s.min_scale) * clamp(-s.tu / half, 0.0, 1.0) if half > 1e-6 else 1.0
                s.tk = min(max(s.tk, floor), 1.0)
        k = 1 - math.exp(-dt / P['hand_follow']) if P['hand_follow'] > 0 else 1.0
        s.turn += k * (clamp(turn_goal, s.hlo, s.hhi) - s.turn)

    def joints(s):
        """そろえた座標での 肘・手首・当てる所・指先"""
        a1 = s.au0 + s.tu
        e = (s.S[0] + s.L1 * s.tk * math.cos(a1), s.S[1] + s.L1 * s.tk * math.sin(a1))
        a2 = s.tu + s.tf
        hx, hy = rot(s.W[0] - s.E[0], s.W[1] - s.E[1], a2)
        w = (e[0] + hx, e[1] + hy)
        cx, cy = rot(s.C[0] - s.E[0], s.C[1] - s.E[1], a2)
        c = (e[0] + cx, e[1] + cy)
        t = w
        if s.tip is not None:
            hx, hy = rot(s.tip[0] - s.W[0], s.tip[1] - s.W[1], a2 + s.turn)
            t = (w[0] + hx, w[1] + hy)
        return e, w, c, t

    def flex(s):
        return s.f0w - s.tf


class Leg:
    """2本の骨の脚。足首の位置を守り、膝は外へ(または描いてある向きへ)曲げる。座標は「画面左の脚の向き」にそろえてある。
    膝を前へ曲げた絵がある時(可動域に flex がある時)は、曲げる面を前へ回し、画面では太もも・すねを短く見せる(素材を選ぶための値を出す)"""

    def __init__(s, H, K, A, lim_u, lim_k, lim_a, flex_u, flex_k, P):
        s.H, s.K, s.A, s.P = H, K, A, P
        s.L1 = math.hypot(K[0] - H[0], K[1] - H[1])
        s.L2 = math.hypot(A[0] - K[0], A[1] - K[1])
        s.au0 = math.atan2(K[1] - H[1], K[0] - H[0])
        s.f0 = -wrap(math.atan2(A[1] - K[1], A[0] - K[0]) - s.au0)
        s.dr = math.hypot(A[0] - H[0], A[1] - H[1])
        s.lo, s.hi = lim_u[0] * DEG, lim_u[1] * DEG
        s.lock = lim_k[0] == lim_k[1]             # 膝を動かさない脚(膝や足が絵の外)。腰を引き止めず、足首の横の位置だけを守って腰と一緒に上下する
        s.lock_a = lim_a[0] == lim_a[1]           # 足首を動かさない時は、足はすねと一緒に傾く
        s.klo, s.khi = min(-P['knee_ext'] * DEG, s.f0 if s.f0 < 0 else 0.0), max(lim_k[1] * DEG, abs(s.f0))
        s.alo, s.ahi = lim_a[0] * DEG, lim_a[1] * DEG
        s.flex_u, s.flex_k = flex_u * DEG, flex_k * DEG
        ks = P['knee_side']
        s.side = -1.0 if ks < 0 else 1.0          # 0(自動)の時は、両脚を見て Solver が決める
        s.ru = s.rk = s.ra = 0.0
        s.s1 = s.s2 = 1.0
        s.d1 = s.d2 = 0.0
        s.fx, s.fy, s.ft = A[0], A[1], 0.0

    def bend(s, d):
        """腰と足首の間が d の時の、膝の曲げ(外が正)と、まっすぐに近い所だけの小さな縮み"""
        f0s = 1.0 if s.f0 > 0 else (-1.0 if s.f0 < 0 else s.side)
        x = 1 - d / s.dr
        if x <= 0:
            D = s.L1 + s.L2                      # 伸び切った先は、c の半分まで伸ばして足を離さない
            return f0s * flex_of(s.L1, s.L2, min(d, D)), clamp(d / D, 1.0, 1 + 0.5 * s.P['leg_soft'])
        c = s.P['leg_soft']
        xe = x
        if c > 0:                                # 小さく腰が下がっただけなら、膝を曲げずに縮みで受ける(割合 c まで。膝が急に開かないように)
            q = x / c
            xe = x - c * (1 - x) * q / math.pow(1 + q * q * q, 1 / 3.0)
        if s.f0 * s.side >= 0:
            ph = s.side * flex_of(s.L1, s.L2, s.dr * (1 - xe))
        else:
            g = flex_of(s.L1, s.L2, (s.L1 + s.L2) * (1 - xe))
            ph = s.side * g + s.f0 * (1 - smooth01(g / (4 * abs(s.f0))))
        return ph, d / math.sqrt(s.L1 * s.L1 + s.L2 * s.L2 + 2 * s.L1 * s.L2 * math.cos(ph))

    def solve(s, hx, hy, pr, tx, ty, tilt):
        """→ (太ももの回り, 膝の回り, 足首の回り, 縮み2つ, 奥行きの角度2つ, はみ出し4つ)"""
        vx, vy = tx - hx, ty - hy
        d = max(math.hypot(vx, vy), 1e-6)
        ph, sc = (s.f0, 1.0) if s.lock else s.bend(d)
        ok = abs(ph) - s.khi
        pc = ph if s.lock else clamp(ph, -s.khi, s.khi)
        al = math.atan2(s.L2 * math.sin(pc), s.L1 + s.L2 * math.cos(pc))
        be = pc - al
        ca, cb, k1, k2, d1, d2 = al, be, 1.0, 1.0, 0.0, 0.0
        if ph > 0 and s.flex_u > 0 and s.flex_k > 0 and s.P['knee_forward'] > 0:
            sa, sb = math.sin(al), math.sin(be)
            top = max(sa, sb, 1e-9)
            ss = min(math.sin(90 * DEG * clamp(s.P['knee_forward'], 0.0, 1.0)), math.sin(min(s.flex_u, s.flex_k * 0.5, 90 * DEG)) / top)
            ss *= smooth01((ph - max(s.f0, 0.0)) / (15 * DEG))      # 絵に描いてある曲げは画面の中のまま。そこから曲げ始めると前へ回る
            cs = math.sqrt(max(0.0, 1 - ss * ss))
            ca, k1, d1 = math.atan2(sa * cs, math.cos(al)), math.hypot(math.cos(al), sa * cs), math.asin(clamp(sa * ss, -1.0, 1.0))
            cb, k2 = math.atan2(sb * cs, math.cos(be)), math.hypot(math.cos(be), sb * cs)
            d2 = d1 + math.asin(clamp(sb * ss, -1.0, 1.0))
        u0 = wrap(math.atan2(vy, vx) + ca - s.au0 - pr)
        u = clamp(u0, s.lo, s.hi)
        ou = abs(u0 - u)
        pp = ca + cb
        if ou > 0 and not s.lock:
            a1 = s.au0 + pr + u
            kx, ky = hx + s.L1 * k1 * sc * math.cos(a1), hy + s.L1 * k1 * sc * math.sin(a1)
            pp = clamp(-wrap(math.atan2(ty - ky, tx - kx) - a1), s.klo if s.side > 0 else -s.khi, s.khi)
        kt = s.f0 - pp
        need = wrap(tilt - (pr + u + kt))
        a = clamp(need, s.alo, s.ahi)
        raw = wrap(tilt - (pr + u0 + s.f0 - ca - cb))      # はみ出しは、止める前の角度で数える(解く時になめらかに変わるように)
        oa = 0.0 if s.lock_a else max(raw - s.ahi, s.alo - raw) - s.P['foot_tilt'] * DEG
        return u, kt, a, k1 * sc, k2 * sc, d1, d2, ou, ok, oa, d - s.L1 - s.L2

    def step(s, hx, hy, pr, tx, ty, tilt, U, dt):
        P = s.P
        k = 1 - math.exp(-dt / P['foot_follow']) if P['foot_follow'] > 0 else 1.0
        dx, dy = k * (tx - s.fx), k * (ty - s.fy)
        n, lim = math.hypot(dx, dy), (P['foot_speed'] * U * dt if P['foot_speed'] > 0 else 1e18)
        if n > lim:
            dx *= lim / n
            dy *= lim / n
        s.fx += dx
        s.fy += dy
        s.ft += k * wrap(tilt - s.ft)
        u, kt, a, s.s1, s.s2, s.d1, s.d2 = s.solve(hx, hy, pr, s.fx, s.fy, s.ft)[:7]
        lim = P['leg_speed'] * DEG * dt if P['leg_speed'] > 0 else 1e9
        s.ru += clamp(u - s.ru, -lim, lim)
        s.rk += clamp(kt - s.rk, -lim, lim)
        s.ra += clamp(a - s.ra, -lim, lim)

    def joints(s, hx, hy, pr):
        a1 = s.au0 + pr + s.ru
        kx, ky = hx + s.L1 * s.s1 * math.cos(a1), hy + s.L1 * s.s1 * math.sin(a1)
        vx, vy = rot(s.A[0] - s.K[0], s.A[1] - s.K[1], pr + s.ru + s.rk)
        return (kx, ky), (kx + vx * s.s2, ky + vy * s.s2)


def _limit(bone, key, default):
    v = (bone.get('limits') or {}).get(key) if bone else None
    return (float(v[0]), float(v[1])) if v and len(v) >= 2 else default


def share(total, limits, shares):
    """total を、それぞれの範囲(±)の中で shares の割合に分ける。あふれた分は残りの骨へ"""
    n = len(limits)
    out = [0.0] * n
    left, sg = abs(total), 1.0 if total >= 0 else -1.0
    free = [limits[i] > 0 and shares[i] > 0 for i in range(n)]
    for _ in range(n):
        w = sum(shares[i] for i in range(n) if free[i])
        if left <= 1e-12 or w <= 0:
            break
        q = min([left / w] + [(limits[i] - out[i]) / shares[i] for i in range(n) if free[i]])
        for i in range(n):
            if free[i]:
                out[i] += q * shares[i]
                if limits[i] - out[i] <= 1e-12:
                    free[i] = False
        left -= q * w
    return [sg * v for v in out]


SIDES = ('Left', 'Right')


class Solver:
    def __init__(s, bones, params=None):
        """bones: rig.json の bones(name, parent, head, tail, limits)。足りない腕・脚はその分だけ動かさない"""
        s.P = P = dict(DEFAULTS)
        P.update(params or {})
        B = {b['name']: b for b in bones}
        s.B = B
        for n in ('Hips', 'Neck', 'Head'):
            if n not in B:
                raise ValueError('全身の解き: 骨 %s がありません' % n)
        up = {'UpperChest': 'Chest', 'Chest': 'Spine', 'Spine': 'Hips'}

        def par(n):                             # 書いてある親の骨が無ければ、その上の標準の親へつなぐ(R1 の Skeleton と同じ)
            p = B[n].get('parent') or {'Neck': 'UpperChest'}.get(n) or up.get(n)
            while p and p not in B:
                p = up.get(p)
            return p
        chain, n = [], par('Neck')
        while n and n != 'Hips' and len(chain) < 8:
            chain.insert(0, n)
            n = par(n)
        if not chain:
            raise ValueError('全身の解き: 腰と首の間に背骨(Spine・Chest)がありません')
        s.names = ['Hips'] + chain + ['Neck', 'Head']
        s.J = [tuple(map(float, B[n]['head'])) for n in s.names]
        s.m_chain = len(s.names)
        s.ns = ns = len(chain)
        s.chest = ns
        s.top = tuple(map(float, B['Head']['tail']))
        # 頭は、あごの所ではなく頭蓋骨の付け根(耳の下の高さ)で回る。あご(rig.json の Head の点)は、手を当てる所の基準として残す
        s.chin = s.J[-1]
        eyes = [float(B[n]['head'][1]) for n in ('LeftEye', 'RightEye') if n in B]
        s.J[-1] = head_pivot(s.chin, s.top, sum(eyes) / len(eyes) if eyes else None, P['head_up'])
        s.U = max(math.hypot(s.J[ns + 1][0] - s.J[0][0], s.J[ns + 1][1] - s.J[0][1]), 1e-6)
        s.N = N = 5 + ns + 2
        # 可動域と硬さ
        lo, hi, st = [0.0] * N, [0.0] * N, [0.0] * N
        lo[0], hi[0], st[0] = -0.6, 0.6, P['stiff_hips']
        lo[1], hi[1], st[1] = -0.4, 1.2, P['stiff_hips_y']
        a = _limit(B['Hips'], 'rot', (0.0, 0.0))
        if a[0] == a[1]:                        # 腰は親の無い骨なので、可動域が 0 と書いてあるのは「決めていない」と読む
            a = (-P['lim_hips_roll'], P['lim_hips_roll'])
        lo[2], hi[2], st[2] = a[0] * DEG, a[1] * DEG, P['stiff_hips_roll']
        sp = [_limit(B[n], 'rot', (-P['lim_spine'] / ns, P['lim_spine'] / ns)) for n in chain]
        k = [min(1.0, P['lim_spine'] / max(abs(sum(v[j] for v in sp)), 1e-9)) for j in (0, 1)]    # 背骨を合わせた横曲げの上限
        for i, n in enumerate(chain):
            a = (sp[i][0] * k[0], sp[i][1] * k[1])
            lo[3 + i], hi[3 + i], st[3 + i] = a[0] * DEG, a[1] * DEG, P['stiff_spine'] * math.sqrt(ns / 2.0)
        nk = _limit(B['Neck'], 'rot', (-P['lim_neck'], P['lim_neck']))
        q = P['neck_share']
        hd = _limit(B['Head'], 'rot', None)
        if hd is None:                          # 頭の範囲が無ければ、首の範囲を首と頭で分ける
            hd = (nk[0] * (1 - q), nk[1] * (1 - q))
            nk = (nk[0] * q, nk[1] * q)
        k = [min(1.0, P['lim_neck'] / max(abs(nk[j] + hd[j]), 1e-9)) for j in (0, 1)]       # 首と頭を合わせた傾きの上限
        nk, hd = (nk[0] * k[0], nk[1] * k[1]), (hd[0] * k[0], hd[1] * k[1])
        i = 3 + ns
        lo[i], hi[i], st[i] = nk[0] * DEG, nk[1] * DEG, P['stiff_neck']
        lo[i + 1], hi[i + 1], st[i + 1] = hd[0] * DEG, hd[1] * DEG, P['stiff_head']
        cx = s.J[ns + 1][0]
        s.m, s.arms, s.legs, s.clav, s.arm_root, s.hip = [1.0, 1.0], [None, None], [None, None], [None, None], [None, None], [None, None]
        s.foot_tip = [None, None]
        pt = lambda b, k: tuple(map(float, b[k]))
        for i, sd in enumerate(SIDES):
            st[5 + ns + i] = P['stiff_clav']
            ua, la, ha = B.get(sd + 'UpperArm'), B.get(sd + 'LowerArm'), B.get(sd + 'Hand')
            ul, ll, fo = B.get(sd + 'UpperLeg'), B.get(sd + 'LowerLeg'), B.get(sd + 'Foot')
            ref = ua or ul
            if ref is None:
                continue
            m = s.m[i] = 1.0 if ref['head'][0] <= cx else -1.0
            can = lambda p: (m * p[0], p[1])
            if ua and la:
                w = pt(ha, 'head') if ha else pt(la, 'tail')
                tip = can(pt(ha, 'tail')) if ha else None
                s.arms[i] = Arm(can(pt(ua, 'head')), can(pt(la, 'head')), can(w), tip,
                                _limit(ua, 'rot', LIMITS['UpperArm']), _limit(la, 'rot', LIMITS['LowerArm']), _limit(ha, 'rot', LIMITS['Hand']), P)
                s.arm_root[i] = pt(ua, 'head')
                sh = B.get(sd + 'Shoulder')
                s.clav[i] = pt(sh, 'head') if sh else s.arm_root[i]
                if sh:
                    a = _limit(sh, 'rot', (-P['lim_clav_down'], P['lim_clav_up']))
                    lo[5 + ns + i], hi[5 + ns + i] = a[0] * DEG, a[1] * DEG
            if ul and ll:
                an = pt(fo, 'head') if fo else pt(ll, 'tail')
                s.legs[i] = Leg(can(pt(ul, 'head')), can(pt(ll, 'head')), can(an),
                                _limit(ul, 'rot', LIMITS['UpperLeg']), _limit(ll, 'rot', LIMITS['LowerLeg']), _limit(fo, 'rot', LIMITS['Foot']),
                                _limit(ul, 'flex', (0.0, 0.0))[1], _limit(ll, 'flex', (0.0, 0.0))[1], P)
                s.hip[i] = pt(ul, 'head')
                s.foot_tip[i] = pt(fo, 'tail') if fo else None
        # 膝を曲げる向き(自動): 両脚とも内へ曲げて描いてある時(内股)だけ内へ。片方だけなら描き方や測り方のゆれと見て外へ
        L = [l for l in s.legs if l is not None]
        if P['knee_side'] == 0 and L and all(l.f0 < -8 * DEG for l in L):
            for l in L:
                l.side = -1.0
        s.lo, s.hi, s.st = lo, hi, st
        # 顔の向き(左右・上下)を受け持つ範囲。向きの違う絵が無ければ(範囲が無い・0)、頭だけが小さく受け持つ
        f = P['lim_face']
        def half(b, k, k2, d):                  # 書き方は yaw・pitch(R2 の rig.json)でも twist・flex でもよい
            v = _limit(B[b], k, None) or _limit(B[b], k2, (0.0, 0.0))
            return max(d, min(abs(v[0]), abs(v[1])))
        s.face_names = ['Head', 'Neck'] + chain[::-1]
        s.yaw_lim = [half('Head', 'yaw', 'twist', f), half('Neck', 'yaw', 'twist', 0.0)] + [half(n, 'yaw', 'twist', 0.0) for n in chain[::-1]]
        s.pitch_lim = [half('Head', 'pitch', 'flex', f), half('Neck', 'pitch', 'flex', 0.0)] + [half(n, 'pitch', 'flex', 0.0) for n in chain[::-1]]
        s.face_share = [0.5, 0.3] + [0.2 / ns] * ns
        s.q = [0.0] * N          # 今の胴の姿勢
        s.yaw = s.pitch = 0.0
        s.goal_q = [0.0] * N
        s.A = [0.0] * s.m_chain
        s.Pt = [list(j) for j in s.J]
        s._fk(s.q)

    # ---- 胴の形
    def _fk(s, x):
        J, A, Q, U = s.J, s.A, s.Pt, s.U
        a = x[2]
        A[0] = a
        px, py = J[0][0] + x[0] * U, J[0][1] + x[1] * U
        Q[0][0], Q[0][1] = px, py
        for k in range(1, s.m_chain):
            dx, dy = rot(J[k][0] - J[k - 1][0], J[k][1] - J[k - 1][1], a)
            px += dx
            py += dy
            a += x[2 + k]
            A[k] = a
            Q[k][0], Q[k][1] = px, py

    def _at(s, k, p):
        dx, dy = rot(p[0] - s.J[k][0], p[1] - s.J[k][1], s.A[k])
        return s.Pt[k][0] + dx, s.Pt[k][1] + dy

    def _shoulder(s, i, x):
        """腕の付け根の位置と、腕の親(肩の骨)の傾き"""
        c = s.clav[i]
        px, py = s._at(s.chest, c)
        a = s.A[s.chest] + s.m[i] * x[5 + s.ns + i]
        dx, dy = rot(s.arm_root[i][0] - c[0], s.arm_root[i][1] - c[1], a)
        return px + dx, py + dy, a

    # ---- 胴を解く
    def _residuals(s, x, g, reach, r):
        P, U, ns, T = s.P, s.U, s.ns, s.T
        s._fk(x)
        n = 0
        hd = s.m_chain - 1
        for i in range(s.N):
            r[n] = s.st[i] * x[i]
            n += 1
        w = P['head_pos'] * g.head_pos_w
        r[n] = w * (s.Pt[hd][0] / U - T[0])
        r[n + 1] = w * (s.Pt[hd][1] / U - T[1])
        r[n + 2] = P['head_roll'] * g.head_roll_w * (s.A[hd] - T[2])
        w = P['hips_pos'] * g.hips_w
        r[n + 3] = w * (x[0] - T[3])
        r[n + 4] = w * (x[1] - T[4])
        r[n + 5] = P['hips_roll'] * g.hips_roll_w * (x[2] - T[5])
        a = 0.0
        for i in range(ns):
            a += x[3 + i]
        r[n + 6] = P['hips_roll'] * g.lean_w * (a - T[6])
        n += 7
        for i in range(2):                       # 腕の長さで届かない分だけ、体が付いてくる
            v = 0.0
            if reach[i] is not None:
                sx, sy, _ = s._shoulder(i, x)
                R = (s.arms[i].L1 + s.arms[i].l2) * P['reach_start']
                v = P['reach_pull'] * over((math.hypot(reach[i][0] - sx, reach[i][1] - sy) - R) / U, 0.05)
            r[n] = v
            n += 1
        sup, sw = 0.0, 0.0
        for i in range(2):                       # 足を地面に残す: 脚の可動域を越える所へ腰を動かさない
            L, f = s.legs[i], g.feet[i]
            r[n] = r[n + 1] = r[n + 2] = r[n + 3] = 0.0
            if L is not None and f.planted > 0 and not L.lock:
                m = s.m[i]
                hx, hy = s._at(0, s.hip[i])
                o = L.solve(m * hx, hy, m * x[2], L.A[0] + m * f.dx, L.A[1] + f.dy, m * f.tilt * DEG)
                w = P['leg_keep'] * f.planted
                e = 5 * DEG
                r[n], r[n + 1], r[n + 2] = w * over(o[7], e), w * over(o[8], e), w * over(o[9], e)
                r[n + 3] = w * over(o[10] / U, 0.01)
                sup += f.planted * f.dx
                sw += f.planted
            n += 4
        r[n] = 0.0
        if sw > 0:                               # 重さの真ん中を足の上に残す
            com = 0.35 * (s.Pt[0][0] - s.J[0][0]) + 0.35 * (s.Pt[ns + 1][0] - s.J[ns + 1][0]) + 0.3 * (s.Pt[hd][0] - s.J[hd][0])
            r[n] = P['balance'] * (com - sup / sw) / U
        return n + 1

    def _aim(s, x, g):
        """胴の目標を、前のコマの答え x から近い所(step の範囲)に置き直す。無理な所にある目標に引っ張られ過ぎず、毎コマ少しずつ近づく"""
        U, c, a = s.U, s.P['aim_step'], s.P['aim_turn'] * DEG
        s._fk(x)
        hd = s.m_chain - 1
        near = lambda v, t: v + clamp(t - v, -a, a)

        def near2(px, py, tx, ty):
            dx, dy = tx - px, ty - py
            n = math.hypot(dx, dy)
            k = c / n if n > c else 1.0
            return px + dx * k, py + dy * k
        s.T = [*near2(s.Pt[hd][0] / U, s.Pt[hd][1] / U, g.head_x / U, g.head_y / U), near(s.A[hd], g.head_roll * DEG),
               *near2(x[0], x[1], g.hips_dx / U, g.hips_dy / U), near(x[2], g.hips_roll * DEG), near(sum(x[3:3 + s.ns]), g.lean * DEG)]

    def solve_body(s, g, reach, start=None):
        N, lo, hi = s.N, s.lo, s.hi
        M = N + 7 + 2 + 8 + 1
        x = list(start) if start is not None else [0.0] * N
        s._aim(x, g)
        r, r2 = [0.0] * M, [0.0] * M
        J = [[0.0] * N for _ in range(M)]
        s._residuals(x, g, reach, r)
        cost = sum(v * v for v in r)
        h, mu = 1e-6, 1e-3
        for _ in range(ITERS):
            if cost <= 1e-18:
                break
            for j in range(N):
                keep = x[j]
                x[j] = keep + h
                s._residuals(x, g, reach, r2)
                x[j] = keep
                for i in range(M):
                    J[i][j] = (r2[i] - r[i]) / h
            grad = [sum(J[i][j] * r[i] for i in range(M)) for j in range(N)]
            free = [not (hi[j] <= lo[j] or (x[j] <= lo[j] and grad[j] > 0) or (x[j] >= hi[j] and grad[j] < 0)) for j in range(N)]
            JJ = [[sum(J[i][a] * J[i][b] for i in range(M)) for b in range(N)] for a in range(N)]
            done = True
            for _h in range(10):                 # うまく減るまで、歩幅を小さくする(mu を大きくする)
                d = [0.0] * N
                fr = list(free)
                for _p in range(4):              # 可動域の端に当たる骨は端に止め、残りの骨で解き直す
                    H = [[JJ[a][b] if fr[a] and fr[b] else 0.0 for b in range(N)] for a in range(N)]
                    rhs = [0.0] * N
                    for j in range(N):
                        H[j][j] = JJ[j][j] * (1 + mu) + 1e-12 if fr[j] else 1.0
                        if fr[j]:
                            rhs[j] = -grad[j] - sum(JJ[j][b] * d[b] for b in range(N) if not fr[b])
                    e = _cholesky(H, rhs, N)
                    hit = False
                    for j in range(N):
                        if fr[j]:
                            d[j] = e[j]
                            if x[j] + e[j] < lo[j] or x[j] + e[j] > hi[j]:
                                d[j] = clamp(x[j] + e[j], lo[j], hi[j]) - x[j]
                                fr[j] = False
                                hit = True
                    if not hit:
                        break
                xn = [clamp(x[j] + d[j], lo[j], hi[j]) for j in range(N)]
                s._residuals(xn, g, reach, r2)
                c2 = sum(v * v for v in r2)
                if c2 < cost:
                    move = max(abs(xn[j] - x[j]) for j in range(N))
                    done = move < 1e-9 or cost - c2 < 1e-15
                    x, cost = xn, c2
                    r, r2 = r2, r
                    mu *= 0.2
                    break
                mu = max(mu * 5, 1e-4)
            if done:
                break
        return x

    # ---- 手の目標
    def _anchor(s, i, g):
        """体の場所(骨に沿って along、手の側へ outward)の、今の画面の位置"""
        name = g.anchor
        own = -s.m[i]                            # 自分の側の向き(画面の x)
        side = -1
        if name.startswith('Own') or name.startswith('Other'):
            j = i if name.startswith('Own') else 1 - i
            part = name[3:] if name.startswith('Own') else name[5:]
            side = j
        else:
            part = name
        if side < 0:
            if part not in s.names:
                return None
            k = s.names.index(part)
            a, b = s.chin if part == 'Head' else s.J[k], (s.J[k + 1] if k + 1 < s.m_chain else s.top)
            pa, pb = s._at(k, a), s._at(k, b)
        else:
            L, R = s.arms[side], s.legs[side]
            if part in ('UpperArm', 'LowerArm', 'Hand') and L is not None:
                a, b = {'UpperArm': (L.S, L.E), 'LowerArm': (L.E, L.W), 'Hand': (L.W, L.tip or L.W)}[part]
                e, w, _, t = L.joints()
                pa, pb = {'UpperArm': (L.S, e), 'LowerArm': (e, w), 'Hand': (w, t)}[part]
                pa, pb = s._from_arm(side, pa), s._from_arm(side, pb)
            elif part in ('UpperLeg', 'LowerLeg') and R is not None:
                a, b = (R.H, R.K) if part == 'UpperLeg' else (R.K, R.A)
                hx, hy = s._at(0, s.hip[side])
                m = s.m[side]
                k_, a_ = R.joints(m * hx, hy, m * s.A[0])
                pa, pb = ((m * hx, hy), k_) if part == 'UpperLeg' else (k_, a_)
                pa, pb = (m * pa[0], pa[1]), (m * pb[0], pb[1])
            else:
                return None
            m = s.m[side]
            a, b = (m * a[0], a[1]), (m * b[0], b[1])
        sg = 1.0 if -(b[1] - a[1]) * own >= 0 else -1.0     # 骨に直角な向きのうち、自分の側
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        return pa[0] + g.along * dx - sg * g.outward * dy, pa[1] + g.along * dy + sg * g.outward * dx

    def _from_arm(s, i, p):
        x, y, a = s._shoulder(i, s.q)
        dx, dy = rot(s.m[i] * p[0] - s.arm_root[i][0], p[1] - s.arm_root[i][1], a)
        return x + dx, y + dy

    def _to_arm(s, i, p):
        x, y, a = s._shoulder(i, s.q)
        dx, dy = rot(p[0] - x, p[1] - y, -a)
        return s.m[i] * (dx + s.arm_root[i][0]), dy + s.arm_root[i][1]

    def chest_local(s, p):
        """画面の点 → 胸に付いた点(胸が動いても一緒に動く。元絵の座標で表す)"""
        k = s.chest
        dx, dy = rot(p[0] - s.Pt[k][0], p[1] - s.Pt[k][1], -s.A[k])
        return dx + s.J[k][0], dy + s.J[k][1]

    # ---- 1コマ進める
    def step(s, g, dt):
        P, N, U = s.P, s.N, s.U
        reach = [None, None]
        for i in range(2):
            h, L = g.hands[i], s.arms[i]
            if L is None:
                continue
            L.set_contact(h.contact)
            if h.kind == 1:
                s._fk([0.0] * N)
                sx, sy, _ = s._shoulder(i, [0.0] * N)
                dx, dy = h.x - sx, h.y - sy
                d = math.hypot(dx, dy)
                R = (L.L1 + L.l2) * P['reach_start']
                e = min(d, R + (P['reach_cap'] * U) * smooth01(h.blend))
                if d > 1e-9 and e > R:
                    reach[i] = (sx + dx * e / d, sy + dy * e / d)
        x = s.goal_q = s.solve_body(g, reach, s.goal_q)
        k = 1 - math.exp(-dt / P['body_follow']) if P['body_follow'] > 0 else 1.0
        la = P['body_speed'] * DEG * dt if P['body_speed'] > 0 else 1e9
        lp = P['hips_speed'] * dt if P['hips_speed'] > 0 else 1e9
        for j in range(N):
            lim = lp if j < 2 else la
            s.q[j] += clamp(k * (x[j] - s.q[j]), -lim, lim)
        s.yaw += clamp(k * (g.yaw - s.yaw), -la / DEG, la / DEG)
        s.pitch += clamp(k * (g.pitch - s.pitch), -la / DEG, la / DEG)
        s._fk(s.q)
        # 手の目標は、動いた後の体の上で決める(両手とも、相手の腕は前のコマの形で見る)
        tg = [None, None]
        for i in range(2):
            h, L = g.hands[i], s.arms[i]
            if L is None:
                continue
            p = None
            if h.kind == 1:
                p = (h.x, h.y)
            elif h.kind == 2:
                p = s._anchor(i, h)
            if p is None:
                p = s._from_arm(i, L.C)
            if h.blend < 1 and not h.mix:
                t = smooth01(h.blend)
                f = s._at(s.chest, (h.from_x, h.from_y))
                p = (f[0] + (p[0] - f[0]) * t, f[1] + (p[1] - f[1]) * t)
            tg[i] = s._to_arm(i, p)
        for i in range(2):
            if tg[i] is not None:
                s.arms[i].body_goal = g.hands[i].kind == 2
                h = g.hands[i]
                if h.kind == 4:
                    s.arms[i].step_angles(h.upper, h.flex, -h.turn * DEG, h.w_u, h.w_f, h.from_u, h.from_f, dt)
                else:
                    s.arms[i].step(tg[i][0], tg[i][1], -h.turn * DEG, dt, h.mix and h.blend < 1, h.w_u, h.w_f, h.from_u, h.from_f)
        for i in range(2):
            L, f = s.legs[i], g.feet[i]
            if L is None:
                continue
            m = s.m[i]
            hx, hy = s._at(0, s.hip[i])
            L.step(m * hx, hy, m * s.A[0], L.A[0] + m * f.dx, L.A[1] + f.dy + (hy - L.H[1] if L.lock else 0.0), m * f.tilt * DEG, U, dt)
        s.arm_target = tg

    # ---- 答え
    def bones(s):
        """骨の名前 → dict(rot=人の動きの向きの角度, turn=画面の回り(親に対して、時計回りが正), flex=奥・手前, twist=ひねり, scale=見かけの長さ)。
        角度は度で、どれも描かれた姿勢からの回転。可動域はここで守ってあるので、網目へは turn をそのまま渡す(もう一度止めない)"""
        out = {}

        def put(n, rot_, turn, flex=0.0, twist=0.0, scale=1.0):
            if n in s.B:
                out[n] = dict(rot=rot_ / DEG, turn=turn / DEG, flex=flex, twist=twist, scale=scale)
        yw = share(s.yaw, s.yaw_lim, s.face_share)
        pw = share(s.pitch, s.pitch_lim, s.face_share)
        fy, fp = dict(zip(s.face_names, yw)), dict(zip(s.face_names, pw))
        for k, n in enumerate(s.names):
            put(n, s.q[2 + k], s.q[2 + k], fp.get(n, 0.0), fy.get(n, 0.0))
        for i, sd in enumerate(SIDES):
            m, a, l = s.m[i], s.arms[i], s.legs[i]
            if a is not None:
                c = s.q[5 + s.ns + i]
                put(sd + 'Shoulder', c, m * c)
                put(sd + 'UpperArm', a.tu, m * a.tu, scale=a.tk)
                put(sd + 'LowerArm', -a.tf, m * a.tf)
                put(sd + 'Hand', -a.turn, m * a.turn)
            if l is not None:
                put(sd + 'UpperLeg', l.ru, m * l.ru, flex=l.d1 / DEG, scale=l.s1)
                put(sd + 'LowerLeg', -l.rk, m * l.rk, flex=l.d2 / DEG, scale=l.s2)
                put(sd + 'Foot', l.ra, m * l.ra)
        return out

    def points(s):
        """棒人間用: 骨の名前 → (元の点, 先の点)(画面、画素)"""
        o = {}
        for k, n in enumerate(s.names):
            o[n] = (tuple(s.Pt[k]), s._at(k, s.J[k + 1]) if k + 1 < s.m_chain else s._at(k, s.top))
        for i, sd in enumerate(SIDES):
            m, a, l = s.m[i], s.arms[i], s.legs[i]
            if a is not None:
                x, y, _ = s._shoulder(i, s.q)
                e, w, _, t = a.joints()
                e, w, t = s._from_arm(i, e), s._from_arm(i, w), s._from_arm(i, t)
                o[sd + 'Shoulder'] = (s._at(s.chest, s.clav[i]), (x, y))
                o[sd + 'UpperArm'] = ((x, y), e)
                o[sd + 'LowerArm'] = (e, w)
                o[sd + 'Hand'] = (w, t)
            if l is not None:
                hx, hy = s._at(0, s.hip[i])
                k_, a_ = l.joints(m * hx, hy, m * s.A[0])
                k_, a_ = (m * k_[0], k_[1]), (m * a_[0], a_[1])
                o[sd + 'UpperLeg'] = ((hx, hy), k_)
                o[sd + 'LowerLeg'] = (k_, a_)
                if s.foot_tip[i] is not None:
                    ft, A0 = s.foot_tip[i], (m * l.A[0], l.A[1])
                    dx, dy = rot(ft[0] - A0[0], ft[1] - A0[1], s.A[0] + m * (l.ru + l.rk + l.ra))
                    o[sd + 'Foot'] = (a_, (a_[0] + dx, a_[1] + dy))
        return o

    def contact_point(s, i):
        """目標に当てている所(手首〜指先)の今の画面の位置"""
        return s._from_arm(i, s.arms[i].joints()[2])


def _cholesky(H, b, n):
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            v = H[i][j]
            for k in range(j):
                v -= L[i][k] * L[j][k]
            L[i][j] = math.sqrt(max(v, 1e-30)) if i == j else v / L[j][j]
    y = [0.0] * n
    for i in range(n):
        v = b[i]
        for k in range(i):
            v -= L[i][k] * y[k]
        y[i] = v / L[i][i]
    for i in range(n - 1, -1, -1):
        v = y[i]
        for k in range(i + 1, n):
            v -= L[k][i] * y[k]
        y[i] = v / L[i][i]
    return y
