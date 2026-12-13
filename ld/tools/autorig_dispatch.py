"""揺れ物の部品を、性質と形だけでどの処理に回すかを確かめる(初めて見るキャラ・部品名を想定した試験)。

使い方(L2DM のルートで):
  python ld/tools/autorig_dispatch.py --out work/rig-tests/dispatch
chars/ の下の全キャラについて、spec.json の sway を一件ずつ調べる。部品の絵(out/layers/sway_<part>.png)が
あるものは、part の語と説明文を消して「形だけ」で決めても同じ種類になるかも確かめる。形だけで決めるときは、
顔(out/layers/face_base.png)の枠を物差しにして、部品の大きさと高さも使う。
spec.json に書かれていないのに out/layers にある sway_*.png(例: 設定の旗から作られた布)も、
ファイル名の語を part として同じように調べる。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from autorig import dispatch as D  # noqa: E402
from autorig.source import project_root  # noqa: E402


def _alpha(png):
    return np.asarray(Image.open(png).convert('RGBA'))[..., 3] if os.path.exists(png) else None


def _face_box(layers):
    a = _alpha(os.path.join(layers, 'face_base.png'))
    if a is None or not (a > 25).any():
        return None
    ys, xs = np.nonzero(a > 25)
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def main():
    ap = argparse.ArgumentParser(description='揺れ物の振り分けの試験')
    ap.add_argument('--out', required=True); ap.add_argument('--root', default=None)
    a = ap.parse_args(); root = a.root or project_root(); os.makedirs(a.out, exist_ok=True)
    rows = []; tests = []
    for ch in sorted(os.listdir(os.path.join(root, 'chars'))):
        sp = os.path.join(root, 'chars', ch, 'spec.json')
        if not os.path.exists(sp):
            continue
        layers = os.path.join(root, 'chars', ch, 'out', 'layers')
        fb = _face_box(layers)
        entries = list(json.load(open(sp, encoding='utf-8')).get('sway', []))
        named = {str(e.get('part')) for e in entries}
        if os.path.isdir(layers):
            for fn in sorted(os.listdir(layers)):
                if fn.startswith('sway_') and fn.endswith('.png') and fn[5:-4] not in named:
                    entries.append(dict(id='(spec に無い)', part=fn[5:-4], label=f'{fn} (説明文なし)'))
        for e in entries:
            al = _alpha(os.path.join(layers, f"sway_{e.get('part')}.png"))
            c_full = D.choose(e, al, fb)
            c_desc = D.choose(dict(label=e.get('label'), desc=e.get('desc')), al, fb)
            c_shape = D.choose({}, al, fb) if al is not None else None
            rows.append(dict(char=ch, id=e.get('id'), part=e.get('part'), label=e.get('label'), face_box=fb,
                             by_part=c_full.kind, by_desc=c_desc.kind, by_desc_via=c_desc.by,
                             by_shape=None if c_shape is None else c_shape.kind,
                             shape_status=None if c_shape is None else c_shape.status,
                             shape=None if c_shape is None else c_shape.shape))
            if e.get('desc') or e.get('label') and '説明文なし' not in str(e.get('label')):
                tests.append(dict(name=f"{ch} {e.get('id')}: part を消しても説明文から同じ種類", ok=c_desc.kind == c_full.kind))
            if c_shape is not None:
                tests.append(dict(name=f"{ch} {e.get('id')}: part も説明文も消して、形だけでも同じ種類", ok=c_shape.kind == c_full.kind))
    # 合成: 初めて見る部品名と形
    H = 200; z = np.zeros((H, H), np.uint8)
    strip = z.copy(); strip[10:190, 90:110] = 255                       # 縦に細長い
    fan = z.copy()
    for y in range(20, 180):
        hw = 20 + (y - 20) * 0.5; fan[y, int(100 - hw):int(100 + hw)] = 255  # 下へ広がる
    twin = z.copy(); twin[10:40, 40:160] = 255; twin[40:190, 45:80] = 255; twin[40:190, 120:155] = 255   # 横に広く、下が 2 本
    tests += [dict(name='合成: 知らない部品名の細長い形は「垂れる細いもの」', ok=D.choose(dict(part='zzz'), strip).kind == D.HANGING),
              dict(name='合成: 知らない部品名の下へ広がる形は「広がる布」', ok=D.choose(dict(part='zzz'), fan).kind == D.FLARED),
              dict(name='合成: 説明文に「マント」→ 肩で留まる布', ok=D.choose(dict(desc='黒いマント'), fan).kind == D.SHOULDER),
              dict(name='合成: 絵も説明も無い → review', ok=D.choose({}, None).status == 'review'),
              dict(name='合成: 左右反転しても同じ種類', ok=D.choose({}, strip[:, ::-1]).kind == D.HANGING and D.choose({}, fan[:, ::-1]).kind == D.FLARED),
              dict(name='合成: 下が 2 本に分かれた形(尾のあるリボン)は「垂れる細いもの」', ok=D.choose(dict(part='zzz'), twin).kind == D.HANGING),
              dict(name='合成: 2 倍に拡大しても同じ種類', ok=D.choose({}, np.kron(fan, np.ones((2, 2), np.uint8))).kind == D.FLARED)]
    # 合成(顔の枠つき): 大きさと高さで決める
    G = 400; zz = np.zeros((G, G), np.uint8); face = (170, 20, 229, 99)     # 幅 60・高さ 80 の顔
    slit = zz.copy(); slit[200:390, 120:280] = 255; slit[300:390, 198:203] = 0    # 顔の 2.7 倍の幅、下にすき間(スリット)
    cape = zz.copy(); cape[105:150, 110:195] = 255; cape[105:150, 205:290] = 255    # 首のすぐ下の、左右に分かれた広い布
    tie_ = zz.copy(); tie_[105:200, 190:210] = 255                                   # 首から垂れる細い物
    big = lambda m: np.kron(m, np.ones((2, 2), np.uint8)); big_face = tuple(2 * v + (1 if i >= 2 else 0) for i, v in enumerate(face))
    tests += [dict(name='合成(顔つき): 下が 2 本に分かれていても、顔より十分広い布は「広がる布」(スリットのあるスカート)', ok=D.choose({}, slit, face).kind == D.FLARED),
              dict(name='合成(顔つき): 首のすぐ下の広い布は「肩で留まる布」', ok=D.choose({}, cape, face).kind == D.SHOULDER),
              dict(name='合成(顔つき): 首から垂れる細い物は「垂れる細いもの」', ok=D.choose({}, tie_, face).kind == D.HANGING),
              dict(name='合成(顔つき): 絵も顔も 2 倍にしても同じ種類', ok=[D.choose({}, big(m), big_face).kind for m in (slit, cape, tie_)] == [D.FLARED, D.SHOULDER, D.HANGING]),
              dict(name='合成(顔つき): 左右反転しても同じ種類', ok=[D.choose({}, m[:, ::-1], (G - 1 - face[2], face[1], G - 1 - face[0], face[3])).kind for m in (slit, cape, tie_)] == [D.FLARED, D.SHOULDER, D.HANGING])]
    m = dict(rows=rows, tests=tests, all_tests_ok=all(t['ok'] for t in tests))
    json.dump(m, open(os.path.join(a.out, 'metrics.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    L = ['# 揺れ物の振り分け\n', '| キャラ | id | part | 名前 | part で | 説明文で | 形だけで |', '|---|---|---|---|---|---|---|']
    for r in rows:
        L.append(f"| {r['char']} | {r['id']} | {r['part']} | {r['label']} | {r['by_part']} | {r['by_desc']}({r['by_desc_via']}) | "
                 f"{r['by_shape'] or '絵が無い'}{'' if not r['shape'] else '(幅=顔の %s 倍、上端=顔の下 %s、縦横比 %s、上下の幅の比 %s、%s)' % (r['shape'].get('width_face', '-'), r['shape'].get('top_below_face', '-'), r['shape']['aspect'], r['shape']['spread'], r['shape_status'])} |")
    L.append('\n## 試験\n'); L += [f"- {'合格' if t['ok'] else '不合格'}: {t['name']}" for t in tests]
    open(os.path.join(a.out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n'); print('\n'.join(L))


if __name__ == '__main__':
    main()
