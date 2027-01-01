# -*- coding: utf-8 -*-
"""LD: 立ち絵1枚 + Gemini のパーツ画像 → Unity 用の一式(パーツ・配置・目と口のデータ・動きの設定)と確認レポート。

使い方:
  python ld.py init   <キャラのフォルダ> <立ち絵.png>   … フォルダを作り、依頼文と 立ち絵_緑背景.png を出す(spec.json を書き換えてから再度 init で依頼文を作り直せる)
  python ld.py status <キャラのフォルダ>                 … 届いた画像 / 足りない画像
  python ld.py build  <キャラのフォルダ>                 … 全部作る → out/unity/ と out/report.md
  python ld.py install <キャラのフォルダ> <Unityプロジェクト>  … Assets/LD/<名前>/ にコピー(顔を左右・上下へ向けるデータも、絵から作って入れる)
  python ld.py rig    <キャラのフォルダ> [--unity <Unityプロジェクト>]  … 骨を測って rig/ (rig.json・素材・足りない素材の一覧)を作る。詳しくは rig/store.py
フォルダ: <キャラ>/spec.json, source/立ち絵.png, gemini/(R01〜, A1〜 で始まる名前の画像), 依頼/, out/
"""
import os, sys, json, shutil, time
import numpy as np, cv2
from PIL import Image
import ldlib as L
import ld_requests
import ldcloth, ldfive
import ldformat
import ldshadow

DEFAULT_SPEC = {
    "name": "Chara", "display": "キャラ", "green_in_character": False, "face_sheet": True, "side_hair": True, "human_ears": True, "mouth_scale": 1.0,
    "accessories": [
        {"id": "A1", "part": "ear", "label": "動物の耳", "pair": True, "kind": "kemomimi",
         "desc": "頭の上に生えている動物の耳。毛・内側の色の部分・ふちの毛並みを全部含める。根元は髪の中へ続く形で描き足す。"}
    ]
}

# 描画順(Unity の sortingOrder)
ORDER = dict(hair_back=5, acc_back=6, collar_back=7, skirt_inside=8, skirt_back=8, neck=9, body=10, sway_cape=10.5, sway_skirt=11, sway_tie=11, sway=11, body_front=12, face_base=12, eye_white=13, eye_iris=14, eye_lower=15, eye_crease=15, eye_lash=16,
             brow=17, mouth=14, acc_under_side=17, hair_side=18, acc_mid=19, hair_front_base=21, hair_front_chunk=22, acc_top=30)

NOSE_BAND = 0.12   # 顔の土台の光を消す時に守る、鼻の帯の半分の幅(顔の幅に対して)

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
    if spec.get('r00_prompt') and not os.path.exists(P(cdir, 'source', '立ち絵.png')):
        ld_requests.write(spec, P(cdir, '依頼'))
        print('立ち絵を作るための依頼文を用意しました。R00 を登録してください。')
        return
    ref = L.load_rgba(P(cdir, 'source', '立ち絵.png'))
    g = ref[..., :3] * ref[..., 3:] + np.array([0, 1, 0]) * (1 - ref[..., 3:])
    os.makedirs(P(cdir, '依頼'), exist_ok=True)
    Image.fromarray((g * 255).astype(np.uint8)).save(P(cdir, '依頼', '立ち絵_緑背景.png'))
    R = ld_requests.write(spec, P(cdir, '依頼'))
    required = sum(not ld_requests.optional_request(spec, r[0]) for r in R)
    print(f'依頼 {required} 枚: {P(cdir, "依頼")}  (spec.json を直したら、もう一度 init で依頼文を作り直せる)')

def requests_of(spec):
    return [r[0] for r in ld_requests.build(spec)]

def cmd_status(cdir):
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8')); ok = True
    for rid in requests_of(spec):
        fs = L.raw_files(P(cdir, 'gemini'), rid)
        if rid=='C2' and spec.get('five_images'):
            get=lambda r:L.raw_files(P(cdir,'gemini'),r)
            sheet=ldfive.active_sheet(spec,get)
            fs=[sheet] if sheet else ldfive.legacy(spec,get)
        if rid=='C3' and not fs:
            fs=ld_requests.legacy_cloth(spec,lambda r:L.raw_files(P(cdir,'gemini'),r))
        if rid=='C1' and fs and ld_requests.previous_body(spec,fs[-1]): fs=[]
        if ld_requests.optional_request(spec, rid):
            print('任意 R04', '登録済み（優先）' if fs else '色分けの図から作る' if spec.get('color_map') else 'H01 の後ろ髪を使用')
            continue
        print(('○ ' if fs else '× ') + rid, ', '.join(os.path.basename(f) for f in fs))
        ok &= bool(fs)
    print('全部そろっています' if ok else '足りない画像があります')
    return ok

# ================================================================ build
STRONG = True   # cmd_build で spec から決める
MAPPED = ()     # 色分けの図(M01)から作った部品の番号。cmd_build で決める
def rawf(cdir, rid):
    """Gemini の画像。無ければ、顔シート(F01)から作った画像(gemini/_sheet/)"""
    if rid in MAPPED: return [P(cdir, 'gemini', '_sheet', rid + '.png')]      # 色分けの図(M01)から切り分けた部品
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

def refine_braid(ref, part, seed, coarse, front):
    """H02 の概略位置の周囲で、編み目・飾り・毛先の線をまとめて合わせる。
    根元は前髪の下に隠れ得るので、線の比較から外し、重なりで接続を判定する。
    """
    _, scale, x, y = coarse
    ph, pw = part.shape[:2]
    h0, w0 = round(ph * scale), round(pw * scale)
    # 毛先寄りを基準に、等方拡縮で探す。別の束へ移らないよう探索範囲を限定。
    anchor_x, anchor_y = x + .5 * w0, y + .75 * h0
    radius = max(4, round(.12 * h0))
    sigma = max(.55, h0 / 320)

    def lines(rgb):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        return cv2.GaussianBlur(gray, (0, 0), sigma) - cv2.GaussianBlur(gray, (0, 0), 5 * sigma)

    target = lines(ref.rgb)
    src = part.copy()
    src[..., :3] *= src[..., 3:]  # 縮小時に透明部分の色を混ぜない
    best = None

    def search(heights):
        nonlocal best
        for h in heights:
            w = round(pw * h / ph)
            cut = h // 6
            tx, ty = round(anchor_x - .5 * w), round(anchor_y - .75 * h)
            x0, y0 = max(0, tx - radius), max(0, ty - radius)
            roi = target[y0 + cut:ty + h + radius, x0:tx + w + radius]
            if w < 3 or h < 12 or roi.shape[0] < h - cut or roi.shape[1] < w:
                continue
            z = cv2.resize(src, (w, h), interpolation=cv2.INTER_AREA if h < ph else cv2.INTER_LINEAR)
            a = z[..., 3]
            template = lines(z[..., :3] + .5 * (1 - z[..., 3:])) * a
            scores = cv2.matchTemplate(roi, template[cut:], cv2.TM_CCORR_NORMED)
            _, score, _, (dx, dy) = cv2.minMaxLoc(scores)
            if score < .35:  # 線が似ていない素材は従来の輪郭合わせに戻す
                continue
            xx, yy = x0 + dx, y0 + dy
            mask = a > .5
            if (seed[yy:yy+h, xx:xx+w] & mask).sum() < .05 * mask.sum():
                continue
            # 同程度の一致なら、上端が前髪の下に十分入る方を優先する
            root = mask[:cut]
            overlap = 0.
            if front is not None and root.any():
                overlap = float((front[yy:yy+cut, xx:xx+w, 3][root] > .5).mean())
            rank = score + .06 * overlap
            if best is None or rank > best[0]:
                best = (rank, score, h, xx, yy, overlap, z)

    step = max(2, round(.015 * h0))
    search(range(round(.75 * h0), round(1.5 * h0) + 1, step))
    if best is None:
        return None
    search(range(best[2] - step + 1, best[2] + step))
    _, score, h, xx, yy, overlap, z = best
    z[..., :3] /= np.maximum(z[..., 3:], 1e-6)
    info = dict(線の一致=round(score, 3), 根元の前髪との重なり=round(overlap, 3))
    return z, h / ph, xx, yy, info



def refresh_ref(cdir, spec, strong):
    """参考絵から作るキャラ(5枚)では、基準の立ち絵 = R00 を緑抜きした物。
    抜き方を直したときに古い立ち絵で採点し続けないよう、R00 から抜き直して違えば書き換える。"""
    if not spec.get('five_images'): return None
    fs = L.raw_files(P(cdir, 'gemini'), 'R00')
    if not fs: return None
    W_, H_ = Image.open(fs[-1]).size
    k = L.key(fs[-1], W_, H_, strong_despill=strong)
    src = P(cdir, 'source', '立ち絵.png')
    if os.path.exists(src):
        old = L.load_rgba(src)
        same = lambda x: x.shape == old.shape and np.abs(old - x).max() <= 1.5 / 255
        if same(k): return None
        # 手で整えた立ち絵は残す。以前の抜き方で R00 から作った物だけを書き換える
        if not any(same(L.key(fs[-1], W_, H_, strong_despill=st, band=None)) for st in (strong, not strong)):
            return dict(元=os.path.basename(fs[-1]), 書き換えなかった='立ち絵がR00の緑抜きと違う(手で直した物として残した)')
        before = int(((old[..., 3] > .5) != (k[..., 3] > .5)).sum())
    else:
        before = None
    L.save_rgba(k, src)
    return dict(元=os.path.basename(fs[-1]), 不透明の境が変わった画素=before)

