# -*- coding: utf-8 -*-
"""色分けの図(M01)1枚から、髪・飾り・揺れものを切り分ける。

髪シート(H01)と飾りのシート(C2)の代わりに、「どの画素が、どの部品か」を色で塗り分けた図を1枚だけ頼む。
見えている所は立ち絵の画素をそのまま使うので、置き場所も色もずれない。隠れていた所だけを、こちらで描き足す。
spec.json に "color_map": true がある時だけ使う。無ければ、今までの組み立てと何も変わらない。

  python ldmap.py prompt  ../chars/名前            頼む文を出す
  python ldmap.py inspect ../chars/名前 図.png     図を点検して、切り分けた確認の絵を chars/名前/split/色分け/ に出す(部品は入れ替えない)

もとにした考え: still2rig-psd (MIT、Copyright (c) 2026 Yuki Shindo、https://github.com/shinshin86/still2rig-psd)。
  色分けの図を頼む・見えている画素は元の絵から取る・奥の髪の描き足しを、見えている後ろ髪の暗い所の色に合わせる、の3つ。
  境目を絵の線に合わせる計算は作り直した(図を絵の線に沿ってならす)。条文は LD_claude/Rig/still2rig/LICENSE-still2rig-psd.txt。
"""
import json, os, re, sys
import numpy as np, cv2
from PIL import Image
import ldlib as L

GREEN = (0, 255, 0)                                   # 背景
HAIR = [('R05', '前髪', (255, 0, 0), '赤'), ('R04', '後ろ髪', (0, 0, 255), '青'), ('R06L', '画面左の横髪', (255, 255, 0), '黄色'), ('R06R', '画面右の横髪', (0, 255, 255), '水色')]
FACE = ('FACE', '顔と首', (255, 255, 255), '白')
BODY = ('BODY', '体と服', (128, 0, 128), '紫')
ACC = [((255, 128, 0), 'オレンジ'), ((0, 0, 0), '黒'), ((128, 64, 0), '茶色'), ((0, 90, 110), '暗い青緑')]
SWAY = [((255, 0, 255), 'ピンク(マゼンタ)'), ((128, 128, 128), '灰色'), ((255, 170, 200), '薄いピンク')]
BEHIND = ('wings', 'tails')                           # 体の奥へ続く飾り


def enabled(spec): return bool(spec.get('color_map'))

def classes(spec):
    """[(番号の名前, 呼び名, 色, 色の名前, 説明)]。先頭は背景。名前ではなく spec の部品の種類だけで決まる"""
    side = spec.get('side_hair', True) or spec.get('osage'); out = [('BG', '背景', GREEN, '緑', '')]
    for c in HAIR:
        if c[0] in ('R06L', 'R06R') and not side: continue
        out.append((*c, ''))
    out += [(*FACE, ''), (*BODY, '')]
    for rows, pal in ((spec.get('accessories', []), ACC), (spec.get('sway', []), SWAY)):
        if len(rows) > len(pal): raise SystemExit(f'色分けの図で分けられるのは、飾り{len(ACC)}つ・揺れもの{len(SWAY)}つまでです。まとめるか、H01 と C2 で頼んでください')
        out += [(a['id'], a['label'], c, n, a.get('desc', '')) for a, (c, n) in zip(rows, pal)]
    return out

# ================================================================ 頼む文
def visible(desc):
    """部品の説明から、描き足しの指示(図には要らない)を除く"""
    return ''.join(t + '。' for t in (desc or '').replace('\n', '。').split('。') if t.strip() and not re.search('延ば|描き足|描かない|隠れ|補|丸ごと|維持|残す|離す|分ける|つながない', t)).strip()

def prompt(spec):
    C = classes(spec); hexs = lambda c: '#%02X%02X%02X' % c; names = [c[1] for c in C[7 if any(c[0] == 'R06L' for c in C) else 5:]]
    what = {'R05': '額・目の上・こめかみに、顔の手前へ垂れている髪と、それにつながる頭のてっぺんの髪。毛先の1本1本まで',
            'R04': '顔と首と肩の奥に見えている髪。首の横・肩の後ろの髪もここ',
            'R06L': '画面の左側で、ほおの横から肩や胸の手前へ垂れている、独立した髪の束' + ('。' + spec['side_hair_desc'] if spec.get('side_hair_desc') else ''), 'R06R': '画面の右側の、同じ束',
            'FACE': '顔の肌、人の耳、首の肌。目・眉・鼻・口も、分けずに同じ白で塗る',
            'BODY': '服、襟、袖、腕、手、脚、靴' + ('(' + '・'.join(names) + 'を除く)' if names else '')}
    rows = [f'- {cn} {hexs(c)} … {lab}。{what.get(i) or visible(d) or lab}' for i, lab, c, cn, d in C[1:]]
    return ('添付した立ち絵を「塗り分けの図」に変えてください。どこがどの部品かを、色だけで示す図です。新しい絵は描きません。画像を編集する機能で作り、プログラムで描かないでください。\n\n'
            '【いちばん大事なこと】\n'
            '- 立ち絵と同じ縦横の大きさ、同じ位置、同じ大きさのまま。動かさない、拡大縮小しない、切り取らない。\n'
            '- 部品の境目は、立ち絵の輪郭線にぴったり重ねる。毛先・飾りの先・指の間まで、立ち絵のとおりに。\n'
            '- 各部品は、下の色1色でべた塗りにする。影・明るい所・線・模様・グラデーション・文字・枠は入れない。輪郭線も、その部品の色で塗りつぶす。\n'
            '- 見えている所だけを塗る。隠れている所を想像して広げない。\n'
            f'- 背景は、緑 {hexs(GREEN)} のまま。腕と体の間など、背景が見えているすき間も緑のまま。\n\n'
            '【色の決まり】(この色だけを使う)\n' + '\n'.join(rows) + '\n\n'
            '髪は、前髪・後ろ髪' + ('・左右の横髪' if any(c[0] == 'R06L' for c in C) else '') + 'を、必ず別の色に分ける。同じ画素を2つの部品にしない。立ち絵に無い物の色は使わない。白は、顔と首の肌だけに使う。白い服や白いフリルは、それが付いている部品の色で塗る。髪に付いている筒・リボン・紐は、付いている髪と同じ色で塗る(上で色を決めた飾りは除く)。立ち絵の中に、塗り残しを作らない。\n'
            '画像を1枚だけ出してください。')

