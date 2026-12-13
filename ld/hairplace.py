"""髪シート(H01)の4部品(後ろ髪・前髪・左右の横髪)の位置と倍率を決める。

やること
1. 候補を出す: 色・形の照合と、毛束の線の照合の2通りで、部品ごとに複数の (x, y, 倍率) を出す。
   ldformat.place_hair_sheet の従来の結果も「現行」候補として受け取る。
2. 共通の物差しで採点する: 候補を元絵に置き、見えているはずの所の色が元絵と合う画素数から、
   合わない画素数と元絵の外へ出る画素数を引く(照合方法ごとの相関値は比べない)。
   後ろ髪は体と顔の肌で隠れる所を採点から外す(隠れた所に元絵と同じ色を求めない)。
3. 頭の位置で候補をふるう: 肌から求めた顔の箱を物差しにして、前髪は額、横髪はこめかみ、
   後ろ髪は頭頂から始まる候補だけを残す。キャラ名・座標・倍率の固定値は持たない。
4. 残った上位の候補の周りを少しずつ動かして整え、最良と次点を記録する。
   頭から外れた候補しかない部品は置かずに「要確認」へ出す。
"""
import numpy as np
import cv2

PART_NAMES = ('後ろ髪', '前髪', '左横髪', '右横髪')

# ---- 調整できる値(倍率は顔の幅 fw に対する割合)
SETTINGS = dict(
    color_tol=22.0,        # 色が合うとみなす Lab の差
    overflow_weight=2.0,   # 元絵の外に出た画素の重み
    peaks_per_scale=3,     # 1つの倍率で拾う山の数
    keep_per_method=12,    # 方法ごとに採点へ回す候補の数
    refine_top=4,          # 細かく動かす候補の数
    search_scale=.5,       # 候補探しは縮小した絵で行う(細かい位置は後で原寸で整える)
    scale_step=.025,       # 候補探しの倍率の刻み(対数)
    warn_ratio=.6,         # 採用した候補の一致(共通)がこれ未満なら「要確認」に出す
    side_min_ratio=.8,     # 横髪はこの一致に届かなければ置かない(シートの横髪が元絵に無い形の時。後ろ髪の一部として描かれている等)
)


# ================================================================ 頭の物差し
def head_marks(ref, face_box, skin_m, body_top):
    """肌の塊から顔の左右・額の上端、人物の上端から頭頂を求める。"""
    x0, y0, x1, y1 = [int(v) for v in face_box]
    fw = max(1, x1 - x0)
    cols = ref.opaque[:, x0:x1]
    rows = np.flatnonzero(cols.any(1))
    head_top = int(rows[0]) if rows.size else max(0, y0 - fw)
    return dict(cx=(x0 + x1) / 2, fx0=x0, fx1=x1, skin_top=y0, fw=fw,
                head_top=head_top, body_top=int(body_top))


def gate(name, box, m):
    """候補の外形 box=(x0,y0,x1,y1) が頭の上で部品らしい所にあるか。戻り値: 退けた理由のリスト(空なら合格)"""
    bx0, by0, bx1, by1 = box
    w = bx1 - bx0; cxp = (bx0 + bx1) / 2
    fw, cx, st = m['fw'], m['cx'], m['skin_top']
    why = []
    if name == '前髪':
        if abs(cxp - cx) > .3 * fw: why.append('顔の中心から左右に外れる')
        if by0 >= st: why.append('上端が額より下')
        if by1 < st - .25 * fw: why.append('毛先が額まで届かない')
        # 毛先の下限は決めない。姫カットや長い前髪(鈴仙・咲夜)は顔より下まで届く。小さく胸に吸着する失敗は、上端と中心と幅の条件で落ちる
        if not (.7 * fw <= w <= 2.6 * fw): why.append('幅が顔と合わない')
    elif name == '後ろ髪':
        if by0 >= st: why.append('上端が額より下')
        if by0 < m['head_top'] - .5 * fw: why.append('頭頂より上に浮く')
        if abs(cxp - cx) > .3 * fw: why.append('顔の中心から左右に外れる')
        if w < .9 * fw: why.append('顔より細い')
    else:
        left = name == '左横髪'
        if (cxp < cx) != left: why.append('顔の反対側')
        if by0 > st + .5 * fw: why.append('根元が目の高さより下')
        lo, hi = (m['fx0'] - .6 * fw, m['fx0'] + .3 * fw) if left else (m['fx1'] - .3 * fw, m['fx1'] + .6 * fw)
        if bx1 < lo or bx0 > hi: why.append('こめかみから離れている')
    return why


