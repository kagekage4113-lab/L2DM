# rig_core_check.sh 用: 共通の部品の C# の結果を Python(ld/rig)と比べ、裏返りと関節のつながりを確かめる。
#   python3 rig_core_compare.py table <表.txt>  /  python3 rig_core_compare.py <spec.txt> <out.bin>
import os, struct, sys, math
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rig import bones as RB, hinge as RH


def spec(p):
    B, poses, chain, pin = [], [], None, True
    for l in open(p):
        q = l.split()
        if q[0] == 'bone':
            v = list(map(float, q[2:])); B.append(RB.Bone(q[1], (v[0], v[1]), (v[2], v[3]), v[4]))
        elif q[0] == 'chain': pin, chain = q[1] == '1', q[2:]
        elif q[0] == 'pose': poses.append(list(map(float, q[1:])))
    return RB.Skeleton(B), chain, pin, poses


if sys.argv[1] == 'table':
    L = [l.split() for l in open(sys.argv[2]).read().strip().split('\n')]; bad = [l[0] for l in L] != RB.all_names()
    for l in L:
        k = RB.kind(l[0]); s = k.bend; e = [*k.rot, *k.flex, k.outward, s.bend, s.round, s.squeeze, s.length, int(s.child_on_top), s.full]
        if (RB.parent(l[0]) or '-') != l[1] or any(abs(float(a) - b) > 1e-6 for a, b in zip(l[2:], e)): bad = True; print('   違う:', l[0])
    print(f"   骨 {len(L)} 本の名前・親・可動域・曲げ方: {'不合格' if bad else '合格(C# と Python で同じ)'}"); sys.exit(int(bad))
sk, chain, pin, poses = spec(sys.argv[1])
b = open(sys.argv[2], 'rb').read(); n, m, k = struct.unpack('<3i', b[:12])
F = np.frombuffer(b[12:12 + 8 * n], '<f4').reshape(2, n).T.astype(float); q = 12 + 8 * n
T = np.frombuffer(b[q:q + 12 * m], '<i4').reshape(m, 3); q += 12 * m
PC = np.frombuffer(b[q:q + 4 * n], '<i4'); q += 4 * n
D = np.frombuffer(b[q:], '<f4').reshape(k, 2, n).transpose(0, 2, 1)
c = RH.Chain.from_bones(sk, chain, pin).fit_lengths().bind(F, T)
same = (c.pieces == PC).all() and (c.tris == T).all()
dmax, flips, mr, tip, stay = 0., 0, 9., 0., 0.
last, first = c.pieces == len(c.J), c.pieces == 0
for p, P in zip(poses, D):
    rot = [sk.to_image(nm, d) for nm, d in zip(c.names, p)]
    R = c.pose(rot); dmax = max(dmax, np.abs(R - P).max())
    f, r = c.flips(P); flips += f; mr = min(mr, r)
    # 骨の先: 一番先の関節から十分遠い頂点が、骨(Skeleton.pose)と同じ所へ動いているか。付け根の親の側の遠い頂点は動かないか
    J = c.J[-1]; far = last & (np.hypot(*(F - J).T) > 4 * c.half[-1]) & ((F - J) @ RH._unit(c.F[-1]) > 3.5 * c.half[-1])
    if far.any():
        h, _, w = sk.pose(dict(zip(c.names, rot)))[c.names[-1]]; o = F[far] - J
        g = np.stack([h[0] + math.cos(w) * o[:, 0] - math.sin(w) * o[:, 1], h[1] + math.sin(w) * o[:, 0] + math.cos(w) * o[:, 1]], 1); tip = max(tip, np.abs(g - P[far]).max())
    far = first & ((F - c.J[0]) @ RH._unit(c.U[0]) > 3.5 * c.half[0])
    if far.any(): stay = max(stay, np.abs(F[far] - P[far]).max())
ok = same and dmax < .02 and flips == 0 and tip < .02 and stay < .02
fit = '・'.join(f'{nm} {f:.2f}' for nm, f in zip(c.names, c.fit))
print(f'   頂点 {n}・{k} 姿勢: C# と Python の差 最大 {dmax:.4f}px、部分と描く順 {"同じ" if same else "違う"}、裏返った三角形 {flips}、面積の比の最小 {mr:.3f}、骨の先とのずれ {tip:.4f}px、付け根の動き {stay:.4f}px')
print(f'   伸び縮みする長さの割合: {fit}'); print('   合格' if ok else '   不合格'); sys.exit(0 if ok else 1)
