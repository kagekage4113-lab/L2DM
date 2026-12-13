# 口の絵をそろえる: Geminiの開いた口(緑抜き)+カーブで描く閉じた口。全部を同じ大きさの画像にし、差し替えても位置がずれないようにする。
import numpy as np, cv2, json, sys, importlib.util
from PIL import Image
spec = importlib.util.spec_from_file_location('k', 'key_unmix.py'); k = importlib.util.module_from_spec(spec); spec.loader.exec_module(k)
W, H = 1369, 1149
U = '/mnt/user-data/uploads/'
L = json.load(open('/tmp/mouth_line.json'))
def layer(p): return k.key_unmix(np.array(Image.open(U + p + '-image.webp').convert('RGB')), W, H, start=8, width=110, solid_th=0.97, strong_despill=True).astype(np.float32) / 255
def bbox(x): ys, xs = np.nonzero(x[..., 3] > .1); return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
def place(x, s, top=None):
    """中心(横)を保ったまま s 倍。top を指定したら、上端をその高さに"""
    x0, y0, x1, y1 = bbox(x); cx = (x0 + x1) / 2; cy = (y0 + y1) / 2
    M = np.float32([[s, 0, cx - s * cx], [0, s, cy - s * cy]])
    o = cv2.warpAffine(x, M, (W, H), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    if top is not None:
        _, ny0, _, _ = bbox(o); o = np.roll(o, int(round(top - ny0)), axis=0)
    return o
def stretch_y(x, s):
    x0, y0, x1, y1 = bbox(x); M = np.float32([[1, 0, 0], [0, s, y0 - s * y0]])
    return cv2.warpAffine(x, M, (W, H), flags=cv2.INTER_CUBIC)
def curve_mouth(corner=0.0, sag_add=0.0):
    """閉じた口の線。corner: 口角の上げ(px、プラス=上がる) / sag_add: 中央の下がりを足す(px)"""
    SS = 4; img = np.zeros((H * 0 + 80 * SS, 140 * SS), np.float32); ox, oy = L['x0'] - 45, int(L['ym']) - 40
    xs = np.linspace(L['x0'], L['x1'], 200); xm = (L['x0'] + L['x1']) / 2
    yl, yr, ym = L['yl'] - corner, L['yr'] - corner, L['ym'] + sag_add
    # 3点を通る放物線
    A = np.polyfit([L['x0'], xm, L['x1']], [yl, ym, yr], 2); ys = np.polyval(A, xs)
    t = np.linspace(0, 1, len(xs)); th = L['thick'] * (0.45 + 0.55 * np.sin(np.pi * t) ** 0.6)   # 端ほど細く
    for i in range(len(xs) - 1):
        p0 = (int((xs[i] - ox) * SS), int((ys[i] - oy) * SS)); p1 = (int((xs[i + 1] - ox) * SS), int((ys[i + 1] - oy) * SS))
        cv2.line(img, p0, p1, 1.0, max(1, int(round(th[i] * SS))), cv2.LINE_AA)
    a = cv2.resize(img, (140, 80), interpolation=cv2.INTER_AREA)
    o = np.zeros((H, W, 4), np.float32); o[oy:oy + 80, ox:ox + 140, 3] = np.clip(a, 0, 1)
    o[..., :3] = np.array(L['color'], np.float32) / 255
    return o
M = {}
M['mouth_closed'] = curve_mouth()
M['mouth_smile'] = curve_mouth(corner=3)          # 口角を上げた閉じ口(喜び)
M['mouth_flat'] = curve_mouth(corner=-4)          # ほぼ平ら
M['mouth_frown'] = curve_mouth(corner=-9, sag_add=-2)   # への字
# 開いた口の大きさは、オペねこ(ML2D)の口に合わせる(画面上の幅×高さ。比率は Gemini の絵のまま、幅と高さの両方に近い倍率)
MOUTH_SCALE = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0   # 開いた口の大きさの倍率(1=オペねこと同じ)。UIで選べるようにする予定
OPENEKO = {'mouth_a': (40, 28), 'mouth_i': (46, 13), 'mouth_u': (19, 19), 'mouth_o': (31, 30), 'mouth_joy': (46, 30)}
TOP = {'mouth_a': 412, 'mouth_i': 413, 'mouth_u': 413, 'mouth_o': 410, 'mouth_joy': 412}   # 上端(閉じた口の線のすぐ上)
def fit(x, name):
    x0, y0, x1, y1 = bbox(x); tw, th = OPENEKO[name]
    s = float(np.sqrt((tw / (x1 - x0)) * (th / (y1 - y0)))) * MOUTH_SCALE
    return place(x, s, top=TOP[name])
for name, p in [('mouth_o', '9ad4d56f'), ('mouth_u', '9c27fcc5'), ('mouth_i', '4e47d61c'), ('mouth_a', '3ddf0d4d'), ('mouth_joy', '5655e186')]:
    M[name] = fit(layer(p), name)
M['mouth_e'] = stretch_y(M['mouth_i'], 1.7)     # 「え」は「い」を縦に伸ばす(混ぜると線が二重になる)
# 共通の画像の大きさ(全部の形が入る箱)
boxes = np.array([bbox(v) for v in M.values()]); X0, Y0 = boxes[:, 0].min() - 6, boxes[:, 1].min() - 6; X1, Y1 = boxes[:, 2].max() + 6, boxes[:, 3].max() + 6
out = sys.argv[1]
import os; os.makedirs(out, exist_ok=True)
for n, v in M.items(): Image.fromarray((v[Y0:Y1, X0:X1] * 255).clip(0, 255).astype(np.uint8)).save(f'{out}/{n}.png')
json.dump(dict(x=int(X0), y=int(Y0), w=int(X1 - X0), h=int(Y1 - Y0)), open(f'{out}/mouth_canvas.json', 'w'))
for n, v in M.items(): b = bbox(v); print(n, '幅', b[2] - b[0], '高さ', b[3] - b[1], '上端', b[1])
print('共通の画像', X0, Y0, X1 - X0, Y1 - Y0)
