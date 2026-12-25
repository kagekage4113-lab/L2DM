# -*- coding: utf-8 -*-
"""骨(関節の点)を、キャラの絵から自動で測る。

考え方(どのキャラ・どの絵柄にも同じに使う。キャラ名で分ける処理は書かない):
  1. 体だけの絵(C1 / R01。髪・首・スカートが消してあり、立ち絵と同じ位置)の形を使う。無ければ組み立てた層、それも無ければ立ち絵の外形。
  2. 腕は、体の外側の線を上からたどる。肩の角(外形が横から縦へ変わる所)、腕と胴のすき間、手先(腕の帯が終わる所)を見つける。
  3. 手首は袖口(肌の始まる所)か、腕で一番細い所。肘は、腕の芯を2本の直線で一番よく表せる折れ目。
  4. 脚は、下から2本の帯を上へたどる。膝は、腿とふくらはぎの間の細い所。写っていない所は、腕の長さから人の比率で推し量る。
  5. 長さの基準はすべて絵の中の長さ(腕の長さ・太さ)。画素の決め打ちはしない。
座標は元絵(立ち絵)の画素、y は下向き。右側は左右反転して同じ計算をする。
測り方と信頼度は点ごとに notes に残す。絵から直接測れず比率で置いた点は estimated=True。
"""
import os, json
import numpy as np
import cv2

# ---- 人の比率(腕の長さ A = 肩→肘→手首 を1とする)。chars の20体を目で見た目安から決めた、全キャラ共通の値
HAND = .222          # 手先までの道のりのうち、手(手首から先)の割合
ELBOW = .53          # 肩→手首のうち、上腕の割合
ELBOW_SD = .05
HIP = 1.0            # 肩の高さ → 股関節の高さ
CROTCH = .12         # 股(また)から股関節まで
THIGH = .83          # 股関節 → 膝
SHANK = .82          # 膝 → 足首
FOOT = .28           # 足首 → 靴の底
HIP_X = .19          # 体の中心 → 股関節(横)
ARM_R = .075         # 上腕の太さの半分(これより太い分は袖とみる)
CORNER_W = 1.35      # 肩の角を選ぶ時の、横の重み
S_IN, S_DOWN = .50, .90    # 肩の角 → 肩の関節(上腕の太さの半分の倍)


def runs(row):
    """1行の中の、続いている区間 [(x0, x1)] (x1 を含む)"""
    d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def smooth(v, k):
    v = np.asarray(v, float); k = min(max(1, int(k) | 1), max(1, (len(v) - 1) | 1))
    if k < 3 or len(v) < 3: return v
    p = k // 2; e = np.pad(v, p, mode='edge')
    return np.convolve(e, np.ones(k) / k, 'valid')


class NotFound(Exception): pass


# ================================================================ 腕(画面の左の腕として測る)
def _shoulder_corner(m, top, neck_x, reach):
    """外形が横から縦へ変わる所。x にやや重みを置き、襟・肩のフリルより外側の肩を選ぶ。"""
    ys = np.arange(top, min(len(m), top + reach)); best = None
    for y in ys:
        xs = np.flatnonzero(m[y, :int(neck_x)])
        if not len(xs): continue
        v = CORNER_W * xs[0] + y
        if best is None or v < best[0]: best = (v, int(xs[0]), int(y))
    if best is None: raise NotFound('肩の外形が見つからない')
    return np.array(best[1:], float)


def _follow_arm(m, mo, y0, axis_x, H, scale):
    """肩から下へ、一番外側の帯をたどる。m: 体の形、mo: 細いリボンや指を消した形(これでたどり、手先だけ m で延ばす)。
    戻り値: 行ごとの (y, x0, x1, 胴と離れているか), 終わり方。胴とくっついている行の x1 は仮の値"""
    out = []; prev = None; w_free = None; nf = 0; cand = None; gap_min = max(2, .003 * scale); need = .02 * scale; end = 'edge'; y = y0
    while y < H:
        rs = [r for r in runs(mo[y]) if r[0] < axis_x]
        if prev is not None: rs = [r for r in rs if r[0] <= prev[1] + 2 and r[1] >= prev[0] - 2]
        if not rs:
            if w_free is None and prev is not None:     # 肩のフリルなどが途切れた: その行の一番外側から続ける
                rs = [r for r in runs(mo[y]) if r[0] < axis_x]
            if not rs: end = 'tip'; break
        x0, x1 = rs[0]
        if w_free is not None and out[-1][3]:           # 離れて下りてきた帯が分かれた: 指・親指のすき間なので、手の幅の中ならまとめる
            for r in rs[1:]:
                if r[0] - x1 < .8 * w_free and r[1] <= out[-1][2] + .15 * w_free: x1 = r[1]
        nxt = [r for r in runs(mo[y]) if r[0] > x1 + gap_min]
        w = x1 - x0 + 1; free = x1 < axis_x - .01 * scale and bool(nxt or w_free is not None)
        if free and w_free is not None and w > 1.8 * w_free and out[-1][3]: free = False   # 胴・スカートに触れた
        if free:
            nf += 1; cand = w if nf == 1 else .93 * cand + .07 * w; prev = (x0, x1)
            if nf >= need: w_free = cand
        else:
            nf = 0; prev = (x0, x0 + (w_free if w_free is not None else .10 * scale)); x1 = prev[1]
        # 外側の線が急に内へ飛んだら、手先を過ぎて胴・スカート・脚に移った
        if len(out) > 4 and w_free is not None and x0 - out[-4][1] > .5 * w_free and not free: out = out[:-3]; end = 'tip'; break
        out.append((y, x0, x1, free)); y += 1
    if end == 'tip' and out and out[-1][3]:              # 指先: 消す前の形で下へ延ばす
        p = out[-1]; y = p[0] + 1; lim = 1.3 * (w_free or 0)
        while y < H and y - p[0] < 1.6 * lim:
            q = [r for r in runs(m[y]) if r[0] <= out[-1][2] and r[1] >= out[-1][1] and r[1] - r[0] < lim]
            if not q: break
            out.append((y, q[0][0], q[-1][1], True)); y += 1
    return out, end


