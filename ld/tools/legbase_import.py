"""緑背景の脚の原本(JPEG/PNG)から、脚の原型フォルダ ld/bases/leg/<id>/ を作る。

使い方:
  python tools/legbase_import.py <原本フォルダ> [--out ld/bases/leg] [--scale 0.5]
  原本フォルダの index.csv(ID,タイプ,…)があればタイプを読む。無ければ全部 other。

やること(どの原本にも同じ処理。原本ごとの手直しはしない):
  1. 緑を抜いて透過(縁の緑かぶりも取る)。いちばん大きい塊だけ残す。原本は変えない。
  2. 上端=腰、下端=足の裏で切り抜き、縮小して leg.png に保存(輪郭はこの画像から作る)。
  3. 腰の左右・膝・足首を画像から測って base.json に書く(膝は太ももから下で脚幅がいちばん細い所)。
  4. 左右が違う形(タイプが左右非対称・片膝曲げ・重心移動・斜め向き、または左右の幅の差が大きい)は、
     左右反転した候補も作る(id に _mirror、mirrorOf に元の id)。
  5. 緑残り・欠けの数を check.json に書く。
"""
import sys, os, json, csv, hashlib, argparse
import numpy as np, cv2
from PIL import Image

SHAPE = {'標準': 'standard', '細身': 'slim', '長身・脚長': 'long', '短身': 'short', '左右非対称': 'asymmetric',
         '閉脚・修正版': 'closed', '片膝曲げ': 'other', '重心移動': 'other', '幅広': 'wide', '斜め向き': 'other'}
POSE = {'斜め向き': 'oblique'}            # 体の向き。片膝曲げ・重心移動は正面向き(立ち方の違いは stance に書く)
STANCE = {'片膝曲げ': 'bent_knee', '重心移動': 'weight_shift', '閉脚・修正版': 'closed'}
ASYM = ('左右非対称', '片膝曲げ', '重心移動', '斜め向き')
G_LO, G_HI = .06, .22        # 緑の強さ(G-max(R,B)) がこの間で透明へ


def key_green(rgb):
    g = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])
    a = np.clip(1 - (g - G_LO) / (G_HI - G_LO), 0, 1)
    out = rgb.copy()
    spill = g > 0                                            # 縁の緑かぶり: G を R,B の大きい方まで下げる
    out[..., 1] = np.where(spill, np.maximum(rgb[..., 0], rgb[..., 2]), rgb[..., 1])
    m = (a > .5).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        big = 1 + int(np.argmax(st[1:, 4])); keep = lab == big
        keep = cv2.dilate(keep.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        a = np.where(keep, a, 0)
    return out, a.astype(np.float32), g


def segments(row_mask):
    xs = np.flatnonzero(row_mask)
    if not len(xs): return []
    return [(int(s[0]), int(s[-1])) for s in np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1)]


def measure(a):
    """腰(上端)・股・左右の膝と足首・足の裏。値は切り抜き前の画素座標。"""
    m = a > .5; rows = np.flatnonzero(m.any(1)); y0, y1 = int(rows.min()), int(rows.max())
    cols = np.flatnonzero(m.any(0)); x0, x1 = int(cols.min()), int(cols.max())
    crotch = None; legs = {0: {}, 1: {}}
    for y in range(y0, y1 + 1):
        sg = [s for s in segments(m[y]) if s[1] - s[0] > 3]
        if len(sg) >= 2:
            if crotch is None: crotch = y
            legs[0][y] = sg[0]; legs[1][y] = sg[-1]
    top = segments(m[y0 + 2])
    hipL = (top[0][0], y0) if top else (x0, y0); hipR = (top[-1][1], y0) if top else (x1, y0)
    out = dict(box=(x0, y0, x1, y1), crotch=crotch, hip=[hipL, hipR], knee=[None, None], ankle=[None, None], width=[None, None])
    if crotch is None: return out
    for k in (0, 1):
        e = legs[k]; ys = np.array(sorted(e)); w = np.array([e[y][1] - e[y][0] for y in ys], np.float32)
        if len(ys) < 20: continue
        L = ys[-1] - crotch
        # 膝: 股から脚の長さの 30〜65% で幅が最も細い行。足首: 70〜95% で最も細い行(足の甲より上)
        def narrow(f0, f1):
            sel = (ys >= crotch + f0 * L) & (ys <= crotch + f1 * L)
            if not sel.any(): return None
            i = np.flatnonzero(sel)[int(np.argmin(w[sel]))]; y = int(ys[i]); return ((e[y][0] + e[y][1]) / 2, y)
        out['knee'][k] = narrow(.30, .65); out['ankle'][k] = narrow(.70, .95)
        out['width'][k] = float(np.median(w[(ys >= crotch) & (ys <= crotch + .3 * L)]))
    return out


def norm(p, W, H):
    return None if p is None else [round(float(p[0]) / W, 4), round(float(p[1]) / H, 4)]


