"""脚の原型の選別。スカートに隠れた脚(太もも)を、原型の輪郭で描き足す。

見えている脚(裾より下)の画素はそのまま使う(描線・靴・影を変えない)。描き足すのは裾に隠れた所だけ。
原型は輪郭だけ(ld/bases/leg/<id>/contour.json)。肌の色・線は、その元絵の見えている脚から取る。
合わせ方は 等方の拡大縮小(左右共通)+ 脚ごとの平行移動と小さな回転(股関節まわり)だけ。縦横別の倍率は使わない。
"""
import json, os
import numpy as np, cv2
from . import registry, select

FIT_ROWS = .35        # 見えている脚の上から、この割合の行で合わせる(足先・靴は使わない)
BLEND = 10            # 裾のすぐ上の、見えている脚の線へ寄せてつなぐ行数(この量を「変形量」として記録)
ANGLES = np.deg2rad(np.arange(-10, 10.1, 1.))
DX_MAX = .03       # 脚ごとの横のずらしは、原型の脚の長さのこの割合まで(股関節が離れないように。残りは回転で合わせる)
OCC_REACH = 4      # 縁の外側を何列見て、スカートに切られた縁かを決めるか
SRC_DARK = .03     # 色の見本: いちばん明るい行からこの明るさの差までを「影の無い行」とみなす(行の暗い方 5% の明るさで比べる)
SLOPE_LEN = .06    # つなぎ目で、見えている脚の縁の傾きにそろえる長さ(原型の脚の長さの割合)。これより上は原型の傾きへ戻す
BEND_W = .25       # 裾のつなぎで原型を曲げてよい量: 見えている脚の幅のこの割合まで(これより大きいと S 字・こぶになる)
NEAR_PX = 30       # 描いた脚の横、この px までに残る元の脚の線の名残を消す(腕・手には届かない距離)
COLOR_DE = 6.     # スカートに隠れた脚の色が、現行とこの色差(Lab の中央値)より違う候補は使わない(元の絵の描き込みを消さない)
CROTCH_FADE = .10  # 股の上下で、内側の影を中の色へ寄せる長さ(原型の脚の長さの割合)。短いと横の段になる
CONTACT_STEP = 4   # 布との接触に渡す脚の縁を、この px ごとの行で書く
MISFIT = .06       # 見えている脚の縁と原型の縁のずれが、原型の脚の長さのこの割合を超えたら「合わない」


