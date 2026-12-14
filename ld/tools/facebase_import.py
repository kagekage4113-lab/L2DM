"""顔の原本(緑背景の JPEG)を、顔の原型(ld/bases/face/<id>/)に取り込む。

使い方(ld/ から):
  python3 tools/facebase_import.py ../LD_claude/BaseMatch_Duet/FaceBase [--out bases/face] [--sheet 点検.png]

原本は読むだけで変えない。原型ごとに作る物:
  face.png  … 緑を抜いた透過の顔(耳つき)。顔の高さ(頭の上〜あご先)を FACE_H px にそろえる
  neck.png  … 原本に首が無いので、今の原型(face_openeko_front_v1)の首を、顔の幅に合わせて縮めて置いた借り物
  base.json … 目は原本に無いので推定。あご先・鼻は原本から実測。どちらかは landmarkSource に書く
右向き(index.csv の仮分類が「右向き」)は、左右反転した左向きも作る(<id>_mirror)。

目の推定(どの原本も同じ式。キャラ・原本ごとの値は無い):
  今の原型(オペねこの顔)で、頭の上〜あご先に対する目の高さの割合と、
  目の高さより上の行(耳より上)での「鼻から顔の端まで」に対する「鼻から目まで」の割合を測り、それを原本に当てる。
  顔の向きで鼻が片寄っても、左右を別に測るので目も片寄る。

点検(_取り込み点検.json):SHA-256、緑の残り、取り除いた小さなかたまり、埋めた穴、耳のふくらみ(左右)、
あご先の線の途切れ、原本の端に触れていないか。
"""
import argparse, csv, hashlib, json, os, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); LD = os.path.dirname(HERE)

FACE_H = 464          # 顔の高さ(頭の上〜あご先)。今の原型(232px)の2倍。大きさは組み立てで合わせ直すので、細かさのためだけ
REF_ID = 'face_openeko_front_v1'
SHAPE = {'正面A': 'standard', '正面B': 'standard', '丸顎': 'round', '面長': 'long', '五角形': 'pentagon',
         '横広・短顎': 'wide', '下膨れ': 'other', '角顎': 'other'}
