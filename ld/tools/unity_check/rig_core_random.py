# rig_core_check.sh 用: いろいろな体つきの骨と帯の網目を乱数で作り、可動域の中で共通の部品が崩れないかを確かめる(Python 版の計算で)。
#   絵柄・体格に頼らないかを見るため: 骨の長さ・太さ・描かれた時の曲がり・全体の向き・左右を変える。
#   数える物: 裏返った三角形、左右を反転した時の答えの違い、骨の先(骨と一緒に固く動くはずの所)のずれ。
import math, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rig import bones as RB, hinge as RH
rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60


def strip(J, body, tip, hw, step):
    """骨の線から太さの半分より近い格子の網目(付け根は体の側へ、先は骨の先まで)"""
    L = np.vstack([J[:1] + RH._unit(body) * hw[0] * 1.2, J, [tip]]); W = np.concatenate([[hw[0]], hw, [hw[-1] * .8]])
    lo, hi = L.min(0) - max(hw) * 1.3, L.max(0) + max(hw) * 1.3
    X, Y = np.meshgrid(np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step)); G = np.stack([X.ravel(), Y.ravel()], 1)
    ins = np.zeros(len(G), bool)
    for a, b, wa, wb in zip(L[:-1], L[1:], W[:-1], W[1:]):
        v = b - a; t = np.clip((G - a) @ v / (v @ v), 0, 1); ins |= np.hypot(*(G - a - t[:, None] * v).T) <= wa + (wb - wa) * t
    n = X.shape[1]; q = np.arange(len(G)).reshape(X.shape)[:-1, :-1].ravel(); q = q[ins[q] & ins[q + 1] & ins[q + n] & ins[q + n + 1]]
    T = np.concatenate([np.stack([q, q + 1, q + n + 1], 1), np.stack([q, q + n + 1, q + n], 1)])
    u, inv = np.unique(T, return_inverse=True); return G[u], inv.reshape(-1, 3)


KIND = {'脚': (['UpperLeg', 'LowerLeg', 'Foot'], [(3.2, 6.5), (3.2, 7), (1.2, 2.5)], [0, (-10, 25), (-30, 30)], (1, .55, .4), 1),
        '腕': (['UpperArm', 'LowerArm', 'Hand'], [(4, 9), (4, 9), (1.5, 3)], [0, (-5, 60), (-20, 20)], (1.1, 1, .8), 1),
        '首': (['Neck', 'Head'], [(.6, 3), (3, 6)], [0, (-10, 10)], (1, 1), 1),
        '背骨': (['Hips', 'Spine', 'Chest'], [(.4, 1), (.5, 1.4), (1, 2.2)], [0, (-6, 6), (-6, 6)], (1, .85, 1), 0)}