# ---------------------------------------------------------------- 観測(候補によらず固定)
def observe(body_pre, skirt):
    """裾より下で見えている左右の脚。行ごとの (左端, 右端)。"""
    sa = skirt[..., 3] > .5
    if not sa.any(): return None
    H, W = sa.shape
    ys, xs = np.nonzero(sa); top, bottom = int(ys.min()), int(ys.max())
    hem = np.full(W, -1)
    for x in range(int(xs.min()), int(xs.max()) + 1):
        c = np.flatnonzero(sa[:, x]); hem[x] = c.max() if len(c) else -1
    ba = body_pre[..., 3] > .5
    low = np.zeros((H, W), bool)
    for x in range(W):
        if hem[x] >= 0: low[hem[x] + 1:, x] = True
    m = ba & low
    m[:top] = False
    n, lab, st, cen = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    cand = [i for i in range(1, n) if st[i, 4] > 200 and st[i, 3] > 15 and st[i, 1] <= bottom + 4]
    cand.sort(key=lambda i: -st[i, 4]); cand = sorted(cand[:2], key=lambda i: cen[i][0])
    legs = []
    for i in cand:
        mm = lab == i; rows = np.flatnonzero(mm.any(1))
        y0 = int(rows.min()); y1 = int(rows.max())
        e = {int(y): (int(np.flatnonzero(mm[y]).min()), int(np.flatnonzero(mm[y]).max())) for y in rows}
        # 裾のフリル・影で欠けた上の方の行は使わない: 幅が、見えている脚の下半分の幅の 85% 以上になった行から
        wd = np.array([e[int(y)][1] - e[int(y)][0] for y in rows], np.float32)
        ref_w = float(np.median(wd[len(wd) // 2:])) if len(wd) > 4 else float(wd.max())
        ok = {int(y): _edge_ok(sa, hem, int(y), e[int(y)]) for y in rows}
        full = [int(y) for y, w_ in zip(rows, wd) if w_ >= .85 * ref_w and all(ok[int(y)])]
        y0c = full[0] if full else y0
        fit = [y for y in rows if y0c <= y <= y0c + max(8, FIT_ROWS * (y1 - y0c))]
        # 縁ごとの、本当の脚の縁が始まる行(それより上は裾・フリルに切られた縁)
        join = []
        for c in (0, 1):
            y = y0c
            while y - 1 in ok and ok[y - 1][c]: y -= 1
            join.append(y)
        L = dict(first=y0, clean_first=y0c, last=y1, fit=fit, edges=e, mask=mm, ok=ok, join=join)
        L['src'] = _src_row(body_pre, L)
        legs.append(L)
    if not legs: return None
    return dict(top=top, bottom=bottom, hem=hem, legs=legs, H=H, W=W)


def _edge_ok(sa, hem, y, e, reach=OCC_REACH):
    """行 y の脚の (左端, 右端) が、本当の脚の縁か。縁のすぐ外側(reach 列)に、同じ行か 2 行上までスカートがあれば、
    それは裾・フリルに切られた縁(隠れている所の境目)で、脚の形ではない。"""
    H, W = sa.shape; out = []
    for x, d in ((e[0], -1), (e[1], 1)):
        xs = np.clip(x + d * np.arange(1, reach + 1), 0, W - 1)
        cut = bool(sa[max(0, y - 2):y + 1, xs].any()) or bool((hem[xs] >= y - 2).any())
        out.append(not cut)
    return tuple(out)


def need_zone(obs):
    """持ち上げた時に見えるはずの所(固定): 各脚の、見えている一番上の行の幅を、そのまま上へ裾の高さの 60% まで。"""
    z = np.zeros((obs['H'], obs['W']), bool)
    ytop = int(obs['top'] + .4 * (obs['bottom'] - obs['top']))
    for L in obs['legs']:
        l, r = L['edges'][L['clean_first']]                        # 裾に切られていない、最初の行の幅
        z[ytop:L['first'], l:r + 1] = True
    return z


# ---------------------------------------------------------------- 原型
def contour_from_mask(base):
    """脚だけの透過画像(または白黒)から輪郭を作る。画像の上端=腰、下端=足の裏。股より上で左右がつながっていてよい。
    股: 脚の中ほど(高さ 35〜65%)で左右が分かれている行から上へたどり、分かれが続く一番上の行。
    股より下で左右がくっついている行(閉じた膝など)は、前の行の分かれ目の近くのいちばん暗い列(脚の間の線)で分ける。"""
    from PIL import Image
    im = np.asarray(Image.open(registry.path(base, 'mask')).convert('RGBA')).astype(np.float32) / 255
    m = (im[..., 3] > .5) & (im[..., :3].max(2) > .5) if (im[..., 3] < .5).any() else im[..., :3].max(2) > .5
    lum = im[..., :3] @ np.array([.299, .587, .114], np.float32)
    rows = np.flatnonzero(m.any(1)); y0, y1 = int(rows.min()), int(rows.max()); H = float(y1 - y0)
    cols = np.flatnonzero(m.any(0)); x0, x1 = int(cols.min()), int(cols.max()); Wd = float(x1 - x0)
    minw = max(4, .02 * Wd)
    def segs(y):
        xs = np.flatnonzero(m[y])
        if not len(xs): return []
        return [(int(g[0]), int(g[-1])) for g in np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1) if g[-1] - g[0] >= minw]
    two = {y: len(segs(y)) >= 2 for y in range(y0, y1 + 1)}
    mids = [y for y in range(int(y0 + .35 * H), int(y0 + .65 * H)) if two[y]]
    crotch_y = None
    if mids:
        y = mids[0]
        while y - 1 > y0 and two[y - 1]: y -= 1
        crotch_y = y
    pts = {k: [] for k in ('outerLeft', 'innerLeft', 'innerRight', 'outerRight')}
    split = None
    for y in range(y0, y1 + 1):
        sg = segs(y); v = (y - y0) / H
        if not sg: continue
        a, b = sg[0][0], sg[-1][1]
        if crotch_y is None or y < crotch_y:                   # 股より上: 左右がつながっている
            pts['outerLeft'].append([(a - x0) / Wd, v]); pts['outerRight'].append([(b - x0) / Wd, v])
            pts['innerLeft'].append([.5, v]); pts['innerRight'].append([.5, v]); continue
        if len(sg) >= 2:
            l1, r0 = sg[0][1], sg[-1][0]
        else:                                                  # くっついた行: 分かれ目を暗い線でさがす
            # 前の行の分かれ目から 1 行に 2px までしか動かさない(ひざの影などへ跳ばない)
            c = split if split is not None else (a + b) / 2; w = 2 if split is not None else max(3, int(.04 * Wd))
            lo, hi = max(a + 1, int(c - w)), min(b - 1, int(c + w))
            if hi <= lo: continue
            k = lo + int(np.argmin(lum[y, lo:hi + 1])); l1, r0 = k, k
        split = (l1 + r0) / 2
        for kk, x in (('outerLeft', a), ('innerLeft', l1), ('innerRight', r0), ('outerRight', b)): pts[kk].append([(x - x0) / Wd, v])
    for kk in ('innerLeft', 'innerRight'):                   # 股より下の内側の縁は、1 行に 2px までしか動かない(ひざの線・影で切れた行の飛びをならす)
        prev = None
        for q in pts[kk]:
            if crotch_y is None or q[1] * H + y0 < crotch_y + 2: prev = None; continue
            if prev is not None and abs(q[0] - prev) * Wd > 2.5: q[0] = prev
            prev = q[0]
    lm = base['landmarks']; Hi, Wi = m.shape
    hip = [[(p[0] * Wi - x0) / Wd, (p[1] * Hi - y0) / H] if p else [q, 0.] for p, q in ((lm.get('hipJointLeft'), .25), (lm.get('hipJointRight'), .75))]
    crotch = [.5, (crotch_y - y0) / H] if crotch_y is not None else [.5, 0.]
    return dict(aspect=Wd / H, crotch=crotch, hip=hip, **{k: v[::4] + [v[-1]] for k, v in pts.items()})


def load_contour(base):
    c = json.load(open(registry.path(base, 'contour'), encoding='utf-8')) if base.get('contour') else contour_from_mask(base)
    out = {}
    for k in ('outerLeft', 'innerLeft', 'innerRight', 'outerRight'):
        p = np.array(c[k], np.float32); out[k] = p[np.argsort(p[:, 1])]
    out['aspect'] = float(c.get('aspect', 1.0)); out['crotch'] = np.array(c['crotch'], np.float32)
    lm = base['landmarks']
    hip = c.get('hip') or [lm['hipLeft'], lm['hipRight']]                # 画像から作った時は、画像の座標から輪郭の枠に直した点
    out['hip'] = [np.array(hip[0], np.float32), np.array(hip[1], np.float32)]
    return out


def _edge(poly, v):
    return np.interp(v, poly[:, 1], poly[:, 0], left=np.nan, right=np.nan)


def _leg_edges(C, k, s, oy, ox, dx, th, ys):
    """脚 k(0=画面左)の、行 ys での (左端, 右端) の画素座標。回転は股関節(hip)まわり。"""
    outer, inner = (C['outerLeft'], C['innerLeft']) if k == 0 else (C['innerRight'], C['outerRight'])
    hx, hy = C['hip'][k]
    res = []
    for which in (outer, inner):
        # 回転した輪郭を、行ごとに引き直す(小さい角度なので、点を回してから補間)
        P = which.copy(); P[:, 0] = (P[:, 0] - hx) * C['aspect']; P[:, 1] = P[:, 1] - hy
        R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]], np.float32)
        Q = P @ R.T; Q[:, 0] = ox + dx + s * (Q[:, 0] + hx * C['aspect']); Q[:, 1] = oy + s * (Q[:, 1] + hy)
        Q = Q[np.argsort(Q[:, 1])]
        res.append(np.interp(ys, Q[:, 1], Q[:, 0], left=np.nan, right=np.nan))
    return (res[0], res[1]) if k == 0 else (res[0], res[1])


