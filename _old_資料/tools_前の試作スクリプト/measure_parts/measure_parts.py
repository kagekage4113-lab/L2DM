#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L2DM パーツ一式の測定器(共通の物差し)。どの生成方法で作ったパーツでも、同じ指標で比べる。 Claude 2026-12-10
入力: config.json(下の例)。 出力: metrics.json と check_sheet.png
指標:
  rest_diff_gt8 / gt24 : 静止姿勢の再合成と元絵の差が 8 / 24 を超えた画素数(確認範囲 ROI の中、元絵が不透明な所だけ)
  holes                 : 元絵が不透明(>200)なのに、合成の不透明度が元絵の 90% 未満になった画素数(穴・透け)
  skin_where_hair_was   : 姿勢を変えたとき、元は髪だった所に肌色(下地)が見える画素数
使い方: python measure_parts.py config.json
config 例:
{ "reference": "bustup_reference.png",
  "roi": [580,70,780,340],                      // x0,y0,x1,y1
  "layers": [ {"file":"forehead_underlay_full.png"}, {"file":"rest_full.png"},
              {"file":"hair_front_base_full.png"}, {"file":"hair_front_L_full.png","group":"L"} ],   // 下から上の順
  "groups": { "L": {"pivot":[628,206]} },        // 動かす塊と支点(元絵の画素座標)
  "poses":  { "L右10": {"L":[10,0,0]}, "L回転6": {"L":[0,0,6]} },   // 塊: [dx, dy, 回転角(度)]
  "out": "result" }
必要: python3, numpy, opencv-python, Pillow
"""
import sys, os, json
import numpy as np, cv2
from PIL import Image

def load(p): return np.array(Image.open(p).convert('RGBA')).astype(np.float32)
def over(dst, src):
    a = src[..., 3:4] / 255; da = dst[..., 3:4] / 255; oa = a + da * (1 - a)
    return np.dstack([(src[..., :3] * a + dst[..., :3] * da * (1 - a)) / np.maximum(oa, 1e-6), oa * 255])
def xform(img, dx, dy, ang, piv, W, H):
    M = cv2.getRotationMatrix2D((float(piv[0]), float(piv[1])), -ang, 1.0); M[0, 2] += dx; M[1, 2] += dy
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
def is_skin(im):
    lum = 0.299 * im[..., 0] + 0.587 * im[..., 1] + 0.114 * im[..., 2]
    return (lum > 165) & (im[..., 0] > im[..., 2] + 6) & (im[..., 1] > im[..., 2] + 4)

def main(cfg_path):
    base = os.path.dirname(os.path.abspath(cfg_path)); cfg = json.load(open(cfg_path, encoding='utf-8'))
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    ref = load(P(cfg['reference'])); H, W = ref.shape[:2]
    layers = [(load(P(l['file'])), l.get('group')) for l in cfg['layers']]
    for im, _ in layers:
        if im.shape[:2] != (H, W): raise SystemExit('レイヤーの大きさが元絵と違う: ' + str(im.shape))
    groups = cfg.get('groups', {}); x0, y0, x1, y1 = cfg['roi']
    roi = np.zeros((H, W), bool); roi[y0:y1, x0:x1] = True
    op = (ref[..., 3] > 200) & roi
    ref_hair = (ref[..., 3] > 0) & ~is_skin(ref)
    def comp(pose):
        c = np.zeros((H, W, 4), np.float32)
        for im, g in layers:
            if g and g in pose: dx, dy, a = pose[g]; im = xform(im, dx, dy, a, groups[g]['pivot'], W, H)
            c = over(c, im)
        return c
    def metrics(c):
        d = np.abs(c[..., :3] - ref[..., :3]).max(2)
        return dict(diff_gt8=int(((d > 8) & op).sum()), diff_gt24=int(((d > 24) & op).sum()),
                    holes=int((op & (c[..., 3] < ref[..., 3] * 0.9)).sum()),
                    skin_where_hair_was=int((is_skin(c) & ref_hair & roi & (d > 24)).sum()))
    res = {'roi_opaque_px': int(op.sum())}
    c0 = comp({}); res['rest'] = metrics(c0)
    tiles = [c0]; names = ['rest']
    for k, pose in cfg.get('poses', {}).items():
        c = comp(pose); res[k] = metrics(c); tiles.append(c); names.append(k)
    out = P(cfg.get('out', 'result')); os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, 'metrics.json'), 'w'), ensure_ascii=False, indent=1)
    def bg(c, col): a = c[..., 3:4] / 255; return (c[..., :3] * a + np.array(col, np.float32) * (1 - a)).clip(0, 255).astype(np.uint8)
    cols = []
    for c in tiles: cols.append(np.vstack([bg(c, (255, 255, 255))[y0:y1, x0:x1], bg(c, (40, 40, 48))[y0:y1, x0:x1]]))
    per = 5; rows = []
    for i in range(0, len(cols), per):
        r = cols[i:i + per]
        while len(r) < per: r.append(np.zeros_like(cols[0]))
        rows.append(np.hstack(r))
    Image.fromarray(np.vstack(rows)).save(os.path.join(out, 'check_sheet.png'))
    print(json.dumps(res, ensure_ascii=False, indent=1))
if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    main(sys.argv[1])
