"""作り物の組で、対応の精度をまとめて測る。 python measure.py 組(pair/whole) 角度 種 キャラ…   (4つずつ並べて動かす)"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import cv2   # noqa: E402
import numpy as np   # noqa: E402
import synth         # noqa: E402
from synth import ft, kf   # noqa: E402


def gaps(ch, T, rig, angle):
    """穴: 答えの絵では絵がある(まわり3pxも)のに、描いた絵が透けている画素の数。間の角度と、反対向きは答えの絵が無いので端までの向きだけ"""
    out = {}
    for t in (.25, .5, .75, 1.):
        W = T.picture(angle=angle * t, redraw=False)[..., 3] >= 250; W = cv2.erode(W.astype(np.uint8), np.ones((7, 7))) > 0
        c = rig.render(rig.keys['yaw'][0]['angle'] * t)[..., 3]; W[int(ch.chin):] = False
        out[t] = int((W & (c < .5)).sum())
    return out


def one(a):
    name, mode, angle, seed, cfg = a
    ft.CFG.update(cfg)
    try:
        return name, result(*synth.run(name, mode, angle, seed, log=lambda *_: None), angle)
    except Exception as e:
        return name, dict(error=repr(e))


def result(ch, T, src, rig, angle):
    key = rig.keys['yaw'][0]; r = {g: [round(float(v), 2) for v in synth.error(ch, T, key, g)] for g in ch.groups if g != 'neck'}
    end = rig.render(key['angle']); W = kf.premul(src['whole']); x0, x1 = int(ch.ax - 1.6 * ch.R), int(ch.ax + 1.6 * ch.R); y0, y1 = int(max(0, ch.chin - 2.6 * ch.R)), int(ch.chin)
    d = np.abs(end - W)[y0:y1, x0:x1].max(-1)
    return dict(angle=round(key['angle'], 1), err=r, check=ft.check(rig), src={g: k['source'] for g, k in key['groups'].items()}, end_match=round(float((d < 32).mean()), 3), holes=gaps(ch, T, rig, angle), open=[max(ft.open_gaps(rig, i)) for i in range(len(rig.keys['yaw']))])


def table(mode, angle, seed, names, cfg={}, workers=4):
    with ProcessPoolExecutor(workers) as ex:
        return dict(ex.map(one, [(n, mode, angle, seed, cfg) for n in names]))


if __name__ == '__main__':
    mode, angle, seed, names = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
    cfg = json.loads(os.environ.get('LD_CFG', '{}')); R = table(mode, angle, seed, names, cfg); allv = {}
    for n, r in R.items():
        if 'error' in r:
            print(n, r['error']); continue
        print(f'{n:12s} 角度{r["angle"]:+.1f} 端の一致{r["end_match"] * 100:.0f}% 最小面積{min(v["min_area"] for v in r["check"].values()):.2f} 穴{r["holes"]} すき間{r["open"]}\n    ' +
              ' '.join(f'{g}:{v[0]:.1f}/{v[1]:.1f}{"!" if r["src"][g] == "follow" else ""}' for g, v in r['err'].items()))
        for g, v in r['err'].items():
            allv.setdefault(ft.kind_of(g), []).append(v[:2])
    print(f'全体: 端の一致 平均{np.mean([r["end_match"] for r in R.values() if "err" in r]) * 100:.0f}%、最小面積 {min(v["min_area"] for r in R.values() if "err" in r for v in r["check"].values()):.2f}、穴 最大{max(max(r["holes"].values()) for r in R.values() if "err" in r)}画素、すき間 最大{max(max(r["open"]) for r in R.values() if "err" in r)}画素')
    print('まとめ', {k: np.round(np.nanmean(v, 0), 2).tolist() for k, v in allv.items()})
