# -*- coding: utf-8 -*-
"""LD: 立ち絵1枚 + Gemini のパーツ画像 → Unity 用の一式(パーツ・配置・目と口のデータ・動きの設定)と確認レポート。

使い方:
  python ld.py init   <キャラのフォルダ> <立ち絵.png>   … フォルダを作り、依頼文と 立ち絵_緑背景.png を出す(spec.json を書き換えてから再度 init で依頼文を作り直せる)
  python ld.py status <キャラのフォルダ>                 … 届いた画像 / 足りない画像
  python ld.py build  <キャラのフォルダ>                 … 全部作る → out/unity/ と out/report.md
  python ld.py install <キャラのフォルダ> <Unityプロジェクト>  … Assets/LD/<名前>/ にコピー
フォルダ: <キャラ>/spec.json, source/立ち絵.png, gemini/(R01〜, A1〜 で始まる名前の画像), 依頼/, out/
"""
import os, sys, json, shutil, time
import numpy as np, cv2
from PIL import Image
import ldlib as L
import ld_requests
import ldformat

DEFAULT_SPEC = {
    "name": "Chara", "display": "キャラ", "green_in_character": False, "face_sheet": True, "side_hair": True, "human_ears": True, "mouth_scale": 1.0,
    "accessories": [
        {"id": "A1", "part": "ear", "label": "動物の耳", "pair": True, "kind": "kemomimi",
         "desc": "頭の上に生えている動物の耳。毛・内側の色の部分・ふちの毛並みを全部含める。根元は髪の中へ続く形で描き足す。"}
    ]
}

# 描画順(Unity の sortingOrder)
ORDER = dict(hair_back=5, acc_back=6, collar_back=7, skirt_inside=8, neck=9, body=10, sway_skirt=11, sway_tie=11, sway=11, body_front=12, face_base=12, eye_white=13, eye_iris=14, eye_lower=15, eye_crease=15, eye_lash=16,
             brow=17, mouth=14, acc_under_side=17, hair_side=18, acc_mid=19, hair_front_base=21, hair_front_chunk=22, acc_top=30)

def P(d, *a): return os.path.join(d, *a)

