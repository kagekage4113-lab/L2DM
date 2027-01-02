"""手のサインの絵を、立体の腕(LDArm3D)の手首に付ける形にする。どのキャラでも使えるように、色は塗らず「影の濃さ・線の濃さ・形」だけを1枚にまとめる。

  python ld/rig/arm3d_hands.py <絵のフォルダ> <出す先のフォルダ>
  python ld/rig/arm3d.py poses        ← 続けて動かすと、姿勢の一覧にも入る

絵の決まり: 右手が1つ、背景は白、腕は画像の端まで続く。ファイル名は NAMES のどれかを含む(01_peace.png など)。
marks.json(絵のフォルダに置く。無ければ ld/rig/arm3d/hand_marks.json): 指の関節の場所。立体の指と絵の指を重ねて、なめらかに替えるのに使う。無い絵は、形を変えずに重ねて替わるだけ。
  {"01_peace.png": {"back": 手の甲が見える絵か, "left": 左手の絵か, "points": [[x, y, 見えるか(1=見える、0=見えない、.9=見えるが重なった指の奥)], …]}}  点は 親指・人さし指・中指・薬指・小指 の順に、付け根・2つ目・3つ目・指先 の20個。元の絵の画素。分からない点は null
出す物: ld_arm3d_hands.png(赤=影、緑=線、透明度=形)と ld_arm3d_hands.json(手首の場所・太さ・指の関節・その形をする立体の指の角度)。
やること: 背景を抜く → 腕の向きを測って、腕が真下へ伸びる向きに回す → 一番細い所を手首とする → 手首のふちの段をならす → 並べる → 立体の手の関節を、人の指が曲がる範囲の中で絵の指に合わせる。"""
import glob, json, math, os, sys
import cv2
import numpy as np

NAMES = {'peace': 'peace', 'fist_palm': 'fist', 'fist_back': 'fist_back', 'thumbs_up': 'good', 'ok': 'ok', 'point': 'point', 'finger_heart': 'heart', 'open_palm': 'open'}   # ファイル名 → 姿勢の一覧の hand の名前
HALF = .5        # 出す大きさ(元の絵に対して)
ROWS = 8         # 手首より下のふちを測る数
BELOW = .95      # 手首より下を、手首の太さの何倍まで残すか


def smooth(t):
    t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


