# ベース(体・首・顔の土台)を元絵に「位置と倍率だけ」で合わせ、重ねて比べる
import sys, json, os, numpy as np, cv2
from PIL import Image
ref_p, out = sys.argv[1], sys.argv[2]
parts = [a.split('=') for a in sys.argv[3:]]   # name=path  (下から順)
os.makedirs(out, exist_ok=True)
ref = np.array(Image.open(ref_p).convert('RGBA')); H, W = ref.shape[:2]
ref_rgb = ref[..., :3]; ref_a = ref[..., 3] > 128

def key(rgb):
    r, g, b = [rgb[..., i].astype(np.float32) for i in range(3)]
    gr = g - np.maximum(r, b); a = 1 - np.clip((gr - 40) / 110.0, 0, 1)
    o = rgb.astype(np.float32).copy(); o[..., 1] = np.minimum(g, np.maximum(r, b) + 6)
    return o.clip(0, 255).astype(np.uint8), a

def gray(x): return cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float32)

res = {}; layers = []
for name, p in parts:
    src = np.array(Image.open(p).convert('RGB'))
    h0, w0 = src.shape[:2]; k = W / w0
    rgb, a = key(src)
    rgb = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_CUBIC); a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    # ECC(相似変換に近い affine)で、パーツ→元絵
    m = (cv2.erode((a > 0.95).astype(np.uint8), np.ones((5, 5), np.uint8)) * 255)
    warp = np.eye(2, 3, dtype=np.float32)
    s = 0.5
    T = cv2.resize(gray(rgb), None, fx=s, fy=s); I = cv2.resize(gray(ref_rgb), None, fx=s, fy=s); M = cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6)
    try:
        cc = None  # 3枚とも同じキャンバス(元絵の0.795倍)で返ってきたので、そのまま拡大だけ
    except cv2.error as e:
        cc = None
    warp[:, 2] /= s
    A = warp[:, :2]; sx = float(np.hypot(A[0, 0], A[1, 0])); sy = float(np.hypot(A[0, 1], A[1, 1])); rot = float(np.degrees(np.arctan2(A[1, 0], A[0, 0])))
    # 方針: 位置と倍率だけ → 回転0・縦横同倍率に直す(中心は保つ)
    sc = (sx + sy) / 2; cx, cy = W / 2, H / 2
    pc = A @ np.array([cx, cy]) + warp[:, 2]
    S = np.array([[sc, 0, pc[0] - sc * cx], [0, sc, pc[1] - sc * cy]], np.float32)
    rgbw = cv2.warpAffine(rgb, S, (W, H), flags=cv2.INTER_CUBIC, borderValue=(0, 255, 0))
    aw = cv2.warpAffine(a, S, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    op = aw > 0.9
    d = np.abs(rgbw.astype(int) - ref_rgb.astype(int)).max(2)
    both = op & ref_a
    res[name] = dict(ecc=None if cc is None else round(float(cc), 3),
        倍率_元出力から=round(k * sc, 4), 倍率x_y=[round(k*sx, 4), round(k*sy, 4)], 縦横比のずれ=round(abs(sx/sy-1), 4),
        回転_度=round(rot, 2), 移動px=[round(float(S[0, 2]), 1), round(float(S[1, 2]), 1)],
        不透明px=int(op.sum()), 色差24以下の割合=round(float((d[both] <= 24).mean()), 3), 色差48以下の割合=round(float((d[both] <= 48).mean()), 3),
        元絵の外にはみ出すpx=int((op & ~ref_a).sum()))
    Image.fromarray(np.dstack([rgbw, (aw * 255).astype(np.uint8)])).save(f'{out}/{name}.png')
    layers.append((name, rgbw, aw))
    print(name, res[name])

# 重ねる(下から)
comp = np.zeros((H, W, 3), np.float32); ca = np.zeros((H, W), np.float32)
for _, r, a in layers:
    comp = r * a[..., None] + comp * (1 - a[..., None]); ca = a + ca * (1 - a)
mag = np.array([255, 0, 255], np.float32)
on = (comp + mag * (1 - ca[..., None])).clip(0,255).astype(np.uint8)
Image.fromarray(np.dstack([(comp/np.maximum(ca,1e-3)[...,None]).clip(0,255).astype(np.uint8), (ca * 255).astype(np.uint8)])).save(f'{out}/base_composite.png')
# 元絵の輪郭(赤)をベースの上に重ねる
edges = cv2.Canny(cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY), 60, 140) > 0
ov = on.copy(); ov[edges] = [255, 40, 40]
# 元絵の上に半透明で
blend = (ref_rgb * 0.5 + on * 0.5).astype(np.uint8)
# ベースが無い所(元絵では不透明)= 上の層(髪など)が覆う必要がある所 → 黄色
gap = ref_a & (ca < 0.5)
gp = ref_rgb.copy(); gp[gap] = (gp[gap] * 0.3 + np.array([255, 230, 0]) * 0.7).astype(np.uint8)
res['合成'] = dict(元絵で不透明なのにベースが無いpx=int(gap.sum()), ベースが元絵の外に出るpx=int(((ca > 0.5) & ~ref_a).sum()))
def crop(x): return cv2.resize(x[0:1149, 180:1190], (505, 575))
sheet = np.concatenate([crop(ref_rgb), crop(on), crop(ov), crop(gp)], 1)
Image.fromarray(sheet).save(f'{out}/check_sheet.png')
fz = lambda x: x[200:620, 480:900]
sheet2 = np.concatenate([fz(ref_rgb), fz(ov), fz(blend)], 1)
Image.fromarray(sheet2).save(f'{out}/check_face.png')
json.dump(res, open(f'{out}/metrics.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(res['合成'])
