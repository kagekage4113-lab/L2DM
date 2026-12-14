"""衣装の色見本。各衣装を 元の絵・白・黒・赤・青 で並べる(Unity のシェーダー LD/InnerWear と同じ式)。

使い方: python tools/innerwear_color_swatch.py <出力.png> [色 ...]   色の既定: #FFFFFF #111111 #D02030 #2850C8
背景は灰色。陰影・線・レースの穴(透明)が残るかを見る。数値は <出力>.json(陰影の相関と幅)。
"""
import json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from basematch import registry, innerwear as IW

Y = np.array([.299, .587, .114], np.float32)


def main(outp, cols):
    rows, rep = [], {}
    for m in registry.load_all('innerwear')[0]:
        g = IW.load_garment(m); fabm = g['body'] | g['deco']; p = IW.color_params(g['rgba'], fabm)
        L0 = g['rgba'][..., :3] @ Y; fab = fabm & (g['rgba'][..., 3] > .5) & (L0 > IW.LINE_HI * p['生地の明るさ'])
        tiles = []; rep[m['id']] = dict(数値=p, 色={})
        for c in [None] + cols:
            x = IW.recolor(g['rgba'], p, c); L = x[..., :3] @ Y
            if c: rep[m['id']]['色'][c] = dict(陰影の相関=round(float(np.corrcoef(L0[fab], L[fab])[0, 1]), 4),
                                               陰影の幅_5から95=round(float(np.percentile(L[fab], 95) - np.percentile(L[fab], 5)), 4))
            tiles.append(x[..., :3] * x[..., 3:] + np.array([.62, .62, .62], np.float32) * (1 - x[..., 3:]))
        rows.append(np.concatenate(tiles, 1))
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 6), (0, w - r.shape[1]), (0, 0)), constant_values=1) for r in rows]
    Image.fromarray((np.clip(np.concatenate(rows, 0), 0, 1) * 255).astype(np.uint8)).save(outp)
    json.dump(rep, open(os.path.splitext(outp)[0] + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:] or ['#FFFFFF', '#111111', '#D02030', '#2850C8'])
