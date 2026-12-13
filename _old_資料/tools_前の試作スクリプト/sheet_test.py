# -*- coding: utf-8 -*-
"""顔パーツシート(1枚)を読み取り、元絵の位置に戻せるかの試験。"""
import sys, os, json, numpy as np, cv2
from PIL import Image
import ldlib as L

CH = '../chars/Openeko'
sheet_path = sys.argv[1]
ref = L.load_rgba(f'{CH}/source/立ち絵.png'); H, W = ref.shape[:2]
lay = lambda n: L.load_rgba(f'{CH}/out/layers/{n}.png')

# ---- 1. シートを切る(段 → 段の中を左から)
im = Image.open(sheet_path).convert('RGB'); SW, SH = im.size
k = L.key(sheet_path, SW, SH, strong_despill=True)
a = k[..., 3] > .25
def runs(v, gap):
    idx = np.where(v)[0]; out = []; s = p = idx[0]
    for i in idx[1:]:
        if i - p > gap: out.append((s, p + 1)); s = i
        p = i
    out.append((s, p + 1)); return out
rows = [r for r in runs(a.sum(1) > 2, 15) if r[1] - r[0] > 6]
cells = []
for y0, y1 in rows:
    cols = [c for c in runs(a[y0:y1].sum(0) > 0, 25) if c[1] - c[0] > 6]
    cells.append([(x0, y0, x1, y1) for x0, x1 in cols])
print('段ごとの数:', [len(c) for c in cells])

def crop(b, pad=4):
    x0, y0, x1, y1 = b; x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
    return k[max(y0, 0):y1, max(x0, 0):x1].copy()

# ---- 2. 元絵に合わせる(暗さの形で、倍率と位置を探す)
gray = lambda rgb: rgb @ np.array([.299, .587, .114], np.float32)
dark_ref = ((1 - gray(ref[..., :3])) * ref[..., 3]).astype(np.float32)
fb = L.bbox(lay('face_base')[..., 3], .5)                    # 顔の土台の箱(探す範囲)
fx0, fy0, fx1, fy1 = fb; fw = fx1 - fx0