bad = 0
for name, (bs, ln, bend, wr, pin) in KIND.items():
    fl = po = 0; mr = 9.; mir = 0.; tipd = 0.; worst = None; nb = set(); cut = []
    for _ in range(N):
        side = rng.choice(['Left', 'Right']); paired = RB._BY[bs[0]].paired; nm = [(side if paired else '') + b for b in bs]
        h = rng.uniform(20, 80); W = [h * r * rng.uniform(.85, 1.15) for r in wr]
        base = {'脚': 90 + rng.uniform(-20, 20), '腕': 90 + rng.uniform(-10, 80) * (1 if side == 'Right' else -1), '首': -90 + rng.uniform(-10, 10), '背骨': -90 + rng.uniform(-8, 8)}[name]
        P = [np.zeros(2)]; a = math.radians(base)
        s = (1 if side == 'Right' else -1) if paired else 1
        for b, l, d in zip(bs, ln, bend):
            if d: a += math.radians(rng.uniform(*d)) * s * RB._BY[b].outward
            P.append(P[-1] + h * rng.uniform(*l) * np.array([math.cos(a), math.sin(a)]))
        P = np.array(P); q0 = (P[0][0] + 80 * s, P[0][1] - 30) if paired else (P[0][0], P[0][1] + 200)
        root = RB.Bone('Hips', q0, (q0[0], q0[1] - 100), 100)
        B = ([] if bs[0] == 'Hips' else [root]) + [RB.Bone(n, tuple(P[i]), tuple(P[i + 1]), 2 * W[i]) for i, n in enumerate(nm)]
        M = [RB.Bone(b.name.replace('Left', '#').replace('Right', 'Left').replace('#', 'Right'), (-b.head[0], b.head[1]), (-b.tail[0], b.tail[1]), b.width) for b in B]
        sk, sm = RB.Skeleton(B), RB.Skeleton(M)
        c = RH.Chain.from_bones(sk, nm, pin).fit_lengths(); V, T = strip(c.J, c.U[0], P[-1], c.half, max(4, h / 8)); c.bind(V, T)
        m = RH.Chain.from_bones(sm, [q.replace('Left', '#').replace('Right', 'Left').replace('#', 'Right') for q in nm], pin).fit_lengths().bind(V * [-1, 1], T)
        lims = [sk[n].limits for n in c.names]
        # 付け根は、裏返らない所まで(Chain.safe_angle)に止める。止めた体つきの数と角度を出す
        hi = lims[0][1]; g = abs(math.degrees(c.safe_angle(0, sk.to_image(c.names[0], hi), 20)))
        if g < hi - 1e-6: cut.append(g)
        lims[0] = (lims[0][0], min(hi, g))
        for _ in range(12):
            deg = [rng.choice([lo, hi, rng.uniform(lo, hi)]) for lo, hi in lims]; po += 1
            # 描かれた時の曲がりがある膝・肘は、まっすぐから数えた曲がりが可動域を越えない所まで
            for j, n in enumerate(c.names):
                if RB.kind(n).name in ('LowerLeg', 'LowerArm'):
                    r0 = math.degrees(math.atan2(RH._unit(-c.U[j])[0] * RH._unit(c.F[j])[1] - RH._unit(-c.U[j])[1] * RH._unit(c.F[j])[0], RH._unit(-c.U[j]) @ RH._unit(c.F[j]))) * sk.sign[sk.index[n]]
                    deg[j] = min(deg[j], lims[j][1] - r0)
            rot = [sk.to_image(n, d) for n, d in zip(c.names, deg)]; Q = c.pose(rot); f, r = c.flips(Q); fl += f; mr = min(mr, r)
            if f: nb.add(tuple(round(d) for d in deg))
            Q2 = m.pose([-r for r in rot]) * [-1, 1]; mir = max(mir, np.abs(Q - Q2).max())
            J = c.J[-1]; far = (c.pieces == len(c.J)) & ((V - J) @ RH._unit(c.F[-1]) > (c.settings[-1].length + 1) * c.half[-1])
            if far.any():
                hd, _, w = sk.pose(dict(zip(c.names, rot)))[c.names[-1]]; o = V[far] - J
                tipd = max(tipd, np.abs(np.stack([hd[0] + math.cos(w) * o[:, 0] - math.sin(w) * o[:, 1], hd[1] + math.sin(w) * o[:, 0] + math.cos(w) * o[:, 1]], 1) - Q[far]).max())
    ok = fl == 0 and mir < 1e-6 and tipd < 1e-6; bad += not ok
    print(f'   {name}: 体つき {N}・{po} 姿勢、裏返った三角形 {fl}(姿勢 {len(nb)})、面積の比の最小 {mr:.3f}、左右反転との差 {mir:.1e}px、骨の先とのずれ {tipd:.1e}px  {f"付け根を {min(cut):.0f} 度までに止めた体つき {len(cut)}  " if cut else ""}{"合格" if ok else "不合格 " + str(list(nb)[:5])}')
sys.exit(1 if bad else 0)
