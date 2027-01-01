"""顔の横向き・上下の向き(LD リグ R4)。正面の部品と「向きの違う絵」から、部品ごとの動き(キーフォーム)を作る。

使い方:
  python -m rig.faceturn chars/<名前>                       # ld/ の中で。素材があれば rig/generated/faceturn.json を作る
  python -m rig.faceturn chars/<名前> --sheet 出力.png       # 11段の連続画像も書く

置く素材(chars/<名前>/rig/parts/):
  whole/yaw+30.png        頭だけを向けた立ち絵(依頼 V00)。これだけでも、部品の動きは測れる
  hair_front/yaw+30.png   向き別の髪(依頼 V02)。立ち絵と同じ大きさ・同じ位置。ある部品だけ、端で向き別の絵に替わる
  キーは yaw+30 / yaw-30 / pitch+15 / pitch-15 など。数字はおよそでよい(角度は絵から測り直して at に書く)
片側の絵しか無い時は、反対側は左右を入れ替えた動きを使う(絵は正面の絵のまま曲げる)。素材が無い向きは動かさない。

部品の分け方は、組み立て(ld.py)が付ける名前と親だけで決める。キャラの名前では分けない。
"""
import argparse
import json
import os
import re
from pathlib import Path

os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # 小さい行列をたくさん解くので、並べ過ぎると逆に遅い
import cv2   # noqa: E402
import numpy as np   # noqa: E402

try:
    from . import keyform as kf
except ImportError:
    import keyform as kf

SCHEMA = 1
# 動きを作る時の値(どのキャラも同じ。長さは顔の幅の半分 R に対する割合)
CFG = dict(
    cells=dict(eye=5, brow=4, mouth=3, default=12),   # 部品の長い辺を何升に割るか
    depth=dict(eye=.80, brow=.86, mouth=.88, face=.62, hair_front=.80, hair_side=.15, hair_back=-.45, other=-.55),   # 最初に当てる奥行き(R の割合)。絵に合わせた後は使わない
    mix=(.40, .60), mix_same=(.12, .45), fade=.20,                          # 向き別の絵へ替える所(端までの割合。mix_same = 同じ絵を立ち絵で補っただけの時)と、その後に正面の絵を消す幅
    order_fade=.12,                                    # 描く順を替える時に、元の順の絵を消す幅(端までの割合)
    mesh_step=8.,                                      # 描く網目の大きさ(px)
    bend_whole=(20000, 10), bend_part=(3000, 1.5),                            # 立ち絵1枚から測る時の網目の固さ(固い→柔らかい)
    match_color=True,                                  # 向き別の絵の色を、正面の絵にそろえる
    borrow=True,                                       # 端の向きの足りない所(髪の境目・すき間・隠れるはずの所)を、立ち絵から補う
    hit_ok=.45,                                        # 合った線の割合がこれより低い部品は、顔の動きに付いて行くだけにする
)


# ------------------------------------------------------------------ 部品を読む
def group_of(name, parent, casters=None):
    """部品の名前 → 一緒に曲げるまとまり。頭と一緒に動かない物は None"""
    if casters and name in casters:
        return group_of(casters[name], parent)
    m = re.match(r'(eye|brow)_(?:.*_)?([LR])$', name)
    if m:
        return f'{m[1]}_{m[2]}'
    if name.startswith('mouth'):
        return 'mouth'
    if name == 'face_base':
        return 'face'
    m = re.match(r'(hair_side|hair_tube|ear)_([LR])', name)
    if m:
        return f'{m[1]}_{m[2]}'
    if name.startswith('hair_front'):
        return 'hair_front'
    if name.startswith('hair_back'):
        return 'hair_back'
    if name == 'neck':
        return 'neck'
    if (parent or '').split('/')[0] in ('head', 'face'):
        return name
    return None


def swap_side(g):
    return re.sub(r'_([LR])(?=$|_)', lambda m: '_' + ('R' if m[1] == 'L' else 'L'), g)


def kind_of(g):
    for k in ('eye', 'brow', 'mouth', 'face', 'hair_front', 'hair_side', 'hair_back'):
        if g == k or g.startswith(k + '_'):
            return k
    return 'hair_side' if g.startswith(('hair_tube', 'ear')) else 'other'


class Char:
    """組み立て済みのキャラ(out/unity の Parts と Layout)"""

    def __init__(self, d):
        self.dir = Path(d); u = self.dir if (self.dir / 'Parts').is_dir() else self.dir / 'out/unity'      # Unity の Assets/LD/<名前> をそのまま渡してもよい
        L = json.loads((u / 'Layout/rough_layout.json').read_text('utf-8'))
        rig = u / 'Layout/ld_rig.json'; rig = json.loads(rig.read_text('utf-8')) if rig.exists() else {}
        self.w, self.h, self.pivots = int(L['canvasW']), int(L['canvasH']), L.get('pivots') or {}
        casters = {s['name']: s['caster'] for s in rig.get('shadows', [])}
        self.items = []
        for n, it in enumerate(L['items']):
            p = u / 'Parts' / (it['png'] + '.png')
            if not p.exists():
                continue
            im = kf.imread(p); s = float(it.get('scale', 1) or 1)
            if it.get('flip'):
                im = im[:, ::-1]
            if s != 1:
                im = cv2.resize(im, (max(1, round(im.shape[1] * s)), max(1, round(im.shape[0] * s))), interpolation=cv2.INTER_LINEAR)
            self.items.append(dict(name=it['name'], x=float(it['x']), y=float(it['y']), order=int(it['order']), n=n, img=im, pm=kf.premul(im),
                                   show=bool(it['active']), shadow=it['name'] in casters or it['name'].startswith('shadow_'),
                                   parent=it.get('parent'), group=group_of(it['name'], it.get('parent'), casters)))
        self.items.sort(key=lambda i: (i['order'], i['n']))
        self.groups = {}
        for it in self.items:
            if it['group']:
                self.groups.setdefault(it['group'], []).append(it)
        # 影だけのまとまり(落とす相手が無い)は作らない
        self.groups = {g: v for g, v in self.groups.items() if any(i['show'] for i in v)}
        self._axis()

    def _axis(self):
        """頭の軸と半径: 両目の真ん中と、目の高さでの顔の幅(耳を除いた肌)から測る"""
        f = self.groups.get('face')
        if not f:
            raise ValueError('顔の土台(face_base)がありません')
        f = next(i for i in f if i['show']); a = f['img'][..., 3] >= 128
        eyes = [self.center(g) for g in ('eye_L', 'eye_R') if g in self.groups]
        ey = np.mean([e[1] for e in eyes]) if eyes else f['y'] + a.shape[0] * .5
        up = a[:max(1, int(np.clip(ey - f['y'], 1, a.shape[0])))]       # 目より上は耳が無い
        wid = [np.nonzero(r)[0] for r in up if r.any()]
        k = max(wid, key=lambda z: z[-1] - z[0])
        self.R = (k[-1] - k[0] + 1) / 2
        self.ax = float(np.mean([e[0] for e in eyes])) if len(eyes) == 2 else f['x'] + (k[0] + k[-1] + 1) / 2
        ys = np.nonzero(a.any(1))[0]
        self.chin = f['y'] + ys[-1] + 1
        self.ay = (self.pivots.get('head') or [0, self.chin])[1]

    def center(self, g):
        it = next((i for i in self.groups[g] if 'white' in i['name'] or 'lash' in i['name']), self.groups[g][0])
        x, y, w, h = kf.alpha_box(it['img'], (it['x'], it['y']), 100)
        return np.array([x + w / 2, y + h / 2])

    def box(self, g, shown=True):
        b = []
        for i in self.groups[g]:
            if (i['show'] or not shown) and (i['img'][..., 3] >= 20).any():
                x, y, w, h = kf.alpha_box(i['img'], (i['x'], i['y']), 20); b.append((x, y, x + w, y + h))
        b = np.array(b)
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
        return x0, y0, x1 - x0, y1 - y0

    def group_image(self, g, skip=()):
        """まとまりを重ねた1枚(立ち絵の大きさ)"""
        c = np.zeros((self.h, self.w, 4), np.float32)
        for i in self.groups[g]:
            if i['show'] and not i['shadow'] and not any(s in i['name'] for s in skip):
                paste(c, i['pm'], i['x'], i['y'])
        return to_straight(c)

    def visible(self, g):
        """正面で、上に重なる物に隠れていない所(0/255)"""
        top = max(i['order'] for i in self.groups[g] if i['show'])
        c = np.zeros((self.h, self.w), np.float32)
        mine = {id(i) for i in self.groups[g]}
        for i in self.items:
            if i['show'] and not i['shadow'] and i['order'] >= top and id(i) not in mine:
                b = np.zeros((self.h, self.w, 4), np.float32); paste(b, i['pm'], i['x'], i['y']); c = np.maximum(c, b[..., 3])
        return ((cv2.dilate(c, np.ones((5, 5))) < .3) * 255).astype(np.uint8)


def paste(c, pm, x, y):
    x, y = int(round(x)), int(round(y)); h, w = pm.shape[:2]; H, W = c.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 < x1 and y0 < y1:
        kf.over(c[y0:y1, x0:x1], pm[y0 - y:y1 - y, x0 - x:x1 - x])
    return c


def to_straight(c):
    a = c[..., 3:]
    return np.clip(np.dstack([c[..., :3] / np.maximum(a, 1e-4), a * 255]) + .5, 0, 255).astype(np.uint8)


def key_green(im):
    """緑の背景を抜く(透明な絵はそのまま)"""
    if (im[..., 3] < 250).mean() > .02:
        return im
    b, g, r = [im[..., k].astype(np.float32) for k in range(3)]
    ex = g - np.maximum(b, r)
    bg = np.median(ex[:8]) if np.median(ex[:8]) > 60 else 200.
    a = np.clip(1 - ex / (bg * .85), 0, 1); a[ex < 25] = 1
    out = im.copy(); out[..., 1] = np.where(a < 1, np.minimum(g, np.maximum(b, r) + 10), g).astype(np.uint8); out[..., 3] = (a * 255).astype(np.uint8)
    return out


