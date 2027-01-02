#!/usr/bin/env python3
"""NeDO(Neural Deformable Optimizer、https://github.com/zhojyu/nedo、Apache-2.0)の学習済みモデルを、GPU も PyTorch も無い所で動かす。
NeDO 本体は CUDA の GPU が無いと始まらない。ここでは、解き手の計算(nedo/nn/network.py)・布の式(nedo/energy/kernels.py の stretching・bending・inertia・gravity)・
1歩の進め方(nedo/solver/solver.py の predict・step)を numpy に書き直した。重み(checkpoints/*.pt)はそのまま読む。布どうし・体とのぶつかり(DAT)は入れていない。
Copyright 2026 Jingyu Zhou, Chenyang Zhou, Anka He Chen(NeDO)。条文は ../LICENSES.txt。numpy に書き直したのは LD。
  python3 nedo_cpu.py <checkpoint.pt> <skirt.json(skirt_ref.cs の出力)> <out.json>"""
import io, json, math, pickle, sys, zipfile
import numpy as np
from math import log


def load(path):
    """重みだけを読む。pickle の中の関数は、決めた2つのほかは受け付けない"""
    z = zipfile.ZipFile(path); root = next(n for n in z.namelist() if n.endswith('data.pkl'))[:-8]

    class U(pickle.Unpickler):
        def find_class(self, m, n):
            if (m, n) == ('collections', 'OrderedDict'): return dict
            if (m, n) == ('torch._utils', '_rebuild_tensor_v2'): return lambda st, off, size, stride, *a: np.lib.stride_tricks.as_strided(st[off:], size, [4 * s for s in stride]).copy()
            if (m, n) == ('torch', 'FloatStorage'): return 'f4'
            raise pickle.UnpicklingError(f'{m}.{n}')

        def persistent_load(self, p): return np.frombuffer(z.read(f'{root}data/{p[2]}'), p[1])
    return U(io.BytesIO(z.read(root + 'data.pkl'))).load()


def erf(x):
    from scipy.special import erf as e
    return e(x)


class Net:
    def __init__(self, sd, edges, n, pinned):
        self.p = {k: v.astype(np.float32) for k, v in sd.items()}; self.free = ~pinned; self.pin = pinned
        import scipy.sparse as sp
        a, b = edges.T; r = np.concatenate([a, b, np.arange(n)]); c = np.concatenate([b, a, np.arange(n)]); M = sp.csr_matrix((np.ones(len(r), np.float32), (r, c)), (n, n)); self.M = sp.diags(1 / np.asarray(M.sum(1)).ravel().astype(np.float32)) @ M; self.cap = log(.5 * .85 * .02)

    def lin(self, k, x): return x @ self.p[k + '.weight'].T + self.p[k + '.bias']
    def norm(self, k, x): m = x.mean(1, keepdims=True); v = ((x - m) ** 2).mean(1, keepdims=True); return (x - m) / np.sqrt(v + 1e-5) * self.p[k + '.weight'] + self.p[k + '.bias']

    def __call__(self, g, H):
        g = np.where(self.pin[:, None], 0, g).astype(np.float32); lg, lu, ls = H; rms = max(math.sqrt(float((g.astype(float) ** 2).sum()) / max(1, 3 * self.free.sum())), 1e-38); clip = lambda v: 10 * np.tanh(v / 10); silu = lambda v: v / (1 + np.exp(-v))
        x = np.concatenate([clip(g / rms), clip(lg / rms), clip(lu / np.maximum(np.exp(ls), 1e-38))], 1).astype(np.float32)
        h = self.lin('input_encoder.2', silu(self.lin('input_encoder.0', x))); i = 0
        while f'blocks.{i}.projection.weight' in self.p:
            b = f'blocks.{i}.'; h = h + self.lin(b + 'projection', self.M @ self.norm(b + 'norm1', h)); q = self.lin(b + 'mlp.0', self.norm(b + 'norm2', h)); h = h + self.lin(b + 'mlp.2', .5 * q * (1 + erf(q / math.sqrt(2)))).astype(np.float32); i += 1
        h = self.norm('output_norm', h); d = np.tanh(self.lin('direction_head.2', silu(self.lin('direction_head.0', h)))); c = self.lin('scale_head.2', silu(self.lin('scale_head.0', h.mean(0, keepdims=True)))); c = 2 * np.tanh(c / 2) - 1
        ls = np.minimum(np.maximum(ls + c, -20), self.cap); return np.exp(ls) * d, (g, np.exp(ls) * d, ls)


