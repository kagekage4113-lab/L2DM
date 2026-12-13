# 眉を数値で動かす試作(高さ・内側の上げ下げ・曲がり)。目のカーブと組み合わせて表情を作る
import numpy as np, cv2, sys, runpy, io, contextlib
from PIL import Image
F = '/mnt/user-data/outputs/face_openeko'
sys.argv = ['eye_curve.py', F]
with contextlib.redirect_stdout(io.StringIO()): g = runpy.run_path('eye_curve.py')
H, W = g['H'], g['W']; BR = g['BR']; MIDX = g['MIDX']
BROWS = []
for s in (0, 1):
    b = g['side'](BR, s)[..., 3] > .3; xs = np.where(b.any(0))[0]
    inner = xs.max() if s == 0 else xs.min(); outer = xs.min() if s == 0 else xs.max()   # 内側 = 顔の中心に近い端
    BROWS.append(dict(inner=inner, outer=outer))
def brow_dy(s, height, inner, arch):
    e = BROWS[s]; X = np.arange(W, dtype=np.float32)
    sx = np.clip((X - e['inner']) / (e['outer'] - e['inner']), 0, 1)           # 0=内側の端 1=外側の端
    return -(height + inner * (1 - sx) + arch * 4 * sx * (1 - sx))             # 上がプラス → 画像では -y
def brows(out, prm):
    mx = np.tile(np.arange(W, dtype=np.float32), (H, 1)); Yg = np.arange(H, dtype=np.float32)[:, None]
    for s in (0, 1):
        dy = brow_dy(s, *prm)
        lw = cv2.remap(g['side'](BR, s), mx, (Yg - dy[None, :]).astype(np.float32), cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        g['put'](out, lw)
    return out
# 眉を描かない版の render(目だけ)
def render_no_brow(bg, params, gaze=(0, 0)):
    keep = g['BR'].copy(); g['BR'][..., 3] = 0
    o = g['render'](bg, params, gaze); g['BR'][...] = keep; return o
# 表情: (目[t,smile,raise], 眉[高さ,内側,曲がり], 視線)
EXP = [('normal', (0, 0, 0), (0, 0, 0), (0, 0)), ('sad', (.2, 0, 0), (2, 7, -2), (0, 2)), ('angry', (.25, 0, .2), (-2, -8, 1), (0, 0)),
       ('joy', (1, 1, .3), (4, 0, 3), (0, 0)), ('surprise', (-0.0, 0, 0), (8, 1, 3), (0, -2)), ('jito', (.42, 0, .15), (-1, -2, -2), (5, 0))]
tiles = []
for name, eye, br, gz in EXP:
    o = render_no_brow(g['back'], [eye] * 2, gz)
    o = brows(o, br)
    o = g['stack'](g['front_names'], o[..., :3])
    t = cv2.resize((o[230:420, 520:860] * 255).clip(0, 255).astype(np.uint8), (510, 285), interpolation=cv2.INTER_CUBIC)
    cv2.putText(t, name, (8, 26), 0, .8, (255, 255, 255), 2); tiles.append(t)
Image.fromarray(np.concatenate([np.concatenate(tiles[:3], 1), np.concatenate(tiles[3:], 1)], 0)).save('/tmp/expr.png')
print(BROWS)
