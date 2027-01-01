"""Unity の部品(LDFaceTurn・LDKeyformMesh)を mono で動かし、描く網の頂点・描く順・濃さが Python と同じか比べる。

  python unity_check.py キャラ [pair|whole] [角度]      作り物の組から作ったデータで比べる
  python unity_check.py キャラ onepic                   絵1枚から作ったデータ(rig/onepic.py)で、左右・上下・斜めを比べる
本物の Unity では動かしていない(仮の型の上で、同じ C# を動かしている)。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import synth
from synth import ft, kf, np, ROOT

HERE = Path(__file__).resolve().parent
U = ROOT / 'ld/unity/Scripts'


def compile_(w):
    for f in ('fake_unity', 'run_unity'):
        (w / f'{f}.cs').write_text((HERE / f'{f}.cs.txt').read_text('utf-8'), 'utf-8')
    r = subprocess.run(['mcs', '-warn:0', '-out:' + str(w / 'r.exe'), str(w / 'fake_unity.cs'), str(w / 'run_unity.cs')] + [str(U / f) for f in ('LDKeyformMesh.cs', 'LDFaceTurn.cs', 'LDLabel.cs')], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout + r.stderr); sys.exit('組み立てに失敗')


def read(p):
    out = {}
    for l in Path(p).read_text('utf-8').splitlines():
        a, part, kind, order, alpha, v = l.split('\t')
        out.setdefault(a, {})[(part, kind)] = (int(order), int(alpha), np.array([[float(z) for z in q.split(',')] for q in v.split()]) if v else None)
    return out


def main():
    name, mode, ang = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'pair', float(sys.argv[3]) if len(sys.argv) > 3 else 30.
    if mode == 'onepic':
        from rig import onepic
        ch = ft.Char(ROOT / 'chars' / name); rig = onepic.make(ch, log=lambda *_: None)
    else:
        ch, T, src, rig = synth.run(name, mode, ang, log=lambda *_: None)
    w = Path(tempfile.mkdtemp()); ft.export(rig, w / 'gen'); compile_(w); k0 = rig.keys['yaw']
    angs = [f'{k["angle"] * t:.4f}:0' for k in k0 for t in np.linspace(.1, 1, 10)] + ['0:0'] + [f'{x}:{k["angle"] * t:.4f}' for k in rig.keys.get('pitch', []) for t in (.3, .7, 1) for x in (0, 11)]; bad = 0
    lay = str(ch.dir / 'out/unity/Layout/rough_layout.json')
    for md in ('rest', 'tilt', 'sway'):
        print(md, subprocess.run(['mono', str(w / 'r.exe'), lay, str(w / 'gen/faceturn.json'), str(w / f'{md}.txt'), md] + angs, capture_output=True, text=True, env={'LANG': 'C.UTF-8', 'PATH': '/usr/bin:/bin'}).stdout.strip())
    C = read(w / 'rest.txt'); mx = mu = 0.; n = 0
    for a in angs:
        y, pt = map(float, a.split(':')); got = dict(C[a]); L = rig.layers(y, pt); y = y or pt; seen = {}
        for it, q, t, uv, pm, al in L:
            if it['group'] not in ch.groups or al < .004:
                continue
            if it['name'].startswith('fill_'):
                seen.setdefault((it['name'], 'F'), []).append((q, uv, al, pm)); continue
            kind = '元' if y == 0 else 'B' if pm is not it['pm'] else 'G' if (it['name'], 'A') in seen else 'A'
            seen.setdefault((it['name'], kind), []).append((q, uv, al, pm))
        if y == 0:
            bad += any(k[1] != '元' for k in got); continue
        # 元の順の薄い絵(G)と奥の絵(A)は同じ頂点。順は下で比べる
        for (p, k), v in seen.items():
            g = got.get((p, k))
            if g is None:
                print('描かれない', a, p, k); bad += 1; continue
            q, uv, al, pm = v[0]; mx = max(mx, np.abs(g[2][:, :2] - q).max()); h, wd = pm.shape[:2]
            mu = max(mu, np.abs(np.stack([g[2][:, 2] * wd, h - g[2][:, 3] * h], 1) - uv).max()); n += len(q)
            if k != 'G' and abs(g[1] / 255 - al) > .02:
                print('濃さが違う', a, p, k, g[1] / 255, al); bad += 1
        o1 = [(it['name'], 'B' if pm is not it['pm'] else '') for it, q, t, uv, pm, al in L if it['group'] in ch.groups and al >= .004 and not it['name'].startswith('fill_')]
        o2 = sorted(((g[0], ch_n(ch, p), k) for (p, k), g in got.items() if k != 'F'))
        f2 = [g[0] for (p, k), g in got.items() if k == 'F']; bad += bool(f2) and max(f2) >= min(o[0] for o in o2)      # 続きの絵は、いつも一番奥
        bad += len(f2) != sum(k == 'F' for _, k in seen)
        s1 = {}; [s1.setdefault(p, i) for i, (p, b) in enumerate(o1)]
        s2 = {}; [s2.setdefault(names(ch)[m], i) for i, (_, m, k) in enumerate(o2)]
        for p in s1:                                                # 描く順: 重なり得る(順の数字が違う)部品どうしの前後
            for r in s1:
                if (s1[p] < s1[r]) != (s2[p] < s2[r]) and order(got, p) != order(got, r):
                    print('順が違う', a, p, r); bad += 1
    print('奥の絵', {round(k['angle'], 1): [f['name'] for f in rig.fills.get(i, [])] for i, k in enumerate(k0)})
    print(f'頂点 {n} 点: 位置の差 最大 {mx:.4f}px  絵の中の位置の差 最大 {mu:.4f}px')
    # 傾けた時: 頭の支点の動きの後に、同じ曲げが付いてくる / 揺れた時: 揺れの分だけ動く
    Tl, Sw = read(w / 'tilt.txt'), read(w / 'sway.txt'); a = angs[9]; e = 0.
    for (p, k), g in C[a].items():
        if g[2] is None or p in ('neck', 'fill_neck'):
            continue
        X = np.hstack([g[2][:, :2], np.ones((len(g[2]), 1))]); Y = Tl[a][(p, k)][2][:, :2]; M = np.linalg.lstsq(X, Y, rcond=None)[0]
        e = max(e, np.abs(X @ M - Y).max()); rot = np.degrees(np.arctan2(M[0, 1], M[0, 0]))
        if abs(abs(rot) - 6) > .05:
            print('傾きが違う', p, rot); bad += 1
    print(f'頭を傾けた時: 形の崩れ 最大 {e:.4f}px(同じ形のまま、頭と一緒に回る)')
    m = [np.abs(Sw[a][k][2][:, 0]).max() for k in Sw[a] if k[1] in 'AB' and k[0].startswith('hair_front') and Sw[a][k][2] is not None]
    b = [(Sw[a][k][2][:, 0].mean() - C[a][k][2][:, 0].mean()) for k in Sw[a] if k[1] == 'B' and k in C[a] and k[0].startswith('hair_')]
    print('揺れた髪: 向き別の絵の平均の横の動き', np.round(b, 2).tolist(), 'px(揺れの平均 6px 前後)')
    ok = bad == 0 and mx < .02 and mu < .05 and e < .02
    print('合格' if ok else f'不合格({bad}件)'); sys.exit(0 if ok else 1)


def names(ch):
    return {i['n']: i['name'] for i in ch.items}


def ch_n(ch, p):
    return next(i['n'] for i in ch.items if i['name'] == p)


def order(got, p):
    return min(v[0] for k, v in got.items() if k[0] == p)


if __name__ == '__main__':
    main()
