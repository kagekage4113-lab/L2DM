# -*- coding: utf-8 -*-
"""R00(立ち絵)だけから、顔・目・眉・口・髪の範囲を推定する。前回の組み立て結果は使わない。

    python ldregions.py <キャラのフォルダ>      … regions.json と regions_確認.png を作る(手で直した範囲は残す)

範囲はすべて汎用の手がかり(肌の塊、肌の中の穴、左右の対称、髪の色の塊)だけで決める。キャラ専用の処理は持たない。
推定が外れた範囲は、画面(ld_ui.py の「範囲と枠」)でドラッグして直す。直した範囲は "edited": true になり、
次に推定し直しても上書きされない。
"""
import os, sys, json, hashlib
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ldlib as L
import ldformat

# 調整できる値(画風ごとの差はここで吸収する。キャラ名では分けない)
DETECT = dict(
    eye_min_area=.002,     # 目の候補の最小の面積(顔の箱の面積に対する割合)
    eye_dark=.45,          # 目の候補の中の「暗い所」の明るさの上限
    eye_dark_share=.12,    # 目の候補に必要な暗い所の割合
    pair_dy=.12,           # 左右の目の高さの差の上限(顔の幅に対する割合)
    pad=.18,               # 範囲を少し広げる量(部品の幅に対する割合)。枠に入れた時に端が切れないように
    brow_up=1.3,           # 眉を探す高さ(目の高さの何倍上まで)
    hair_band=.35,         # 髪の色を取る帯の高さ(顔の高さに対する割合。顔の上)
    hair_tol=.16,          # 髪の色からの差の上限
    face_warm=2.0,         # 顔の塊を選ぶ時の、暖色の割合の重み
    face_area=.5,          # 顔の塊を選ぶ時の、大きさ(一番大きな肌の塊に対する割合)の重み
    face_high=3.0,         # 顔の塊を選ぶ時の、人物の上の方にあることの重み(立ち絵の顔は上の方)
    eye_white=1.0,         # 目の組の点数で、白目がある事の重み
    face_candidates=10,
    mirror_min=.45,        # 左右反転で反対の目を探す時の、相関の下限
    mirror_w=2.0,          # 目の組の点数で、左右の目が鏡に映したように似ている事の重み
    eye_pad_x=.22,         # 目の範囲の横の余白(目頭・目尻が切れないように。目の幅に対する割合)
    grow_dark=.42,         # 範囲の縁にかかる線を追って広げる時の「線」の明るさの上限
    mid_gap=.05,           # 両目の真ん中から、目の範囲を離しておく幅(両目の間隔に対する割合)
    grow_max_x=.25,        # 目頭・目尻の線を追って横に広げる上限(片側、余白を足した幅に対する割合)
    eye_pad_top=.45,       # 目の範囲の上の余白(まつ毛の跳ね。目の芯の高さに対する割合)
    eye_pad_bottom=.3,     # 目の範囲の下の余白(下まつ毛)
    grow_margin=.06,       # 線を追い終えた後に足す余白
    eye_w_min=.42,         # 片目の幅 / 両目の中心の間隔 がこれより小さければ広げて「確認」にする
    eye_w_set=.55,         # 広げる時の幅(両目の中心の間隔に対する割合)
)

LABELS = dict(face='顔', eyeL='目(画面左)', eyeR='目(画面右)', browL='眉(画面左)', browR='眉(画面右)', mouth='口',
              hair_front='前髪', hair_side_L='横髪(画面左)', hair_side_R='横髪(画面右)', hair_back='後ろ髪・頭頂')
GROUP = dict(face='face', eyeL='face', eyeR='face', browL='face', browR='face', mouth='face',
             hair_front='hair', hair_side_L='hair', hair_side_R='hair', hair_back='hair')