class Cloth:
    """布の式。E = 慣性 + 面の伸び(mu, lambda) + 折れ + 重さ"""
    def __init__(self, rest, faces, pinned, density, hem, ke, ka, edge_ke, dt, g=9.81):
        self.f, self.dt, self.g, self.mu, self.bulk, self.pin = faces, dt, g, ke, ka + ke, pinned; t = rest[faces]; a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; c = np.cross(a, b); l = np.linalg.norm(c, axis=1); self.area = l / 2
        e0 = a / np.linalg.norm(a, axis=1)[:, None]; e1 = np.cross(c / l[:, None], e0); dm = np.stack([np.stack([(e0 * a).sum(1), (e0 * b).sum(1)], 1), np.stack([(e1 * a).sum(1), (e1 * b).sum(1)], 1)], 1); self.dm = np.linalg.inv(dm); n = len(rest)
        self.m = np.zeros(n); [np.add.at(self.m, faces[:, k], self.area / 3 * density) for k in range(3)]; self.m += hem; E = {}
        for fi, t in enumerate(faces):
            for k in range(3): a, b = sorted((t[k], t[(k + 1) % 3])); E.setdefault((a, b), []).append((fi, t[(k + 2) % 3]))
        self.edges = np.array(sorted(E)); H = [(E[e][0][1], E[e][1][1], e[0], e[1], e) for e in sorted(E) if len(E[e]) == 2]; self.h = np.array([q[:4] for q in H])
        # 面の向きをそろえる(NeDO の並び: 1つ目の面が (x0, x2, x3))
        x0, x1, x2, x3 = (rest[self.h[:, k]] for k in range(4)); self.bw = edge_ke * np.linalg.norm(x3 - x2, axis=1)

    def grad(self, x, inert, energy=False):
        G = (self.m / self.dt ** 2)[:, None] * (x - inert); G[:, 1] += self.g * self.m; E = .5 * (self.m / self.dt ** 2 * ((x - inert) ** 2).sum(1)).sum() + self.g * (self.m * x[:, 1]).sum() if energy else 0
        t = x[self.f]; a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; D = self.dm; f0 = a * D[:, 0, 0, None] + b * D[:, 1, 0, None]; f1 = a * D[:, 0, 1, None] + b * D[:, 1, 1, None]; c = np.cross(f0, f1); det = (c * c).sum(1); J = np.sqrt(np.maximum(det, 1e-20)); d = (self.bulk * (J - 1) - self.mu) / (2 * J)
        if energy: E += (self.area * (.5 * self.mu * ((f0 ** 2).sum(1) + (f1 ** 2).sum(1) - 2 * J) + .5 * self.bulk * (J - 1) ** 2)).sum()
        p0 = self.area[:, None] * (self.mu * f0 + 2 * d[:, None] * np.cross(f1, c)); p1 = self.area[:, None] * (self.mu * f1 + 2 * d[:, None] * np.cross(c, f0)); g1 = p0 * D[:, 0, 0, None] + p1 * D[:, 0, 1, None]; g2 = p0 * D[:, 1, 0, None] + p1 * D[:, 1, 1, None]
        np.add.at(G, self.f[:, 0], -g1 - g2); np.add.at(G, self.f[:, 1], g1); np.add.at(G, self.f[:, 2], g2)
        h = self.h; x0, x1, x2, x3 = (x[h[:, k]] for k in range(4)); a, b, c, d = x2 - x0, x3 - x0, x3 - x1, x2 - x1; A, B, e = np.cross(a, b), np.cross(c, d), x3 - x2; nl = lambda v: np.linalg.norm(v, axis=1)[:, None]; al, bl, el = nl(A), nl(B), nl(e); n1, n2, T = A / al, B / bl, e / el; cr = np.cross(n1, n2); co, si = (n1 * n2).sum(1)[:, None], (T * cr).sum(1)[:, None]; th = np.arctan2(si, co)
        if energy: E += (.5 * self.bw * th[:, 0] ** 2).sum()
        s = self.bw[:, None] * th / (co * co + si * si); dc, ds = -si * s, co * s; P = lambda n, l, g: (g - n * (n * g).sum(1)[:, None]) / l; g1 = P(n1, al, dc * n2 + ds * np.cross(n2, T)); g2 = P(n2, bl, dc * n1 + ds * np.cross(T, n1)); ge = P(T, el, ds * cr); ga, gb, gc, gd = np.cross(b, g1), np.cross(g1, a), np.cross(d, g2), np.cross(g2, c)
        for k, v in zip(range(4), (-ga - gb, -gc - gd, ga + gd - ge, gb + gc + ge)): np.add.at(G, h[:, k], v)
        G[self.pin] = 0; return (E, G) if energy else G


