# 前髪を ML2D 形式(base + 左/中/右)に分け、全レイヤーを重ねて揺らし、穴・切り口を調べる
import sys, json, os, numpy as np, cv2
from PIL import Image
D = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)
ld = lambda n: np.array(Image.open(f'{D}/{n}.png')).astype(np.float32) / 255
ref = np.array(Image.open(sys.argv[3]).convert('RGBA'))
H, W = ref.shape[:2]
fr = ld('H4_前髪'); A = fr[..., 3]
ys, xs = np.where(A > 0.02); bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1; fw, fh = bx1 - bx0, by1 - by0
import os
from scipy import ndimage as ndi
# --- 前髪の分割(自動) ---
# 切り口 = 顔の肌が毛束の下から最初に見える高さ(+余白)。そこより下は、肌の隙間で分かれた毛束のかたまり(連結成分)をそのまま L/C/R にする。
# base は切り口の少し下まで不透明、そこから消えていく(ML2Dと同じ重なり方)。数値は px(割合ではない)。
MARGIN, GAP0, GAP1 = [float(v) for v in os.environ.get("LD_PX", "4,15,30").split(",")]
face = ld('B3_顔の土台')
vis = (face[..., 3] > .5) & (A < .1)
cutY = int(np.where(vis[:, bx0:bx1].any(1))[0].min() + MARGIN)
f0y, f1y = cutY + GAP0, cutY + GAP0 + GAP1
Y = np.arange(H)[:, None] * np.ones((1, W))
below = (A > .5) & (Y >= cutY)
lab, nl = ndi.label(below)
sizes = ndi.sum(below, lab, range(1, nl + 1))
keep = [i + 1 for i, v in enumerate(sizes) if v > 1500]
cx = {i: ndi.center_of_mass(below, lab, i)[1] for i in keep}
order = sorted(keep, key=lambda i: cx[i])
assert len(order) == 3, f'毛束のかたまりが{len(order)}個(3個を想定)'
big = np.zeros_like(lab)
for k, i in zip(('L', 'C', 'R'), order): big[lab == i] = {'L': 1, 'C': 2, 'R': 3}[k]
_, ii = ndi.distance_transform_edt(big == 0, return_indices=True)
near = big[ii[0], ii[1]]                       # 半透明の縁やごく小さい破片は、いちばん近いかたまりに入れる
okz = (Y >= cutY) & (A > .02)
fade = 1 - np.clip((Y - f0y) / (f1y - f0y), 0, 1)
def lay(a): x = fr.copy(); x[..., 3] = a; return x
chunks = {'L': lay(A * okz * (near == 1)), 'C': lay(A * okz * (near == 2)), 'R': lay(A * okz * (near == 3)), 'base': lay(A * fade)}
cut = (cutY - by0) / fh; xl = xr = 0
cy = float(cutY)
SIDE = {}
piv = {}
for k in 'LCR':   # 支点 = 切り口の高さでの、そのかたまりの中心(根元)
    r = chunks[k][..., 3][cutY:cutY + 25] > .3
    piv[k] = (float(np.where(r)[1].mean()), cy)
side = {k: ld(k) for k in ['H2_横髪_画面左', 'H3_横髪_画面右']}
for k, v in side.items():
    yy, xx = np.where(v[..., 3] > .5); top, bot = yy.min(), yy.max()
    # 根元 = 前髪(base)の下に隠れている高さ。そこから下だけ動かす
    yr = by0 + 0.45 * fh
    piv[k] = (float(xx[yy < yr + 20].mean()), float(yr)); SIDE[k] = (yr, bot)
stack = [('back', ld('H1_後ろ髪')), ('neck', ld('B2_首')), ('body', ld('B1_体')), ('face', ld('B3_顔の土台')),
         ('H2_横髪_画面左', side['H2_横髪_画面左']), ('H3_横髪_画面右', side['H3_横髪_画面右']),
         ('L', chunks['L']), ('C', chunks['C']), ('R', chunks['R']), ('base', chunks['base'])]
def move(img, p, dx, rot, name=None):
    if name in SIDE:   # 横髪: 根元は固定、毛先ほど大きく回す(ML2D の重みと同じ考え方)
        y0, y1 = SIDE[name]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        w = np.clip((yy - y0) / (y1 - y0), 0, 1); w = w * w * (3 - 2 * w)
        th = -np.radians(rot) * w
        px, py = p
        sx = px + (xx - px) * np.cos(th) - (yy - py) * np.sin(th)
        sy = py + (xx - px) * np.sin(th) + (yy - py) * np.cos(th)
        return cv2.remap(img, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    M = cv2.getRotationMatrix2D(p, rot, 1.0); M[0, 2] += dx
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
def comp(pose):
    c = np.zeros((H, W, 3), np.float32); a = np.zeros((H, W), np.float32); top = np.full((H, W), -1)
    for i, (n, img) in enumerate(stack):
        if n in pose: img = move(img, piv[n], *pose[n], name=n)
        al = img[..., 3]; c = img[..., :3] * al[..., None] + c * (1 - al[..., None]); a = al + a * (1 - al); top[al > .5] = i
    return c, a, top
poses = {'静止': {}, '中 右回転6°': {'C': (0, -6)}, '中 左回転6°': {'C': (0, 6)}, '中 右へ10px': {'C': (10, 0)},
         '前髪3つ ゆれ': {'L': (0, 6), 'C': (0, -6), 'R': (0, 6)}, '前髪3つ ゆれ逆': {'L': (0, -6), 'C': (0, 6), 'R': (0, -6)},
         '横髪 外へ5°': {'H2_横髪_画面左': (0, -5), 'H3_横髪_画面右': (0, 5)}, '横髪 内へ5°': {'H2_横髪_画面左': (0, 5), 'H3_横髪_画面右': (0, -5)},
         '全部ゆれ': {'L': (0, 6), 'C': (0, -6), 'R': (0, 6), 'H2_横髪_画面左': (0, -5), 'H3_横髪_画面右': (0, 5)}}
c0, a0, t0 = comp({})
inside = a0 > .5
res = {}; tiles = []
mag = np.array([1, 0, 1], np.float32)
for name, p in poses.items():
    c, a, t = comp(p)
    hole = inside & (a < .5)
    hairwas = inside & (t0 >= 4); skinnow = hairwas & (t == 3)    # 静止では髪 → 今は顔の土台(額などが見えた)
    backnow = hairwas & (t == 0)
    res[name] = dict(穴=int(hole.sum()), 髪だった所に額や頬が見えたpx=int(skinnow.sum()), 前の髪だった所に後ろ髪が見えたpx=int(backnow.sum()))
    img = ((c + mag * (1 - a[..., None])) * 255).clip(0, 255).astype(np.uint8)
    img[hole] = [0, 255, 255]
    tile = img[30:560, 430:950].copy()
    cv2.putText(tile, str(len(tiles)+1), (8, 30), 0, 1, (255, 255, 255), 2)
    tiles.append(tile)
    Image.fromarray(tile).save(f'{out}/pose_{len(tiles):02d}.png')
rows = [np.concatenate(tiles[i:i + 3], 1) for i in range(0, 9, 3)]
Image.fromarray(np.concatenate(rows, 0)).save(f'{out}/sway_sheet.png')
for k, v in chunks.items(): Image.fromarray((v * 255).astype(np.uint8)).save(f'{out}/hair_front_{k}.png')
json.dump(dict(切り口y=cutY, フェードy=[f0y, f1y], 支点={k: [round(float(v[0])), round(float(v[1]))] for k, v in piv.items()}, 結果=res), open(f'{out}/sway.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for k, v in res.items(): print(k, v)