def write_base(dst, bid, shape, pose, rgba, meas, src_name, sha, mirror_of=None, typ=''):
    os.makedirs(dst, exist_ok=True)
    Image.fromarray((np.clip(rgba, 0, 1) * 255).round().astype(np.uint8), 'RGBA').save(os.path.join(dst, 'leg.png'), optimize=True)
    H, W = rgba.shape[:2]
    lm = dict(hipLeft=norm(meas['hip'][0], W, H), hipRight=norm(meas['hip'][1], W, H),
              kneeLeft=norm(meas['knee'][0], W, H), kneeRight=norm(meas['knee'][1], W, H),
              ankleLeft=norm(meas['ankle'][0], W, H), ankleRight=norm(meas['ankle'][1], W, H),
              crotch=None if meas['crotch'] is None else [.5, round(meas['crotch'] / H, 4)])
    meta = dict(schemaVersion=1, id=bid, kind='leg', shape=shape, pose=pose, stance=STANCE.get(typ.replace('・左右反転', ''), 'standing'), mirrorSafe=True, mask='leg.png', landmarks=lm,
                source=f'ユーザーが用意した脚の原本 {src_name}(SHA-256 {sha[:16]}…、{typ})を tools/legbase_import.py で緑抜き・切り抜き。'
                       '膝と足首は画像の脚幅から自動で測った点',
                mirrored=bool(mirror_of), **({'mirrorOf': mirror_of} if mirror_of else {}))
    json.dump(meta, open(os.path.join(dst, 'base.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bases', 'leg'))
    ap.add_argument('--scale', type=float, default=.5); ap.add_argument('--preview')
    A = ap.parse_args()
    types = {}
    idx = os.path.join(A.src, 'index.csv')
    if os.path.isfile(idx):
        for r in csv.DictReader(open(idx, encoding='utf-8-sig')): types[r['ID']] = r.get('タイプ', '')
    orig = os.path.join(A.src, 'original') if os.path.isdir(os.path.join(A.src, 'original')) else A.src
    checks = {}
    for f in sorted(os.listdir(orig)):
        name, ext = os.path.splitext(f)
        if ext.lower() not in ('.jpg', '.jpeg', '.png'): continue
        raw = open(os.path.join(orig, f), 'rb').read(); sha = hashlib.sha256(raw).hexdigest()
        rgb = np.asarray(Image.open(os.path.join(orig, f)).convert('RGB')).astype(np.float32) / 255
        col, a, g = key_green(rgb)
        meas = measure(a)
        x0, y0, x1, y1 = meas['box']; pad = 4
        cx0, cy0, cx1, cy1 = max(0, x0 - pad), y0, min(rgb.shape[1], x1 + pad + 1), y1 + 1
        rgba = np.dstack([col, a])[cy0:cy1, cx0:cx1]
        sm = lambda p: None if p is None else ((p[0] - cx0) * A.scale, (p[1] - cy0) * A.scale)
        h, w = rgba.shape[:2]; nh, nw = max(1, round(h * A.scale)), max(1, round(w * A.scale))
        prem = rgba.copy(); prem[..., :3] *= prem[..., 3:]
        prem = cv2.resize(prem, (nw, nh), interpolation=cv2.INTER_AREA)
        al = prem[..., 3:]; small = np.dstack([np.where(al > 1e-4, prem[..., :3] / np.maximum(al, 1e-4), 0), al])
        m2 = dict(meas, hip=[sm(p) for p in meas['hip']], knee=[sm(p) for p in meas['knee']], ankle=[sm(p) for p in meas['ankle']],
                  crotch=None if meas['crotch'] is None else (meas['crotch'] - cy0) * A.scale)
        typ = types.get(name, '')
        bid = f'leg_{name}_v1'
        write_base(os.path.join(A.out, bid), bid, SHAPE.get(typ, 'other'), POSE.get(typ, 'front'), small, m2, f, sha, typ=typ)
        # 点検: 残った緑(不透明なのに緑が強い)、脚の中の穴
        fg = a > .5
        green_left = int((fg & (g > .04)).sum())
        holes = int((cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)).astype(bool) & ~fg).sum())
        wl, wr = meas['width']
        asym = typ in ASYM or (wl and wr and abs(wl - wr) / max(wl, wr) > .12)
        checks[bid] = dict(原本=f, タイプ=typ, SHA256=sha, 緑かぶりを直した縁px=green_left, 細いすき間px=holes, 股=meas['crotch'] is not None,
                           膝=[k is not None for k in meas['knee']], 太もも幅=[wl, wr], 反転も作る=bool(asym), 大きさ=[nw, nh])
        if asym:
            mid = f'leg_{name}_mirror_v1'
            fl = small[:, ::-1].copy()
            fx = lambda p: None if p is None else (nw - 1 - p[0], p[1])
            m3 = dict(m2, hip=[fx(m2['hip'][1]), fx(m2['hip'][0])], knee=[fx(m2['knee'][1]), fx(m2['knee'][0])], ankle=[fx(m2['ankle'][1]), fx(m2['ankle'][0])])
            write_base(os.path.join(A.out, mid), mid, SHAPE.get(typ, 'other'), POSE.get(typ, 'front'), fl, m3, f, sha, mirror_of=bid, typ=typ + '・左右反転')
    json.dump(checks, open(os.path.join(A.out, '_取り込み点検.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for k, v in checks.items(): print(k, v['緑かぶりを直した縁px'], v['細いすき間px'], v['股'], v['膝'], [round(x or 0) for x in v['太もも幅']], v['反転も作る'], v['大きさ'])


if __name__ == '__main__':
    main()