# ------------------------------------------------------------------ 動きを測る
def prior(ch, g, p, angle, vertical=False):
    """絵に合わせる前の、おおよその動き(頭を軸のまわりに回す)"""
    k = 1 if vertical else 0; axis = ch.ay if vertical else ch.ax
    z = CFG['depth'][kind_of(g)] * ch.R; a = np.deg2rad(angle)
    x = p[..., k] - axis
    if kind_of(g) in ('face', 'hair_front', 'hair_back'):          # 端ほど奥(前髪・顔)、端ほど手前(後ろ髪)
        z = z * (1 - .8 * np.clip(x / (1.25 * ch.R), -1, 1) ** 2)
    d = np.zeros_like(p, float); d[..., k] = x * (np.cos(a) - 1) + z * np.sin(a) * (-1 if vertical else 1)
    return d


def lattice_for(ch, g):
    return kf.Lattice.around(ch.box(g), CFG['cells'].get(kind_of(g), CFG['cells']['default']), min_step=5.)


def find_depth(ch, g, F, S, a, vertical, k0=1.):
    """大きい部品(髪・帽子・飾り): 頭の軸からの奥行きを1つの数字として振り、線が一番よく重なる所を探す。

    髪の束は似た形が並ぶので、自由に探すと1本隣の束に合ってしまう。頭を回した時に有り得る動きの中だけで探す。返り値: 格子の点→動き の関数"""
    f = kf.thin(F, 1500); n = f[0]; R = ch.R; k = 1 if vertical else 0; t = np.deg2rad(a); sg = -1 if vertical else 1
    base = prior(ch, g, n, a, vertical); z0 = CFG['depth'][kind_of(g)]
    lo, hi = {'hair_front': (.55, 1.35), 'face': (.35, 1.1), 'hair_side': (-.5, .8), 'hair_back': (-1.1, .3)}.get(kind_of(g), (-1.4, 1.2))
    if kind_of(g) not in ('hair_side', 'other') and k0:
        lo, hi = lo * k0, hi * k0
    S = kf.thin(kf.near(S, F, lattice_for(ch, g), 1.4 * R * abs(np.sin(t)) + 12), 20000); best = (-1, None)
    for r, zs in ((5., np.arange(lo, hi + .01, .06)), (3., None)):
        tr = kf.cKDTree(np.hstack([S[0] / r, S[1] * .8, S[2] / 18]))
        cand = [(z, dy) for z in zs for dy in (-6, 0, 6)] if zs is not None else [(best[1][0] + p, best[1][1] + q) for p in (-.04, -.02, 0, .02, .04) for q in (-3, 0, 3)]
        sc = []
        for z, dy in cand:
            d = base.copy(); d[:, k] += (z - z0) * R * np.sin(t) * sg; d[:, 1 - k] += dy
            e, _ = tr.query(np.hstack([(n + d) / r, f[1] * .8, f[2] / 18]), distance_upper_bound=2.5, workers=1)
            sc.append(float((np.exp(-.5 * np.where(np.isfinite(e), e, 9) ** 2) * f[3]).sum() / f[3].sum()))
        i = int(np.argmax(sc)); best = (sc[i], cand[i])
    z, dy = best[1]

    def move(p):
        d = prior(ch, g, p, a, vertical); d[..., k] += (z - z0) * R * np.sin(t) * sg; d[..., 1 - k] += dy
        return d
    return move, best[0], z


def find_part(ch, g, front, whole, guess, spread):
    """小さい部品(目・眉・口)を、まわりの絵ごと、立ち絵の中で探す(横の縮み・大きさを変えながら)。

    front = 正面を重ねた絵(Lab, float32)、whole = 向きの違う立ち絵(同じ)。返り値: 候補 [(点数, sx, sy, tx, ty, cx, cy), …] 点数の高い順"""
    x, y, w, h = ch.box(g); m = max(3., .08 * max(w, h)); c = np.array([x + w / 2, y + h / 2])
    x0, y0, x1, y1 = [int(round(v)) for v in (x - m, y - m, x + w + m, y + h + m)]
    pad = int(spread + max(w, h)) + 4; big = cv2.copyMakeBorder(whole, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    tpl = front[y0:y1, x0:x1]; msk = (ch.visible(g)[y0:y1, x0:x1] > 0).astype(np.float32); out = []
    if msk.sum() < 40:
        return out
    for sx in np.arange(.45, 1.13, .075):
        for sy in (.92, 1., 1.08):
            tw, th = max(5, int(round((x1 - x0) * sx))), max(5, int(round((y1 - y0) * sy)))
            T = cv2.resize(tpl, (tw, th), interpolation=cv2.INTER_AREA); M = cv2.resize(msk, (tw, th), interpolation=cv2.INTER_AREA); M = np.dstack([M] * 3)
            X0, Y0 = c[0] + guess[0] - tw / 2 - spread + pad, c[1] + guess[1] - th / 2 - spread * .45 + pad
            X0, Y0 = int(round(max(0, X0))), int(round(max(0, Y0)))
            R = big[Y0:Y0 + th + int(spread * .9), X0:X0 + tw + int(spread * 2)]
            if R.shape[0] <= th or R.shape[1] <= tw:
                continue
            r = cv2.matchTemplate(R, T, cv2.TM_CCOEFF_NORMED, mask=M); r[~np.isfinite(r)] = -1; r[np.abs(r) > 1.001] = -1
            for _ in range(2):
                j = np.unravel_index(int(np.argmax(r)), r.shape)
                out.append((float(r[j]), tw / (x1 - x0), th / (y1 - y0), X0 + j[1] + tw / 2 - pad - c[0], Y0 + j[0] + th / 2 - pad - c[1], c[0], c[1]))
                r[max(0, j[0] - 6):j[0] + 7, max(0, j[1] - 6):j[1] + 7] = -1
    return sorted(out, reverse=True)[:40]


def find_eyes(ch, front, whole, sign, vertical):
    """両目を一緒に探す: 似ている所のうち、左右で高さと動きがそろう組を選ぶ"""
    k = {}
    for g in ('eye_L', 'eye_R'):
        if g not in ch.groups:
            return {}
        v = np.array([0, 0.]) if vertical else np.array([sign * .42 * ch.R, 0.])
        k[g] = find_part(ch, g, front, whole, v, .55 * ch.R)
    best = None
    for a in k['eye_L']:
        for b in k['eye_R']:
            s = a[0] + b[0] - abs(a[4] - b[4]) / (.12 * ch.R) * .15 - max(0, abs(a[3] - b[3]) / ch.R - .15) * 2 - abs(a[2] - b[2])
            if best is None or s > best[0]:
                best = (s, a, b)
    return {'eye_L': best[1], 'eye_R': best[2]} if best and min(best[1][0], best[2][0]) > .5 else {}


def lab_of(c):
    """透明な所を灰色にして Lab にする"""
    im = np.clip(c[..., :3] + (1 - c[..., 3:]) * 128, 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2LAB), (0, 0), .8).astype(np.float32)


def measure(ch, whole, parts, sign, vertical=False, log=print):
    """1つの向きのキーを作る。whole = 頭だけを向けた立ち絵(RGBA) か None、parts = {まとまり: 向き別の絵(立ち絵の大きさの RGBA)}

    返り値: {'angle': 測った角度, 'groups': {まとまり: {lat, source, fit}}}"""
    res = {}; order = ['eye_L', 'eye_R', 'brow_L', 'brow_R', 'mouth', 'face']
    gs = [g for g in order if g in ch.groups] + sorted((g for g in ch.groups if g not in order and g != 'neck'), key=lambda g: g.endswith('_back'))
    SW = LW = LF = None
    if whole is not None:
        SW = kf.edge_points(whole, max_points=80000); LW = lab_of(kf.premul(whole)); LF = lab_of(Rig(ch, {}).render(0.))
    F = {}
    for g in gs:
        im = ch.group_image(g, skip=('iris',) if kind_of(g) == 'eye' else ())
        F[g] = kf.edge_points(im, mask=None if g in parts else ch.visible(g), max_points=5000)
    # 目: 絵の中で両目を探し、その動きから角度を測る
    angle, found = None, find_eyes(ch, LF, LW, sign, vertical) if SW is not None else {}
    if found:
        mid = np.mean([v[4 if vertical else 3] for v in found.values()]); c = np.mean([ch.center(g) for g in found], 0)      # 両目の真ん中が、これだけ動く角度を探す
        ts = np.arange(4., 50., .1); p = [prior(ch, 'eye_L', c, sign * t, vertical)[1 if vertical else 0] for t in ts]; angle = float(ts[int(np.argmin(np.abs(np.array(p) - mid)))])
    angle = float(np.clip(angle if angle else 30., 8, 48)) if not vertical else float(np.clip(angle if angle else 15., 5, 25))
    a = sign * angle
    log(f'  向き {"上下" if vertical else "左右"} {a:+.1f}度(絵から測った値)')
    for g in gs:
        lat = lattice_for(ch, g); k = kind_of(g); small = k in ('eye', 'brow', 'mouth')
        src, q = None, dict(hit=0., err=0., back=0.)
        if g in parts:                                               # 向き別の絵がある
            S = kf.edge_points(parts[g], max_points=12000)
            mv, _, _ = find_depth(ch, g, F[g], S, a, vertical); lat.d = mv(lat.nodes())
            lat, q = kf.register(F[g], S, lat, radius=(max(7., .1 * ch.R), 2.), bend=CFG['bend_part'])
            lat, _ = kf.refine_flow(F[g], ch.group_image(g), parts[g], lat); q = kf.fit_quality(F[g], S, lat)
            src = 'image'
        elif SW is not None and len(F[g][0]) > 10:                    # 立ち絵1枚から測る
            n = lat.nodes()
            if k == 'eye':
                m = found.get(g)
                if m is not None:
                    lat.d = np.stack([(n[..., 0] - m[5]) * (m[1] - 1) + m[3], (n[..., 1] - m[6]) * (m[2] - 1) + m[4]], -1)
                    lat, q = kf.register(F[g], SW, lat, radius=(4, 1.5), bend=(300, 20), iters=14); src = 'whole'
            elif k == 'mouth':                                       # 口: まわりの肌ごと探し、目の動きから出した所に近い候補を選ぶ
                e = follow(ch, res, ch.center(g), a, g, vertical)
                m = max(find_part(ch, g, LF, LW, e, .2 * ch.R), key=lambda z: z[0] - np.hypot(z[3] - e[0], (z[4] - e[1]) * 1.5) / ch.R * .5 - abs(z[1] - .92) * .4, default=None)
                if m is not None and m[0] > .55:
                    lat.d = np.stack([(n[..., 0] - m[5]) * (m[1] - 1) + m[3], (n[..., 1] - m[6]) * (m[2] - 1) + m[4]], -1)
                    q = kf.fit_quality(F[g], SW, lat); q['hit'] = max(q['hit'], round(m[0], 3)); src = 'whole'
            elif small:                                              # 眉は細い横線で、横の位置が決まりにくい: 目の動きから出した所の近くだけで合わせる
                lat.d = follow(ch, res, n, a, g, vertical)
                lat, q = kf.register(F[g], SW, lat, radius=(5, 1.5), bend=(3000, 100), iters=14, stretch=.02, color=18.); src = 'whole'
            else:
                mv, sc, _ = find_depth(ch, g, F[g], SW, a, vertical)
                if sc > .3:
                    pins = marks(ch, g, F[g], LF, LW, res, a, vertical) if k == 'face' else None; best = None
                    for first in (False, True):                      # そのまま合わせる / 先に外の輪郭どうしを広く合わせてから
                        lat.d = mv(n)
                        if first:
                            fo, so = tuple(z[F[g][4]] for z in F[g]), tuple(z[SW[5] > 25] for z in SW)      # 色の境目だけを相手にする(髪の筋は除く)
                            if len(fo[0]) < 40 or best[0] > .9 or not k == 'hair_back':
                                break
                            lat, _ = kf.register(fo, so, lat, radius=(.7 * ch.R, 6), bend=(20000, 100), iters=24, color=14.)
                        lat, q = kf.register(F[g], SW, lat, radius=(max(7., .1 * ch.R), 2.5), bend=CFG['bend_whole'], iters=30, color=18.)
                        o = F[g][4]; h = kf.fit_quality(tuple(z[o] for z in F[g]), SW, lat, tol=3.)['hit'] if o.sum() >= 40 else 1.
                        if best is None or h > best[0] + .05:
                            best = (h, lat.d.copy(), q)
                    lat.d, q = best[1], best[2]
                    lat, _ = kf.refine_flow(F[g], ch.group_image(g), whole, lat, bend=CFG['bend_whole'][1], vis=ch.visible(g), max_move=6., gain=.96); q = kf.fit_quality(F[g], SW, lat)
                    if pins:
                        kf.nudge(lat, *pins, reach=.3 * ch.R, weight=200.)
                    if k == 'hair_back':
                        outline(ch, g, lat, whole)
                    src = 'whole'
            if src and q['hit'] < CFG['hit_ok']:
                src = None
        if src is None:                                              # 絵から測れない: 顔(目・口)の動きに合わせる
            n = lat.nodes(); o = g.replace('_back', ''); src = 'follow'
            lat.d = res[o]['lat'].sample(n) if o != g and o in res and o != 'hair' else follow(ch, res, n, a, g, vertical)      # 帽子の裏などは、表と一緒に
        res[g] = dict(lat=lat, source=src, fit=q)
        log(f'    {g:12s} {dict(image="向き別の絵", whole="立ち絵から測った", follow="測れず 近い部品に付いて行く")[src]}  合った線 {q["hit"] * 100:.0f}%  差 {q["err"]:.2f}px')
    if 'neck' in ch.groups:
        res['neck'] = dict(lat=neck_lattice(ch, res), source='between', fit=dict(hit=0., err=0., back=0.))
    return dict(angle=a, groups=res)


