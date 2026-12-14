"""キャラの組み立て結果(out/)から、衣装の置き方を見る絵を作る(比べるモード・自動モードの点検用)。

使い方: python tools/innerwear_char_view.py <キャラのフォルダ> <出力.png>
左から: 体+衣装(スカートなし) / 体+衣装+スカート半透明 / 組み立てた絵(スカートあり、止まった絵で衣装が見えないか)。
衣装は比べるモードの out/basematch/innerwear_*.png(4種類なら4行)、自動モードの out/layers/innerwear.png。
"""
import sys, os, glob, json
import numpy as np, cv2
from PIL import Image


def load(p):
    return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255


def over(a, b):
    ab = b[..., 3:]; aa = a[..., 3:]; oa = ab + aa * (1 - ab)
    return np.dstack([(b[..., :3] * ab + a[..., :3] * aa * (1 - ab)) / np.maximum(oa, 1e-6), oa])


def flat(x, bg=(.62, .62, .62)):
    return x[..., :3] * x[..., 3:] + np.array(bg, np.float32) * (1 - x[..., 3:])


def main(cdir, outp):
    lay = os.path.join(cdir, 'out', 'layers'); bm = os.path.join(cdir, 'out', 'basematch')
    body = load(os.path.join(lay, 'body.png'))
    ups = [load(p) for p in sorted(glob.glob(os.path.join(lay, 'sway_*.png'))) + [os.path.join(lay, 'body_front.png')] if os.path.isfile(p)]
    gs = sorted(glob.glob(os.path.join(bm, 'innerwear_*.png'))) or ([os.path.join(lay, 'innerwear.png')] if os.path.isfile(os.path.join(lay, 'innerwear.png')) else [])
    if not gs: print('衣装の層が無い'); return
    rows = []
    for gp in gs:
        g = load(gp)
        a = g[..., 3] > .05; ys, xs = np.nonzero(a)
        H, W = body.shape[:2]
        y0, y1 = max(0, ys.min() - 120), min(H, ys.max() + 160); x0, x1 = max(0, xs.min() - 120), min(W, xs.max() + 120)
        t1 = over(body, g)
        t2 = t1.copy()
        for u in ups:
            uu = u.copy(); uu[..., 3] *= .45; t2 = over(t2, uu)
        t3 = t1.copy()
        for u in ups: t3 = over(t3, u)
        tiles = [flat(t)[y0:y1, x0:x1] for t in (t1, t2, t3)]
        img = (np.clip(np.concatenate(tiles, 1), 0, 1) * 255).astype(np.uint8).copy()
        cv2.putText(img, os.path.splitext(os.path.basename(gp))[0], (8, 24), cv2.FONT_HERSHEY_SIMPLEX, .7, (160, 0, 160), 2)
        rows.append(img)
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 4), (0, w - r.shape[1]), (0, 0)), constant_values=255) for r in rows]
    Image.fromarray(np.concatenate(rows, 0)).save(outp)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
