# パーツの外形線を元絵の線に照合して、倍率と位置のずれを測る(どの部分の線で照合するかを指定)
import sys, numpy as np, cv2
from PIL import Image
ref = np.array(Image.open(sys.argv[1]).convert('RGBA')); H, W = ref.shape[:2]
part = np.array(Image.open(sys.argv[2]).convert('RGBA'))   # 元絵キャンバスに拡大済み(out/*.png)
y0, y1 = int(sys.argv[3]), int(sys.argv[4])               # 照合に使う外形線の縦範囲(髪で隠れていない所)
E = cv2.Canny(cv2.cvtColor(ref[..., :3], cv2.COLOR_RGB2GRAY), 50, 130)
DT = cv2.distanceTransform(255 - E, cv2.DIST_L2, 5)
a = (part[..., 3] > 128).astype(np.uint8)
cnt = cv2.morphologyEx(a, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
ys, xs = np.nonzero(cnt); sel = (ys >= y0) & (ys < y1); ys, xs = ys[sel].astype(np.float32), xs[sel].astype(np.float32)
cx, cy = xs.mean(), ys.mean()
def score(s, dx, dy):
    X = (xs - cx) * s + cx + dx; Y = (ys - cy) * s + cy + dy
    ok = (X >= 0) & (X < W - 1) & (Y >= 0) & (Y < H - 1)
    return float(np.mean(np.minimum(DT[Y[ok].astype(int), X[ok].astype(int)], 15)))
base = score(1, 0, 0); best = (base, 1, 0, 0)
for s in np.arange(0.94, 1.061, 0.01):
    for dx in range(-30, 31, 2):
        for dy in range(-30, 31, 2):
            v = score(s, dx, dy)
            if v < best[0]: best = (v, s, dx, dy)
v, s, dx, dy = best
for s2 in np.arange(s - 0.01, s + 0.011, 0.0025):
    for dx2 in range(dx - 2, dx + 3):
        for dy2 in range(dy - 2, dy + 3):
            w = score(s2, dx2, dy2)
            if w < best[0]: best = (w, s2, dx2, dy2)
print(f'線の点数 {len(xs)}  そのまま: 平均距離 {base:.2f}px  /  最良: {best[0]:.2f}px  倍率 {best[1]:.4f}  移動 ({best[2]},{best[3]})  (中心 {cx:.0f},{cy:.0f})')