def ref_path(cdir):
    p = os.path.join(cdir, 'source', '立ち絵.png')
    sp = os.path.join(cdir, 'spec.json')
    spec = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
    if spec.get('five_images'):
        # 組み立てと同じ立ち絵を使う(組み立ては R00 から抜き直して書き換えることがある。
        # 古い立ち絵でひな形を作ると、組み立てのたびに「R00 が違う」で採用が外れる)
        import ld
        ld.refresh_ref(cdir, spec, not spec.get('green_in_character', False))
    if os.path.exists(p): return p
    fs = L.raw_files(os.path.join(cdir, 'gemini'), 'R00')
    if not fs: raise FileNotFoundError('立ち絵(source/立ち絵.png か gemini/R00)がありません')
    k = L.key(fs[-1], *__import__('PIL.Image', fromlist=['Image']).open(fs[-1]).size)
    os.makedirs(os.path.join(cdir, 'source'), exist_ok=True)
    L.save_rgba(k, p)
    return p


def sha1(path):
    return hashlib.sha1(open(path, 'rb').read()).hexdigest()[:16]


def _box(m):
    ys, xs = np.nonzero(m)
    if not len(xs): return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def _iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1]); x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    i = max(0, x1 - x0) * max(0, y1 - y0)
    return i / max(1, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def _pad(b, f, W, H, minpx=4):
    x0, y0, x1, y1 = b; px = max(minpx, f * (x1 - x0)); py = max(minpx, f * (y1 - y0))
    return [int(max(0, x0 - px)), int(max(0, y0 - py)), int(min(W, x1 + px)), int(min(H, y1 + py))]


def _grow_x(b, dark, W, band, maxx, step=2):
    """目頭・目尻: 範囲の左右の縁に線(dark)がかかっている間、横へ広げる。線を見るのは目の高さの帯(band=(y0,y1))だけ
    (上は前髪の線が必ずかかるので追わない)。戻り値: (箱, 上限まで広げても縁にかかっている側)"""
    x0, y0, x1, y1 = [int(v) for v in b]; w = x1 - x0; by0, by1 = [int(v) for v in band]
    lo, hi = max(0, x0 - maxx * w), min(W, x1 + maxx * w)
    hit = lambda x: int(dark[by0:by1, x].sum()) > 1
    while x0 - step >= lo and hit(x0): x0 -= step
    while x1 + step <= hi and hit(x1 - 1): x1 += step
    still = [k for k, x in (('左', x0), ('右', x1 - 1)) if hit(x)]
    return [x0, y0, x1, y1], still


def _skin(ref):
    rgb = ref.rgb; a = ref.rgba[..., 3]
    return (a > .9) & (rgb[..., 0] > .8) & (rgb[..., 1] > .65) & (rgb[..., 2] > .55) & (rgb[..., 0] - rgb[..., 2] < .35)


def _eye_pair(ref, skin, lum):
    """肌の塊 1つについて、その中の目の組を探す。戻り値: (点数, 候補の一覧, 左, 右, 顔の箱) か None"""
    H, W = skin.shape; a = ref.rgba[..., 3]
    ys, xs = np.nonzero(skin)
    if len(xs) < 200: return None
    fbox = (int(np.percentile(xs, 1)), int(ys.min()), int(np.percentile(xs, 99)), int(ys.max()))
    fx0, fy0, fx1, fy1 = fbox; fw = max(1, fx1 - fx0); fh = max(1, fy1 - fy0); cx = (fx0 + fx1) / 2
    hull = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)), 1)
    inner = cv2.erode(hull, np.ones((5, 5), np.uint8)).astype(bool)
    border = hull.astype(bool) & ~cv2.erode(hull, np.ones((9, 9), np.uint8)).astype(bool)
    holes = inner & ~cv2.dilate(skin.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & (a > .5)
    holes = cv2.morphologyEx(holes.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    # 前髪の束が目の穴とつながる絵のために、肌の中の「とても暗い所」(まつ毛・瞳)の塊も候補にする
    dark = (inner & (lum < DETECT['eye_dark'] * .75) & (a > .5)).astype(np.uint8)
    dark = cv2.dilate(dark, np.ones((7, 7), np.uint8)) & hull
    area_min = DETECT['eye_min_area'] * fw * fh
    cands = []
    dk = cv2.dilate((lum < DETECT['eye_dark']).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    def comps(m_all):
        n, lab, st, cen = cv2.connectedComponentsWithStats(m_all.astype(np.uint8))
        for i in range(1, n):
            if st[i, 4] < area_min: continue
            yield lab == i, st[i], cen[i]
    hsv = cv2.cvtColor((np.clip(ref.rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV)
    white = (lum > .82) & (hsv[..., 1] < 40) & (a > .5)        # 白目(明るく色の薄い所)
    allow_split = True
    def pieces(m_all, depth=0):
        for m, s, c in comps(m_all):
            w, h = s[2], s[3]
            if .1 * fw <= w <= .45 * fw and h <= .42 * fw: yield m, s, c
            elif depth == 0 and w > .08 * fw and allow_split:      # 前髪の束などとつながった穴は、その中の暗い所(まつ毛・瞳)だけにして見直す
                yield from pieces(m & dk, 1)
    for src, m_all in (('穴', holes), ('暗い所', dark)):
        allow_split = src == '穴'
        for m, s, c in pieces(m_all):
            st_i = s; w, h = s[2], s[3]; cen_i = c
            cands.append(dict(src=src, area=int(st_i[4]), cx=float(cen_i[0]), cy=float(cen_i[1]),
                              box=[int(st_i[0]), int(st_i[1]), int(st_i[0] + w), int(st_i[1] + h)],
                              dark=float((lum[m] < DETECT['eye_dark']).mean()),
                              white=float(white[int(st_i[1]):int(st_i[1] + h), int(st_i[0]):int(st_i[0] + w)].mean()),
                              edge=float((m & border).sum()) / max(1, st_i[4])))
    darkmap = ((1 - lum) * (a > .5)).astype(np.float32)
    def stats(b):
        x0, y0, x1, y1 = b
        return dict(dark=float((lum[y0:y1, x0:x1] < DETECT['eye_dark']).mean()), white=float(white[y0:y1, x0:x1].mean()))
    def mirror(p):
        """p の目を左右反転して、顔の中心の反対側で探す。戻り値: (相関, 箱)"""
        x0, y0, x1, y1 = p['box']; w, h = x1 - x0, y1 - y0
        if w < 6 or h < 6: return None
        T = cv2.flip(darkmap[y0:y1, x0:x1], 1)
        mx0 = 2 * cx - x1; sx, sy = .3 * fw, .5 * h
        rx0, ry0 = int(max(0, mx0 - sx)), int(max(0, y0 - sy)); rx1, ry1 = int(min(W, mx0 + w + sx)), int(min(H, y1 + sy))
        best_ = None
        for sc in (.85, .92, 1.0, 1.08, 1.16):
            t = cv2.resize(T, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
            S = darkmap[ry0:ry1, rx0:rx1]
            if t.shape[0] >= S.shape[0] or t.shape[1] >= S.shape[1] or t.std() < 1e-4: continue
            r = cv2.matchTemplate(S, t, cv2.TM_CCOEFF_NORMED); _, v, _, ml = cv2.minMaxLoc(r)
            if best_ is None or v > best_[0]: best_ = (float(v), [rx0 + ml[0], ry0 + ml[1], rx0 + ml[0] + t.shape[1], ry0 + ml[1] + t.shape[0]])
        return best_
    pairs = []
    for p in cands:
        for q in cands:
            if p['cx'] < cx < q['cx']: pairs.append((p, q))
    # 片目しか候補にならない絵(前髪や線で穴がつながる)のために、左右反転で反対の目を探した組も足す
    for p in sorted(cands, key=lambda c: -(c['dark'] + c['white']))[:4]:
        mr = mirror(p)
        if mr is None or mr[0] < DETECT['mirror_min']: continue
        b = mr[1]; q = dict(src='反転', box=b, cx=(b[0] + b[2]) / 2, cy=(b[1] + b[3]) / 2, area=p['area'], edge=0., **stats(b))
        pairs.append((p, q) if p['cx'] < q['cx'] else (q, p))
    best = None
    for p, q in pairs:
        if not (p['cx'] < cx < q['cx']): continue
        if p['dark'] < DETECT['eye_dark_share'] or q['dark'] < DETECT['eye_dark_share']: continue
        if not (fy0 + .15 * fh < p['cy'] < fy0 + .8 * fh and fy0 + .15 * fh < q['cy'] < fy0 + .8 * fh): continue
        dy = abs(p['cy'] - q['cy']) / fw
        if dy > DETECT['pair_dy']: continue
        ra = min(p['area'], q['area']) / max(p['area'], q['area'])
        sym = 1 - abs((cx - p['cx']) - (q['cx'] - cx)) / fw
        gap = (q['cx'] - p['cx']) / fw            # 目の間は顔の幅の 0.3〜0.65 くらい
        mr = mirror(p); mc = 0.
        if mr is not None and _iou(mr[1], q['box']) > .2: mc = mr[0]
        score = (ra + sym - 2 * dy + .5 * (p['dark'] + q['dark']) + DETECT['eye_white'] * min(.15, p['white'] + q['white']) / .15
                 - (p['edge'] + q['edge']) - 2 * max(0, .3 - gap) - 2 * max(0, gap - .7) + DETECT['mirror_w'] * mc)
        if best is None or score > best[0]: best = (score, p, q)
    if best is None: return None
    return best[0], cands, best[1], best[2], fbox


def detect(ref, body_top=None, log=None):
    """戻り値: [{id, label, group, box, conf, note}] (box は R00 の座標 [x0,y0,x1,y1])"""
    log = {} if log is None else log
    H, W = ref.H, ref.W; a = ref.rgba[..., 3]; rgb = ref.rgb
    lum = rgb @ np.array([.299, .587, .114], np.float32)
    # ---- 顔: 肌色の大きな塊のうち、中に「目の組」が見つかる塊(肌色の服・面・帽子を顔と取り違えない)
    sk = _skin(ref); sk[int(body_top or H * .6):] = False
    n, lab, st, _ = cv2.connectedComponentsWithStats(sk.astype(np.uint8))
    order = 1 + np.argsort(-st[1:, 4])
    fig = L.bbox(a, .5) or (0, 0, W, H)
    tried = []; face_pick = None
    for j in order[:DETECT["face_candidates"]]:
        if st[j, 4] < .001 * H * W: continue
        m = lab == j
        r = _eye_pair(ref, m, lum)
        warm = float((rgb[m][:, 0] > rgb[m][:, 2] + .05).mean())        # 顔の肌は暖色。白い帽子・面・リボンは暖色が少ない
        rel = (st[j, 1] + st[j, 3] / 2 - fig[1]) / max(1, fig[3] - fig[1])
        tot = None if r is None else float(r[0]) + DETECT['face_warm'] * warm + DETECT['face_area'] * st[j, 4] / st[order[0], 4] - DETECT['face_high'] * rel
        tried.append(dict(塊=int(j), 面積=int(st[j, 4]), 暖色=round(warm, 2), 目の組の点数=None if r is None else round(float(r[0]), 2), 合計=None if tot is None else round(tot, 2)))
        if r is not None and (face_pick is None or tot > face_pick[2]): face_pick = (m, r, tot)
    log['顔の候補'] = tried
    eyes = None; cands = []
    if face_pick is not None:
        skin, (score, cands, p, q, fbox), _ = face_pick; eyes = (p, q)
    else:
        fbox, skin = ldformat.face_box_from_skin(ref, body_top or H * .45)
    fx0, fy0, fx1, fy1 = fbox; fw = fx1 - fx0; fh = fy1 - fy0; cx = (fx0 + fx1) / 2
    out = [dict(id='face', box=_pad(list(fbox), .04, W, H), conf=1.0 if eyes else .3, note='目の組がある肌の塊' if eyes else '肌の一番大きな塊(目が見つからない)')]
    dark = (lum < DETECT['grow_dark']) & (a > .5)
    core = {}       # 余白を足す前の目の芯(眉の位置はこちらから測る。余白込みの高さで測ると前髪や帽子まで上がる)
    if eyes:
        dist = abs((p['box'][0] + p['box'][2]) / 2 - (q['box'][0] + q['box'][2]) / 2)
        for sd, c in (('L', p), ('R', q)):
            b = list(c['box']); check = []
            ew_ = b[2] - b[0]
            if ew_ < DETECT['eye_w_min'] * dist:     # 片目だけ細く取れている(まつ毛や髪で途切れた)
                ex_ = (b[0] + b[2]) / 2; half = DETECT['eye_w_set'] * dist / 2
                b = [int(ex_ - half), b[1], int(ex_ + half), b[3]]
                check.append(f'目の幅が両目の間隔に比べて狭かったので広げました({ew_}px→{b[2] - b[0]}px)')
            ew_, eh_ = b[2] - b[0], b[3] - b[1]; ecy = (b[1] + b[3]) / 2; core[sd] = list(b)
            b = [b[0] - DETECT['eye_pad_x'] * ew_, b[1] - DETECT['eye_pad_top'] * eh_, b[2] + DETECT['eye_pad_x'] * ew_, b[3] + DETECT['eye_pad_bottom'] * eh_]
            b, still = _grow_x(b, dark, W, (ecy - .45 * eh_, ecy + .45 * eh_), DETECT['grow_max_x'])
            mid = ((p['box'][0] + p['box'][2]) / 2 + (q['box'][0] + q['box'][2]) / 2) / 2      # 両目の真ん中を越えない(目頭側で前髪の線を追いすぎない)
            gap = DETECT['mid_gap'] * dist
            if sd == 'L' and b[2] > mid - gap: b[2] = int(mid - gap); still = [x for x in still if x != '右']
            if sd == 'R' and b[0] < mid + gap: b[0] = int(mid + gap); still = [x for x in still if x != '左']
            if still: check.append('目頭か目尻の線が範囲の' + '・'.join(still) + 'の縁で切れています')
            b = _pad(b, DETECT['grow_margin'], W, H)
            out.append(dict(id='eye' + sd, box=b, conf=round(min(1., float(score) / 3.5), 2), check=check, note='肌の中の' + c['src'] + '(左右の組)'))
    else:
        # 見つからない絵(目が肌と同じ明るさなど)では、顔の割合から置く(信頼度 0)
        ey = fy0 + .48 * fh; ew = .28 * fw
        for sd, ex in (('L', cx - .22 * fw), ('R', cx + .22 * fw)):
            core[sd] = [int(ex - ew / 2), int(ey - .3 * ew), int(ex + ew / 2), int(ey + .3 * ew)]
            out.append(dict(id='eye' + sd, box=[int(ex - ew / 2), int(ey - .5 * ew), int(ex + ew / 2), int(ey + .5 * ew)], conf=0.0, note='見つからず、顔の割合から置いた。直してください'))
    eb = {r['id']: r['box'] for r in out if r['id'] in ('eyeL', 'eyeR')}
    # ---- 眉: 各目の上で、細く横長の暗い所。無ければ目の上に置く(前髪で隠れた眉)
    used = {id(c) for c in eyes} if eyes else set()
    for sd in ('L', 'R'):
        b = core[sd]; ew = b[2] - b[0]; eh = b[3] - b[1]
        zone = (b[0] - .2 * ew, b[1] - DETECT['brow_up'] * eh, b[2] + .2 * ew, b[1] + .15 * eh)
        pick = None
        for c in cands:
            if id(c) in used or any(_iou(c['box'], u['box']) > .3 for u in (eyes or ())): continue
            cw_ = c['box'][2] - c['box'][0]
            crosses = c['box'][0] < cx < c['box'][2]          # 顔の真ん中をまたぐ横長の穴は眉ではない(前髪のすき間など)
            if zone[0] <= c['cx'] <= zone[2] and zone[1] <= c['cy'] <= zone[3] and cw_ > 1.5 * (c['box'][3] - c['box'][1]) and not crosses and cw_ < 1.6 * ew:
                if pick is None or c['area'] > pick['area']: pick = c
        if pick:
            bb = _pad(pick['box'], DETECT['pad'], W, H)
            bb = [min(bb[0], int(b[0] + .05 * ew)), bb[1], max(bb[2], int(b[2] - .05 * ew)), bb[3]]     # 眉は目とほぼ同じ幅はある
            bb = _pad(bb, DETECT['grow_margin'], W, H)
            if sd == 'L': bb[2] = min(bb[2], int(cx - 2))
            else: bb[0] = max(bb[0], int(cx + 2))
            out.append(dict(id='brow' + sd, box=bb, conf=.7, note='目の上の横長の穴', check=[])); used.add(id(pick))
        else:
            out.append(dict(id='brow' + sd, box=_pad([b[0] - .1 * ew, b[1] - 1.0 * eh, b[2] + .1 * ew, b[1] - .05 * eh], 0, W, H), conf=0.2, note='見えないので目の上に置いた(前髪の下)',
                            check=['眉が見えないので目の上に仮に置きました。位置を確かめてください']))
    # ---- 口: 目より下、顔の中央の穴。無ければ口の線を探す
    ey_ = max(eb['eyeL'][3], eb['eyeR'][3]); mw = .3 * fw
    pick = None
    for c in sorted(cands, key=lambda c: c['src'] != '穴'):
        if id(c) in used or any(_iou(c['box'], u['box']) > .3 for u in (eyes or ())): continue
        if c['cy'] > ey_ and abs(c['cx'] - cx) < .15 * fw and c['box'][2] - c['box'][0] < .5 * fw:
            if pick is None or c['cy'] > pick['cy']: pick = c
    if pick:
        b = pick['box']; mcx = (b[0] + b[2]) / 2; mcy = (b[1] + b[3]) / 2
        out.append(dict(id='mouth', box=[int(mcx - mw / 2), int(mcy - .3 * mw), int(mcx + mw / 2), int(mcy + .3 * mw)], conf=.7, note='目より下の顔の中央の穴'))
    else:
        try:
            ml = L.find_mouth_line(ref, fbox, None)
        except Exception:
            ml = dict(found=False)
        mcx = (ml['x0'] + ml['x1']) / 2 if ml.get('found') else 0; mcy = (ml['yl'] + ml['yr']) / 2 if ml.get('found') else 0
        if ml.get('found') and mcy > ey_ and abs(mcx - cx) < .15 * fw:
            out.append(dict(id='mouth', box=[int(mcx - mw / 2), int(mcy - .3 * mw), int(mcx + mw / 2), int(mcy + .3 * mw)], conf=.5, note='口の線'))
        else:
            mcy = ey_ + .55 * (fy1 - ey_)
            out.append(dict(id='mouth', box=[int(cx - mw / 2), int(mcy - .3 * mw), int(cx + mw / 2), int(mcy + .3 * mw)], conf=0.0, note='見つからず、顔の割合から置いた'))
    # ---- 髪: 顔の上の帯の、肌でない色(一番多い色)に近い塊
    band = np.zeros((H, W), bool)
    band[max(0, int(fy0 - DETECT['hair_band'] * fh)):int(fy0 + .1 * fh), int(fx0):int(fx1)] = True
    band &= (a > .9) & ~skin
    if band.sum() > 50:
        cols = rgb[band]
        hc = np.median(cols, 0)
        d = np.abs(rgb - hc).max(2)
        hair = (d < DETECT['hair_tol']) & (a > .5) & ~skin
        hair = cv2.morphologyEx(hair.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        nh, labh, sth, _ = cv2.connectedComponentsWithStats(hair)
        seeds = np.unique(labh[band & (hair > 0)]); seeds = seeds[seeds > 0]
        hm = np.isin(labh, seeds)
        log['髪の色'] = [round(float(v), 3) for v in hc]
        ey = (eb['eyeL'][1] + eb['eyeR'][1]) / 2
        z = np.zeros_like(hm)
        front = hm.copy(); front[int(ey):] = False; front[:, :int(fx0)] = False; front[:, int(fx1):] = False
        top = hm.copy(); top[int(fy0 + .1 * fh):] = False
        b = _box(front)
        if b: out.append(dict(id='hair_front', box=_pad(b, .04, W, H), conf=.6, note='顔の幅の中で、目より上の髪'))
        for sd, sl in (('L', slice(0, int(fx0 + .12 * fw))), ('R', slice(int(fx1 - .12 * fw), W))):
            s_ = z.copy(); s_[int(ey):int(min(H, fy1 + 1.6 * fh)), sl] = hm[int(ey):int(min(H, fy1 + 1.6 * fh)), sl]
            # 顔から離れた所(後ろ髪の広がり)は入れない: 顔の幅の 0.45 倍まで
            if sd == 'L': s_[:, :int(max(0, fx0 - .45 * fw))] = False
            else: s_[:, int(min(W, fx1 + .45 * fw)):] = False
            b = _box(s_)
            if b: out.append(dict(id='hair_side_' + sd, box=_pad(b, .04, W, H), conf=.5, note='顔の横から下へ続く髪'))
        b = _box(hm)
        if b: out.append(dict(id='hair_back', box=_pad(b, .02, W, H), conf=.4, note='髪の色の塊の全体(頭頂・後ろ髪)。前髪・横髪と重なる'))
    for r in out:
        r['label'] = LABELS.get(r['id'], r['id']); r['group'] = GROUP.get(r['id'], 'other')
    return out


def load(cdir):
    p = os.path.join(cdir, 'regions.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def current(cdir):
    """今の立ち絵に合った範囲。無いか、立ち絵が変わっていれば推定し直す(手で直した範囲は、同じ立ち絵の間だけ残る)"""
    data = load(cdir)
    if data is None or data.get('ref', {}).get('sha1') != sha1(ref_path(cdir)): data = update(cdir)
    return data


def save(cdir, data):
    json.dump(data, open(os.path.join(cdir, 'regions.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def update(cdir, log=None):
    """推定して regions.json に書く。手で直した範囲("edited": true)と、手で足した範囲は残す。"""
    rp = ref_path(cdir); ref = L.Ref(rp)
    found = detect(ref, None, log)
    old = load(cdir) or {}
    same_ref = old.get('ref', {}).get('sha1') == sha1(rp)
    keep = {r['id']: r for r in old.get('regions', []) if same_ref and (r.get('edited') or r.get('manual'))}
    regs = [keep.pop(r['id'], r) for r in found] + list(keep.values())
    data = dict(ref=dict(file=os.path.relpath(rp, cdir), sha1=sha1(rp), W=ref.W, H=ref.H), regions=regs,
                note='box は 立ち絵(R00) の座標 [x0,y0,x1,y1]。edited は手で直した印。前回の組み立て結果は使っていない。')
    if not same_ref and old: data['前の立ち絵から変わった'] = True
    save(cdir, data)
    return data


def overlay(ref, regions, path):
    img = (np.dstack([ref.rgb, np.ones(ref.rgb.shape[:2])]) * 255).astype(np.uint8)
    bg = np.full_like(img, 255); a = ref.rgba[..., 3:4]
    img = (img * a + bg * (1 - a)).astype(np.uint8)[..., :3].copy()
    col = dict(face=(220, 80, 30), hair=(30, 90, 220), c2=(160, 30, 160), other=(30, 150, 30))
    for r in regions:
        x0, y0, x1, y1 = r['box']; c = col.get(r.get('group'), (0, 0, 0))
        cv2.rectangle(img, (x0, y0), (x1, y1), c[::-1] if False else c, 2)
        cv2.putText(img, r['id'], (x0 + 2, max(10, y0 - 3)), cv2.FONT_HERSHEY_SIMPLEX, .4, c, 1, cv2.LINE_AA)
    cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))


if __name__ == '__main__':
    cdir = sys.argv[1]; log = {}
    d = update(cdir, log)
    overlay(L.Ref(os.path.join(cdir, d['ref']['file'])), d['regions'], os.path.join(cdir, 'regions_確認.png'))
    for r in d['regions']: print(r['id'], r['box'], r.get('conf'), r.get('note'))
    print(json.dumps(log, ensure_ascii=False))