def match(part, region, scales, mode='dark'):
    """part(RGBA) を region 内で探す。戻り値 (score, s, x, y) 左上座標"""
    rx0, ry0, rx1, ry1 = [int(v) for v in region]
    if mode == 'dark':
        T0 = (1 - gray(part[..., :3])) * part[..., 3]; S = dark_ref[ry0:ry1, rx0:rx1]
    best = None
    for s in scales:
        t = cv2.resize(T0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= S.shape[0] or t.shape[1] >= S.shape[1] or t.size < 30: continue
        r = cv2.matchTemplate(S, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, ml = cv2.minMaxLoc(r)
        if best is None or mx > best[0]: best = (mx, s, rx0 + ml[0], ry0 + ml[1])
    return best

def match_rgb(part, s, region):
    """倍率を決めた上で、色ごと(マスク付き)位置を探す"""
    rx0, ry0, rx1, ry1 = [int(v) for v in region]
    t = cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    m = (t[..., 3:] > .6).astype(np.float32).repeat(3, 2)
    S = ref[ry0:ry1, rx0:rx1, :3].copy()
    r = cv2.matchTemplate(S, t[..., :3].copy(), cv2.TM_SQDIFF, mask=m)
    _, _, mn, _ = cv2.minMaxLoc(r)
    return rx0 + mn[0], ry0 + mn[1]

def paste(part, s, x, y):
    t = cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    out = np.zeros((H, W, 4), np.float32); h, w = t.shape[:2]
    out[y:y + h, x:x + w] = t[:max(0, min(h, H - y)), :max(0, min(w, W - x))]
    return out

eye_region = (fx0, fy0 + .25 * fw, fx1, fy0 + .75 * fw)
lashL, irisL, irisR, lashR = [crop(b) for b in cells[0]]
browL, crL, crR, browR = [crop(b) for b in cells[1]]
scales = np.arange(.15, .55, .005)
res = {}; placed = {}
for side, lash in (('L', lashL), ('R', lashR)):
    half = (eye_region[0], eye_region[1], (fx0 + fx1) / 2 + 10, eye_region[3]) if side == 'L' else ((fx0 + fx1) / 2 - 10, eye_region[1], eye_region[2], eye_region[3])
    sc, s, x, y = match(lash, half, scales)
    fine = np.arange(s - .006, s + .006, .001)
    sc, s, x, y = match(lash, (x - 15, y - 15, x + lash.shape[1] * s + 15, y + lash.shape[0] * s + 15), fine)
    res['lash_' + side] = dict(score=round(sc, 3), scale=round(s, 4), x=x, y=y)
    placed['lash_' + side] = paste(lash, s, x, y)
S = np.mean([res['lash_L']['scale'], res['lash_R']['scale']])
for side, iris in (('L', irisL), ('R', irisR)):
    lb = L.bbox(placed['lash_' + side][..., 3], .3)
    x, y = match_rgb(iris, S, (lb[0] - 10, lb[1] - 10, lb[2] + 10, lb[3] + 30))
    placed['iris_' + side] = paste(iris, S, x, y); res['iris_' + side] = dict(x=x, y=y)
for side, part, nm in (('L', browL, 'brow'), ('R', browR, 'brow'), ('L', crL, 'crease'), ('R', crR, 'crease')):
    lb = L.bbox(placed['lash_' + side][..., 3], .3)
    reg = (lb[0] - 40, lb[1] - 90, lb[2] + 40, lb[1] + (10 if nm == 'crease' else -5))
    sc, s, x, y = match(part, reg, np.arange(S - .02, S + .02, .002))
    placed[f'{nm}_{side}'] = paste(part, s, x, y); res[f'{nm}_{side}'] = dict(score=round(sc, 3), scale=round(s, 4), x=x, y=y)

# ---- 3. いまの結果(個別依頼)と比べる
def iou(a, b): a = a > .3; b = b > .3; return round((a & b).sum() / max((a | b).sum(), 1), 3)
def cen(a): ys, xs = np.nonzero(a > .5); return np.array([xs.mean(), ys.mean()])
for side in 'LR':
    old_lash = np.maximum(lay(f'eye_lash_{side}')[..., 3], lay(f'eye_lower_{side}')[..., 3])
    res['lash_' + side]['IoU_いまの結果'] = iou(placed['lash_' + side][..., 3], old_lash)
    res['iris_' + side]['中心のずれpx'] = [round(float(v), 1) for v in cen(placed['iris_' + side][..., 3]) - cen(lay(f'eye_iris_{side}')[..., 3])]
    res['iris_' + side]['大きさ比'] = round(float(np.sqrt((placed['iris_' + side][..., 3] > .5).sum() / (lay(f'eye_iris_{side}')[..., 3] > .5).sum())), 3)
    res['brow_' + side]['IoU_いまの結果'] = iou(placed['brow_' + side][..., 3], lay(f'brow_{side}')[..., 3])
    res['crease_' + side]['IoU_いまの結果'] = iou(placed['crease_' + side][..., 3], lay(f'eye_crease_{side}')[..., 3])
print('シート倍率(目):', round(S, 4), ' 顔の幅に対する黒目幅など →', json.dumps(res, ensure_ascii=False, indent=0))

# ---- 4. 見比べ画像: 元絵 / シートから置いた / いまの結果
def face_comp(names):
    o = L.over(np.zeros((H, W, 4), np.float32), lay('face_base'))
    for n in names: o = L.over(o, n)
    return o
from_sheet = face_comp([placed[n] for n in ('iris_L', 'iris_R', 'lash_L', 'lash_R', 'crease_L', 'crease_R', 'brow_L', 'brow_R')])
now = face_comp([lay(n) for n in ('eye_white_L', 'eye_white_R', 'eye_iris_L', 'eye_iris_R', 'eye_lower_L', 'eye_lower_R', 'eye_crease_L', 'eye_crease_R', 'eye_lash_L', 'eye_lash_R', 'brow_L', 'brow_R')])
y0, y1 = int(fy0 + .15 * fw), int(fy0 + .75 * fw); x0, x1 = int(fx0), int(fx1)
def rgb(x): return x[..., :3] * x[..., 3:] + (1 - x[..., 3:])
strip = np.concatenate([rgb(ref)[y0:y1, x0:x1], rgb(from_sheet)[y0:y1, x0:x1], rgb(now)[y0:y1, x0:x1]], 1)
strip = cv2.resize(strip, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
Image.fromarray((np.clip(strip, 0, 1) * 255).astype(np.uint8)).save('/home/claude/sheet_cmp.png')
# 重ね(元絵の上に、シートから置いた線を赤で)
ov = rgb(ref).copy(); m = np.maximum.reduce([placed[n][..., 3] for n in placed]) > .4
ov[m] = ov[m] * .4 + np.array([1, 0, 0]) * .6
Image.fromarray((cv2.resize(ov[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST) * 255).astype(np.uint8)).save('/home/claude/sheet_ov.png')