def fit(C, obs):
    """原型を見えている脚の縁に合わせる。返り値: dict(s, oy, ox, dx[2], th[2], rms, maxres) か None。"""
    legs = obs['legs']
    if len(legs) != 2: return None                 # 片脚しか見えない時は、この原型では作らない(要確認)
    rows = [np.array(L['fit'], np.float32) for L in legs]
    obsx = [np.array([L['edges'][int(y)] for y in L['fit']], np.float32) for L in legs]
    top, bottom = obs['top'], obs['bottom']
    ow = np.mean([np.mean(o[:, 1] - o[:, 0]) for o in obsx])
    bw = float(np.nanmean(_edge(C['innerLeft'], np.linspace(.3, .5, 5)) - _edge(C['outerLeft'], np.linspace(.3, .5, 5)))) * C['aspect']
    s0 = ow / max(bw, 1e-3)
    cx = (np.mean(obsx[0]) + np.mean(obsx[1])) / 2
    best = None
    sole = [L['last'] for L in legs]
    if max(sole) < obs['H'] - 3:
        # 足の裏が見えている: 縦は「腰(y=0)=スカートの上端あたり」「足の裏(y=1)=見えている脚の下端」で決まる。倍率はほぼ自由にしない
        ys_ = float(np.mean(sole))
        grid = [(float((ys_ - oy) * f), float(oy)) for oy in np.linspace(top - .02 * (ys_ - top), top + .12 * (bottom - top), 9) for f in (.96, .98, 1., 1.02, 1.04)]
        anchor = '足の裏'
    else:
        grid = [(float(s_), float(oy)) for s_ in s0 * np.arange(.85, 1.21, .025) for oy in np.linspace(top - .03 * s0, top + .15 * (bottom - top), 9)]
        anchor = '幅(足の裏が絵の外)'
    for s, oy in grid:
            ox = cx - s * C['aspect'] * .5
            tot, parts = 0., []
            for k in (0, 1):
                bl = None
                for th in ANGLES:
                    l, r = _leg_edges(C, k, s, oy, ox, 0., th, rows[k])
                    if np.isnan(l).any() or np.isnan(r).any(): continue
                    dx = float(np.clip(np.mean(np.concatenate([obsx[k][:, 0] - l, obsx[k][:, 1] - r])), -DX_MAX * s, DX_MAX * s))
                    res = np.concatenate([obsx[k][:, 0] - l - dx, obsx[k][:, 1] - r - dx])
                    c = float(np.mean(res ** 2))
                    if bl is None or c < bl[0]: bl = (c, dx, th, float(np.abs(res).max()))
                if bl is None: tot = None; break
                tot += bl[0]; parts.append(bl)
            if tot is None: continue
            if best is None or tot < best[0]:
                best = (tot, dict(s=float(s), oy=float(oy), ox=float(ox), dx=[p[1] for p in parts], th=[float(p[2]) for p in parts],
                                  rms=float(np.sqrt(tot / 2)), maxres=float(max(p[3] for p in parts)), 合わせ方=anchor))
    return best[1] if best else None


# ---------------------------------------------------------------- 描く
def _slope(L, y0, n=15, side=None):
    """見えている脚の縁の傾き(上へ1行あたりの x の変化)。y0 から下へ n 行で測る。
    side を渡すと、その縁が本当の脚の縁(裾に切られていない)の行だけで測る。"""
    ys = [y for y in range(y0, y0 + n) if y in L['edges'] and (side is None or L['ok'].get(y, (True, True))[side])]
    if len(ys) < 4: return 0., 0.
    e = np.array([L['edges'][y] for y in ys], np.float32); t = y0 - np.array(ys, np.float32)   # 上へ正
    return float(np.polyfit(t, e[:, 0], 1)[0]), float(np.polyfit(t, e[:, 1], 1)[0])