def layers(im):
    """背景を抜き、影・線・形(0〜1)に分ける。肌の色は絵の中で一番多い色"""
    g = im.astype(np.float32); H, W = g.shape[:2]; white = (g.min(2) > 244).astype(np.uint8); pad = cv2.copyMakeBorder(white, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0); n, lab = cv2.connectedComponents(white, connectivity=4)
    out = np.zeros((H, W), bool); area = np.bincount(lab.ravel())
    edge = set(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]]) - {0}
    for k in range(1, n):
        if k in edge or area[k] > .002 * H * W and g[lab == k].min() > 240: out |= lab == k      # 外の背景と、指の輪の中
    solid = (~out).astype(np.uint8); m, l2, st, _ = cv2.connectedComponentsWithStats(solid, connectivity=8); solid = l2 == 1 + np.argmax(st[1:, 4])
    a = cv2.GaussianBlur(cv2.erode(solid.astype(np.float32), np.ones((3, 3))), (0, 0), .8)
    inner = cv2.erode(solid.astype(np.uint8), np.ones((9, 9))) > 0; px = g[inner]; q = (px // 4).astype(int); key = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]; v, c = np.unique(key, return_counts=True); skin = px[key == v[np.argmax(c)]].mean(0)
    lum = g.mean(2); dark = np.percentile(lum[solid], 1); line = np.clip((skin.mean() - 38 - lum) / (skin.mean() - 38 - dark - 22), 0, 1)
    pink = (skin[0] - skin[1]) ; d = (g[..., 0] - g[..., 1]) - pink; sh = d[solid & (line < .05) & (d > 14)]; full = np.median(sh) if len(sh) > 50 else 30; shade = smooth((d / full - .3) / .4) * (line < .6)
    near = cv2.dilate((line > .1).astype(np.uint8), np.ones((5, 5))) > 0; soft = cv2.erode(shade.astype(np.float32), np.ones((5, 5))); shade = np.where(near, cv2.dilate(soft, np.ones((9, 9))) * (shade > .02) + 0, shade)   # 線のにじみを影と間違えない
    return shade.astype(np.float32), line.astype(np.float32), a.astype(np.float32), skin


def axis(a):
    """腕の向き(手へ向かう向き)。画像の端に付いた所から、腕を横に切った真ん中をたどる"""
    s = a > .5; H, W = s.shape; P = [(x, y) for y in (0, H - 1) for x in np.flatnonzero(s[y])] + [(x, y) for x in (0, W - 1) for y in np.flatnonzero(s[:, x])]
    if not P: raise SystemExit('腕が画像の端まで続いていません')
    o = np.mean(P, 0); ys, xs = np.nonzero(s); d = np.array([xs.mean(), ys.mean()]) - o; d /= np.linalg.norm(d); half = 30.
    for _ in range(8):
        n = np.array([-d[1], d[0]]); C = []
        for t in np.linspace(.16, .30, 15) * H:
            p = o + d * t; w = np.arange(-W, W); q = np.round(p + n * w[:, None]).astype(int); ok = (q[:, 0] > 0) & (q[:, 0] < W - 1) & (q[:, 1] > 0) & (q[:, 1] < H - 1); on = np.zeros(len(w), bool); on[ok] = s[q[ok, 1], q[ok, 0]]; i = np.flatnonzero(on)
            if len(i) and on[i[0]:i[-1] + 1].mean() > .9: C.append(p + n * (w[i[0]] + w[i[-1]]) / 2)
        C = np.array(C); c = C.mean(0); u = np.linalg.svd(C - c)[2][0]; u *= np.sign(u @ d); d = u; o = c - d * ((c - o) @ d)
    return d


def upright(L, d):
    H, W = L[0].shape; ang = math.degrees(math.atan2(d[0], -d[1])); R = int(math.hypot(H, W)) + 8; M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1); M[:, 2] += (R - W) / 2, (R - H) / 2
    if abs(ang) <= .7: return L, ang, np.eye(2, 3)
    return [cv2.warpAffine(l, M, (R, R), flags=cv2.INTER_CUBIC).clip(0, 1) for l in L], ang, M


def wrist(a, inside):
    """行ごとの左右のふち。手首 = 腕から手へ広がり始める所。inside: 元の画像の中か(腕が斜めに切れている行は使わない)"""
    s = a > .5; H = len(s); rows = np.flatnonzero(s.any(1)); lo = rows[-1]; E = np.full((H, 2), np.nan)
    for y in rows: i = np.flatnonzero(s[y]); E[y] = i[0], i[-1] + 1
    w = np.where(np.isnan(E[:, 0]), 0, E[:, 1] - E[:, 0]); k = np.ones(15) / 15; ws = np.convolve(w, k, 'same'); ok = lambda y: s[y, int(E[y, 0]):int(E[y, 1])].mean() > .97 and inside[y, max(0, int(E[y, 0]) - 6)] > .9 and inside[y, min(a.shape[1] - 1, int(E[y, 1]) + 6)] > .9
    full = [y for y in range(lo - 8, rows[0], -1) if ok(y)]; low = None      # 下から上へ
    for q in full:
        if low is None or ws[q] < ws[low]: low = q
        if ws[q] > 1.3 * ws[low]: break
    best = next(y for y in range(q, low + 1) if ws[y] < 1.07 * ws[low])
    return E, best, float(ws[low]), full[0]