def cards(spec, rows):
    """依頼の一覧を、色分けの図で頼む形にする: 髪シート(H01)・飾りと揺れもの(C2 など)をやめて、M01 を1枚足す。R04 は任意"""
    if not enabled(spec): return rows
    drop = {'C2', 'C3', 'H01', 'H02'} | {a['id'] for a in spec.get('accessories', []) + spec.get('sway', [])}; out, back = [], []
    for r in rows:
        if r[0] == 'R04': back = [(r[0], r[1], '必要な時だけ。色分けの図で切ると、顔や首の奥の髪は暗い影の色で塗ります。髪を大きく動かして気になる時に足すと、隠れた所だけに使います。', *r[3:])]
        elif r[0] not in drop:
            out.append(r)
            if r[0] == 'C1': out.append(('M01', '色分けの図', '髪・飾り・揺れものを、これ1枚で切り分けます。絵ではなく、どこがどの部品かを色で示す図です。', prompt(spec), CHECK, False))
    return out + back

CHECK = ['立ち絵と同じ形・同じ位置か', '影や線の無い、べた塗りか', '前髪と後ろ髪が別の色か', '塗り残しが無いか']

# ================================================================ 図を読む
def _dt(m): return cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)

def _edge(m):
    e = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)); e[-3:] = e[:3] = 0; e[:, :3] = e[:, -3:] = 0; return e

def _fit(op, sil):
    """図の外形を、立ち絵の外形に合わせる倍率と移動。戻り値: (そのままの線のずれ, 合わせた後, 倍率, x, y)"""
    H, W = op.shape; D = np.minimum(cv2.distanceTransform(1 - _edge(op), cv2.DIST_L2, 5), 20); ys, xs = np.nonzero(_edge(sil))
    if len(xs) < 100: return None
    i = np.linspace(0, len(xs) - 1, min(3000, len(xs))).astype(int); xs, ys = xs[i].astype(np.float32) - W / 2, ys[i].astype(np.float32) - H / 2
    def f(s, dx, dy): return float(D[np.clip(ys * s + H / 2 + dy, 0, H - 1).astype(int), np.clip(xs * s + W / 2 + dx, 0, W - 1).astype(int)].mean())
    b0 = f(1, 0, 0); b = (b0, 1., 0, 0)
    for st, ss, rn, rs in ((6, .02, 36, .1), (2, .008, 8, .024), (1, .003, 2, .009)):
        _, s0, x0, y0 = b
        for s in np.arange(s0 - rs, s0 + rs + 1e-6, ss):
            for dx in range(x0 - rn, x0 + rn + 1, st):
                for dy in range(y0 - rn, y0 + rn + 1, st):
                    v = f(s, dx, dy)
                    if v < b[0] - 1e-6: b = (v, float(s), dx, dy)
    return (b0, *b)