def _join_edge(base, ys, vis_y, vis_x, g_vis, blend, slope_len):
    """原型の縁 base(ys の各行)を、行 vis_y で見えている脚の縁 vis_x・傾き g_vis にそろえる。
    位置のずれは blend 行かけて、傾きのずれは slope_len 行かけて、なめらかに 0 へ戻す(傾きを遠くまで延ばさない)。
    返り値: (直した縁, 動かした量の最大 px)"""
    i = int(np.searchsorted(ys, vis_y))
    if i >= len(ys) or ys[i] != vis_y or np.isnan(base[i]): return base, 0.
    gb = float(base[i - 1] - base[i]) if i > 0 and not np.isnan(base[i - 1]) else 0.
    t = vis_y - ys
    w = np.clip(1 - t / blend, 0, 1); w = w * w * (3 - 2 * w)
    ws = np.clip(1 - t / slope_len, 0, 1); ws = ws * ws * (3 - 2 * ws)
    off = (vis_x - base[i]) * w + (g_vis - gb) * t * ws
    off[t < 0] = 0.
    return base + off, float(np.nanmax(np.abs(off[t >= 0])))


def _src_row(b, L):
    """色の見本の行。この行より上を描き直すので、上からいちばん近い「影の無い行」を選ぶ:
    見えている脚の上の方(fit の行)でいちばん明るい行の明るさから SRC_DARK 以内になる、一番上の行。
    (すその影の帯は飛ばし、ひざなど下の方の描き込みまでは描き直さない)"""
    if 'src' in L: return L['src']
    y0, y1 = L['clean_first'], L['clean_first'] + max(len(L['fit']), (L['last'] - L['clean_first']) // 2)   # 見えている脚の上半分まで
    cand = [y for y in range(y0, y1 + 1) if y in L['edges']]
    def shade(y):                                              # 線を除いた中の、暗い方 5% の明るさ(片側だけにかかる裾の影も拾う)
        row = b[y, L['edges'][y][0]:L['edges'][y][1] + 1]; lw, rw = _line_w(row)
        mid = row[lw + 2:len(row) - rw - 2] if len(row) - lw - rw > 8 else row
        return float(np.percentile(mid[:, :3] @ np.array([.299, .587, .114]), 5))
    lum = np.array([shade(y) for y in cand])
    return cand[int(np.flatnonzero(lum >= lum.max() - SRC_DARK)[0])]


def _line_w(row):
    """行の両端の線(暗い画素)の幅"""
    lum = row[:, :3] @ np.array([.299, .587, .114]); dark = lum < .55
    l = 0
    while l < len(row) // 3 and dark[l]: l += 1
    r = 0
    while r < len(row) // 3 and dark[len(row) - 1 - r]: r += 1
    return l, r


def skirt_hull(skirt_mask):
    """スカートの外形(凸包)。すそのギザギザ・フリルの間のすき間も中に入れる。"""
    H, W = skirt_mask.shape; out = np.zeros((H, W), np.uint8)
    ys, xs = np.nonzero(skirt_mask)
    if len(ys): cv2.fillConvexPoly(out, cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)), 1)
    return out.astype(bool)