def marks(ch, g, F, LF, LW, res, a, vertical):
    """顔の中の小さな印(鼻・ほくろ・頬の線など、輪郭から離れた線のかたまり)を、まわりごと探して留める点にする"""
    box = ch.box(g); P = F[0][~F[4]]; rim = F[0][F[4]]
    if len(P) < 4 or len(rim) < 10:
        return None
    P = P[kf.cKDTree(rim).query(P)[0] > .16 * ch.R]; m = np.zeros((ch.h, ch.w), np.uint8)
    m[P[:, 1].astype(int), P[:, 0].astype(int)] = 1; n, lb, st, ct = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((7, 7)))); vis = ch.visible(g); out = []
    base = [(ch.center(k), res[k]['lat'].sample(ch.center(k))) for k in ('mouth', 'eye_L', 'eye_R') if k in res]
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if max(w, h) > .35 * ch.R or not base:
            continue
        c = np.array([x + w / 2, y + h / 2]); r = int(max(6, .09 * ch.R) + max(w, h) / 2); x0, y0 = int(c[0]) - r, int(c[1]) - r
        T = LF[y0:y0 + 2 * r + 1, x0:x0 + 2 * r + 1]; M = (vis[y0:y0 + 2 * r + 1, x0:x0 + 2 * r + 1] > 0)
        if T.shape[:2] != (2 * r + 1, 2 * r + 1) or M.mean() < .9:
            continue
        ww = np.array([1 / (1 + np.sum((c - b[0]) ** 2)) for b in base]); g0 = (ww[:, None] * np.array([b[1] for b in base])).sum(0) / ww.sum()
        k = 1 if vertical else 0; sx = np.array([.32, .10] if not vertical else [.10, .32]) * ch.R      # 印は顔の一番手前にあることが多く、目や口より大きく動く
        g0[k] *= 1.15; X, Y = int(round(c[0] + g0[0] - r - sx[0])), int(round(c[1] + g0[1] - r - sx[1])); q = LW[max(Y, 0):Y + 2 * r + 1 + int(2 * sx[1]), max(X, 0):X + 2 * r + 1 + int(2 * sx[0])]
        if q.shape[0] < T.shape[0] or q.shape[1] < T.shape[1] or T[..., 0].std() < 1.:
            continue
        z = np.nan_to_num(cv2.matchTemplate(q, T, cv2.TM_CCOEFF_NORMED), nan=-1.); j = np.unravel_index(int(np.argmax(z)), z.shape)
        if z[j] > .6:
            out.append((c, np.array([max(X, 0) + j[1] + r + .5, max(Y, 0) + j[0] + r + .5]) + (c - np.floor(c)) - .5))
    return (np.array([o[0] for o in out]), np.array([o[1] for o in out])) if out else None


def palette(px):
    """絵の集まり → 使っている色(Lab)の見本"""
    lab = [cv2.cvtColor(i[..., :3], cv2.COLOR_BGR2LAB)[i[..., 3] >= 250] for i in px]; lab = np.concatenate(lab).astype(np.float32)
    return lab[np.random.default_rng(0).choice(len(lab), min(3000, len(lab)), replace=False)] if len(lab) else np.full((1, 3), 999., np.float32)


def near_palette(pal, im, far=60.):
    """画素ごとの、色の見本までの近さ(Lab の距離)"""
    L = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32).reshape(-1, 3)
    return np.minimum(kf.cKDTree(pal).query(L, distance_upper_bound=far, workers=-1)[0], far).reshape(im.shape[:2])


def outline(ch, g, lat, whole):
    """後ろ髪の外側: 向いた先では頭の後ろの丸みが見えて、正面より広がる。立ち絵の髪の色の外側の縁まで、後ろ髪の縁を広げる(縮めはしない)"""
    px = [ch.group_image(o) for o in ch.groups if o.startswith('hair_')]
    x, y, w, h = ch.box(g); X0, X1 = int(max(0, x - 1.2 * ch.R)), int(min(ch.w, x + w + 1.2 * ch.R)); Y0, Y1 = int(max(0, y)), int(min(ch.h, y + h))
    im = whole[Y0:Y1, X0:X1]; hair = (near_palette(palette(px), im) < 9.) & (im[..., 3] >= 200)
    hair = cv2.morphologyEx(hair.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))       # 黒い線だけの所は除く
    n, lb, st, _ = cv2.connectedComponentsWithStats(hair)
    if n < 2:
        return
    hair = np.isin(lb, 1 + np.nonzero(st[1:, 4] > .08 * st[1:, 4].max())[0]); a = ch.group_image(g)[..., 3] >= 128; P, Q = [], []
    al = np.max([i[..., 3] >= 128 for i in px], 0)                   # 正面で、いちばん外側が後ろ髪の所だけ(横に結んだ髪などの外側とは比べない)
    for yy in range(Y0 + 4, Y1, 4):
        k = np.nonzero(a[yy])[0]
        if len(k) < 6:
            continue
        u = np.nonzero(al[yy])[0]
        for e, sg, o in ((k[0], -1, u[0]), (k[-1] + 1, 1, u[-1] + 1)):
            if abs(o - e) > .06 * ch.R:
                continue
            p = np.array([e, yy + .5]); q = p + lat.sample(p); j = int(q[1]) - Y0
            if not 0 <= j < hair.shape[0]:
                continue
            m = np.nonzero(hair[max(0, j - 1):j + 2].any(0))[0]
            if not len(m):
                continue
            t = X0 + (m[0] if sg < 0 else m[-1] + 1); go = (t - q[0]) * sg
            P.append(p); Q.append([t if 0 < go < .9 * ch.R else q[0], q[1]])
    if len(P) > 12:
        P, Q = np.array(P), np.array(Q); go = Q[:, 0] - (P + lat.sample(P))[:, 0]
        for sd in (0, 1):                                            # 縁がぎざぎざにならないよう、上下にならす
            i = np.nonzero((P[:, 0] > x + w / 2) == bool(sd))[0]
            if len(i) > 5:
                z = np.pad(go[i], 6, mode='edge'); z = np.array([np.median(z[t:t + 7]) for t in range(3, len(z) - 9)])
                z = np.pad(z, 6, mode='edge'); f = np.exp(-.5 * (np.arange(-6, 7) / 3.) ** 2); go[i] = np.convolve(z, f / f.sum(), 'same')[6:-6]
        kf.nudge(lat, P, P + lat.sample(P) + np.stack([go, 0 * go], 1), reach=.8 * ch.R, weight=60.)


def follow(ch, res, p, a, g, vertical):
    """測れない部品: おおよその動きに、測れた目・口とのずれの平均を足す"""
    d = prior(ch, g, np.asarray(p, float), a, vertical)
    off = [res[k]['lat'].sample(ch.center(k)) - prior(ch, k, ch.center(k), a, vertical) for k in ('eye_L', 'eye_R', 'mouth') if k in res and res[k]['source'] != 'follow']
    k = CFG['depth'][kind_of(g)] / CFG['depth']['eye']
    return d + (np.mean(off, 0) * np.array([k, 1.]) if off else 0)