def _classify(im, cols):
    """いちばん近い色の番号。生成AIは色が少しずれるので、広く塗られた所の色で手本を直してから、もう一度選ぶ"""
    C = np.array(cols, np.float32); x = im.astype(np.float32)
    for _ in range(2):
        d = np.stack([((x - c) ** 2).sum(-1) for c in C], -1); l = d.argmin(-1)
        for i in range(len(C)):
            m = cv2.erode((l == i).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            if m.sum() > 50:
                c = np.median(im[m], 0)
                if np.abs(c - np.array(cols[i])).max() < 70: C[i] = c
    return l, np.sqrt(d.min(-1))

def _nearest(l, hole):
    """hole の所を、いちばん近い番号で埋める"""
    if not hole.any() or hole.all(): return l
    _, lb = cv2.distanceTransformWithLabels(hole.astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    t = np.zeros(lb.max() + 1, l.dtype); t[lb[~hole]] = l[~hole]; return np.where(hole, t[lb], l)

def _box(x, r): return cv2.blur(x, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT)

def snap(src, l, op, n, r=5, rad=10, eps=3e-5):
    """図の境目を、立ち絵の線に合わせる。図の「どれくらい内側か」を、立ち絵を手本に、線をまたがないようにならして選び直す(ガイド付きフィルター)"""
    I = src.astype(np.float32); mI = _box(I, rad); S = np.zeros(l.shape + (3, 3), np.float32)
    for a in range(3):
        for b in range(a, 3): S[..., a, b] = S[..., b, a] = _box(I[..., a] * I[..., b], rad) - mI[..., a] * mI[..., b]
    inv = np.linalg.inv(S + np.eye(3, dtype=np.float32) * eps); best = np.full(l.shape, -9, np.float32); out = np.zeros_like(l)
    for i in range(1, n):
        m = l == i
        if not m.any(): continue
        P = np.clip(.5 + (_dt(m) - _dt(~m)) / (2 * r), 0, 1).astype(np.float32); mP = _box(P, rad)
        cov = np.stack([_box(I[..., a] * P, rad) - mI[..., a] * mP for a in range(3)], -1); A = np.einsum('hwab,hwb->hwa', inv, cov); b = mP - (A * mI).sum(-1)
        q = (_box(A, rad) * I).sum(-1) + _box(b, rad); k = q > best; best[k] = q[k]; out[k] = i
    out[~op] = 0; return out

def _local(rgb, w, s):
    """w の所だけから測った、場所ごとの平均の色と、その頼りになる度合い"""
    w = w.astype(np.float32); q = cv2.GaussianBlur(w, (0, 0), s); c = cv2.GaussianBlur(rgb.astype(np.float32) * w[..., None], (0, 0), s) / np.maximum(q, 1e-5)[..., None]; return c, q

def by_colour(src, l, op, n, band, sig, keep=.0025):
    """境目のそば(band px)だけ、両側のその場の色と比べて選び直す。細い毛先は、ここで戻る。似た色どうし(前髪と横髪など)の境目は動かさない"""
    best = np.full(l.shape, 9., np.float32); out = l.copy(); own = np.zeros(l.shape, np.float32); near = np.zeros(l.shape, bool)
    for i in range(1, n):
        m = l == i
        if not m.any(): continue
        d = _dt(m); rad = cv2.dilate(d, np.ones((2 * round(band) + 1,) * 2, np.uint8)); core = m & (d > np.minimum(band * .5, .5 * rad)); reach = _dt(~m) <= band
        ys, xs = np.nonzero(reach); b = np.s_[max(0, ys.min() - 2):ys.max() + 3, max(0, xs.min() - 2):xs.max() + 3]; e = np.full(l.shape, 9., np.float32)
        for lo, hi in ((0, .5), (.5, 1)):                                                      # 明るい所と暗い所を別の手本にする(髪の光と影)
            y = src[b] @ np.float32([.299, .587, .114]); q = core[b]
            if not q.any(): continue
            a0, a1 = np.quantile(y[q], [lo, hi]); c, w = _local(src[b], q & (y >= a0 - 1e-4) & (y <= a1 + 1e-4), sig); v = ((src[b] - c) ** 2).sum(-1); v = np.where(w > 1e-3, v, 9.); e[b] = np.minimum(e[b], v)
        e = e + np.where(m, 0, .004 + keep * _dt(~m)); e[~reach] = 9.; own = np.where(m, e, own); k = e < best; best[k] = e[k]; out[k] = i; near |= reach & ~m
    edge = near & op & (own - best > .012); return np.where(edge, out, l)

def _islands(l, op, n, px):
    """離れ小島(本体の2%未満で、ごく小さい物)を、まわりの部品へ返す"""
    hole = np.zeros(l.shape, bool); cnt = 0
    for i in range(1, n):
        k, lb, st, _ = cv2.connectedComponentsWithStats((l == i).astype(np.uint8), connectivity=8)
        if k < 3: continue
        big = st[1:, 4].max(); bad = [j for j in range(1, k) if st[j, 4] < min(px, .02 * big)]
        for j in range(1, k):                                                                   # もう少し大きい切れ端でも、ほとんど別の部品に囲まれていれば返す(宙に浮く飾りは残す)
            if j in bad or st[j, 4] >= .015 * big: continue
            x, y, w, h = st[j, :4]; b = np.s_[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2]; q = lb[b] == j; ring = (cv2.dilate(q.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~q
            if (l[b][ring] > 0).mean() > .6: bad.append(j)
        if bad: hole |= np.isin(lb, bad); cnt += len(bad)
    l = l.copy(); q = _nearest(np.where(hole, 0, l), hole | ((l == 0) & op)); l[hole] = q[hole]; l[~op] = 0; return l, cnt

def _keep_skin(rgb, l0, l, fi, k):
    """髪のすき間に見える耳や頬(肌に近い色の小島)は、小島の片づけで髪に入れられても、顔へ戻す"""
    f = l0 == fi; q = f & (l != l0); core = f & (_dt(f) > 3 * k)
    if not q.any() or not core.any(): return l
    sm = cv2.blur(rgb.astype(np.float32), (3, 3)); skin = np.median(rgb[core], 0); n_, lb = cv2.connectedComponents(q.astype(np.uint8), connectivity=8); l = l.copy()
    for j in range(1, n_):
        t = lb == j
        if t.sum() <= 12 * k * k: continue
        o = l0 == np.bincount(l[t]).argmax(); c = np.median(sm[t], 0)
        if o.any() and np.abs(c - skin).max() < .38 and np.abs(c - skin).max() < .8 * np.abs(c - np.median(rgb[o], 0)).max(): l[t] = fi
    return l

def read(path, ref, spec, problems, log, body=None):
    """図 → 番号の地図(立ち絵の大きさ)。problems に頼み直しの理由、log に測った値。body: 体の絵(C1)の不透明度(あれば)"""
    C = classes(spec); cols = [c[2] for c in C]; n = len(C); H, W = ref.H, ref.W; op = ref.opaque; k = W / 864
    im0 = Image.open(path).convert('RGB'); ar = im0.width / im0.height / (W / H)
    def put(how):                                       # 縦横の比が違う時(GPT など)は、引き伸ばす・高さで合わせる・幅で合わせる のうち、外形がいちばん合う置き方にする
        w, h = (W, H) if how == 'のばす' else (round(W * ar), H) if how == '高さ' else (W, round(H / ar)); x = np.array(im0.resize((w, h), Image.LANCZOS if im0.width > w else Image.BICUBIC)); o = np.empty((H, W, 3), np.uint8); o[:] = GREEN
        sx, sy, dx_, dy_ = max(0, (w - W) // 2), max(0, (h - H) // 2), max(0, (W - w) // 2), max(0, (H - h) // 2); q = x[sy:sy + H, sx:sx + W]; o[dy_:dy_ + q.shape[0], dx_:dx_ + q.shape[1]] = q; return o, _fit(op, _classify(o, cols)[0] > 0)
    T = [put(h) for h in (('のばす', '高さ', '幅') if abs(ar - 1) > .03 else ('のばす',))]; im, f = min(T, key=lambda t: t[1][1] if t[1] else 99)
    if f is None: raise SystemExit('M01: 図から人の形を読み取れません。色分けの図か確かめてください')
    b0, b1, s, dx, dy = f; rec = dict(そのままの線のずれpx=round(b0, 2), 合わせた後px=round(b1, 2), 倍率=round(s, 3), 移動=[int(dx), int(dy)])
    im = cv2.warpAffine(im, np.float32([[s, 0, W / 2 - s * W / 2 + dx], [0, s, H / 2 - s * H / 2 + dy]]), (W, H), flags=cv2.INTER_LINEAR, borderValue=GREEN); l, far = _classify(im, cols)
    miss = op & (l == 0); inner = cv2.erode(op.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    rec['塗り残し'] = round(float((miss & inner).sum() / max(1, inner.sum())), 4); rec['はみ出し'] = round(float(((l > 0) & ~(cv2.dilate(op.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0)).sum() / max(1, op.sum())), 4); rec['べた塗りでない所'] = round(float((far > 70)[inner].mean()), 4)
    names = [c[1] for c in C]; ids = [c[0] for c in C]
    if abs(ar - 1) > .03: rec['縦横の比の差'] = round(ar - 1, 3)
    if b1 > 4 * k or abs(s - 1) > .08: problems.append(f'M01: 図の形が立ち絵と合いません(線のずれ {b1:.1f}px、倍率 {s:.3f})。頼み直してください')
    if rec['塗り残し'] > .04: problems.append(f"M01: 塗り残しが {rec['塗り残し'] * 100:.0f}% あります。近くの部品に入れました。頼み直すと良くなります")
    if rec['べた塗りでない所'] > .12: problems.append(f"M01: 決めた色でない所が {rec['べた塗りでない所'] * 100:.0f}% あります(影や線が残っています)。頼み直すと良くなります")
    l = _nearest(np.where(op, l, 0), ~op | miss); l[~op] = 0
    def pieces(q, first=()):                            # 塗り違いのまとまりごとに、いちばん長く接している部品へ入れる(first に接していれば、そちらを先に)
        nonlocal l
        n_, lb, st, _ = cv2.connectedComponentsWithStats(q.astype(np.uint8), connectivity=8); moved = 0
        for j in range(1, n_):
            if st[j, 4] <= 30 * k * k: continue
            x, y, w, h = st[j, :4]; b_ = np.s_[max(0, y - 4):y + h + 4, max(0, x - 4):x + w + 4]; t = lb[b_] == j; ring = (cv2.dilate(t.astype(np.uint8), np.ones((2 * round(2 * k) + 1,) * 2, np.uint8)) > 0) & ~t; c = np.bincount(l[b_][ring], minlength=n); c[0] = 0; c[l[b_][t][0]] = 0
            f_ = [i for i in first if c[i] > 4 * k]; to = max(f_, key=lambda i: c[i]) if f_ else int(c.argmax())
            if c[to]: l[b_][t] = to; moved += int(t.sum())
        return moved
    if 'FACE' in ids:                                   # 図で「顔」の色でも、顔とつながっていない所(白いフリルや白い服)は、接している部品へ
        fi = ids.index('FACE'); n_, lb, st, ce = cv2.connectedComponentsWithStats((l == fi).astype(np.uint8), connectivity=8)
        if n_ > 2:
            hy = np.nonzero(l == ids.index('R05'))[0].mean() if 'R05' in ids and (l == ids.index('R05')).any() else 0; big = [i for i in range(1, n_) if st[i, 4] > .15 * st[1:, 4].max()]; main = min(big, key=lambda i: abs(ce[i][1] - hy)); far_ = (l == fi) & (lb != main) & (np.arange(H)[:, None] > st[main, 1] + 1.3 * st[main, 3])
            m_ = pieces(far_) if far_.any() else 0
            if m_: rec['顔の色になっていた別の部品を直した'] = m_
    if body is not None:                                # 図で「体」なのに体の絵(C1)に無い所は、塗り違い。このままだと消えるので、となりの部品に入れる(横髪に付いた筒やリボンは、横髪へ)
        b = ids.index('BODY'); q = (l == b) & ~(cv2.dilate((body > .3).astype(np.uint8), np.ones((2 * round(4 * k) + 1,) * 2, np.uint8)) > 0)
        if q.any() and q.sum() < .3 * (l == b).sum():
            side_ = [i for i, x in enumerate(ids) if x in ('R06L', 'R06R')]; m_ = pieces(q, side_)
            if m_: rec['体の絵に無いので、となりの部品に入れた'] = m_
    src = ref.rgb * ref.rgba[..., 3:]; raw = l
    for r_, a_ in ((5, 10), (4, 8)): l = snap(src, l, op, n, max(2, round(r_ * k)), max(3, round(a_ * k)))
    l = by_colour(src, l, op, n, 6 * k, 9 * k)
    rec['境目を線に合わせて動いた画素'] = round(float((l != raw)[op].mean()), 4)
    l0 = l; l, rec['まわりへ返した小島'] = _islands(l, op, n, 60 * k * k); l = l.copy()
    if 'FACE' in ids: l = _keep_skin(src, l0, l, ids.index('FACE'), k)
    area = [int((l == i).sum()) for i in range(n)]; rec['部品の画素'] = {names[i]: area[i] for i in range(1, n)}
    for i in range(1, n):
        if C[i][0][:3] in ('R04', 'R06') and area[i] < .002 * op.sum(): problems.append(f'M01: {names[i]}の色({C[i][3]})がほとんどありません。立ち絵にその髪があるのに別の色になっていたら、頼み直すと良くなります。髪型に無ければ、このままで大丈夫です')
        elif area[i] < 40 * k * k: problems.append(f'M01: {names[i]}の色({C[i][3]})が見つかりません。絵に無い部品なら設定から外し、あるなら頼み直してください')
    if 'FACE' in ids and 'R05' in ids:                  # 顔の手前に見えている髪は、後ろ髪ではない(still2rig-psd の、形で確かめる決まりの考え方)
        f = l == ids.index('FACE'); w = f.sum(1); top = w.argmax() if f.any() else 0; low = top + int(np.argmax(w[top:] < .7 * w.max())) if f.any() else 0
        if low > top:
            up = f.copy(); up[low:] = False; q = (l == ids.index('R04')) & _hull(up) & (_dt(~up) < .25 * w.max()); q &= cv2.dilate(cv2.morphologyEx(q.astype(np.uint8), cv2.MORPH_OPEN, np.ones((round(2 * k) + 1,) * 2, np.uint8)), np.ones((3, 3), np.uint8)) > 0; rec['顔の手前の髪を後ろ髪から移した'] = int(q.sum())
            if q.any(): keep = np.isin(l, [i for i, x in enumerate(ids) if x in ('R05', 'R06L', 'R06R')]); l = np.where(q, _nearest(np.where(keep, l, 0), ~keep), l)
    if 'R06L' in ids:                                   # 画面の左右を取り違えた時は、入れ替える
        a, b = ids.index('R06L'), ids.index('R06R'); xa, xb = (np.nonzero(l == i)[1] for i in (a, b))
        if len(xa) and len(xb) and xa.mean() > xb.mean(): l = np.where(l == a, b, np.where(l == b, a, l)); rec['横髪の左右を入れ替えた'] = True
    log['色分けの図'] = rec; return l, ids

# ================================================================ 部品にする
def _ink(l, ids, rgb, order, k):
    """境目の暗い輪郭線は、手前の部品へ渡す(奥の部品に線が残ると、動いた時に線が二重に見える)"""
    lum = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2GRAY); rank = np.array([order.get(i, -1) for i in ids]); z = rank[l].astype(np.float32); out = l
    far = cv2.dilate(lum, np.ones((round(4 * k) * 2 + 1,) * 2, np.uint8))                       # すぐそばの塗りの明るさ
    for _ in range(max(1, round(2 * k))):
        up = cv2.dilate(z, np.ones((3, 3), np.uint8)); take = (up > z) & (z >= 0) & (lum < far - .17) & (lum < .68)
        if not take.any(): break
        H, W = l.shape; new = out.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            s = np.roll(out, (dy, dx), (0, 1)); sz = np.roll(z, (dy, dx), (0, 1)); q = take & (sz == up); new[q] = s[q]; take = take & ~q
        out = new; z = rank[out].astype(np.float32)
    hairy = [i for i, n in enumerate(ids) if n in ('R05', 'R06L', 'R06R')]; e = np.ones((max(3, round(3 * k)),) * 2, np.uint8); drop = np.zeros(l.shape, bool)
    for i in hairy:                                                                             # 髪に付いてきた、まつげ・あごの線(暗くて細いひげ)は、となりへ返す。髪の毛先は明るいので残る
        m = out == i; thick = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, e); q = m & (cv2.dilate(thick, np.ones((2 * max(1, round(k)) + 1,) * 2, np.uint8)) == 0)
        n_, lb, st, _ = cv2.connectedComponentsWithStats(q.astype(np.uint8), connectivity=8); core = m & (thick > 0); ref_ = np.median(lum[core]) if core.any() else 0
        for j in range(1, n_):
            x, y, w, h = st[j, :4]; b = np.s_[y:y + h, x:x + w]; t = lb[b] == j
            if max(w, h) >= 13 * k and np.median(lum[b][t]) < .6 * ref_: drop[b] |= t
    return _nearest(np.where(np.isin(out, hairy), 0, out), np.isin(out, hairy) | (out == 0)) * drop + out * ~drop if drop.any() else out

def _spread(rgb, m, region, k, soft=3., deeper=2.2):
    """region を、m のいちばん近い画素の色で埋める(髪の筋が、そのまま奥へ続く)。縁の輪郭線は手本にしない"""
    core = m & (_dt(m) > deeper * k)
    if core.sum() < .15 * m.sum(): core = m & (_dt(m) > 1.1 * k)
    if not core.any(): core = m
    _, lb = cv2.distanceTransformWithLabels((~core).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); t = np.zeros((lb.max() + 1, 3), np.float32); t[lb[core]] = rgb[core]; x = t[lb]
    y = np.where(region[..., None], cv2.GaussianBlur(x, (0, 0), soft * k), rgb); return y

def _matte(rgb, m, c, full, k):
    """境目の1〜2px を、両側の色から半透明にする。混ざった色は、部品だけの色に戻す(緑抜きと同じ考え方を、となりの部品の色で行う)"""
    s = max(1, k); inn, out = _dt(full), _dt(~full); band = full & (inn <= 1.6 * s); soft = cv2.GaussianBlur(full.astype(np.float32), (0, 0), .6 * s); y = np.float32([.299, .587, .114])
    F, wf = _local(c, full & (inn > 1.2 * s), 2.2 * s); f0, _ = _local(c, full, 1.2 * s); F = np.where((wf > .02)[..., None], F, f0); B, wb = _local(rgb, ~full & (out > 1.2 * s), 2.2 * s)
    v = F - B; q = (v ** 2).sum(-1); a = np.clip(((rgb - B) * v).sum(-1) / np.maximum(q, 1e-4), 0, 1); t = np.clip((q - .02) / .06, 0, 1) * (wb > .02); a = np.maximum(cv2.GaussianBlur((a * t + np.maximum(soft, .6) * (1 - t)).astype(np.float32), (0, 0), .4 * s), .3)
    ink = np.clip(((F @ y) - (rgb @ y) - .05) / .1, 0, 1); ink = np.clip(1.5 * cv2.GaussianBlur((ink * full).astype(np.float32), (0, 0), .7 * s), 0, 1); a = np.maximum(a, ink * np.clip(1.5 * soft - .1, 0, 1))      # 輪郭線は残す(点々にならないよう、線に沿ってならす)
    a = np.where(band, a, full.astype(np.float32))
    u = np.clip((rgb - (1 - a[..., None]) * B) / np.maximum(a[..., None], .05), 0, 1); return np.where((band & m & (a < .98))[..., None], u, c), a

def _rows(m):
    """行ごとに、左の端から右の端までを埋める"""
    a = np.maximum.accumulate(m, 1); b = np.maximum.accumulate(m[:, ::-1], 1)[:, ::-1]; return a & b

def _rim(l, ra, k):
    """立ち絵の外側の半透明の縁(1〜2px)も、すぐ内側の部品に入れる"""
    q = (l == 0) & (ra > .02) & (_dt(l == 0) <= 2.5 * k); return np.where(q, _nearest(l, l == 0), l)

def parts(l, ids, ref, spec, log, back=None):
    """番号の地図 → {部品の番号: RGBA}。見えている所は立ち絵の画素。隠れている所は描き足す。back: 後ろ髪だけを頼んだ絵(R04、あれば)"""
    rgb, ra = ref.rgb, ref.rgba[..., 3]; H, W = l.shape; k = W / 864; no = np.zeros((H, W), bool); I = {n: i for i, n in enumerate(ids)}; rows = spec.get('accessories', []) + spec.get('sway', []); kind = {a['id']: a.get('part') for a in rows}
    def near(m, d): return _dt(~m) <= d if m.any() else no
    acc = [a['id'] for a in spec.get('accessories', [])]; sway = [a['id'] for a in spec.get('sway', [])]
    order = {'BG': -1, 'R04': 1, 'BODY': 3, 'FACE': 4, 'R06L': 6, 'R06R': 6, 'R05': 7}; order.update({a: 0 if kind[a] in BEHIND else 8 for a in acc}); order.update({s: 4.5 if kind[s] == 'skirt' else 5 for s in sway})
    for a in sway + acc:                                                                         # となりの輪郭線だけを拾った、細い筋を返す(布は、離れた切れ端も)
        q = l == I[a]
        if not q.any(): continue
        e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(1.5 * k) + 1,) * 2); thick = cv2.dilate(cv2.morphologyEx(q.astype(np.uint8), cv2.MORPH_OPEN, e), np.ones((2 * round(2 * k) + 1,) * 2, np.uint8)) > 0
        thin = q & ~thick; ring = near(l == 0, 1.5 * k); n_, lb, st, _ = cv2.connectedComponentsWithStats(thin.astype(np.uint8), connectivity=8); drop = np.zeros(n_, bool)
        for j in range(1, n_): drop[j] = ring[lb == j].mean() < .9 if kind[a] == 'skirt' or st[j, 4] > 12 * k else False
        drop = drop[lb] | (q & ~_main(q) if a in sway else no)
        if drop.any(): l = _nearest(l, drop | (l == 0)) * (l > 0)
    front = np.isin(l, [I[n] for n in ('R05', 'R06L', 'R06R') if n in I]); m = l == I['R04']
    if m.any() and front.any():                                                                 # 手前の髪のふちに沿った、後ろ髪の細い筋(図の境目の甘さ)は、手前の髪へ
        e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(1.5 * k) + 1,) * 2); q = m & ~(cv2.dilate(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, e), e) > 0); n_, lb, st, _ = cv2.connectedComponentsWithStats(q.astype(np.uint8), connectivity=8); f_ = near(front, 1.5 * k); b_ = near((l > 0) & ~front & ~m | (l == 0), 1.5 * k); cnt = np.bincount(lb[q], minlength=n_); q &= ((np.bincount(lb[q & f_], minlength=n_) > .7 * cnt) & (np.bincount(lb[q & b_], minlength=n_) < .4 * cnt))[lb]
        if q.any(): l = np.where(q, _nearest(np.where(front, l, 0), ~front), l)
    f = l == I['FACE']
    if f.any() and front.any():                                                                  # 髪に付いてきた肌の切れ端は、顔へ返す(髪の下の肌は、顔の土台の絵が持っている)
        sm = cv2.blur(rgb, (3, 3)); skin, w = _local(rgb, f & (_dt(f) > 2 * k), 12 * k); own, w2 = _local(rgb, front & (_dt(front) > 2 * k), 8 * k); a_, b_ = np.abs(sm - skin).max(-1), np.abs(sm - own).max(-1); q = front & near(f, 9 * k) & (w > 1e-3) & (a_ < .06) & (a_ < .4 * b_)
        n_, lb = cv2.connectedComponents((q | f).astype(np.uint8), connectivity=8); q &= np.isin(lb, np.unique(lb[f])); l = np.where(q, I['FACE'], l)
    cover = [a['id'] for a in spec.get('accessories', []) if a.get('cover_head') or a.get('part') == 'hat']
    l = _ink(l, ids, rgb, {a: 3 if kind.get(a) == 'skirt' else v for a, v in order.items()}, k); l0 = l; l, _ = _islands(l, ref.opaque, len(ids), 150 * k * k); l = _keep_skin(rgb, l0, l, I['FACE'], k); l = _rim(l, ra, k); M = {n: l == i for n, i in I.items()}; no = np.zeros((H, W), bool); g = lambda n: M.get(n, no); hair = g('R05') | g('R04') | g('R06L') | g('R06R')
    face = g('FACE'); fy, fx = np.nonzero(face if face.any() else g('R05')); fw = float(np.percentile(fx, 98) - np.percentile(fx, 2)); eye = float(np.percentile(fy, 35)); out = {}; add = {}
    def higher(n): return np.isin(l, [I[x] for x in ids[1:] if order[x] > order[n]])
    def make(n, grow, deeper=2.2, soft=3.):
        m = g(n); grow = grow & ~m & deep; full = m | grow; c = _spread(rgb, m, grow, k, soft, deeper) if grow.any() else rgb
        c, a = _matte(rgb, m, c, full, k); rim = near(ra < .98, 1.6 * k); a = np.where(rim & full, ra, a); add[n] = int(grow.sum()); return np.dstack([c, a * (ra > 0)]).astype(np.float32)
    head = np.arange(H)[:, None] < eye + .2 * fw; deep = _dt(ref.opaque) > 4 * k                  # deep: 絵の外側の縁から離れた所(描き足した所が、外へにじまないように)
    for n in ids[1:]:
        m = g(n)
        if n in ('FACE', 'BODY') or not m.any(): continue
        up = higher(n)
        if n == 'R05':
            top = m & head; caps = np.isin(l, [I[a] for a in cover]); mass = cv2.blur((top.sum(0) > .1 * fw).astype(np.float32)[None], (2 * round(.06 * fw) + 1, 1)) > .8; first = np.where(top.any(0) & mass[0], top.argmax(0), -1)[None]; yy = np.arange(H)[:, None]
            grow = (up & ~caps & head & (_hull(top) | near(top, .07 * fw))) | (caps & (yy < first) & (yy > first - .3 * fw)) if top.any() else no      # 帽子や飾りの下の、髪の根元
        elif n in ('R06L', 'R06R'):
            ys, xs = np.nonzero(m); top = ys < np.percentile(ys, 30); x0, x1 = xs[top].min() - 3 * k, xs[top].max() + 3 * k; X = np.arange(W)[None]; caps = np.isin(l, [I[a] for a in cover]); deep_in = _dt(hair | np.isin(l, [I[a] for a in acc])) > .06 * fw; grow = up & (~caps | near(m, .03 * fw)) & (deep_in | near(m, .025 * fw)) & near(m, .22 * fw) & (X >= x0) & (X <= x1) & (np.arange(H)[:, None] < np.percentile(ys, 30))
        elif n == 'R04': continue
        elif kind.get(n) in BEHIND: grow = up & near(m, .3 * fw)
        elif kind.get(n) == 'skirt': h = _cloth(m, l == 0, k); grow = (up & h & (np.arange(H)[:, None] > np.nonzero(m)[0].min() + 4 * k)) | (g('BODY') & h & _hands(g('BODY'), m))
        elif n in cover: grow = _hull(m) & (hair | face)                    # かぶり物は丸ごとの形にする(組み立てが手前と奥に分ける)
        elif n in acc: grow = no                                                                    # 髪の上にある飾り。下の髪の方を描き足してある
        else: grow = up & near(m, .09 * fw)
        if n in ('R06L', 'R06R') and grow.any():                                                  # 根元は、そこに見えている前髪の色でなじませる(前髪が動いても、境目が目立たない)
            x = make(n, grow); c_, w_ = _local(rgb, hair & (_dt(hair) > 2 * k), 5 * k); t = np.clip(_dt(~m) / (5 * k), 0, 1) * (w_ > 1e-3) * (grow & ~m); x[..., :3] = x[..., :3] * (1 - t[..., None]) + c_ * t[..., None]; out[n] = x.astype(np.float32); continue
        out[n] = make(n, grow, 8., 5.) if kind.get(n) == 'skirt' or n in cover else make(n, grow)
    out['R04'] = _back(rgb, ra, g, l, I, hair, face, fw, k, ref, add, back, log, near)
    t = np.ones((H, W), np.float32)                                                              # 部品どうしの境目で、どちらも半透明だと奥が透ける。見えている方の部品を、元の絵の濃さに戻す
    for x in out.values():
        if x is not None: t = t * (1 - x[..., 3])
    thin = (1 - t < ra - .03) & ~near(face | g('BODY'), 3 * k)
    for n, x in out.items():
        q = thin & g(n)
        if x is not None and q.any(): x[q] = np.concatenate([rgb[q], ra[q][:, None]], 1)
    for a, b in (('R06L', 'R06R'),):
        if a in out or b in out: out['R06'] = L.over(out.pop(a), out.pop(b)) if a in out and b in out else out.pop(a if a in out else b)
    log['描き足した画素'] = add; return {n: x for n, x in out.items() if x is not None}, l