def tidy(shade, line, a, E, y0, w):
    """手首のふちの段をならし、線を引き直す"""
    top, bot = int(y0 - .16 * w), int(y0 + .4 * w); H, W = a.shape; X = np.arange(W) + .5; n = int(.18 * w); th = []
    for y in list(range(bot, bot + n)): r = line[y] > .5; i = int(E[y, 0]); j = i; c = np.flatnonzero(r[max(0, i - 3):i + 30]); th.append(len(c[c < 20]))
    th = max(2., float(np.median(th)))
    new = []
    for c in (0, 1):
        ya, yb = np.arange(top - n, top), np.arange(bot, bot + n); pa, pb = np.polyfit(ya, E[ya, c], 1), np.polyfit(yb, E[yb, c], 1); y = np.arange(top, bot); t = (y - top) / (bot - top); L = bot - top; v0, v1 = np.polyval(pa, top), np.polyval(pb, bot)
        new.append(v0 * (2 * t ** 3 - 3 * t ** 2 + 1) + pa[0] * L * (t ** 3 - 2 * t ** 2 + t) + v1 * (3 * t ** 2 - 2 * t ** 3) + pb[0] * L * (t ** 3 - t ** 2))
    for k, y in enumerate(range(top, bot)):
        l, r, l0, r0 = new[0][k], new[1][k], E[y, 0], E[y, 1]; g = float(smooth(np.array(min(k, bot - top - 1 - k) / 6.)))
        xs = l0 + (X - l) * (r0 - l0) / (r - l); S = np.interp(xs, X, shade[y]); G = np.interp(xs, X, line[y]); edge = np.minimum(X - l, r - X); G = np.where(edge < th + 9, 0, G); S = np.where(edge < th + 2, np.interp(np.clip(X, l + th + 4, r - th - 4), X, S), S)
        G = np.maximum(G, np.clip(th - edge + .5, 0, 1)); A = np.clip(edge + .5, 0, 1); shade[y] += (S - shade[y]) * g; line[y] += (G - line[y]) * g; a[y] += (A - a[y]) * g; E[y] = l, r
    return th


# ---------------------------------------------------------------- 立体の手の関節を、絵の指に合わせる
LOW = [-45, -65, -45] * 3 + ([-30, -26, -15] + [-10, -10, -4] * 2) * 4; HIGH = [45, 65, 50] * 3 + ([30, 26, 92] + [10, 10, 112] + [10, 10, 80]) * 4      # 人の指が曲がる範囲(度)
EASY = [25, 30, 25, 6, 12, 25, 6, 8, 25] + [10, 9, 30, 4, 4, 28, 4, 4, 20] * 4      # 始めの形からずれてよい目安