def neck_lattice(ch, res, gain=.55):
    """首: 上の端(あごの下)は顔に付いて動き、襟(首の縁を隠す服)から下は動かない。gain = あごの動きに付いて行く割合"""
    lat = lattice_for(ch, 'neck'); n = lat.nodes(); x, y, w, h = ch.box('neck')
    top = ch.chin - .15 * ch.R; bot = max(top + .3 * ch.R, min(y + h, (ch.pivots.get('neck') or [0, y + h])[1] + .4 * ch.R))
    c = collar_top(ch)
    if c is not None and c < bot:                                    # 襟に触れる高さで首が横へ動くと、襟との間にすき間が出る
        bot = c; top = min(top, bot - .6 * ch.R)
    t = np.clip((bot - n[..., 1]) / (bot - top), 0, 1); t = t * t * (3 - 2 * t)
    d = res['face']['lat'].sample(np.array([ch.ax, ch.chin - 2.])) * gain if 'face' in res else np.zeros(2)
    lat.d = t[..., None] * d
    return lat


def collar_top(ch):
    """首の左右の縁が、首より手前の服に初めて触れる高さ。触れなければ None"""
    k = [i for i in ch.groups['neck'] if i['show'] and not i['shadow']]; o = min(i['order'] for i in k); a = ch.group_image('neck')[..., 3] >= 128
    c = np.zeros((ch.h, ch.w, 4), np.float32)
    for i in ch.items:
        if i['show'] and not i['shadow'] and i['group'] is None and i['order'] > o:
            paste(c, i['pm'], i['x'], i['y'])
    m = cv2.dilate((c[..., 3] > .5).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    for yy in np.nonzero(a.any(1))[0]:
        x = np.nonzero(a[yy])[0]
        if m[yy, x[0]] or m[yy, x[-1]]:
            return float(yy)
    return None


def fit_neck(rig, i, whole):
    """首があごに付いて行く割合を、立ち絵に一番近くなるように選ぶ"""
    ch, k = rig.ch, rig.keys['yaw'][i]
    if whole is None or 'neck' not in k['groups'] or 'face' not in k['groups']:
        return
    x, y, w, h = ch.box('neck'); m = .5 * ch.R; c = [int(max(0, x - m)), int(max(0, ch.chin - .2 * ch.R)), int(min(ch.w, x + w + m)), int(min(ch.h, ch.chin + .9 * ch.R))]
    W = kf.premul(whole)[c[1]:c[3], c[0]:c[2]]; best = None
    for g in (0., .15, .3, .45, .6):
        rig.keys['yaw'][i]['groups']['neck']['lat'] = lat = neck_lattice(ch, k['groups'], g)
        e = np.minimum(np.abs(rig.render(k['angle'], crop=c)[..., :3] - W[..., :3]).max(-1), 60).mean()
        if best is None or e < best[0] - .02:
            best = (e, g, lat)
    k['groups']['neck']['lat'] = best[2]; k['groups']['neck']['gain'] = best[1]


def mirror_key(ch, key):
    """反対向き: 左右の部品を入れ替え、動きを左右反転して使う。絵は正面のまま曲げる"""
    out = {}
    for g in key['groups']:
        lat = lattice_for(ch, g); n = lat.nodes(); o = swap_side(g)
        s = key['groups'].get(o) or key['groups'][g]
        m = n.copy(); m[..., 0] = 2 * ch.ax - m[..., 0]
        d = s['lat'].sample(m); d[..., 0] *= -1; lat.d = d
        for _ in range(30):                                          # 左右で形が違う部品でも裏返らないように、ならす
            if lat.min_area() > .08:
                break
            lat.d = cv2.blur(lat.d, (3, 3), borderType=cv2.BORDER_REPLICATE)
        out[g] = dict(lat=lat, source='mirror', fit=s['fit'])
    return dict(angle=-key['angle'], groups=out)


# ------------------------------------------------------------------ 向き別の絵を部品に分ける
def bake(ch, key, parts):
    """向き別のまとまりの絵(前髪1枚など)を、正面と同じ部品(土台と束)に分ける。分け目は、正面の部品の濃さを曲げて写す"""
    out = {}
    for g, im in parts.items():
        if g not in key['groups']:
            continue
        im = kf.match_color(im, ch.group_image(g)) if CFG['match_color'] else im
        lat = key['groups'][g]['lat']; its = [i for i in ch.groups[g] if i['show'] and not i['shadow']]
        v, t = kf.grid_mesh(_pad(ch.box(g), .25, ch), CFG['mesh_step']); q = v + lat.sample(v)
        U = kf.raster(q, t, v, ch.w, ch.h)                           # 向き別の絵の画素 → 正面の位置
        if len(its) == 1:
            own = [np.ones((ch.h, ch.w), np.float32)]
        else:
            al = []
            for i in its:
                c = np.zeros((ch.h, ch.w, 4), np.float32); paste(c, i['pm'], i['x'], i['y']); al.append(c[..., 3])
            al = np.stack(al, -1); solid = al.max(-1) >= .5
            _, lb = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            ys, xs = np.nonzero(solid); tb = np.zeros((lb.max() + 1, len(its)), np.float32); tb[lb[ys, xs]] = al[ys, xs]
            al = np.where(solid[..., None], al, tb[lb])              # 正面の絵の外は、近い部品の物にする
            own = [np.nan_to_num(cv2.remap(al[..., k], np.nan_to_num(U[..., 0], nan=-9).astype(np.float32) - .5, np.nan_to_num(U[..., 1], nan=-9).astype(np.float32) - .5, cv2.INTER_LINEAR)) for k in range(len(its))]
        for i, o in zip(its, own):
            b = im.copy(); b[..., 3] = np.clip(im[..., 3] * o + .5, 0, 255).astype(np.uint8)
            if (b[..., 3] > 0).any():
                x, y, w, h = kf.alpha_box(b, thr=1)
                out[i['name']] = dict(x=int(x), y=int(y), img=b[y:y + h, x:x + w])
    return out


def borrow(rig, i, whole, only_seam=False):
    """端の向きの絵を、立ち絵(1枚)から補う。正面の絵を曲げただけでは足りない所だけを直した「向き別の絵」を部品ごとに作る。

    1. 髪どうしの境目: 前髪の太い輪郭が後ろ髪の上に弧で残るので、立ち絵の髪の筋で塗りつなぐ(後ろ髪は見える所全部、前髪・横髪は境目の近くだけ)
    2. すき間: 立ち絵では絵があるのに透ける所を、色と場所が一番近い部品の続きとして足す
    3. 出過ぎ: 立ち絵では隠れている所(奥の耳など)を、その奥に絵があって、その方が立ち絵に近い時だけ消す
    どれも色と位置だけで決め、合わない所は正面の絵のまま残す。0度の見た目と、途中の動きの測り方は変えない。"""
    ch, key = rig.ch, rig.keys['yaw'][i]; R = ch.R; y = key['angle']; hairy = lambda g: bool(g) and g.startswith('hair_')
    b = np.array([ch.box(g) for g in ch.groups if g != 'neck']); X0, Y0 = np.maximum(b[:, :2].min(0) - .5 * R, 0).astype(int)
    X1, Y1 = np.minimum((b[:, :2] + b[:, 2:]).max(0) + .5 * R, [ch.w, ch.h]).astype(int); H, Wd = Y1 - Y0, X1 - X0
    lay = {}; order = []                                             # 部品ごとの、端の向きでの絵
    for it, q, t, uv, pm, al in rig.layers(y, 0.):
        c = np.zeros((H, Wd, 4), np.float32); g = it['group'] if it['group'] in ch.groups else None
        kf.draw_mesh(c, q - [X0, Y0], t, uv, pm, al)
        if it['name'] in lay:
            kf.over(lay[it['name']][1], c); continue
        lay[it['name']] = [it, c, g]; order.append(it['name'])

    def stack(skip=None):
        c = np.zeros((H, Wd, 4), np.float32)
        for n in order:
            if n != skip:
                kf.over(c, lay[n][1])
        return c
    comp = stack(); top = np.full((H, Wd), -1)
    for k, n in enumerate(order):
        top[lay[n][1][..., 3] > .5] = k
    grp = np.array([lay[n][2] or '' for n in order] + ['']); tg = grp[top]
    W = whole[Y0:Y1, X0:X1].copy(); Wa = W[..., 3] >= 230
    pals = {}                                                        # 色の見本: 髪(まとめて1つ)、ほかはまとまりごと
    for g in ch.groups:
        if kind_of(g) not in ('eye', 'brow', 'mouth') and not g.startswith('hair_'):
            pals[g] = palette([ch.group_image(g)])
    main = [g for g in ch.groups if kind_of(g) in ('hair_front', 'hair_back')] or [g for g in ch.groups if hairy(g)]      # 横髪には、結ぶ筒やリボンの色が入っていることがある
    hp = palette([ch.group_image(g) for g in main]) if main else np.full((1, 3), 999., np.float32)
    dh = near_palette(hp, W); do = {g: near_palette(p, W) for g, p in pals.items()}; other = np.min(list(do.values()), 0) if do else np.full((H, Wd), 60.)
    hair = Wa & (dh < 12.) & (dh <= other + 3.); core = cv2.morphologyEx(hair.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    hair &= cv2.dilate(core, np.ones((7, 7), np.uint8)) > 0
    hair = cv2.morphologyEx(hair.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0; hair &= Wa & (dh < 16.)
    ishair = np.isin(tg, [g for g in ch.groups if hairy(g)]); both = ishair & hair
    if both.sum() > 200:                                             # 髪の色を、正面の絵の髪にそろえる
        L = cv2.cvtColor(W[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32); C = cv2.cvtColor(to_straight(comp)[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32)
        Lh = np.clip(L + (C[both].mean(0) - L[both].mean(0)), 0, 255).astype(np.uint8); Wh = cv2.cvtColor(Lh, cv2.COLOR_LAB2BGR).astype(np.float32)
    else:
        Wh = W[..., :3].astype(np.float32)
    dist = lambda m: cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
    ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    new = {n: lay[n][1].copy() for n in order if lay[n][2]}; touched = dict.fromkeys(new, 0)
    # 1. 髪どうしの境目
    back = np.isin(tg, [g for g in ch.groups if kind_of(g) == 'hair_back']); fore = ishair & ~back; k3 = np.ones((3, 3), np.uint8)
    seam = (cv2.dilate(back.astype(np.uint8), k3) > 0) & (cv2.dilate(fore.astype(np.uint8), k3) > 0) & both
    if seam.sum() > .3 * R:
        w0 = ss((dist(both) - 1.) / 3.); near = 1 - ss((dist(~seam) - .10 * R) / (.28 * R))
        for n in new:
            g = lay[n][2]
            if not hairy(g):
                continue
            mine = cv2.dilate((tg == g).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0      # 境目の下に少し潜る所まで同じ絵にして、輪郭が残らないように
            w = w0 * (1. if kind_of(g) == 'hair_back' else near) * mine; a = new[n][..., 3]
            touched[n] += int(((w > .1) & (a > .5)).sum()); new[n][..., :3] = new[n][..., :3] * (1 - w[..., None]) + Wh * (a * w)[..., None]
    # 1b. 正面では髪に隠れていた頭の肌(額の生え際より上)が、髪のずれで見える所: 髪の色で塗る
    if 'face' in ch.groups and any(map(hairy, ch.groups)):
        eyes = [ch.center(g) for g in ('eye_L', 'eye_R') if g in ch.groups]; line = (np.mean([e[1] for e in eyes]) if eyes else ch.chin - 1.1 * R) - 1.15 * R
        ys, xs = np.nonzero(tg == 'face'); p = inverse(rig, 'face', np.stack([xs + X0 + .5, ys + Y0 + .5], 1), y); hid = kf.grab((ch.visible('face') == 0).astype(np.float32), p) > .5
        k = hid & (p[:, 1] < line); m = np.zeros((H, Wd), np.uint8); m[ys[k], xs[k]] = 1; m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)); see = cv2.erode(ishair.astype(np.uint8), np.ones((7, 7), np.uint8))
        if m.sum() >= 30 and see.sum() > 200:
            C = to_straight(comp); col = cv2.GaussianBlur(kf._bleed(C[..., :3].astype(np.float32), see * 255), (0, 0), 2.); col = np.where((hair & (m > 0))[..., None], Wh, col)
            w = np.clip(cv2.GaussianBlur(cv2.dilate(m, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 1.), 0, 1)[..., None]
            for n in [n for n in new if lay[n][2] == 'face']:
                new[n][..., :3] = new[n][..., :3] * (1 - w) + col * w * new[n][..., 3:]; touched[n] += int(m.sum())
    el = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)); thick = max(2, int(round(.035 * R)))
    # 2. すき間
    gap = Wa & (comp[..., 3] < .5); shut = cv2.morphologyEx((comp[..., 3] >= .5).astype(np.uint8), cv2.MORPH_CLOSE, el(int(.12 * R))) > 0
    gap &= shut | (cv2.dilate(cv2.morphologyEx(gap.astype(np.uint8), cv2.MORPH_OPEN, el(thick)), el(2)) > 0)      # 囲まれた所と、太い所だけ(外の縁の細いずれは直さない)
    lab = {g: (hair if hairy(g) else (do[g] < 12.) & (do[g] <= dh + 3.)) for g in ch.groups if hairy(g) or (g in do and g not in ('neck', 'face'))}
    if gap.any() and not only_seam:
        ds = {g: dist(tg != g) for g in lab if (tg == g).any()}; big = 1e6
        cost = np.stack([np.where(lab[g], ds[g], ds[g] * 2 + 12.) for g in ds], -1) if ds else np.full((H, Wd, 1), big); who = cost.argmin(-1); gs = list(ds)
        gap &= (cost.min(-1) < .45 * R) & (dist(~(comp[..., 3] >= .5)) < .4 * R)
        for k, g in enumerate(gs):
            m = (gap & (who == k)).astype(np.uint8); nc, lb, st, _ = cv2.connectedComponentsWithStats(m); m[:] = 0
            touch = cv2.dilate((tg == g).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            for c in range(1, nc):
                if st[c, 4] >= 6 and touch[lb == c].any():
                    m[lb == c] = 1
            m = (cv2.morphologyEx(m, cv2.MORPH_CLOSE, el(2)) * (comp[..., 3] < .98)).astype(np.uint8); m = np.where(shut, m, cv2.morphologyEx(m, cv2.MORPH_OPEN, el(1)))      # 囲まれた細いすき間は残らず埋める
            if not m.any():
                continue
            names = [n for n in new if lay[n][2] == g]; d = [dist(new[n][..., 3] <= .5)[m > 0].mean() if (new[n][..., 3] > .5).any() else big for n in names]; n = names[int(np.argmin(d))]
            _, ix = cv2.distanceTransformWithLabels((m == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); ys, xs = np.nonzero(m)
            tb = np.zeros((ix.max() + 1, 3), np.float32); tb[ix[ys, xs]] = (Wh if hairy(g) else W[..., :3].astype(np.float32))[ys, xs]
            grow = cv2.dilate(m, np.ones((5, 5), np.uint8)) * (comp[..., 3] > .02) | m; al = np.clip(cv2.GaussianBlur(((grow > 0) & Wa).astype(np.float32), (0, 0), 1.) * 2 - .5, 0, 1)
            e = np.dstack([tb[ix] * al[..., None], al]); kf.over(e, new[n]); new[n] = e; touched[n] += int(m.sum())
    # 3. 出過ぎ
    Wp = kf.premul(W) * np.array([1, 1, 1, 255.], np.float32); f4 = lambda c: cv2.GaussianBlur(c * np.array([1, 1, 1, 255.], np.float32), (0, 0), 1.)
    Wb = cv2.GaussianBlur(Wp.astype(np.float32), (0, 0), 1.); e0 = np.abs(f4(comp) - Wb).max(-1)
    for n in new:
        g = lay[n][2]; me = top == order.index(n)
        if only_seam or kind_of(g) not in ('face', 'hair_back') or me.sum() < 50:
            continue
        own = hair if hairy(g) else do[g] < 9.
        rest = stack(n); m = (me & ~own & (e0 > 45) & (rest[..., 3] > .9) & (np.abs(f4(rest) - Wb).max(-1) < .5 * e0)).astype(np.uint8)      # 背景が見えてしまう所は消さない
        m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, el(2)), cv2.MORPH_OPEN, el(thick)); nc, lb, st, _ = cv2.connectedComponentsWithStats(m)
        rim = cv2.dilate((~me).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0; keep = np.zeros_like(m)
        for c in range(1, nc):
            if st[c, 4] >= max(30, .004 * R * R) and rim[lb == c].any():
                keep[lb == c] = 1
        if keep.any():                                               # 途中の向きでも、奥に同じ物が見える所だけ(ほかの物が透けて見えないように)
            keep &= steady(rig, i, n, g, [X0, Y0, X1, Y1], stack(n)); keep = cv2.morphologyEx(keep, cv2.MORPH_OPEN, el(max(1, thick - 1)))
        if keep.any():
            reach = cv2.dilate(keep, el(thick + 1)); keep = np.where((reach > 0) & (~me | (e0 > 30)), 1, keep); touched[n] += int(keep.sum())      # 縁まで
            sm = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 2.); new[n] *= 1 - np.clip((sm - .35) / .3, 0, 1)[..., None]
    out = {}
    for n, c in new.items():
        if touched[n] < 30:
            continue
        im = to_straight(c); im[im[..., 3] < 2] = 0
        if (im[..., 3] > 0).any():
            bx, by, bw, bh = kf.alpha_box(im, thr=1); out[n] = dict(x=int(bx + X0), y=int(by + Y0), img=im[by:by + bh, bx:bx + bw], **({} if n in rig.baked.get(('yaw', i), {}) else dict(mix=CFG['mix_same'])))
    return out


def inverse(rig, g, q, y, pitch=0.):
    """動いた後の位置 q → 正面での位置"""
    q = np.asarray(q, float); p = q.copy()
    for _ in range(24 if g else 0):
        p += (q - rig.move(g, p, y, pitch)) * .9
    return p


def uncovered(rig, y, cov=None, pitch=0., W=None):
    """この向きで「正面では絵に覆われていたのに、背景が見えている」画素。返り値: 印(H,W)と、足す時に続きを描くまとまり・その正面での位置

    背景が見えている画素ごとに、近くのまとまりを2つ選び、それぞれの動きを逆にたどって正面での位置を出す。どちらも正面では絵の中なら、
    重なっていた物が離れて開いたすき間。片方でも正面で背景なら、元からの背景(髪の束の間など)。
    見るのは肩の上(あごの下 0.6R)まで。羽や長い髪の先は、離れて背景が見えてよい。
    W = 端の向きの立ち絵の濃さ。端で立ち絵も背景の所は、本当に背景が見える所(リボンの羽の間など)なので数えない。"""
    ch = rig.ch; H, Wd = ch.h, ch.w; cov = covered(ch) if cov is None else cov; m = np.zeros((H, Wd), bool)
    b = np.array([ch.box(g) for g in ch.groups if g != 'neck']); X0, Y0 = np.maximum(b[:, :2].min(0) - .6 * ch.R, 0).astype(int)
    X1, Y1 = np.minimum((b[:, :2] + b[:, 2:]).max(0) + .6 * ch.R, [Wd, min(H, ch.chin + .6 * ch.R)]).astype(int); h, w = Y1 - Y0, X1 - X0; O = np.array([X0, Y0]); lab = {}; tot = np.zeros((h, w), np.float32)
    for it, q, t, uv, pm, al in rig.layers(y, pitch):
        if al <= 0:
            continue
        c = np.zeros((h, w, 4), np.float32); kf.draw_mesh(c, q - O, t, uv, pm, al); tot = 1 - (1 - tot) * (1 - c[..., 3])
        if al >= .5 and not it['name'].startswith('fill_'):
            g = it['group'] if it['group'] in ch.groups else ''; lab[g] = np.maximum(lab.get(g, 0), c[..., 3] / al)
    gs = [g for g in lab if (lab[g] > .5).any()]; far = .5 * ch.R; bg = tot < .5
    ds = np.stack([cv2.distanceTransform((lab[g] <= .5).astype(np.uint8), cv2.DIST_L2, 5) for g in gs], -1)
    ii = np.argsort(ds, -1)[..., :2]; cand = bg & (np.take_along_axis(ds, ii, -1)[..., 1] < far); ys, xs = np.nonzero(cand); n = len(ys)
    here = np.stack([xs + X0 + .5, ys + Y0 + .5], 1).astype(float); P = np.full((n, len(gs), 2), np.nan); two = ii[ys, xs]; near = ds[ys, xs] < .25 * ch.R; ok = np.ones(n, bool)

    def on(p):
        q = np.floor(np.where(np.isfinite(p), p, -9)).astype(int); z = (q >= 0).all(1) & (q[:, 0] < Wd) & (q[:, 1] < H)
        return z & cov[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, Wd - 1)]
    for k, g in enumerate(gs):
        z = np.nonzero(((two == k).any(1) | (near[:, k] & bool(g) & (kind_of(g) not in ('eye', 'brow', 'mouth')))) & ok)[0]
        if not len(z):
            continue
        p = inverse(rig, g, here[z], y, pitch)
        P[z, k] = p; ok[z] &= on(p)
    pp = [P[np.arange(n), two[:, j]] for j in (0, 1)]; ok &= np.isfinite(pp[0]).all(1) & np.isfinite(pp[1]).all(1)
    can = np.array([bool(g) and kind_of(g) not in ('eye', 'brow', 'mouth', 'face') for g in gs]); hr = np.array([g.startswith('hair_') for g in gs]); first = np.where(hr[two].any(1) & (W is not None), hr[two[:, 0]], can[two[:, 0]] | ~can[two[:, 1]])      # 髪・飾りの続きにする(肌の続きにはしない)
    who = np.where(first, two[:, 0], two[:, 1]); pos = np.where(first[:, None], pp[0], pp[1])
    if W is not None and y:
        W = cv2.erode(W, np.ones((3, 3), np.uint8)); ky = rig.pick('yaw', y)[0]
        for k, g in enumerate(gs):
            z = np.nonzero(ok & (who == k))[0]
            if len(z):
                ok[z] &= kf.grab(W, rig.move(g, pos[z].astype(float), rig.keys['yaw'][ky]['angle'], 0.) if g else pos[z]) > .5
    m[ys[ok] + Y0, xs[ok] + X0] = True
    return m, (np.array(gs, object)[who[ok]], pos[ok], ys[ok] + Y0, xs[ok] + X0)


def covered(ch):
    """正面で絵に覆われている所(縁の半透明は除く)"""
    c = np.zeros((ch.h, ch.w, 4), np.float32)
    for i in ch.items:
        if i['show']:
            paste(c, i['pm'], i['x'], i['y'])
    return c[..., 3] > .995


def fill(rig, i, whole, steps=10, over=3.):
    """重なっていた物(帽子と頭・リボンと頭・髪と首など)が離れて開くすき間を、一番奥に敷く「続きの絵」で埋める。

    正面で隠れている所にだけ描き、全部の部品の奥に置くので、0度の見た目は変わらない。色は、立ち絵にあればそこから、無ければその部品の内側の色。"""
    ch, key = rig.ch, rig.keys['yaw'][i]; cov = covered(ch); need = {}; rig.fills[i] = []; W = None if whole is None else kf.premul(whole)
    at = [key['angle'] * t for t in np.linspace(1. / steps, 1., steps)]; gap = [uncovered(rig, a, cov, W=None if W is None else W[..., 3])[1] for a in at]; bgs = [rig.render(a)[..., 3] < .5 for a in at]
    for r in range(3):                                               # 埋めた後にもう一度測り、残りを足す
        got = 0
        for a, (gs, pos, ys, xs) in zip(at, gap):
            al = np.zeros((ch.h, ch.w), np.float32)
            for f in rig.fills[i]:
                c = np.zeros((ch.h, ch.w, 4), np.float32); v, t = rig.mesh(f); kf.draw_mesh(c, rig.move(f['group'], v, a, 0.), t, v - np.array([f['x'], f['y']]), f['pm']); al = np.maximum(al, c[..., 3])
            left = al[ys, xs] < .9
            for g in set(gs[left]):
                if not g or kind_of(g) in ('eye', 'brow', 'mouth'):
                    continue
                q = pos[left & (gs == g)].astype(int); need.setdefault(g, np.zeros((ch.h, ch.w), np.uint8))[np.clip(q[:, 1], 0, ch.h - 1), np.clip(q[:, 0], 0, ch.w - 1)] = 1; got += len(q)
        if not got:
            break
        rig.fills[i] = [f for f in (_fill_image(rig, i, g, m, cov, W) for g, m in sorted(need.items())) if f]
    drop = 0                                                         # すき間の外へはみ出して見える方が多いかたまりは、敷かない(離れた所に色の点が浮かないように)
    for g, m in (need.items() if W is None else ()):
        n, lb = cv2.connectedComponents(cv2.dilate(m, np.ones((7, 7), np.uint8))); good, bad = np.zeros(n), np.zeros(n); y, x = np.nonzero(cv2.dilate(m, np.ones((5, 5), np.uint8)) * cov); p = np.stack([x + .5, y + .5], 1)
        for a, bg, (gs, pos, ys, xs) in zip(at, bgs, gap):
            q = rig.move(g, p, a, 0.); gm = np.zeros((ch.h, ch.w), np.uint8); gm[ys, xs] = 1; k = kf.grab(bg.astype(np.float32), q) > .5; z = kf.grab(cv2.dilate(gm, np.ones((5, 5), np.uint8)).astype(np.float32), q) > .5
            good += np.bincount(lb[y[k & z], x[k & z]], minlength=n); bad += np.bincount(lb[y[k & ~z], x[k & ~z]], minlength=n)
        off = np.nonzero(bad > over * good)[0]; m[np.isin(lb, off[off > 0])] = 0; drop += len(off)
    if drop and W is None:
        rig.fills[i] = [f for f in (_fill_image(rig, i, g, m, cov, W) for g, m in sorted(need.items()) if m.any()) if f]
    return rig.fills[i]


def open_gaps(rig, i, steps=10):
    """端まで steps 段の、開いたすき間の画素数(uncovered の数え方)"""
    cov = covered(rig.ch); w = rig.whole.get(i); w = None if w is None else w[..., 3].astype(np.float32) / 255
    return [int(uncovered(rig, rig.keys['yaw'][i]['angle'] * t, cov, W=w)[0].sum()) for t in np.linspace(1. / steps, 1., steps)]


def _fill_image(rig, i, g, m, cov, W):
    ch, key = rig.ch, rig.keys['yaw'][i]; r = max(2, int(round(.05 * ch.R)))
    m = cv2.morphologyEx(cv2.dilate(m, np.ones((3, 3), np.uint8)), cv2.MORPH_CLOSE, np.ones((2 * r + 1, 2 * r + 1), np.uint8)) * cov
    if m.sum() < 4:
        return None
    im = ch.group_image(g); inner = cv2.erode((im[..., 3] >= 230).astype(np.uint8), np.ones((7, 7), np.uint8))      # 輪郭の線の色ではなく、内側の色を広げる
    inner = inner if inner.sum() > 50 else (im[..., 3] >= 200).astype(np.uint8); src = im.copy(); src[..., 3] = inner * 255; col = cv2.GaussianBlur(kf._bleed(src[..., :3].astype(np.float32), src[..., 3]), (0, 0), 3.)
    if W is not None:                                                # 端の向きの立ち絵で、ここに見えている色
        v, t = kf.grid_mesh(_pad(ch.box(g), 1.2, ch), CFG['mesh_step']); y, x = np.nonzero(m); p = np.stack([x + .5, y + .5], 1); q = rig.move(g, p, key['angle'], 0.)
        a = rig.render(key['angle'])[..., 3]; s = kf.grab(W, q); e = kf.grab(a, q)
        k = (s[:, 3] > .95) & (e < .9); c2 = col.copy(); c2[y[k], x[k]] = s[k, :3]; w = np.zeros(m.shape, np.float32); w[y[k], x[k]] = 1.; w = cv2.erode(w, np.ones((2, 2), np.uint8)); w = cv2.GaussianBlur(w, (0, 0), .8)[..., None]; col = col * (1 - w) + c2 * w
    x, y, w, h = cv2.boundingRect(m); al = np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), .6) * 2, 0, 1) * cov
    img = np.dstack([np.clip(col, 0, 255), al * 255])[y:y + h, x:x + w].astype(np.uint8)
    return dict(name='fill_' + g, group=g, x=float(x), y=float(y), order=min(k['order'] for k in ch.items) - 10, n=-1, img=img, pm=kf.premul(img), show=True, shadow=False)