def _main(m, part=.04):
    """小さな切れ端を除いた本体"""
    n, lb, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8); return np.isin(lb, [i for i in range(1, n) if st[i, 4] >= part * st[1:, 4].max()])

def _hull(m):
    """布の外形。手で隠れて凹んだ所をまたぐ、いちばん外側の形"""
    o = np.zeros(m.shape, np.uint8); cv2.fillConvexPoly(o, cv2.convexHull(np.stack(np.nonzero(_main(m))[::-1], 1).astype(np.int32)), 1); return o > 0

def _cloth(m, bg, k):
    """布の左右の端。手や袖に隠れた行は、上下の見えている端をつないで決める"""
    H, W = m.shape; q = _main(m); ys = np.nonzero(q.any(1))[0]; out = np.zeros(m.shape, bool); ed = []
    for s in (1, -1):
        w = q[:, ::s]; x = w[ys].argmax(1); o = np.clip(x - round(5 * k), 0, W - 1); true = bg[:, ::s][ys, o] | (x < 4)          # 端のすぐ外が背景なら、本当の端
        true[:max(2, len(ys) // 40)] = True; f = np.interp(ys, ys[true], x[true]); f = np.minimum(f, x) if s else f; ed.append(f if s == 1 else W - 1 - f)
    X = np.arange(W)[None]; out[ys] = (X >= ed[0][:, None]) & (X <= ed[1][:, None]); return out

def _hands(body, skirt):
    """スカートの手前にある手や袖(スカートの上の端より下で、左右がスカートにはさまれた所だけ、のまとまり)"""
    y0 = np.nonzero(skirt)[0].min(); low = body.copy(); low[:y0] = False; n, lb, st, _ = cv2.connectedComponentsWithStats(low.astype(np.uint8)); H = len(body)
    return np.isin(lb, [i for i in range(1, n) if st[i, 1] + st[i, 3] < H - 2])

def _back(rgb, ra, g, l, I, hair, face, fw, k, ref, add, back, log, near):
    """後ろ髪: 見えている所は立ち絵。顔・首・前髪の奥は、見えている後ろ髪の暗い所の色で埋める(頼んだ絵があれば、その絵を色だけ合わせて使う)"""
    m = g('R04'); H, W = m.shape
    if not (m.any() or g('R05').any()): return None
    yy = np.arange(H)[:, None]; fy = np.nonzero(face)[0]; chin = np.percentile(fy, 75) if len(fy) else H * .4; shell = hair | face; solid = _rows(shell) & (yy <= chin)
    wide = cv2.morphologyEx((_rows(_main(m)) | solid & (yy > chin - 3 * k)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((2 * round(.15 * fw) + 1, 1), np.uint8)) > 0 if m.any() else m      # 首の横の髪が途切れ途切れでも、奥は続いた面にする
    low = wide & (yy > chin) & (~g('BODY') | (yy < np.nonzero(m)[0].max() - 6 * k)) if m.any() else np.zeros_like(m)
    inner = _dt(np.pad(solid | low | m, 1))[1:-1, 1:-1] > 3 * k; full = m | ((inner | low) & (_dt(ref.opaque) > 4 * k)); hid = full & ~m
    vis = m & (_dt(m) > 2 * k); lum = rgb @ np.float32([.299, .587, .114])
    if vis.sum() > 200 * k * k: q = rgb[vis]; y = lum[vis]; dark = np.median(q[y <= np.percentile(y, 33)], 0); src = '見えている後ろ髪の暗い所'
    else: f = g('R05') & (_dt(g('R05')) > 2 * k); q = rgb[f] if f.any() else rgb[hair]; y = q @ np.float32([.299, .587, .114]); dark = np.median(q[y <= np.percentile(y, 33)], 0) * .78; src = '前髪の暗い所'
    if back is not None and ((back[..., 3] > .9) & hid).sum() > .4 * hid.sum():                 # 頼んだ絵: 色をチャンネルごとの倍率で合わせる(still2rig-psd の考え方)
        b = (back[..., 3] > .9) & hid; gain = np.clip(dark / np.maximum(np.median(back[..., :3][b], 0), .02), .5, 1.8); c = np.clip(back[..., :3] * gain, 0, 1); c = np.where((back[..., 3] > .9)[..., None], c, dark); src += '・頼んだ絵(R04)'
    else: c = np.broadcast_to(dark.astype(np.float32), rgb.shape)
    if m.any():                                                                                  # 見えている所との境目は、となりの色からなだらかに
        y_ = rgb @ np.float32([.299, .587, .114]); loc, _ = _local(np.repeat(y_[..., None], 3, 2), m, 6 * k); core = m & (_dt(m) > 1.5 * k) & (y_ > loc[..., 0] - .06); s, wt = _local(rgb, core if core.any() else m, 5 * k); w = (np.clip(1 - _dt(~m) / (14 * k), 0, 1) * np.clip(wt / 1e-3, 0, 1))[..., None]; c = c * (1 - w) + s * w
    c = np.where(m[..., None], rgb, c).astype(np.float32); a = np.maximum(cv2.GaussianBlur(full.astype(np.float32), (0, 0), .7 * max(1, k)) * full, 0); a = np.where(near(ra < .98, 1.6 * k) & full, ra, a)
    log['後ろ髪の奥の色'] = dict(もと=src, 色=[round(float(v), 2) for v in dark]); add['R04'] = int(hid.sum()); return np.dstack([c, a]).astype(np.float32)

# ================================================================ 組み立てから呼ぶ
def split(path, ref, spec, strong, log, problems, back_path=None, body_path=None):
    body = L.key(body_path, ref.W, ref.H, strong_despill=strong)[..., 3] if body_path else None
    l, ids = read(path, ref, spec, problems, log, body); back = L.key(back_path, ref.W, ref.H, strong_despill=strong) if back_path else None; P, l = parts(l, ids, ref, spec, log, back); return P, l, ids

def to_sheet(path, ref, spec, out, strong, log, problems, back_path=None, body_path=None):
    """図を読んで、gemini/_sheet/ に R04・R05・R06・A・S を書く(透明な PNG)。戻り値: 書いた部品の番号"""
    P, l, ids = split(path, ref, spec, strong, log, problems, back_path, body_path)
    for n, x in P.items():
        L.save_rgba(x, os.path.join(out, n + '.png'))
    for a in spec.get('accessories', []):                                                        # かぶり物の、手前と奥の分け目に使う
        if a['id'] in P: Image.fromarray((l == ids.index(a['id'])).astype(np.uint8) * 255).save(os.path.join(out, 'M01_見えている所_' + a['id'] + '.png'))
    return list(P)

def view(l, spec, ref):
    C = np.array([c[2] for c in classes(spec)], np.uint8); return (.45 * C[l] + .55 * ref.rgb * 255 * ref.rgba[..., 3:] + .55 * 40 * (1 - ref.rgba[..., 3:])).clip(0, 255).astype(np.uint8)

def inspect(cdir, path):
    spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8')); ref = L.Ref(os.path.join(cdir, 'source', '立ち絵.png')); out = os.path.join(cdir, 'split', '色分け'); os.makedirs(out, exist_ok=True); log, pr = {}, []
    r4, c1 = ((L.raw_files(os.path.join(cdir, 'gemini'), n) or [None])[-1] for n in ('R04', 'C1')); P, l, ids = split(path, ref, spec, not spec.get('green_in_character', False), log, pr, r4, c1)
    for n, x in P.items(): L.save_rgba(x, os.path.join(out, n + '.png'))
    Image.fromarray(view(l, spec, ref)).save(os.path.join(out, '確認_色分け.png')); cells = []
    for n, x in P.items():
        s = 360 / ref.H; a = x[..., 3:]; cells.append(cv2.resize((x[..., :3] * a + .25 * (1 - a)).astype(np.float32), None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
    Image.fromarray((np.hstack(cells).clip(0, 1) * 255).astype(np.uint8)).save(os.path.join(out, '確認_部品.png')); json.dump(dict(log=log, problems=pr), open(os.path.join(out, '点検.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1); return log, pr


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('prompt', 'inspect'): raise SystemExit(__doc__)
    if sys.argv[1] == 'prompt': print(prompt(json.load(open(os.path.join(sys.argv[2], 'spec.json'), encoding='utf-8'))))
    else:
        lg, pr = inspect(sys.argv[2], sys.argv[3]); print(json.dumps(lg, ensure_ascii=False, indent=1)); print('\n'.join(pr) or '頼み直しが要る所は見つかりませんでした')
