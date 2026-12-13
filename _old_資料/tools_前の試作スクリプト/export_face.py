# 目・眉の層を、Unity(LDFace)用に書き出す。目ごと・眉ごとに同じ大きさの画像にし、カーブのデータ(JSON)を付ける。
import numpy as np, json, sys, runpy, io, contextlib, os
from PIL import Image
F = sys.argv[1]; OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
sys.argv = ['eye_curve.py', F]
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path('eye_curve.py'); b = runpy.run_path('brow_test.py')
H, W = g['H'], g['W']; side = g['side']
layers = {'white': g['WH'], 'iris': g['IR'], 'lash': g['LA'], 'lower': g['LL'], 'crease': g['CR']}
def bbox(arrs):
    m = np.zeros((H, W), bool)
    for a in arrs: m |= a[..., 3] > .02
    ys, xs = np.where(m); return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
def save(img, box, name):
    x0, y0, x1, y1 = box; Image.fromarray((img[y0:y1, x0:x1] * 255).clip(0, 255).astype(np.uint8)).save(f'{OUT}/{name}.png')
data = dict(eyes=[], brows=[])
for s, tag in ((0, 'L'), (1, 'R')):
    e = g['EYE'][s]; ls = {k: side(v, s) for k, v in layers.items() if v is not None}
    x0, y0, x1, y1 = bbox(ls.values())
    x0 -= 8; x1 += 8; y0 -= 8; y1 = int(max(y1, e['lo'][e['xa']:e['xb']].max()) + 16)
    for k, v in ls.items(): save(v, (x0, y0, x1, y1), f'eye_{k}_{tag}')
    data['eyes'].append(dict(name=tag, x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0),
        up=[round(float(v - y0), 2) for v in e['up'][x0:x1]], lo=[round(float(v - y0), 2) for v in e['lo'][x0:x1]],
        xa=int(e['xa'] - x0), xb=int(e['xb'] - x0), layers=list(ls)))
    br = side(g['BR'], s); bx0, by0, bx1, by1 = bbox([br]); bx0 -= 4; bx1 += 4; by0 -= 16; by1 += 16
    save(br, (bx0, by0, bx1, by1), f'brow_{tag}')
    B = b['BROWS'][s]
    data['brows'].append(dict(name=tag, x=int(bx0), y=int(by0), w=int(bx1 - bx0), h=int(by1 - by0), inner=int(B['inner'] - bx0), outer=int(B['outer'] - bx0)))
for e in data['eyes']:   # 黒目の中心(黒目を小さくするときの中心)
    ia = np.array(Image.open(f"{OUT}/eye_iris_{e['name']}.png"))[..., 3] > 128; yy, xx = np.nonzero(ia)
    e['irisX'] = round(float(xx.mean()), 2); e['irisY'] = round(float(yy.mean()), 2)
json.dump(data, open(f'{OUT}/ld_face.json', 'w', encoding='utf-8'), ensure_ascii=False)
for e in data['eyes']: print('目', e['name'], e['x'], e['y'], e['w'], e['h'], e['layers'])
for e in data['brows']: print('眉', e['name'], e['x'], e['y'], e['w'], e['h'], e['inner'], e['outer'])
