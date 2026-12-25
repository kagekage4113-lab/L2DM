# legs_check.sh 用: 仮の Unity で動かした LDRigLegs・LDRigNeckSpine の頂点を、Python(ld/rig)の答えと比べる。裏返りも数える。
#   python3 legs_compare.py <legs_prep.py の出力> <run.exe の out.bin>
import json, math, os, struct, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rig import bones as B, hinge as H, legs as G, neckspine as N
d, b, q = sys.argv[1], open(sys.argv[2], 'rb').read(), 0


def i():
    global q
    q += 4
    return struct.unpack_from('<i', b, q - 4)[0]


def arr(n, t='<f4'):
    global q
    q += 4 * n
    return np.frombuffer(b, t, n, q - 4 * n).astype(float if t == '<f4' else int)


def st():
    global q
    n = i(); q += n
    return b[q - n:q].decode()


J, rj = json.load(open(d + '/legs.json')), json.load(open(d + '/rig.json'))
sk = G.skeleton(rj); W, Hh = J['image']['w'], J['image']['h']; PPU = 100.
hd = lambda n: np.array(sk[n].head, float)
bp, pv = None, N.pivot_of(sk)


def rot(p, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, p[0] - c * p[0] + s * p[1]], [s, c, p[1] - s * p[0] - c * p[1]], [0, 0, 1]])


def ap(M, P): return P @ M[:2, :2].T + M[:2, 2]


bad = 0
while q < len(b):
    kind, m, C, F = st(), i(), {}, {}
    for _ in range(m):
        n = st(); nv, nt = i(), i(); P0 = arr(2 * nv).reshape(2, nv).T; T = arr(nt, '<i4').reshape(-1, 3)
        if n.startswith('leg'):
            L = next(l for l in J['legs'] if l['id'] == n)
            g = dict(side=n[-1], hip=L['joints'][0], knee=L['joints'][1], foot=L['joints'][2], tip=L['tip'], half=L['half']); c = G.chain_of(sk, g)
        else:
            c = H.Chain.from_bones(sk, *((['Neck', 'Head'], True) if n == 'neck' else (['Hips', 'Spine', 'Chest'], False)))
        C[n], F[n] = c.fit_lengths().bind(P0, T), P0
    out, k = [], i()
    for _ in range(k):
        p, ang, sh = arr(14), {l['id']: arr(3) for l in J['legs']}, i()
        out.append((p, ang, {(n := st()): arr(2 * i()).reshape(-1, 2) for _ in range(sh)}, arr(4).reshape(2, 2)))
    piv = arr(4); body, head = piv[:2], piv[2:]
    px = lambda V: (V + body) * [PPU, -PPU] + [W / 2, Hh / 2]        # 体の支点の中 → 元絵の画素
    dm, flips, mr, hm, seen, cl = {}, 0, 9., 0., 0, 0
    wt = N.weights(F['neck'], J['neck']) if 'neck' in F and J['neck'] else None
    for p, ang, V, h in out:
        chest = rot(hd('Spine'), p[6]) @ rot(hd('Chest'), p[7]); trunk, nk = p[6:8].any(), p[8:10].any()
        want = {n for n in C if (n == 'neck' and (trunk or nk)) or (n[:3] != 'leg' and n != 'neck' and trunk) or (n[:3] == 'leg' and any(np.abs(a).sum() > .01 for a in ang.values()))}
        if set(V) != want: bad = 1; print('   出ている網目が違う', p, set(V) ^ want)
        for n, P in V.items():
            P, S, seen = px(P), F[n], seen + 1
            if kind == 'soft' and n in ('body', 'neck'):             # 別の網目が先に動かした分(legs_run.cs.txt の Soft と同じ式)
                box = next(l.split() for l in open(d + '/avatar.txt') if l.startswith(f'item {n} ')); x, y, w, hh = map(float, box[3:7])
                lx, ly = np.clip((S[:, 0] - x) / PPU, 0, w / PPU), np.clip((y - S[:, 1]) / PPU, -hh / PPU, 0)
                S = np.stack([x + PPU * (lx + .03 + .01 * ly), y - PPU * (ly - .02 + .02 * lx)], 1)
            if n[:3] == 'leg':
                a = ang[n]; R = C[n].pose(np.radians(a)); lim = next(l for l in J['legs'] if l['id'] == n)['limits']; s = 1 if n == 'leg_L' else -1; w = p[:3] if n == 'leg_L' else p[3:6]
                e = [s * np.clip(s * w[0], *lim['hip']), np.clip(w[1], *lim['knee']), s * np.clip(s * w[2], *lim['foot'])]
                cl = max(cl, np.abs(a - e).max())
            elif n == 'neck':
                r = np.radians(p[8:10]); R = N.column(S, hd('Neck'), pv, N.place(hd('Neck'), pv, r[0]), r.sum()) if nk else S
                if wt is not None: R = N.hold(F[n], R, wt)
                R = ap(chest, R)
            else: R = C[n].pose(np.radians(p[6:8]), S)
            dm[n] = max(dm.get(n, 0), np.abs(P - R).max()); f, r = C[n].flips(P); flips += f; mr = min(mr, r)
        # 頭: 首・頭の関節で、胸と一緒に固く動く。元からの動き(p[13] の傾き)の上に足す
        M = chest @ rot(hd('Neck'), p[8]) @ rot(pv, p[9]); a = math.radians(-p[13]); c, s = math.cos(a), math.sin(a)
        e = np.array([[0, 0], [c - 2 * s, s + 2 * c]]) + head
        hm = max(hm, np.abs(ap(M, px(e)) - px(h)).max())
    ok = max(dm.values(), default=0) < .05 and flips == 0 and hm < .05 and cl < .02 and seen > 0
    bad |= not ok
    print(f"   {dict(plain='立ち姿から', soft='ほかの網目が動かした上', flip='左右反転で置いた絵')[kind]} {len(out)} 姿勢: C# と Python の差 最大 " + '・'.join(f'{n} {v:.3f}px' for n, v in dm.items()) + f"、頭のずれ {hm:.3f}px、裏返り {flips}(面積の比の最小 {mr:.2f})、範囲で止めた角度のずれ {cl:.3f}度  {'合格' if ok else '不合格'}")
sys.exit(bad)
