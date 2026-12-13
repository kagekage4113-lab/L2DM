# 前髪のずれの原因を調べる: 動かしたとき、差が出た画素が「どの層」なのかを色で示す
import numpy as np, cv2, json, runpy, sys
from PIL import Image
_a = list(sys.argv); sys.argv = ['sway_test.py', _a[1], _a[2], _a[3]]
g = runpy.run_path('sway_test.py')
comp, poses, chunks = g['comp'], g['poses'], g['chunks']
c0, a0, t0 = comp({})
y0, y1, x0, x1 = 180, 440, 470, 900
names = ['静止', '中 右へ10px', '前髪3つ ゆれ', '中 右回転6°', '全部ゆれ']
col = {9: (255, 40, 40), 6: (40, 120, 255), 7: (40, 120, 255), 8: (40, 120, 255), 3: (255, 220, 0), 4: (0, 220, 0), 5: (0, 220, 0), 0: (255, 0, 255)}
rows = []; stat = {}
for n in names:
    c, a, t = comp(poses[n])
    img = (c * 255).clip(0, 255).astype(np.uint8)
    d = np.abs(c - c0).max(2) > 0.12
    ov = (img * 0.35).astype(np.uint8)
    for k, v in col.items(): ov[d & (t == k)] = v
    stat[n] = {k: int((d & (t == k)).sum()) for k in [9, 6, 7, 8, 3, 0]}
    rows.append(np.concatenate([img[y0:y1, x0:x1], ov[y0:y1, x0:x1]], 1))
# 前髪 base と束が重なる帯
ab = chunks['base'][..., 3]; ac = chunks['L'][..., 3] + chunks['C'][..., 3] + chunks['R'][..., 3]
band = (ab > 0.05) & (ac > 0.05)
bimg = np.zeros((y1 - y0, x1 - x0, 3), np.uint8); bb = band[y0:y1, x0:x1]
bimg[..., 0] = (ab[y0:y1, x0:x1] * 255).astype(np.uint8); bimg[..., 2] = (np.clip(ac, 0, 1)[y0:y1, x0:x1] * 255).astype(np.uint8)
rows.append(np.concatenate([bimg, np.zeros_like(bimg)], 1))
Image.fromarray(np.concatenate(rows, 0)).save(_a[2] + '/diag.png')
ys = np.where(band.any(1))[0]
print('重なり帯 y', ys.min(), '-', ys.max(), ' 画素', int(band.sum()))
print('差が出た画素の一番上の層 (9=前髪base 6/7/8=束L/C/R 3=顔 0=後ろ髪)')
for n, s in stat.items(): print(n, s)