def _skin_mask(lab, refs):
    """手の色(明るい肌と影の肌)のどちらかと色合いが近い所。暗い線は除く。"""
    L, a, b = lab[..., 0].astype(float), lab[..., 1].astype(float) - 128, lab[..., 2].astype(float) - 128
    c = np.hypot(a, b); out = np.zeros(L.shape, bool)
    for L0, a0, b0 in refs:
        c0 = max(np.hypot(a0, b0), 3.0); cosd = (a * a0 + b * b0) / np.maximum(c * c0, 1e-3)
        out |= (cosd > np.cos(np.radians(17))) & (c > .6 * c0) & (c < 1.8 * c0 + 5) & (np.abs(L - L0) < 38)
    return out


def measure_arm(m, lab, top, neck, axis):
    """m: 体の形(bool)、lab: 色(cv2 Lab)、neck: 首の中心、axis(y): 体の中心の x。画面の左の腕を測る。"""
    H, W = m.shape; notes = {}; conf = {}; est = {}
    body_h = np.flatnonzero(m.any(1))[-1] - top
    corner = _shoulder_corner(m, top, neck[0], int(.30 * body_h))
    d = max(3, int(.022 * body_h)); mo = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d))) > 0
    seg, end = _follow_arm(m, mo, int(corner[1]), axis(corner[1]) - 2, H, body_h)
    if len(seg) < 20: raise NotFound('腕の帯が見つからない')
    Y = np.array([s[0] for s in seg]); X0 = np.array([s[1] for s in seg], float); X1 = np.array([s[2] for s in seg], float); F = np.array([s[3] for s in seg])
    # 肩のフリルなどの短いすき間を除き、続いて離れている一番長い所から下を腕とみる
    st = runs(F); st = [r for r in st if r[1] - r[0] >= .02 * body_h]
    if st: F[:st[0][0]] = False
    nfree = int(F.sum())
    if not st or nfree < 12: raise NotFound('腕と胴の間にすき間が無く、腕を分けられない')
    fi = np.flatnonzero(F); a0 = fi[0]               # 腕が胴と離れ始める行
    mid = (X0 + X1) / 2
    hidden = end == 'edge' or not F[-5:].any()        # 手先が絵の外、または胴・スカートの中へ入った
    k = max(3, int(.012 * body_h))
    # 上腕の太さ(傾きを直した幅)。離れ始めてから少し下で測る
    def perp(i):
        i0, i1 = max(a0, i - 3 * k), min(len(Y) - 1, i + 3 * k)
        t = np.arctan2(mid[i1] - mid[i0], Y[i1] - Y[i0]) if i1 > i0 else 0
        return (X1[i] - X0[i] + 1) * np.cos(t)
    if hidden:
        # 手先が見えない姿勢(前で手を組むなど): 肘は外側の線が一番外へ出た所、手首はその先の線の向きへ、人の比率で置く
        r = .5 * np.median([perp(i) for i in fi[:max(1, len(fi) // 2)]])
        rj = min(r, ARM_R * 1.2 * (Y[-1] - corner[1])); S = corner + [S_IN * rj, S_DOWN * rj]
        j = int(np.argmin(smooth(X0, 4 * k))); E = np.array([X0[j] + r, Y[j]], float)
        d = np.array([X0[-1] + r, Y[-1]], float) - E; n = np.hypot(*d); up = np.hypot(*(E - S))
        if n < .3 * up: d = np.array([0, 1.]); n = 1
        W_ = E + d / n * up * (1 - ELBOW) / ELBOW
        tip = W_ + d / n * up * .5
        conf = dict(S=.6, E=.5, W=.25); est = dict(S=False, E=True, W=True)
        notes['腕'] = '手先が絵の外か服の中なので、手首は比率で置いた'
        return dict(S=S, E=E, W=W_, tip=tip, corner=corner, conf=conf, est=est, notes=notes, width=dict(S=2 * r, E=2 * r, W=1.4 * r), A=up / ELBOW, free=(int(Y[a0]), int(Y[-1])))
    tip_y = Y[-1]
    # 手の色: 手先に近い所の、暗い線を除いた中央値
    n_h = max(6, int(.17 * len(Y)))
    px = np.concatenate([lab[Y[i], int(X0[i]):int(X1[i]) + 1][m[Y[i], int(X0[i]):int(X1[i]) + 1]] for i in range(len(Y) - n_h, len(Y))]).astype(float)
    px = px[px[:, 0] > .55 * np.percentile(px[:, 0], 95)]
    q = np.percentile(px[:, 0], [15, 40, 60]); hand = [np.median(px[(px[:, 0] >= q[0]) & (px[:, 0] <= q[1])], 0) - [0, 128, 128], np.median(px[px[:, 0] >= q[2]], 0) - [0, 128, 128]]
    sk = np.zeros(len(Y)); sx0 = X0.copy(); sx1 = X1.copy()
    for i in range(len(Y)):
        a, b = int(X0[i]), int(X1[i]) + 1; s = _skin_mask(lab[Y[i], a:b], hand) & m[Y[i], a:b]
        light = lab[Y[i], a:b, 0] > .55 * hand[1][0]
        sk[i] = s.sum() / max(1, light.sum()); q = np.flatnonzero(s)
        if len(q): sx0[i], sx1[i] = a + q[0], a + q[-1]
    # 手先から上へ、肌が続く所の終わり(袖口)
    g = smooth(sk, k) > .5; cut = None; miss = 0; q = np.flatnonzero(g[-max(6, int(.25 * len(Y))):])
    start = len(Y) - min(len(Y), max(6, int(.25 * len(Y)))) + int(q[-1]) if len(q) else -1     # 指先の影で外れた行は飛ばす
    for i in range(start, -1, -1):
        if g[i]: miss = 0
        else:
            miss += 1
            if miss > 1.5 * k: cut = min(i + miss, len(Y) - 1); break
    # 腕の芯: 帯の真ん中。袖口より先は、肌の真ん中
    ax = smooth(mid, k)
    if cut is not None: ax[cut:] = smooth((sx0[cut:] + sx1[cut:]) / 2, k) if len(Y) - cut > 3 else ax[cut:]
    # 肩: 外形の角から、腕の太さの分だけ内側・下。太さは肘のあたり(膨らんだ袖に引きずられない)
    im = int(np.clip(np.searchsorted(Y, corner[1] + .42 * (tip_y - corner[1])), a0, len(Y) - 1))
    r = .5 * float(np.median([perp(i) for i in range(max(a0, im - 2 * k), min(len(Y), im + 2 * k + 1))]))
    rj = min(r, ARM_R * (1 - HAND) * np.hypot(mid[-1] - corner[0], tip_y - corner[1])); S = corner + [S_IN * rj, S_DOWN * rj]
    tipx = mid[-max(3, k):].mean(); tip = np.array([tipx, tip_y], float)
    # 手首
    def path_len(p0, i): # p0 から芯の i 行目まで(離れた所はまっすぐ)
        j0 = max(a0, 0); q = np.vstack([p0[None], np.stack([ax[j0:i + 1:max(1, k)], Y[j0:i + 1:max(1, k)]], 1), [[ax[i], Y[i]]]]); return float(np.hypot(*np.diff(q, axis=0).T).sum())
    last = len(Y) - 1
    def from_tip(d):   # 手先から道のり d だけ上の行
        i = last; acc = 0
        while i > a0 and acc < d: acc += np.hypot(ax[i] - ax[i - 1], 1); i -= 1
        return i
    T = np.hypot(*(tip - S)) * 1.02
    iw = from_tip(HAND * T); how = '比率'; cw = .55
    if cut is not None:
        hc = float(np.hypot(np.diff(ax[cut:]), 1).sum()) / T if cut < last else 0
        if .15 <= hc <= .30: iw = cut; how = '袖口'; cw = .9
        elif hc < .15:         # 袖が手の甲までかぶっている: 見えている手の根元から、腕の向きへ足りない分だけ戻す
            iw = cut; how = '袖口(手の一部が袖の中)'; cw = .6
    if how == '比率':
        lo, hi = from_tip(.27 * T), from_tip(.18 * T)
        if hi - lo > 4:
            wv = smooth([perp(i) for i in range(lo, hi + 1)], k)[:hi - lo + 1]; j = int(np.argmin(wv + .10 * r * np.abs(np.linspace(-1, 1, len(wv)))))
            iw = min(lo + j, last); how = '一番細い所'; cw = .8
    Wp = np.array([ax[iw], Y[iw]], float)
    if cut is not None and iw == cut:
        c2 = min(last, cut + 2 * k); Wp = np.array([np.median((sx0[cut:c2 + 1] + sx1[cut:c2 + 1]) / 2), Y[cut]], float)
        if how.startswith('袖口('):
            need = (HAND - hc) * T; d = S - Wp; Wp = Wp + d / np.hypot(*d) * need
    # 袖が広がっているか(手首の近くの帯が、上腕よりずっと太い)
    iu = min(iw, a0 + 2 * k); near = range(max(a0, iw - 6 * k), max(a0 + 1, iw - k))
    flare = np.median([perp(i) for i in near]) / (2 * r) if len(near) else 1
    # 肘: S-E-W の折れ線が腕の芯に一番近くなる折れ目。比率から離れるほど損にする
    ii = np.arange(a0, max(a0 + 1, iw), max(1, k // 2)); P = np.stack([ax[ii], Y[ii]], 1).astype(float)
    if flare > 1.25:   # 広がった袖: 袖口に近いほど芯は当てにならない。手首へ向かう直線に寄せる
        wgt = np.clip((iw - ii) / max(1, .5 * (iw - a0)) - .6, 0, 1)
    else: wgt = np.ones(len(ii))
    D = Wp - S; Ln = np.hypot(*D); u = D / Ln; nrm = np.array([-u[1], u[0]])
    def seg_d(P, A, B):
        v = B - A; t = np.clip(((P - A) @ v) / max(v @ v, 1e-6), 0, 1); return np.hypot(*(P - A - t[:, None] * v).T)
    best = None
    for t in np.arange(.38, .681, .01):
        for off in np.arange(-.14, .141, .01):
            E = S + u * Ln * t + nrm * Ln * off
            d = np.minimum(seg_d(P, S, E), seg_d(P, E, Wp)) / r
            ratio = np.hypot(*(E - S)) / (np.hypot(*(E - S)) + np.hypot(*(Wp - E)))
            c = (wgt * np.minimum(d, 1) ** 2).sum() / max(len(ii), 1) * 6 + .10 * ((ratio - ELBOW) / ELBOW_SD) ** 2 + .3 * (off / .06) ** 2 * .1
            if best is None or c < best[0]: best = (c, E, float(np.sqrt((wgt * d ** 2).sum() / max(wgt.sum(), 1e-6))))
    E = best[1]; rms = best[2]
    A = np.hypot(*(E - S)) + np.hypot(*(Wp - E))
    ie = int(np.clip(np.searchsorted(Y, E[1]), a0, last))
    vis = np.clip(1 - (Y[a0] - S[1]) / max(A * .75, 1), .2, 1)      # 腕が胴から離れて見えている割合
    conf['S'] = round(float(np.clip(.8 - .25 * max(0, (Y[a0] - S[1]) / A - .35), .45, .85)), 2)
    conf['E'] = round(float(np.clip(.85 * (1 - min(rms, 1)) * (.7 + .3 * vis) * (.75 if flare > 1.25 else 1), .3, .9)), 2)
    conf['W'] = round(cw, 2)
    est = dict(S=False, E=bool(flare > 1.6), W=False)
    notes['手首'] = how; notes['芯とのずれ'] = round(rms * r, 1)
    if flare > 1.25: notes['袖'] = f'広がった袖(上腕の{flare:.1f}倍)。肘は袖の中なので推定'
    width = dict(S=2 * r, E=float(perp(ie)) if flare <= 1.6 else 2 * r, W=float(min((sx1[iw] - sx0[iw]) if cut is not None and iw >= cut else perp(iw), 2 * r)) or r)
    return dict(dbg=dict(Y=Y, X0=X0, X1=X1, F=F, ax=ax, cut=cut, iw=iw, sk=sk), rj=rj, S=S, E=E, W=Wp, tip=tip, corner=corner, conf=conf, est=est, notes=notes, width=width, A=float(A), free=(int(Y[a0]), int(tip_y)), flare=float(flare))


# ================================================================ 脚
def _leg_chains(m, y_from, cx, span):
    """下の端から上へ、左右の脚の帯をたどる。戻り値: {'L': [(y,x0,x1)...上から], 'R': ...}, 上の終わり方"""
    H = len(m); lo = max(0, int(cx - span)); hi = min(m.shape[1], int(cx + span)); out = {}
    ys = np.flatnonzero(m[y_from:, lo:hi].any(1))
    if not len(ys): return {}, {}
    how = {}
    bottoms = {}
    for s in 'LR':
        a, b = (lo, int(cx)) if s == 'L' else (int(cx), hi)
        q = np.flatnonzero(m[y_from:, a:b].any(1))
        if not len(q): return {}, {}
        yb = y_from + q[-1]; bottoms[s] = yb
        rs = [r for r in runs(m[yb]) if (r[0] + r[1]) / 2 >= a and (r[0] + r[1]) / 2 < b]
        if not rs: return {}, {}
        rr = max(rs, key=lambda r: r[1] - r[0]); ch = [(yb, rr[0], rr[1])]; how[s] = 'end'
        ref_w = None
        for y in range(yb - 1, y_from - 1, -1):
            p = ch[-1]; c = [r for r in runs(m[y]) if r[0] <= p[2] and r[1] >= p[1]]
            if not c: break
            q0, q1 = min(r[0] for r in c), max(r[1] for r in c)
            if len(ch) > 25: ref_w = np.median([t[2] - t[1] for t in ch[-25:]])
            if q0 < cx - 1 and q1 > cx + 1 and ref_w and q1 - q0 > 1.45 * ref_w: how[s] = 'merge'; break
            ch.append((y, q0, q1))
        out[s] = ch[::-1]
    return out, how


def measure_legs(m, S, A, axis_x):
    """S: 左右の肩の中点、A: 腕の長さ。戻り値: H/K/F(足首)/toe を左右"""
    H, W = m.shape; hip_y = S[1] + HIP * A; notes = {}
    y_from = int(min(H - 2, hip_y - .25 * A)); res = {}
    # 脚の間の中心: 下の方の行で、2本に分かれている所の真ん中
    mids = []
    for y in range(H - 1, int(min(H - 1, hip_y + .10 * A)) - 1, -3):
        rs = [r for r in runs(m[y]) if r[1] - r[0] > .04 * A and abs((r[0] + r[1]) / 2 - axis_x) < .62 * A]
        if len(rs) == 2 and min(r[1] - r[0] for r in rs) > .45 * max(r[1] - r[0] for r in rs): mids.append((rs[0][1] + rs[1][0]) / 2)
    ch = {}
    if len(mids) >= 3:
        cx = float(np.median(mids[-max(3, len(mids) // 3):])); ch, how = _leg_chains(m, y_from, cx, .75 * A)
    else: cx = axis_x
    crotch = None
    if len(ch) == 2:
        c2 = {}
        for s in 'LR':
            q = np.array(ch[s][:max(8, int(.45 * A))], float); inner = q[:, 2] if s == 'L' else -q[:, 1]
            if how[s] == 'merge': c2[s] = ('merge', q[0, 0]); continue
            # 上の切り口が斜め(体の付け根の線)なら、内側の縁が下りきった所が股
            full = np.median(inner[len(inner) // 2:]); wid = np.median(q[len(q) // 2:, 2] - q[len(q) // 2:, 1])
            low = np.flatnonzero(inner < full - .10 * wid); yk = q[low[-1], 0] if len(low) else q[0, 0]
            if (yk - q[0, 0]) > .5 * wid: c2[s] = ('cut', yk)
        if len(c2) == 2:
            y2 = np.mean([v[1] for v in c2.values()]); kind = {v[0] for v in c2.values()}
            wide = [r for r in runs(m[int(max(0, y2 - .06 * A))]) if r[0] < cx < r[1]]
            legw = np.mean([np.median([t[2] - t[1] for t in ch[s][:20]]) for s in 'LR'])
            if kind == {'cut'} or (kind == {'merge'} and wide and wide[0][1] - wide[0][0] < 2.75 * legw and abs(y2 - hip_y) < .45 * A): crotch = float(y2)
    if crotch is not None and abs(crotch - CROTCH * A - hip_y) < .30 * A:
        hip2 = crotch - CROTCH * A; notes['股関節'] = f'股の位置(y={crotch:.0f})と腕の長さから'; hip_y = .7 * hip2 + .3 * hip_y; ch_c = .8
    else: notes['股関節'] = '腕の長さから推定(股がスカート・服で見えない)'; ch_c = .5
    for s, sg in (('L', -1), ('R', 1)):
        r = dict(est={}, conf={}, notes={}, width={})
        if s in ch:
            q = np.array(ch[s], float); y = q[:, 0]; md = smooth((q[:, 1] + q[:, 2]) / 2, .03 * A); wd = smooth(q[:, 2] - q[:, 1] + 1, .03 * A)
            at = lambda yy, v: float(np.interp(yy, y, v))
            yb = y[-1]; cropped = yb >= H - 2
            top_y = y[0]
            if crotch is not None: top_y = max(top_y, crotch)
            hx = cx + sg * np.clip(.5 * HIP_X * A + .5 * abs(at(max(hip_y, top_y + .02 * A), md) - cx), .15 * A, .21 * A)
            # 膝
            foot = None
            if not cropped: foot = yb - FOOT * A
            kp = hip_y + THIGH * A if foot is None else .5 * (hip_y + THIGH * A) + .5 * (hip_y + (foot - hip_y) * THIGH / (THIGH + SHANK))
            ky, kc, ke, kn = kp, .4, True, '比率'
            lo, hi = kp - .22 * A, kp + .22 * A; sel = np.flatnonzero((y >= max(lo, y[0])) & (y <= min(hi, yb - .1 * A)))
            if len(sel) > .12 * A:
                v = wd[sel]; j = int(np.argmin(v + .0 * v)); i = sel[j]
                below = wd[(y > y[i]) & (y < y[i] + .35 * A)]; above = wd[(y < y[i]) & (y > y[i] - .35 * A)]
                if 2 < j < len(sel) - 3 and len(below) and len(above) and below.max() > 1.03 * wd[i] and above.max() > 1.03 * wd[i]:
                    ky, kc, ke, kn = .65 * (y[i] - .02 * A) + .35 * kp, .85, False, '腿とふくらはぎの間の細い所'
            r['K'] = np.array([at(min(ky, yb), md), ky]); r['est']['K'] = ke; r['conf']['K'] = kc if ky < H else .25; r['notes']['膝'] = kn + ('' if ky < H else '(絵の外)')
            r['width']['K'] = at(min(ky, yb), wd); r['width']['H'] = at(max(hip_y, top_y), wd)
            if foot is not None:
                ay = foot; r['F'] = np.array([at(ay, md), ay]); r['est']['F'] = False; r['conf']['F'] = .6; r['width']['F'] = at(ay, wd)
                e = q[(y > yb - .10 * A)]; r['toe'] = np.array([float(((e[:, 1] + e[:, 2]) / 2).mean()), yb])
            else:
                r['F'] = np.array([r['K'][0], ky + SHANK * A]); r['est']['F'] = True; r['conf']['F'] = .15; r['notes']['足首'] = '絵の外。比率で置いた'; r['width']['F'] = .6 * r['width']['K']
                r['toe'] = r['F'] + [0, FOOT * A]
            r['H'] = np.array([hx, hip_y]); r['est']['H'] = crotch is None; r['conf']['H'] = ch_c
        else:
            hx = axis_x + sg * HIP_X * A
            r['H'] = np.array([hx, hip_y]); r['K'] = np.array([hx, hip_y + THIGH * A]); r['F'] = np.array([hx, hip_y + (THIGH + SHANK) * A]); r['toe'] = r['F'] + [0, FOOT * A]
            r['est'] = dict(H=True, K=True, F=True); r['conf'] = dict(H=.3, K=.15, F=.1); r['notes']['脚'] = '脚が見えない(長い服か絵の外)。腕の長さから比率で置いた'
            r['width'] = dict(H=.32 * A, K=.24 * A, F=.16 * A)
        res[s] = r
    # 左右で膝の高さが少し違うだけなら、確かな方・平均にそろえる(片脚だけ外れるのを防ぐ)
    kl, kr = res['L'], res['R']
    if kl['est']['K'] != kr['est']['K']:
        g, b = (kl, kr) if not kl['est']['K'] else (kr, kl)
        b['K'][1] = g['K'][1]; b['conf']['K'] = .6; b['est']['K'] = False; b['notes']['膝'] = '反対の膝の高さに合わせた'
    return res, dict(crotch=crotch, cx=cx, hip_y=hip_y, notes=notes)


# ================================================================ 体全体
def neck_of(m):
    """首の穴: 襟の左右の先の間。戻り値: (中心x, 襟の上端y, 穴の底y)"""
    ys = np.flatnonzero(m.sum(1) > 2); top = int(ys[0]); bh = int(ys[-1]) - top; best = []
    for y in range(top, top + max(6, int(.16 * bh))):
        rs = runs(m[y]); rs = [r for r in rs if r[1] - r[0] >= 1]
        if len(rs) >= 2:
            g = max(((b[0] - a[1], (a[1] + b[0]) / 2) for a, b in zip(rs, rs[1:])), key=lambda t: t[0])
            if g[0] > 3: best.append((y, g[1], g[0]))
    if len(best) >= 4:
        q = np.array(best); n = q[: max(4, len(q) // 2)]; cx = float(np.median(n[:, 1])); return cx, top, float(q[-1, 0]), float(np.median(n[:, 2]))
    xs = np.flatnonzero(m[top:top + 5].any(0)); return float(xs.mean()), top, float(top), False


def measure(alpha, rgb, face=None):
    """alpha: 体だけの絵の不透明度(元絵と同じ大きさ、0..1)、rgb: その色(0..1)。
    face: {'chin': y, 'cx': x, 'h': 顔の高さ, 'head': [x,y], 'eyes': {'L': [x,y], 'R': [x,y]}, 'estimated': bool} か None
    戻り値: 点の辞書(画面の左右 L/R)"""
    m = (alpha > .5).astype(np.uint8)
    n, lb, st, _ = cv2.connectedComponentsWithStats(m)
    for i in range(1, n):
        if st[i, 4] < .004 * m.sum(): m[lb == i] = 0
    # 指のすき間などの細い穴は、腕を2つに見せるので埋める
    m = m.astype(bool)
    lab = cv2.cvtColor((np.clip(rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2LAB)
    H, W = m.shape
    nx, top, vy, hole = neck_of(m)
    arms = {}; err = {}
    for s in 'LR':
        mm, ll, cx = (m, lab, nx) if s == 'L' else (m[:, ::-1], lab[:, ::-1], W - 1 - nx)
        try:
            a = measure_arm(mm, ll, top, (cx, vy), lambda y, c=cx: c)
            if s == 'R':
                for k in ('S', 'E', 'W', 'tip', 'corner'): a[k] = np.array([W - 1 - a[k][0], a[k][1]])
            arms[s] = a
        except NotFound as e: err[s] = str(e)
    if not arms: raise NotFound('腕が両方とも見つからない: ' + ' / '.join(err.values()))
    for s, o in (('L', 'R'), ('R', 'L')):              # 片方だけ見つからない時は、反対の腕を鏡に写す
        if s not in arms:
            a = arms[o]; b = dict(a); b['conf'] = {k: .3 for k in 'SEW'}; b['est'] = {k: True for k in 'SEW'}; b['notes'] = dict(腕=err[s] + '。反対の腕を写した')
            for k in ('S', 'E', 'W', 'tip', 'corner'): b[k] = np.array([2 * nx - a[k][0], a[k][1]])
            arms[s] = b
    A = .5 * (arms['L']['A'] + arms['R']['A'])
    sm = (arms['L']['S'] + arms['R']['S']) / 2
    # 胴の中心: 腕を除いた帯の真ん中(少し横を向いた体では、首の中心とずれる)
    cs = []
    for y in range(int(sm[1] + .25 * A), int(min(H - 1, sm[1] + .75 * A)), 3):
        rs = [r for r in runs(m[y]) if r[0] < nx < r[1]]
        if rs and rs[0][0] > min(arms['L']['E'][0], arms['L']['S'][0]) + 2 and rs[0][1] < max(arms['R']['E'][0], arms['R']['S'][0]) - 2: cs.append((y, (rs[0][0] + rs[0][1]) / 2, rs[0][1] - rs[0][0]))
    torso = np.array(cs) if len(cs) >= 5 else None
    waist_x = float(np.median(torso[-max(3, len(torso) // 3):, 1])) if torso is not None else float(sm[0])
    legs, li = measure_legs(m, sm, A, waist_x)
    hip = (legs['L']['H'] + legs['R']['H']) / 2
    # 腰のくびれ: 胴の帯の一番細い所(見えなければ、肩から股関節の 0.6)
    waist = np.array([waist_x, sm[1] + .60 * (hip[1] - sm[1])]); wn = '比率'; wc = .5; ww = float(np.median(torso[-max(3, len(torso) // 3):, 2])) if torso is not None else None
    if torso is not None:
        i = int(np.argmin(torso[:, 2])); yy = torso[i, 0]
        if sm[1] + .42 * (hip[1] - sm[1]) < yy < sm[1] + .75 * (hip[1] - sm[1]) and 0 < i < len(torso) - 1: waist = np.array([torso[i, 1], .5 * yy + .5 * waist[1]]); wn = '胴の一番細い所'; wc = .7; ww = float(torso[i, 2])
    nb = np.array([nx, min(top + .9 * max(vy - top, 0) + .02 * A, top + .12 * A, sm[1])])   # 首の付け根: 襟の開きの底。深い襟では、肩より上で止める
    return dict(size=(W, H), A=float(A), neck=dict(p=nb, hole=bool(hole), w=float(hole) or None, top=top, bottom=vy), arms=arms, legs=legs, hip=hip, waist=dict(p=waist, how=wn, conf=wc, w=ww), leg_info=li, face=face, shoulder_mid=sm)


# ================================================================ キャラのフォルダから
def _first(g, rid):
    import ldlib as L
    f = L.raw_files(g, rid); return f[-1] if f else None


def match_rate(x, ref, tol=.12):
    """体の絵の不透明な所のうち、立ち絵と同じ色の割合(髪・スカートで隠れた分は合わなくて当たり前)。別の絵の取り違えを見つける"""
    a = x[..., 3] > .9; n = a.sum()
    return float((np.abs(x[..., :3] - ref.rgba[..., :3]).max(-1)[a & (ref.rgba[..., 3] > .5)] < tol).sum() / max(n, 1))


# ================================================================ 目(立ち絵から)
UP_GAP = 1.04        # 襟の上端(あご)から目までの高さ ÷ 両目の間隔。組み立て済みの15体で 0.94〜1.16
FACE_GAP = 2.9       # 顔の高さ(額を含む) ÷ 両目の間隔
EYE_MIN = .18        # これより低い点の目は使わない(20体の最低は 0.24)


def find_eyes(rgba, top, nx, A):
    """立ち絵から両目の黒目の中心を探す。両脇が肌と違う色で、その間(鼻すじ)と下(ほお)が肌の色、という並びを探すだけなので、
    目の色・髪の色・帽子に左右されない。rgba: 0..255、top: 襟の上端、nx: 首の中心、A: 腕の長さ。戻り値: None か {score, eyes, gap}"""
    H, W = rgba.shape[:2]; k = 150. / (A * .75)
    x0, x1 = int(max(0, nx - .42 * A)), int(min(W, nx + .42 * A)); y0, y1 = int(max(0, top - .6 * A)), int(min(H, top + .05 * A))
    if x1 - x0 < 20 or y1 - y0 < 20: return None
    c = cv2.resize(rgba[y0:y1, x0:x1].astype(np.float32) / 255, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(c[..., :3], cv2.COLOR_RGB2LAB); a = k * A; h, w = lab.shape[:2]; cy = (top - y0) * k; cx = (nx - x0) * k
    yy, xx = np.mgrid[:h, :w]; z = (abs(xx - cx) < .09 * a) & (yy < cy - .03 * a) & (yy > cy - .15 * a) & (c[..., 3] > .9)
    if z.sum() < 20: return None
    s = lab[z]; s = s[s[:, 0] >= np.percentile(s[:, 0], 40)]; skin = np.median(s, 0)          # あごのすぐ上の、明るい方の色 = 肌
    d = np.sqrt((((lab - skin) * [.7, 1, 1]) ** 2).sum(2)); d = (np.where(c[..., 3] > .5, np.minimum(d, 40), 40) / 40).astype(np.float32)
    box = lambda rx, ry: cv2.blur(d, (max(1, int(2 * rx) | 1), max(1, int(2 * ry) | 1)), borderType=cv2.BORDER_REPLICATE)
    best = None
    for g in np.linspace(.17 * a, .42 * a, 26):
        E, B, C = box(.15 * g, .20 * g), box(.12 * g, .18 * g), box(.16 * g, .06 * g)
        for uy in np.linspace(.85, 1.25, 13):
            y = int(round(cy - uy * g)); yc = int(round(y + .48 * g))
            if y < 1 or yc >= h: continue
            for mx in np.arange(cx - .16 * a, cx + .16 * a, 1.):
                xl, xr = int(round(mx - g / 2)), int(round(mx + g / 2))
                if xl < 1 or xr >= w - 1: continue
                v = min(E[y, xl], E[y, xr]) - .8 * B[y, int(mx)] - .4 * (C[yc, xl] + C[yc, xr]) - .35 * abs(uy - UP_GAP) - .25 * abs(mx - cx) / a
                if best is None or v > best[0]: best = (float(v), mx, y, g)
    if best is None or best[0] < EYE_MIN: return None
    v, mx, y, g = best; eyes = {}
    for n, sx in (('L', -1), ('R', 1)):              # 肌と違う所の重心へ寄せる。まつ毛の分だけ上へ寄るので、少し下げる
        px, py = mx + sx * g / 2, float(y)
        for _ in range(3):
            q = np.exp(-(((xx - px) / (.16 * g)) ** 2 + ((yy - py) / (.2 * g)) ** 2)) * np.maximum(d - .25, 0); t = max(q.sum(), 1e-6); px, py = (q * xx).sum() / t, (q * yy).sum() / t
        eyes[n] = [float(px / k + x0), float((py + .045 * g) / k + y0)]
    return dict(score=round(v, 3), eyes=eyes, gap=float(g / k))


def load_body(cdir, spec, ref):
    """体だけの絵を探す。立ち絵と色が合わない絵(取り違え・古い絵)は使わない"""
    import ldlib as L
    g = os.path.join(cdir, 'gemini'); strong = not spec.get('green_in_character', False)
    cand = [(_first(g, 'R01'), '体の依頼 R01'), (os.path.join(g, '_sheet', 'R01.png'), '体の依頼 C1(背中の物を除いた絵)'), (_first(g, 'C1'), '体の依頼 C1')]
    ok = []; bad = []
    for p, how in cand:
        if p and os.path.exists(p):
            x = L.key(p, ref.W, ref.H, strong_despill=strong); ok.append((match_rate(x, ref), x, how, os.path.relpath(p, cdir)))
    if ok:
        top = max(o[0] for o in ok); use = next(o for o in ok if o[0] >= .85 * top)
        bad = [f'{o[3]} は立ち絵と合わない(色の一致 {o[0]:.2f})ので使わなかった。別のキャラか古い絵の可能性' for o in ok if o[0] < .85 * top]
        if use[0] >= .35: return dict(rgba=L.align(ref, use[1], 'body', {}), how=use[2], fit=round(use[0], 3), trust=1.0 if use[0] > .6 else .7, notes=bad)
        bad.append(f'体の絵 {use[3]} が立ち絵と合わない(色の一致 {use[0]:.2f})')
    out = os.path.join(cdir, 'out', 'layers')
    if os.path.exists(os.path.join(out, 'body.png')):
        x = L.load_rgba(os.path.join(out, 'body.png'))
        f = os.path.join(out, 'body_front.png')
        if os.path.exists(f): x = L.over(x, L.load_rgba(f))
        return dict(rgba=x, how='組み立てた層(body)', fit=round(match_rate(x, ref), 3), trust=.8, notes=bad)
    return dict(rgba=ref.rgba, how='立ち絵の外形(体だけの絵が無い。髪や服も混ざる)', fit=1.0, trust=.4, notes=bad)


def load_face(cdir, ref, neck, A):
    """顔: 組み立て済みなら目・あごの測定値を使う。無いか、立ち絵と合わない時は、立ち絵から目を探し、あごは襟の上端に置く。"""
    import ldlib as L
    top, nx = neck['top'], float(neck['p'][0]); E = find_eyes(ref.rgba * 255, top, nx, A); note = []
    lp = os.path.join(cdir, 'out', 'layers', 'face_base.png')
    if os.path.exists(lp):
        a = L.load_rgba(lp)[..., 3]; b = L.bbox(a, .5)
        if b is not None:
            cx = (b[0] + b[2]) / 2; ys = np.nonzero((a[:, int(cx) - 3:int(cx) + 4] > .5).any(1))[0]; f = dict(chin=float(ys.max()), cx=float(cx), h=float(b[3] - b[1]), estimated=False, how='組み立てた顔', eyes={})
            fp = os.path.join(cdir, 'out', 'unity', 'Layout', 'ld_face.json')
            if os.path.exists(fp): f['eyes'] = {e['name']: [e['x'] + e['irisX'], e['y'] + e['irisY']] for e in json.load(open(fp, encoding='utf-8')).get('eyes', []) if 'irisX' in e}
            off = abs(f['chin'] - top) / A
            if E and f['eyes']: off = max(off, max(np.hypot(*(np.array(E['eyes'][s]) - f['eyes'][s])) / A for s in E['eyes'] if s in f['eyes']))
            if off <= .1: return dict(f, notes=note)
            note.append(f'組み立てた顔(out)が立ち絵とずれている(腕の長さの {off:.2f} 倍)ので、目とあごは立ち絵から測った。この out は組み立て直しが要る')
    if E: return dict(chin=float(top), cx=(E['eyes']['L'][0] + E['eyes']['R'][0]) / 2, h=FACE_GAP * E['gap'], estimated=False, how='立ち絵の目の並びから', eyes=E['eyes'], score=E['score'], notes=note)
    return dict(chin=float(top), cx=nx, h=.65 * A, estimated=True, how='比率', eyes={}, notes=note + ['立ち絵から目が見つからない'])