def steady(rig, i, name, g, roi, back, ts=(.6, .72, .86)):
    """端の向きの画素ごとに、途中の向きでも、部品 name の奥に見える色が変わらない所(0/1)"""
    ch, key = rig.ch, rig.keys['yaw'][i]; X0, Y0, X1, Y1 = roi; H, Wd = Y1 - Y0, X1 - X0; y = key['angle']; ok = np.ones((H, Wd), np.uint8)
    v, t = kf.grid_mesh(_pad(ch.box(g), .6, ch), CFG['mesh_step']); U = kf.raster(rig.move(g, v, y, 0.) - [X0, Y0], t, v, Wd, H); on = np.isfinite(U[..., 0]); p = U[on]
    B = cv2.GaussianBlur(back[..., :3], (0, 0), 1.5)[on]
    for r in ts:
        c = np.zeros((H, Wd, 4), np.float32)
        for it, q, t2, uv, pm, al in rig.layers(y * r, 0.):
            if it['name'] != name:
                kf.draw_mesh(c, q - [X0, Y0], t2, uv, pm, al)
        q = (rig.move(g, p, y * r, 0.) - [X0, Y0])
        s = kf.grab(cv2.GaussianBlur(c[..., :3], (0, 0), 1.5), q); ok[on] &= (np.abs(s - B).max(-1) < 60).astype(np.uint8)
    return ok