class Hand:
    """ld_arm3d.json の右手。指先が上の向きで考える"""
    def __init__(self, path):
        D = json.load(open(path, encoding='utf-8')); J = np.array(D['joint']).reshape(-1, 3); X = np.array(D['x']).reshape(-1, 3); B = np.array(D['bone']).reshape(-1, 4); W = np.array(D['weight']).reshape(-1, 4); k = -np.sign(J[2, 0]); self.J = J * [k, 1, 1]; X = X * [k, 1, 1]; self.tip = []
        for f in range(5): b = 5 + 3 * f; v = X[(W * (B == b)).sum(1) > .5]; d = np.linalg.norm(v - self.J[b], axis=1); self.tip.append(self.J[b] + (v[d > d.max() * .93].mean(0) - self.J[b]) * .93)
        a, b = -self.J[1, 0], -self.J[2, 0]; at = np.abs((-X[:, 0] - a) / (b - a) - .98) < .035; self.wide = np.linalg.norm(self.J[9] - self.J[2]) * .481      # 手の長さから決める手首の太さ(網目の手首の太さに左右されない)

    def points(self, H, rot):
        o = []
        for f in range(5):
            b = 3 + 3 * f; R = H; P = H @ (self.J[b] - self.J[2]); o.append(P)
            for j in range(3): R = R @ cv2.Rodrigues(np.radians(rot[3 * f + j]))[0]; P = P + R @ ((self.J[b + j + 1] if j < 2 else self.tip[f]) - self.J[b + j]); o.append(P)
        return np.array(o)

    def fit(self, P, seen, back, start, big=1.08):
        """P: 手首から見た20点(手首の太さが1、右・上)。返り値: 指の角度、指先と手のひらの向き、20点"""
        from scipy.optimize import least_squares
        f0, p0, x0, d0 = np.array([0, 1, 0.]), np.array([0, 0, -1. if back else 1.]), np.array([-1, 0, 0.]), np.array([0, -1, 0.]); H0 = np.c_[f0, p0, np.cross(f0, p0)] @ np.c_[x0, d0, np.cross(x0, d0)].T; lo, hi = np.array(LOW, float), np.array(HIGH, float); s = np.array(start, float).ravel().clip(lo + .1, hi - .1); w = np.array(seen, float); P = np.array(P, float); un = lambda q: (cv2.Rodrigues(q[:3])[0] @ H0, q[3:5], q[5:].reshape(15, 3)); g = .25; hid = [(i, a) for i in range(20) if 0 < w[i] < 1 for a in range(19) if a % 4 < 3 and a // 4 != i // 4 and w[a] >= 1 and w[a + 1] >= 1]; top = [a for a in range(4, 19) if a % 4 < 3 and max(w[a], w[a + 1]) >= 1] if w[3] >= 1 else []
        def over(p):      # 絵で見えない関節は、その上に描かれた指より奥
            o = []
            for i, a in hid: d = P[a + 1] - P[a]; t = np.clip((P[i] - P[a]) @ d / (d @ d), 0, 1); near = 1 - smooth(np.linalg.norm(P[i] - P[a] - t * d) / .5); o.append(near * max(0., p[i, 2] - p[a, 2] * (1 - t) - p[a + 1, 2] * t + .3) * 5)
            for i in (2, 3):      # 見えている親指の先が、見えている指と重なる所では、親指が手前(指にめり込むと、先の線が消える)
                for a in top: d = P[a + 1] - P[a]; t = np.clip((P[i] - P[a]) @ d / (d @ d), 0, 1); near = 1 - smooth((np.linalg.norm(P[i] - P[a] - t * d) - .12) / .25); o.append(near * max(0., p[a, 2] * (1 - t) + p[a + 1, 2] * t + .31 - p[i, 2]) * 7)
            return o
        def cost(q): H, o, r = un(q); q3 = self.points(H, r) * big / self.wide; p = q3[:, :2] + o; return np.concatenate([over(q3), ((p - P) * w[:, None]).ravel() * 10.2, (r.ravel() - s) / EASY * g, q[:3] / np.radians([12, 8, 12]) * g * 1.5, o * 10.2, (r[5::3, 2] - .6 * r[4::3, 2]) / 25 * g])
        q = least_squares(cost, np.r_[np.zeros(5), s], bounds=(np.r_[-np.radians([35] * 3), -.3, -.3, lo], np.r_[np.radians([35] * 3), .3, .3, hi]), max_nfev=200).x; H, o, r = un(q); return r, H @ x0, H @ d0, self.points(H, r)[:, :2] * big / self.wide + o


def main(src, out):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'arm3d')); import poses
    cells = []; here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'arm3d'); mk = src + '/marks.json'; mk = mk if os.path.exists(mk) else here + '/hand_marks.json'; marks = json.load(open(mk, encoding='utf-8')) if os.path.exists(mk) else {}; hand = Hand(os.environ.get('ARM3D_MESH') or here + '/ld_arm3d.json') if marks else None
    for f in sorted(glob.glob(src + '/*.png') + glob.glob(src + '/*.jpg')):
        name = next((v for k, v in sorted(NAMES.items(), key=lambda q: -len(q[0])) if k in os.path.basename(f)), None)
        if name is None: print('名前が分からないので飛ばす:', f); continue
        im = cv2.cvtColor(cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB); mark = marks.get(os.path.basename(f)); pts = [None if q is None else list(q) for q in mark['points']] if mark else None
        if mark and mark.get('left'): im = np.ascontiguousarray(im[:, ::-1]); pts = [None if q is None else [im.shape[1] - q[0], *q[1:]] for q in pts]      # 左手の絵は、左右を逆にして右手にそろえる
        sh, li, al, skin = layers(im); d = axis(al); (sh, li, al, ins), ang, M = upright([sh, li, al, np.ones_like(al)], d); E, y0, w, end = wrist(al, ins); th = tidy(sh, li, al, E, y0, w)
        cut = int(min(y0 + BELOW * w, end)); rows, cols = np.nonzero(al[:cut] > .02); t, l, r = rows.min() - 6, cols.min() - 6, cols.max() + 7; mid = (E[y0, 0] + E[y0, 1]) / 2
        for c in (sh, li): bad = al < .5; c[bad] = cv2.dilate(np.where(bad, 0, c), np.ones((7, 7)))[bad]      # 透明な所の色が、ふちに混ざらないように
        pic = cv2.resize(np.dstack([sh, li, np.zeros_like(sh), al])[t:cut, l:r], None, fx=HALF, fy=HALF, interpolation=cv2.INTER_AREA); k = HALF
        cells.append(dict(name=name, pic=pic, wrist=[(mid - l) * k, (cut - y0) * k], width=w * k, edges=[(np.median(E[max(0, y - 2):y + 3, c]) - mid) * k for y in np.linspace(cut - 3, y0, ROWS).round().astype(int) for c in (0, 1)], line=th * k))
        if mark:
            q = np.array([[0, 0] if p is None else M @ [p[0], p[1], 1] for p in pts]); P = np.c_[q[:, 0] - mid, y0 - q[:, 1]] / w; seen = [0 if p is None else p[2] or .15 for p in pts]; start = [list(v) for v in poses.SHAPES[name if name in poses.SHAPES else 'fist']]
            for j in range(3, 15, 3):
                q = j // 3 * 4; folded = pts[q + 3] is None or pts[q + 1] is not None and P[q + 3, 1] < P[q + 1, 1]
                if folded and start[j][2] > 20 and start[j + 1][2] > 25: start[j:j + 3] = poses.SHAPES['fist'][j:j + 3]      # 曲げた指は、しっかり握った形から始める
            r, fd, pd, fit = hand.fit(P, seen, mark.get('back', False), start); good = np.array(seen) >= 1; P = np.where(good[:, None], P, fit); cells[-1].update(marks=(P * w * k).ravel(), rot=np.ravel(r), finger=fd, palm=pd); print(f'   立体の指との外れ: 平均 {np.linalg.norm(fit - P, axis=1)[good].mean():.3f}(手首の太さが1)')
        print(f'{os.path.basename(f)} → {name}: 腕の傾き {ang:.1f}度、手首の太さ {w:.0f}px、線 {th:.1f}px、肌 {skin.round().astype(int).tolist()}')
    W = 1024; x = y = h = 0; at = []
    for c in cells:
        q, p = c['pic'].shape[:2]
        if x + p > W: x, y, h = 0, y + h + 2, 0
        at.append((x, y)); x += p + 2; h = max(h, q)
    H = (y + h + 3) // 4 * 4; A = np.zeros((H, W, 4), np.float32); J = []
    for c, (x, y) in zip(cells, at):
        q, p = c['pic'].shape[:2]; A[y:y + q, x:x + p] = c['pic']; J.append(dict(name=c['name'], rect=[x, H - y - q, p, q], **{k: np.round(c[k], 3 if k in ('finger', 'palm') else 2).tolist() for k in ('wrist', 'width', 'edges', 'line', 'marks', 'rot', 'finger', 'palm') if k in c}))
    old = json.load(open(out + '/ld_arm3d_hands.json', encoding='utf-8')) if os.path.exists(out + '/ld_arm3d_hands.json') else {}; keep = {k: old[k] for k in ('palmAt',) if k in old}      # 形の直し(arm3d_match)で足した値は残す
    for h in J:
        for o in old.get('hands', []):
            if o['name'] == h['name']: h.update({k: o[k] for k in ('shape', 'palmShape', 'seam', 'spots') if k in o})
    os.makedirs(out, exist_ok=True); u = (A.clip(0, 1) * 255).round().astype(np.uint8); cv2.imencode('.png', u[..., [2, 1, 0, 3]])[1].tofile(out + '/ld_arm3d_hands.png'); json.dump(dict(schema=1, width=W, height=H, hands=J, **keep), open(out + '/ld_arm3d_hands.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(len(J), '枚 →', out, (W, H))


if __name__ == '__main__': main(*sys.argv[1:3])
