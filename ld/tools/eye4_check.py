# -*- coding: utf-8 -*-
"""目の見た目の測定(Duet_Eye4 用)。書き出したデータ(out/unity)から tools/eye4_sim.py で目を描き、元絵(R00)と比べる。
生成した輪郭は正解に使わない。正解は R00 の色から、生成とは別の決まりで取る(明るく色の薄い画素 = 白目、黒目の層の色に近い画素 = 黒目)。

    python tools/eye4_check.py <キャラのフォルダ> [--ref R00.png] [--json 出力.json]

左右の目ごとに出すもの(px と、目の幅に対する割合):
  見え方     … 見える / 一部隠れ / 測れない(R00 で見える白目の画素数と、髪の重なりの割合、理由)
  白目       … IoU、足りない画素・余分な画素(場所: 目頭側・目尻側・上・下)、目頭・目尻のずれ
  黒目       … 正面で白目に切られた割合、R00 と比べた中心のずれ・大きさの比
  まつ毛の輪 … まつ毛の層に残った黒目の輪郭(黒目の横・下の縁に沿うまつ毛の画素)
  視線       … 視線を端まで動かした時に、目の開いた所で何も描かれない画素(穴)
  まばたき   … 25/50/75/100% で、まつ毛より上に出た白目・黒目、全閉で残った白目・黒目、左右の開き具合の差
しきい値は目の幅・黒目の大きさに対する割合で、キャラごとには変えない(THRESH)。
"""
import os, sys, json, argparse
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import eye4_sim as S

THRESH = dict(
    white_lost=.15,        # 白目の足りない画素 / R00 の白目
    white_extra=.20,       # 白目の余分な画素 / R00 の白目
    corner=.08,            # 目頭・目尻のずれ / 目の幅
    iris_cut=.12,          # 正面で黒目が切られた割合
    iris_shift=.08,        # 黒目の中心のずれ / 黒目の幅
    iris_size=.12,         # 黒目の大きさの比が 1 からずれた量
    ring=.12,              # まつ毛の輪の画素 / 黒目の横と下の縁の長さ
    holes=3,               # 視線の穴(px)
    poke=3,                # まつ毛より上に出た白目・黒目(px)
    residue=3,             # 全閉で残った白目・黒目(px)
    lr_open=.08,           # 左右の開き具合(開いた高さ / 目の幅)の差
    min_white=12,          # R00 の白目がこれより少ないと測れない
    occluded=.25,          # 髪の重なりがこれ以上なら「一部隠れ」
)
LIDS = (.25, .5, .75, 1.)


def _crop(img, x, y, w, h):
    out = np.zeros((h, w) + img.shape[2:], img.dtype)
    Y0, X0 = max(0, y), max(0, x); Y1, X1 = min(img.shape[0], y + h), min(img.shape[1], x + w)
    if Y1 > Y0 and X1 > X0: out[Y0 - y:Y1 - y, X0 - x:X1 - x] = img[Y0:Y1, X0:X1]
    return out


def white_mask(rgb, cheek_rgb, roi):
    """明るく色の薄い画素(暖色寄りの白も、頬の色に合わせて入れる)。R00 と描いた絵で同じ決まり"""
    c = (np.clip(rgb, 0, 1) * 255).astype(np.int16)
    sk = (np.clip(cheek_rgb, 0, 1) * 255).astype(np.int16).reshape(-1, 3)
    sk = sk[sk.min(1) > 175]
    warmth = np.clip(.45 * np.median(sk[:, 0] - sk[:, 2]), 10, 22) if len(sk) > 8 else 15
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    m = (c.min(2) >= 172) & (np.ptp(c, axis=2) <= 34) & (b >= r - warmth) & roi
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    keep = np.zeros(n, bool); keep[1:] = st[1:, 4] >= 3
    return keep[lab]