# ================================================================ 共通の採点
class Scorer:
    """候補を元絵に置き、部品の種類に関係なく同じ式で採点する。"""

    def __init__(self, ref, body_alpha, skin_m, cover=None):
        self.ref = ref
        self.lab = cv2.cvtColor(ref.rgb.astype(np.float32), cv2.COLOR_RGB2LAB)
        body = (body_alpha > .25).astype(np.uint8) if body_alpha is not None else np.zeros((ref.H, ref.W), np.uint8)
        skin = skin_m.astype(np.uint8) if skin_m is not None else np.zeros_like(body)
        # 後ろ髪は体と顔の後ろ。そこは元絵で別の物が見えているので採点しない
        self.hide_back = (cv2.dilate(body, np.ones((9, 9), np.uint8)) | cv2.dilate(skin, np.ones((5, 5), np.uint8))) > 0
        # 帽子・リボンなどの飾りは髪の手前に見える。どの部品でも、そこでは色を求めない
        self.cover = cover if cover is not None else np.zeros((ref.H, ref.W), bool)
        self.person = int(ref.opaque.sum())

    def place(self, part, s, x, y):
        """部品を倍率 s で (x, y) に置いた時の、画面内のアルファ・Lab と置き場所を返す。"""
        z = cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        h, w = z.shape[:2]
        X0, Y0 = max(0, x), max(0, y)
        X1, Y1 = min(self.ref.W, x + w), min(self.ref.H, y + h)
        if X0 >= X1 or Y0 >= Y1:
            return None
        sub = z[Y0 - y:Y1 - y, X0 - x:X1 - x]
        lab = cv2.cvtColor(np.ascontiguousarray(sub[..., :3]), cv2.COLOR_RGB2LAB)
        return sub[..., 3], lab, (X0, Y0, X1, Y1), (x, y, x + w, y + h), z

    def score(self, name, part, s, x, y):
        r = self.place(part, s, int(round(x)), int(round(y)))
        if r is None:
            return None
        a, lab, (X0, Y0, X1, Y1), full_box, z = r
        A = a > .5
        lost = int((z[..., 3] > .5).sum() - A.sum())          # 画面の外へ出た分
        op = self.ref.opaque[Y0:Y1, X0:X1]
        V = A & op & ~self.cover[Y0:Y1, X0:X1]
        if name == '後ろ髪':
            V &= ~self.hide_back[Y0:Y1, X0:X1]
        d = np.linalg.norm(lab - self.lab[Y0:Y1, X0:X1], axis=2)
        agree = int((V & (d < SETTINGS['color_tol'])).sum())
        disagree = int(V.sum() - agree)
        over = int((A & ~op).sum()) + lost
        ys, xs = np.nonzero(A)
        box = (X0 + int(xs.min()), Y0 + int(ys.min()), X0 + int(xs.max()) + 1, Y0 + int(ys.max()) + 1) if xs.size else full_box
        val = agree - disagree - SETTINGS['overflow_weight'] * over
        return dict(点=float(val), 合う=agree, 合わない=disagree, はみ出し=over,
                    一致=round(agree / max(1, agree + disagree + over), 3),
                    点_人物比=round(float(val) / max(1, self.person), 4), box=box)


# ================================================================ 候補を出す
def _peaks(res, n, rad):
    """照合結果の上位 n 個の山(近すぎる山は1つにまとめる)。"""
    r = res.copy(); out = []
    for _ in range(n):
        _, mx, _, (px, py) = cv2.minMaxLoc(r)
        if not np.isfinite(mx) or mx <= -1:
            break
        out.append((float(mx), px, py))
        r[max(0, py - rad[1]):py + rad[1] + 1, max(0, px - rad[0]):px + rad[0] + 1] = -2
    return out


def _nms(cands, keep):
    cands = sorted(cands, key=lambda c: -c['照合値'])
    out = []
    for c in cands:
        if any(abs(c['x'] - o['x']) < 8 and abs(c['y'] - o['y']) < 8 and abs(c['倍率'] / o['倍率'] - 1) < .04 for o in out):
            continue
        out.append(c)
        if len(out) >= keep:
            break
    return out


def hair_lines(rgb):
    g = rgb @ np.array([.299, .587, .114], np.float32)
    return cv2.GaussianBlur(g, (0, 0), .8) - cv2.GaussianBlur(g, (0, 0), 4)


