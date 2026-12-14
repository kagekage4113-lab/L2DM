"""元絵(R00)から、候補によらず固定する「観測」を作る。候補ごとに評価範囲を変えない。"""
import numpy as np, cv2

LUM = np.array([.299, .587, .114], np.float32)


def on_white(rgba):
    a = rgba[..., 3:]
    return (rgba[..., :3] * a + (1 - a)) @ LUM


def skin_mask(rgb, a):
    return (a > .9) & (rgb[..., 0] > .8) & (rgb[..., 1] > .65) & (rgb[..., 2] > .55) & (rgb[..., 0] - rgb[..., 2] < .35)


def jaw_profile(skin, seed, cols, y0, y1):
    """列ごとの、顔の肌(seed を含むひと続きの肌)の下の端の1つ下 = あごの線の上の端。
    首の肌とはあごの線で切れているので混ざらない。口・目は顔の肌の中の穴なので拾わない。"""
    n, lab = cv2.connectedComponents(skin.astype(np.uint8))
    sx, sy = int(round(seed[0])), int(round(seed[1]))
    win = lab[max(0, sy - 6):sy + 7, max(0, sx - 6):sx + 7]; win = win[win > 0]
    if not len(win): return {}
    face = lab == np.bincount(win).argmax()
    out = {}
    for x in cols:
        if x < 0 or x >= skin.shape[1]: continue
        c = np.flatnonzero(face[y0:y1, x])
        if len(c): out[x] = y0 + int(c.max()) + 1
    return out


def cand_skin(rgba):
    """候補の顔の層で「肌」とみなす所: 不透明で、線(暗い)でない所。"""
    return (rgba[..., 3] > .5) & (on_white(rgba) > .6)


def face_observation(ref_rgba, eyeL, eyeR, body_top=None):
    """顔: 目の中心2つと、元絵で見えているあごの線(列ごとの高さ)。見えない列は未観測。"""
    H, W = ref_rgba.shape[:2]
    rgb, a = ref_rgba[..., :3], ref_rgba[..., 3]
    sk = skin_mask(rgb, a)
    if body_top is not None: sk[int(body_top):] = False
    eyeL, eyeR = np.asarray(eyeL, float), np.asarray(eyeR, float)
    em = (eyeL + eyeR) / 2; d = float(np.hypot(*(eyeR - eyeL)))
    cols = range(int(em[0] - .95 * d), int(em[0] + .95 * d) + 1)
    y0 = int(em[1] + .35 * d); y1 = min(H, int(em[1] + 1.6 * d))
    seed = (em[0], em[1] + .45 * d)                       # 鼻の少し下(ほお・口のまわりの肌)
    prof = jaw_profile(sk, seed, cols, y0, y1)
    # 顔の肌の下の端のすぐ下が暗い線でない列(髪に隠れて切れている列)は未観測
    lum = on_white(ref_rgba)
    prof = {x: y for x, y in prof.items() if y + 2 < H and lum[y:y + 3, x].min() < .5}
    # 首(肌色)を拾わないよう、あごの線の候補は「上が肌・その線の下に別の色(首の影・襟)」でなくてもよいが、
    # 列どうしで大きく飛ぶ点(髪の毛先など)は外す: 中央値フィルタとの差が 0.12d を超える点
    if len(prof) >= 5:
        xs = np.array(sorted(prof)); ys = np.array([prof[x] for x in xs], np.float32)
        med = cv2.medianBlur(ys.reshape(1, -1), 5).ravel()
        keep = np.abs(ys - med) <= .12 * d
        prof = {int(x): int(y) for x, y, k in zip(xs, ys, keep) if k}
    return dict(eyeL=eyeL.tolist(), eyeR=eyeR.tolist(), eye_mid=em.tolist(), eye_dist=d, y0=y0, y1=y1,
                cols=[int(c) for c in cols], jaw=prof, skin=sk, seed=seed)


def leg_observation(ref_rgba, skirt_alpha, body_alpha=None):
    """脚: スカートの下で見えている左右の脚の、行ごとの左右の端。スカートが無い・脚が見えない時は None。"""
    if skirt_alpha is None or not (skirt_alpha > .5).any(): return None
    H, W = skirt_alpha.shape
    sa = skirt_alpha > .5
    ys, xs = np.nonzero(sa)
    hem = np.full(W, -1)
    for x in range(xs.min(), xs.max() + 1):
        c = np.flatnonzero(sa[:, x]); hem[x] = c.max() if len(c) else -1
    vis = ref_rgba[..., 3] > .5
    if body_alpha is not None: vis &= body_alpha > .5
    below = np.zeros((H, W), bool)
    for x in range(W):
        if hem[x] >= 0: below[hem[x] + 1:, x] = True
    m = vis & below
    n, lab, st, cen = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    legs = [i for i in range(1, n) if st[i, 4] > 200 and st[i, 3] > 20]
    legs.sort(key=lambda i: cen[i][0])
    out = []
    for i in legs[:2]:
        mm = lab == i; rows = np.flatnonzero(mm.any(1))
        edges = {int(y): (int(np.flatnonzero(mm[y]).min()), int(np.flatnonzero(mm[y]).max())) for y in rows}
        out.append(dict(top=int(rows.min()), bottom=int(rows.max()), edges=edges, cx=float(cen[i][0])))
    return dict(hem_top=int(ys.min()), hem_bottom=int(ys.max()), legs=out)