WIDTH_ROW = .33       # 顔の幅を測る行(頭の上からの割合)。耳より上


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def key_green(rgb):
    """緑背景を抜く。返り値: RGBA 0〜1 と点検の数。"""
    x = rgb.astype(np.float32) / 255
    h, w = x.shape[:2]
    corners = np.concatenate([x[:40, :40].reshape(-1, 3), x[:40, -40:].reshape(-1, 3), x[-40:, :40].reshape(-1, 3), x[-40:, -40:].reshape(-1, 3)])
    bg = np.median(corners, 0)
    d = x[..., 1] - np.maximum(x[..., 0], x[..., 2])            # 緑らしさ
    dbg = bg[1] - max(bg[0], bg[2])
    core = d[h // 3:2 * h // 3, w // 3:2 * w // 3]
    dsk = float(np.median(core))                                # 顔の真ん中の肌
    a = np.clip((dbg - d) / (dbg - dsk), 0, 1)
    a[a < .04] = 0; a[a > .96] = 1
    # かたまり: いちばん大きいものの 0.5% より小さいかたまり(JPEG のノイズ)は消す
    m = (a > .5).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    big = st[1:, cv2.CC_STAT_AREA].max() if n > 1 else 0
    drop = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] < .005 * big]
    for i in drop: a[lab == i] = 0
    keep = np.isin(lab, [i for i in range(1, n) if i not in drop])
    # 半透明の縁も、残したかたまりの近くだけ
    near = cv2.dilate(keep.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    a[~near] = 0
    # 中の穴(肌の中で緑に近い色と間違えた所)を埋める
    from scipy import ndimage as ndi
    filled = ndi.binary_fill_holes(a > .5)
    holes = int((filled & ~(a > .5)).sum()); a[filled & (a <= .5)] = 1
    # 色: 緑と混ざった縁から緑を外す(前の色 = (色 - (1-a)*背景) / a)、さらに緑のにじみを抑える
    c = np.where(a[..., None] > .05, (x - (1 - a[..., None]) * bg) / np.maximum(a[..., None], 1e-3), 0)
    c = np.clip(c, 0, 1)
    spill = int(((a > .5) & (c[..., 1] > np.maximum(c[..., 0], c[..., 2]) + .1)).sum())
    c[..., 1] = np.minimum(c[..., 1], np.maximum(c[..., 0], c[..., 2]))
    rgba = np.dstack([c, a]).astype(np.float32)
    return rgba, dict(背景の色=[round(float(v) * 255) for v in bg], 消した小さなかたまり=len(drop), 埋めた穴px=holes, 緑のにじみpx=spill)


def resize_rgba(a, s):
    h, w = a.shape[:2]; nw, nh = max(1, round(w * s)), max(1, round(h * s))
    pm = a.copy(); pm[..., :3] *= pm[..., 3:]
    r = cv2.resize(pm, (nw, nh), interpolation=cv2.INTER_AREA)
    r[..., :3] = np.where(r[..., 3:] > 1e-3, r[..., :3] / np.maximum(r[..., 3:], 1e-3), 0)
    return np.clip(r, 0, 1)


def nose_point(rgba, top, chin):
    """鼻: 顔の中ほどの、肌よりはっきり暗い小さな印。見つからなければ None。"""
    a = rgba[..., 3] > .9
    lum = rgba[..., :3] @ np.array([.299, .587, .114], np.float32)
    h = chin - top
    y0, y1 = int(top + .5 * h), int(top + .85 * h)
    xs = np.nonzero(a[int(top + .3 * h)])[0]
    if xs.size == 0: return None
    x0, x1 = int(xs.min() + .25 * (xs.max() - xs.min())), int(xs.max() - .25 * (xs.max() - xs.min()))
    sub = lum[y0:y1, x0:x1]; ok = a[y0:y1, x0:x1]
    inner = cv2.erode(ok.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    if not inner.any(): return None
    sk = np.median(sub[inner])
    m = inner & (sub < sk - .2)
    if m.sum() < 3: return None
    n, lab, st, cen = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    return [float(cen[i][0] + x0), float(cen[i][1] + y0)]


def extents(alpha, y):
    xs = np.nonzero(alpha[int(round(y))] > .5)[0]
    return (float(xs.min()), float(xs.max())) if xs.size else None


def measure(rgba):
    """頭の上・あご先・鼻・目の高さの行の顔の端。"""
    al = rgba[..., 3]
    rows = np.nonzero((al > .5).any(1))[0]; top, chin = float(rows.min()), float(rows.max())
    bx = np.nonzero(al[int(chin) - 2:int(chin) + 1] > .5)[1]; chin_x = float(bx.mean())
    nose = nose_point(rgba, top, chin)
    wl, wr = extents(al, top + WIDTH_ROW * (chin - top))
    return dict(top=top, chin=chin, chin_x=chin_x, nose=nose, wl=wl, wr=wr)


def calibrate(ref_dir):
    """今の原型から、目の位置の割合を測る(推定に使う)。"""
    meta = json.load(open(os.path.join(ref_dir, 'base.json'), encoding='utf-8'))
    fo = np.asarray(Image.open(os.path.join(ref_dir, meta['image'])).convert('RGBA')).astype(np.float32) / 255
    h, w = fo.shape[:2]; m = measure(fo)
    eL = np.array(meta['landmarks']['eyeScreenLeft']) * [w, h]; eR = np.array(meta['landmarks']['eyeScreenRight']) * [w, h]
    nx = m['nose'][0] if m['nose'] else (m['wl'] + m['wr']) / 2
    return dict(eye_y=float(((eL[1] + eR[1]) / 2 - m['top']) / (m['chin'] - m['top'])),
                kL=float((nx - eL[0]) / (nx - m['wl'])), kR=float((eR[0] - nx) / (m['wr'] - nx)),
                neck_w=float(m['wr'] - m['wl']), chin=m['chin'], chin_x=m['chin_x'], top=m['top'],
                nose=m['nose'], wl=m['wl'], wr=m['wr'])


def ear_bumps(alpha, m):
    """耳のふくらみ: 顔の高さ 40〜80% の行で、左右の端が、その上下より外へ出ている px(左, 右)。"""
    h = m['chin'] - m['top']; out = []
    for side in (0, 1):
        vals = []
        for y in range(int(m['top'] + .2 * h), int(m['top'] + .9 * h)):
            e = extents(alpha, y)
            if e: vals.append(-e[0] if side == 0 else e[1])
        v = np.array(vals); n = len(v)
        a_, b_ = int(.2 / .7 * n), int(.6 / .7 * n)            # 40〜80% の範囲
        bump = v[a_:b_].max() - max(v[:a_].max() if a_ else -1e9, np.median(v[:a_]) if a_ else -1e9) if n else 0
        out.append(round(float(bump), 1))
    return out


def chin_line_gap(rgba, m):
    """あご先の付近(顔の幅の中央 40%)で、外形の縁に暗い線が無い列の数(線の途切れ)。"""
    al = rgba[..., 3]; lum = rgba[..., :3] @ np.array([.299, .587, .114], np.float32)
    cx = m['chin_x']; half = .2 * (m['wr'] - m['wl']); gap = 0; tot = 0
    for x in range(int(cx - half), int(cx + half) + 1):
        ys = np.nonzero(al[:, x] > .5)[0]
        if ys.size == 0: gap += 1; continue
        y = ys.max(); tot += 1
        if lum[max(0, y - 6):y + 1, x].min() > .55: gap += 1
    return gap, tot


def make(rgb, row, cal, ref_dir, ref_meta):
    rgba, chk = key_green(rgb)
    H0, W0 = rgba.shape[:2]
    m0 = measure(rgba)
    s = FACE_H / (m0['chin'] - m0['top'])
    ys, xs = np.nonzero(rgba[..., 3] > .02)
    touch = bool(ys.min() < 3 or xs.min() < 3 or ys.max() > H0 - 4 or xs.max() > W0 - 4)
    pad = 24
    crop = rgba[max(0, ys.min() - 4):ys.max() + 5, max(0, xs.min() - 4):xs.max() + 5]
    fc = resize_rgba(crop, s)
    m = measure(fc)
    # 首(借り物)の大きさ: 今の原型の、首の幅と顔の幅の比のまま
    no = np.asarray(Image.open(os.path.join(ref_dir, ref_meta['neck'])).convert('RGBA')).astype(np.float32) / 255
    ny_, nx_ = np.nonzero(no[..., 3] > .02); nt, nl = ny_.min(), nx_.min()
    no = no[nt:ny_.max() + 1, nl:nx_.max() + 1]
    sn = (m['wr'] - m['wl']) / cal['neck_w']
    nk = resize_rgba(no, sn)
    nh, nw = nk.shape[:2]
    # 首の置き場所: 今の原型で、首の左上が あご先からどれだけ離れているか(倍率をかけて)。
    # 横は、あご先と 顔の幅の中央の間(右向きの顔はあご先が片寄るので、頭の中央に寄せる)。首の太さと横の位置は組み立てで元絵に合わせ直す
    cx = (m['chin_x'] + (m['wl'] + m['wr']) / 2) / 2
    ox = cx + (nl - cal['chin_x']) * sn
    oy = m['chin'] + (nt - cal['chin']) * sn
    x0, y0 = min(0, ox), min(0, oy); x1, y1 = max(fc.shape[1], ox + nw), max(fc.shape[0], oy + nh)
    W, Hh = int(x1 - x0) + 2 * pad, int(y1 - y0) + 2 * pad
    face = np.zeros((Hh, W, 4), np.float32); neck = np.zeros((Hh, W, 4), np.float32)
    fx, fy = int(round(pad - x0)), int(round(pad - y0))
    face[fy:fy + fc.shape[0], fx:fx + fc.shape[1]] = fc
    nx0, ny0 = int(round(ox + pad - x0)), int(round(oy + pad - y0))
    neck[ny0:ny0 + nh, nx0:nx0 + nw] = nk
    m = measure(face)
    nose = m['nose']; nx_ = nose[0] if nose else (m['wl'] + m['wr']) / 2
    ey = m['top'] + cal['eye_y'] * (m['chin'] - m['top'])
    eL = [nx_ - cal['kL'] * (nx_ - m['wl']), ey]; eR = [nx_ + cal['kR'] * (m['wr'] - nx_), ey]
    ears = ear_bumps(face[..., 3], m); gap, tot = chin_line_gap(face, m)
    sk = face[..., :3][cv2.erode((face[..., 3] > .99).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0]
    skin = np.median(sk, 0)
    nsk = neck[..., :3][neck[..., 3] > .99]
    chk.update(原本の端に触れている=touch, 縮めた倍率=round(s, 4), 耳のふくらみpx=dict(左=ears[0], 右=ears[1]),
               あご先の線が無い列=f'{gap}/{tot}', 鼻を見つけた=nose is not None, 画像の大きさ=[W, Hh])
    lm = dict(eyeScreenLeft=[eL[0] / W, eL[1] / Hh], eyeScreenRight=[eR[0] / W, eR[1] / Hh],
              chin=[m['chin_x'] / W, m['chin'] / Hh], nose=[nose[0] / W, nose[1] / Hh] if nose else None,
              cheekFoldLeft=None, cheekFoldRight=None, neckJoint=None)
    return face, neck, lm, [float(v) for v in skin], [float(v) for v in np.median(nsk, 0)] if nsk.size else None, chk


def mirror(face, neck, lm):
    f = face[:, ::-1].copy(); n = neck[:, ::-1].copy()
    fl = lambda p: None if p is None else [1 - p[0], p[1]]
    lm2 = dict(lm)
    lm2['eyeScreenLeft'], lm2['eyeScreenRight'] = fl(lm['eyeScreenRight']), fl(lm['eyeScreenLeft'])
    for k in ('chin', 'nose'): lm2[k] = fl(lm[k])
    lm2['cheekFoldLeft'], lm2['cheekFoldRight'] = fl(lm['cheekFoldRight']), fl(lm['cheekFoldLeft'])
    return f, n, lm2


def save_png(a, p):
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA').save(p)


def tile(face, neck, lm, title, size=260):
    H, W = face.shape[:2]
    bg = np.ones((H, W, 3), np.float32) * .55
    chk = ((np.indices((H, W)).sum(0) // 16) % 2).astype(bool); bg[chk] = .7
    for a in (neck, face): bg = a[..., :3] * a[..., 3:] + bg * (1 - a[..., 3:])
    im = Image.fromarray((bg * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for k, col in (('eyeScreenLeft', (255, 140, 0)), ('eyeScreenRight', (255, 140, 0)), ('chin', (0, 90, 255)), ('nose', (0, 90, 255))):
        p = lm.get(k)
        if p: x, y = p[0] * W, p[1] * H; d.ellipse((x - 7, y - 7, x + 7, y + 7), outline=col, width=4)
    s = size / max(W, H); im = im.resize((int(W * s), int(H * s)), Image.LANCZOS)
    c = Image.new('RGB', (size, size + 28), (255, 255, 255)); c.paste(im, ((size - im.width) // 2, 28))
    from basematch_report import FONT
    ImageDraw.Draw(c).text((4, 2), title, fill=(0, 0, 0), font=FONT)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src', help='FaceBase のフォルダ(original/ と index.csv がある)')
    ap.add_argument('--out', default=os.path.join(LD, 'bases', 'face'))
    ap.add_argument('--sheet', help='点検の一覧画像の出力先')
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    ref_dir = os.path.join(a.out, REF_ID); ref_meta = json.load(open(os.path.join(ref_dir, 'base.json'), encoding='utf-8'))
    cal = calibrate(ref_dir)
    rows = list(csv.DictReader(open(os.path.join(a.src, 'index.csv'), encoding='utf-8-sig')))
    report = dict(目の推定に使った割合=dict(目の高さ=round(cal['eye_y'], 4), 左=round(cal['kL'], 4), 右=round(cal['kR'], 4), 出所=REF_ID), 原本={})
    tiles = []
    for r in rows:
        fid = r['ID']; p = os.path.join(a.src, 'original', fid + '.jpeg')
        h = sha(p); ok = h == r['SHA256']
        rgb = np.asarray(Image.open(p).convert('RGB'))
        face, neck, lm, skin, nskin, chk = make(rgb, r, cal, ref_dir, ref_meta)
        right = r['仮分類'].startswith('右向き')
        variants = [(f'face_{fid}_v1', face, neck, lm, 'right_shallow' if right else 'front', False)]
        if right: variants.append((f'face_{fid}_mirror_v1',) + mirror(face, neck, lm) + ('left_shallow', True))
        for bid, f_, n_, lm_, pose, mir in variants:
            d = os.path.join(a.out, bid); os.makedirs(d, exist_ok=True)
            save_png(f_, os.path.join(d, 'face.png')); save_png(n_, os.path.join(d, 'neck.png'))
            meta = dict(schemaVersion=1, id=bid, kind='face', shape=SHAPE.get(r['仮分類'], 'other'), pose=pose, mirrorSafe=False,
                        image='face.png', neck='neck.png', landmarks=lm_, skin=skin, neckSkin=nskin,
                        landmarkSource=dict(eyeScreenLeft='推定', eyeScreenRight='推定', chin='実測', nose='実測' if lm_.get('nose') else '無し'),
                        neckSource=f'借り物: {REF_ID} の首を、顔の幅に合わせて縮めて置いた(原本に首が無い)',
                        source=f"ユーザーの顔の原本 {fid}(LD_claude/BaseMatch_Duet/FaceBase/original/{fid}.jpeg、仮分類 {r['仮分類']}、SHA-256 {r['SHA256'][:12]}…)"
                               + ('を左右反転' if mir else '') + '。緑を抜いて透過、tools/facebase_import.py',
                        note='座標は画像の左上が (0,0)、右下が (1,1)。左右は画面の左右。目は原本に無いので推定(landmarkSource)。'
                             + ('右向きの角度は未計測。shallow は仮。' if right else ''))
            json.dump(meta, open(os.path.join(d, 'base.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            tiles.append(tile(f_, n_, lm_, bid.replace('face_', '').replace('_v1', '')))
        report['原本'][fid] = dict(SHA256が一致=ok, 仮分類=r['仮分類'], 作った原型=[v[0] for v in variants], **chk)
        print(fid, 'SHA一致' if ok else 'SHAが違う', chk, flush=True)
    json.dump(report, open(os.path.join(a.out, '_取り込み点検.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.sheet:
        n = 7; W_, H_ = tiles[0].size
        C = Image.new('RGB', (W_ * n, H_ * ((len(tiles) + n - 1) // n)), (255, 255, 255))
        for i, t in enumerate(tiles): C.paste(t, ((i % n) * W_, (i // n) * H_))
        C.save(a.sheet)


if __name__ == '__main__':
    main()
