# -*- coding: utf-8 -*-
"""手で直した補正(corrections.json)を、組み立てのたびに層へかけ直す。

素材(gemini/)とは別のファイルに置くので、素材を差し替えても、組み立て直しても補正は残る。
補正は層の名前で持つ(hair_side_L・eye_white_L・neck など)。今回の出力に無い名前は、消さずに残して知らせる。

corrections.json の形:
{
 "layers": {
  "<層の名前>": {"dx": 0, "dy": 0, "sx": 1.0, "sy": 1.0, "rot": 0, "flip": false, "hide": false, "order": null, "swap_with": null, "note": ""}
 }
}
  dx, dy   … 移動(px。R00 の座標)
  sx, sy   … 横・縦の倍率(層の外形の中心まわり)。白目の範囲・まつ毛の長さ・黒目の大きさ・首の幅 などはこれで直す
  rot      … 回転(度。外形の中心まわり)
  flip     … 左右反転(外形の中心で)
  hide     … 使わない(層を外す)
  order    … 描く順(大きいほど手前。null なら自動のまま)
  swap_with… この層と画像を入れ替える(横髪の左右の取り違えなど)
"""
import os, json
import numpy as np, cv2

DEFAULT = dict(dx=0, dy=0, sx=1.0, sy=1.0, rot=0, flip=False, hide=False, order=None, swap_with=None)


def path(cdir):
    return os.path.join(cdir, 'corrections.json')


def load(cdir):
    p = path(cdir)
    if not os.path.exists(p): return dict(layers={})
    d = json.load(open(p, encoding='utf-8'))
    d.setdefault('layers', {})
    return d


def save(cdir, data):
    clean = {}
    for n, c in (data.get('layers') or {}).items():
        c = {k: c[k] for k in DEFAULT if k in c}
        if any(c.get(k, DEFAULT[k]) != DEFAULT[k] for k in DEFAULT): clean[n] = c
    out = dict(layers=clean, note='手で直した補正。組み立てのたびにかけ直す。素材を差し替えても残る。')
    json.dump(out, open(path(cdir), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return out


def transform(x, c):
    """x: RGBA(全キャンバス)。c: 補正"""
    a = x[..., 3]
    ys, xs = np.nonzero(a > .02)
    if not len(xs): return x
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    sx, sy = float(c.get('sx', 1)), float(c.get('sy', 1))
    if c.get('flip'): sx = -sx
    th = np.deg2rad(float(c.get('rot', 0)))
    R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]) @ np.diag([sx, sy])
    t = np.array([cx, cy]) - R @ np.array([cx, cy]) + np.array([float(c.get('dx', 0)), float(c.get('dy', 0))])
    M = np.hstack([R, t[:, None]]).astype(np.float32)
    if np.allclose(M, [[1, 0, 0], [0, 1, 0]]): return x
    H, W = a.shape
    return cv2.warpAffine(x, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0).clip(0, 1)


def keep_before(cdir, parts, order, d):
    """補正をかける前の層と描く順を out/補正前 に残す(補正画面はこれに補正を重ねて見せる。二重にかけないため)"""
    import shutil
    from PIL import Image
    od = os.path.join(cdir, 'out', '補正前')
    shutil.rmtree(od, ignore_errors=True); os.makedirs(od, exist_ok=True)
    json.dump({n: float(v) for n, v in order.items()}, open(os.path.join(od, 'order.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    touched = set(d) | {c['swap_with'] for c in d.values() if c.get('swap_with')}
    for n in touched:
        if n in parts:
            Image.fromarray((np.nan_to_num(parts[n]).clip(0, 1) * 255).astype(np.uint8)).save(os.path.join(od, n + '.png'))


def apply(cdir, parts, order, log, problems):
    d = load(cdir).get('layers', {})
    keep_before(cdir, parts, order, d)
    if not d: return
    done, missing = [], []
    for n, c in d.items():
        if n not in parts: missing.append(n); continue
        if c.get('swap_with') and c['swap_with'] in parts and n < c['swap_with']:   # 入れ替えは1回だけ
            parts[n], parts[c['swap_with']] = parts[c['swap_with']], parts[n]
    for n, c in d.items():
        if n not in parts: continue
        if c.get('hide'):
            del parts[n]; order.pop(n, None); done.append(n + '(外した)'); continue
        parts[n] = transform(parts[n], c)
        if c.get('order') is not None: order[n] = float(c['order'])
        done.append(n)
    log['手の補正'] = dict(かけた層=done, 今回の出力に無い層=missing)
    if missing: problems.append('手の補正: 今回の出力に無い層があります(補正は残しています): ' + '、'.join(missing))