def _pad(b, r, ch):
    x, y, w, h = b; m = r * max(w, h) * .5
    return x - m, y - m, w + 2 * m, h + 2 * m


# ------------------------------------------------------------------ 描く(Unity の答え合わせ用)
class Rig:
    """keys: {'yaw': [キー(角度の小さい順)], 'pitch': [...]}。baked: {(軸, 番号): {部品: 絵}}"""

    def __init__(self, ch, keys, baked=None, orders=None):
        self.ch, self.keys, self.baked, self.orders = ch, keys, baked or {}, orders or {}
        self.whole = {}                                              # {キーの番号: 端の向きの立ち絵}
        self.fills = {}                                              # {キーの番号: [一番奥に敷く続きの絵]}
        self.cache = {}

    def pick(self, ax, angle):
        """使うキー(番号, 角度を端で止めた値, 端までの割合)"""
        best = None
        for i, k in enumerate(self.keys.get(ax, [])):
            if k['angle'] * angle > 0 and (best is None or abs(k['angle']) > abs(self.keys[ax][best]['angle'])):
                best = i
        if best is None:
            return None, 0., 0.
        lim = abs(self.keys[ax][best]['angle']); a = float(np.clip(angle, -lim, lim))
        return best, a, abs(a) / lim

    def move(self, g, p, yaw, pitch):
        """点 p(正面の位置)の、この向きでの位置"""
        d = np.zeros_like(p, float)
        for ax, ang in (('yaw', yaw), ('pitch', pitch)):
            i, a, _ = self.pick(ax, ang)
            if i is None or g not in self.keys[ax][i]['groups']:
                continue
            k = self.keys[ax][i]; dk = k['groups'][g]['lat'].sample(p)
            w, c = kf.turn_weights(a, k['angle'])
            if g == 'neck' or k.get('held'):                        # held: 髪の外の形を動かさないキー(onepic.py)
                c = 0.
            v = ax == 'pitch'; e = dk * w; j = 1 if v else 0
            e[..., j] += (p[..., j] - (self.ch.ay if v else self.ch.ax)) * c * (0 if v and g == 'neck' else 1)
            d += e
        return p + d

    def mesh(self, it):
        nm = it['name'] if it['name'][:5] != 'fill_' else id(it)
        if nm not in self.cache:
            h, w = it['img'].shape[:2]
            v, t = kf.grid_mesh((it['x'], it['y'], w, h), CFG['mesh_step'])
            self.cache[nm] = (v, cull(v, t, it['pm'][..., 3], it['x'], it['y']))
            self.keep = getattr(self, 'keep', []) + [it]             # id を使い回されないように
        return self.cache[nm]

    def mesh_b(self, it, b, key):
        k = ('b', it['name'], id(b))
        if k not in self.cache:
            v, t = kf.grid_mesh(_pad((it['x'], it['y'], it['img'].shape[1], it['img'].shape[0]), .3, self.ch), CFG['mesh_step'])
            uv = v + self.keys[key[0]][key[1]]['groups'][it['group']]['lat'].sample(v)
            pm = kf.premul(b['img']); self.cache[k] = (v, cull(uv, t, pm[..., 3], b['x'], b['y']), uv, pm)
        return self.cache[k]

    def layers(self, yaw, pitch):
        """描く順に (部品, 頂点, 三角形, 絵の中の位置, 絵, 濃さ)"""
        ky, ay, ty = self.pick('yaw', yaw); out = []
        sw = self.orders.get(ky, {}) if ky is not None else {}
        its = [(f['order'], -1, f, 1.) for f in self.fills.get(ky, [])] if ay else []
        for i in self.ch.items:                                     # 順が替わる物は、奥に描き始めてから、手前の絵を薄くして消す
            if not i['show']:
                continue
            o = sw.get(i['name'])
            if o is None or ty <= o['at']:
                its.append((i['order'], i['n'], i, 1.)); continue
            its.append((o['order'], i['n'], i, 1.))
            f = 1 - (ty - o['at']) / CFG['order_fade']
            if f > 0:
                its.append((i['order'], i['n'], i, f))
        for _, _, it, fade in sorted(its, key=lambda z: z[:2]):
            o = np.array([it['x'], it['y']]); v, t = self.mesh(it)
            q = self.move(it['group'], v, yaw, pitch) if it['group'] in self.ch.groups else v
            b = self.baked.get(('yaw', ky), {}).get(it['name']) if ky is not None else None
            if b is None:
                out.append((it, q, t, v - o, it['pm'], fade)); continue
            m0, m1 = b.get('mix') or CFG['mix']; s = np.clip((ty - m0) / (m1 - m0), 0, 1); s = float(s * s * (3 - 2 * s)); f = float(1 - np.clip((ty - m1) / CFG['fade'], 0, 1))
            if f > 0:
                out.append((it, q, t, v - o, it['pm'], fade * (f if s >= 1 else 1.)))
            if s > 0:
                vb, tb, uv, pm = self.mesh_b(it, b, ('yaw', ky))
                out.append((it, self.move(it['group'], vb, yaw, pitch), tb, uv - np.array([b['x'], b['y']]), pm, s * fade))
        return out

    def render(self, yaw, pitch=0., groups=None, crop=None):
        c = np.zeros((self.ch.h, self.ch.w, 4), np.float32)
        for it, q, t, uv, pm, al in self.layers(yaw, pitch):
            if groups is not None and it['group'] not in groups:
                continue
            if it['group'] is None or it['group'] not in self.ch.groups or (yaw == 0 and pitch == 0):
                paste(c, pm, it['x'], it['y']); continue
            kf.draw_mesh(c, q, t, uv, pm, al)
        return c if crop is None else c[crop[1]:crop[3], crop[0]:crop[2]]