def iris_mask(rgb, iris_layer, skin_rgb=None):
    """黒目の層の色(8色にまとめた色見本)に近く、肌の色より黒目の色に近い画素。黒目の層のまわりだけで探す"""
    a = iris_layer[..., 3] > .5
    if a.sum() < 10: return None
    lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    ilab = cv2.cvtColor(np.clip(iris_layer[..., :3], 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)[a]
    k = min(8, len(ilab))
    _, _, cen = cv2.kmeans(ilab.astype(np.float32), k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, .5), 2, cv2.KMEANS_PP_CENTERS)
    # 白っぽい色(ハイライト)は色見本から外す(白目と区別できないので)。ハイライトは穴埋めで黒目に入る
    cen = cen[~((cen[:, 0] > 80) & (np.hypot(cen[:, 1], cen[:, 2]) < 18))]
    if not len(cen): return None
    d = np.min(np.linalg.norm(lab[..., None, :] - cen[None, None], axis=3), axis=2)
    m = d < 16
    if skin_rgb is not None:
        sk = cv2.cvtColor(np.clip(skin_rgb.reshape(1, -1, 3), 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab).reshape(-1, 3)
        sk = np.median(sk, 0); m &= d < np.linalg.norm(lab - sk, axis=2)
    b = _box(a); pad = .25 * max(b[2] - b[0], b[3] - b[1])
    yy, xx = np.mgrid[:m.shape[0], :m.shape[1]]
    m &= (xx >= b[0] - pad) & (xx <= b[2] + pad) & (yy >= b[1] - pad) & (yy <= b[3] + pad)
    n, l, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n < 2: return None
    k = 1 + int(np.argmax(st[1:, 4]))
    from scipy import ndimage as ndi
    return ndi.binary_fill_holes(l == k)


def _box(m):
    ys, xs = np.nonzero(m)
    if not len(xs): return None
    return xs.min(), ys.min(), xs.max(), ys.max(), xs.mean(), ys.mean()


def hair_cover(pos, img, e):
    x, y, w, h = int(e['x']), int(e['y']), e['w'], e['h']
    acc = np.zeros((h, w), np.float32)
    for n, (px, py) in pos.items():
        if not n.startswith(('hair_front', 'hair_side')) or n.startswith('shadow'): continue
        im = img(n)
        if im is None: continue
        sub = _crop(im[..., 3], x - px, y - py, w, h)
        acc = 1 - (1 - acc) * (1 - sub)
    return acc


def measure_eye(face, pos, img, e, ref, nasal_sign, T=THRESH):
    x, y, w, h = int(e['x']), int(e['y']), e['w'], e['h']
    n = e['name']; ew = max(1, e['xb'] - e['xa'])
    R = _crop(ref, x, y, w, h)[..., :3]
    il = img('eye_iris_' + n); wl = img('eye_white_' + n); ll = img('eye_lash_' + n)
    res = dict(目=n, 目の幅px=int(ew))
    flags = []
    base = S.face_base(None, pos, img, e)
    front, vis = S.draw_eye(face, pos, img, e, 0., 0, base)
    hc = hair_cover(pos, img, e)
    cv0 = S.curve(e, 0.)
    Y = np.arange(h)[:, None]
    opening = (Y >= cv0[:, 0][None, :]) & (Y < cv0[:, 1][None, :])
    opening[:, :e['xa']] = False; opening[:, e['xb'] + 1:] = False
    cover = float((hc[opening] > .5).mean()) if opening.any() else 0.
    res['髪の重なり'] = round(cover, 3)
    # ---- 白目(正面) ----
    if il is None or il[..., 3].max() < .5:
        res['見え方'] = '測れない'; res['理由'] = '黒目の層がない'; return res, ['測れない']
    ib = _box(il[..., 3] > .5); icx, icy = ib[4], ib[5]; iw, ih = ib[2] - ib[0] + 1, ib[3] - ib[1] + 1
    yy, xx = np.ogrid[:h, :w]
    roi = (np.abs(yy - icy) <= .62 * ih) & (np.abs(xx - icx) <= .5 * w)
    cheek = _crop(ref, x, y + int(.8 * h), w, max(1, h - int(.8 * h)))[..., :3]
    # 黒目の所(黒目の層と、R00 で黒目に見える所の両方)は比べない。黒目そのもののずれは「黒目」で別に測る
    rm0 = iris_mask(R, il, cheek)
    # 黒目の輪郭線の太さ・黒目の層と元絵の黒目のわずかな大きさの違いを白目の誤りに数えないよう、縁の2画素も比べない
    excl = (il[..., 3] > .5) | (rm0 if rm0 is not None else False)
    excl = cv2.dilate(excl.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    a = white_mask(R, cheek, roi & ~excl)
    b = white_mask(front, cheek, roi & ~excl)
    if a.sum() < T['min_white']:
        res['見え方'] = '測れない'; res['理由'] = f'元絵で見える白目が {int(a.sum())}px しかない'
        res['見える白目px'] = int(a.sum())
    else:
        res['見え方'] = '一部隠れ' if cover >= T['occluded'] else '見える'
        res['見える白目px'] = int(a.sum())
        k = np.ones((3, 3), np.uint8)
        lost = a & (cv2.dilate(b.astype(np.uint8), k) == 0)
        extra = b & (cv2.dilate(a.astype(np.uint8), k) == 0)
        iou = float((a & b).sum() / max(1, (a | b).sum()))
        def where(m):
            ys, xs = np.nonzero(m); out = dict(目頭側=0, 目尻側=0, 上=0, 下=0)
            for px, py in zip(xs, ys):
                if abs(px - icx) > .5 * iw: out['目頭側' if np.sign(px - icx) == nasal_sign else '目尻側'] += 1
                elif py < icy: out['上'] += 1
                else: out['下'] += 1
            return {k_: v for k_, v in out.items() if v}
        res['白目'] = dict(IoU=round(iou, 3), 足りないpx=int(lost.sum()), 余分px=int(extra.sum()),
                         足りない割合=round(float(lost.sum() / a.sum()), 3), 余分な割合=round(float(extra.sum() / a.sum()), 3),
                         足りない場所=where(lost), 余分な場所=where(extra))
        if res['白目']['足りない割合'] >= T['white_lost']: flags.append('白目の欠け:' + '・'.join(res['白目']['足りない場所']))
        if res['白目']['余分な割合'] >= T['white_extra']: flags.append('白目のはみ出し:' + '・'.join(res['白目']['余分な場所']))
        # 目頭・目尻: 黒目の両側それぞれで、白目のいちばん外の端(R00 と描いた絵)。外へ出た向きを + にする
        cn = {}
        for nm_, sg in (('目頭', nasal_sign), ('目尻', -nasal_sign)):
            xa_ = np.nonzero((a & (np.sign(xx - icx) == sg)).any(0))[0]
            xb_ = np.nonzero((b & (np.sign(xx - icx) == sg)).any(0))[0]
            if len(xa_) < 2 or len(xb_) < 2:
                cn[nm_ + 'px'] = None; cn[nm_] = None; continue
            ea = xa_.max() if sg > 0 else xa_.min(); eb = xb_.max() if sg > 0 else xb_.min()
            d_ = float((eb - ea) * sg)
            cn[nm_ + 'px'] = round(d_, 1); cn[nm_] = round(d_ / ew, 3)
            if abs(d_) / ew >= T['corner']: flags.append(nm_ + 'のずれ')
        res['目頭目尻のずれ'] = cn
    # ---- 黒目 ----
    lay_a = il[..., 3] > .5
    vis_i = vis.get('iris', np.zeros((h, w))) > .5
    cut = 1 - vis_i.sum() / max(1, lay_a.sum())
    ir = dict(切られた割合=round(float(cut), 3))
    rm = iris_mask(R, il, cheek); fm = iris_mask(front, il, cheek)
    if rm is not None and fm is not None:
        rb, fb = _box(rm), _box(fm)
        rw, fw = rb[2] - rb[0] + 1, fb[2] - fb[0] + 1
        sh = float(np.hypot(fb[4] - rb[4], fb[5] - rb[5]))
        ir.update(中心のずれpx=round(sh, 1), 中心のずれ=round(sh / max(1, rw), 3), 大きさの比=round(fw / max(1, rw), 3))
        if sh / max(1, rw) >= T['iris_shift']: flags.append('黒目の位置')
        if abs(fw / max(1, rw) - 1) >= T['iris_size']: flags.append('黒目の大きさ')
    if cut >= T['iris_cut']: flags.append('黒目が白目に切られる')
    res['黒目'] = ir
    # ---- まつ毛の輪(黒目の横と下の縁に沿うまつ毛) ----
    if ll is not None:
        edge = cv2.dilate(lay_a.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~cv2.erode(lay_a.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        lower = edge & (Y > icy - .15 * ih)
        ring = (ll[..., 3] > .5) & lower
        per = max(1, int((lay_a & ~cv2.erode(lay_a.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & (Y > icy - .15 * ih)).sum()))
        res['まつ毛の輪'] = dict(画素=int(ring.sum()), 割合=round(float(ring.sum() / per), 3))
        if ring.sum() / per >= T['ring']: flags.append('まつ毛に黒目の輪')
    # ---- 視線: 端まで動かした時の穴 ----
    holes = {}
    for gz, nm in (('min', '画面左'), ('max', '画面右')):
        _, v = S.draw_eye(face, pos, img, e, 0., gz, base)
        cov = np.zeros((h, w), np.float32)
        for k_ in ('white', 'iris', 'lash', 'lower', 'crease'):
            if k_ in v: cov = 1 - (1 - cov) * (1 - v[k_])
        inner = cv2.erode(opening.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        holes[nm] = int((inner & (cov < .5)).sum())
    res['視線の穴px'] = holes
    if max(holes.values()) >= T['holes']: flags.append('視線で穴')
    # ---- まばたき ----
    bl = {}
    for lid in LIDS:
        _, v = S.draw_eye(face, pos, img, e, lid, 0, base)
        inside = np.maximum(v.get('white', 0), v.get('iris', 0)) if ('white' in v or 'iris' in v) else np.zeros((h, w))
        inside = inside > .3
        la = v.get('lash', np.zeros((h, w))) > .5
        poke = 0
        for c in range(w):
            ys_ = np.nonzero(la[:, c])[0]
            if len(ys_): poke += int(inside[:ys_.min(), c].sum())
        ys_ = np.nonzero(inside.any(1))[0]
        hgt = 0 if not len(ys_) else int(np.median([np.ptp(np.nonzero(inside[:, c])[0]) + 1 for c in range(w) if inside[:, c].any()]))
        bl[f'{int(lid*100)}%'] = dict(まつ毛より上px=poke, 見える白目黒目px=int(inside.sum()), 開いた高さ=round(hgt / ew, 3))
    res['まばたき'] = bl
    if max(d['まつ毛より上px'] for d in bl.values()) >= T['poke']: flags.append('まばたきで白目・黒目がまつ毛より上に出る')
    if bl['100%']['見える白目黒目px'] >= T['residue']: flags.append('全閉で白目・黒目が残る')
    areas = [bl[f'{int(l*100)}%']['見える白目黒目px'] for l in LIDS]
    if any(areas[i + 1] > areas[i] + 2 for i in range(len(areas) - 1)): flags.append('まばたきで開きが戻る')
    return res, flags


def check(cdir, ref_path=None, T=THRESH):
    face, lay, pos, img = S.load(cdir)
    ref_path = ref_path or os.path.join(cdir, 'gemini', 'R00.png')
    ref = np.asarray(Image.open(ref_path).convert('RGBA')).astype(np.float32) / 255
    eyes = face['eyes']
    mid = np.mean([e['x'] + e['irisX'] for e in eyes]) if len(eyes) == 2 else None
    out = dict(eyes=[], 判定=[])
    for e in eyes:
        cx = e['x'] + e['irisX']
        nasal = (1 if mid > cx else -1) if mid is not None else (1 if e['name'] == 'L' else -1)
        r, f = measure_eye(face, pos, img, e, ref, nasal, T)
        r['判定'] = f or ['基準内']
        out['eyes'].append(r)
    if len(eyes) == 2:
        A, B = out['eyes']
        if 'まばたき' in A and 'まばたき' in B:
            d = max(abs(A['まばたき'][k]['開いた高さ'] - B['まばたき'][k]['開いた高さ']) for k in A['まばたき'] if k != '100%')
            out['左右の開き具合の差'] = round(d, 3)
            if d >= T['lr_open']: out['判定'].append('左右で閉じ方が違う')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cdir'); ap.add_argument('--ref'); ap.add_argument('--json')
    a = ap.parse_args()
    r = check(a.cdir, a.ref)
    s = json.dumps(r, ensure_ascii=False, indent=1)
    if a.json: open(a.json, 'w', encoding='utf-8').write(s)
    print(s)
