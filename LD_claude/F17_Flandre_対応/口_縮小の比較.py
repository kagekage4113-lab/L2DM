import sys, glob, json, os, numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'ld'))
import ldsplit as S, ldlib as L, ldsplitface as SF
"""口の縮小の比較: 返りの口を一度だけ縮めた理想と、現行(R00 の大きさを経由)・高解像度(返りのまま R10 を作る)を比べる。
  python3 口_縮小の比較.py <検査した候補のフォルダー> [出力フォルダー]
大きさ(targets)はフランの組み立て結果の口の大きさ。"""
cand = sys.argv[1].rstrip('/') + '/'
OUT = sys.argv[2] if len(sys.argv) > 2 else '.'
lay = json.load(open(cand + 'layout.json'))
raw = np.array(Image.open(cand + '返り.png').convert('RGB'))
k = S._key(raw, True)
names = ['mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_smile']
cells = {c['id']: c for c in lay['cells']}
hi = []
for n in names:
    x0, y0, x1, y1 = cells[n]['frame']; sub = k[y0:y1, x0:x1]; b = L.bbox(sub[..., 3], .1); hi.append(sub[b[1]:b[3], b[0]:b[2]].copy())
def strip(ms, pad=.12):
    side = max(max(m.shape[:2]) for m in ms); cs = side + 2 * max(4, round(pad * side))
    st = np.zeros((cs, cs * 5, 3), np.float32); st[..., 1] = 1
    for i, m in enumerate(ms):
        y, x = (cs - m.shape[0]) // 2, i * cs + (cs - m.shape[1]) // 2; a = m[..., 3:4]
        st[y:y + m.shape[0], x:x + m.shape[1]] = st[y:y + m.shape[0], x:x + m.shape[1]] * (1 - a) + m[..., :3] * a
    return (np.clip(st, 0, 1) * 255).astype(np.uint8)
Image.fromarray(strip(hi)).save(os.path.join(OUT, 'R10_hi.png'))
def shapes(p):
    sh = L.key(p, *Image.open(p).size, start=8, width=110, solid_th=0.97, strong_despill=True)
    return SF.mouths(sh)
cur = shapes(cand + 'requests/R10.png'); hs = shapes(os.path.join(OUT, 'R10_hi.png'))
targets = {'mouth_a': (26, 18), 'mouth_i': (30, 8), 'mouth_u': (12, 12), 'mouth_o': (20, 19), 'mouth_smile': (30, 19)}
def rs(m, wh):
    pm = m.copy(); pm[..., :3] *= pm[..., 3:4]
    o = cv2.resize(pm, wh, interpolation=cv2.INTER_AREA); return o
def unpm(o):
    o = o.copy(); a = o[..., 3:4]; o[..., :3] = np.where(a > 1e-3, o[..., :3] / np.maximum(a, 1e-3), 0); return o.clip(0, 1)
rows = []; res = {}
for n, h_, c_, s_ in zip(names, hi, cur, hs):
    wh = targets[n]; ideal = rs(h_, wh); a = rs(c_, wh); b = rs(s_, wh)
    e = lambda x: (float(np.abs(x[..., 3] - ideal[..., 3]).mean() * 255), float(np.abs(x[..., :3] - ideal[..., :3]).mean() * 255))
    res[n] = dict(現行=[round(v, 2) for v in e(a)], 高解像度=[round(v, 2) for v in e(b)],
                  形の縦横_返り=round(h_.shape[1] / h_.shape[0], 3), 形の縦横_現行=round(c_.shape[1] / c_.shape[0], 3), 形の縦横_高解像度=round(s_.shape[1] / s_.shape[0], 3),
                  幅_返り=h_.shape[1], 幅_現行R10=c_.shape[1], 幅_高解像度R10=s_.shape[1])
    Z = 10
    def show(o):
        o = unpm(o); bg = np.ones(o.shape[:2] + (3,), np.float32) * np.array([1, .95, .9]); a_ = o[..., 3:4]
        im = (bg * (1 - a_) + o[..., :3] * a_); return cv2.resize((im * 255).astype(np.uint8), (wh[0] * Z, wh[1] * Z), interpolation=cv2.INTER_NEAREST)
    big = lambda m: cv2.resize((unpm(rs(m, (wh[0] * Z, wh[1] * Z)))[..., :3] * unpm(rs(m, (wh[0] * Z, wh[1] * Z)))[..., 3:4] + np.array([1, .95, .9]) * (1 - unpm(rs(m, (wh[0] * Z, wh[1] * Z)))[..., 3:4])) .astype(np.float32) * 255, None, fx=1, fy=1).astype(np.uint8)
    rows.append([big(h_), show(ideal), show(a), show(b)])
print(json.dumps(res, ensure_ascii=False, indent=1))
# ratio between mouths (width relative to mouth_a)
for lab, ms in (('返り', hi), ('現行', cur), ('高解像度', hs)):
    print(lab, [round(m.shape[1] / ms[0].shape[1], 3) for m in ms], [round(m.shape[0] / ms[0].shape[0], 3) for m in ms])
H = max(max(r[0].shape[0] for r in rows) for _ in [0]); pad = 8
W = sum(max(x.shape[1] for x in col) + pad for col in zip(*rows))
canvas = np.full((sum(max(x.shape[0] for x in r) + pad for r in rows), W, 3), 255, np.uint8)
y = 0
for r in rows:
    x = 0; hh = max(i.shape[0] for i in r)
    for j, im in enumerate(r):
        canvas[y:y + im.shape[0], x:x + im.shape[1]] = im; x += max(rr[j].shape[1] for rr in rows) + pad
    y += hh + pad
Image.fromarray(canvas).save(os.path.join(OUT, '口_縮小の比較.png')); print(canvas.shape)