def main(ck, src, out, iters=30, check=5):
    J = json.load(open(src)); rest = np.array(J['rest'], float).reshape(-1, 3); faces = np.array(J['tris']).reshape(-1, 3); hip = np.array(J['hip'], float).reshape(-1, 4); n = len(rest); pin = np.zeros(n, bool); pin[:J['ring']] = True; dt = 1 / 300
    C = Cloth(rest, faces, pin, J['weight'], np.array(J['hemMass']), 22., 41., 1e-4, dt); N = Net(load(ck)['network'], C.edges, n, pin); x = rest.copy(); v = np.zeros_like(x); pv = v.copy(); H = (np.zeros((n, 3), np.float32), np.zeros((n, 3), np.float32), np.full((1, 3), log(1e-4), np.float32)); P = []; gap = []
    def at(t):      # 1/60 秒ごとの腰の場所の間は、まっすぐつなぐ
        q = t * 60; i = min(int(q), len(hip) - 2); w = min(1, q - i); return hip[i] * (1 - w) + hip[i + 1] * w
    for s in range(int((len(hip) - 1) * 5)):
        p = at((s + 1) * dt); goal = rest[pin] + p[:3]; inert = x + dt * v; tgt = inert.copy(); tgt[:, 1] -= np.clip((pv[:, 1] - v[:, 1]) * dt, 0, 9.81 * dt * dt); inert[pin] = goal; tgt[pin] = goal; y = tgt
        for _ in range(iters): u, H = N(C.grad(y, inert), H); u[pin] = 0; y = y + u
        if s % 150 == 75 and len(gap) < check:      # ときどき、ふつうの解き方(L-BFGS)で最後まで解いた答えと比べる
            from scipy.optimize import minimize
            fr = ~pin
            def fun(z): q = tgt.copy(); q[fr] = z.reshape(-1, 3); e, g = C.grad(q, inert, True); return e, g[fr].ravel()
            r = minimize(fun, tgt[fr].ravel(), jac=True, method='L-BFGS-B', options=dict(maxiter=4000, maxfun=8000, maxcor=30, ftol=1e-15, gtol=1e-10)); b = tgt.copy(); b[fr] = r.x.reshape(-1, 3); gap.append([float(np.abs(y - b).max() * 1000), float(np.abs(y - tgt).max() * 1000)])
        pv = v; v = (y - x) / dt; x = y
        if s % 5 == 4: P.append(np.round(x, 5).ravel().tolist())
    json.dump(dict(frames=P, solverGapMm=gap), open(out, 'w')); print('NeDO と L-BFGS の1歩の差(mm、いちばん大きい点) / その1歩で動いた量(mm):', [[round(q, 3) for q in g] for g in gap]); return 0


if __name__ == '__main__': sys.exit(main(*sys.argv[1:4]))
