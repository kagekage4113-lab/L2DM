# -*- coding: utf-8 -*-
"""手作業の正解(tools/eye4_truth.json、179769f の eye_truth.json と同じ)で、eye4_check の白目の取り方と、
組み立てた目の白目を確かめる(Duet_Eye4 用)。正解は元絵の座標で、画面の左 = L / 右 = R。
白目の正解 = 手で囲んだ目の開いた所 − 黒目 − 線(暗い画素)。eye4_check と同じく、黒目・上まつ毛の所は比べない。

    python tools/eye4_truth.py <キャラ名=キャラのフォルダ> ...

出す物: 目ごとに (1) eye4_check が元絵から取った白目と正解の IoU・余分・不足(1px の余裕つき)
(2) 組み立てた目の正面の白目と正解の IoU・余分・不足
"""
import os, sys, json
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import eye4_check as C

k3 = np.ones((3, 3), np.uint8)
dl = lambda m: cv2.dilate(m.astype(np.uint8), k3) > 0


def poly(shape, pts, k=8):
    m = np.zeros((shape[0] * k, shape[1] * k), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts) * k).astype(np.int32)], 1)
    return cv2.resize(m.astype(np.float32), (shape[1], shape[0]), interpolation=cv2.INTER_AREA) > .5


def score(m, t):
    n = max(1, t.sum())
    return dict(IoU=round(float((m & t).sum() / max(1, (m | t).sum())), 3),
                余分=round(float((m & ~dl(t)).sum() / n), 3), 不足=round(float((t & ~dl(m)).sum() / n), 3))


def run(pairs):
    T = json.load(open(os.path.join(os.path.dirname(__file__), 'eye4_truth.json'), encoding='utf-8'))
    out = []
    for ch, cdir in pairs:
        if ch not in T: continue
        src = np.asarray(Image.open(os.path.join(cdir, 'source', '立ち絵.png')).convert('RGBA')).astype(np.float32) / 255
        C.LAST.clear(); C.check(cdir)
        H, W = src.shape[:2]
        lum = cv2.cvtColor(src[..., :3], cv2.COLOR_RGB2Lab)[..., 0]
        for sd, tt in T[ch].items():
            if sd not in C.LAST: continue
            L = C.LAST[sd]; x, y = L['x'], L['y']; h, w = L['a'].shape
            op = poly((H, W), tt['open']); ir = poly((H, W), tt['iris']) & op
            tw = op & ~ir & (lum > 55)
            sub = np.zeros((h, w), bool)
            Y0, X0 = max(0, y), max(0, x); Y1, X1 = min(H, y + h), min(W, x + w)
            sub[Y0 - y:Y1 - y, X0 - x:X1 - x] = tw[Y0:Y1, X0:X1]
            t = sub & L['roi'] & ~L['excl']
            out.append(dict(キャラ=ch, 目=sd, 正解の白目px=int(t.sum()), 元絵から取った白目=score(L['a'], t), 組み立てた白目=score(L['b'], t)))
    return out


if __name__ == '__main__':
    pairs = [a.split('=', 1) for a in sys.argv[1:]]
    print(json.dumps(run(pairs), ensure_ascii=False, indent=1))
