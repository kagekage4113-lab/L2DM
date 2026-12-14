"""緑背景の衣装(インナー)の原本から、衣装の原型フォルダ ld/bases/innerwear/<id>_v1/ を作る。

使い方:
  python tools/innerwear_import.py <原本フォルダ> [--out ld/bases/innerwear] [--scale 0.5] [--check <点検画像の出力先>]

やること(どの原本にも同じ処理。衣装ごと・キャラごとの手直しはしない):
  1. 緑を抜いて透過(縁の緑かぶりも取る)。いちばん大きい塊だけでなく、その近くにある一定以上の大きさの塊
     (リボン・フリル・レースの切れ端)も残す。レースの穴は透明のまま。原本は変えない。
  2. 布の本体と飾りを分ける: 透明度の形を丸く削って(細い所が消える)から戻した形を本体、残りを飾りとする。
     飾りは「はみ出してよい部分」。本体の幅を腰幅に使う(飾りを含めた外枠は使わない)。
  3. 本体から点を測る: 腰の上端(中央)、腰の左右の端、股の下端、左右の裾。
     股の下で本体が左右に分かれて長く続くものは shorts(ドロワーズなど)、それ以外は brief。
  4. 切り抜き → 縮小して garment.png(色と透明)と body.png(本体の白黒)に保存。
     原本 → 切り抜き → 縮小の変換を base.json の transform に書く(原本の画素へ戻せる)。
  5. 緑残り・穴・飾りの量を _取り込み点検.json に書く。--check で白・黒・灰の背景に置いた点検画像を出す。
原本を足すだけで(フォルダに P05.jpeg などを置いて再実行)候補が増える。
"""
import sys, os, json, hashlib, argparse
import numpy as np, cv2
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from legbase_import import G_LO, G_HI, segments

KEEP_MIN = 30          # 残す塊の最小の大きさ(原本の画素)。これより小さい点はノイズ
KEEP_NEAR = .08        # いちばん大きい塊の外枠から、本体の幅のこの割合までの塊は残す(リボン・フリル)
OPEN_R = .035          # 本体を見分ける削り: 本体の幅のこの割合の半径の円(フリルや細い紐が消える太さ)
SHORTS_LEN = .25       # 股から下に、左右に分かれた本体が高さのこの割合以上続けば shorts
BAND = .35             # 腰の帯: 上端から股までのこの割合の行(腰幅と脚の外側を合わせる所)


