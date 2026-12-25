"""脚を体の絵から分けて、1本ずつの部品にする(LD_claude/Rig/legs/README.md)。

  python -m rig.legs <キャラのフォルダ> [--parts <Layout と Parts のあるフォルダ>] [--rig <rig フォルダ>] [--sleeve 色] [--unity <Unityプロジェクト>]      (ld/ の中で)

キャラ名で分ける処理は無い。どのキャラも、絵の形だけで次のどれかに分かれる:
  skirt  体とスカートが別の絵。脚は「左右が1つにつながる所」のすぐ下で切り、体とスカートの間に置く
  hem    服と脚が1枚の絵。裾の線で切り、脚は体の絵の後ろに置く
  cloth  ズボンなど、脚が服ごと胴へ続く絵。付け根の少し上から切り、胴の絵の前に置く(付け根は体に留まる)
  bare   脚の付け根がスリットなどから見えている脚。切り口が見えてしまうので、股関節は動かさない(膝から先だけ)
付け根は、服の下へ差し込む「内側の衣装の筒」(色は1色、丸い端)を足して隠す。筒は立ち姿では必ず服の下に全部隠れる大きさにする。
  太ももの付け根より上の体は、描き足しも、切り出しもしない。

出力 rig/generated/legs/:  leg_L.png・leg_R.png(L/R は画面の左右)、body_rest.png(脚を除いた体)、legs.json
座標は元絵の画素(y 下向き)。角度は人の動きの向きの度(bones.py)。
"""
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rig import bones as B   # noqa: E402
from rig import hinge as H   # noqa: E402
from rig import neckspine as N   # noqa: E402
from rig.solver import HIP_SIDE, KNEE_SIDE   # noqa: E402

VERSION = 1
SLEEVE = '#2f3038'      # 内側の衣装の筒の標準の色(スパッツの濃い灰)
SIDES = {'L': 'Right', 'R': 'Left'}     # 画面の左右 → 骨の左右(キャラ本人)。store.py の SIDE と同じ
BELOW_JOIN = .30        # 左右がつながる所から、太ももの太さのこの倍だけ下で切る(付け根の体を脚に入れない)
OVERLAP = .22           # 筒が脚に重なる長さ(太さの倍)
THIN = .5              # これより濃い絵なら、少し透けていても隠れているとみなす(筒は服の色にする)
COVERED = .97           # 切り口がこの割合より隠れていれば、服の下とみなす


# ================================================================ 絵の読み込み
class Layers:
    """組み立てた部品(rough_layout.json と Parts)。絵はそれぞれ元の大きさのまま、置く所を持つ"""

    def __init__(self, folder):
        self.folder = folder
        lay = json.load(open(os.path.join(folder, 'Layout', 'rough_layout.json'), encoding='utf-8-sig'))
        self.W, self.H, self.items, self.layout = int(lay['canvasW']), int(lay['canvasH']), [], lay
        for it in sorted(lay['items'], key=lambda i: i['order']):
            if not it.get('active', True):
                continue
            p = os.path.join(folder, 'Parts', it['png'] + '.png')
            if not os.path.exists(p):
                continue
            im = Image.open(p).convert('RGBA')
            s = float(it.get('scale', 1) or 1)
            if s != 1:
                im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
            if it.get('flip'):
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            self.items.append(dict(name=it['name'], order=it['order'], parent=it.get('parent'), im=np.asarray(im), x=int(round(it['x'])), y=int(round(it['y'])), flip=bool(it.get('flip'))))

    def get(self, name):
        return next((i for i in self.items if i['name'] == name), None)

    def canvas(self, it):
        """1枚を全体の大きさに置いた絵(uint8 RGBA)"""
        C = np.zeros((self.H, self.W, 4), np.uint8)
        im, x, y = it['im'], it['x'], it['y']
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + im.shape[1], self.W), min(y + im.shape[0], self.H)
        if x1 > x0 and y1 > y0:
            C[y0:y1, x0:x1] = im[y0 - y:y1 - y, x0 - x:x1 - x]
        return C

    def cover(self, above):
        """描く順が above より手前の絵が、どれだけ隠すか(0〜1)"""
        t = np.ones((self.H, self.W), np.float32)
        for it in self.items:
            if it['order'] > above:
                t *= 1 - self.canvas(it)[..., 3] / 255.
        return 1 - t


# ================================================================ 形を調べる
def runs(row):
    d = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(np.int8), [0]])))
    return d.reshape(-1, 2)


def _near(rs, x, half):
    """x に一番近い連なり(離れ過ぎなら None)"""
    if not len(rs):
        return None
    d = np.maximum(np.maximum(rs[:, 0] - x, x - rs[:, 1] + 1), 0)
    i = int(np.argmin(d))
    return rs[i] if d[i] <= half else None


def trace(mask, line, y0, y1):
    """脚の外形を、膝(y0)から上へ y1 までたどる。line(y): 骨の x。行ごとの (y, 左端, 右端)"""
    out, prev = [], None
    for y in range(int(y0), int(y1), -1):
        rs = runs(mask[y])
        r = _near(rs, line(y) if prev is None else (prev[0] + prev[1]) / 2, 40 if prev is None else (prev[1] - prev[0]) * .25)
        if r is None:
            break
        out.append((y, int(r[0]), int(r[1])))
        prev = r
    return np.array(out)


