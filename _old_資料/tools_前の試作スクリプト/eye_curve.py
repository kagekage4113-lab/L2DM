# 目をカーブで閉じる試作: 上まぶたのカーブを下まぶたへ降ろし、その間だけ白目・黒目を見せる。上まつ毛は列ごとにずらす
import numpy as np, cv2, sys, io, contextlib, runpy
from PIL import Image
H, W = 1149, 1369
F = sys.argv[1] if len(sys.argv) > 1 else 'work/face_openeko'   # 合わせ済みの目の層があるフォルダ
ld = lambda p: np.array(Image.open(p).convert('RGBA')).astype(np.float32) / 255
WH, IR, LA, BR = ld(F + '/F1_白目.png'), ld(F + '/F2_黒目.png'), ld(F + '/F3_上まつ毛.png'), ld(F + '/F6_眉.png')
import os
LL = ld(F + '/F4_下まつ毛.png') if os.path.exists(F + '/F4_下まつ毛.png') else None
CR = ld(F + '/F5_二重の線.png') if os.path.exists(F + '/F5_二重の線.png') else None
MIDX = 684
def side(img, s): x = img.copy(); X = np.arange(W)[None, :]; x[..., 3] *= (X < MIDX) if s == 0 else (X >= MIDX); return x
def smooth(v, k=9): return np.convolve(np.pad(v, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')
EYE = []
for s in (0, 1):
    w, l = side(WH, s)[..., 3] > .5, side(LA, s)[..., 3] > .5
    xs = np.where(w.any(0))[0]; xa, xb = xs.min(), xs.max()
    lx = np.where(l.any(0))[0]
    up = np.array([np.where(l[:, x])[0].max() if l[:, x].any() else np.nan for x in range(W)])   # まつ毛の下の縁
    lo = np.array([np.where(w[:, x])[0].max() if w[:, x].any() else np.nan for x in range(W)])  # 白目の下の縁 = 下まぶた
    X = np.arange(W)
    rng = (X >= xa) & (X <= xb)
    # 目頭・目じりの外は端の値で延ばす
    for arr in (up, lo):
        ok = ~np.isnan(arr) & rng; arr[:] = np.interp(X, X[ok], arr[ok])
    up, lo = smooth(up), smooth(lo)
    lo = np.maximum(lo, up + 1)
    EYE.append(dict(xa=xa, xb=xb, up=up, lo=lo, lx=(lx.min(), lx.max())))
def curves(e, t, smile, raise_):
    X = np.arange(W).astype(np.float32); xa, xb = e['xa'], e['xb']
    lo = e['lo'] - raise_ * 0.35 * (e['lo'] - e['up'])          # 下まぶたを上げる
    # 閉じた線: ふつう=下まぶたに沿う(︶)。笑い目=目頭と目じりを結ぶ線を挟んで反転(︵)
    chord = lo[xa] + (lo[xb] - lo[xa]) * np.clip((X - xa) / (xb - xa), 0, 1)
    bend = lo - chord
    closed = chord + bend * (1 - 2 * smile) - smile * 0.15 * (e['lo'] - e['up'])
    u = e['up'] + t * (closed - e['up'])
    lo = lo + t * smile * (closed - lo)        # 笑い目: 下まぶたも閉じた線(︵)へ上がる
    return u, np.maximum(lo, u)
def put(out, lw, k=1.0):
    a = lw[..., 3] * k; out[..., :3] = lw[..., :3] * a[..., None] + out[..., :3] * (1 - a[..., None])
THIN = 0.45   # 閉じたときに、まつ毛をどれだけ細くするか(0=そのまま)
TRIM0, TRIM1 = 5.0, 11.0   # 閉じたとき、カーブより何px上から毛先を消し始め、何pxで消し切るか
def render(bg, params, gaze=(0, 0)):
    out = bg.copy()
    Y = np.arange(H)[:, None].astype(np.float32)
    for s, e in enumerate(EYE):
        t, sm, rs = params[s]
        u, lo = curves(e, t, sm, rs)
        m = np.clip(Y - u[None, :] + .5, 0, 1) * np.clip(lo[None, :] - Y + .5, 0, 1)   # 開きの形
        M = np.float32([[1, 0, gaze[0]], [0, 1, gaze[1]]])
        ir = cv2.warpAffine(side(IR, s), M, (W, H))
        for lay in (side(WH, s), ir):
            a = lay[..., 3] * m; out[..., :3] = lay[..., :3] * a[..., None] + out[..., :3] * (1 - a[..., None])
        mx = np.tile(np.arange(W, dtype=np.float32), (H, 1))
        Yg = np.arange(H, dtype=np.float32)[:, None]
        # 下まつ毛: 下まぶたの線についていく。笑い目のときは消える
        if LL is not None:
            dl = (lo - e['lo']).astype(np.float32)
            lw = cv2.remap(side(LL, s), mx, (Yg - dl[None, :]).astype(np.float32), cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
            put(out, lw, 1 - sm * t)
        # 二重の線: まぶたが下りるぶんの半分だけ下がり、閉じるにつれて消える
        if CR is not None:
            dc = (0.5 * (u - e['up'])).astype(np.float32)
            lw = cv2.remap(side(CR, s), mx, (Yg - dc[None, :]).astype(np.float32), cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
            put(out, lw, 1 - t)
        # 上まつ毛: カーブが降りた分だけ列ごとにずらし、閉じるほど縦に細くする(下の縁が中心)
        th = 1 - THIN * t
        my = e['up'][None, :] + (Yg - u[None, :]) / th
        lw = cv2.remap(side(LA, s), mx, my.astype(np.float32), cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        # 閉じるほど、カーブより上に大きくはみ出す毛先(目頭・目じりの跳ね)を消していく → 「√」の残りを消す
        above = u[None, :] - Yg
        lw[..., 3] *= 1 - t * np.clip((above - TRIM0) / (TRIM1 - TRIM0), 0, 1)
        put(out, lw)
    a = BR[..., 3]; out[..., :3] = BR[..., :3] * a[..., None] + out[..., :3] * (1 - a[..., None])
    return out
# 背景: ベース・後ろ髪・顔の土台まで(目より奥)と、横髪から上(目より手前)
sys.argv = ['x', '/mnt/user-data/uploads/L2DM/GPT_Local_Handover_20261210/ML2D_system/sample_openeko/Parts/bustup_reference.png', 'out_hair', 'out_acc', '/tmp/o']
with contextlib.redirect_stdout(io.StringIO()): g = runpy.run_path('order_test.py')
P = g['P']
def stack(names, base=None):
    c = np.zeros((H, W, 3), np.float32) if base is None else base.copy()
    for n in names:
        x = P[n]; al = x[..., 3]; c = x[..., :3] * al[..., None] + c * (1 - al[..., None])
    return c
back = np.dstack([stack(g['base']), np.ones((H, W))])
front_names = g['side'] + g['hs'] + g['fr'] + g['ears']
poses = [('open', [(0, 0, 0)] * 2, (0, 0)), ('half', [(.5, 0, 0)] * 2, (0, 0)), ('jito', [(.38, 0, 0)] * 2, (0, 0)),
         ('closed', [(1, 0, 0)] * 2, (0, 0)), ('smile', [(1, 1, .3)] * 2, (0, 0)), ('gentle', [(.15, 0, .5)] * 2, (0, 0)),
         ('wink', [(1, 1, .3), (0, 0, 0)], (0, 0)), ('look R', [(0, 0, 0)] * 2, (7, 0)), ('look up', [(.0, 0, 0)] * 2, (0, -5))]
tiles = []
for name, pr, gz in poses:
    o = render(back, pr, gz)
    o = stack(front_names, o[..., :3])
    t = (o[230:420, 520:860] * 255).clip(0, 255).astype(np.uint8)
    t = cv2.resize(t, (510, 285), interpolation=cv2.INTER_CUBIC); cv2.putText(t, name, (8, 26), 0, .8, (255, 255, 255), 2); tiles.append(t)
rows = [np.concatenate(tiles[i:i + 3], 1) for i in range(0, 9, 3)]
Image.fromarray(np.concatenate(rows, 0)).save('/tmp/eye_poses.png')
# まばたきのコマ(GIF)
fr = []
for t in list(np.linspace(0, 1, 6)) + list(np.linspace(1, 0, 8)) + [0] * 6:
    o = stack(front_names, render(back, [(t, 0, 0)] * 2)[..., :3]); fr.append(Image.fromarray(cv2.resize((o[230:420, 520:860] * 255).clip(0, 255).astype(np.uint8), (510, 285))))
fr[0].save('/tmp/blink.gif', save_all=True, append_images=fr[1:], duration=40, loop=0)
for i, e in enumerate(EYE): print('目', i, '幅', e['xa'], e['xb'], ' 開きの高さ(中央)', round(float(e['lo'][(e['xa'] + e['xb']) // 2] - e['up'][(e['xa'] + e['xb']) // 2]), 1))