def key_green(rgb):
    """緑抜き。legbase_import と同じ式だが、いちばん大きい塊だけにしない(飾りを消さない)。"""
    g = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])
    a = np.clip(1 - (g - G_LO) / (G_HI - G_LO), 0, 1)
    out = rgb.copy()
    spill = g > 0
    out[..., 1] = np.where(spill, np.maximum(rgb[..., 0], rgb[..., 2]), rgb[..., 1])
    m = (a > .5).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    dropped = []
    if n > 1:
        big = 1 + int(np.argmax(st[1:, 4]))
        bx, by, bw, bh = st[big, :4]; reach = KEEP_NEAR * bw
        keep_ids = []
        for i in range(1, n):
            x, y, w, h, area = st[i]
            dx = max(bx - (x + w), x - (bx + bw), 0); dy = max(by - (y + h), y - (by + bh), 0)
            if i == big or (area >= KEEP_MIN and max(dx, dy) <= reach): keep_ids.append(i)
            else: dropped.append(int(area))
        keep = np.isin(lab, keep_ids)
        keep = cv2.dilate(keep.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        a = np.where(keep, a, 0)
    return out, a.astype(np.float32), g, dict(塊の数=int(n - 1), 残した塊=int(n - 1 - len(dropped)), 捨てた小さな塊px=sorted(dropped)[-5:])


HOLE_MAX = .03         # 埋める穴の大きさ: 本体の高さのこの割合まで(レースの穴)。脚の間のすき間のような大きな囲まれた透明は埋めない


def fill_holes(m, small=True):
    """外とつながらない透明(レースの穴など)を埋めた形。本体の形を見る時だけ使う(絵の透明は変えない)。
    small: 小さな穴だけ埋める(裾同士がくっついて囲まれた脚の間のすき間は残す)。"""
    h, w = m.shape
    pad = np.zeros((h + 2, w + 2), np.uint8); pad[1:-1, 1:-1] = m.astype(np.uint8)
    ff = pad.copy(); mask = np.zeros((h + 4, w + 4), np.uint8)
    cv2.floodFill(ff, mask, (0, 0), 2)
    filled = ff[1:-1, 1:-1] != 2
    if not small: return filled
    holes = (filled & ~m).astype(np.uint8)
    rows = np.flatnonzero(m.any(1)); lim = HOLE_MAX * max(1, rows.max() - rows.min())
    n, lab, st, _ = cv2.connectedComponentsWithStats(holes)
    big = [i for i in range(1, n) if max(st[i, 2], st[i, 3]) > lim]
    return filled & ~np.isin(lab, big)


def split_body(a):
    """(本体, 飾り)。本体 = 穴を埋めた形を丸く削ってから戻し、いちばん大きい塊。"""
    m = fill_holes(a > .5)
    cols = np.flatnonzero(m.any(0)); W = float(cols.max() - cols.min() + 1)
    r = max(2, int(round(OPEN_R * W)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    op = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(op)
    if n > 1:
        big = 1 + int(np.argmax(st[1:, 4])); op = (lab == big).astype(np.uint8)
    body = cv2.dilate(op, np.ones((3, 3), np.uint8)).astype(bool) & m     # 削りの縁の 1px のずれを戻す
    deco = m & ~body
    deco = cv2.morphologyEx(deco.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(bool)
    return body, deco, r


def measure(body):
    """本体の点(原本の画素)。腰の上端・左右・股の下端・左右の裾と、型(brief/shorts)。"""
    rows = np.flatnonzero(body.any(1)); y0, y1 = int(rows.min()), int(rows.max())
    cols = np.flatnonzero(body.any(0)); x0, x1 = int(cols.min()), int(cols.max())
    cx = (x0 + x1) / 2
    H = float(y1 - y0)
    seg = {y: [s for s in segments(body[y]) if s[1] - s[0] >= 2] for y in range(y0, y1 + 1)}
    # 腰の上端: 中央の列で本体が始まる行(ローライズは中央が下がる)。左右の端: 上から 25% の帯で最も外の点
    cc = int(round(cx)); ccol = np.flatnonzero(body[:, max(0, cc - 2):cc + 3].any(1))
    top_c = int(ccol.min())
    # 中央の列を上端から下へたどり、最初に本体が切れる所までを股とする(下の裾のフリルが中央に来ても股にしない)
    run = ccol[:int(np.argmax(np.diff(ccol) > 1)) + 1] if (np.diff(ccol) > 1).any() else ccol
    band = range(y0, int(y0 + .25 * H) + 1)
    lx = min((seg[y][0][0], y) for y in band if seg[y]); rx = max((seg[y][-1][1], y) for y in band if seg[y])
    # 股: 中央の列の本体の下端。左右に分かれた行が股より下に続けば shorts
    split = [y for y in range(y0, y1 + 1) if len(seg[y]) >= 2 and seg[y][0][1] < cx < seg[y][-1][0]]
    crotch_c = int(run.max())
    long_split = [y for y in split if y > crotch_c - 2]
    typ = 'shorts' if len(long_split) >= SHORTS_LEN * H else 'brief'
    if typ == 'shorts':
        # 股: 左右に分かれ始める行。裾: 左右それぞれの塊のいちばん下の行の外と内の端
        ys = sorted(long_split); crotch = ys[0]
        # 裾の行: 左右とも、股より下の幅の中央値の半分以上の幅が残っている最後の行(フリルの先の点にしない)
        wl = np.array([seg[y][0][1] - seg[y][0][0] for y in ys], np.float32); wr = np.array([seg[y][-1][1] - seg[y][-1][0] for y in ys], np.float32)
        okr = (wl >= .5 * np.median(wl)) & (wr >= .5 * np.median(wr))
        bot = ys[int(np.flatnonzero(okr)[-1])] if okr.any() else ys[-1]
        hemL = [seg[bot][0][0], bot]; hemR = [seg[bot][-1][1], bot]
        hemLi = [seg[bot][0][1], bot]; hemRi = [seg[bot][-1][0], bot]
        hems = dict(hemLeftOuter=hemL, hemLeftInner=hemLi, hemRightInner=hemRi, hemRightOuter=hemR)
    else:
        crotch = crotch_c
        # 裾(脚の出口の外の角): 左の縁が最も外の x から本体の幅の 3% 以内にある、いちばん下の行
        tol = .03 * (x1 - x0)
        yl = max(y for y in range(y0, y1 + 1) if seg[y] and seg[y][0][0] <= lx[0] + tol)
        yr = max(y for y in range(y0, y1 + 1) if seg[y] and seg[y][-1][1] >= rx[0] - tol)
        hems = dict(hemLeftOuter=[seg[yl][0][0], yl], hemRightOuter=[seg[yr][-1][1], yr])
    return dict(box=(x0, y0, x1, y1), type=typ, waistCenter=[cx, top_c], waistLeft=[lx[0], lx[1]], waistRight=[rx[0], rx[1]],
                crotchBottom=[cx, crotch_c], crotch=[cx, crotch], **hems)


def resize_rgba(rgba, s):
    h, w = rgba.shape[:2]; nh, nw = max(1, round(h * s)), max(1, round(w * s))
    prem = rgba.copy(); prem[..., :3] *= prem[..., 3:]
    prem = cv2.resize(prem, (nw, nh), interpolation=cv2.INTER_AREA)
    al = prem[..., 3:]
    return np.dstack([np.where(al > 1e-4, prem[..., :3] / np.maximum(al, 1e-4), 0), al])


def import_one(path, out_root, scale=.5, gid=None):
    name = os.path.splitext(os.path.basename(path))[0]
    raw = open(path, 'rb').read(); sha = hashlib.sha256(raw).hexdigest()
    rgb = np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255
    col, a, g, klog = key_green(rgb)
    body, deco, r = split_body(a)
    meas = measure(body)
    fg = a > .5
    ys, xs = np.nonzero(fg); pad = 6
    cx0, cy0 = max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad)
    cx1, cy1 = min(rgb.shape[1], int(xs.max()) + pad + 1), min(rgb.shape[0], int(ys.max()) + pad + 1)
    rgba = np.dstack([col, a])[cy0:cy1, cx0:cx1]
    small = resize_rgba(rgba, scale)
    nh, nw = small.shape[:2]
    bsmall = cv2.resize(body[cy0:cy1, cx0:cx1].astype(np.float32), (nw, nh), interpolation=cv2.INTER_AREA) > .5
    gid = gid or f'iw_{name}_v1'
    dst = os.path.join(out_root, gid); os.makedirs(dst, exist_ok=True)
    Image.fromarray((np.clip(small, 0, 1) * 255).round().astype(np.uint8), 'RGBA').save(os.path.join(dst, 'garment.png'), optimize=True)
    Image.fromarray((bsmall * 255).astype(np.uint8), 'L').save(os.path.join(dst, 'body.png'), optimize=True)
    def nrm(p):   # 原本の画素 → garment.png の 0〜1
        return [round((p[0] - cx0) * scale / nw, 4), round((p[1] - cy0) * scale / nh, 4)]
    keys = [k for k in meas if k not in ('box', 'type')]
    lm = {k: nrm(meas[k]) for k in keys}
    meta = dict(schemaVersion=1, id=gid, kind='innerwear', shape=meas['type'], pose='front', mirrorSafe=True,
                image='garment.png', mask='body.png', landmarks=lm,
                transform=dict(原本=os.path.basename(path), 原本の大きさ=[rgb.shape[1], rgb.shape[0]], 切り抜き=[cx0, cy0, cx1, cy1], 縮小=scale,
                               式='garment.png の (u,v) → 原本の画素 (切り抜きx0 + u*幅/縮小, 切り抜きy0 + v*高さ/縮小)'),
                colorable=True, source=f'ユーザーが用意した衣装の原本 {os.path.basename(path)}(SHA-256 {sha[:16]}…)を tools/innerwear_import.py で緑抜き・切り抜き。'
                                       '点は本体(飾りを除いた形)から自動で測った')
    json.dump(meta, open(os.path.join(dst, 'base.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    hole_fill = fill_holes(fg)
    chk = dict(原本=os.path.basename(path), SHA256=sha, 型=meas['type'], 緑抜き=klog,
               緑かぶりを直した縁px=int((fg & (g > .04)).sum()), 内側の透明px=int((hole_fill & ~fg).sum()),
               本体px=int(body.sum()), 飾りpx=int(deco.sum()), 削りの半径px=r, 大きさ=[nw, nh],
               点_原本の画素={k: [round(float(v), 1) for v in meas[k]] for k in keys})
    return gid, meta, chk, dict(rgba=np.dstack([col, a]), body=body, deco=deco, meas=meas)


def check_image(rgba, body, deco, meas, path):
    """白・黒・灰の背景に置いた絵と、本体(青)・飾り(橙)・点を並べた点検画像。"""
    x0, y0, x1, y1 = meas['box']; m = 40
    ys, xs = np.nonzero(rgba[..., 3] > .02)
    X0, Y0 = max(0, min(x0, xs.min()) - m), max(0, min(y0, ys.min()) - m)
    X1, Y1 = min(rgba.shape[1], max(x1, xs.max()) + m), min(rgba.shape[0], max(y1, ys.max()) + m)
    c = rgba[Y0:Y1, X0:X1]; tiles = []
    for bg in ((1, 1, 1), (0, 0, 0), (.5, .5, .5)):
        tiles.append(c[..., :3] * c[..., 3:] + np.array(bg, np.float32) * (1 - c[..., 3:]))
    ov = tiles[2].copy()
    b = body[Y0:Y1, X0:X1]; d = deco[Y0:Y1, X0:X1]
    ov[b] = ov[b] * .5 + np.array([.2, .4, 1]) * .5; ov[d] = ov[d] * .3 + np.array([1, .55, .1]) * .7
    tiles.append(ov)
    img = (np.clip(np.concatenate(tiles, 1), 0, 1) * 255).astype(np.uint8).copy()
    w = X1 - X0
    for k, p in meas.items():
        if k in ('box', 'type'): continue
        q = (int(p[0] - X0 + 3 * w), int(p[1] - Y0))
        cv2.circle(img, q, 7, (255, 0, 0), 2)
    for i, t in enumerate(('白', '黒', '灰', '本体/飾り')):
        cv2.putText(img, ['white', 'black', 'gray', 'body/deco'][i], (i * w + 8, 28), cv2.FONT_HERSHEY_SIMPLEX, .9, (255, 0, 255), 2)
    Image.fromarray(img).save(path)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('src')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bases', 'innerwear'))
    ap.add_argument('--scale', type=float, default=.5); ap.add_argument('--check')
    A = ap.parse_args()
    orig = os.path.join(A.src, 'original') if os.path.isdir(os.path.join(A.src, 'original')) else A.src
    checks = {}
    for f in sorted(os.listdir(orig)):
        if os.path.splitext(f)[1].lower() not in ('.jpg', '.jpeg', '.png'): continue
        gid, meta, chk, full = import_one(os.path.join(orig, f), A.out, A.scale)
        checks[gid] = chk
        if A.check:
            os.makedirs(A.check, exist_ok=True)
            check_image(full['rgba'], full['body'], full['deco'], full['meas'], os.path.join(A.check, f'{gid}_緑抜きと本体.png'))
        print(gid, chk['型'], '本体', chk['本体px'], '飾り', chk['飾りpx'], '穴', chk['内側の透明px'], chk['緑抜き'])
    json.dump(checks, open(os.path.join(A.out, '_取り込み点検.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