def draw(body_pre, obs, C, F, skirt_mask=None, hull=None):
    """原型の脚を、裾に隠れた所と、見本の行より上を描く。見えている脚の縁へは、位置と傾きの両方をそろえてつなぐ。
    返り値: (body, 変形量px = 原型の線から動かした最大量)"""
    b = body_pre.copy(); H, W = b.shape[:2]
    if hull is None and skirt_mask is not None: hull = skirt_hull(skirt_mask)
    drawn = np.zeros((H, W), bool)
    deform = 0.
    blend = max(BLEND, int(.18 * F['s']))                      # つなぎの長さ(原型の脚の長さに比例)
    crotch_y = F['oy'] + float(C['crotch'][1]) * F['s']
    geo = {}
    for k, L in enumerate(obs['legs']):
        fy = _src_row(b, L)                                    # 色の見本の行。この行より上を描き直す(すその影の行も含む)
        el, er = L['edges'][fy]
        ys = np.arange(max(0, int(F['oy'])), fy).astype(np.float32)
        if not len(ys): continue
        yy = np.append(ys, np.float32(fy))
        l, r = _leg_edges(C, k, F['s'], F['oy'], F['ox'], F['dx'][k], F['th'][k], yy)
        if np.isnan(l[-1]) or np.isnan(r[-1]): continue
        # 縁ごとに、本当の脚の縁が始まる行(裾・フリルに切られていない一番上の行)でつなぐ。
        # それより下(見本の行まで)は見えている縁そのもの。それより上は原型の縁を、その行の位置と傾きにそろえる
        sl = max(8., SLOPE_LEN * F['s'])
        for c, base_e in ((0, l), (1, r)):
            jy = int(min(L['join'][c], fy))
            g = _slope(L, jy, side=c)[c]
            vis = np.array([L['edges'].get(int(y), (np.nan, np.nan))[c] for y in yy], np.float32)
            fixed, d = _join_edge(base_e, yy, jy, float(L['edges'][jy][c]), g, blend, sl)
            low = yy >= jy; fixed[low] = np.where(np.isnan(vis[low]), fixed[low], vis[low])
            base_e[:] = fixed; deform = max(deform, d)
        geo[k] = (L, fy, el, er, ys, l[:-1], r[:-1])
    if 0 in geo and 1 in geo:                                  # 股より上: 左の脚の内側と右の脚の内側をくっつける(すき間を作らない)
        y0_ = max(geo[0][4][0], geo[1][4][0]); y1_ = min(crotch_y, geo[0][4][-1], geo[1][4][-1])
        for y in np.arange(np.ceil(y0_), np.floor(y1_) + 1):
            i0 = int(y - geo[0][4][0]); i1 = int(y - geo[1][4][0])
            r0, l1 = geo[0][6][i0], geo[1][5][i1]
            if np.isnan(r0) or np.isnan(l1): continue
            geo[0][6][i0] = max(r0, l1) + 2; geo[1][5][i1] = min(l1, r0) - 2
    for k, (L, fy, el, er, ys, l, r) in sorted(geo.items()):
        row = b[fy, el:er + 1].copy(); lw, rw = _line_w(row)
        n_ = len(row) - lw - rw
        if n_ > 6:                                             # 線の内側は横にならしてから伸ばす(細い影・ハイライトが縦のすじに伸びないように)
            k_ = max(3, n_ // 5); mid_ = row[lw:len(row) - rw]
            pad_ = np.concatenate([np.repeat(mid_[:1], k_, 0), mid_, np.repeat(mid_[-1:], k_, 0)])
            ker = np.ones(2 * k_ + 1, np.float32) / (2 * k_ + 1)
            row[lw:len(row) - rw] = np.stack([np.convolve(pad_[:, c], ker, 'valid') for c in range(4)], 1)
        mid_col = np.median(row[len(row) // 3: 2 * len(row) // 3 + 1], axis=0)        # 脚の中ほどの色(股より上の内側に使う)
        inner_is_right = (k == 0)
        for i, y in enumerate(ys.astype(int)):
            lx, rx = float(l[i]), float(r[i])
            if np.isnan(lx) or np.isnan(rx) or rx - lx < 2: continue
            x0, x1 = int(np.floor(lx)), int(np.ceil(rx))
            xs_ = np.arange(x0, x1 + 1); xs_ = xs_[(xs_ >= 0) & (xs_ < W)]
            if not len(xs_): continue
            # 描くのはスカートの外形(凸包: すそのギザギザ・フリルの間も含む)の中だけ。腰はスカートの中。
            # 見本の行より上の、見えている脚の画素(すその影の帯など)も塗り直す(現行の延ばし方と同じ)
            hem_x = obs['hem'][xs_]
            if hull is None: keep = np.ones(len(xs_), bool)
            else:                                              # スカートの中と、すその帯(この脚の列で一番高い裾より下)の凸包の中
                hv = hem_x[hem_x >= 0]
                keep = skirt_mask[y, xs_] | (hull[y, xs_] & (len(hv) > 0 and y >= hv.min()))   # すそのフリルの間も埋める(持ち上げた時に切れ込みが残らない。現行の延ばし方と同じ)
                if y >= L['first']: keep |= L['mask'][y, xs_]   # 見えている脚の画素は見本の行まで塗り直す(すその影の帯を残さない)
            if y < L['first']: keep |= (hem_x >= 0) & (y > hem_x) & (b[y, xs_, 3] < .5)   # 裾と見えている脚の間の透明な帯は埋める
            # 線の幅はそのまま、中だけ伸び縮み(線が太らない)
            n = len(row); out = np.empty((len(xs_), 4), np.float32)
            d0 = xs_ - x0; d1 = x1 - xs_
            mid = (d0 >= lw) & (d1 >= rw)
            u = (xs_ - lx - lw) / max(rx - lx - lw - rw, 1)
            out[mid] = row[np.clip(np.round(lw + u[mid] * (n - lw - rw - 1)).astype(int), lw, n - 1 - rw)]
            out[d0 < lw] = row[np.clip(d0[d0 < lw], 0, n - 1)]
            out[(d1 < rw) & ~(d0 < lw)] = row[np.clip(n - 1 - d1[(d1 < rw) & ~(d0 < lw)], 0, n - 1)]
            fade = max(3., CROTCH_FADE * F['s'])                         # 股より上は左右の脚がつながる: 内側の線と影は描かず、中の色へ寄せる
            if y < crotch_y + fade:                            # (股の下 fade 行で元の描き方へ戻す。色の段を作らない)
                k_ = np.clip((crotch_y + fade - y) / fade, 0, 1)
                uu = np.clip(u, 0, 1); side = uu if inner_is_right else 1 - uu
                t = np.clip((side - .5) / .5, 0, 1); t = t * t * (3 - 2 * t) * k_
                inner_line = (d1 < rw) if inner_is_right else (d0 < lw)
                if y < crotch_y: t[inner_line] = 1.
                else: t[inner_line] = 0.                       # 股より下の内側の線はそのまま描く(股の切れ込みの縁を消さない)
                out = out * (1 - t[:, None]) + mid_col[None, :] * t[:, None]
            if y >= L['first']:                                # 見えていた脚の行: 新しい線の外に残る元の脚は消す(段が残らないように)
                outside = L['mask'][y].copy(); outside[max(0, x0):min(W, x1 + 1)] = False; b[y, outside, 3] = 0
            b[y, xs_[keep], :3] = out[keep, :3]; b[y, xs_[keep], 3] = 1.; drawn[y, xs_[keep]] = True
        # 見本の行より下でも、裾に隠れている所に元の脚の穴(裾の影の帯など)があれば、見えている脚の幅で埋める。
        # スカートの中だけなので、止まっている時の見た目は変わらない
        hem_seg = obs['hem'][max(0, el):er + 1]; hem_max = int(hem_seg.max()) if len(hem_seg) else -1
        n = len(row)
        for y in range(fy, min(H, hem_max + 1)):
            x0, x1 = L['edges'].get(y, (el, er))
            xs_ = np.arange(max(0, x0), min(W, x1 + 1))
            if not len(xs_) or hull is None: continue
            sel = (b[y, xs_, 3] < .5) & hull[y, xs_]
            if not sel.any(): continue
            u = (xs_ - x0) / max(x1 - x0, 1)
            src = row[np.clip(np.round(u * (n - 1)).astype(int), 0, n - 1)]
            b[y, xs_[sel], :3] = src[sel, :3]; b[y, xs_[sel], 3] = 1.; drawn[y, xs_[sel]] = True
    # スカートに隠れている所(見えている脚より上)で、描いた脚の外に残ったもの(元の脚の線の切れ端・半透明の名残)は消す。
    # 止まっている時はスカートの下なので見た目は変わらない。脚の列のまわりだけ(腕・手は触らない)
    if skirt_mask is not None and geo:
        near = np.zeros((H, W), bool)
        for L in obs['legs']: near |= _near_leg(obs, L, 12)
        near |= cv2.dilate(drawn.astype(np.uint8), np.ones((1, 2 * NEAR_PX + 1), np.uint8)).astype(bool)   # 描いた脚の横 NEAR_PX まで
        rows = np.zeros((H, W), bool); rows[:min(L['first'] for L in obs['legs'])] = True
        grown = cv2.dilate(drawn.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        b[(hull if hull is not None else skirt_mask) & rows & near & ~grown, 3] = 0   # 現行の延ばし方と同じく、スカートの外形の中
    return b, deform


def clear_hidden(body_pre, obs, skirt_mask):
    """スカートの中に残っている元の脚のかけら(見えている脚とつながっている物だけ)を消す。原型の脚と二重にならないように。
    腕・手など、見えている脚とつながっていない物は消さない。"""
    b = body_pre.copy(); a = b[..., 3] > .5
    y0 = obs['top'] + int(.25 * (obs['bottom'] - obs['top']))
    reg = a.copy(); reg[:y0] = False
    n, lab = cv2.connectedComponents(reg.astype(np.uint8))
    ids = set()
    for L in obs['legs']: ids |= set(np.unique(lab[L['mask']]).tolist())
    ids.discard(0)
    if not ids: return b
    kill = np.isin(lab, list(ids)) & skirt_mask
    for L in obs['legs']: kill &= ~L['mask'] | (np.arange(b.shape[0])[:, None] < L['first'])
    b[..., 3] = np.where(kill, 0, b[..., 3])
    return b


# ---------------------------------------------------------------- 採点
def _run_edges(ba, y, cx):
    """行 y で、列 cx を含む、つながった不透明の区間の (左端, 右端)。cx が透明なら近い方の区間。"""
    row = ba[y]; W = len(row); x = int(round(cx))
    if not 0 <= x < W: return None
    if not row[x]:
        xs = np.flatnonzero(row)
        if not len(xs): return None
        x = int(xs[np.argmin(np.abs(xs - x))])
    l = x
    while l > 0 and row[l - 1]: l -= 1
    r = x
    while r < W - 1 and row[r + 1]: r += 1
    return l, r


def _edges_of(ba, y, cx, half):
    row = np.flatnonzero(ba[y, max(0, int(cx - half)):int(cx + half)])
    if not len(row): return None
    off = max(0, int(cx - half)); return off + row.min(), off + row.max()


def measure(obs, body, zone, skirt_union):
    """候補によらず同じ物差し。
    脚ごと: 見えている脚の一致(IoU)、裾のつなぎ目の段差(px)と折れ角(度)。
    全体: 持ち上げた時に見えるはずの所の被覆率、スカートの外へのはみ出し、描き足した所の二重線。"""
    zones, defects = {}, dict(はみ出しpx=0, 折れ角=0)
    ba = body[..., 3] > .5
    for k, L in enumerate(obs['legs']):
        name = '左脚' if k == 0 else '右脚'
        vis = L['mask']; below = np.zeros_like(vis); below[L['first']:] = True
        iou = float((ba & vis).sum() / max(1, (vis | (ba & below & _near_leg(obs, L))).sum()))
        cx = float(np.mean(L['edges'][L['clean_first']]))
        jump, ang, bad = 0., 0., False
        for c in (0, 1):                                       # 縁ごとに、本当の脚の縁が始まる行(つなぎ目)の上下で比べる
            j = L['join'][c]
            e_lo = [_run_edges(ba, y, cx) for y in range(j + 2, j + 14)]
            e_hi = [_run_edges(ba, y, cx) for y in range(j - 14, j - 2)]
            if any(e is None for e in e_hi) or any(e is None for e in e_lo): bad = True; break
            lo = np.array([e[c] for e in e_lo], np.float32); hi = np.array([e[c] for e in e_hi], np.float32)
            tl = -np.arange(j + 2, j + 14, dtype=np.float32); th = -np.arange(j - 14, j - 2, dtype=np.float32)
            pl = np.polyfit(tl, lo, 1); ph = np.polyfit(th, hi, 1)
            jump = max(jump, abs(np.polyval(pl, -j) - np.polyval(ph, -j)))
            ang = max(ang, abs(np.degrees(np.arctan(pl[0]) - np.arctan(ph[0]))))
        if bad:
            zones[name] = dict(IoU=iou, 最大ずれpx=99., 平均ずれpx=99.); defects['折れ角'] = 90; continue
        zones[name] = dict(IoU=iou, 最大ずれpx=round(float(jump), 1), 平均ずれpx=round(float(jump), 1))
        defects['折れ角'] = max(defects['折れ角'], int(round(ang)))
    zones['持ち上げた時'] = dict(IoU=float((ba & zone).sum() / max(1, zone.sum())), 最大ずれpx=0., 平均ずれpx=0.)
    up = np.zeros_like(ba); up[:min(L['first'] for L in obs['legs'])] = True
    legcols = np.zeros_like(ba)
    for L in obs['legs']: legcols |= _near_leg(obs, L, 80)
    yy = np.arange(ba.shape[0])[:, None]; hem = obs['hem'][None, :]
    below_hem = (hem >= 0) & (yy > hem)                    # 裾より下は見えている脚の所。はみ出しは裾より上でスカートの外に出た所だけ
    defects['はみ出しpx'] = int((ba & up & legcols & ~skirt_union & ~below_hem & (yy > obs['top'])).sum())
    defects['二重線px'] = double_lines(body, obs)
    defects['くねりpx'] = wiggle(body, obs)
    return zones, defects


def wiggle(body, obs):
    """描き足した脚の縁の不自然な曲がり: 持ち上げた時に見える高さから裾まで、左右の縁を2次式で近似した時の最大の外れ(px)。
    まっすぐ・なだらかな太ももは小さく、こぶ・くびれ・S字は大きい。"""
    ba = body[..., 3] > .5; worst = 0.
    ytop = int(obs['top'] + .4 * (obs['bottom'] - obs['top']))
    for L in obs['legs']:
        j = L['first']; cx = np.mean(L['edges'][L['clean_first']]); half = (L['edges'][L['clean_first']][1] - L['edges'][L['clean_first']][0]) * .5 + 60
        ys, es = [], []
        for y in range(ytop, max(j, L.get('src', j))):           # 描き直した所(色の見本の行まで)全部
            e = _edges_of(ba, y, cx, half)
            if e is not None: ys.append(y); es.append(e)
        if len(ys) < 10: continue
        ys = np.array(ys, np.float32); es = np.array(es, np.float32)
        for c in (0, 1):
            p = np.polyfit(ys, es[:, c], 2); worst = max(worst, float(np.abs(es[:, c] - np.polyval(p, ys)).max()))
    return int(round(worst))


def _near_leg(obs, L, pad=10):
    m = np.zeros((obs['H'], obs['W']), bool)
    l = min(e[0] for e in L['edges'].values()); r = max(e[1] for e in L['edges'].values())
    m[:, max(0, l - pad):r + pad + 1] = True; return m


def double_lines(body, obs):
    """描き足した所(裾より上)の、縁から4px以上内側にある暗い線の画素数。"""
    a = body[..., 3] > .5; lum = body[..., :3] @ np.array([.299, .587, .114], np.float32)
    inner = cv2.erode(a.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    z = np.zeros_like(a)
    for L in obs['legs']: z[obs['top']:L['first'], :] |= _near_leg(obs, L)[obs['top']:L['first'], :]
    return int((inner & z & (lum < .45)).sum())


def _color_diff(body, current, region):
    """region の中で、両方に脚が描かれている所の色差(Lab)の中央値。比べる所が少なければ 0"""
    m = region & (body[..., 3] > .5) & (current[..., 3] > .5)
    if m.sum() < 100: return 0.
    a = cv2.cvtColor(np.ascontiguousarray(body[..., :3], np.float32), cv2.COLOR_RGB2LAB)
    c = cv2.cvtColor(np.ascontiguousarray(current[..., :3], np.float32), cv2.COLOR_RGB2LAB)
    return float(np.median(np.linalg.norm(a[m] - c[m], axis=1)))


def run(body_pre, skirt, current_body, mode='compare', root=None, pose='front'):
    """返り値: (body, 報告, 作った層)。current_body は今まで通り(extend_legs)の結果。
    pose: キャラの体の向き(既定 front)。向きの違う原型は候補にしない(ID を手で指定した時だけ使う)。"""
    obs = observe(body_pre, skirt)
    if obs is None or not obs['legs']:
        return current_body, dict(モード=mode, 結果=dict(判定='対象外', 採用='current', 理由='スカートの下に見える脚が無い')), {}
    zone = need_zone(obs)
    sk_union = skirt[..., 3] > .5
    hull = skirt_hull(sk_union)
    cleared = clear_hidden(body_pre, obs, sk_union)
    def pack(i, body, deform=0., extra=None):
        z, d = measure(obs, body, zone, sk_union)
        return dict(id=i, ok=True, zones=z, defects=d, deform=deform, **(extra or {}))
    results = [pack('current', current_body)]; made = {'current': current_body}
    bases, rejected = registry.load_all('leg', root)
    contours = {}
    for b in bases:
        if b.get('pose', 'front') != pose and mode != b['id']:
            results.append(dict(id=b['id'], ok=False, why=f"体の向きが違う(原型 {b.get('pose')}、キャラ {pose})")); continue
        try:
            C = load_contour(b); F = fit(C, obs)
            if F is not None: contours[b['id']] = (C, F)
            if F is None: results.append(dict(id=b['id'], ok=False, why='両脚が見えていない・合わせられない')); continue
            if F['maxres'] > MISFIT * F['s']:
                results.append(dict(id=b['id'], ok=False, why=f"原型の脚の形が見えている脚と合わない(縁のずれ最大 {F['maxres']:.0f}px)", fit=F)); continue
            body, deform = draw(cleared, obs, C, F, sk_union, hull)
            body = keep_visible(body, current_body, sk_union, obs)
            wmin = min(float(np.subtract(*L['edges'][L['clean_first']][::-1])) for L in obs['legs'])
            if deform > BEND_W * wmin:
                results.append(dict(id=b['id'], ok=False, why=f'裾のつなぎで、見えている脚の幅の{int(BEND_W*100)}%より大きく曲げないと合わない(最大 {deform:.0f}px、脚の幅 {wmin:.0f}px)', fit=F)); continue
            de = _color_diff(body, current_body, sk_union)
            if de > COLOR_DE:
                results.append(dict(id=b['id'], ok=False, why=f'スカートに隠れた脚の色が現行と大きく違う(色差 {de:.1f})。元の絵の描き込みを消してしまう', fit=F)); continue
            if deform > MISFIT * 1.5 * F['s']:
                results.append(dict(id=b['id'], ok=False, why=f'裾のつなぎで原型を大きく曲げないと合わない(最大 {deform:.0f}px)', fit=F)); continue
            results.append(pack(b['id'], body, deform, dict(fit={k: (round(v, 3) if isinstance(v, float) else v) for k, v in F.items()})))
            made[b['id']] = body
        except Exception as e:
            results.append(dict(id=b['id'], ok=False, why=f'{type(e).__name__}: {e}'))
    v = select.choose(results, mode)
    rep = dict(モード=mode, 外した原型=rejected, 結果=v,
               採点={r['id']: {k: r.get(k) for k in ('zones', 'defects', 'deform', 'fit', 'why') if r.get(k) is not None} for r in results})
    rep['接触用の脚'] = contact_legs(obs, contours, v, results)
    return made.get(v['採用'], current_body), rep, made


def keep_visible(body, current_body, sk_union, obs, pad=8):
    """見えている脚のうち、裾に切られていない本当の縁の行(縁ごとの join から下)は、今まで通りの絵のまま残す。
    原型で描き直すのは、スカートの中と、裾・フリルに切られた縁の行だけ。元の絵の描線をそのまま使う。"""
    vis = ~sk_union
    H, W = vis.shape
    keep = np.zeros((H, W), bool)
    for L in obs['legs']:
        cx = int(round(np.mean(L['edges'][L['clean_first']])))
        lo = max(0, min(e[0] for e in L['edges'].values()) - pad); hi = min(W, max(e[1] for e in L['edges'].values()) + pad + 1)
        keep[L['join'][0]:, lo:cx] = True
        keep[L['join'][1]:, cx:hi] = True
    keep &= vis
    out = body.copy()
    out[keep] = current_body[keep]
    return out


# ---------------------------------------------------------------- 布(スカート)との接触に渡す脚の縁
def contact_legs(obs, contours, verdict, results):
    """スカートの中の脚の左右の縁(行ごと、画像 px)。布の端が脚の外側の縁より内へ入らないようにする判定に使う。
    使う脚の形: 推薦・採用の原型 → 合わせられた原型のうち縁のずれがいちばん小さいもの → 見えている脚を上へまっすぐ延ばした推定。
    原型で作った縁でも、見えている脚の行はその縁を使う。キャラ名では分けない。"""
    legs = obs['legs']
    if len(legs) != 2:
        return dict(元='無し', 理由='両脚が見えていない')
    ys = np.arange(obs['top'], obs['bottom'] + 1, CONTACT_STEP, dtype=np.float32)
    bad = {r['id'] for r in results if not r.get('ok') and 'fit' not in r}
    pick = None
    for key in ('推薦', '採用'):
        i = verdict.get(key)
        if i in contours and i not in bad:
            pick = i; break
    if pick is None and contours:
        pick = min(contours, key=lambda i: contours[i][1]['rms'])
    out = []
    for k, L in enumerate(legs):
        if pick is not None:
            C, F = contours[pick]
            l, r = _leg_edges(C, k, F['s'], F['oy'], F['ox'], F['dx'][k], F['th'][k], ys)
        else:
            # 見えている脚の、裾のすぐ下の行の縁を、傾きのまま上へ延ばす(推定)
            fy = np.array(L['fit'], np.float32)
            e = np.array([L['edges'][int(y)] for y in L['fit']], np.float32)
            if len(fy) >= 3:
                a = np.polyfit(fy, e[:, 0], 1); b_ = np.polyfit(fy, e[:, 1], 1)
                l, r = np.polyval(a, ys), np.polyval(b_, ys)
            else:
                l = np.full(len(ys), e[:, 0].mean()); r = np.full(len(ys), e[:, 1].mean())
        l = np.asarray(l, np.float32).copy(); r = np.asarray(r, np.float32).copy()
        for i, y in enumerate(ys):
            if int(y) in L['edges']:                            # 裾・フリルに切られていない縁だけ
                el, er = L['edges'][int(y)]; okl, okr = L['ok'][int(y)]
                if okl: l[i] = el
                if okr: r[i] = er
        ok = np.isfinite(l) & np.isfinite(r) & (r > l)
        if not ok.any():
            return dict(元='無し', 理由='脚の縁を作れない')
        i0, i1 = int(np.argmax(ok)), int(len(ok) - 1 - np.argmax(ok[::-1]))
        seg = slice(i0, i1 + 1)
        if not ok[seg].all():
            idx = np.flatnonzero(ok)
            l[seg] = np.interp(np.arange(i0, i1 + 1), idx, l[idx]); r[seg] = np.interp(np.arange(i0, i1 + 1), idx, r[idx])
        out.append(dict(y0=float(ys[i0]), step=CONTACT_STEP, left=[round(float(x), 1) for x in l[seg]], right=[round(float(x), 1) for x in r[seg]]))
    src = f'原型 {pick}' if pick is not None else '見えている脚を上へ延ばした推定'
    return dict(元=src, 脚=out)