def line_candidates(ref, part, scales, y_limit, target=None):
    """毛束の線で照合した候補。y_limit: 部品の上端がこれより下の候補は出さない。"""
    if target is None:
        target = hair_lines(ref.rgb); target[~ref.opaque] = 0
    q = SETTINGS['search_scale']
    target = cv2.resize(target, None, fx=q, fy=q, interpolation=cv2.INTER_AREA)
    src = part.copy(); src[..., :3] *= src[..., 3:]
    out = []
    for s in scales:
        z = cv2.resize(src, None, fx=s * q, fy=s * q, interpolation=cv2.INTER_AREA)
        a = z[..., 3:]
        lines = hair_lines(z[..., :3] + .65 * (1 - a)) * a[..., 0]
        bx, by, bw, bh = cv2.boundingRect((np.abs(lines) > .001).astype(np.uint8))
        if not bw or not bh or bw >= target.shape[1] or bh >= target.shape[0]:
            continue
        res = cv2.matchTemplate(target, np.ascontiguousarray(lines[by:by + bh, bx:bx + bw]), cv2.TM_CCORR_NORMED)
        res = res[:max(0, int(y_limit * q))]
        if not res.size:
            continue
        for v, px, py in _peaks(res, SETTINGS['peaks_per_scale'], (max(2, bw // 6), max(2, bh // 6))):
            out.append(dict(方法='線', 照合値=v, 倍率=float(s), x=int(round((px - bx) / q)), y=int(round((py - by) / q))))
    return _nms(out, SETTINGS['keep_per_method'])


def palette_mask(ref_lab, part, tol):
    """元絵のうち、部品の色(代表色のどれか)に近い画素。色と形の照合に使う。"""
    a = part[..., 3] > .9
    lab = cv2.cvtColor(np.ascontiguousarray(part[..., :3]), cv2.COLOR_RGB2LAB)[a]
    if len(lab) < 50:
        return np.zeros(ref_lab.shape[:2], np.float32)
    k = min(6, len(lab) // 20)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, .5)
    cv2.setRNGSeed(0)                                    # 再実行で同じ結果にする
    _, lab_k, cen = cv2.kmeans(lab.astype(np.float32), k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    cnt = np.bincount(lab_k.ravel(), minlength=k)
    cen = cen[cnt > .05 * len(lab)]                     # 飾りなどの少ない色は使わない
    d = np.min(np.stack([np.linalg.norm(ref_lab - c, axis=2) for c in cen]), 0)
    return (d < tol).astype(np.float32)


def color_candidates(ref, ref_lab, part, scales, y_limit):
    """部品の色に近い元絵の画素の広がりと、部品の形(アルファ)を照合した候補。"""
    hm = palette_mask(ref_lab, part, SETTINGS['color_tol'])
    hm[~ref.opaque] = 0
    q = SETTINGS['search_scale']
    hm = cv2.resize(hm, None, fx=q, fy=q, interpolation=cv2.INTER_AREA)
    T = (part[..., 3] > .5).astype(np.float32)
    out = []
    for s in scales:
        t = cv2.resize(T, None, fx=s * q, fy=s * q, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= hm.shape[0] or t.shape[1] >= hm.shape[1]:
            continue
        ys = np.flatnonzero(t.any(1)); top = int(ys[0]) if ys.size else 0
        res = cv2.matchTemplate(hm, t, cv2.TM_CCOEFF_NORMED)
        res = res[:max(0, int(y_limit * q) - top)]
        if not res.size:
            continue
        for v, px, py in _peaks(res, SETTINGS['peaks_per_scale'], (max(2, t.shape[1] // 6), max(2, t.shape[0] // 6))):
            out.append(dict(方法='色と形', 照合値=v, 倍率=float(s), x=int(round(px / q)), y=int(round(py / q))))
    return _nms(out, SETTINGS['keep_per_method'])


# ================================================================ 整える・選ぶ
def refine(scorer, name, part, c, marks):
    """候補の周りで位置と倍率を少しずつ動かし、共通の点が上がる所へ寄せる(頭の条件を保ったまま)。"""
    s, x, y = c['倍率'], c['x'], c['y']
    best = scorer.score(name, part, s, x, y)
    if best is None:
        return None
    for step_xy, step_s in ((8, .03), (4, .015), (2, .008), (1, .004)):
        moved = True
        while moved:
            moved = False
            for ds, dx, dy in ((step_s, 0, 0), (-step_s, 0, 0), (0, step_xy, 0), (0, -step_xy, 0), (0, 0, step_xy), (0, 0, -step_xy)):
                ns = s * (1 + ds)
                # 倍率を変えた時は部品の中心を保つ
                cxp = x + part.shape[1] * s / 2; cyp = y + part.shape[0] * s / 2
                nx = cxp - part.shape[1] * ns / 2 + dx; ny = cyp - part.shape[0] * ns / 2 + dy
                r = scorer.score(name, part, ns, nx, ny)
                if r is None or r['点'] <= best['点'] or gate(name, r['box'], marks):
                    continue
                best, s, x, y, moved = r, ns, int(round(nx)), int(round(ny)), True
    out = {k: v for k, v in c.items() if k not in best}
    return dict(out, 倍率=float(s), x=int(x), y=int(y), **best, 元=c)


def choose(ref, name, part, marks, scorer, extra=(), body_alpha=None, scales=None, full_height=False):
    """部品1つ分。候補を出し、頭の条件でふるい、共通の点で選ぶ。
    戻り値: dict(採用, 次点, 候補数, 退けた) 採用が None なら頭に合う候補が無い。"""
    fw = marks['fw']
    if scales is None:
        # 部品の幅は顔の幅の 0.6〜3 倍に収まるはず。そこから倍率の範囲を決める
        wpart = max(1, int((part[..., 3] > .5).any(0).sum()))
        lo = {'前髪': .7, '後ろ髪': .9}.get(name, .25) * fw / wpart
        hi = {'前髪': 2.6, '後ろ髪': 6.0}.get(name, 2.0) * fw / wpart
        scales = np.exp(np.arange(np.log(max(.2, lo)), np.log(min(3.0, hi)), SETTINGS['scale_step']))
    y_limit = marks['skin_top']
    lines = hair_lines(ref.rgb); lines[~ref.opaque] = 0
    if name == '後ろ髪' and body_alpha is not None:
        lines = lines.copy(); lines[body_alpha > .2] = 0
    cands = list(extra)
    if full_height:
        # 比較用: 上端の制限なしで線を照合した1位(霊夢の後ろ髪で腰へ飛んだ型)。頭の条件で採否を決める
        top = line_candidates(ref, part, scales, ref.H, lines)[:1]
        cands += [dict(c, 方法='線(全高)') for c in top]
    cands += line_candidates(ref, part, scales, y_limit, lines)
    cands += color_candidates(ref, scorer.lab, part, scales, y_limit)
    scored, rejected = [], []
    for c in cands:
        r = scorer.score(name, part, c['倍率'], c['x'], c['y'])
        if r is None:
            continue
        c = dict(c, **r)
        why = gate(name, r['box'], marks)
        if why:
            rejected.append(dict(c, 退けた理由=why))
        else:
            scored.append(c)
    scored.sort(key=lambda c: -c['点'])
    refined = [r for r in (refine(scorer, name, part, c, marks) for c in scored[:SETTINGS['refine_top']]) if r]
    refined.sort(key=lambda c: -c['点'])
    best = refined[0] if refined else None
    second = None
    if best:
        for c in refined[1:] + scored:
            if abs(c['x'] - best['x']) > 10 or abs(c['y'] - best['y']) > 10 or abs(c['倍率'] / best['倍率'] - 1) > .05:
                second = c; break
    rejected.sort(key=lambda c: -c['点'])
    return dict(採用=best, 次点=second, 候補数=len(cands), 退けた=rejected[:3], 合格した数=len(scored),
                全候補=scored + rejected)


def brief(c):
    """レポート用に短くする。"""
    if c is None:
        return None
    keys = ('方法', '倍率', 'x', 'y', '一致', '点_人物比', '合う', '合わない', 'はみ出し', '退けた理由')
    out = {k: (round(c[k], 3) if isinstance(c[k], float) else c[k]) for k in keys if k in c}
    return out


def record(ch, method_names=('現行', '線(全高)')):
    """ログ用: 採用・次点と、比較用の候補(現行など)がどう扱われたか。"""
    out = dict(採用=brief(ch['採用']), 次点=brief(ch['次点']), 候補数=ch['候補数'], 頭に合った候補=ch['合格した数'])
    for m in method_names:
        c = next((c for c in ch['全候補'] if c['方法'] == m), None)
        if c is None:
            continue
        if ch['採用'] is not None and ch['採用'].get('元') is c:
            out[m] = '採用(周りで整えた)'
        else:
            out[m] = brief(c)
    if ch['採用'] is None:
        out['退けた上位'] = [brief(c) for c in ch['退けた']]
    return out