def find_top(mask, sk, W, Hc):
    """脚の一番上を決める。戻り値: 行の番号と理由('flat' 絵の端・'join' 左右がつながる・'hem' 裾)、左右の外形"""
    T = {}
    for s, side in SIDES.items():
        hip, kn = np.array(sk[side + 'UpperLeg'].head), np.array(sk[side + 'LowerLeg'].head)
        yk = min(kn[1], Hc - 3)
        f = lambda y, a=hip, b=kn: a[0] + (b[0] - a[0]) * np.clip((y - a[1]) / max(b[1] - a[1], 1), 0, 1.2)   # noqa: E731
        T[s] = trace(mask, f, yk, max(hip[1] - 40, 0))
    if not len(T['L']) or not len(T['R']):
        return None
    L = {int(y): (a, b) for y, a, b in T['L']}
    R = {int(y): (a, b) for y, a, b in T['R']}
    res = {}
    for s, me, other in (('L', L, R), ('R', R, L)):
        ys = sorted(me, reverse=True)
        why, top = 'flat', ys[-1]
        w0 = np.median([me[y][1] - me[y][0] for y in ys[:max(8, len(ys) // 6)]])
        deep, at = None, None
        for i, y in enumerate(ys):
            a, b = me[y]
            q = me.get(y + 6)
            if q is not None and i > 6:
                w = q[1] - q[0]
                out = (q[0] - a) if s == 'L' else (b - q[1])     # 外側の縁が急に外へ出たか
                if out > .2 * w:
                    # 6行の間のどこで出たか
                    yy = y
                    while yy + 1 in me and ((me[yy + 1][0] - a) if s == 'L' else (b - me[yy + 1][1])) < .1 * w:
                        yy += 1
                    why, top = 'hem', yy + 1
                    break
            # 内側の縁が、一番内側まで来た後で外へ戻る所 = 太ももの付け根
            inner = b if s == 'L' else -a
            if deep is None or inner >= deep or y > ys[0] - .8 * w0:
                deep, at = inner, y
            elif deep - inner > .12 * (b - a) and at - y < 1.2 * w0:
                why, top = 'join', at
                break
            elif at - y >= 1.2 * w0:
                deep, at = inner, y
            # 内側の縁が急に動く所 = 太ももの付け根(左右が離れて描かれた脚。付け根の丸みや股の線)
            p = me.get(y + 8)
            if p is not None and i > 8:
                move = (b - p[1]) if s == 'L' else (p[0] - a)
                if abs(move) > .13 * (p[1] - p[0]):
                    why, top = 'join', y + 8
                    break
            if y in other and other[y][0] == a and other[y][1] == b:
                why, top = 'join', y + 1
                break
        # hem: 内側の縁や両脚の間が先にふさがっても、近くで外側が出るなら裾とみなす
        if why == 'join':
            for y in range(top, max(top - int(.5 * w0), 0), -1):
                q, p = me.get(y + 6), me.get(y)
                if q and p and ((q[0] - p[0]) if s == 'L' else (p[1] - q[1])) > .2 * w0:
                    why = 'hem'
                    break
        if why == 'flat':        # 切り口が弓なりの時は、幅がそろう所まで下げる
            while top + 21 in me and me[top][1] - me[top][0] < .85 * (me[top + 20][1] - me[top + 20][0]):
                top += 1
        res[s] = dict(top=int(top), why=why, rows=me, width=float(w0))
    return res


def lab(rgb):
    import cv2
    return cv2.cvtColor((rgb[..., :3].astype(np.float32) / 255.), cv2.COLOR_RGB2LAB)


def leg_region(im, mask, info, sk, s):
    """切る行から下の、この脚の画素。裾で切る時は、裾の飾りの間から見えている肌も上へ足す"""
    side, other = SIDES[s], SIDES['R' if s == 'L' else 'L']
    top, hh, ww = info[s]['cut'], *mask.shape
    low = mask.copy()
    low[:min(info['L']['cut'], info['R']['cut'])] = False
    lb, n = ndi.label(low)

    def dist(name):
        pts = [sk[name + b].head for b in ('UpperLeg', 'LowerLeg', 'Foot')] + [sk[name + 'Foot'].tail]
        yy, xx = np.nonzero(low)
        P = np.stack([xx, yy], 1).astype(float)
        d = np.full(len(P), np.inf)
        for a, b in zip(pts[:-1], pts[1:]):
            a, v = np.array(a, float), np.subtract(b, a)
            t = np.clip(((P - a) @ v) / max(v @ v, 1e-6), 0, 1)
            d = np.minimum(d, np.hypot(*(P - a - t[:, None] * v).T))
        return yy, xx, d
    yy, xx, d1 = dist(side)
    d2 = dist(other)[2]
    mine = np.zeros_like(low)
    lab_id = lb[yy, xx]
    near = d1 <= d2
    cnt = np.bincount(lab_id, near, n + 1) / np.maximum(np.bincount(lab_id, minlength=n + 1), 1)
    wmax = info[s]['width'] * 1.6
    dmin = ndi.minimum(d1, lab_id, np.arange(n + 1)) if len(d1) else np.zeros(n + 1)
    # かたまりごとに片方の脚の物(両脚がつながっている時だけ、近い方の骨へ分ける)
    keep = np.where(cnt[lab_id] > .9, True, np.where(cnt[lab_id] < .1, False, near)) & (dmin[lab_id] < wmax)
    mine[yy[keep], xx[keep]] = True
    mine[:top] = False
    if info[s]['why'] == 'hem':
        w = info[s]['width']
        L = lab(im)
        a, b = info[s]['rows'][top]
        y0, y1 = top + int(.30 * w), min(top + int(.95 * w), hh)
        core = ndi.binary_erosion(mine, iterations=3)
        core[:y0] = core[y1:] = False
        if not core.any():
            return mine
        c = np.median(L[core], 0)
        spread = np.median(np.abs(L[core] - c), 0)
        tol = np.maximum([9, 5, 7], 4 * spread)
        like = (np.abs(L - c) / tol <= 1).all(-1) & mask
        like[:max(top - int(1.0 * w), 0)] = False
        like[:, :max(a - int(.12 * w), 0)] = like[:, b + int(.12 * w):] = False
        like[y0:] = mine[y0:]
        like = ndi.binary_opening(like, iterations=2) | (like & (np.arange(hh)[:, None] >= y0))
        # 裾の線で囲まれた肌(影で色が変わっていても、線を越えない所まで)。線の切れ目から服へ漏れた時は、上の色での見分けだけにする
        ink = L[..., 0] < c[0] - 32
        free = mask & ~ink
        free[:max(top - int(1.0 * w), 0)] = False
        free[:, :max(a - int(.3 * w), 0)] = free[:, b + int(.3 * w):] = False
        thick = ndi.binary_erosion(free)
        lb3, _ = ndi.label(thick)
        ids = np.unique(lb3[core & thick])
        inside = ndi.binary_dilation(np.isin(lb3, ids[ids > 0]), iterations=2) & free
        # 裾の線のにじみ(すぐ下の肌より暗い、上の縁の画素)は、裾の側に残す
        near_top = inside & ~ndi.binary_erosion(inside, np.ones((7, 1), bool)) & np.roll(inside, -4, 0)
        inside &= ~(near_top & (L[..., 0] < np.roll(L[..., 0], -4, 0) - 4))
        inside = ndi.binary_opening(inside, np.ones((3, 3), bool))
        rows_in = np.flatnonzero(inside.any(1))
        if len(rows_in) and rows_in[0] > top - .6 * w:
            like |= inside
            like[y0:] = mine[y0:]
        lb2, _ = ndi.label(like)
        ids = np.unique(lb2[core])
        skin = np.isin(lb2, ids[ids > 0])
        # 肌のすぐ横の輪郭線(外側と内側の縁)も脚の物にする
        side_line = ndi.binary_dilation(skin, np.ones((1, 9), bool)) & mask & ~like
        out_edge = ndi.binary_dilation(~mask, np.ones((1, 7), bool))
        side_line &= out_edge & (np.arange(hh)[:, None] >= int(np.flatnonzero(skin.any(1))[0]) + 2) & (np.arange(hh)[:, None] < y0)
        mine = skin | side_line
    return mine


def capsule(win, p, q, rp, rq):
    """p から q への、半径が rp → rq と変わる筒(両端は丸い)の濃さ(ふち1画素はなめらか)と、軸からの横の割合。win: 計算する範囲(y0,y1,x0,x1)"""
    yy, xx = np.mgrid[win[0]:win[1], win[2]:win[3]].astype(np.float32)
    p, q = np.asarray(p, float), np.asarray(q, float)
    v = q - p
    t = np.clip(((xx - p[0]) * v[0] + (yy - p[1]) * v[1]) / max(v @ v, 1e-6), 0, 1)
    dx, dy = xx - p[0] - t * v[0], yy - p[1] - t * v[1]
    r = rp + (rq - rp) * t
    d = np.hypot(dx, dy)
    cr = (dx * v[1] - dy * v[0]) / max(np.hypot(*v), 1e-6) / np.maximum(r, 1e-6)
    return np.clip(r - d + .5, 0, 1), np.clip(cr, -1, 1), r - d


def hexrgb(s):
    s = s.lstrip('#')
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], float)


def make(ls, sk, sleeve=SLEEVE):
    """脚を分ける。戻り値: dict(legs={L,R}, rest=体の残り(RGBA), order, notes)。脚が無ければ None"""
    body = ls.get('body')
    if body is None:
        return None
    names = {b.name for b in sk.bones}
    if not all(side + b in names for side in SIDES.values() for b in ('UpperLeg', 'LowerLeg', 'Foot')):
        return None
    im = ls.canvas(body)
    al = im[..., 3]
    mask = al > 127
    info = find_top(mask, sk, ls.W, ls.H)
    if info is None:
        return None
    cover = ls.cover(body['order'])
    out = dict(legs={}, notes=[], order=body['order'])
    # 切る行: つながる所からは少し下。絵の端・裾はそのまま
    for s in 'LR':
        i = info[s]
        i['cut'] = i['top'] + (int(round(BELOW_JOIN * i['width'])) if i['why'] == 'join' else 0)
    for s in 'LR':
        i = info[s]
        a, b = i['rows'].get(i['cut'], i['rows'][min(i['rows'], key=lambda y: abs(y - i['cut']))])
        c = cover[i['cut']:i['cut'] + 3, a:b]
        i['covered'] = float((c > .9).mean()) if c.size else 0.
        i['thin'] = i['covered'] < COVERED and c.size > 0 and float((c > THIN).mean()) >= COVERED   # 少し透けた服に隠れている
        if i['thin']:
            i['covered'] = float((c > THIN).mean())
        if i['why'] == 'hem':
            i['mode'] = 'hem'
        elif i['covered'] >= COVERED:
            i['mode'] = 'skirt'
        elif i['why'] == 'join' and i['covered'] < .05:
            i['mode'] = 'cloth'
        else:
            i['mode'] = 'bare'
    modes = {info[s]['mode'] for s in 'LR'}
    if 'cloth' in modes and modes != {'cloth'}:
        for s in 'LR':
            info[s]['mode'] = 'bare' if info[s]['mode'] == 'cloth' else info[s]['mode']
    region = {s: leg_region(im, mask, info, sk, s) for s in 'LR'}
    region['R'] &= ~region['L']
    rest = im.copy()
    grow = {}
    for s in 'LR':
        # ふちの半透明の画素も、近い脚の物にする
        g = ndi.binary_dilation(region[s], iterations=2) & (al > 0) & ~mask
        grow[s] = region[s] | g
    grow['R'] &= ~grow['L']
    for s in 'LR':
        out['legs'][s] = one(ls, im, info[s], grow[s], sk, s, cover, sleeve, out['notes'])
    for s in 'LR':
        g = out['legs'][s]
        g['still'] = g['mode'] == 'bare' and not (g['inside'][1] and g['inside'][2])
        if g['still']:                    # 付け根が見えていて、膝も絵の外: 動かす所が無いので体に残す
            continue
        e = grow[s].copy()
        if g['mode'] == 'bare':           # 切り口がそのまま見えるので、体の側にも重なりを残して継ぎ目を出さない
            e[:int(info[s]['cut'] + .6 * info[s]['width'])] = False
        rest[e] = 0
    if modes == {'cloth'}:
        rest = im.copy()     # 下で脚ごとに引く
        for s in 'LR':
            rest[out['legs'][s].pop('erase')] = 0
    out['rest'] = rest
    out['info'] = {s: {k: v for k, v in info[s].items() if k != 'rows'} for s in 'LR'}
    return out


def one(ls, im, i, reg, sk, s, cover, sleeve, notes):
    side = SIDES[s]
    hip, knee, foot = (np.array(sk[side + b].head, float) for b in ('UpperLeg', 'LowerLeg', 'Foot'))
    tip = np.array(sk[side + 'Foot'].tail, float)
    leg = im.copy()
    leg[~reg] = 0
    w, cut = i['width'], i['cut']
    ys = np.flatnonzero((leg[..., 3] > 127).any(1))
    top = int(ys[0])
    jp = '画面の左の脚' if s == 'L' else '画面の右の脚'
    o = dict(side=s, mode=i['mode'], hip=hip, knee=knee, foot=foot, tip=tip, cut=cut, sleeve=None)
    if i['mode'] == 'hem':       # 裾の飾りの切れ込みより下の、幅がそろった所から測る
        full = [(y, np.count_nonzero(leg[y, :, 3] > 127)) for y in range(top, min(top + int(.8 * w), ls.H - 1))]
        big = np.median([n for _, n in full]) if full else 0
        cut = next((y for y, n in full if n >= .95 * big), cut)
    a = np.flatnonzero(leg[min(cut + 4, ls.H - 1), :, 3] > 127)
    ca = (a[0] + a[-1] + 1) / 2 if len(a) else hip[0]
    wt = float(a[-1] + 1 - a[0]) if len(a) else w
    if i['mode'] in ('skirt', 'hem'):
        # 太ももの向き(切り口から下の真ん中の線)
        rows = [(y, np.flatnonzero(leg[y, :, 3] > 127)) for y in range(cut + 4, min(cut + int(1.2 * w), ls.H - 2), 3)]
        C = np.array([(y, (r[0] + r[-1] + 1) / 2, r[-1] + 1 - r[0]) for y, r in rows if len(r)])
        k = np.polyfit(C[:, 0], C[:, 1], 1)[0] if len(C) > 4 else 0.
        kw = np.clip(np.polyfit(C[:, 0], C[:, 2], 1)[0], -.35, .35) if len(C) > 4 else 0.
        # 隠す絵(skirt: 手前の絵、hem: 体の残り)
        hide = cover.copy()
        if i['mode'] == 'hem':
            r = im[..., 3] / 255. * ~reg
            hide = 1 - (1 - hide) * (1 - r)
        hid = hide > (THIN if i['thin'] else .9)
        # 肌の続きを少しだけ上へ(裾の飾りの間から見える分。切り口の行を真上へのばす)
        ext = leg.copy()
        if i['mode'] == 'hem':
            need = knee[1] - 3.3 * (half_at(leg[..., 3], knee, foot - hip) or w / 2)      # 膝を曲げた時に網目が伸び縮みする所より上まで
            xs = np.flatnonzero((leg[top:cut + 6, :, 3] > 200).any(0))
            col, y0s = np.zeros((ls.W, 3), np.float32), np.full(ls.W, -1)
            for x in xs:
                c = np.flatnonzero(leg[top:cut + 40, x, 3] > 200)
                y0s[x] = top + int(c[0])
                col[x] = np.median(leg[y0s[x] + 3:y0s[x] + 11, x, :3].astype(float), 0)
            soft = ndi.gaussian_filter1d(ndi.median_filter(col[xs], (9, 1), mode='nearest'), 2., axis=0, mode='nearest')
            near = np.minimum(np.arange(len(xs)), np.arange(len(xs))[::-1])      # 縁の線はそのまま、内側はなめらかに
            col[xs] = np.where((near < 5)[:, None], col[xs], soft)
            for x in xs:
                n = int(max(.9 * w, y0s[x] - need + .3 * w))
                ok = hid[max(y0s[x] - n, 0):y0s[x], x]
                run = len(ok) - (np.flatnonzero(~ok)[-1] + 1 if (~ok).any() else 0)      # 隠れている所だけへ続ける
                if run > 0:
                    ext[y0s[x] - run:y0s[x], x, :3] = col[x]
                    ext[y0s[x] - run:y0s[x], x, 3] = 255
        # 筒: 切り口の少し下から、股関節の点までの間で、隠れる一番高い所まで
        rad = wt / 2 * 1.02
        ends = [min(cut + OVERLAP * w, ls.H)] if i['mode'] == 'skirt' else [min(top - q * w, need) for q in (.1, .25, .4, .6)]
        best = None
        win = (max(int(hip[1] - 1.5 * wt), 0), min(int(max(ends)) + 2, ls.H), max(int(min(hip[0], ca) - 2 * wt), 0), min(int(max(hip[0], ca) + 2 * wt), ls.W))
        ry = np.arange(win[0], win[1])[:, None]
        for lim, end, shrink in [(l_, e, q) for l_ in ((.9, THIN) if i['mode'] == 'skirt' else (.9,)) for e in ends for q in (1., .94, .88)]:
            hw = hide[win[0]:win[1], win[2]:win[3]] > lim
            for f in np.linspace(1, .1, 19):
                yt = end + (hip[1] - end) * f
                if yt >= end - 2:
                    continue
                p = np.array([ca + k * (yt - cut) + (hip[0] - ca - k * (hip[1] - cut)) * f ** 2, yt])
                q = np.array([ca + k * (end - cut), end])
                rp = min(max(rad + kw * (yt - cut) / 2, rad * .8), rad * 1.15) * shrink
                A, cr, depth = capsule(win, p, q, rp, rad)
                A = A * (ry <= end)
                if not (A > 0)[~hw].any():
                    # 脚を外へ開いても服の外に見えない筒を選ぶ(見えない角度が一番大きい物。同じなら長い物)
                    yy, xx = np.nonzero(A > 0)
                    g = np.stack([xx + win[2], yy + win[0]], 1)[::7] - hip
                    free = 0
                    for t in range(5, 46, 5):
                        t_ = math.radians(t) * (1 if s == 'L' else -1)
                        u = (g @ np.array([[math.cos(t_), math.sin(t_)], [-math.sin(t_), math.cos(t_)]]) + hip).round().astype(int)
                        if (hide[np.clip(u[:, 1], 0, ls.H - 1), np.clip(u[:, 0], 0, ls.W - 1)] <= THIN).any():
                            break
                        free = t
                    if best is None or free > best[-1]:
                        best = (p, q, rp, A, cr, depth, f, end, lim, free)
                    if free >= 45:
                        break
            if best and best[-1] >= 45 or (best and lim == .9 and shrink == .88 and end == ends[-1]):
                break
        if best is None:
            o['mode'] = 'bare'
            notes.append(f'{jp}: 内側の衣装の筒を服の下へ隠せる場所が無いので、股関節は動かさない')
        else:
            p, q, rp, A, cr, depth, f, end, lim, _ = best
            # 切り口が服(ズボン・スパッツ)なら、その色で続ける。肌なら内側の衣装の色
            here = im[min(cut + 6, ls.H - 1), a[0] + 4:a[-1] - 3, :3].astype(float) if len(a) > 12 else np.zeros((1, 3))
            yk = int(min(knee[1], ls.H - 4))
            kk = np.flatnonzero(leg[yk, :, 3] > 127)
            at_knee = im[yk, kk[0] + 4:kk[-1] - 3, :3].astype(float) if len(kk) > 12 else here
            dE = np.linalg.norm(lab(np.median(here, 0)[None, None])[0, 0] - lab(np.median(at_knee, 0)[None, None])[0, 0])
            cloth = dE > 25 and i['mode'] == 'skirt'
            col = np.median(here, 0) if cloth else hexrgb(sleeve)
            if lim < .9:      # 服が少し透けているキャラ: 透けて見えても目立たないよう、上の服の色にする
                fr = front(ls, ls.get('body')['order'])[win[0]:win[1], win[2]:win[3]][A > .5]
                col, cloth = np.median(fr[fr[:, 3] > 127][:, :3].astype(float), 0), True
            line = np.minimum(col * .45, 60)
            sh = 1 - .16 * np.clip(np.abs(cr) - .45, 0, 1) / .55
            rgb = col[None, None] * sh[..., None]
            edge = np.clip(2.2 - depth, 0, 1)
            edge = np.maximum(edge, np.clip(2.2 - np.abs(end - 1 - ry), 0, 1) * (A > 0)) if i['mode'] == 'skirt' and not cloth else edge
            rgb = rgb * (1 - edge[..., None]) + line * edge[..., None]
            S = np.dstack([rgb, A * 255])
            full = np.zeros(leg.shape)
            full[win[0]:win[1], win[2]:win[3]] = S
            lo, hi = ext.astype(float), full      # 脚の上にはく
            A = full[..., 3]
            ah, aw = hi[..., 3:] / 255, lo[..., 3:] / 255
            oa = ah + aw * (1 - ah)
            rgbo = (hi[..., :3] * ah + lo[..., :3] * aw * (1 - ah)) / np.maximum(oa, 1e-6)
            leg = np.where((A > 0)[..., None], np.dstack([rgbo, oa * 255]), lo).round().astype(np.uint8)
            o['sleeve'] = dict(color='#%02x%02x%02x' % tuple(int(v) for v in col), cloth=bool(cloth), top=[float(v) for v in p], bottom=float(end), reach=float(f), thin=bool(lim < .9), mask=A > 0)
    if o['mode'] == 'cloth':
        # ズボン: 体の真ん中で左右に分け、付け根の少し上(股関節の太さの分)まで脚に入れる。体の側には真ん中だけ下敷きに残す
        cx = (sk['LeftUpperLeg'].head[0] + sk['RightUpperLeg'].head[0]) / 2
        yy, xx = np.mgrid[:ls.H, :ls.W]
        half = (xx < cx) if s == 'L' else (xx >= cx)
        up = half & (yy >= hip[1] - .1 * w) & (yy < cut + 1) & (im[..., 3] > 0)
        leg = im.copy()
        leg[~(reg | up)] = 0
        o['erase'] = reg | (up & (np.abs(xx - hip[0]) > np.abs(cx - hip[0])) & (yy > hip[1] + .5 * w))
    # 太さ(関節の太さの半分)
    A8 = leg[..., 3]
    hk = half_at(A8, knee, foot - hip if np.hypot(*(foot - hip)) else knee - hip)
    hf = half_at(A8, foot, (foot - knee) / max(np.hypot(*(foot - knee)), 1) + (tip - foot) / max(np.hypot(*(tip - foot)), 1))
    o['half'] = [wt / 2, hk or wt / 2 * .8, hf or (hk or wt / 2) * .7]
    o['inside'] = [True, bool(hk), bool(hf)]
    o['image'] = leg
    return o


def front(ls, above):
    """描く順が above より手前の絵だけを重ねた絵"""
    C = Image.new('RGBA', (ls.W, ls.H))
    for it in ls.items:
        if it['order'] > above:
            C.alpha_composite(Image.fromarray(ls.canvas(it)))
    return np.asarray(C)


# ================================================================ 動かしてよい範囲
def turn(img, p, a):
    """点 p のまわりに a(ラジアン、画面で時計回りが正)回した絵"""
    import cv2
    c, q = math.cos(a), math.sin(a)
    M = np.array([[c, -q, p[0] - c * p[0] + q * p[1]], [q, c, p[1] - q * p[0] - c * p[1]]])
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR)


def hip_range(ls, o, s, lo=HIP_SIDE[0], hi=HIP_SIDE[1], step=2.5):
    """股関節を動かしてよい角度(度、外へが正)と、止まった理由。
    筒が服の外に見えない・脚が服の横を突き抜けて出ない・絵の下の切れ目が持ち上がって見えない所まで"""
    leg = o['legs'][s]
    if leg['mode'] == 'bare':
        return [0., 0.], '付け根が見えている'
    A = leg['image'][..., 3]
    hip = leg['hip']
    out_sign = 1 if s == 'L' else -1       # 画面の左の脚は、時計回りで外へ
    ys, xs = np.nonzero(A > 127)
    bottom = xs[ys >= ls.H - 2]
    why = {}
    if leg['mode'] in ('skirt', 'hem'):
        F = ls.cover(o['order'])
        if leg['mode'] == 'hem':
            F = 1 - (1 - F) * (1 - o['rest'][..., 3] / 255.)
        F = F > .5
        # 服の外形: 脚の間の真ん中を含む連なり(手や羽は入れない)
        cx = int(round((o['legs']['L']['hip'][0] + o['legs']['R']['hip'][0]) / 2))
        top, bot = np.full(ls.W, 10 ** 6), np.full(ls.W, -1)
        for y in range(max(int(hip[1]) - 10, 0), ls.H):
            r = _near(runs(F[y]), cx, 0)
            r = r if r is not None else next((q for q in runs(F[y]) if q[0] < cx + leg['half'][0] * 2 and q[1] > cx - leg['half'][0] * 2), None)
            if r is None:
                break
            top[r[0]:r[1]] = np.minimum(top[r[0]:r[1]], y)
            bot[r[0]:r[1]] = y
        use = np.flatnonzero(bot >= 0)
        xl, xr = use[0], use[-1]
        k = max(int(.06 * (xr - xl)), 2)
        top[:xl], top[xr + 1:] = bot[xl:xl + k].max(), bot[xr - k + 1:xr + 1].max()     # 服の横の外では、裾の角の高さより上は「横」
        side = np.arange(ls.H)[:, None] < top[None] - 2
        sl = leg['sleeve']['mask'].astype(np.uint8) * 255 if leg['sleeve'] else np.zeros_like(A)

    def ok(d):
        a = math.radians(d) * out_sign
        if len(bottom):
            x = np.array([bottom.min(), bottom.max()]) - hip[0]
            y = ls.H - hip[1]
            rise = (y - (math.sin(a) * x + math.cos(a) * y)).max()
            if rise > .006 * ls.H:
                return '脚が絵の下で切れている'
        if leg['mode'] == 'cloth':
            return None
        vis = turn(A, hip, a) > 127
        if (turn(sl, hip, a)[~F] > 127).any():
            return '内側の衣装の筒が見える'
        if (vis & ~F & side).sum() > .02 * leg['half'][0] ** 2 * 4:
            return '脚が服の横から出る'
        return None
    R = []
    for end in (lo, hi):
        d, n = 0., int(round(abs(end) / step))
        for k in range(1, n + 1):
            v = math.copysign(step * k, end)
            e = ok(v)
            if e:
                why['外へ' if end > 0 else '内へ'] = e
                break
            d = v
        R.append(d)
    return R, '、'.join(f'{k}: {v}' for k, v in why.items())


def half_at(alpha, p, d):
    """関節の点での太さの半分(LDRigChain.MeasureHalf と同じ)。絵の外なら 0"""
    n = np.hypot(*d)
    if n < 1e-6:
        return 0.
    nx, ny = -d[1] / n, d[0] / n
    hh, ww = alpha.shape

    def op(x, y):
        ix, iy = math.floor(x), math.floor(y)
        return 0 <= ix < ww and 0 <= iy < hh and alpha[iy, ix] >= 128
    if not op(*p):
        return 0.
    run = 0
    for q in (-1, 1):
        t = 1
        while op(p[0] + q * t * nx, p[1] + q * t * ny):
            run += 1
            t += 1
    return (run + 1) / 2


# ================================================================ 書き出し
def chain_of(sk, leg):
    """1本の脚の関節の列(股関節・膝・足首)。太さは切り出した絵で測った値"""
    side = SIDES[leg['side']]
    st = [B.kind(side + b).bend for b in ('UpperLeg', 'LowerLeg', 'Foot')]
    bs = [B.Bone(side + b, tuple(h), tuple(t), 2 * w) for b, h, t, w in zip(('UpperLeg', 'LowerLeg', 'Foot'), (leg['hip'], leg['knee'], leg['foot']), (leg['knee'], leg['foot'], leg['tip']), leg['half'])]
    other = 'Left' if side == 'Right' else 'Right'
    bs.append(B.Bone(other + 'UpperLeg', tuple(sk[other + 'UpperLeg'].head), tuple(sk[other + 'UpperLeg'].tail), 1.))
    c = H.Chain.from_bones(B.Skeleton(bs), [side + b for b in ('UpperLeg', 'LowerLeg', 'Foot')], True)
    c.settings = st
    return c


def crop(img, pad=2):
    ys, xs = np.nonzero(img[..., 3])
    x0, y0, x1, y1 = max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + 1 + pad, img.shape[1]), min(ys.max() + 1 + pad, img.shape[0])
    return img[y0:y1, x0:x1], [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def skeleton(rj):
    return B.Skeleton([B.Bone(b['name'], tuple(b['head']), tuple(b['tail']), b['width'], parent=b['parent'], flip=b.get('flip', False)) for b in rj['bones']])


def save_json(J, p):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(J, f, ensure_ascii=False, indent=1)
        f.write('\n')


HEAD = ('Head', 'LeftEye', 'RightEye', 'Neck')


def neck_of(ls, sk, rj):
    """首と襟の境目(首を傾けた時に、襟から離れないように留める所)"""
    it = ls.get('neck')
    if it is None or 'Neck' not in sk.index or 'Head' not in sk.index:
        return None
    bone = {p['id']: p['bone'] for p in rj['parts']}
    a = np.zeros((ls.H, ls.W), np.uint8)
    for q in ls.items:
        if q['order'] > it['order'] and bone.get(q['name'], 'Head' if q['parent'] in ('head', 'face') else 'Chest') not in HEAD:
            a = np.maximum(a, ls.canvas(q)[..., 3])
    c = N.collar(it['im'][..., 3], (it['x'], it['y']), a, sk['Neck'].head, sk['Head'].head)
    if c is None:
        return None
    return dict(part='neck', cx=round(c['cx'], 2), half=round(c['half'], 2), top=c['top'], edge=c['edge'])


def write(parts, rig, out, sleeve=SLEEVE, log=print):
    """parts: Layout と Parts のあるフォルダ、rig: rig.json のあるフォルダ、out: 書き出すフォルダ"""
    rj = json.load(open(os.path.join(rig, 'rig.json'), encoding='utf-8-sig'))
    ls, sk = Layers(parts), skeleton(rj)
    o = make(ls, sk, sleeve)
    os.makedirs(out, exist_ok=True)
    J = dict(schema=VERSION, name=rj['name'], image=dict(w=ls.W, h=ls.H), body=None, neck=neck_of(ls, sk, rj), legs=[], notes=[])
    if o is None:
        J['notes'].append('体の絵に脚が見えないので、脚は分けない')
        save_json(J, os.path.join(out, 'legs.json'))
        log(f"{rj['name']}: 体の絵に脚が見えないので、脚は分けない")
        return None
    J['notes'] += o['notes']
    b = ls.get('body')                       # 元の体の絵と同じ大きさで書く(Unity では絵を差し替えるだけになる)
    y0, x0 = max(b['y'], 0), max(b['x'], 0)
    rest = np.zeros_like(b['im'])
    q = o['rest'][y0:b['y'] + b['im'].shape[0], x0:b['x'] + b['im'].shape[1]]
    rest[y0 - b['y']:y0 - b['y'] + q.shape[0], x0 - b['x']:x0 - b['x'] + q.shape[1]] = q
    if b['flip']:                            # Unity では元の絵と同じく、反転して置かれる
        rest = rest[:, ::-1]
    Image.fromarray(rest).save(os.path.join(out, 'body_rest.png'))
    J['body'] = dict(part='body', image='body_rest.png', box=[b['x'], b['y'], b['im'].shape[1], b['im'].shape[0]], order=o['order'])
    for s in 'LR':
        g = o['legs'][s]
        if g['still']:
            J['notes'].append(f"{'画面の左' if s == 'L' else '画面の右'}の脚: 付け根が服のすき間から見えていて、膝も絵の外なので、動かさず体の絵に残した")
            continue
        g['range'], g['why'] = hip_range(ls, o, s)
        im, box = crop(g['image'])
        Image.fromarray(im).save(os.path.join(out, f'leg_{s}.png'))
        side = SIDES[s]
        ins = g['inside']
        J['legs'].append(dict(id='leg_' + s, bones=[side + b for b in ('UpperLeg', 'LowerLeg', 'Foot')], mode=g['mode'], image=f'leg_{s}.png', box=box,
                              order=o['order'] - 1 if g['mode'] == 'hem' else o['order'] + 1,
                              joints=[[round(float(v), 2) for v in p] for p in (g['hip'], g['knee'], g['foot'])], tip=[round(float(v), 2) for v in g['tip']],
                              half=[round(float(v), 2) for v in g['half']],
                              limits=dict(hip=g['range'], knee=[-KNEE_SIDE, KNEE_SIDE] if ins[1] and ins[2] else [0., 0.], foot=[-20., 20.] if ins[2] else [0., 0.]), stop=g['why'],
                              sleeve=None if not g['sleeve'] else {k: v for k, v in g['sleeve'].items() if k != 'mask'}))
    save_json(J, os.path.join(out, 'legs.json'))
    log(f"{rj['name']}: " + '・'.join(f"{'画面の左' if q['id'][-1] == 'L' else '画面の右'} {q['mode']} 股{q['limits']['hip']} 膝{'○' if q['limits']['knee'][1] else '×'}" + (f"({q['stop']})" if q['stop'] else '') for q in J['legs']))
    return o


def install(out, project, name):
    """Unity へ入れる: Assets/LD/<名前>/Rig/legs/ に legs.json、その Parts/ に絵(Parts の中の絵は、取り込みの設定が自動で付く)"""
    if not os.path.isdir(os.path.join(project, 'Assets')):
        raise SystemExit(f'{project}: Unity のプロジェクトではない(Assets が無い)')
    d = os.path.join(project, 'Assets', 'LD', name, 'Rig', 'legs')
    os.makedirs(os.path.join(d, 'Parts'), exist_ok=True)
    shutil.copyfile(os.path.join(out, 'legs.json'), os.path.join(d, 'legs.json'))
    for f in ('leg_L.png', 'leg_R.png', 'body_rest.png'):
        if os.path.exists(os.path.join(out, f)):
            shutil.copyfile(os.path.join(out, f), os.path.join(d, 'Parts', f))
    print('コピーしました:', d)


def main(argv):
    a, opt = list(argv), {}
    for k in ('--parts', '--rig', '--out', '--sleeve', '--unity'):
        if k in a:
            i = a.index(k)
            opt[k[2:]] = a[i + 1]
            del a[i:i + 2]
    if len(a) != 1:
        raise SystemExit(__doc__)
    d = a[0]
    parts = opt.get('parts') or next((p for p in (os.path.join(d, 'out', 'unity'), d) if os.path.exists(os.path.join(p, 'Layout', 'rough_layout.json'))), None)
    if parts is None:
        raise SystemExit(f'{d}: 組み立てた部品(out/unity)がまだ無い。先に python ld.py build')
    rig = opt.get('rig') or os.path.join(d, 'rig')
    out = opt.get('out') or os.path.join(rig, 'generated', 'legs')
    write(parts, rig, out, opt.get('sleeve', SLEEVE))
    if 'unity' in opt:
        install(out, opt['unity'], json.load(open(os.path.join(out, 'legs.json'), encoding='utf-8'))['name'])


if __name__ == '__main__':
    main(sys.argv[1:])
