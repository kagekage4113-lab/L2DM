# 細い線(下まつ毛・二重の線)を、緑に溶けた画像から取り出す。色は上まつ毛と同じ線の色にし、濃さだけを画像から取る。
# 頼んでいない線(上まつ毛・眉)が混ざって返ってきたら、合格済みの層の形で取り除く。
# python thin_lines.py Geminiの画像 出力PNG 線の色の元の層(上まつ毛) 取り除く層... --size W H
import sys, numpy as np, cv2
from PIL import Image
src, out, color_layer = sys.argv[1:4]; remove = sys.argv[4:]
ld = lambda p: np.array(Image.open(p).convert('RGBA')).astype(np.float32)
LA = ld(color_layer); H, W = LA.shape[:2]
Cl = np.median(LA[..., :3][LA[..., 3] > 240], 0)                 # 線の色
im = np.array(Image.open(src).convert('RGB')).astype(np.float32)
gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2]); B = np.median(im[gr > 200], 0)
v = Cl - B
A = np.clip(((im - B) @ v) / (v @ v), 0, 1); A[gr > 215] = 0
A = cv2.resize(A, (W, H), interpolation=cv2.INTER_LINEAR)
k = np.ones((3, 3), np.uint8)
for r in remove:
    L = ld(r); A[cv2.dilate((L[..., 3] > 30).astype(np.uint8), k, iterations=4) > 0] = 0
n, lab, st, _ = cv2.connectedComponentsWithStats((A > .25).astype(np.uint8))
keep = np.zeros((H, W), bool)
for i in range(1, n):
    if st[i, 4] >= 15: keep |= lab == i
A *= cv2.dilate(keep.astype(np.uint8), k) > 0
o = np.zeros((H, W, 4), np.float32); o[..., :3] = Cl; o[..., 3] = A * 255
Image.fromarray(o.astype(np.uint8)).save(out)
print(out, '線の色', Cl.round(), ' 画素(濃さ>0.5)', int((A > .5).sum()), ' (>0.25)', int((A > .25).sum()))
