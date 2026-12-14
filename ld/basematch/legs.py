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
        full = [int(y) for y, w_ in zip(rows, wd) if w_ >= .85 * ref_w]
        y0c = full[0] if full else y0
        fit = [y for y in rows if y0c <= y <= y0c + max(8, FIT_ROWS * (y1 - y0c))]
        legs.append(dict(first=y0, clean_first=y0c, last=y1, fit=fit, edges=e, mask=mm))
    if not legs: return None
    return dict(top=top, bottom=bottom, hem=hem, legs=legs, H=H, W=W)


def need_zone(obs):
    """持ち上げた時に見えるはずの所(固定): 各脚の、見えている一番上の行の幅を、そのまま上へ裾の高さの 60% まで。"""
    z = np.zeros((obs['H'], obs['W']), bool)
    ytop = int(obs['top'] + .4 * (obs['bottom'] - obs['top']))
    for L in obs['legs']:
        l, r = L['edges'][L['first'] + 2] if L['first'] + 2 in L['edges'] else L['edges'][L['first']]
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
            c = split if split is not None else (a + b) / 2; w = max(3, int(.04 * Wd))
            lo, hi = max(a + 1, int(c - w)), min(b - 1, int(c + w))
            if hi <= lo: continue
            k = lo + int(np.argmin(lum[y, lo:hi + 1])); l1, r0 = k, k
        split = (l1 + r0) / 2
        for kk, x in (('outerLeft', a), ('innerLeft', l1), ('innerRight', r0), ('outerRight', b)): pts[kk].append([(x - x0) / Wd, v])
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
def _slope(L, y0, n=15):
    """見えている脚の縁の傾き(上へ1行あたりの x の変化)。y0 から下へ n 行で測る。"""
    ys = [y for y in range(y0, y0 + n) if y in L['edges']]
    if len(ys) < 4: return 0., 0.
    e = np.array([L['edges'][y] for y in ys], np.float32); t = y0 - np.array(ys, np.float32)   # 上へ正
    return float(np.polyfit(t, e[:, 0], 1)[0]), float(np.polyfit(t, e[:, 1], 1)[0])


def _src_row(b, L):
    """色の見本: 見えている脚の上の方で、いちばん明るい行(影の無い所)。現行の extend_legs と同じ選び方。"""
    cand = [y for y in L['fit'] if y in L['edges']]
    lum = [float(np.median(b[y, L['edges'][y][0]:L['edges'][y][1] + 1, :3] @ np.array([.299, .587, .114]))) for y in cand]
    return cand[int(np.argmax(lum))]


def _line_w(row):
    """行の両端の線(暗い画素)の幅"""
    lum = row[:, :3] @ np.array([.299, .587, .114]); dark = lum < .55
    l = 0
    while l < len(row) // 3 and dark[l]: l += 1
    r = 0
    while r < len(row) // 3 and dark[len(row) - 1 - r]: r += 1
    return l, r