def cull(v, t, alpha, ox, oy):
    """絵の無い升目を捨てる。v = 絵の上の位置(立ち絵の座標)"""
    h, w = alpha.shape
    ii = np.zeros((h + 1, w + 1)); ii[1:, 1:] = np.cumsum(np.cumsum(alpha > 0, 0), 1)
    p = v[t] - np.array([ox, oy]); a = np.floor(p.min(1) - 1).astype(int); b = np.ceil(p.max(1) + 1).astype(int)
    a = np.clip(a, 0, [w, h]); b = np.clip(b, 0, [w, h])
    n = ii[b[:, 1], b[:, 0]] - ii[a[:, 1], b[:, 0]] - ii[b[:, 1], a[:, 0]] + ii[a[:, 1], a[:, 0]]
    k = n > 0
    k = k.reshape(-1, 2).any(1).repeat(2)
    return t[k]


# ------------------------------------------------------------------ 描く順
def find_orders(rig, whole, i):
    """横髪・頭の後ろの飾りなどが、向いた先で奥へ回るか。今の順・目のすぐ奥・顔のすぐ奥・後ろ髪の奥 で描いて、立ち絵に一番近い順を選ぶ。

    替え始める所は、見た目の変化が一番小さい所。急に替わらないように、少しの間、元の順の絵を薄くしながら重ねる。"""
    ch, key = rig.ch, rig.keys['yaw'][i]; out = {}
    if whole is None or 'face' not in ch.groups:
        return out
    lo = lambda g: min(k['order'] for k in ch.groups[g] if k['show'])
    eye = [lo(g) for g in ('eye_L', 'eye_R') if g in ch.groups]      # 目のすぐ奥(顔の肌の手前) / 顔のすぐ奥 / 後ろ髪の奥
    top = ([min(eye)] if eye else []) + [lo('face')] + ([lo('hair_back')] if 'hair_back' in ch.groups else []); used = dict.fromkeys(top, 0); W = kf.premul(whole)

    def pic(y, extra):
        rig.orders[i] = {**out, **extra}; r = rig.render(y); rig.orders[i] = dict(out); return r
    gs = sorted((g for g in ch.groups if kind_of(g) in ('hair_side', 'other')), key=lambda g: -lo(g)); base = pic(key['angle'], {})
    for g in gs:                                                     # 手前のまとまりから。束と根元は離さず一緒に動かす
        its = [k for k in reversed(ch.items) if k['group'] == g and k['show'] and not k['shadow']]; best = None
        for u in top:
            if u >= lo(g):
                continue
            new = {k['name']: dict(order=u - 1 - used[u] - j, at=-1.) for j, k in enumerate(its)}      # 先に奥へ回した物の、さらに奥
            b = pic(key['angle'], new); m = np.abs(base - b).max(-1) > 16
            if m.sum() < 30:
                continue
            gain = np.abs(base - W)[m].mean() - np.abs(b - W)[m].mean()
            if gain * m.sum() > (best[0] if best else 0) and gain > .1 * np.abs(base - W)[m].mean():
                best = (gain * m.sum(), new, u, b)
        if best:
            used[best[2]] += len(its); base = best[3]; ts = np.linspace(.05, .75, 8)
            df = [np.abs(pic(key['angle'] * t, {}) - pic(key['angle'] * t, best[1])).sum() for t in ts]
            out.update({n: dict(order=v['order'], at=round(float(ts[int(np.argmin(df))]), 3)) for n, v in best[1].items()})
    rig.orders[i] = dict(out)
    return out


# ------------------------------------------------------------------ 検査
def check(rig, axis='yaw', steps=61):
    """網目の裏返り・飛び・穴を数える。値は report と試験で使う"""
    ch = rig.ch; res = {}
    for i, key in enumerate(rig.keys.get(axis, [])):
        lo = 9.; jump = 0.; ang = np.linspace(0, key['angle'], steps)
        for g, k in key['groups'].items():
            n = k['lat'].nodes().reshape(-1, 2); prev = n
            for a in ang[1:]:
                q = rig.move(g, n, *((a, 0.) if axis == 'yaw' else (0., a)))
                lo = min(lo, kf.tri_ratio(q.reshape(k['lat'].ny, k['lat'].nx, 2), k['lat'].step).min())
                jump = max(jump, float(np.linalg.norm(q - prev, axis=1).max())); prev = q
        res[round(key['angle'], 1)] = dict(min_area=round(float(lo), 3), max_step=round(jump, 2))
    return res


def holes(rig, yaw, pitch=0.):
    """頭の中に開いた穴(まわりを絵に囲まれた、透けている画素)の数。正面で元から透けている所は数えない"""
    a = rig.render(yaw, pitch)[..., 3]
    sil = (a > .5).astype(np.uint8); ff = np.pad(1 - sil, 1, constant_values=1)
    cv2.floodFill(ff, None, (0, 0), 2)
    n, lb, st, _ = cv2.connectedComponentsWithStats((ff[1:-1, 1:-1] == 1).astype(np.uint8))
    return int(st[1:, cv2.CC_STAT_AREA].sum()) if n > 1 else 0


