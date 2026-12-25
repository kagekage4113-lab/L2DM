# -*- coding: utf-8 -*-
"""試験: 色の塗り替え。
  python color.py <data.json>...
1. 画面(core.js)と組み立て(eyemaker.py)の塗り替えが、同じ絵と印から同じ色になるか
2. どの色へ替えても、明るい所・影・線の段の数と順番が、元の絵と同じか
"""
import os, sys, json, subprocess, tempfile, io, base64
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', '..'))
import eyemaker as E

TARGETS = ['#101014', '#26242a', '#f7f6f3', '#ffffff', '#cc3a3a', '#f2a0c0', '#ffe000', '#28564c', '#2a3560', '#3c64b8', '#8ed0e4', '#7c4c34', '#00ff40']
JS = r"""
const C = require(process.argv[2]), fs = require('fs'), d = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')), T = JSON.parse(process.argv[4]), S = C.load(d), out = {};
for (const k of ['under', 'over']) out[k] = T.map(to => { const u = S.tint[k](to); return Buffer.from(u || S.raw[k].u).toString('base64'); }); fs.writeFileSync(process.argv[5], JSON.stringify(out));
"""


def arr(u): return np.asarray(Image.open(io.BytesIO(base64.b64decode(u.split(',', 1)[1]))).convert('RGBA'))


def levels(l):
    """明るさの段: 画素の多い明るさの山。[(明るさ)] 明るい順ではなく暗い順"""
    h, _ = np.histogram(l, bins=100, range=(0, 1)); h = np.convolve(h / max(1, h.sum()), [.25, .5, .25], 'same'); out = []
    for i in range(1, 99):
        if h[i] >= .012 and h[i] >= h[i - 1] and h[i] > h[i + 1] and (not out or i - out[-1] >= 4): out.append(i)
    return [(i + .5) / 100 for i in out]


def main(files):
    worst = diff = cells = ng = 0; closest = 9.
    for f in files:
        d = json.load(open(f, encoding='utf-8')); G = d['groups']; ids = [g['id'] for g in G]
        plans = [{i: TARGETS[(k * 5 + i) % len(TARGETS)] for i in ids} for k in range(3)] + [{ids[0]: '#ee9048'}]
        with tempfile.TemporaryDirectory() as td:
            js, o = os.path.join(td, 'a.js'), os.path.join(td, 'o.json'); open(js, 'w', encoding='utf-8').write(JS)
            subprocess.run(['node', js, os.path.join(HERE, 'scene.js'), f, json.dumps(plans), o], check=True); J = json.load(open(o))
        m1 = 0
        for k in ('under', 'over'):
            u, lab = arr(d[k]), arr(d[k + '_map'])[..., :3]
            for to, b in zip(plans, J[k]):
                a = E.paint_groups(u, lab, G, to); z = np.frombuffer(base64.b64decode(b), np.uint8).reshape(a.shape); e = np.abs(a.astype(int) - z)[u[..., 3] > 0]; m1 = max(m1, int(e.max())); diff += int((e > 1).any(1).sum()) if e.ndim > 1 else 0
                same = (lab[..., 0] == 0) & (lab[..., 2] == 0); assert (a[same] == u[same]).all(), 'どのまとまりでもない所が変わった'
        worst = max(worst, m1); low = []
        for g in G:
            L = []
            for k in ('under', 'over'):
                u, lab = arr(d[k]), arr(d[k + '_map']); z = (lab[..., 0] == g['id']) & (lab[..., 2] == 0) & (u[..., 3] > 250); L.append(u[..., :3][z])
            px = np.concatenate(L); q = E.oklab(px / 255.); lv = levels(q[:, 0])
            if len(lv) < 1 or len(px) < 200: continue
            main_ = np.array([[l, *(np.median(q[np.abs(q[:, 0] - l) < .012][:, 1:], 0))] for l in lv])
            for t in TARGETS:
                r = np.floor(E.tone(main_, g, t) * 255 + .5) / 255; n = E.oklab(r)[:, 0]; gap = np.diff(n); cells += 1
                if len(gap) and gap.min() < .008: ng += 1; low.append((g['name'], t, round(float(gap.min()), 3), len(lv)))
                if len(gap): closest = min(closest, float(gap.min()))
        print(d['name'], '画面と組み立ての色の差 最大', m1, '/255', '段が近すぎる所', low[:6])
    print(f'{len(files)}体: 色の差 最大 {worst}/255(2以上の画素 {diff}) / 段の数と順番 {cells}通りで、消えた物 {ng}、いちばん近い段の差 {closest:.3f}')


if __name__ == '__main__': main(sys.argv[1:])