def draw(body_pre, obs, C, F, skirt_mask=None):
    """原型の脚を、裾に隠れた所と、見本の行より上を描く。見えている脚の縁へは、位置と傾きの両方をそろえてつなぐ。
    返り値: (body, 変形量px = 原型の線から動かした最大量)"""
    b = body_pre.copy(); H, W = b.shape[:2]
    deform = 0.
    blend = max(BLEND, int(.18 * F['s']))                      # つなぎの長さ(原型の脚の長さに比例)
    crotch_y = F['oy'] + float(C['crotch'][1]) * F['s']
    geo = {}
    for k, L in enumerate(obs['legs']):
        fy = _src_row(b, L)                                    # この行より上を描き直す(すその影の行も含む)
        el, er = L['edges'][fy]; gl, gr = _slope(L, fy)
        ys = np.arange(max(0, int(F['oy'])), fy).astype(np.float32)
        if not len(ys): continue
        yy = np.append(ys, np.float32(fy))
        l, r = _leg_edges(C, k, F['s'], F['oy'], F['ox'], F['dx'][k], F['th'][k], yy)
        if np.isnan(l[-1]) or np.isnan(r[-1]): continue
        bl = (l[-1] - l[-2]) * -1 if len(l) > 1 else 0.; br = (r[-1] - r[-2]) * -1 if len(r) > 1 else 0.   # 原型の、上へ1行あたりの傾き
        t = fy - yy; w = np.clip(1 - t / blend, 0, 1); w = w * w * (3 - 2 * w)      # なめらかに 1→0
        offl = (el - l[-1] + (gl - bl) * t) * w; offr = (er - r[-1] + (gr - br) * t) * w
        l = l + offl; r = r + offr
        deform = max(deform, float(np.nanmax(np.abs(offl))), float(np.nanmax(np.abs(offr))))
        geo[k] = (L, fy, el, er, ys, l, r)
    if 0 in geo and 1 in geo:                                  # 股より上: 左の脚の内側と右の脚の内側をくっつける(すき間を作らない)
        y0_ = max(geo[0][4][0], geo[1][4][0]); y1_ = min(crotch_y, geo[0][4][-1], geo[1][4][-1])
        for y in np.arange(np.ceil(y0_), np.floor(y1_) + 1):
            i0 = int(y - geo[0][4][0]); i1 = int(y - geo[1][4][0])
            r0, l1 = geo[0][6][i0], geo[1][5][i1]
            if np.isnan(r0) or np.isnan(l1): continue
            geo[0][6][i0] = max(r0, l1) + 2; geo[1][5][i1] = min(l1, r0) - 2
    for k, (L, fy, el, er, ys, l, r) in sorted(geo.items()):
        row = b[fy, el:er + 1].copy(); lw, rw = _line_w(row)
        mid_col = np.median(row[len(row) // 3: 2 * len(row) // 3 + 1], axis=0)        # 脚の中ほどの色(股より上の内側に使う)
        inner_is_right = (k == 0)
        for i, y in enumerate(ys.astype(int)):
            lx, rx = float(l[i]), float(r[i])
            if np.isnan(lx) or np.isnan(rx) or rx - lx < 2: continue
            x0, x1 = int(np.floor(lx)), int(np.ceil(rx))
            xs_ = np.arange(x0, x1 + 1); xs_ = xs_[(xs_ >= 0) & (xs_ < W)]
            if not len(xs_): continue
            keep = np.ones(len(xs_), bool) if skirt_mask is None else skirt_mask[y, xs_]   # 止まっている時にスカートの外へ出る所は描かない(腰はスカートの中)
            hem_x = obs['hem'][xs_]
            if y < L['first']: keep |= (hem_x >= 0) & (y > hem_x) & (b[y, xs_, 3] < .5)   # 裾と見えている脚の間の透明な帯(裾の影の所)は埋める。見えている脚の行は変えない
            # 線の幅はそのまま、中だけ伸び縮み(線が太らない)
            n = len(row); out = np.empty((len(xs_), 4), np.float32)
            d0 = xs_ - x0; d1 = x1 - xs_
            mid = (d0 >= lw) & (d1 >= rw)
            u = (xs_ - lx - lw) / max(rx - lx - lw - rw, 1)
            out[mid] = row[np.clip(np.round(lw + u[mid] * (n - lw - rw - 1)).astype(int), lw, n - 1 - rw)]
            out[d0 < lw] = row[np.clip(d0[d0 < lw], 0, n - 1)]
            out[(d1 < rw) & ~(d0 < lw)] = row[np.clip(n - 1 - d1[(d1 < rw) & ~(d0 < lw)], 0, n - 1)]
            fade = max(3., .05 * F['s'])                         # 股より上は左右の脚がつながる: 内側の線と影は描かず、中の色へ寄せる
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
            b[y, xs_[keep], :3] = out[keep, :3]; b[y, xs_[keep], 3] = 1.
        # 見本の行より下でも、裾に隠れている所に元の脚の穴(裾の影の帯など)があれば、見えている脚の幅で埋める。
        # スカートの中だけなので、止まっている時の見た目は変わらない
        hem_seg = obs['hem'][max(0, el):er + 1]; hem_max = int(hem_seg.max()) if len(hem_seg) else -1
        n = len(row)
        for y in range(fy, min(H, hem_max + 1)):
            x0, x1 = L['edges'].get(y, (el, er))
            xs_ = np.arange(max(0, x0), min(W, x1 + 1))
            if not len(xs_) or skirt_mask is None: continue
            sel = (b[y, xs_, 3] < .5) & skirt_mask[y, xs_]
            if not sel.any(): continue
            u = (xs_ - x0) / max(x1 - x0, 1)
            src = row[np.clip(np.round(u * (n - 1)).astype(int), 0, n - 1)]
            b[y, xs_[sel], :3] = src[sel, :3]; b[y, xs_[sel], 3] = 1.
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
        j = L['first']; cx = np.mean(L['edges'][j]); half = (L['edges'][j][1] - L['edges'][j][0]) * .5 + 40
        e_lo = [_edges_of(ba, y, cx, half) for y in range(j + 2, j + 14)]
        e_hi = [_edges_of(ba, y, cx, half) for y in range(j - 14, j - 2)]
        if any(e is None for e in e_hi) or any(e is None for e in e_lo):
            zones[name] = dict(IoU=iou, 最大ずれpx=99., 平均ずれpx=99.); defects['折れ角'] = 90; continue
        lo = np.array(e_lo, np.float32); hi = np.array(e_hi, np.float32)
        tl = -np.arange(j + 2, j + 14, dtype=np.float32); th = -np.arange(j - 14, j - 2, dtype=np.float32)
        jump, ang = 0., 0.
        for c in (0, 1):
            pl = np.polyfit(tl, lo[:, c], 1); ph = np.polyfit(th, hi[:, c], 1)
            jump = max(jump, abs(np.polyval(pl, -j) - np.polyval(ph, -j)))
            ang = max(ang, abs(np.degrees(np.arctan(pl[0]) - np.arctan(ph[0]))))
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
        for y in range(ytop, j):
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


def run(body_pre, skirt, current_body, mode='compare', root=None, pose='front'):
    """返り値: (body, 報告, 作った層)。current_body は今まで通り(extend_legs)の結果。
    pose: キャラの体の向き(既定 front)。向きの違う原型は候補にしない(ID を手で指定した時だけ使う)。"""
    obs = observe(body_pre, skirt)
    if obs is None or not obs['legs']:
        return current_body, dict(モード=mode, 結果=dict(判定='対象外', 採用='current', 理由='スカートの下に見える脚が無い')), {}
    zone = need_zone(obs)
    sk_union = skirt[..., 3] > .5
    cleared = clear_hidden(body_pre, obs, sk_union)
    def pack(i, body, deform=0., extra=None):
        z, d = measure(obs, body, zone, sk_union)
        return dict(id=i, ok=True, zones=z, defects=d, deform=deform, **(extra or {}))
    results = [pack('current', current_body)]; made = {'current': current_body}
    bases, rejected = registry.load_all('leg', root)
    for b in bases:
        if b.get('pose', 'front') != pose and mode != b['id']:
            results.append(dict(id=b['id'], ok=False, why=f"体の向きが違う(原型 {b.get('pose')}、キャラ {pose})")); continue
        try:
            C = load_contour(b); F = fit(C, obs)
            if F is None: results.append(dict(id=b['id'], ok=False, why='両脚が見えていない・合わせられない')); continue
            if F['maxres'] > MISFIT * F['s']:
                results.append(dict(id=b['id'], ok=False, why=f"原型の脚の形が見えている脚と合わない(縁のずれ最大 {F['maxres']:.0f}px)", fit=F)); continue
            body, deform = draw(cleared, obs, C, F, sk_union)
            if deform > MISFIT * 1.5 * F['s']:
                results.append(dict(id=b['id'], ok=False, why=f'裾のつなぎで原型を大きく曲げないと合わない(最大 {deform:.0f}px)', fit=F)); continue
            results.append(pack(b['id'], body, deform, dict(fit={k: (round(v, 3) if isinstance(v, float) else v) for k, v in F.items()})))
            made[b['id']] = body
        except Exception as e:
            results.append(dict(id=b['id'], ok=False, why=f'{type(e).__name__}: {e}'))
    v = select.choose(results, mode)
    rep = dict(モード=mode, 外した原型=rejected, 結果=v,
               採点={r['id']: {k: r.get(k) for k in ('zones', 'defects', 'deform', 'fit', 'why') if r.get(k) is not None} for r in results})
    return made.get(v['採用'], current_body), rep, made