def cmd_build(cdir):
    t0 = time.time()
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8'))
    get=lambda r:L.raw_files(P(cdir,'gemini'),r)
    sheet=ldfive.active_sheet(spec,get)
    if spec.get('five_images'):
        missing=[rid for rid in requests_of(spec) if rid!='C2' and not get(rid)]
        if ldfive.columns(spec) and not sheet and not ldfive.legacy(spec,get) and not spec.get('color_map'):missing.append('C2')
        if missing:raise SystemExit('未登録の素材　'+'、'.join(missing))
    elif spec.get('color_map'):
        missing=[rid for rid in requests_of(spec) if rid not in ('R00','R04') and not get(rid)]
        if missing: raise SystemExit('未登録の素材（前の出力は保持）　'+'、'.join(missing))
    elif spec.get('format')=='v2' and spec.get('separate_sway'):
        # 古い一体型C1に別素材を重ねたり、_sheetの古い布を使ったりしない。
        required = ['C1'] + [s['id'] for s in spec.get('sway', [])]
        if spec.get('separate_accessories'):
            required.extend(a['id'] for a in spec.get('accessories', []))
        if spec.get('cloth_sheet'):
            grouped={x['id'] for x in ld_requests.cloth_items(spec)}
            required=[rid for rid in required if rid not in grouped]
            if grouped and not ld_requests.legacy_cloth(spec,lambda r:L.raw_files(P(cdir,'gemini'),r)):
                required.append('C3')
        missing = []
        for rid in required:
            files = L.raw_files(P(cdir,'gemini'), rid)
            if not files or (rid=='C1' and ld_requests.previous_body(spec,files[-1])):
                missing.append(rid)
        if missing:
            raise SystemExit('分離した素材を登録してください（前の出力は保持） ' + '、'.join(missing))
    global STRONG; STRONG = not spec.get('green_in_character', False)   # 緑の髪・服などが無ければ、緑を強めに抑える
    refreshed = refresh_ref(cdir, spec, STRONG)
    ref = L.Ref(P(cdir, 'source', '立ち絵.png')); H, W = ref.H, ref.W
    log0 = {}; problems0 = []
    if refreshed: log0['立ち絵をR00から抜き直した'] = refreshed
    dots = ldformat.virtualize(cdir, spec, ref, STRONG, log0, problems0) if spec.get('format') == 'v2' else None
    global MAPPED; MAPPED = tuple(log0.get('色分けの図', {}).pop('部品', ()))
    out = P(cdir, 'out'); os.makedirs(out, exist_ok=True)
    log = dict(log0); problems = list(problems0); parts = {}
    packed = ({x['id'] for x in ld_requests.cloth_items(spec)}
              if spec.get('cloth_sheet') and L.raw_files(P(cdir,'gemini'),'C3') else set())
    if sheet: packed={x['id'] for c in ldfive.columns(spec) for x in c}
    def need(rid, **kw):
        if rid in packed:
            fs=[P(cdir,'gemini','_sheet',rid+'.png')]
            layer=L.key(fs[0],W,H,strong_despill=STRONG)
        else:
            layer, fs = gather(cdir, rid, W, H, **kw)
        if layer is None: problems.append(f'{rid}: 画像がありません')
        return layer
    # ---- ベース・髪
    for rid, name in [('R01', 'body'), ('R02', 'neck'), ('R03', 'face_base'), ('R04', 'hair_back'), ('R05', 'hair_front')]:
        x = need(rid)
        edited = rid in MAPPED or rid == 'R04' and bool(L.raw_files(P(cdir, 'gemini'), 'R04'))   # 後ろ髪を立ち絵の編集で頼んだ物は、元の位置・大きさのまま(合わせ直すと、隠れた所に引っぱられてずれる)
        if x is not None: parts[name] = L.align(ref, x, name, log, allow=not ((spec.get('format') == 'v2' and name in ('neck', 'face_base')) or edited))   # v2 の首・顔の土台は、元絵から作ったもの。動かさない
    if 'face_base' not in parts: raise SystemExit('顔の土台(R03)が無いと進めません')
    fb = L.bbox(parts['face_base'][..., 3], .5); cx = (fb[0] + fb[2]) / 2
    if 'neck' in parts and spec.get('format') != 'v2':   # v2 の首は、元絵に合わせて作り直し済み
        parts['neck'], n_ext = L.clean_neck(parts['neck'], parts['face_base'])
        log['首の後処理'] = dict(オペねこ型の柱に作り直し=True, 柱の画素=n_ext)
    if spec.get('side_hair', True):
        x = need('R06')
        if x is not None and (x[..., 3] > .5).any():
            x = x if 'R06' in MAPPED else L.align(ref, x, 'hair_side', log); parts['hair_side_L'], parts['hair_side_R'] = L.split_lr(x, cx)
            # 横髪は「体の前に垂れている束」だけにする。Gemini は顔のまわりの髪まで横髪に描きがちで、前髪・後ろ髪と二重になる。
            # 元絵で、体(服)の上に髪が見えている所 = 体の手前にある束(後ろ髪は体の後ろなので見えない)。そこを種にして、
            # 束を上へたどり(1行ごとに、すぐ下の行の幅 ±3px の中だけ)、つながっている所だけを残す
            if spec.get('side_strand_only', True) and 'body' in parts and 'R06' not in MAPPED:
                hsv_r = cv2.cvtColor((np.clip(ref.rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
                for sn in ('hair_side_L', 'hair_side_R'):
                    sd = parts[sn]; sa = sd[..., 3] > .5
                    if sa.sum() < 300: continue
                    hs_s = cv2.cvtColor((np.clip(sd[..., :3], 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)[sa]
                    hue_ = np.median(hs_s[:, 0]); dh = np.abs(((hsv_r[..., 0] - hue_) + 128) % 256 - 128)
                    r_hair = ref.opaque & (dh < 10) & (hsv_r[..., 1] > 60) & (hsv_r[..., 2] > 60)
                    seed = sa & r_hair & (parts['body'][..., 3] > .5)
                    seed = cv2.morphologyEx(seed.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
                    if seed.sum() < 200: continue
                    keep = seed.copy(); ys_k = np.nonzero(seed.any(1))[0]
                    wid = [np.ptp(np.nonzero(seed[y_])[0]) + 1 for y_ in ys_k if seed[y_].any()]
                    wmax = float(np.percentile(wid, 75)) * 1.25 + 4          # 束の太さ(種の太さから)。上へたどる時に、これより広げない
                    # 服との重なりは束を探す目印。肩の境界で輪郭まで切らないよう、
                    # 目印を含み、束の幅に収まる横方向の連続区間を元の横髪から戻す。
                    for y_ in ys_k:
                        edges = np.flatnonzero(np.diff(np.r_[False, sa[y_], False]))
                        for left, right in edges.reshape(-1, 2):
                            if right - left <= wmax and seed[y_, left:right].any():
                                keep[y_, left:right] = True
                    # 編み目と毛先の間に、髪と色の異なる結び目があっても切り落とさない。
                    # 両側に種がある短い隙間だけを対象にし、同じ束の連続した輪郭内で復元する。
                    for end, start in zip(ys_k[:-1], ys_k[1:]):
                        if not 1 < start - end <= 2 * wmax: continue
                        prev = keep[end]
                        bridge = []
                        for y_ in range(end + 1, start):
                            spans = np.flatnonzero(np.diff(np.r_[False, sa[y_], False])).reshape(-1, 2)
                            row = np.zeros(W, bool)
                            for left, right in spans:
                                if right-left <= 2.5*wmax and prev[left:right].any():
                                    row[left:right] = True
                            if not row.any(): break
                            bridge.append(row)
                            prev = row
                        if len(bridge) == start-end-1 and (prev & keep[start]).any():
                            keep[end+1:start] = bridge
                            # リボンの上下の角は赤い毛束と同じ行に残るので、短い範囲で縁まで戻す。
                            reach = int(.6 * wmax)
                            for y_ in range(max(ys_k[0],end-reach), min(ys_k[-1],start+reach)+1):
                                edges = np.flatnonzero(np.diff(np.r_[False, sa[y_], False]))
                                for left, right in edges.reshape(-1, 2):
                                    if right-left <= 2.5*wmax and keep[y_,left:right].any():
                                        keep[y_,left:right] = True
                    fr_a = parts['hair_front'][..., 3] > .5 if 'hair_front' in parts else np.zeros((H, W), bool)
                    def track(rng, nxt):
                        hidden = 0
                        for y_ in rng:
                            prev = keep[nxt(y_)]
                            if not prev.any(): break
                            px_ = np.nonzero(prev)[0]; c_ = (px_.min() + px_.max()) / 2
                            band = np.zeros(W, bool); band[max(0, px_.min() - 3):px_.max() + 4] = True
                            row = sa[y_] & band
                            if not row.any(): break
                            rx_ = np.nonzero(row)[0]
                            if np.ptp(rx_) + 1 > wmax:                          # 広がりすぎ(顔のまわりの髪につながった): まん中から束の太さだけ
                                row &= (np.abs(np.arange(W) - c_) <= wmax / 2)
                            keep[y_] |= row
                            # 上は、前髪の毛先の高さ(その列の前髪のいちばん下)より 20px 上で止める(前髪の下に隠れる根元の分だけ)
                            if nxt(y_) > y_:
                                cols_ = np.nonzero(keep[y_])[0]; fb_ = fr_a[:, cols_.min():cols_.max() + 1]
                                ybot_ = np.nonzero(fb_.any(1))[0].max() if fb_.any() else -1
                                if y_ < ybot_ - 20: keep[y_] = False; break
                    track(range(ys_k.min() - 1, -1, -1), lambda y_: y_ + 1)
                    track(range(ys_k.max() + 1, H), lambda y_: y_ - 1)
                    keep = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool) & sa
                    # 毛先の枝や巻き付いた飾りが髪色から外れても、元絵と合う細い束なら
                    # 元の輪郭まで戻す。頭側にさかのぼって前髪まで拾わないよう、服に重なる高さから下に限定。
                    prev_tail = np.zeros(W, bool)
                    restored = 0
                    for y_ in range(ys_k[0], np.flatnonzero(sa.any(1))[-1]+1):
                        spans = np.flatnonzero(np.diff(np.r_[False, sa[y_], False])).reshape(-1, 2)
                        for left, right in spans:
                            row = keep[y_,left:right]
                            if row.all() or right-left > 2*wmax: continue
                            if not (row.any() or prev_tail[left:right].any()): continue
                            diff = np.max(np.abs(sd[y_,left:right,:3] - ref.rgb[y_,left:right]), axis=1)
                            if np.mean((diff < .17) & ref.opaque[y_,left:right]) < .72: continue
                            restored += int((~row).sum())
                            row[:] = True
                        prev_tail = keep[y_]
                    if restored: log.setdefault('元絵に合う横髪の輪郭を復元', {})[sn] = restored
                    keep_s = cv2.GaussianBlur(cv2.dilate(keep.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), .8)
                    sd = sd.copy(); sd[..., 3] *= np.clip(keep_s, 0, 1); parts[sn] = sd
                    log.setdefault('横髪を体の前の束だけにした', {})[sn] = dict(残した画素=int(keep.sum()), 消した画素=int((sa & ~keep).sum()))
            # 片側だけ除外できるよう、空の層に支点を作らない。
            for sn in ('hair_side_L', 'hair_side_R'):
                if not (parts[sn][..., 3] > .5).any():
                    del parts[sn]
    # ---- おさげ(H02): 横髪の代わりに、おさげ(三つ編みなど)だけを1本ずつ、緑の背景に描いてもらった物を使う。
    #      位置と大きさは、元絵で体(服)の上に見えている髪の束に合わせる(下側 60% の形で仮置きし、編み目などの線で調整)
    osg = L.raw_files(P(cdir, 'gemini'), 'H02') if spec.get('osage') else []
    if osg and 'body' in parts:
        for n_ in [n_ for n_ in parts if n_.startswith('hair_side')]: del parts[n_]
        hsv_r = cv2.cvtColor((np.clip(ref.rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
        for fi_, f_ in enumerate(osg):
            rw_ = np.array(Image.open(f_).convert('RGB')); k_ = L.key(f_, rw_.shape[1], rw_.shape[0], strong_despill=STRONG)
            nc_, lb_, st_, _ = cv2.connectedComponentsWithStats((k_[..., 3] > .5).astype(np.uint8))
            if nc_ < 2: problems.append(f'H02: おさげが見つかりません({os.path.basename(f_)})'); continue
            big_ = 1 + int(np.argmax(st_[1:, 4])); bx_, by_, bw_, bh_ = st_[big_, :4]
            Pz = k_[max(by_ - 4, 0):by_ + bh_ + 4, max(bx_ - 4, 0):bx_ + bw_ + 4].copy()
            Pz[..., 3] *= cv2.dilate((lb_ == big_).astype(np.uint8), np.ones((5, 5), np.uint8))[max(by_ - 4, 0):by_ + bh_ + 4, max(bx_ - 4, 0):bx_ + bw_ + 4] > 0
            hs_ = cv2.cvtColor((np.clip(Pz[..., :3], 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)[Pz[..., 3] > .5]
            hue_ = np.median(hs_[:, 0]); dh_ = np.abs(((hsv_r[..., 0] - hue_) + 128) % 256 - 128)
            light_ = np.median(hs_[:, 2]) > 110
            r_hair = ref.opaque & ((dh_ < 12) & (hsv_r[..., 1] > 60) & (hsv_r[..., 2] > 60) if light_ else (L._gray(ref.rgb) < .3))
            seed = r_hair & (parts['body'][..., 3] > .5)                        # 体の前に見えている髪 = おさげのある所
            if seed.sum() < 100: problems.append('H02: 元絵で、体の前に垂れている髪が見つかりません'); continue
            T_ = (Pz[..., 3] > .5).astype(np.float32); Tl_ = T_[int(T_.shape[0] * .4):]
            tw_ = np.median([np.ptp(np.nonzero(Tl_[y_] > 0)[0]) + 1 for y_ in range(Tl_.shape[0]) if Tl_[y_].any()])
            # 体の前の髪の、束ごと(つながりごと)に、その束の太さから倍率の目安を出し、まわりだけで探す
            sd8 = cv2.morphologyEx(seed.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            ncs, lbs, sts, _ = cv2.connectedComponentsWithStats(sd8); best_o = None
            for ci in range(1, ncs):
                if sts[ci, 4] < 400 or sts[ci, 1] > fb[3] + 2.5 * (fb[3] - fb[1]): continue   # 小さい物・胸より下(手など)は除く
                want = (spec['osage'][fi_] if fi_ < len(spec['osage']) else {}).get('side')      # 'L' = 画面左、'R' = 画面右
                if want and (('R' if sts[ci, 0] + sts[ci, 2] / 2 > cx else 'L') != want): continue
                cm = lbs == ci; rows_ = [np.ptp(np.nonzero(cm[y_])[0]) + 1 for y_ in np.nonzero(cm.any(1))[0]]
                s0 = float(np.median(rows_)) / max(tw_, 1)
                cx0, cy0, cw0, ch0 = sts[ci, :4]
                for s_ in np.arange(s0 * .7, s0 * 1.45, s0 * .02):
                    tl_ = cv2.resize(Tl_, None, fx=s_, fy=s_, interpolation=cv2.INTER_AREA)
                    if tl_.shape[0] < 10 or tl_.shape[1] < 3 or T_.shape[0] * s_ < .8 * (fb[3] - fb[1]): continue   # おさげは顔の高さくらいはある
                    X0r, Y0r = max(cx0 - tl_.shape[1] - 20, 0), max(cy0 - tl_.shape[0] - 20, 0)
                    X1r, Y1r = min(cx0 + cw0 + tl_.shape[1] + 20, W), min(cy0 + ch0 + tl_.shape[0] + 20, H)
                    reg = r_hair[Y0r:Y1r, X0r:X1r].astype(np.float32)
                    if reg.shape[0] <= tl_.shape[0] or reg.shape[1] <= tl_.shape[1]: continue
                    rr_ = cv2.matchTemplate(reg, tl_, cv2.TM_CCOEFF_NORMED); _, mx_, _, ml_ = cv2.minMaxLoc(rr_)
                    X_, Y_ = X0r + ml_[0], Y0r + ml_[1]
                    if (cm[Y_:Y_ + tl_.shape[0], X_:X_ + tl_.shape[1]]).sum() < .4 * cm.sum(): continue   # その束と重なっていること
                    if best_o is None or mx_ > best_o[0]: best_o = (float(mx_), float(s_), X_, Y_ - int(round(T_.shape[0] * .4 * s_)))
            if best_o is None: problems.append('H02: おさげを置く場所が見つかりません'); continue
            sc_, s_, X_, Y_ = best_o
            detail = dict(仮倍率=round(s_, 3), 輪郭の一致=round(sc_, 3))
            fit = refine_braid(ref, Pz, seed, best_o, parts.get('hair_front'))
            if fit is not None:
                Fz, s_, X_, Y_, fit_info = fit
                detail.update(fit_info)
            else:
                Fz = cv2.resize(Pz, None, fx=s_, fy=s_, interpolation=cv2.INTER_AREA if s_ < 1 else cv2.INTER_LINEAR)
            lay_ = np.zeros((H, W, 4), np.float32); h_, w_ = Fz.shape[:2]
            X0_, Y0_ = max(X_, 0), max(Y_, 0); X1_, Y1_ = min(X_ + w_, W), min(Y_ + h_, H)
            lay_[Y0_:Y1_, X0_:X1_] = Fz[Y0_ - Y_:Y1_ - Y_, X0_ - X_:X1_ - X_]
            side_ = 'L' if X_ + w_ / 2 < cx else 'R'
            parts['hair_side_' + side_] = lay_
            log.setdefault('おさげ', {})[side_] = dict(倍率=round(s_, 4), x=int(X_), y=int(Y_), 画像=os.path.basename(f_), **detail)
    # ---- 帽子枠
    accs = []
    for a in spec.get('accessories', []):
        x = need(a['id'])
        if x is None: continue
        x = x if a['id'] in MAPPED else L.align_cover(ref, x, log, a['part'], near=a['id'] in packed and bool(sheet)) if (a.get('cover_head') or a['part'] == 'hat') else L.align(ref, x, a['part'], log)
        if a.get('pair'):
            l, r = L.split_lr(x, cx); parts[a['part'] + '_L'] = l; parts[a['part'] + '_R'] = r; accs.append((a, [a['part'] + '_L', a['part'] + '_R']))
        else:
            parts[a['part']] = x; accs.append((a, [a['part']]))
    # ---- 髪のゴミ取り: 本体から離れた小さな切れ端と、頭の上で元絵の外(空)にはみ出した所を消す
    op_d = cv2.dilate(ref.opaque.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    for n in [n for n in parts if n.startswith(('hair_back', 'hair_side', 'hair_front'))]:
        x_ = parts[n]; a_ = x_[..., 3] > .1
        if not a_.any(): continue
        nc_, lab_, st_, _ = cv2.connectedComponentsWithStats(a_.astype(np.uint8))
        bigA = st_[1:, 4].max(); drop = np.isin(lab_, [i for i in range(1, nc_) if st_[i, 4] < .02 * bigA])
        drop |= (np.arange(H)[:, None] < fb[1]) & ~op_d & a_             # 顔より上で、元絵の外
        if drop.any():
            x_ = x_.copy(); x_[..., 3] *= ~cv2.dilate(drop.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool); parts[n] = x_
            log.setdefault('髪のゴミを消した', {})[n] = int(drop.sum())
    # ---- 帽子(頭にかぶる物): Gemini には脱いだ形で丸ごと描いてもらう。元絵で見えている所 = 手前、丸ごと = 奥(頭・髪の後ろ)
    #      重ね順: 帽子の手前 → 髪・頭 → 帽子の奥。髪が揺れてすき間ができても、奥の帽子が見えて空かない(襟と同じしくみ)
    for a, names in accs:
        if not (a.get('cover_head') or a['part'] == 'hat') or len(names) != 1: continue
        n = names[0]; full = parts[n]; fa = full[..., 3] > .5
        # 頭との接地線: 帽子の形の中で、元絵が帽子でない物(髪・顔)を見せ始める高さ(列ごと)。そこから上が手前、下が奥。
        # 頭の幅の外(つばの先)は、端の高さのまま延ばす。ギザギザは、ならしてなめらかな線にする
        from scipy.ndimage import median_filter, gaussian_filter1d
        nonhat = fa & ref.opaque & (np.abs(full[..., :3] - ref.rgb).max(2) > .2)
        nonhat = cv2.morphologyEx(nonhat.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)).astype(bool)
        xs_h = np.nonzero(fa.any(0))[0]; yc = np.full(W, np.nan)
        for x_ in xs_h:
            col = np.nonzero(nonhat[:, x_])[0]
            if len(col) >= 8: yc[x_] = col.min()
        ok_ = np.isfinite(yc)
        if a['id'] in MAPPED:                                   # 色分けの図: 見えている所 = 手前、隠れていた所 = 奥、と分かっている
            seen = L.load_rgba(P(cdir, 'gemini', '_sheet', 'M01_見えている所_' + a['id'] + '.png'))[..., 0]; deep = cv2.erode((seen > .5).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32)
            front = full.copy(); front[..., 3] *= seen; full_b = full.copy(); full_b[..., 3] *= 1 - deep; carve = fa & (seen < .5)
        elif ok_.sum() > 20:
            xs_ok = np.nonzero(ok_)[0]
            # 頭の幅: 接地線がある列のうち、まん中の大きなまとまり
            seg = median_filter(yc[xs_ok], 15, mode='nearest')
            yc_f = np.interp(np.arange(W), xs_ok, seg)
            yc_f = gaussian_filter1d(yc_f, 4, mode='nearest')
            Yh = np.arange(H)[:, None]
            fr_w = np.clip((yc_f[None, :] - Yh) / 1.5 + .5, 0, 1)
            bk_w = np.clip((Yh - (yc_f[None, :] - 4)) / 1.5 + .5, 0, 1)        # 奥は 4px 重ねる(すき間が出ないように)
            front = full.copy(); front[..., 3] *= fr_w
            full_b = full.copy(); full_b[..., 3] *= bk_w
            carve = fa & (fr_w < .5)
            log['帽子の接地線'] = dict(左右の端=[int(xs_ok.min()), int(xs_ok.max())], 高さ=[int(np.nanmin(seg)), int(np.nanmax(seg))])
        else:
            front = full.copy(); full_b = full.copy(); carve = np.zeros((H, W), bool)
        # 奥: Gemini が頭の所をくり抜いて描いた時(つばの裏が欠けている)は、くり抜きを周りの帽子の色で埋める(ざっくり)
        hull = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hull, cv2.convexHull(np.stack(np.nonzero(fa)[::-1], 1).astype(np.int32)), 1)
        hole = hull.astype(bool) & ~fa & ref.opaque & (np.arange(H)[:, None] < fb[3])
        nh_, lh_, sh_, _ = cv2.connectedComponentsWithStats(hole.astype(np.uint8))
        hole = np.isin(lh_, [i for i in range(1, nh_) if sh_[i, 4] > 200])
        back = full_b.copy()
        if hole.any():
            # くり抜きの縁には、Gemini の輪郭線と、緑抜きの半透明の縁(明るく残る)がある。縁を 4px 内側まで塗り直さないと、
            # 埋めた所のまわりに白っぽい細い線が出る(髪が揺れて奥の帽子が見えた時に目立つ)
            edge = cv2.dilate(hole.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool) & fa
            redo = hole | edge
            # 埋める色: くり抜きのまわり(縁の外側 4〜14px)の帽子の色の中央値(つばの裏の暗い色)。平らに塗って、境目だけぼかす
            ring = cv2.dilate(hole.astype(np.uint8), np.ones((29, 29), np.uint8)).astype(bool) & ~redo & (full[..., 3] > .9)
            col = np.median(full[..., :3][ring], 0) if ring.sum() > 50 else np.median(full[..., :3][fa], 0)
            wgt = cv2.GaussianBlur(redo.astype(np.float32), (0, 0), 1.5); wgt = np.maximum(wgt, redo & ~cv2.dilate(edge.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool))
            back[..., :3] = full[..., :3] * (1 - wgt[..., None]) + col * wgt[..., None]; back[..., 3] = np.maximum(full_b[..., 3], redo.astype(np.float32))
            # 手前の帽子も、くり抜きの縁の線(明るい線と、その内側の輪郭線。5px)は消す。消した所には、奥の帽子(暗い色)が見える
            e3 = cv2.dilate(hole.astype(np.uint8), np.ones((11, 11), np.uint8)).astype(bool)   # くり抜きの中に残った薄い(半透明の)黒い縁も一緒に消す
            front[..., 3] *= 1 - cv2.GaussianBlur(e3.astype(np.float32), (0, 0), .6)
            log['帽子の奥のくり抜きを埋めた'] = dict(画素=int(hole.sum()), 縁を塗り直した画素=int(edge.sum()))
        log['帽子の手前のくり抜き'] = int(carve.sum())
        parts[n] = front; parts[n + '_back'] = back
        HEAD_GROUPS[n] = HEAD_GROUPS[n + '_back'] = a.get('label', n)
        log['帽子を手前と奥に分けた'] = dict(手前の画素=int((front[..., 3] > .5).sum()), 奥の画素=int((back[..., 3] > .5).sum()))
    # ---- 髪の色合わせ: 各部品を、元絵でその部品が見えている所(いちばん上に来る所)の色に合わせる。
    #      明るさは、明るい所・中間・暗い所(10/50/90%)をそれぞれ合わせ、色み(Lab の a・b)はずれの分だけ動かす。
    #      元絵の髪全体の平均に合わせると、手前の明るい前髪まで暗くなるため、場所ごとに合わせる
    if spec.get('hair_color_match', True) and 'R05' not in MAPPED:      # 色分けの図から切った髪は、立ち絵の色そのもの
        def ordr(n):
            if n.startswith('hair_back'): return ORDER['hair_back']
            if n.startswith('hair_side'): return ORDER['hair_side']
            if n.startswith('hair_front'): return ORDER['hair_front_base']
            if n in ORDER: return ORDER[n]
            if n.endswith('_back') and n[:-5] in [x for _, nm in accs for x in nm]: return ORDER['hair_back'] - 1
            return ORDER['acc_top'] if n in [x for _, nm in accs for x in nm] else ORDER['body']
        names_ = sorted(parts, key=ordr); topn = np.full((H, W), -1, np.int32)
        for i_, n in enumerate(names_): topn[parts[n][..., 3] > .6] = i_
        hsv_r = cv2.cvtColor((np.clip(ref.rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL)
        lab = lambda c: cv2.cvtColor(np.clip(c, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
        Lr_ = lab(ref.rgb); cm_log = {}
        for i_, n in enumerate(names_):
            if not n.startswith('hair_'): continue
            if n.startswith('hair_back') and L.raw_files(P(cdir, 'gemini'), 'R04'): continue   # 立ち絵を編集した後ろ髪は、元絵の色そのもの。素材のまま使う
            x_ = parts[n]; m_ = (topn == i_) & ref.opaque & (x_[..., 3] > .9) & (hsv_r[..., 2] > 40)
            m_ = cv2.erode(m_.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)      # 縁(線・にじみ)は使わない
            if os.environ.get('LDDBG'): print('cm', n, int(m_.sum()))
            if m_.sum() < 500: continue
            Lx = lab(x_[..., :3]); pa, pb = Lx[m_], Lr_[m_]
            q = [10, 50, 90]; sx, sr = np.percentile(pa[:, 0], q), np.percentile(pb[:, 0], q)
            if np.any(np.diff(sx) < 1):
                if os.environ.get('LDDBG'): print('flat', n, sx)
                continue
            # 傾きが極端にならないように(0.6〜1.6 倍)
            sr = sx[1] + np.clip((sr - sr[1]) / np.where(sx - sx[1] == 0, 1, sx - sx[1]), .6, 1.6) * (sx - sx[1]) + (sr[1] - sx[1])
            Lnew = np.interp(Lx[..., 0], [0] + list(sx) + [100], [0] + list(sr) + [100])
            da, db = np.median(pb[:, 1] - pa[:, 1]), np.median(pb[:, 2] - pa[:, 2])
            Lx2 = np.stack([np.clip(Lnew, 0, 100), Lx[..., 1] + da, Lx[..., 2] + db], -1).astype(np.float32)
            rgb_ = np.clip(cv2.cvtColor(Lx2, cv2.COLOR_Lab2RGB), 0, 1)
            # 場所ごとの明るさの直し: 元絵との明るさの差を、ぼかした地図(σ=18px)にして足す。帽子の下が暗い等の、
            # 部品の中での明るさの違いを合わせる(毛束の細かい形は変えない)。比べられない所は、まわりの値を広げて使う
            if spec.get('hair_light_map', True):
                Lx3 = lab(rgb_); dif = np.where(m_, Lr_[..., 0] - Lx3[..., 0], 0).astype(np.float32)
                wgt_ = cv2.GaussianBlur(m_.astype(np.float32), (0, 0), 18); num_ = cv2.GaussianBlur(dif, (0, 0), 18)
                fld = np.where(wgt_ > .02, num_ / np.maximum(wgt_, 1e-6), 0) * np.clip(wgt_ / .15, 0, 1)
                fld = np.clip(fld, -25, 25)
                Lx3[..., 0] = np.clip(Lx3[..., 0] + fld, 0, 100); rgb_ = np.clip(cv2.cvtColor(Lx3, cv2.COLOR_Lab2RGB), 0, 1)
            x_ = x_.copy(); x_[..., :3] = rgb_; parts[n] = x_
            cm_log[n] = dict(明るさ_前=[round(float(v)) for v in sx], 明るさ_後=[round(float(v)) for v in sr], 色み=[round(float(da), 1), round(float(db), 1)], 比べた画素=int(m_.sum()))
        if cm_log: log['髪の色合わせ'] = cm_log
    # 影、目、口、髪の分割用のぼかしを作る前に、素材本来の外周だけを処理する。
    mapped_names = {n_ for a_, names_ in accs for n_ in names_ if a_['id'] in MAPPED} | {'sway_' + s_['part'] for s_ in spec.get('sway', []) if s_['id'] in MAPPED}
    def finish_edge(name):
        if name in mapped_names or MAPPED and name.startswith('hair_'): return                       # 立ち絵の画素そのもの。緑抜きのバリは無い
        parts[name], corrected, trimmed = L.clean_outline(parts[name])
        if corrected or trimmed:
            log.setdefault('輪郭のバリ取り', {})[name] = dict(色補正=corrected, 外縁=trimmed)
    for n in parts:
        if not n.startswith(('hair_front', 'hair_side_', 'hair_back')):
            finish_edge(n)
    # ---- 襟の V の内側の胸の肌は、体に入れる(重ね順: 体 → 首 → 襟の裏)
    # 立ち襟で首が開口部を覆うときは、前面に肌を描き足さない。
    if spec.get('fill_chest', True) and spec.get('format') == 'v2' and 'body' in parts and 'neck' in parts:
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
    slit_columns = None
    for s_ in spec.get('sway', []):
        x = need(s_['id'])
        if x is None: continue
        if not (x[..., 3] > .5).any():
            raise SystemExit(s_['id'] + ' の布が検出できません。背景色と素材を確認してください。')
        n_ = 'sway_' + s_['part']; parts[n_] = x if s_['id'] in MAPPED else L.align(ref, x, n_, log); sways.append((s_, n_))
        finish_edge(n_)
    grouped=bool(spec.get('cloth_sheet') and spec.get('separate_sway'))
    if grouped and 'body' in parts:
        parts['body']=ldcloth.detach(parts['body'],parts,sways,log,ref)
    if 'sway_skirt' in parts and 'body' in parts:
        sk = parts['sway_skirt']; skb = L.bbox(sk[..., 3], .5)
        slit_hint = any(s.get('slit') for s,n in sways if n == 'sway_skirt')
        lining = ldformat.split_skirt_lining(sk, ref.rgba[...,3], log, slit_hint)
        if lining is None and spec.get('skirt_inside', False):          # 古いやり方(スカートの裏の黒い影)。ふつうは使わない
            parts['skirt_inside'], parts['body'] = ldformat.skirt_shadow(sk, parts['body'])
        # スカートより手前の体(手・袖・上着の裾): スカートの上端より下で、画面の下の端につながっていない所
        ba = parts['body'][..., 3] > .3; low = ba.copy(); low[:skb[1]] = False
        n_c, lab, st, _ = cv2.connectedComponentsWithStats(low.astype(np.uint8))
        fm = np.zeros_like(ba)
        legs=ldcloth.leg_labels(st,sk) if grouped else set()
        for i in range(1, n_c):
            if i not in legs and st[i, 1] + st[i, 3] < H - 2: fm |= lab == i
        # 揺れものの根元で、元の絵では手前に別の物がある所(ブローチ・襟など) → 体のその画素を手前に出す
        from scipy.ndimage import binary_fill_holes as ndi_f
        for s_, n_ in sways:
            it = parts[n_]; ib = L.bbox(it[..., 3], .5)
            if ib is None: continue
            top = np.zeros((H, W), bool); top[ib[1]:ib[1] + int(.35 * (ib[3] - ib[1]))] = True
            dis = top & (it[..., 3] > .5) & ref.opaque & (np.abs(it[..., :3] - ref.rgb).max(2) > .2)
            dis = cv2.morphologyEx(dis.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)   # 細い線は除く
            n_d, lab_d, st_d, _ = cv2.connectedComponentsWithStats(dis.astype(np.uint8))
            dis = np.isin(lab_d, [i for i in range(1, n_d) if st_d[i, 4] >= 30])    # ある程度の大きさのかたまり(ブローチ・襟など)だけ
            dis = ndi_f(cv2.morphologyEx(dis.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool))   # かたまりの中の欠けは埋める
            dis = cv2.dilate(dis.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ba
            fm |= dis
        if fm.any():
            # 手・袖の外縁は薄い部分まで手前の層に移す。体とつながる切り口だけ2px重ねる。
            kernel = np.ones((5, 5), np.uint8)
            join = cv2.dilate((ba & ~fm).astype(np.uint8), kernel).astype(bool)
            front = fm | (cv2.dilate(fm.astype(np.uint8), kernel).astype(bool) & ~join)
            bf = parts['body'].copy(); bf[..., 3] *= front; parts['body_front'] = bf
            parts['body'] = parts['body'].copy(); parts['body'][..., 3] *= ~(front & ~join)
            log['体の手前'] = dict(画素=int(fm.sum()))
        parts['body'], lg = ldformat.extend_legs(sk, parts['body'], clean=spec.get('shadows', True), ref_alpha=ref.rgba[..., 3], full=grouped); log['脚'] = lg
        # 脚の延長と袖の分離は元のC2の開口を基準にしてから、表と裏を分ける。
        if lining is not None:
            parts['sway_skirt'], parts['skirt_inside'], slit_columns = lining
        if lining is None and spec.get('skirt_cast_shadow', True) and not spec.get('shadows', True): parts['sway_skirt'] = ldformat.skirt_cast_shadow(parts['sway_skirt'], parts['body'], ref)   # 脚に影が描かれていない時だけ使う     # 脚は、手前の物を分けてから延ばす(上着の裾とつながらないように)
        # スカートの後ろの布(体を囲んで、裾が上がると脚の奥に見える側)。裏地の絵が無いときだけ、前のスカートから作る。
        # Gemini がスカート(part: skirt)と言った布だけ。エプロンなど体を囲まない布は sway_skirt にならないので作らない
        if 'skirt_inside' not in parts and spec.get('skirt_back', True):
            back = ldformat.skirt_back(parts['sway_skirt'])
            if back is not None:
                parts['skirt_back'] = back; log['スカートの後ろの布'] = '前のスカートから作った'
    if spec.get('white_cape') and 'body' in parts and 'sway_skirt' in parts and 'sway_cape' not in parts:
        cape_result = ldformat.split_white_cape(parts['body'], skb[1], cx)
        if cape_result is not None:
            parts['body'], parts['sway_cape'], anchor_y = cape_result
            sways.append((dict(part='cape', anchor_y=anchor_y, amp=1.0), 'sway_cape'))
            log['肩掛け'] = dict(固定する高さ=anchor_y)
        else:
            problems.append('肩掛け: 白い裾を分離できず、体に残しました')
    # ---- 顔シート(F01): 目・眉・口を1枚で頼んだ時は、ここで R07〜R10 の形にする
    eye = {}
    f01 = L.raw_files(P(cdir, 'gemini'), 'F01')
    if f01 and not L.raw_files(P(cdir, 'gemini'), 'R08') and spec.get('format') != 'v2':   # v2 は、先に ldformat で置いてある
        ok, slog, sp = L.face_sheet(f01[-1], ref, fb, P(cdir, 'gemini', '_sheet'), STRONG)
        if not ok: raise SystemExit('／'.join(sp) + '。前の合成とUnity出力は保持します。')
        log['顔シート'] = slog; problems += sp
    grid17 = log.get('顔シート', {}).get('固定17枠', False)
    # 目の自動生成(Duet_Eye4)。spec.json の "eye_auto" が無ければ全部オフで、今までと同じ。
    import ldeye4
    EA = ldeye4.settings(spec)
    eye_auto_log = {}
    if any(EA[k] for k in ('white', 'closed', 'fold')): log['目の自動生成'] = eye_auto_log; eye_auto_log['設定'] = EA
    if grid17 and str(log.get('顔シート', {}).get('版', '')).startswith('F11') and not EA['four']:
        raise SystemExit('4枠の顔シートを採用しています。白目・二重・閉じ目の枠が無いので、spec.json の "eye_auto" を {"four": true} にしてください。前の合成とUnity出力は保持します。')
    if grid17:
        import ldsplitface
        def grid_pair(name):
            return L.split_lr(L.key(P(cdir,'gemini','_sheet','grid_'+name+'.png'), W, H, strong_despill=STRONG),cx)
        # 4枠の試験では、白目と二重の入力枠を読まない(前の返りやひな形からの流用が無いことを保つ)
        grid_whites = (None, None) if EA['four'] else grid_pair('white')
        grid_folds = (None, None) if EA['four'] else grid_pair('fold')
    iris = need('R07', strong_despill=STRONG)
    lash_all = need('R08', strong_despill=True)
    brow_all = need('R09', strong_despill=True)
    if iris is not None and lash_all is not None:
        if not grid17: iris = L.align(ref, iris, 'iris', log)
        lash_all = L.align(ref, lash_all, 'lash', log, allow=False)   # まつ毛の外形は下まつ毛が混ざるので、補正はしない(拡大だけ)
        lc = L.line_color_of(lash_all)
        thin8 = np.maximum.reduce([L.thin_line_alpha(f, W, H, lc) for f in rawf(cdir, 'R08')])
        thin9 = np.maximum.reduce([L.thin_line_alpha(f, W, H, lc) for f in rawf(cdir, 'R09')]) if brow_all is not None else None
        crease_extra = {}
        for side, (ir, la) in zip('LR', zip(L.split_lr(iris, cx), L.split_lr(lash_all, cx))):
            X = np.arange(W)[None, :]; sm = (X < cx) if side == 'L' else (X >= cx)
            up, lo = L.split_lashes(la, thin8 * sm)
            if up is None or ir is None or up[..., 3].max() < .2:
                problems.append(f'F01: {side}目の上まつ毛が見つかりません(顔パーツシートの読み取りか、置く場所の失敗)。F01 を頼み直してください'); continue
            if (ir[..., 3] > .5).sum() < 4:
                problems.append(f'{side}目の黒目が見つかりません(顔パーツシートの読み取りか、置く場所の失敗)。顔シートを確かめてください'); continue
            # 上まつ毛から離れて、その上にある細い線(二重まぶたの線)は、二重の層へ移す(まぶたを下ろした時に、一緒に下りてこないように)
            cm_ = L.components(up[..., 3], th=.3, min_px=3)
            if len(cm_) > 1:
                main_ = max(cm_, key=lambda c: c['area']); mm_ = cv2.dilate(main_['mask'].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                xs_m = np.nonzero(main_['mask'].any(0))[0]
                extra_ = np.zeros((H, W), bool)
                for c in cm_:
                    if c is main_ or (c['mask'] & mm_).any(): continue
                    x_ = int(np.clip(round(c['cx']), xs_m.min(), xs_m.max())); col_ = np.nonzero(main_['mask'][:, x_])[0]
                    if len(col_) and c['cy'] < col_.min() - 1: extra_ |= c['mask']
                if extra_.any():
                    ex_ = cv2.dilate(extra_.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                    cr_ = up.copy(); cr_[..., 3] *= ex_; up = up.copy(); up[..., 3] *= ~ex_
                    crease_extra[side] = cr_; log.setdefault('二重の線をまつ毛から分けた', {})[side] = int(extra_.sum())
            # 下まぶたの線: 元の絵の暗い線に、上下 ±4px で吸着させる(シートの並べ方の小さなずれを直す)
            if not grid17 and lo is not None and lo[..., 3].max() > .2:
                dk_ = (1 - ref.rgb @ np.array([.299, .587, .114], np.float32)) * ref.rgba[..., 3]
                # シートで下まぶたの線が上すぎる(黒目を横切る)時は、黒目の下の端まで下ろす。下まぶたは黒目の下に来るはず
                ys_l, _ = np.nonzero(lo[..., 3] > .3); ys_i, _ = np.nonzero(ir[..., 3] > .5)
                if len(ys_l) and len(ys_i):
                    dn_ = int(round(np.percentile(ys_i, 99) - np.median(ys_l)))
                    if dn_ > 3: lo = np.roll(lo, dn_, 0); log.setdefault('下まぶたの線を黒目の下へ', {})[side] = dn_
                la_ = lo[..., 3]; best_ = (float((la_ * dk_).sum()), 0)
                for dy_ in range(-4, 5):
                    if dy_ == 0: continue
                    sc_ = float((np.roll(la_, dy_, 0) * dk_).sum())
                    if sc_ > best_[0] * 1.02: best_ = max(best_, (sc_, dy_))
                if best_[1]:
                    lo = np.roll(lo, best_[1], 0); log.setdefault('下まぶたの線を合わせた', {})[side] = best_[1]
            auto_w = None
            if EA['white']:
                auto_w, wrec = ldeye4.auto_white(ref, up, ir, lo, nasal=1 if side == 'L' else -1)
                eye_auto_log.setdefault('白目', {})[side] = wrec
                if auto_w is None:
                    nm_ = '画面左' if side == 'L' else '画面右'
                    if EA['four'] or not grid17 or not EA['fallback']:
                        problems.append(f'白目の自動生成({nm_}): 自動生成できず({wrec.get("理由")})。形だけの白目で代わりにしました')
                    else:
                        problems.append(f'白目の自動生成({nm_}): 自動生成できず({wrec.get("理由")})。白目の枠の絵を使いました')
            if auto_w is not None:
                import ldsplitface
                white = auto_w
                cur = ldsplitface.white_curve(white, ir)
                cur['auto_white'] = True
            elif grid17 and grid_whites[0 if side=='L' else 1] is not None:
                white = grid_whites[0 if side=='L' else 1]
                cur = ldsplitface.white_curve(white, ir)
            elif grid17:
                # 4枠の試験で白目を作れなかった目: まつ毛と黒目だけから形を作る(元絵の色は使わない)
                cur = L.eye_curves(up, ir, lo)
                white = L.make_white(up, cur, H, W, None, ir)
                cur = ldsplitface.white_curve(white, ir)
            else:
                cur = L.eye_curves(up, ir, lo)
                if spec.get('white_from_ref', True): cur = L.white_from_ref(cur, ref, up, ir)   # 白目の広さは、元の絵に合わせる
                if spec.get('fit_eye_corners', True) and spec.get('format') == 'v2' and '顔シート' in log:
                    up, cur, fit_info = L.fit_eye_corners(up, ir, lo, side, ref, cur)
                    if fit_info: log.setdefault('目頭と目尻をまつ毛に合わせた', {})[side] = fit_info
                ixs_ = np.nonzero((ir[..., 3] > .5).any(0))[0]
                cur, tinfo = L.taper_ends(cur, W, iris_x=(ixs_.min(), ixs_.max()) if len(ixs_) else None)                                          # 端で白目が縦に切れないように、細く閉じて延ばす
                if tinfo: log.setdefault('白目の端を延ばした', {})[side] = tinfo
                cur = L.finish_eye_corners(L.smooth_lower(cur))                                                   # 白目の下の線のギザギザ・とんがりをならす
                if spec.get('lower_from_ref', True):     # 下まぶたの線は、元の絵に描いてあればそれを使う(シートの線は位置や形が元絵と違うことが多い)
                    lo_r, linfo = L.lower_from_ref(ref, cur, ir, up, lc)
                    log.setdefault('下まぶたの線を元絵から', {})[side] = linfo
                    if lo_r is not None: lo = lo_r
            parts['eye_iris_' + side] = ir; parts['eye_lash_' + side] = up
            if lo is not None and lo[..., 3].max() > .2: parts['eye_lower_' + side] = lo
            parts['eye_white_' + side] = white if (grid17 or auto_w is not None) else L.make_white(up, cur, H, W, ref if spec.get('white_from_ref', True) else None, ir)
            if 'xa0' in cur:          # Unity に渡す目頭・目じり(閉じる線の端・跳ねを回す中心)は、延ばす前の位置。白目の先は xa_tip/xb_tip
                cur = dict(cur, xa_tip=cur['xa'], xb_tip=cur['xb'], xa=cur['xa0'], xb=cur['xb0'])
            if spec.get('shadows', True) and cur.get('white_mask') is not None:     # まつ毛の下の、白目の影(R00 から測る)
                wv = cur['white_mask'] & ~(ir[..., 3] > .3) & ~(up[..., 3] > .2)
                m_ = ldshadow.measure(ref, up[..., 3], wv, 'lash', max_d=12, log=log, name='まつ毛_' + side)
                sh_ = ldshadow.make_layer(up[..., 3], m_, under=2, blur_x=1.0)
                wt = parts['eye_white_' + side]; a_ = sh_[..., 3:] * (wt[..., 3:] > 0)
                wt = wt.copy(); wt[..., :3] = ldshadow.multiply(wt[..., :3], sh_, (wt[..., 3] > 0).astype(np.float32)); parts['eye_white_' + side] = wt
            eye[side] = cur
        if brow_all is not None:
            for side, b in zip('LR', L.split_lr(brow_all, cx)):
                X = np.arange(W)[None, :]; sm = (X < cx) if side == 'L' else (X >= cx)
                if grid17:
                    br, cr = b, grid_folds[0 if side=='L' else 1]
                    if cr is not None and cr[...,3].max()<.2: cr = None
                else:
                    br, cr = L.split_brow_crease(b, thin9 * sm, lc)
                if EA['fold'] and 'eye_lash_' + side in parts:
                    hair_ = [parts[n_][..., 3] for n_ in parts if n_.startswith(('hair_front', 'hair_side'))]   # 前髪・横髪の筋を二重に拾わない
                    cr, frec = ldeye4.auto_fold(ref, parts['eye_lash_' + side], br, lc, np.maximum.reduce(hair_) if hair_ else None)
                    eye_auto_log.setdefault('二重', {})[side] = frec
                if br is not None: parts['brow_' + side] = br
                if cr is not None and spec.get('crease', True): parts['eye_crease_' + side] = cr
        for side, cr_ in (crease_extra if iris is not None and lash_all is not None and not EA['four'] else {}).items():
            if spec.get('crease', True): parts['eye_crease_' + side] = L.over(parts['eye_crease_' + side], cr_) if 'eye_crease_' + side in parts else cr_
    if grid17 and len(eye)!=2:
        raise SystemExit('F01の17枠から両目を取り出せません。前の合成とUnity出力を保持します。')
    if EA['closed'] and len(eye) == 2:
        # 閉じ線を、開いた目の形(白目の上下の縁と目頭・目尻)から作る。閉じ目の枠の絵は使わない
        import ldsplitface
        sheet_ = log.setdefault('顔シート', {})
        before_ = dict(sheet_.get('閉じ線') or {})
        if before_: eye_auto_log['閉じ線_入力の枠'] = before_
        auto_c = {}
        for sd in 'LR':
            st_ = ldeye4.auto_closed(parts['eye_lash_' + sd], parts['eye_white_' + sd], parts['eye_iris_' + sd]) if 'eye_white_' + sd in parts else None
            if st_: auto_c[sd] = st_
        sheet_['閉じ線'] = auto_c
        eye_auto_log['閉じ線'] = auto_c
        sheet_.setdefault('元絵の両眼軸', None)
    if grid17 or (EA['closed'] and len(eye) == 2):
        import ldsplitface
        log['顔シート'].setdefault('閉じ線', {}); log['顔シート'].setdefault('元絵の両眼軸', None)
        ldsplitface.fit_blink(eye,log['顔シート'])
    if f01 and not eye:
        raise SystemExit('F01から目を取り出せませんでした。上段はまつ毛・瞳・瞳・まつ毛です。前の合成とUnity出力は保持します。')
    # ---- 口
    mouth = {}
    eye_bottom = max((float(np.nanmax(e['lo'][e['xa']:e['xb'] + 1])) for e in eye.values()), default=None)
    fwm = fb[2] - fb[0]; fbm = (int(fb[0] + .3 * fwm), fb[1], int(fb[2] - .3 * fwm), fb[3])   # 口は顔のまん中だけで探す(マイクや髪の線を拾わない)
    # 口を探す高さ: 下まぶた〜あご先の 45〜95%(顔の土台は頭の上まであるので、その高さでは決めない。鼻を口と間違えない)
    chin_ = float(np.nonzero((parts['face_base'][..., 3] > .5)[:, int((fb[0] + fb[2]) / 2)])[0].max())
    if eye_bottom is not None: ml = L.find_mouth_line(ref, (fbm[0], int(eye_bottom), fbm[2], int(chin_)), None, (.45, .95))
    else: ml = L.find_mouth_line(ref, fbm, None)
    if not ml['found']: problems.append('元絵の口の線が見つからず、顔の比率から口の位置を推定しました(確認してください)')
    r = (fb[2] - fb[0]) / L.OPENEKO_FACE_W * spec.get('mouth_scale', 1.0)
    mouth['mouth_closed'] = L.curve_mouth(ml, H, W)
    mouth['mouth_smile'] = L.curve_mouth(ml, H, W, corner=3 * r)
    mouth['mouth_flat'] = L.curve_mouth(ml, H, W, corner=-4 * r)
    mouth['mouth_frown'] = L.curve_mouth(ml, H, W, corner=-9 * r, sag_add=-2 * r)
    for shape in ('omega', 'chevron', 'smirk'):
        mouth['mouth_' + shape] = L.curve_mouth(ml, H, W, shape=shape)
    fs = rawf(cdir, 'R10')
    if fs:
        sheet = L.key(fs[0], *Image.open(fs[0]).size, start=8, width=110, solid_th=0.97, strong_despill=True)
        shapes = ldsplitface.mouths(sheet) if grid17 else L.split_mouth_sheet(sheet)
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
    face_before_ext = parts.get('face_base')
    # ---- 顔の土台を、額の上(髪の下)まで肌色で広げる(前髪のすき間に、何も無い所が出ないように)
    if spec.get('format') == 'v2' and 'face_base' in parts:
        fbm = parts['face_base'][..., 3] > .5
        face_before_ext = parts['face_base'].copy()                # 前髪を分ける時は、広げる前の顔で切り口を決める
        hairs = [parts[n][..., 3] for n in ('hair_front',) if n in parts]   # 額は前髪の下だけ広げる(後ろ髪の上に肌が出ないように)
        if hairs and fbm.any():
            hm = np.maximum.reduce(hairs) > .5
            # 前髪の外形の内側(毛束の間のすき間・穴も含める)。外(後ろ髪だけの頭のてっぺん)には出さない
            from scipy import ndimage as ndi_
            hm = cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)).astype(bool)
            hm = ndi_.binary_fill_holes(hm)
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
                # 前髪の中央の開口と元の額の間に閉じた穴が残ると、後ろ髪が透ける。
                gap = ndi_.binary_fill_holes(fbm | add) & ~(fbm | add)
                gap[int(fy0 + .35 * (ys_.max() - fy0)):] = False
                add |= gap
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
    # ---- 顔の土台: 型(オペねこ)のほおのハイライト(白い光)は消す。目を閉じた時、目じりの横に白く残るため
    if spec.get('format') == 'v2' and 'face_base' in parts:
        fb_ = parts['face_base']; inner_ = cv2.erode((fb_[..., 3] > .9).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
        lumf = fb_[..., :3] @ np.array([.299, .587, .114], np.float32)
        base_l = float(np.median(lumf[inner_])); sat_ = fb_[..., :3].max(2) - fb_[..., :3].min(2)
        hi_ = inner_ & (lumf > base_l + .025) & (sat_ < np.median(sat_[inner_]) * .85)
        # 鼻(目の下〜口の上の、顔のまん中の帯)の光と線は残す。白い光で描かれた鼻まで消えないように
        if eye_bottom is not None and ml.get('found'):
            fwn = fb[2] - fb[0]; ncx = (ml['x0'] + ml['x1']) / 2
            nose_ = np.zeros_like(hi_); nose_[int(eye_bottom):int(min(ml['yl'], ml['yr']) - 2), int(ncx - NOSE_BAND * fwn):int(ncx + NOSE_BAND * fwn) + 1] = True
            nose_ = cv2.dilate(nose_.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)   # 光を広げて消す幅(9)の分も守る
            log['顔の土台の鼻を守った画素'] = int((hi_ & nose_).sum()); hi_ &= ~nose_
        if hi_.any():
            sk_ = np.median(fb_[..., :3][inner_ & (np.abs(lumf - base_l) < .02)], 0)
            hi2_ = cv2.dilate(hi_.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)          # 光の縁(輪)まで含める
            w_ = np.clip(cv2.GaussianBlur(hi2_.astype(np.float32), (0, 0), 2.5) * 1.5, 0, 1) * inner_
            blur_ = cv2.GaussianBlur(np.where(hi2_[..., None], sk_, fb_[..., :3]).astype(np.float32), (0, 0), 6)   # 周りの肌(色むらごと)
            sk_ = blur_
            fb_ = fb_.copy(); fb_[..., :3] = fb_[..., :3] * (1 - w_[..., None]) + sk_ * w_[..., None]; parts['face_base'] = fb_
            log['顔の土台のハイライトを消した画素'] = int(hi_.sum())
    # H01 の前髪にボブの後ろ側まで描かれている場合。額の前髪は残し、
    # 耳から下の重複部分を R04 に重ねる。髪を分割して支点・影を決める前に行う。
    if (spec.get('front_includes_back', False) and not MAPPED and 'hair_front' in parts
            and 'hair_back' in parts and eye and not L.raw_files(P(cdir, 'gemini'), 'R05')):
        eye_y = float(np.mean([e['icy'] for e in eye.values()]))
        depth = max(1., chin_ - eye_y)
        y0, y1 = eye_y + .10 * depth, eye_y + .30 * depth
        blend = np.clip((np.arange(H, dtype=np.float32)[:, None] - y0) / (y1 - y0), 0, 1)
        front = parts['hair_front']
        back = parts['hair_back']
        # 元絵の内側では、R04 だけだと欠ける外縁も補う。移す前の合成アルファを保つ。
        front_a = front[..., 3]
        back_a = back[..., 3]
        w_back = blend * front_a
        front_a *= 1 - blend
        transfer = w_back / np.maximum(1 - front_a, 1e-6)
        back_a += transfer * (1 - back_a) * ref.opaque
        weight = np.where(ref.opaque, transfer / np.maximum(back_a, 1e-6), w_back)
        back[..., :3] += weight[..., None] * (front[..., :3] - back[..., :3])
        log['前髪に含まれた後ろ髪'] = dict(切替開始y=round(y0), 切替終了y=round(y1),
                                    後ろに移した画素=int(((w_back > .5) & (back[..., 3] > .5)).sum()))
    # 翼の除去で肩の高さが変わるとH01の候補も変わる。
    # 一致の低い後ろ髪が外へ大きく出た場合に限り、背景への張り出しを抑える。
    pick=log.get('髪の配置の選択',{}).get('後ろ髪',{}).get('採用',{})
    if (grouped and 'hair_back' in parts and not L.raw_files(P(cdir,'gemini'),'R04')
            and pick.get('一致',1)<.55 and pick.get('はみ出し',0)>.005*ref.opaque.sum()):
        back=parts['hair_back']
        radius=max(1,round(min(W,H)*.002))
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
        visible=cv2.morphologyEx(ref.rgba[...,3],cv2.MORPH_CLOSE,kernel)
        bound=cv2.GaussianBlur(visible,(0,0),max(.6,radius*.45))
        clipped=np.minimum(back[...,3],bound)
        log['後ろ髪の背景はみ出し補正']=int(((back[...,3]>.5)&(clipped<=.5)).sum())
        back[...,3]=clipped
    # 毛束の境目・支点は従来の透明度で測る。縁の減衰率だけを控えて分割後に適用する。
    hair_edges = {}
    for n in parts:
        if n.startswith(('hair_front', 'hair_side_', 'hair_back')):
            original = parts[n][..., 3]
            finish_edge(n)
            alpha = parts[n][..., 3]
            idx = np.nonzero(alpha < original)
            hair_edges[n] = (idx, alpha[idx] / original[idx])
            alpha[idx] = original[idx]
    # ---- 前髪を分ける
    omitted_front = set()
    rig = dict(hair=[], ears=[], chest=None, canvas=[W, H])
    if 'hair_front' in parts:
        base, chunks, fi = L.split_front(parts['hair_front'], face_before_ext if face_before_ext is not None else parts['face_base'])
        if (eye and spec.get('format') == 'v2' and spec.get('auto_shoulder_hair', True)
                and 'front_includes_back' not in spec and '髪シート' in log
                and not L.raw_files(P(cdir, 'gemini'), 'R05')):
            eye_y = float(np.mean([e['icy'] for e in eye.values()]))
            omitted_front = L.filter_shoulder_hair(base, chunks, parts, ref, eye_y, chin_, log, problems)
        parts['hair_front_base'] = base; del parts['hair_front']
        bx0, by0, bx1, by1 = fi['front_box']
        # 前髪の土台(地肌に近い所)は、揺れの一覧に入れない(0 でも動くため)。頭と一緒に動くだけ
        for k, c in enumerate(chunks):
            if k in omitted_front: continue
            n = f'hair_front_{k + 1}'; parts[n] = c['layer']
            rig['hair'].append(dict(name=n, pivot=list(c['pivot']), amb=2.6 if k in (0, len(chunks) - 1) else 2.0, grav=0.10,
                                    inertia=0.075 if k in (0, len(chunks) - 1) else 0.06, phase=round(0.4 + 1.25 * k, 2)))
        if omitted_front:
            chunks = [c for k, c in enumerate(chunks) if k not in omitted_front]
        log['前髪'] = dict(切り口y=fi['cutY'], 束の数=len(chunks))
        if omitted_front: log['前髪']['重複で除外'] = [i + 1 for i in sorted(omitted_front)]
        # 横髪の中の、前髪と同じ絵の所は消す(同じ毛束が2枚あると、別々に揺れて「下にもう1枚ある」ように見える)
        fr_l = [parts['hair_front_base']] + [c['layer'] for c in chunks]
        fa_ = np.maximum.reduce([x[..., 3] for x in fr_l])
        fc_ = sum(x[..., :3] * x[..., 3:] for x in fr_l) / np.maximum(sum(x[..., 3:] for x in fr_l), 1e-6)
        dup_log = {}
        for sn in ('hair_side_L', 'hair_side_R'):
            if sn not in parts or not spec.get('side_hair_dedup', False): continue   # 既定はしない(削ると、前髪が揺れた時に横髪の欠けが見える)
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
            parts['face_base'] = ldformat.hair_shadow(parts['face_base'], [parts['hair_front_base']] + ([] if spec.get('shadows', True) else [c['layer'] for c in chunks]), spec.get('hair_shadow', .22))
        if fi['count'] == 0: problems.append('前髪: 毛束に分かれませんでした(切り口の下に肌のすき間が無い)。前髪は固まりで揺れます')
        root_y = by0 + 0.45 * (by1 - by0)
    else:
        root_y = fb[1] + 0.3 * (fb[3] - fb[1])
    # ---- 後ろ髪: 上(頭のまわり)は動かさない土台。あごの高さより下(毛先)を左右に分けて、切り口を根元にしなる
    if 'hair_back' in parts and spec.get('back_split', True):
        hb = parts['hair_back']; Ab = hb[..., 3]; Yb = np.arange(H)[:, None]
        fcol_ = np.nonzero((parts['face_base'][..., 3] > .5)[:, int(cx)])[0]
        chinB = int(fcol_.max()) if len(fcol_) else int(fb[3])
        eyeB = float(np.mean([e_['icy'] for e_ in eye.values()])) if eye else chinB - .45 * (fb[3] - fb[1])
        cutB = int(eyeB + .5 * (chinB - eyeB))          # 目とあごの中間: ここから下は、頭の丸みから離れて垂れる
        lower = hb.copy(); lower[..., 3] = Ab * (Yb >= cutB) * np.clip((Yb - cutB) / 10.0, 0, 1)   # 上の端は 10px でなじませる(土台と重なる)
        if (lower[..., 3] > .5).sum() > 500:
            base_b = hb.copy(); base_b[..., 3] = Ab * (1 - np.clip((Yb - (cutB + 15)) / 30.0, 0, 1))
            lb, rb = L.split_lr(lower, cx)
            parts['hair_back'] = base_b; tips = []
            for nm_, ly_, ph_ in (('hair_back_L', lb, .3), ('hair_back_R', rb, 1.9)):
                a_ = ly_[..., 3] > .3
                if a_.sum() < 200: continue
                parts[nm_] = ly_; r_ = a_[cutB:cutB + 25]; xs_ = np.nonzero(r_)[1]
                px_ = float(xs_.mean()) if len(xs_) else float(np.nonzero(a_)[1].mean())
                rig['hair'].insert(0, dict(name=nm_, pivot=[px_, float(cutB)], amb=1.2, grav=0.40, inertia=0.03, phase=ph_)); tips.append(nm_)
            log['後ろ髪'] = dict(切り口y=cutB, 毛先=tips)
        else:
            rig['hair'].insert(0, dict(name='hair_back', pivot=None, amb=0.8, grav=0.30, inertia=0.025, phase=0.0))
    elif 'hair_back' in parts:
        rig['hair'].insert(0, dict(name='hair_back', pivot=None, amb=0.8, grav=0.30, inertia=0.025, phase=0.0))
    # ---- 横髪: 地肌についている上の方(目の高さまで)は動かさない土台。そこから下を、切り口を根元にしならせる(後ろ髪と同じ)
    eyeS = float(np.mean([e_['icy'] for e_ in eye.values()])) if eye else fb[1] + .45 * (fb[3] - fb[1])
    for side in ('L', 'R'):
        n = 'hair_side_' + side
        if n not in parts or not spec.get('side_split', True): continue
        hs_ = parts[n]; As_ = hs_[..., 3]; Ys_ = np.arange(H)[:, None]; ys_s = np.nonzero(As_ > .5)[0]
        if not len(ys_s): continue
        cutS = int(eyeS)
        if spec.get('side_split_at') == 'cheek':
            # 頬に沿う束は後ろ髪と同じ高さまで固定。短い束では毛先を残す。
            col = np.flatnonzero(parts['face_base'][:, int(cx), 3] > .5)
            chin = col[-1] if len(col) else fb[3]
            cutS = int(min((eyeS + chin) / 2, eyeS + max(0, ys_s.max() - eyeS) * .5))
        # 前髪との重複を除いた後、上端が目より低くても頬にかかる分は固定する。
        if ys_s.min() > cutS - 10: continue
        low_ = hs_.copy(); low_[..., 3] = As_ * (Ys_ >= cutS) * np.clip((Ys_ - cutS) / 10.0, 0, 1)
        if (low_[..., 3] > .5).sum() < 300:
            if spec.get('side_split_at') == 'cheek':
                parts[n + '_root'] = parts.pop(n)
            continue
        top_ = hs_.copy(); top_[..., 3] = As_ * (1 - np.clip((Ys_ - (cutS + 15)) / 30.0, 0, 1))
        parts[n + '_root'] = top_; parts[n] = low_
        log.setdefault('横髪の根元', {})[side] = dict(切り口y=cutS)
    for side, ph in (('L', 1.3), ('R', 2.6)):
        n = 'hair_side_' + side
        if n in parts:
            a = parts[n][..., 3] > .5; ys, xs = np.nonzero(a)
            ry = max(float(root_y), float(ys.min()))           # 根元: 頭の上か、横髪の上の端(前髪と同じ所を消したあとは、髪飾りの上)
            sel = ys < ry + 12
            rig['hair'].append(dict(name=n, pivot=[float(xs[sel].mean() if sel.any() else xs.mean()), ry], amb=2.0, grav=0.45, inertia=0.05, phase=ph))
            if spec.get('side_split_at') == 'cheek' and n + '_root' in parts:
                rig['hair'][-1].update(amb=1.0, grav=.25, inertia=.025, swayScale=.5)
    for source, (idx, ratio) in hair_edges.items():
        for n, layer in parts.items():
            if n == source or n.startswith(source + '_'):
                layer[..., 3][idx] *= ratio
    # ---- 半透明のゴミ取り: 緑抜きのあとに残る、薄い(不透明度 0.35 未満)画素で、しっかりした所から 3px より離れた物は消す。
    #      くり抜き・切り口の縁に薄い黒い線として残り、重ねた時や揺れた時に細い線に見えるため(帽子のくり抜きで見つかった)
    acc_parts = set(sum([names for _, names in accs], [])) | {n_ + '_back' for _, names in accs for n_ in names}
    for n in [n for n in parts if n in acc_parts]:      # 髪は、切り口をなじませる薄い所(わざと作った)があるので対象にしない
        a_ = parts[n][..., 3]; solid = cv2.dilate((a_ > .5).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
        faint = (a_ > .01) & (a_ < .35) & ~solid
        if faint.any():
            x_ = parts[n].copy(); x_[..., 3] *= ~faint; parts[n] = x_; log.setdefault('薄いゴミを消した', {})[n] = int(faint.sum())
    # ---- 描画順(帽子枠は、元絵に一番近くなる場所を選ぶ)
    order = {}
    for n in parts:
        if n in ('hair_back', 'neck', 'body', 'face_base', 'hair_front_base'): order[n] = ORDER[n]
        elif n.startswith('hair_back_'): order[n] = ORDER['hair_back'] + .5      # 後ろ髪の毛先は、土台のすぐ上
        elif n.endswith('_back') and n[:-5] in [a_['part'] for a_ in spec.get('accessories', [])]: order[n] = ORDER['hair_back'] - 1   # 帽子の奥: 後ろ髪よりさらに奥
        elif n.startswith('hair_side'): order[n] = ORDER['hair_side'] - (.2 if n.endswith('_root') else 0)   # 根元(動かない)は、揺れる横髪のすぐ下
        elif n.startswith('hair_front_'): order[n] = ORDER['hair_front_chunk']
        elif n.startswith('eye_'): order[n] = ORDER['eye_' + n.split('_')[1]]
        elif n.startswith('brow_'): order[n] = ORDER['brow']
        elif n in ORDER: order[n] = ORDER[n]
        elif n.startswith('sway_'): order[n] = ORDER['sway']
    shadow_recv = {}                                   # 影の層の名前 → 受ける物の名前
    def composite(extra=None, skip=()):
        o = order.copy(); o.update(extra or {})
        c = np.zeros((H, W, 4), np.float32)
        for n in sorted((n for n in o if n in parts and n not in skip), key=lambda n: o[n]):
            if n in shadow_recv: c = np.concatenate([ldshadow.multiply(c[..., :3], parts[n], parts[shadow_recv[n]][..., 3]), c[..., 3:]], 2)   # 影は掛け算(受ける物の形の中だけ)
            else: c = L.over(c, parts[n])
        if 'mouth_closed' in mouth and 'mouth' not in skip: c = L.over(c, mouth['mouth_closed']) if True else c
        return c
    for a, names in accs:
        if a['part']=='wings':
            for n in names: order[n]=ORDER['hair_back']-2
            log[a['label']+'の描画順']=dict(場所='背中・後ろ髪の奥')
            continue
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
    # ---- 落ち影: 影を落とす物と一緒に動く層(Unity では、受ける物の形の中だけに出る)。受ける物の、元の絵の影は消す
    rig['shadows'] = []
    if spec.get('shadows', True):
        lum_ = ref.rgb @ ldshadow.LUMA
        skin_like = ref.opaque & (ref.rgb[..., 0] > ref.rgb[..., 2] + .04) & (lum_ > .35)
        def cover(names):
            m = np.zeros((H, W), bool)
            for n in names:
                if n in parts: m |= parts[n][..., 3] > .3
            return m
        def add_shadow(name, caster, receiver, kind, recv_vis, caster_a=None, max_d=40):
            ca = parts[caster][..., 3] if caster_a is None else caster_a
            m_ = ldshadow.measure(ref, ca, recv_vis, kind, max_d=max_d, log=log, name=name)
            parts[name] = ldshadow.make_layer(parts[caster][..., 3], m_)
            order[name] = order[receiver] + .5; shadow_recv[name] = receiver
            rig['shadows'].append(dict(name=name, caster=caster, receiver=receiver, kind=kind))
            return m_
        # スカート → 脚
        if 'sway_skirt' in parts and 'body' in parts:
            vis = skin_like & (parts['body'][..., 3] > .5) & ~cover(['sway_skirt', 'body_front'])
            # 縦のスリットを裾として扱うと、脚に沿って偽の斜線ができる。
            # 測定と描画の両方から開口を外し、通常の裾の下だけに影を残す。
            if slit_columns is not None:
                vis[:,slit_columns] = False
            add_shadow('shadow_skirt', 'sway_skirt', 'body', 'skirt', vis)
            if slit_columns is not None:
                parts['shadow_skirt'][:,slit_columns,3] = 0
        # あご → 首(首は、元の絵のあごの影を消して、明るい色にそろえる)
        if 'neck' in parts and 'face_base' in parts:
            vis = skin_like & (parts['neck'][..., 3] > .5) & ~cover(['face_base', 'body', 'hair_side_L', 'hair_side_R'])
            m_ = add_shadow('shadow_chin', 'face_base', 'neck', 'chin', vis, max_d=30)
            parts['neck'] = ldshadow.flatten(parts['neck'], vis, m_['lit'])
        # 前髪の束 → 額(束ごとに。土台の影は、顔の土台に焼き込み済み)
        fr_ = [n for n in parts if n.startswith('hair_front_') and n != 'hair_front_base']
        if fr_ and 'face_base' in parts:
            allc = np.maximum.reduce([parts[n][..., 3] for n in fr_ + ['hair_front_base']])
            vis = skin_like & (parts['face_base'][..., 3] > .5) & ~cover(fr_ + ['hair_front_base', 'hair_side_L', 'hair_side_R'] + [n for n in parts if n.startswith(('eye_', 'brow_'))])
            m_ = ldshadow.measure(ref, allc, vis, 'hair', max_d=24, log=log, name='前髪')
            for n in fr_:
                nm = 'shadow_' + n
                parts[nm] = ldshadow.make_layer(parts[n][..., 3], m_); order[nm] = order['face_base'] + .5; shadow_recv[nm] = 'face_base'
                rig['shadows'].append(dict(name=nm, caster=n, receiver='face_base', kind='hair'))
        # 帽子の手前 → 前髪の土台(帽子のつばの下の影。強さ・幅は元絵のつばの下の髪から測る。帽子と一緒に動く)
        for _, names in accs:
            for n in names:
                if n + '_back' in parts and 'hair_front_base' in parts and not L.raw_files(P(cdir, 'gemini'), 'R05'):   # 前髪を立ち絵の編集で頼んだ時は、帽子の影が前髪に入っているので足さない
                    vis = (parts['hair_front_base'][..., 3] > .5) & ref.opaque & ~cover([n] + fr_)
                    add_shadow('shadow_' + n, n, 'hair_front_base', 'hair', vis, max_d=24)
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
        rig['sway'].append(dict(name=n_, anchor=[(b[0] + b[2]) / 2, s_.get('anchor_y', ay)], length=hgt, kind=s_.get('part'),
                                amp=s_.get('amp', 2.5 if s_.get('part') == 'skirt' else 4.0)))
    # ---- 確認: 全部重ねて元絵と比べる
    if grouped:
        # 分離後の透明域に以前のスカート色が残るとUnityの補間でにじむ。
        for n in ('body','body_front'):
            if n in parts:
                parts[n][parts[n][...,3]<=0,:3]=0
    # ---- 手で直した補正(corrections.json。素材とは別に保存。組み立て直しても残る)
    import ldfix
    ldfix.apply(cdir, parts, order, log, problems)
    # ---- PSD で直した層(手直し/。ldpsd.py import が置く)に差し替える。無ければ何もしない
    import ldpsd
    edits = ldpsd.load_edits(cdir)
    if edits:
        rec = log['手直しした層'] = dict(差し替えた層=[], 今回の出力に無い層=[])
        for n, x in edits.items():
            to = parts if n in parts else mouth if n in mouth else None
            if to is None or x.shape != to[n].shape: rec['今回の出力に無い層'].append(n); continue
            to[n] = x; rec['差し替えた層'].append(n)
        if rec['今回の出力に無い層']: problems.append('手直し: 今回の出力に無い(または大きさの違う)層があります(絵は残しています): ' + '、'.join(rec['今回の出力に無い層']))
    if grid17 and len(eye) == 2:
        # 白目・黒目を手で直した時は、直した後の絵から白目の上下のカーブと閉じ目の線を作り直す(Unity の白目の形・まばたき・視線の幅が直した絵に合うように)
        fixed_ = set((log.get('手の補正') or {}).get('かけた層') or []) | set((log.get('手直しした層') or {}).get('差し替えた層') or [])
        redo_ = [sd for sd in 'LR' if {'eye_white_' + sd, 'eye_iris_' + sd} & fixed_ and 'eye_white_' + sd in parts and 'eye_iris_' + sd in parts]
        if redo_:
            for sd in redo_:
                eye[sd] = ldsplitface.white_curve(parts['eye_white_' + sd], parts['eye_iris_' + sd])
            ldsplitface.fit_blink(eye, log['顔シート'])
            log.setdefault('手の補正', {})['白目とまばたきを作り直した目'] = redo_
    bad_parts = [n for n, x in parts.items() if not np.isfinite(x).all()]
    if bad_parts:   # 一つの層の NaN で合成全体が消え、採点が nan になるのを防ぐ
        problems.append('数値が壊れた層を0で埋めました: ' + '、'.join(bad_parts))
        for n in bad_parts: parts[n] = np.nan_to_num(parts[n], nan=0.0, posinf=0.0, neginf=0.0)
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
    L.save_rgba(comp, P(out, 'check_合成.png'))   # 原寸の重ねた結果(比較ツール tools/hair_compare.py が読む)
    export_unity(out, parts, mouth, eye, order, rig, W, H)
    from autorig.build import generate
    generate(out, spec, log, problems)
    # 今回の出力に無い旧レイヤーだけを除く。書き出しの途中で前回の髪を失わないようにする。
    for folder in (full, P(out, 'unity', 'Parts')):
        for filename in os.listdir(folder):
            stem, ext = os.path.splitext(filename)
            if ext == '.png' and stem.startswith(('hair_front_', 'shadow_hair_front_', 'hair_back_', 'hair_side_')) and stem not in parts:
                os.remove(P(folder, filename))
    for name in ('skirt_inside', 'skirt_back'):
        if name in parts: continue
        for folder in (full, P(out, 'unity', 'Parts')):
            stale = P(folder, name + '.png')
            if os.path.isfile(stale): os.remove(stale)
    # 直前のビルドにあった除外束を次の install で再コピーしない。対象は out の生成物だけ。
    for side in ('L', 'R'):
        for suffix in ('', '_root'):
            name = 'hair_side_' + side + suffix
            if name in parts: continue
            for folder in (full, P(out, 'unity', 'Parts')):
                stale = P(folder, name + '.png')
                if os.path.isfile(stale): os.remove(stale)
    for k in omitted_front:
        for prefix in ('hair_front_', 'shadow_hair_front_'):
            for folder in (full, P(out, 'unity', 'Parts')):
                stale = P(folder, f'{prefix}{k + 1}.png')
                if os.path.isfile(stale): os.remove(stale)
    rep = report(spec, log, problems, summary, eye, ml, rig, time.time() - t0)
    import ldquality as quality
    from pathlib import Path
    try:
        result = quality.judge(quality.measure(cdir, summary['元絵と同じ色の割合']), quality.limits())
        rep = quality.record(Path(out), result, rep)
    except (OSError, ValueError, KeyError, IndexError, TypeError, cv2.error) as exc:
        # 検査だけが失敗してもUnity用出力を使えるようにし、以前の合格結果を残さない。
        error = f'部位別の検査ができませんでした（{exc}）'
        rep = rep.replace('## 要確認: なし', '## 要確認').replace('## 要確認', '## 要確認\n- '+error, 1)
        quality.save(Path(out)/'quality.json', {'error': error})
        quality.write(Path(out)/'report.md', rep)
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
HEAD_GROUPS = {}
def parent_of(n):
    """Unity でどの支点の子にするか: body / neck / head / face"""
    if n in ('body', 'body_front', 'forearm_L', 'forearm_R', 'skirt_inside', 'skirt_back', 'collar_back', 'shadow_skirt') or n.startswith('sway_'): return 'body'
    if n in ('wings','wings_L','wings_R','tails','third_eye','chains','swords'):return 'body'
    if n == 'shadow_chin': return 'face'
    if n == 'neck': return 'neck'
    if n == 'face_base' or n.startswith(('eye_', 'brow_', 'mouth')): return 'face'
    if n in HEAD_GROUPS: return 'head/' + HEAD_GROUPS[n]   # 帽子の手前と奥は、頭の下の1つのまとまり(まとめて消せる)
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
        items.append(dict(name=n, png=n, x=int(x0), y=int(y0), scale=1.0, flip=False, order=int(round(10 * (order_n if order_n is not None else order.get(n, 12)))), active=not n.startswith('shadow_'), parent=parent_of(n)))   # 影は「11 影」で切り抜きが付くまで出さない
    face = dict(eyes=[], brows=[])
    vcut_log = {}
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
        ta, tb = e.get('xa_tip', e['xa']), e.get('xb_tip', e['xb'])          # 白目を延ばした先まではカーブをそのまま。その外は端の値
        upx[:ta] = upx[ta]; upx[tb + 1:] = upx[tb]; lox[:ta] = lox[ta]; lox[tb + 1:] = lox[tb]
        # 白目が無い列もUnity用JSONには有限値を渡す。
        lox = np.maximum(np.where(np.isfinite(lox), lox, upx), upx + 1)
        Yb = np.arange(y1 - y0)[:, None]; Cv = (Yb > (upx[x0:x1] - y0)[None, :]) & (Yb < (lox[x0:x1] - y0)[None, :])
        tip_a, tip_b = e.get('xa_tip', e['xa']), e.get('xb_tip', e['xb']); Cv[:, :max(0, tip_a - x0)] = False; Cv[:, tip_b - x0 + 1:] = False
        if 'white' in ls: Cv &= ls['white'][y0:y1, x0:x1, 3] > .5          # 黒目が見えるのは、白目の絵の中だけ(Unity でも白目の形で切り抜く)
        base_v = float((ia & Cv).sum()); gmin, gmax = 0, 0
        if 'closed' in e:
            import ldsplitface, ldquality
            try: allowed_loss = ldquality.limits()['gaze']
            except (OSError, ValueError): allowed_loss = ldquality.DEFAULTS['gaze']
            gmin,gmax = ldsplitface.gaze_bounds(ia,Cv,allowed_loss)
        else:
            # 鼻の側(目頭は細く閉じる)は 8 割見えていればよい。外(目じりは縦に終わる)は 95% 見えている所まで
            th_p, th_m = (.8, .95) if side == 'L' else (.95, .8)        # 左目は +x が鼻の側、右目は -x が鼻の側
            for dx in range(1, 16):
                if float((np.roll(ia, dx, 1) & Cv).sum()) >= th_p * base_v: gmax = dx
                else: break
            for dx in range(1, 16):
                if float((np.roll(ia, -dx, 1) & Cv).sum()) >= th_m * base_v: gmin = -dx
                else: break
        if e.get('auto_white'):
            # 白目の自動生成: 視線を動かした時、黒目が白目の端や目頭・目尻の端で縦にまっすぐ切られる所までは動かさない。
            # まぶたの曲線で隠れるのは自然なので数えない。まぶたの間なのに隠れる画素(白目の端・端の列で切られる)だけを数え、3px まで許す
            Cx = (Yb > (upx[x0:x1] - y0)[None, :]) & (Yb < (lox[x0:x1] - y0)[None, :])
            def vcut(dx): return int((np.roll(ia, dx, 1) & Cx & ~Cv).sum())
            v0 = vcut(0); cut_ok = v0 + 3
            while gmax > 0 and vcut(gmax) > cut_ok: gmax -= 1
            while gmin < 0 and vcut(gmin) > cut_ok: gmin += 1
            vcut_log[side] = dict(視線の範囲=[gmin, gmax], 正面で端に切られるpx=v0)
        face['eyes'].append(dict(name=side, x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0), gazeMinX=gmin, gazeMaxX=gmax,
                                 up=[round(float(v - y0), 2) for v in upx[x0:x1]], lo=[round(float(v - y0), 2) for v in lox[x0:x1]],
                                 xa=int(e['xa'] - x0), xb=int(e['xb'] - x0), layers=list(ls), irisX=round(float(ix.mean()), 2), irisY=round(float(iy.mean()), 2)))
        if 'closed' in e:
            face['eyes'][-1]['closed']=[round(float(v-y0),2) for v in e['closed'][x0:x1]]
    # 黒目の動く範囲は、両目でそろえる(鼻の側へ・外へ、それぞれ両目の小さい方)。寄り目の量が左右でずれないように
    if len(face['eyes']) == 2:
        eL = [e for e in face['eyes'] if e['name'] == 'L'][0]; eR = [e for e in face['eyes'] if e['name'] == 'R'][0]
        if 'closed' in eL and 'closed' in eR:
            # 左右の視線を同じ方向に同量ずらす。斜め顔の左右差を保つ。
            for key,combine in [('gazeMinX',max),('gazeMaxX',min)]:
                eL[key]=eR[key]=combine(eL[key],eR[key])
        else:
            inw = min(eL['gazeMaxX'], -eR['gazeMinX']); outw = min(-eL['gazeMinX'], eR['gazeMaxX'])
            eL['gazeMaxX'], eL['gazeMinX'] = inw, -outw; eR['gazeMinX'], eR['gazeMaxX'] = -inw, outw
    if vcut_log:   # 白目の自動生成の時だけ(従来の出力は変えない)
        json.dump(vcut_log, open(os.path.join(out, '目の自動生成_視線.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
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
        items.append(dict(name='mouth', png='mouth_closed', x=int(box[0]), y=int(box[1]), scale=1.0, flip=False, order=10 * ORDER['mouth'], active=True, parent='face'))
    # 前腕を左右独立に測れた場合だけ、Unity 用の剛体レイヤーに分ける。
    # 元絵との一致率を計る本体レイヤーは変更しない。
    from ldelbow import split as split_elbows
    waist = L.bbox(parts['sway_skirt'][..., 3], .5)[1] if 'sway_skirt' in parts else None
    separated = split_elbows(parts, waist, rig.get('chest'))
    if separated is not None:
        body, front, forearms, rig['elbows'] = separated
        export_parts = dict(parts, body=body, **forearms)
        if front is not None: export_parts['body_front'] = front
        # 腕の柔らかさは上腕の中央まで。肘より下は1枚のまま回転させる。
        if rig.get('chest'):
            top = L.bbox(body[..., 3], .5)[1]
            for e in rig['elbows']:
                side = e['name'][-1]
                ex, ey = e['pivot']
                y = int(top + .60 * (ey - top))
                row = np.flatnonzero(body[y, :, 3] > .5)
                width = np.count_nonzero(forearms[e['name']][ey, :, 3] > .5)
                x = (row[0] + .5 * width if side == 'L' else row[-1] - .5 * width) if row.size else ex
                rig['chest']['arm' + side] = [float(x), y]
            rig['chest']['note'] = '腕の目印は上腕。前腕は肘支点で回転。'
    else:
        rig['elbows'] = []
        export_parts = parts
    for stale in ('forearm_L', 'forearm_R'):
        stale_file = P(PD, stale + '.png')
        if not rig['elbows'] and os.path.exists(stale_file): os.remove(stale_file)
    # そのほかのパーツ
    for n, x in export_parts.items():
        if n.startswith('eye_') or n.startswith('brow_'): continue
        crop_save(n, x, order_n=12.1 if n.startswith('forearm_') else None)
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
    L_.append('- 肘の支点 ' + (' / '.join(e['name'] + ' ' + str(e['pivot']) for e in rig['elbows']) if rig.get('elbows') else 'なし（袖を独立して検出できないため分割を省略）'))
    L_ += ['', '確認画像: check_全体.png(左: 元絵 / 中: 重ねた結果 / 右: 黄色=何も無い所)、check_口.png']
    return '\n'.join(L_) + '\n'

# ================================================================ install
def cmd_install(cdir, project):
    spec = json.load(open(P(cdir, 'spec.json'), encoding='utf-8'))
    if L.raw_files(P(cdir, 'gemini'), 'F01'):
        with open(P(cdir, 'out', 'unity', 'Layout', 'ld_face.json'), encoding='utf-8') as f:
            face = json.load(f)
        if not face.get('eyes'):
            raise SystemExit('目が未検出のためUnityへのコピーを中止しました。F01の並びを確認し、③作るをやり直してください。')
    dst = P(project, 'Assets', 'LD', spec['name'])
    for sub in ('Parts', 'Layout'):
        os.makedirs(P(dst, sub), exist_ok=True)
        for f in os.listdir(P(cdir, 'out', 'unity', sub)): shutil.copy(P(cdir, 'out', 'unity', sub, f), P(dst, sub, f))
    print('コピーしました:', dst, '\nUnity で新規は「LD > 0 シーンを作る」の後、対象のシーンで「LD > 1〜11 一括セットアップ」を押してください。')

if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    c = sys.argv[1]
    if c == 'init': cmd_init(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif c == 'status': cmd_status(sys.argv[2])
    elif c == 'build':
        cmd_build(sys.argv[2])
        import eyemaker   # キャラメイクで作った目・眉・口・色があれば、組み立て直した物へ入れ直す(どこから build しても同じになるように)
        if eyemaker.enabled(sys.argv[2]):
            r = eyemaker.apply(sys.argv[2]); print('キャラメイク:', r.get('note') or ('入れた' if r.get('ok') else '入れなかった'))
        # 組み立て直した部品(キャラメイクの色も含む)を写して持つ全身リグの素材を、同じ絵に合わせ直す(rig/ がある時だけ)
        cd = sys.argv[2]
        if os.path.exists(os.path.join(cd, 'rig', 'rig.json')):
            import subprocess
            for args in ([sys.executable, os.path.abspath(__file__), 'rig', cd],) + (([sys.executable, '-m', 'rig.legs', cd],) if os.path.exists(os.path.join(cd, 'rig', 'generated', 'legs', 'legs.json')) else ()):
                q = subprocess.run(args, cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, encoding='utf-8', errors='replace')
                print('全身リグの素材:', (q.stdout + q.stderr).strip().splitlines()[-1] if (q.stdout + q.stderr).strip() else ('作り直した' if q.returncode == 0 else '作り直せなかった'))
    elif c == 'install':
        cmd_install(sys.argv[2], sys.argv[3])
        import subprocess      # 顔の向き(左右・上下)。絵1枚から作る。向きの違う絵があれば、その向きは絵の方を使う。作れなくても、ほかはそのまま使える
        q = subprocess.run([sys.executable, '-m', 'rig.onepic', os.path.abspath(sys.argv[2]), '--install', os.path.abspath(sys.argv[3])], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('顔の向き:', '入れました(Unity のメニュー LD > 17 か 18 で付きます)' if q.returncode == 0 else '作れませんでした(少し横を向く、今までの動きになります)。' + ((q.stdout + q.stderr).strip().splitlines() or [''])[-1])
    elif c == 'rig':
        from rig import store; store.main(sys.argv[2:])
    else: raise SystemExit(__doc__)