# ================================================================ init / status
def cmd_init(cdir, src=None):
    os.makedirs(P(cdir, 'source'), exist_ok=True); os.makedirs(P(cdir, 'gemini'), exist_ok=True)
    sp = P(cdir, 'spec.json')
    if not os.path.exists(sp):
        spec = dict(DEFAULT_SPEC); spec['name'] = os.path.basename(os.path.abspath(cdir)); spec['display'] = spec['name']
        json.dump(spec, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    spec = json.load(open(sp, encoding='utf-8'))
    if src: shutil.copy(src, P(cdir, 'source', '立ち絵.png'))
    ref = L.load_rgba(P(cdir, 'source', '立ち絵.png'))
    g = ref[..., :3] * ref[..., 3:] + np.array([0, 1, 0]) * (1 - ref[..., 3:])
    os.makedirs(P(cdir, '依頼'), exist_ok=True)
    Image.fromarray((g * 255).astype(np.uint8)).save(P(cdir, '依頼', '立ち絵_緑背景.png'))
    R = ld_requests.write(spec, P(cdir, '依頼'))
    print(f'依頼 {len(R)} 枚: {P(cdir, "依頼")}  (spec.json を直したら、もう一度 init で依頼文を作り直せる)')

def requests_of(spec):
    return [r[0] for r in ld_requests.build(spec)]

def cmd_status(cdir):
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8')); ok = True
    for rid in requests_of(spec):
        fs = L.raw_files(P(cdir, 'gemini'), rid)
        print(('○ ' if fs else '× ') + rid, ', '.join(os.path.basename(f) for f in fs))
        ok &= bool(fs)
    print('全部そろっています' if ok else '足りない画像があります')
    return ok

# ================================================================ build
STRONG = True   # cmd_build で spec から決める
def rawf(cdir, rid):
    """Gemini の画像。無ければ、顔シート(F01)から作った画像(gemini/_sheet/)"""
    return L.raw_files(P(cdir, 'gemini'), rid) or L.raw_files(P(cdir, 'gemini', '_sheet'), rid)

def gather(cdir, rid, W, H, **kw):
    kw.setdefault('strong_despill', STRONG)
    fs = rawf(cdir, rid)
    if not fs: return None, []
    layer = None
    for f in fs:
        k = L.key(f, W, H, **kw)
        layer = k if layer is None else L.over(layer, k)
    return layer, fs

def cmd_build(cdir):
    t0 = time.time()
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8'))
    global STRONG; STRONG = not spec.get('green_in_character', False)   # 緑の髪・服などが無ければ、緑を強めに抑える
    ref = L.Ref(P(cdir, 'source', '立ち絵.png')); H, W = ref.H, ref.W
    log0 = {}; problems0 = []
    dots = ldformat.virtualize(cdir, spec, ref, STRONG, log0, problems0) if spec.get('format') == 'v2' else None
    out = P(cdir, 'out'); os.makedirs(out, exist_ok=True)
    log = dict(log0); problems = list(problems0); parts = {}
    def need(rid, **kw):
        layer, fs = gather(cdir, rid, W, H, **kw)
        if layer is None: problems.append(f'{rid}: 画像がありません')
        return layer
    # ---- ベース・髪
    for rid, name in [('R01', 'body'), ('R02', 'neck'), ('R03', 'face_base'), ('R04', 'hair_back'), ('R05', 'hair_front')]:
        x = need(rid)
        if x is not None: parts[name] = L.align(ref, x, name, log, allow=not (spec.get('format') == 'v2' and name in ('neck', 'face_base')))   # v2 の首・顔の土台は、元絵から作ったもの。動かさない
    if 'face_base' not in parts: raise SystemExit('顔の土台(R03)が無いと進めません')
    fb = L.bbox(parts['face_base'][..., 3], .5); cx = (fb[0] + fb[2]) / 2
    if 'neck' in parts and spec.get('format') != 'v2':   # v2 の首は、元絵に合わせて作り直し済み
        parts['neck'], n_ext = L.clean_neck(parts['neck'], parts['face_base'])
        log['首の後処理'] = dict(オペねこ型の柱に作り直し=True, 柱の画素=n_ext)
    if spec.get('side_hair', True):
        x = need('R06')
        if x is not None:
            x = L.align(ref, x, 'hair_side', log); parts['hair_side_L'], parts['hair_side_R'] = L.split_lr(x, cx)
    # ---- 帽子枠
    accs = []
    for a in spec.get('accessories', []):
        x = need(a['id'])
        if x is None: continue
        x = L.align(ref, x, a['part'], log)
        if a.get('pair'):
            l, r = L.split_lr(x, cx); parts[a['part'] + '_L'] = l; parts[a['part'] + '_R'] = r; accs.append((a, [a['part'] + '_L', a['part'] + '_R']))
        else:
            parts[a['part']] = x; accs.append((a, [a['part']]))
    # ---- 襟の V の内側の胸の肌は、体に入れる(重ね順: 体 → 首 → 襟の裏)
    if spec.get('format') == 'v2' and 'body' in parts and 'neck' in parts:
        na_ = parts['neck'][..., 3] > .5; bt_ = L.bbox(parts['body'][..., 3], .5)[1]
        r_ = na_[max(0, bt_ - 3)]; xs_ = np.nonzero(r_)[0]
        if len(xs_):
            parts['body'], ncp = ldformat.fill_chest(parts['body'], ref, xs_.min() + 1, xs_.max() - 1); log['胸の肌'] = dict(画素=ncp)
    # ---- 首の後ろの襟(首の穴の奥を埋める)
    if 'body' in parts and spec.get('collar_back', True):
        cb = ldformat.collar_back(parts['body'], (fb[0] + fb[2]) / 2, ref, fb)
        if cb is not None: parts['collar_back'] = cb
    # ---- 揺れもの(ネクタイ・スカートなど。体の子で、根元を固定して先を曲げる)
    sways = []
    for s_ in spec.get('sway', []):
        x = need(s_['id'])
        if x is None: continue
        n_ = 'sway_' + s_['part']; parts[n_] = L.align(ref, x, n_, log); sways.append((s_, n_))
    if 'sway_skirt' in parts and 'body' in parts:
        sk = parts['sway_skirt']; skb = L.bbox(sk[..., 3], .5)
        if spec.get('skirt_inside', False):          # 古いやり方(スカートの裏の黒い影)。ふつうは使わない
            parts['skirt_inside'], parts['body'] = ldformat.skirt_shadow(sk, parts['body'])
        # スカートより手前の体(手・袖・上着の裾): スカートの上端より下で、画面の下の端につながっていない所
        ba = parts['body'][..., 3] > .3; low = ba.copy(); low[:skb[1]] = False
        n_c, lab, st, _ = cv2.connectedComponentsWithStats(low.astype(np.uint8))
        fm = np.zeros_like(ba)
        for i in range(1, n_c):
            if st[i, 1] + st[i, 3] < H - 2: fm |= lab == i
        # 揺れものの根元で、元の絵では手前に別の物がある所(ブローチ・襟など) → 体のその画素を手前に出す
        for s_, n_ in sways:
            it = parts[n_]; ib = L.bbox(it[..., 3], .5)
            if ib is None: continue
            top = np.zeros((H, W), bool); top[ib[1]:ib[1] + int(.35 * (ib[3] - ib[1]))] = True
            dis = top & (it[..., 3] > .5) & ref.opaque & (np.abs(it[..., :3] - ref.rgb).max(2) > .2)
            dis = cv2.dilate(dis.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ba
            fm |= dis
        if fm.any():
            bf = parts['body'].copy(); bf[..., 3] *= fm; parts['body_front'] = bf
            parts['body'] = parts['body'].copy(); parts['body'][..., 3] *= ~fm      # 体の側からは消す(二重にすると、体が揺れた時に縁がずれて見える)
            log['体の手前'] = dict(画素=int(fm.sum()))
        parts['body'], lg = ldformat.extend_legs(sk, parts['body']); log['脚'] = lg
        if spec.get('skirt_cast_shadow', True): parts['sway_skirt'] = ldformat.skirt_cast_shadow(parts['sway_skirt'], parts['body'], ref)   # 脚に影が描かれていない時だけ使う     # 脚は、手前の物を分けてから延ばす(上着の裾とつながらないように)
    # ---- 顔シート(F01): 目・眉・口を1枚で頼んだ時は、ここで R07〜R10 の形にする
    eye = {}
    f01 = L.raw_files(P(cdir, 'gemini'), 'F01')
    if f01 and not L.raw_files(P(cdir, 'gemini'), 'R08') and spec.get('format') != 'v2':   # v2 は、先に ldformat で置いてある
        ok, slog, sp = L.face_sheet(f01[-1], ref, fb, P(cdir, 'gemini', '_sheet'), STRONG)
        log['顔シート'] = slog; problems += sp
    iris = need('R07', strong_despill=True)
    lash_all = need('R08', strong_despill=True)
    brow_all = need('R09', strong_despill=True)
    if iris is not None and lash_all is not None:
        iris = L.align(ref, iris, 'iris', log)
        lash_all = L.align(ref, lash_all, 'lash', log, allow=False)   # まつ毛の外形は下まつ毛が混ざるので、補正はしない(拡大だけ)
        lc = L.line_color_of(lash_all)
        thin8 = np.maximum.reduce([L.thin_line_alpha(f, W, H, lc) for f in rawf(cdir, 'R08')])
        thin9 = np.maximum.reduce([L.thin_line_alpha(f, W, H, lc) for f in rawf(cdir, 'R09')]) if brow_all is not None else None
        for side, (ir, la) in zip('LR', zip(L.split_lr(iris, cx), L.split_lr(lash_all, cx))):
            X = np.arange(W)[None, :]; sm = (X < cx) if side == 'L' else (X >= cx)
            up, lo = L.split_lashes(la, thin8 * sm)
            cur = L.eye_curves(up, ir, lo)
            if spec.get('white_from_ref', True): cur = L.white_from_ref(cur, ref, up, ir)   # 白目の広さは、元の絵に合わせる
            parts['eye_iris_' + side] = ir; parts['eye_lash_' + side] = up
            if lo is not None and lo[..., 3].max() > .2: parts['eye_lower_' + side] = lo
            parts['eye_white_' + side] = L.make_white(up, cur, H, W, ref if spec.get('white_from_ref', True) else None, ir)
            eye[side] = cur
        if brow_all is not None:
            for side, b in zip('LR', L.split_lr(brow_all, cx)):
                X = np.arange(W)[None, :]; sm = (X < cx) if side == 'L' else (X >= cx)
                br, cr = L.split_brow_crease(b, thin9 * sm, lc)
                if br is not None: parts['brow_' + side] = br
                if cr is not None and spec.get('crease', True): parts['eye_crease_' + side] = cr
    # ---- 口
    mouth = {}
    eye_bottom = max((float(np.nanmax(e['lo'][e['xa']:e['xb'] + 1])) for e in eye.values()), default=None)
    fwm = fb[2] - fb[0]; fbm = (int(fb[0] + .3 * fwm), fb[1], int(fb[2] - .3 * fwm), fb[3])   # 口は顔のまん中だけで探す(マイクや髪の線を拾わない)
    ml = L.find_mouth_line(ref, fbm, None if eye_bottom is None else eye_bottom + 0.06 * (fb[3] - fb[1]))
    if not ml['found']: problems.append('元絵の口の線が見つからず、顔の比率から口の位置を推定しました(確認してください)')
    r = (fb[2] - fb[0]) / L.OPENEKO_FACE_W * spec.get('mouth_scale', 1.0)
    mouth['mouth_closed'] = L.curve_mouth(ml, H, W)
    mouth['mouth_smile'] = L.curve_mouth(ml, H, W, corner=3 * r)
    mouth['mouth_flat'] = L.curve_mouth(ml, H, W, corner=-4 * r)
    mouth['mouth_frown'] = L.curve_mouth(ml, H, W, corner=-9 * r, sag_add=-2 * r)
    fs = rawf(cdir, 'R10')
    if fs:
        sheet = L.key(fs[0], *Image.open(fs[0]).size, start=8, width=110, solid_th=0.97, strong_despill=True)
        shapes = L.split_mouth_sheet(sheet)
        if len(shapes) != 5: problems.append(f'R10: 口が {len(shapes)} 個に分かれました(5個のはず)。頼み直してください')
        mcx = (ml['x0'] + ml['x1']) / 2; top0 = min(ml['yl'], ml['yr']) - 5 * r
        for name, shp in zip(L.MOUTH_ORDER, shapes):
            tw, th = L.OPENEKO_MOUTH[name]; small, s = L.place_mouth(shp, (tw * r, th * r), mcx, top0)
            if spec.get('mouth_stretch', spec.get('format') == 'v2'):   # 縦横の比も、オペねこの口にそろえる(Gemini の「あ」が縦長になりがちなため)
                small = cv2.resize(shp, (max(2, int(round(tw * r))), max(2, int(round(th * r)))), interpolation=cv2.INTER_AREA).clip(0, 1)
            o = np.zeros((H, W, 4), np.float32); h, w = small.shape[:2]
            x0 = int(round(mcx - w / 2)); y0 = int(round(top0 - (2 * r if name == 'mouth_o' else 0)))
            o[y0:y0 + h, x0:x0 + w] = small; mouth[name] = o
        if 'mouth_i' in mouth:
            i = mouth['mouth_i']; b = L.bbox(i[..., 3], .1)
            M = np.float32([[1, 0, 0], [0, 1.7, b[1] - 1.7 * b[1]]]); mouth['mouth_e'] = cv2.warpAffine(i, M, (W, H), flags=cv2.INTER_LINEAR).clip(0, 1)
    else:
        problems.append('R10: 口の画像がありません')
    # ---- 顔の土台を、額の上(髪の下)まで肌色で広げる(前髪のすき間に、何も無い所が出ないように)
    if spec.get('format') == 'v2' and 'face_base' in parts:
        fbm = parts['face_base'][..., 3] > .5
        hairs = [parts[n][..., 3] for n in ('hair_back', 'hair_front') if n in parts]
        if hairs and fbm.any():
            hm = np.maximum.reduce(hairs) > .5
            hm = cv2.erode(hm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            ys_, xs_ = np.nonzero(fbm); fy0 = ys_.min(); fx0, fx1 = xs_.min(), xs_.max()
            hy = np.nonzero(hm[:, fx0:fx1 + 1].any(1))[0]
            if len(hy):
                pts = np.stack([xs_, ys_], 1)
                top = int(hy.min()); w_ = fx1 - fx0
                pts = np.concatenate([pts, [[fx0 + .08 * w_, top], [fx1 - .08 * w_, top]]]).astype(np.int32)
                hull = np.zeros(fbm.shape, np.uint8); cv2.fillConvexPoly(hull, cv2.convexHull(pts), 1)
                add = hull.astype(bool) & hm & ~fbm
                add[int(fy0 + .3 * (ys_.max() - fy0)):] = False          # 額だけ(目より下の、ほおの輪郭は触らない)
                if add.any():
                    fb_ = parts['face_base']
                    fy1 = ys_.max(); inner = fbm & (np.arange(H)[:, None] < fy0 + .45 * (fy1 - fy0)) & (fb_[..., 3] > .95)
                    px = fb_[..., :3][inner]; lum = px @ np.array([.299, .587, .114], np.float32)
                    sk = np.median(px[lum >= np.percentile(lum, 50)], 0)          # 額の明るい肌の色
                    fb_[add, :3] = sk; fb_[add, 3] = 1.0
                    # 型の額の輪郭線(上の端の線)も、肌の色で消す(前髪のすき間から見えないように)
                    upper = hull.astype(bool) & (np.arange(H)[:, None] < fy0 + .2 * (fy1 - fy0)) & fbm
                    dk = upper & ((fb_[..., :3] @ np.array([.299, .587, .114], np.float32)) < .95 * float(sk @ np.array([.299, .587, .114])))
                    dk = cv2.dilate(dk.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & upper
                    fb_[dk, :3] = sk
                    log['額を広げた画素'] = int(add.sum())
    # ---- 前髪を分ける
    rig = dict(hair=[], ears=[], chest=None, canvas=[W, H])
    if 'hair_front' in parts:
        base, chunks, fi = L.split_front(parts['hair_front'], parts['face_base'])
        parts['hair_front_base'] = base; del parts['hair_front']
        bx0, by0, bx1, by1 = fi['front_box']
        # 前髪の土台(地肌に近い所)は、揺れの一覧に入れない(0 でも動くため)。頭と一緒に動くだけ
        for k, c in enumerate(chunks):
            n = f'hair_front_{k + 1}'; parts[n] = c['layer']
            rig['hair'].append(dict(name=n, pivot=list(c['pivot']), amb=2.6 if k in (0, len(chunks) - 1) else 2.0, grav=0.10,
                                    inertia=0.075 if k in (0, len(chunks) - 1) else 0.06, phase=round(0.4 + 1.25 * k, 2)))
        log['前髪'] = dict(切り口y=fi['cutY'], 束の数=fi['count'])
        # 横髪の中の、前髪と同じ絵の所は消す(同じ毛束が2枚あると、別々に揺れて「下にもう1枚ある」ように見える)
        fr_l = [parts['hair_front_base']] + [c['layer'] for c in chunks]
        fa_ = np.maximum.reduce([x[..., 3] for x in fr_l])
        fc_ = sum(x[..., :3] * x[..., 3:] for x in fr_l) / np.maximum(sum(x[..., 3:] for x in fr_l), 1e-6)
        dup_log = {}
        for sn in ('hair_side_L', 'hair_side_R'):
            if sn not in parts: continue
            sd = parts[sn]
            same = (sd[..., 3] > .3) & (fa_ > .5) & (np.abs(sd[..., :3] - fc_).max(2) < .15)
            same = cv2.morphologyEx(same.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool) & (fa_ > .5)
            if same.any():
                keep_ = 1 - cv2.GaussianBlur(same.astype(np.float32), (0, 0), .8) * (fa_ > .3)
                sd = sd.copy(); sd[..., 3] *= keep_
                # 残った細い切れ端(輪郭線だけの所)も消す: 前髪の下で、太さ 3px に満たない所
                zone = cv2.dilate((fa_ > .05).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
                thick = cv2.morphologyEx((sd[..., 3] > .3).astype(np.uint8), cv2.MORPH_OPEN, np.ones((4, 4), np.uint8)).astype(bool)
                thick = cv2.dilate(thick.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                sd[..., 3] *= np.where(zone & ~thick, 0, 1)
                n_, lab_, st_, _ = cv2.connectedComponentsWithStats((sd[..., 3] > .3).astype(np.uint8))
                if n_ > 2:                                    # いちばん大きいかたまりだけ残す(小さなかけら)
                    big = 1 + int(np.argmax(st_[1:, 4])); keepc = cv2.dilate((lab_ == big).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                    sd[..., 3] *= keepc
                parts[sn] = sd; dup_log[sn] = int(same.sum())
        if dup_log: log['横髪から消した前髪と同じ所'] = dup_log
        if spec.get('hair_shadow', .22) > 0:     # 前髪の下に、薄い影
            parts['face_base'] = ldformat.hair_shadow(parts['face_base'], [parts['hair_front_base']] + [c['layer'] for c in chunks], spec.get('hair_shadow', .22))
        if fi['count'] == 0: problems.append('前髪: 毛束に分かれませんでした(切り口の下に肌のすき間が無い)。前髪は固まりで揺れます')
        root_y = by0 + 0.45 * (by1 - by0)
    else:
        root_y = fb[1] + 0.3 * (fb[3] - fb[1])
    rig['hair'].insert(0, dict(name='hair_back', pivot=None, amb=0.8, grav=0.30, inertia=0.025, phase=0.0))
    for side, ph in (('L', 1.3), ('R', 2.6)):
        n = 'hair_side_' + side
        if n in parts:
            a = parts[n][..., 3] > .5; ys, xs = np.nonzero(a)
            ry = max(float(root_y), float(ys.min()))           # 根元: 頭の上か、横髪の上の端(前髪と同じ所を消したあとは、髪飾りの上)
            sel = ys < ry + 12
            rig['hair'].append(dict(name=n, pivot=[float(xs[sel].mean() if sel.any() else xs.mean()), ry], amb=2.0, grav=0.45, inertia=0.05, phase=ph))
    # ---- 描画順(帽子枠は、元絵に一番近くなる場所を選ぶ)
    order = {}
    for n in parts:
        if n in ('hair_back', 'neck', 'body', 'face_base', 'hair_front_base'): order[n] = ORDER[n]
        elif n.startswith('hair_side'): order[n] = ORDER['hair_side']
        elif n.startswith('hair_front_'): order[n] = ORDER['hair_front_chunk']
        elif n.startswith('eye_'): order[n] = ORDER['eye_' + n.split('_')[1]]
        elif n.startswith('brow_'): order[n] = ORDER['brow']
        elif n in ORDER: order[n] = ORDER[n]
        elif n.startswith('sway_'): order[n] = ORDER['sway']
    def composite(extra=None, skip=()):
        o = order.copy(); o.update(extra or {})
        c = np.zeros((H, W, 4), np.float32)
        for n in sorted((n for n in o if n in parts and n not in skip), key=lambda n: o[n]): c = L.over(c, parts[n])
        if 'mouth_closed' in mouth and 'mouth' not in skip: c = L.over(c, mouth['mouth_closed']) if True else c
        return c
    for a, names in accs:
        best = None
        for slot in ('acc_top', 'acc_mid', 'acc_under_side', 'acc_back'):
            c = composite({n: ORDER[slot] for n in names})
            m = np.zeros((H, W), bool)
            for n in names: m |= parts[n][..., 3] > .3
            m = cv2.dilate(m.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
            m &= ref.opaque
            d = np.abs(c[..., :3] - ref.rgb).max(2)[m]
            score = float((d > 0.1).mean())
            if best is None or score < best[0]: best = (score, slot)
        for n in names: order[n] = ORDER[best[1]]
        log[a['label'] + 'の描画順'] = dict(場所=best[1], 元絵と違う割合=round(best[0], 3))
        if a.get('kind') == 'kemomimi': rig['ears'] = names
    # ---- 胸の目印(推定。オプション)
    if 'body' in parts and 'neck' in parts:
        bd = parts['body'][..., 3] > .5; nb = L.bbox(parts['neck'][..., 3], .5)
        yy = int(nb[3] + 0.05 * (fb[3] - fb[1])); row = np.where(bd[min(yy, H - 1)])[0]
        if len(row):
            sw = row.max() - row.min(); ccx = (row.max() + row.min()) / 2; cy = yy + 0.20 * sw   # 割合はオペねこの体で合わせた値
            rig['chest'] = dict(L=[ccx - 0.16 * sw, cy], R=[ccx + 0.16 * sw, cy], armL=[row.min() + 0.05 * sw, yy + 0.45 * sw], armR=[row.max() - 0.05 * sw, yy + 0.45 * sw], note='推定。Sceneで動かして合わせる')
            if dots:
                rig['chest']['L'] = list(dots[0]); rig['chest']['R'] = list(dots[1]); rig['chest']['note'] = '胸: C2 の目印から。腕: 推定'
                ye = int(min(H - 1, dots[0][1] + 0.6 * (dots[1][0] - dots[0][0]))); r_ = np.where(bd[ye])[0]   # 腕: 胸より下の高さの、体の左右の端(袖)
                if len(r_): rig['chest']['armL'] = [float(r_.min() + 18), float(ye)]; rig['chest']['armR'] = [float(r_.max() - 18), float(ye)]
                if 'body_front' in parts: rig['chest']['armL'] = None; rig['chest']['armR'] = None; rig['chest']['note'] = '胸: C2 の目印から。腕は揺らさない(手を別の層にしたため)'
    # 回転の中心(Unity の BodyPivot / NeckPivot / HeadPivot / Face): あごの位置から決める
    fz = L.bbox(parts['face_base'][..., 3], .5); fcx = (fz[0] + fz[2]) / 2; fh = fz[3] - fz[1]
    fa = parts['face_base'][..., 3] > .5; ys_ = np.nonzero(fa[:, int(fcx) - 3:int(fcx) + 4].any(1))[0]; chin_y = float(ys_.max())
    body_y = chin_y + 0.56 * fh
    if 'sway_skirt' in parts: body_y = float(L.bbox(parts['sway_skirt'][..., 3], .5)[1] + 0.1 * (L.bbox(parts['sway_skirt'][..., 3], .5)[3] - L.bbox(parts['sway_skirt'][..., 3], .5)[1]))
    rig['pivots'] = dict(body=[fcx, body_y], neck=[fcx, chin_y + 0.06 * fh], head=[fcx, chin_y - 0.03 * fh], face=[fcx, fz[1] + 0.5 * fh])
    rig['sway'] = []
    for s_, n_ in sways:
        b = L.bbox(parts[n_][..., 3], .5); hgt = b[3] - b[1]
        ay = b[1] + (0.12 * hgt if s_.get('part') == 'skirt' else 2)
        rig['sway'].append(dict(name=n_, anchor=[(b[0] + b[2]) / 2, ay], length=hgt, kind=s_.get('part'),
                                amp=s_.get('amp', 2.5 if s_.get('part') == 'skirt' else 4.0)))
    # ---- 確認: 全部重ねて元絵と比べる
    comp = composite()
    for n, x in parts.items():
        top = np.ones((H, W), bool)
        vis = (x[..., 3] > .9) & ref.opaque
        if vis.sum() == 0: continue
        d = np.abs(x[..., :3] - ref.rgb).max(2)[vis]
        log.setdefault(n, {})['色の一致(差0.1以内)'] = round(float((d <= .1).mean()), 3)
    hole = ref.opaque & (comp[..., 3] < .5)
    out_side = (comp[..., 3] > .5) & ~ref.opaque
    whole = float((np.abs(comp[..., :3] - ref.rgb).max(2)[ref.opaque & (comp[..., 3] > .5)] <= .1).mean())
    summary = dict(元絵と同じ色の割合=round(whole, 3), 元絵にあるのに何も無い画素=int(hole.sum()), 元絵の外に出る画素=int(out_side.sum()))
    # ---- 書き出し: 全キャンバスの層・確認画像・Unity 用
    full = P(out, 'layers'); os.makedirs(full, exist_ok=True)
    for n, x in {**parts, **mouth}.items(): L.save_rgba(x, P(full, n + '.png'))
    save_checks(out, ref, comp, hole, parts, mouth, eye, order, composite(skip=('mouth',)))
    export_unity(out, parts, mouth, eye, order, rig, W, H)
    rep = report(spec, log, problems, summary, eye, ml, rig, time.time() - t0)
    open(P(out, 'report.md'), 'w', encoding='utf-8').write(rep)
    print(rep)

# ================================================================ 確認画像
def save_checks(out, ref, comp, hole, parts, mouth, eye, order, comp_nomouth=None):
    comp_nomouth = comp if comp_nomouth is None else comp_nomouth
    H, W = ref.H, ref.W
    b = L.bbox(ref.rgba[..., 3], .5); x0, y0, x1, y1 = b
    mag = np.array([1, 0, 1], np.float32)
    on = comp[..., :3] * comp[..., 3:] + mag * (1 - comp[..., 3:])
    gp = ref.rgb.copy(); gp[hole] = gp[hole] * .3 + np.array([1, .9, 0]) * .7
    crop = lambda x: cv2.resize((np.clip(x, 0, 1) * 255).astype(np.uint8)[y0:y1, x0:x1], (int((x1 - x0) * 500 / (y1 - y0)), 500))
    Image.fromarray(np.concatenate([crop(ref.rgb), crop(on), crop(gp)], 1)).save(P(out, 'check_全体.png'))
    # 口の一覧
    if mouth:
        bs = [L.bbox(m[..., 3], .1) for m in mouth.values()]; mx0 = min(b[0] for b in bs) - 30; my0 = min(b[1] for b in bs) - 40
        mx1 = max(b[2] for b in bs) + 30; my1 = max(b[3] for b in bs) + 30
        tiles = []
        for n, m in mouth.items():
            c = L.over(comp_nomouth, m)[my0:my1, mx0:mx1, :3]
            t = cv2.resize((c * 255).astype(np.uint8), ((mx1 - mx0) * 3, (my1 - my0) * 3), interpolation=cv2.INTER_CUBIC)
            cv2.putText(t, n.replace('mouth_', ''), (5, 20), 0, .6, (0, 0, 0), 2); tiles.append(t)
        rows = [np.concatenate(tiles[i:i + 5] + [np.full_like(tiles[0], 255)] * (5 - len(tiles[i:i + 5])), 1) for i in range(0, len(tiles), 5)]
        Image.fromarray(np.concatenate(rows, 0)).save(P(out, 'check_口.png'))

# ================================================================ Unity 用
def parent_of(n):
    """Unity でどの支点の子にするか: body / neck / head / face"""
    if n in ('body', 'skirt_inside', 'body_front', 'collar_back') or n.startswith('sway_'): return 'body'
    if n == 'neck': return 'neck'
    if n == 'face_base' or n.startswith(('eye_', 'brow_', 'mouth')): return 'face'
    return 'head'   # 髪・帽子枠は頭についていく
def export_unity(out, parts, mouth, eye, order, rig, W, H):
    U = P(out, 'unity'); PD = P(U, 'Parts'); LD_ = P(U, 'Layout'); os.makedirs(PD, exist_ok=True); os.makedirs(LD_, exist_ok=True)
    items = []; pos = {}
    def crop_save(n, x, box=None, order_n=None):
        if box is None:
            b = L.bbox(x[..., 3], 0.004)
            if b is None: return                       # 空のパーツ(画像が足りない時など)は出さない
            box = (max(b[0] - 2, 0), max(b[1] - 2, 0), min(b[2] + 2, W), min(b[3] + 2, H))
        x0, y0, x1, y1 = box; L.save_rgba(x[y0:y1, x0:x1], P(PD, n + '.png')); pos[n] = (x0, y0)
        items.append(dict(name=n, png=n, x=int(x0), y=int(y0), scale=1.0, flip=False, order=int(order_n if order_n is not None else order.get(n, 12)), active=True, parent=parent_of(n)))
    face = dict(eyes=[], brows=[])
    # 目: 目ごとに同じ大きさの画像
    for side in 'LR':
        if side not in eye: continue
        ls = {k: parts['eye_%s_%s' % (k, side)] for k in ('white', 'iris', 'lash', 'lower', 'crease') if 'eye_%s_%s' % (k, side) in parts}
        ls = {k: v for k, v in ls.items() if L.bbox(v[..., 3], .02) is not None}
        if 'iris' not in ls or 'lash' not in ls: continue   # 黒目とまつ毛が無いと目は作れない
        bs = [L.bbox(v[..., 3], .02) for v in ls.values()]
        e = eye[side]
        x0 = min(b[0] for b in bs) - 8; x1 = max(b[2] for b in bs) + 8; y0 = min(b[1] for b in bs) - 8
        y1 = int(max(max(b[3] for b in bs), np.nanmax(e['lo'][e['xa']:e['xb'] + 1])) + 16)
        for k, v in ls.items(): crop_save(f'eye_{k}_{side}', v, (x0, y0, x1, y1), ORDER['eye_' + k])
        up = np.where(np.isfinite(e['up']), e['up'], np.interp(np.arange(W), np.where(np.isfinite(e['up']))[0], e['up'][np.isfinite(e['up'])]))
        ia = ls['iris'][y0:y1, x0:x1, 3] > .5; iy, ix = np.nonzero(ia)
        # 目頭・目じりの外は、端の値で延ばす(xa〜xb の外でカーブが暴れないように)
        upx = up.copy(); lox = e['lo'].copy()
        upx[:e['xa']] = upx[e['xa']]; upx[e['xb'] + 1:] = upx[e['xb']]; lox[:e['xa']] = lox[e['xa']]; lox[e['xb'] + 1:] = lox[e['xb']]
        lox = np.maximum(lox, upx + 1)
        face['eyes'].append(dict(name=side, x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0),
                                 up=[round(float(v - y0), 2) for v in upx[x0:x1]], lo=[round(float(v - y0), 2) for v in lox[x0:x1]],
                                 xa=int(e['xa'] - x0), xb=int(e['xb'] - x0), layers=list(ls), irisX=round(float(ix.mean()), 2), irisY=round(float(iy.mean()), 2)))
    for side in 'LR':
        n = 'brow_' + side
        if n not in parts: continue
        b = L.bbox(parts[n][..., 3], .02); box = (b[0] - 4, b[1] - 16, b[2] + 4, b[3] + 16)
        crop_save(n, parts[n], box, ORDER['brow'])
        a = parts[n][..., 3] > .3; xs = np.where(a.any(0))[0]
        inner = xs.max() if side == 'L' else xs.min(); outer = xs.min() if side == 'L' else xs.max()
        face['brows'].append(dict(name=side, x=int(box[0]), y=int(box[1]), w=int(box[2] - box[0]), h=int(box[3] - box[1]), inner=int(inner - box[0]), outer=int(outer - box[0])))
    # 口: 全部同じ大きさの画像(差し替えても位置がずれない)
    if mouth:
        bs = [L.bbox(m[..., 3], .02) for m in mouth.values()]
        box = (min(b[0] for b in bs) - 6, min(b[1] for b in bs) - 6, max(b[2] for b in bs) + 6, max(b[3] for b in bs) + 6)
        for n, m in mouth.items():
            x0, y0, x1, y1 = box; L.save_rgba(m[y0:y1, x0:x1], P(PD, n + '.png'))
        items.append(dict(name='mouth', png='mouth_closed', x=int(box[0]), y=int(box[1]), scale=1.0, flip=False, order=ORDER['mouth'], active=True, parent='face'))
    # そのほかのパーツ
    for n, x in parts.items():
        if n.startswith('eye_') or n.startswith('brow_'): continue
        crop_save(n, x)
    json.dump(dict(canvasW=W, canvasH=H, items=items, pivots=rig.get('pivots')), open(P(LD_, 'rough_layout.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(face, open(P(LD_, 'ld_face.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(rig, open(P(LD_, 'ld_rig.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ================================================================ レポート
def report(spec, log, problems, summary, eye, ml, rig, sec):
    L_ = [f"# {spec.get('display', spec['name'])} の結果", '', f'処理時間 {sec:.0f} 秒', '', '## 全体']
    L_ += [f'- {k}: {v}' for k, v in summary.items()]
    L_ += ['', '## 要確認' if problems else '## 要確認: なし'] + [f'- {p}' for p in problems]
    L_ += ['', '## パーツごと', '| パーツ | 内容 |', '|---|---|'] + [f'| {k} | {json.dumps(v, ensure_ascii=False)} |' for k, v in log.items()]
    L_ += ['', '## 目', ] + [f'- {s}: 目頭〜目じり x {e["xa"]}〜{e["xb"]}' for s, e in eye.items()]
    L_ += ['', '## 口', f'- 閉じた口の線: {"元絵から見つけた" if ml["found"] else "推定"} x {ml["x0"]:.0f}〜{ml["x1"]:.0f}']
    L_ += ['', '## 動き', f'- 髪の支点 {len(rig["hair"])} 本 / 動物の耳 {rig["ears"] or "なし"} / 胸の目印 {"推定あり" if rig["chest"] else "なし"}']
    L_ += ['', '確認画像: check_全体.png(左: 元絵 / 中: 重ねた結果 / 右: 黄色=何も無い所)、check_口.png']
    return '\n'.join(L_) + '\n'

# ================================================================ install
def cmd_install(cdir, project):
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8'))
    dst = P(project, 'Assets', 'LD', spec['name'])
    for sub in ('Parts', 'Layout'):
        os.makedirs(P(dst, sub), exist_ok=True)
        for f in os.listdir(P(cdir, 'out', 'unity', sub)): shutil.copy(P(cdir, 'out', 'unity', sub, f), P(dst, sub, f))
    print('コピーしました:', dst, '\nUnity で「LD > 0 シーンを作る」→「LD > 1 組み立て」から順に押してください。')

if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    c = sys.argv[1]
    if c == 'init': cmd_init(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif c == 'status': cmd_status(sys.argv[2])
    elif c == 'build': cmd_build(sys.argv[2])
    elif c == 'install': cmd_install(sys.argv[2], sys.argv[3])
    else: raise SystemExit(__doc__)