# ------------------------------------------------------------------ 書き出し
def export(rig, out):
    """rig/generated/ へ書く。<まとまり>.<キー>.mesh.json と、Unity が読む faceturn.json、分けた絵"""
    out = Path(out); out.mkdir(parents=True, exist_ok=True); ch = rig.ch
    for p in out.glob('*.png'):                                      # 前に作った向き別の絵は作り直す
        if re.search(r'\.(yaw|pitch)[+-]\d+$', p.stem):
            p.unlink()
    doc = dict(schema=SCHEMA, canvas=[ch.w, ch.h], axisX=round(ch.ax, 3), axisY=round(ch.ay, 3), radius=round(float(ch.R), 3),
               mix=list(CFG['mix']), fade=CFG['fade'], orderFade=CFG['order_fade'], keys=[], parts=[dict(name=i['name'], group=i['group'], order=i['order'], x=i['x'], y=i['y'], w=i['img'].shape[1], h=i['img'].shape[0])
                                                                            for i in ch.items if i['group'] in ch.groups])
    for ax in ('yaw', 'pitch'):
        for n, k in enumerate(rig.keys.get(ax, [])):
            name = f'{ax}{round(k["angle"]):+d}'; gs = []
            for g, v in k['groups'].items():
                L = v['lat']
                d = dict(group=g, source=v['source'], hit=v['fit']['hit'], err=v['fit']['err'], x0=round(L.x0, 3), y0=round(L.y0, 3), step=round(L.step, 4), nx=L.nx, ny=L.ny,
                         d=[round(float(z), 3) for z in L.d.reshape(-1)])
                gs.append(d)
                if not k.get('held'):                                 # 絵1枚から作る物(onepic.py)は faceturn.json だけで足りる
                    (out / f'{g}.{name}.mesh.json').write_text(json.dumps(dict(schema=SCHEMA, key=name, at=round(k['angle'], 2), axis=ax, **d), ensure_ascii=False), 'utf-8')
            imgs = []
            for p, b in rig.baked.get((ax, n), {}).items():
                kf.imwrite(out / f'{p}.{name}.png', b['img']); imgs.append(dict(name=p, png=f'{p}.{name}', x=b['x'], y=b['y'], w=b['img'].shape[1], h=b['img'].shape[0], **(dict(mixFrom=b['mix'][0], mixTo=b['mix'][1]) if b.get('mix') else {})))
            fl = []
            for f in rig.fills.get(n, []) if ax == 'yaw' else []:
                kf.imwrite(out / f'{f["name"]}.{name}.png', f['img']); fl.append(dict(name=f['name'], group=f['group'], png=f'{f["name"]}.{name}', order=f['order'], x=f['x'], y=f['y'], w=f['img'].shape[1], h=f['img'].shape[0]))
            doc['keys'].append(dict(name=name, axis=ax, at=round(k['angle'], 3), mirrored=k.get('mirrored', False), held=k.get('held', False), groups=gs, images=imgs, fills=fl, orders=[dict(name=g, **o) for g, o in rig.orders.get(n, {}).items()] if ax == 'yaw' else []))
    (out / 'faceturn.json').write_text(json.dumps(doc, ensure_ascii=False), 'utf-8')
    return doc


def symmetric(ch):
    """頭の絵が左右でどれだけ同じか(0〜1)。片側だけの飾りがあるキャラでは、左右を入れ替えた立ち絵を、飾りの直しには使わない"""
    c = Rig(ch, {}).render(0.); b = np.array([ch.box(g) for g in ch.groups if g != 'neck']); y0, y1 = int(max(0, b[:, 1].min())), int(ch.chin); r = int(min(ch.ax, ch.w - ch.ax, 2.5 * ch.R)); x = int(round(ch.ax))
    a = cv2.GaussianBlur(c[y0:y1, x - r:x + r] * np.array([1, 1, 1, 255.], np.float32), (0, 0), 3.); k = np.maximum(a[..., 3], a[:, ::-1, 3]) > 128
    return float((np.abs(a - a[:, ::-1]).max(-1) < 60)[k].mean())


def fix(rig, i, whole, log=print):
    """borrow の結果を、向き別の絵として加える"""
    odd = rig.keys['yaw'][i].get('mirrored') and symmetric(rig.ch) < .8; rig.whole[i] = None if odd else whole
    if CFG['borrow']:
        b = borrow(rig, i, whole, odd); rig.baked[('yaw', i)] = {**rig.baked.get(('yaw', i), {}), **b}; rig.cache.clear(); f = fill(rig, i, rig.whole[i])
        log(f'  {rig.keys["yaw"][i]["angle"]:+.1f}度: 立ち絵から補った部品 {" ".join(sorted(b)) or "なし"}  奥に敷く絵 {" ".join(z["name"] for z in f) or "なし"}')


def make(ch, src, log=print, mirror=True):
    """src: {'yaw+30': {'whole': RGBA, 'hair_front': RGBA, ...}, ...}。返り値 Rig(素材が無ければ keys は空)"""
    keys = dict(yaw=[], pitch=[]); inp = dict(yaw=[], pitch=[])
    for name, d in sorted(src.items()):
        m = re.match(r'(yaw|pitch)([+-])\d+', name)
        if not m or not d:
            continue
        log(f' {name}'); parts = {g: v for g, v in d.items() if g != 'whole' and g in ch.groups}
        keys[m[1]].append(measure(ch, d.get('whole'), parts, 1 if m[2] == '+' else -1, m[1] == 'pitch', log)); inp[m[1]].append((d.get('whole'), parts))
    rig = Rig(ch, keys)
    for ax in ('yaw', 'pitch'):
        for i, (w, p) in enumerate(inp[ax]):
            rig.baked[(ax, i)] = bake(ch, keys[ax][i], p) if ax == 'yaw' else {}
            if ax == 'yaw':
                rig.orders[i] = find_orders(rig, w, i)
                if w is not None:
                    fit_neck(rig, i, w); fix(rig, i, w, log)
    if mirror and len(keys['yaw']) == 1:
        k = mirror_key(ch, keys['yaw'][0]); k['mirrored'] = True; keys['yaw'].append(k)
        rig.orders[1] = {swap_side(g): v for g, v in rig.orders[0].items() if swap_side(g) in {i['name'] for i in ch.items}}
        log(f'  反対向き {k["angle"]:+.1f}度: 絵が無いので、左右を入れ替えた動きを使う')
        w = inp['yaw'][0][0]
        if 'neck' in k['groups']:
            k['groups']['neck']['lat'] = neck_lattice(ch, k['groups'], keys['yaw'][0]['groups']['neck'].get('gain', .55))
        if w is not None:                                            # 立ち絵も左右を入れ替えて、同じ直しをする
            x = 2 * ch.ax - np.arange(ch.w, dtype=np.float32) - 1; mx, my = np.meshgrid(x.astype(np.float32), np.arange(ch.h, dtype=np.float32))
            fix(rig, 1, cv2.remap(w, mx, my, cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0)), log)
    return rig


def install(ch, gen, unity):
    """Unity のプロジェクトの Assets/LD/<名前>/ へ入れる(メニュー LD > 17 が読む)"""
    spec = ch.dir / 'spec.json'; name = json.loads(spec.read_text('utf-8-sig')).get('name') if spec.exists() else None
    dst = Path(unity) / 'Assets/LD' / (name or ch.dir.name)
    if not dst.exists():
        raise SystemExit(f'先に ld.py install で {ch.dir.name} を入れてください: {dst}')
    (dst / 'Layout/ld_faceturn.json').write_text((Path(gen) / 'faceturn.json').read_text('utf-8'), 'utf-8')
    for k in json.loads((Path(gen) / 'faceturn.json').read_text('utf-8'))['keys']:
        for i in k['images'] + k.get('fills', []):
            (dst / 'Parts' / (i['png'] + '.png')).write_bytes((Path(gen) / (i['png'] + '.png')).read_bytes())


def load_sources(ch):
    src = {}
    for p in sorted((ch.dir / 'rig/parts').glob('*/*.png')):
        if re.match(r'(yaw|pitch)[+-]\d+$', p.stem):
            im = key_green(kf.imread(p))
            if im.shape[:2] != (ch.h, ch.w):
                im = cv2.resize(im, (ch.w, ch.h), interpolation=cv2.INTER_AREA)
            src.setdefault(p.stem, {})[p.parent.name] = im
    return src


def sheet(rig, n=11, crop=None, scale=1., pitch=False, lo=None, hi=None):
    """連続画像(左端=左向き … 右端=右向き)"""
    ch = rig.ch; A = [k['angle'] for k in rig.keys['pitch' if pitch else 'yaw']]
    lo = min(A + [0]) if lo is None else lo; hi = max(A + [0]) if hi is None else hi
    if crop is None:
        r = ch.R * 2.1; crop = [int(max(0, ch.ax - r)), int(max(0, ch.chin - 3.1 * ch.R)), int(min(ch.w, ch.ax + r)), int(min(ch.h, ch.chin + .9 * ch.R))]
    out = []
    for a in np.linspace(lo, hi, n):
        c = rig.render(*((0., a) if pitch else (a, 0.)), crop=crop)
        im = np.clip((c[..., :3] + (1 - c[..., 3:]) * np.array([.86, .78, .70])[None, None]) * 255 if c[..., :3].max() <= 1.01 else c[..., :3] + (1 - c[..., 3:]) * np.array([220, 200, 178.]), 0, 255).astype(np.uint8)
        out.append(cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1 else im)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('char'); ap.add_argument('--sheet'); ap.add_argument('--install', help='Unity プロジェクトのフォルダ')
    a = ap.parse_args(); ch = Char(a.char); src = load_sources(ch); out = ch.dir / 'rig/generated'
    if not src:
        print(f'{ch.dir.name}: 向きの違う絵が無いので、今の動き(10〜15度)のまま。要る絵: rig/parts/whole/yaw+30.png(依頼 V00)')
        return
    rig = make(ch, src); export(rig, out); c = check(rig)
    print('  裏返りの最小の面積・1段の最大の動き:', c)
    print('  穴:', {round(k['angle'], 1): holes(rig, k['angle']) for k in rig.keys['yaw']})
    if a.install:
        install(ch, out, a.install)
    if a.sheet:
        kf.imwrite(a.sheet, np.hstack(sheet(rig)))


if __name__ == '__main__':
    main()
