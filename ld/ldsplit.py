# -*- coding: utf-8 -*-
"""枠割りシート: 顔・髪・C2 を、同じ仕組みで「先に枠と戻す位置を決めて」頼み、返ってきた絵を元の位置へ戻す。

考え方
  1. R00 の範囲(regions.json の box)ごとに、シートの上の枠を1つ決める。枠には R00 のその範囲を
     決まった倍率で貼っておく(ひな形)。どの枠が R00 のどこから来たか(戻す変換)は、頼む前に JSON に書く。
  2. Gemini には「枠の位置と大きさを変えずに、各枠を指定の部品だけにする / 描き替える」と頼む。
  3. 返ってきたシートは、枠ごとに切り出し、緑を抜き、記録した変換で R00 の座標へ戻す。
     R00 に見えている部品は、元絵の線に合うよう、近くだけ(倍率 0.9〜1.1・枠の 8% 以内)で微調整する。
  4. 欠品(枠が空)・枠越え(枠の外のすき間に絵がある)・混入(1枠に塊が多い)・大きなずれ を検査する。

前回の組み立て結果は使わない。キャラ専用の処理も持たない(範囲と、部品の性質 = 元絵に見えるか だけで動く)。

    python ldsplit.py make   <キャラ> face|hair|c2     … ひな形とレイアウト(sheets/<種類>.png / .json / 依頼文)を作る
    python ldsplit.py inspect <キャラ> face|hair|c2 <返ってきたシート>  … 検査だけ(split/<種類>/候補/<id>/ に書く。他は変えない)
    python ldsplit.py adopt   <キャラ> face|hair|c2 <候補id>           … 検査に通った候補を採用する(組み立てが使う)
    python ldsplit.py unadopt <キャラ> face|hair|c2                    … 採用をやめる
"""
import os, sys, json, math, time, shutil, tempfile, secrets
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ldlib as L
import ldregions

# 調整できる値
SHEET = dict(
    size=(1344, 768),      # シートの大きさ(Gemini の横長の出力に合わせる)
    gap=.06,               # 枠と枠のすき間(枠の幅に対する割合)。ここに絵が出たら「枠越え」
    fill=.78,              # 枠の中に R00 の範囲を貼る大きさ(枠に対する割合)。残りは部品がはみ出す余白
    green=(0, 255, 0),
)
REFINE = dict(scale=(.9, 1.1, .02), shift=.08, accept=.85,   # 微調整: 倍率の範囲・刻み、動かす上限(枠の幅に対する割合)、動かす条件(元の距離の何倍より良ければ)
              max_before=.08)   # 置いた位置での色の差がこれより大きい部品は、元絵と中身が違う(白目の黒目の後ろなど描き足しが多い)ので、色では合わせない
CHECK = dict(empty=.01, empty_px=60, spill_px=40, pieces=3, piece_share=.08, piece_frame=.01, move=.12, edge_touch=.15)   # 塊として数える大きさ: 一番大きな塊の 8% か、枠の 1% の小さい方


# ---------------------------------------------------------------- 枠の決め方(種類ごと)
FACE17 = [
    # (id, 範囲, 元絵に見えるか, 依頼の文)
    ('lash_L', 'eyeL', True, 'まつ毛と上まぶた・下まぶたの線だけを残す。黒目と白目は緑にする。瞳の外周線、虹彩の縁、ハイライトも完全に消す。上まつ毛につながる円や楕円を残さない'),
    ('white_L', 'eyeL', True, '白目だけを残す。黒目やまつ毛で隠れた所も白目でつなげて描く'),
    ('iris_L', 'eyeL', True, '黒目(瞳)だけを残す。まつ毛で隠れた上の部分も丸く描き足す'),
    ('iris_R', 'eyeR', True, '黒目(瞳)だけを残す。まつ毛で隠れた上の部分も丸く描き足す'),
    ('white_R', 'eyeR', True, '白目だけを残す。黒目やまつ毛で隠れた所も白目でつなげて描く'),
    ('lash_R', 'eyeR', True, 'まつ毛と上まぶた・下まぶたの線だけを残す。黒目と白目は緑にする。瞳の外周線、虹彩の縁、ハイライトも完全に消す。上まつ毛につながる円や楕円を残さない'),
    ('brow_L', 'browL', True, '眉だけを残す。前髪で隠れた所も眉の形で描き足す'),
    ('fold_L', 'eyeL', True, '二重の線だけを残す'),
    ('fold_R', 'eyeR', True, '二重の線だけを残す'),
    ('brow_R', 'browR', True, '眉だけを残す。前髪で隠れた所も眉の形で描き足す'),
    ('closed_L', 'eyeL', False, '同じ位置・同じ幅で、閉じた目のまつ毛の線に描き替える'),
    ('closed_R', 'eyeR', False, '同じ位置・同じ幅で、閉じた目のまつ毛の線に描き替える'),
    ('mouth_a', 'mouth', False, '同じ中心で、「あ」の口(大きく開く)に描き替える'),
    ('mouth_i', 'mouth', False, '同じ中心で、「い」の口(横に開く)に描き替える'),
    ('mouth_u', 'mouth', False, '同じ中心で、「う」の口(すぼめる)に描き替える'),
    ('mouth_o', 'mouth', False, '同じ中心で、「お」の口(縦に丸く開く)に描き替える'),
    ('mouth_smile', 'mouth', False, '同じ中心で、にっこり開いた口に描き替える'),
]
FACE17_ROWS = [6, 4, 2, 5]
# 4枠の顔シート(Duet_Eye4): 目は上まつ毛と黒目の4枠だけ。白目・二重・閉じ目は組み立てで元絵とこの4枠から作る。
# spec.json の "eye_auto": {"four": true} の時だけ使う(F17 の検査・採用の決まりは変えない)
FACE4_DROP = {'white_L', 'white_R', 'fold_L', 'fold_R', 'closed_L', 'closed_R'}
FACE4_ROWS = [4, 2, 5]
OPTIONAL = {'fold_L', 'fold_R'}     # 元の絵に無いことがある枠(空でも採用を止めない)
NO_REFINE = {'white_L', 'white_R'}  # 隠れた所を描き足す塗りの部品。元絵の色で位置を合わせると別の白い所へ動くので、枠の変換だけで戻す(F01 の固定17枠と同じ)
VERSION = dict(face='F17-v1', hair='H01-v1', c2='C2-v1', face4='F11-4枠-v1')    # シートの版(枠の並びと部品IDの組)。並びを変えたら上げる
# 採用を止める条件の目安
ADOPT = dict(aspect=.03,          # 縦横比の違い(これを超えたら止める)
             same_corr=.95,       # 枠の中身がひな形とこれ以上似ていて
             same_green=.02)      # 緑の広さもほとんど変わっていなければ「未編集」

HAIR_ASK = dict(hair_front='前髪だけを残す。おでこ・眉・目・飾りは緑にする。前髪の下に隠れた毛は描かない',
                hair_side_L='画面左の横髪だけを残す。顔・服・前髪は緑にする。肩や腕で隠れた毛先を描き足す',
                hair_side_R='画面右の横髪だけを残す。顔・服・前髪は緑にする。肩や腕で隠れた毛先を描き足す',
                hair_back='後ろ髪と頭頂だけを残す。顔・前髪・横髪・体・飾りで隠れた所を描き足す')


def face_four(spec):
    """spec.json の eye_auto で 4枠を選んでいるか"""
    ea = (spec or {}).get('eye_auto')
    return isinstance(ea, dict) and bool(ea.get('four'))


def cells_for(kind, regions, spec=None):
    """戻り値: [{id, label, src(R00 の箱), visible, ask}] と 段ごとの数"""
    R = {r['id']: r for r in regions}
    if kind == 'face':
        miss = [k for k in ('eyeL', 'eyeR', 'browL', 'browR', 'mouth') if k not in R]
        if miss: raise ValueError('顔の範囲が足りません: ' + '、'.join(miss))
        four = face_four(spec)
        out = []
        for cid, rid, vis, ask in FACE17:
            if four and cid in FACE4_DROP: continue
            b = list(R[rid]['box'])
            if cid.startswith('fold'):            # 二重: 目の上半分の少し上
                h = b[3] - b[1]; b = [b[0], b[1] - int(.25 * h), b[2], b[1] + int(.55 * h)]
            out.append(dict(id=cid, label=cid, src=b, visible=vis, ask=ask, region=rid, optional=cid in OPTIONAL, refine=cid not in NO_REFINE))
        return out, (FACE4_ROWS if four else FACE17_ROWS)
    if kind == 'hair':
        hs = [r for r in regions if r.get('group') == 'hair']
        out = [dict(id=r['id'], label=r.get('label', r['id']), src=list(r['box']), visible=True,
                    ask=r.get('ask') or HAIR_ASK.get(r['id'], (r.get('label') or r['id']) + 'だけを残す。隠れた所を描き足す'), region=r['id'],
                    root=r.get('root'), tip=r.get('tip'), front=r.get('front')) for r in hs]
        return out, None
    if kind == 'c2':
        cs = [r for r in regions if r.get('group') == 'c2']
        if not cs: raise ValueError('C2 の範囲がありません。画面の「範囲と枠」で、飾り・揺れものの範囲を足してください')
        out = [dict(id=r['id'], label=r.get('label', r['id']), src=list(r['box']), visible=True,
                    ask=r.get('ask') or ((r.get('label') or r['id']) + 'だけを残す。他の部品と重なって隠れた所は描き足す。他の部品は緑にする'),
                    region=r['id']) for r in cs]
        return out, None
    raise ValueError('種類は face / hair / c2')


def _grid(n, rows=None, W=1344, H=768):
    """枠の並び: rows を指定しなければ、枠がなるべく正方形に近くなる段数を選ぶ。戻り値: [(x0,y0,x1,y1)]"""
    if rows is None:
        best = None
        for r in range(1, n + 1):
            c = math.ceil(n / r); w, h = W / c, H / r; q = min(w, h) / max(w, h)
            if best is None or q > best[0]: best = (q, [c] * (r - 1) + [n - c * (r - 1)])
        rows = [x for x in best[1] if x > 0]
    out = []; rh = H / len(rows)
    for i, c in enumerate(rows):
        cw = W / max(rows)          # 枠の幅は一番多い段に合わせ、少ない段は中央に寄せる
        x_off = (W - cw * c) / 2
        for j in range(c):
            out.append((int(x_off + j * cw), int(i * rh), int(x_off + (j + 1) * cw), int((i + 1) * rh)))
    return out


def make(ref, cells, rows=None, size=None):
    """ひな形(緑の上に R00 の範囲を貼ったシート)と、戻すためのレイアウトを作る。"""
    W, H = size or SHEET['size']
    grid = _grid(len(cells), rows, W, H)
    sheet = np.zeros((H, W, 3), np.uint8) + np.array(SHEET['green'], np.uint8)
    rgba = ref.rgba
    lay = dict(size=[W, H], ref=[ref.W, ref.H], cells=[])
    for c, g in zip(cells, grid):
        gx0, gy0, gx1, gy1 = g; gw, gh = gx1 - gx0, gy1 - gy0
        m = SHEET['gap'] * gw / 2
        inner = (gx0 + m, gy0 + m, gx1 - m, gy1 - m)                     # 枠(この外側はすき間)
        x0, y0, x1, y1 = c['src']; sw, sh = max(1, x1 - x0), max(1, y1 - y0)
        s = SHEET['fill'] * min((inner[2] - inner[0]) / sw, (inner[3] - inner[1]) / sh)
        ox = (inner[0] + inner[2]) / 2 - s * (x0 + x1) / 2; oy = (inner[1] + inner[3]) / 2 - s * (y0 + y1) / 2
        # R00 → シート:  X = s*x + ox, Y = s*y + oy  (この枠の中だけ描く)
        M = np.float32([[s, 0, ox], [0, s, oy]])
        warp = cv2.warpAffine(rgba, M, (W, H), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        clip = np.zeros((H, W), bool)
        clip[int(s * y0 + oy):int(math.ceil(s * y1 + oy)), int(s * x0 + ox):int(math.ceil(s * x1 + ox))] = True
        a = warp[..., 3:4] * clip[..., None]
        sheet = (sheet * (1 - a) + np.clip(warp[..., :3], 0, 1) * 255 * a).astype(np.uint8)
        lay['cells'].append(dict(id=c['id'], part=c['id'], required=not c.get('optional'), label=c.get('label'), visible=c.get('visible', True), ask=c.get('ask'),
                                 region=c.get('region'), refine=c.get('refine', True), frame=[int(v) for v in inner], scale=float(s), offset=[float(ox), float(oy)],
                                 src=[int(v) for v in c['src']], expect_alpha=float(a.sum()),
                                 **{k: c[k] for k in ('root', 'tip', 'front') if c.get(k) is not None}))
    return sheet, lay


def guide(sheet, lay):
    """人が見て確かめる用: 枠と番号を描いたもの(Gemini には渡さない)"""
    g = sheet.copy()
    for i, c in enumerate(lay['cells']):
        x0, y0, x1, y1 = c['frame']
        cv2.rectangle(g, (x0, y0), (x1, y1), (255, 255, 255), 1)
        cv2.putText(g, f"{i + 1} {c['id']}", (x0 + 3, y0 + 14), cv2.FONT_HERSHEY_SIMPLEX, .45, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(g, f"{i + 1} {c['id']}", (x0 + 3, y0 + 14), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1, cv2.LINE_AA)
    return g


def prompt(lay, kind, display=''):
    W, H = lay['size']
    rows = sorted({c['frame'][1] for c in lay['cells']})
    lines = []
    for i, c in enumerate(lay['cells']):
        r = rows.index(c['frame'][1]) + 1
        col = sum(1 for d in lay['cells'] if d['frame'][1] == c['frame'][1] and d['frame'][0] <= c['frame'][0])
        lines.append(f"- {r}段目の左から{col}番目: {c['ask']}")
    what = dict(face='顔の部品', hair='髪', c2='飾り・揺れもの').get(kind, '部品')
    return (f"添付のシート({W}×{H})は、{display or 'キャラクター'}の{what}を枠ごとに並べたひな形です。\n"
            "各枠の絵の位置・大きさ・向きを変えずに、枠ごとに次のとおり編集した、同じ大きさの画像を1枚だけ返してください。\n"
            "枠の外(すき間)には何も描かない。部品が枠からはみ出さない。部品と部品をくっつけない。\n"
            "残さない所は、すべて純緑(#00FF00)一色。文字・番号・枠線・影・緑の反射は入れない。左右を反転しない。\n\n"
            + "\n".join(lines))


# ---------------------------------------------------------------- 返ってきたシートを戻す
def _key(img_rgb, strong=True):
    """緑を抜く(LD の通常の抜き方)。img_rgb: uint8
    一時ファイルは、呼ぶたびに別の一時フォルダー(OS の既定の場所)に作り、終わったら(失敗しても)消す。"""
    with tempfile.TemporaryDirectory(prefix='ldsplit_') as d:
        tmp = os.path.join(d, 'sheet.png')
        Image.fromarray(img_rgb).save(tmp)
        return L.key(tmp, img_rgb.shape[1], img_rgb.shape[0], strong_despill=strong)


def _refine(ref, layer, frame_w, scale):
    """R00 に見えている部品を、元絵の色に近くだけで合わせる(枠の中の描き方そのものを比べる)。戻り値: (層, 記録)
    外形の線ではなく中身の色で比べる: 部品の外形には、元絵では隠れていた所(描き足した所)の線が入るため。"""
    b = L.bbox(layer[..., 3], .5)
    if b is None: return layer, dict(微調整='絵が無い')
    x0, y0, x1, y1 = b; T = layer[y0:y1, x0:x1]
    if (T[..., 3] > .8).sum() < 50: return layer, dict(微調整='絵が少ないので無し')
    lim = max(2, int(REFINE['shift'] * frame_w / scale))
    lo, hi, st = REFINE['scale']
    H, W = ref.H, ref.W
    best = None; stay = None
    for s_ in np.round(np.arange(lo, hi + 1e-6, st), 3):
        t = cv2.resize(T, None, fx=s_, fy=s_, interpolation=cv2.INTER_AREA if s_ < 1 else cv2.INTER_LINEAR)
        m = np.ascontiguousarray((t[..., 3:] > .8).astype(np.float32).repeat(3, 2))
        if m.sum() < 150: continue
        # 中心を保ったまま倍率を変えた時の左上
        ex, ey = (x0 + x1) / 2 - t.shape[1] / 2, (y0 + y1) / 2 - t.shape[0] / 2
        rx0, ry0 = int(max(0, ex - lim)), int(max(0, ey - lim)); rx1, ry1 = int(min(W, ex + lim + t.shape[1] + 1)), int(min(H, ey + lim + t.shape[0] + 1))
        S = np.ascontiguousarray(ref.rgb[ry0:ry1, rx0:rx1])
        if S.shape[0] < t.shape[0] or S.shape[1] < t.shape[1]: continue
        r = cv2.matchTemplate(S, np.ascontiguousarray(t[..., :3]), cv2.TM_SQDIFF, mask=m) / m.sum()
        r[~np.isfinite(r)] = np.inf
        if abs(s_ - 1) < 1e-6:
            sx_, sy_ = int(round(ex)) - rx0, int(round(ey)) - ry0
            if 0 <= sy_ < r.shape[0] and 0 <= sx_ < r.shape[1]: stay = float(r[sy_, sx_])
        mn, _, ml, _ = cv2.minMaxLoc(r)
        if best is None or mn < best[0]: best = (float(mn), float(s_), rx0 + ml[0] - ex, ry0 + ml[1] - ey, t.shape)
    if best is None: return layer, dict(微調整='比べられない')
    v, s_, dx, dy, _ = best
    rec = dict(色の差_前=None if stay is None else round(stay, 4), 色の差_後=round(v, 4), 倍率=round(s_, 3), 移動=[int(round(dx)), int(round(dy))])
    if stay is not None and v > REFINE['accept'] * stay:
        rec['微調整'] = '動かさなかった(はっきり良くならない)'; return layer, rec
    if stay is not None and stay > REFINE['max_before']:
        rec['微調整'] = '動かさなかった(元絵と中身が違い、色では合わせられない)'; return layer, rec
    rec['微調整'] = '動かした'
    return L.apply_similarity(layer, s_, dx, dy, (x0 + x1) / 2, (y0 + y1) / 2), rec


def _same_as_template(raw, tmpl, frame):
    """枠の中が、ひな形から描き替えられていないか。戻り値: (未編集か, 似ている度合い, 緑の広さの変化)"""
    x0, y0, x1, y1 = frame
    a = raw[y0:y1, x0:x1].astype(np.float32); t = tmpl[y0:y1, x0:x1].astype(np.float32)
    g = lambda im: ((im[..., 1] > 200) & (im[..., 0] < 90) & (im[..., 2] < 90)).mean()
    dg = float(g(a) - g(t))
    av, tv = a.reshape(-1) - a.mean(), t.reshape(-1) - t.mean()
    den = float(np.sqrt((av * av).sum() * (tv * tv).sum()))
    corr = float((av * tv).sum() / den) if den > 0 else 1.0
    return corr > ADOPT['same_corr'] and abs(dg) < ADOPT['same_green'], round(corr, 3), round(dg, 3)


def unpack(sheet_path, lay, ref, refine=True, template=None, strong=True):
    """戻り値: (層の辞書 id→RGBA(R00 の大きさ), 記録, 問題のリスト, 採用を止める理由のリスト)
    template: ひな形の画像(uint8 RGB)。渡すと、描き替えられていない枠を見つける。"""
    W, H = lay['size']
    raw = np.array(Image.open(sheet_path).convert('RGB'))
    log = dict(返ってきた大きさ=list(raw.shape[1::-1])); problems = []; blocks = []
    if raw.shape[1] != W or raw.shape[0] != H:
        ra, la = raw.shape[1] / raw.shape[0], W / H
        if abs(ra / la - 1) > ADOPT['aspect']:
            m = f'縦横比が違います(返り {raw.shape[1]}×{raw.shape[0]}、ひな形 {W}×{H})。別の形式のシートか、ひな形と違う大きさで返っています'
            problems.append(m); blocks.append(m)
        raw = cv2.resize(raw, (W, H), interpolation=cv2.INTER_AREA)
    # 描き替えられていない枠(ひな形がそのまま返った、など)
    same = []
    if template is not None and template.shape[:2] == raw.shape[:2]:
        for c in lay['cells']:
            u, corr, dg = _same_as_template(raw, template, c['frame'])
            if u: same.append(c['id'])
        log['未編集の枠'] = same
        if same and len(same) == len(lay['cells']):
            m = 'ひな形がほとんどそのまま返っています(どの枠も描き替えられていません)'
            problems.append(m); blocks.append(m)
        elif same:
            req = [i for i in same if next(c for c in lay['cells'] if c['id'] == i).get('required', True)]
            m = '未編集: 枠「' + '、'.join(same) + '」がひな形のままです'
            problems.append(m)
            if req: blocks.append('未編集の必須の枠: ' + '、'.join(req))
    k = _key(raw, strong); A = k[..., 3]
    # 枠越え: どの枠にも入らない所(すき間)の絵
    inside = np.zeros((H, W), bool)
    for c in lay['cells']:
        x0, y0, x1, y1 = c['frame']; inside[y0:y1, x0:x1] = True
    spill = (A > .5) & ~inside
    if spill.sum() > CHECK['spill_px']:
        n, lab, st, _ = cv2.connectedComponentsWithStats(spill.astype(np.uint8))
        big = [i for i in range(1, n) if st[i, 4] > CHECK['spill_px'] / 2]
        where = []
        for i in big:
            cx_, cy_ = st[i, 0] + st[i, 2] / 2, st[i, 1] + st[i, 3] / 2
            near = min(lay['cells'], key=lambda c: abs((c['frame'][0] + c['frame'][2]) / 2 - cx_) + abs((c['frame'][1] + c['frame'][3]) / 2 - cy_))
            where.append(near['id'])
        problems.append('枠越え: 枠の外に絵があります(近くの枠: ' + '、'.join(sorted(set(where))) + ')')
        log['枠の外の画素'] = int(spill.sum())
    layers = {}; cells_log = {}
    for c in lay['cells']:
        x0, y0, x1, y1 = c['frame']; s = c['scale']; ox, oy = c['offset']
        sub = np.zeros_like(k); sub[y0:y1, x0:x1] = k[y0:y1, x0:x1]
        a = sub[..., 3]; mass = float(a.sum()); rec = dict(絵の量=round(mass / max(1., c['expect_alpha']), 3))
        if mass < CHECK['empty'] * max(1., c['expect_alpha']) and (a > .5).sum() < CHECK['empty_px']:   # 細い眉など、範囲に比べて小さいだけの部品は空としない
            if c.get('required', True):
                m = f"欠品: 必須の枠「{c['id']}」が空です"; problems.append(m); blocks.append(m)
            else:
                problems.append(f"空の任意枠: 枠「{c['id']}」は空でした(元の絵に無ければ問題ありません)")
            cells_log[c['id']] = rec; continue
        # 枠の縁に絵が触れている = 切れているかも
        edge = np.zeros((H, W), bool); edge[y0:y1, x0:x1] = True
        edge[y0 + 2:y1 - 2, x0 + 2:x1 - 2] = False
        touch = float((a[edge] > .5).mean())
        if touch > CHECK['edge_touch']: problems.append(f"枠越え: 枠「{c['id']}」の絵が枠の縁で切れています"); rec['縁に触れる割合'] = round(touch, 3)
        n, lab, st, _ = cv2.connectedComponentsWithStats((a > .5).astype(np.uint8))
        areas = sorted(st[1:, 4], reverse=True)
        fa = (x1 - x0) * (y1 - y0)
        pieces = sum(1 for v in areas if v > min(CHECK['piece_share'] * areas[0], CHECK['piece_frame'] * fa)) if areas else 0
        rec['塊の数'] = int(pieces)
        if pieces > CHECK['pieces'] and c['visible']: problems.append(f"混入: 枠「{c['id']}」に大きな塊が {pieces} 個あります。別の部品が入っていないか確認してください")
        # シート → R00:  x = (X - ox) / s
        Mi = np.float32([[1 / s, 0, -ox / s], [0, 1 / s, -oy / s]])
        lay_ = cv2.warpAffine(sub, Mi, (ref.W, ref.H), flags=cv2.INTER_AREA if s > 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        if refine and c['visible'] and c.get('refine', True):
            lay_, r = _refine(ref, lay_, x1 - x0, s); rec.update(r)
            mv = r.get('移動', [0, 0])
            if r.get('微調整') == '動かした' and math.hypot(*mv) > CHECK['move'] * max(c['src'][2] - c['src'][0], c['src'][3] - c['src'][1]):
                problems.append(f"ずれ: 枠「{c['id']}」は元絵の位置から大きく動かしました({mv[0]},{mv[1]}px)。重ねて確認してください")
        lay_ = np.clip(np.nan_to_num(lay_), 0, 1)
        if L.bbox(lay_[..., 3], .1) is None and c.get('required', True):
            m = f"戻せません: 枠「{c['id']}」を元絵の位置へ戻すと何も残りません"; problems.append(m); blocks.append(m)
        layers[c['id']] = lay_
        cells_log[c['id']] = rec
    if lay.get('kind') == 'face':
        for side in 'LR':
            if 'lash_' + side not in layers:
                continue
            r = iris_ring(*(layers.get(part + '_' + side) for part in ('lash', 'iris', 'white')))
            if r['除去px']:
                layers['lash_' + side] = r['まつ毛']
            rec = {k: v for k, v in r.items() if k != 'まつ毛'}
            if rec.get('判定'):
                cells_log.setdefault('lash_' + side, {})['瞳の輪郭'] = rec
            nm = '画面左' if side == 'L' else '画面右'
            if r['判定'] == '除去':
                problems.append(f"まつ毛({nm}、枠「lash_{side}」)に黒目の輪郭線が混ざっていたので外しました({r['除去px']}px)。"
                                + ('輪が途中で切れていたので、すき間を埋めて判定しています。' if r.get('すき間を埋めた') else '')
                                + ('外した後も黒目の縁に線が残っているようです。' if r.get('残りあり') else '')
                                + '重ねた確認で、上まつ毛と目尻が残っているか見てください')
            elif r['判定'] == '要確認':
                problems.append(f"まつ毛({nm}、枠「lash_{side}」)に黒目の輪郭線らしい線があります(黒目の左右の縁の{round(100 * r['横の縁の重なり'])}%)。"
                                + '自動では外していません。重ねた確認で見て、輪が残るなら依頼し直すか補正してください')
    log['枠ごと'] = cells_log
    return layers, log, problems, blocks


RING = dict(hole_a=.20,          # これ未満のアルファを「穴」(まつ毛の無い所)とみなす
            gap=.12,             # 輪の切れ目を埋める幅(黒目の短い辺に対する割合)
            size_w=(.6, 1.12), size_h=(.55, 1.12),   # 穴の幅・高さ / 黒目の幅・高さ
            in_iris=.42, hole_in_iris=.88, hole_in_white=.85,
            rim=.18,             # 穴の縁から外す幅(黒目の短い辺に対する割合)
            arc=.085,            # 上まつ毛として残す弧の深さ(穴の高さに対する割合)
            side_band=2, side_top=.35, side_warn=.20)   # 普通の目の実測は 0〜0.07


def _side_cover(lash_a, eye):
    """黒目の左右の縁(上まつ毛がかかる上の方と、下まぶたに当たる下端を除く)のうち、まつ毛が乗っている割合。普通の目では 0 に近い。"""
    ys, xs = np.nonzero(eye)
    if not len(ys):
        return 0.
    y0, y1 = ys.min(), ys.max()
    edge = eye & ~cv2.erode(eye.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    yy = np.arange(eye.shape[0])[:, None]
    band = edge & (yy >= y0 + RING['side_top'] * (y1 - y0)) & (yy <= y1 - .15 * (y1 - y0))
    if band.sum() < 4:
        return 0.
    k = 2 * RING['side_band'] + 1
    near = cv2.dilate((lash_a > RING['hole_a']).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    return float((band & near).sum() / band.sum())


def iris_ring(lash, iris, white):
    """まつ毛の層に残った黒目の輪郭線(黒目を囲む輪)を外す。上まつ毛の弧と目尻は残す。
    キャラや左右の別は使わず、黒目・白目の層との重なりだけで決める。輪が少し切れていても、すき間を埋めて判定する。
    戻り値: 判定(None/除去/要確認)、除去px、すき間を埋めた、横の縁の重なり、まつ毛(処理後の層)"""
    out = dict(判定=None, 除去px=0, まつ毛=lash)
    if lash is None or iris is None:
        return out
    box = L.bbox(iris[..., 3], .5)
    if not box:
        return out
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if min(w, h) < 8:
        return out
    pad = max(w, h) // 2
    oy, ox = max(0, y0 - pad), max(0, x0 - pad)
    roi = np.s_[oy:y1 + pad, ox:x1 + pad]
    a = lash[roi][..., 3]
    eye = iris[roi][..., 3] > .5
    before = _side_cover(a, eye)
    out['横の縁の重なり'] = round(before, 3)
    found = None
    if white is not None:
        sclera = white[roi][..., 3] > .5
        iy, ix = np.nonzero(eye)
        line = (a >= RING['hole_a']).astype(np.uint8)
        g = max(1, round(RING['gap'] * min(w, h)))
        for gap in (0, g):
            m = line if not gap else cv2.morphologyEx(line, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * gap + 1, 2 * gap + 1)))
            _, labels, stats, _ = cv2.connectedComponentsWithStats((1 - m).astype(np.uint8), connectivity=4)
            k = labels[int(round(iy.mean())), int(round(ix.mean()))]
            if not k:
                continue
            x, y, bw, bh, area = stats[k]
            if x <= 0 or y <= 0 or x + bw >= a.shape[1] or y + bh >= a.shape[0]:
                continue        # 外とつながった穴 = 輪になっていない
            hole = labels == k
            if not (RING['size_w'][0] * w <= bw <= RING['size_w'][1] * w and RING['size_h'][0] * h <= bh <= RING['size_h'][1] * h):
                continue
            if (hole & eye).sum() < max(RING['in_iris'] * len(ix), RING['hole_in_iris'] * area) or (hole & sclera).sum() < RING['hole_in_white'] * area:
                continue
            found = (hole, x, y, bw, bh, gap)
            break
    if found is None:
        if before >= RING['side_warn']:
            out['判定'] = '要確認'
        return out
    hole, x, y, bw, bh, gap = found
    r = max(2, round(RING['rim'] * min(w, h)))
    rim = cv2.dilate(hole.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    yy, xx = np.ogrid[:a.shape[0], :a.shape[1]]
    arc = y + RING['arc'] * bh * ((xx - (x + (bw - 1) * .5)) / (.5 * bw)) ** 2
    cut = rim & (yy >= arc) & (a > 0)
    count = int((cut & (a > RING['hole_a'])).sum())
    if not count:
        if before >= RING['side_warn']:
            out['判定'] = '要確認'
        return out
    lash = lash.copy()
    lash[roi][..., 3][cut] = 0
    out.update(判定='除去', 除去px=count, まつ毛=lash, すき間を埋めた=bool(gap),
               外した後の横の縁の重なり=round(_side_cover(lash[roi][..., 3], eye), 3))
    out['残りあり'] = out['外した後の横の縁の重なり'] >= RING['side_warn']
    return out


def face_preview(layers):
    """検査用に開眼と笑顔の口を選ぶ。組み立て用のレイヤーには触れない。"""
    preview = {}
    for part in ('white', 'iris', 'lash', 'fold', 'brow'):
        for side in 'LR':
            key = part + '_' + side
            if key not in layers:
                continue
            x = layers[key]
            white = layers.get('white_' + side)
            if part == 'iris' and white is not None:
                x = x.copy()
                x[..., 3] *= white[..., 3]
            preview[key] = x
    if 'mouth_smile' in layers:
        preview['mouth_smile'] = layers['mouth_smile']
    return preview


def overlay(ref, layers, path, alpha=.55):
    """確認用: 元絵(薄く)の上に戻した部品を重ねる"""
    bg = np.ones((ref.H, ref.W, 3), np.float32)
    a = ref.rgba[..., 3:4] * .35
    img = bg * (1 - a) + ref.rgb * a
    for x in layers.values():
        aa = x[..., 3:4] * alpha + x[..., 3:4] * (1 - alpha)
        img = img * (1 - aa) + x[..., :3] * aa
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(path)


def sheet_crops(sheet_path, lay, ids, strong=True):
    """返りのシートから、枠の絵をシートの解像度のまま(R00 へ縮めずに)切り出す。id→RGBA。空の枠は入れない。
    口のように、組み立てでもう一度大きさを変える部品は、ここから作ると縮小が一度で済む。"""
    W, H = lay['size']
    raw = np.array(Image.open(sheet_path).convert('RGB'))
    if raw.shape[1] != W or raw.shape[0] != H:
        raw = cv2.resize(raw, (W, H), interpolation=cv2.INTER_AREA)
    k = _key(raw, strong); out = {}
    for c in lay['cells']:
        if c['id'] not in ids: continue
        x0, y0, x1, y1 = c['frame']; sub = k[y0:y1, x0:x1]
        b = L.bbox(sub[..., 3], .1)
        if b: out[c['id']] = np.clip(np.nan_to_num(sub[b[1]:b[3], b[0]:b[2]]), 0, 1).copy()
    return out


# ---------------------------------------------------------------- 顔: いまの組み立てが読む形(R07〜R10)に書き出す
FACE_GRID = dict(pad=.15,       # 目の箱のまわりに足す余白(箱の大きさに対する割合)。閉じ線や二重がはみ出しても拾う
                 mouth_pad=.12)  # R10 の1マスの中で、口のまわりに空ける余白(一番大きな口に対する割合)


def _on_green(ref, layers, names):
    """部品(R00 と同じ大きさの RGBA)を緑の上に重ねた uint8 RGB"""
    c = np.zeros((ref.H, ref.W, 3), np.float32); c[..., 1] = 1
    for n in names:
        if n in layers:
            a = layers[n][..., 3:4]; c = c * (1 - a) + layers[n][..., :3] * a
    return (np.clip(c, 0, 1) * 255).astype(np.uint8)


def _box_of(layers, names, ref, src=None, pad=0.):
    """部品の絵と、元絵の範囲(src)を合わせた箱 [x0, y0, x1, y1]。余白 pad は箱の大きさに対する割合"""
    bs = [L.bbox(layers[n][..., 3], .1) for n in names if n in layers]
    bs = [list(b) for b in bs if b]
    if src: bs.append(list(src))
    if not bs: return None
    x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs); x1, y1 = max(b[2] for b in bs), max(b[3] for b in bs)
    px, py = round(pad * (x1 - x0)), round(pad * (y1 - y0))
    return [max(0, x0 - px), max(0, y0 - py), min(ref.W, x1 + px), min(ref.H, y1 + py)]


def face_check(layers, lay):
    """F01 の固定17枠と同じ条件で、目の部品がそろっているかを見る。戻り値: 採用を止める理由のリスト"""
    blocks = []
    four = (lay or {}).get('version') == VERSION['face4']
    for side in 'LR':
        need = {'iris_' + side: '黒目', 'white_' + side: '白目', 'lash_' + side: 'まつ毛'}
        if four: need.pop('white_' + side)          # 4枠の版: 白目は組み立てで作る(F17 の決まりは変えない)
        masks = {}
        for n, label in need.items():
            if n not in layers: continue
            m = layers[n][..., 3] > .5; masks[n] = m
            if not L.components(m.astype(np.float32), th=.5, min_px=32):
                blocks.append(f'{"画面左" if side == "L" else "画面右"}の{label}が小さすぎます(枠「{n}」)')
        ir, wh = masks.get('iris_' + side), masks.get('white_' + side)
        if ir is not None and wh is not None and ir.any() and (ir & wh).sum() < .35 * ir.sum():
            blocks.append(f'{"画面左" if side == "L" else "画面右"}の黒目が白目から外れています。白目は黒目の後ろも含めて塗ってください(枠「white_{side}」)')
    return blocks


def face_to_requests(layers, ref, outdir, lay=None, mouths_hi=None):
    """組み立て(ld.py)が F01 の固定17枠と同じ道で読める形に書き出す。
      R07 黒目・R08 まつ毛・R09 眉 … R00 と同じ大きさ、緑背景
      grid_white 白目・grid_fold 二重の線 … 同上(F01 の 5・8 枠 / 9・12 枠にあたる)
      R10 … 口5つを同じ大きさの正方形のマスに横に並べたもの(F01 と同じく5等分で読む)
      顔シート.json … 固定17枠=True、閉じ線(10・11 枠にあたる)、元絵の両眼軸、重なりを消した画素数
    白目・閉じ目の透明PNG(white_*.png / closed_*.png)も確認用に置く。"""
    import ldsplitface as SF
    os.makedirs(outdir, exist_ok=True)
    src = {c['id']: c['src'] for c in (lay or {}).get('cells', [])}
    rgb = {k: _on_green(ref, layers, v) for k, v in (('R07', ['iris_L', 'iris_R']), ('R08', ['lash_L', 'lash_R']),
                                                       ('R09', ['brow_L', 'brow_R']),
                                                       ('white', ['white_L', 'white_R']), ('fold', ['fold_L', 'fold_R']))}
    four = (lay or {}).get('version') == VERSION['face4']
    rec = dict(固定17枠=True, 版=(lay or {}).get('version', VERSION['face']), 白目='組み立てで元絵から作る(4枠の版)' if four else 'F17の白目枠(white_L・white_R)',
               重複除去px={}, 閉じ線={})
    boxes = {}
    for side in 'LR':
        # 白目の枠に入ったまつ毛の線、二重の枠に入った眉は、F01 と同じ照合で消す(部品の画素は変えない、緑に戻すだけ)
        for kind, guide_id, names in (('white', 'R08', ['white_' + side, 'lash_' + side]), ('fold', 'R09', ['fold_' + side, 'brow_' + side])):
            if names[0] not in layers or names[1] not in layers: continue
            b = _box_of(layers, names, ref, pad=FACE_GRID['pad'])
            if not b: continue
            x0, y0, x1, y1 = b
            tile = rgb[kind][y0:y1, x0:x1].copy()
            n = SF._clean_tile(kind, tile, rgb[guide_id][y0:y1, x0:x1])
            if n:
                rgb[kind][y0:y1, x0:x1] = tile; rec['重複除去px'][kind + '_' + side] = n
        # 閉じ線: 閉じ目の部品を緑に置いて、F01 の 10・11 枠と同じ測り方をする(中心は R00 の y)
        if 'closed_' + side in layers:
            b = _box_of(layers, ['closed_' + side], ref, src.get('closed_' + side), FACE_GRID['pad'])
            if b:
                x0, y0, x1, y1 = b
                st = SF._closed_stroke(_on_green(ref, layers, ['closed_' + side])[y0:y1, x0:x1])
                if st: st['中心'] = round(y0 + st['中心'] * (y1 - y0), 3); rec['閉じ線'][side] = st
        # 両眼軸を測る目の箱 [x, y, w, h]: 元絵の目の範囲と、まつ毛・黒目の絵を合わせたもの
        b = _box_of(layers, ['lash_' + side, 'iris_' + side], ref, src.get('lash_' + side), FACE_GRID['pad'])
        if b: boxes[side] = [b[0], b[1], b[2] - b[0], b[3] - b[1]]
    rec['元絵の両眼軸'] = SF.reference_axis(ref, boxes, rgb) if len(boxes) == 2 else None
    rec['目の箱'] = boxes
    for k, v in rgb.items():
        Image.fromarray(v).save(os.path.join(outdir, k + '.png' if k.startswith('R') else 'grid_' + k + '.png'))
    # R10: 同じ大きさの正方形5マス。口の大きさの比は返りのまま、各マスの中央に置く。
    # mouths_hi(返りの解像度の口)があればそれを使う。組み立てで口の大きさに合わせる時に一度だけ縮める(R00 へ縮めてから
    # 緑に重ね、また抜いて縮めると、縁の線が崩れるため)。無ければ R00 の大きさの層から作る。
    MN = ('mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_smile')
    ms = []
    hi = mouths_hi if mouths_hi and all(n in mouths_hi and n in layers for n in MN) else None
    for n in MN:
        if hi:
            ms.append(hi[n]); continue
        b = L.bbox(layers[n][..., 3], .1) if n in layers else None
        if b: ms.append(layers[n][b[1]:b[3], b[0]:b[2]])
    rec['口の解像度'] = '返りのまま' if hi else 'R00の大きさ'
    if len(ms) == 5:
        side_ = max(max(m.shape[:2]) for m in ms); cs = side_ + 2 * max(4, round(FACE_GRID['mouth_pad'] * side_))
        strip = np.zeros((cs, cs * 5, 3), np.float32); strip[..., 1] = 1
        for i, m in enumerate(ms):
            y, x = (cs - m.shape[0]) // 2, i * cs + (cs - m.shape[1]) // 2; a = m[..., 3:4]
            strip[y:y + m.shape[0], x:x + m.shape[1]] = strip[y:y + m.shape[0], x:x + m.shape[1]] * (1 - a) + m[..., :3] * a
        Image.fromarray((np.clip(strip, 0, 1) * 255).astype(np.uint8)).save(os.path.join(outdir, 'R10.png'))
        rec['口のマス'] = cs
    for n in ('white_L', 'white_R', 'closed_L', 'closed_R'):
        if n in layers: L.save_rgba(layers[n], os.path.join(outdir, n + '.png'))
    _write_json(os.path.join(outdir, '顔シート.json'), rec)
    return [r for r in ('R07', 'R08', 'R09', 'R10', 'grid_white', 'grid_fold') if os.path.exists(os.path.join(outdir, r + '.png'))]


# ---------------------------------------------------------------- キャラのフォルダで使う
def paths(cdir, kind):
    d = os.path.join(cdir, 'sheets'); os.makedirs(d, exist_ok=True)
    return dict(sheet=os.path.join(d, kind + '.png'), guide=os.path.join(d, kind + '_枠と番号.png'),
                layout=os.path.join(d, kind + '.json'), prompt=os.path.join(d, kind + '_依頼文.txt'),
                out=os.path.join(cdir, 'split', kind))


def make_for(cdir, kind):
    data = ldregions.current(cdir)
    ref = L.Ref(os.path.join(cdir, data['ref']['file']))
    spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8')) if os.path.exists(os.path.join(cdir, 'spec.json')) else {}
    cells, rows = cells_for(kind, data['regions'], spec)
    sheet, lay = make(ref, cells, rows)
    ver = VERSION['face4'] if kind == 'face' and face_four(spec) else VERSION[kind]
    lay.update(kind=kind, version=ver, ref_sha1=data['ref']['sha1'], ref_file=data['ref']['file'])
    p = paths(cdir, kind)
    Image.fromarray(sheet).save(p['sheet']); Image.fromarray(guide(sheet, lay)).save(p['guide'])
    _write_json(p['layout'], lay)
    open(p['prompt'], 'w', encoding='utf-8').write(prompt(lay, kind, spec.get('display', '')))
    return p, lay


# ---------------------------------------------------------------- 検査(候補)と採用を分ける
#  split/<種類>/候補/<id>/  … 返り・その時のレイアウトとひな形・戻した層・検査結果。検査だけでは他の何も変えない
#  split/<種類>/採用.json   … 採用した候補の id。組み立てはここが指す候補だけを使う(ひな形を作り直しても変わらない)
def _cand_root(cdir, kind): return os.path.join(cdir, 'split', kind, '候補')
def _adopt_file(cdir, kind): return os.path.join(cdir, 'split', kind, '採用.json')


def _write_json(path, data):
    """書きかけが残らないように、一時ファイルに書いてから置き換える"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + f'.{os.getpid()}.{secrets.token_hex(3)}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def candidates(cdir, kind):
    r = _cand_root(cdir, kind)
    out = []
    for cid in sorted(os.listdir(r), reverse=True) if os.path.isdir(r) else []:
        f = os.path.join(r, cid, 'report.json')
        if os.path.exists(f): out.append(json.load(open(f, encoding='utf-8')))
    return out


def adopted(cdir, kind):
    """採用中の候補の検査結果(無ければ None)。立ち絵が変わっていたら 'R00が違う' を付ける"""
    f = _adopt_file(cdir, kind)
    if not os.path.exists(f): return None
    a = json.load(open(f, encoding='utf-8'))
    d = os.path.join(_cand_root(cdir, kind), a['id'])
    if not os.path.exists(os.path.join(d, 'report.json')): return None
    rep = json.load(open(os.path.join(d, 'report.json'), encoding='utf-8'))
    rep['dir'] = d; rep['採用した時刻'] = a.get('at')
    lay = json.load(open(os.path.join(d, 'layout.json'), encoding='utf-8'))
    rep['R00が違う'] = ldregions.sha1(os.path.join(cdir, lay['ref_file'])) != lay.get('ref_sha1')
    # gemini/ に部品ごとの R08(まつ毛)があると、組み立てはそちらを優先して採用中の顔シートを使わない(ldformat.virtualize)
    rep['素材のR08が優先'] = kind == 'face' and bool(L.raw_files(os.path.join(cdir, 'gemini'), 'R08'))
    return rep


def inspect(cdir, kind, sheet_path, refine=True):
    """返ってきたシートを検査する。候補フォルダーの中だけに書く(gemini/・spec.json・採用中の候補には触らない)。"""
    p = paths(cdir, kind)
    if not os.path.exists(p['layout']): raise ValueError('ひな形がまだありません。先にひな形を作ってください')
    cid = time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(2)
    d = os.path.join(_cand_root(cdir, kind), cid); os.makedirs(os.path.join(d, 'layers'))
    ext = os.path.splitext(sheet_path)[1].lower() or '.png'
    shutil.copyfile(sheet_path, os.path.join(d, '返り' + ext))
    shutil.copyfile(p['layout'], os.path.join(d, 'layout.json'))
    if os.path.exists(p['sheet']): shutil.copyfile(p['sheet'], os.path.join(d, 'ひな形.png'))
    lay = json.load(open(os.path.join(d, 'layout.json'), encoding='utf-8'))
    rep = dict(id=cid, kind=kind, version=lay.get('version', VERSION.get(kind)), problems=[], blocks=[], log={})
    try:
        ref_file = os.path.join(cdir, lay['ref_file'])
        if ldregions.sha1(ref_file) != lay.get('ref_sha1'):
            m = '立ち絵(R00)がひな形を作った時と違います。ひな形を作り直してください'; rep['problems'].append(m); rep['blocks'].append(m)
        ref = L.Ref(ref_file)
        tmpl = np.array(Image.open(os.path.join(d, 'ひな形.png')).convert('RGB')) if os.path.exists(os.path.join(d, 'ひな形.png')) else None
        # ld.py の組み立てと緑かぶり除去の設定を揃える。検査時に落ちた色は後から戻らない。
        sp = os.path.join(cdir, 'spec.json')
        strong = True
        if kind == 'face' and os.path.isfile(sp):
            with open(sp, encoding='utf-8') as f:
                strong = not json.load(f).get('green_in_character', False)
        layers, log, pr, bl = unpack(os.path.join(d, '返り' + ext), lay, ref, refine, tmpl, strong=strong)
        rep['problems'] += pr; rep['blocks'] += bl; rep['log'] = log
        parts = {}
        for n, x in layers.items():
            L.save_rgba(x, os.path.join(d, 'layers', n + '.png'))
            b = L.bbox(x[..., 3], .1)
            cell = next(c for c in lay['cells'] if c['id'] == n)
            parts[n] = dict(file='layers/' + n + '.png', box=[int(v) for v in b] if b else None, required=cell.get('required', True))
        _write_json(os.path.join(d, 'parts.json'), dict(version=rep['version'], kind=kind, ref_sha1=lay.get('ref_sha1'), ref_size=lay['ref'], parts=parts,
                                                       note='部品IDごとの、R00 と同じ大きさの透明PNG。組み立てへの共通の入力'))
        preview = face_preview(layers) if kind == 'face' else layers
        overlay(ref, preview, os.path.join(d, '_重ねた確認.png'))
        if kind == 'face':
            fb_ = face_check(layers, lay); rep['problems'] += fb_; rep['blocks'] += fb_
            mh = sheet_crops(os.path.join(d, '返り' + ext), lay, ('mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_smile'), strong)
            rep['log']['書き出し'] = face_to_requests(layers, ref, os.path.join(d, 'requests'), lay, mouths_hi=mh)
            rec_ = json.load(open(os.path.join(d, 'requests', '顔シート.json'), encoding='utf-8'))
            rep['log']['閉じ線'] = rec_.get('閉じ線'); rep['log']['元絵の両眼軸'] = rec_.get('元絵の両眼軸')
            for sd in ('' if lay.get('version') == VERSION['face4'] else 'LR'):     # 4枠の版は閉じ目の枠が無い(組み立てで作る)
                if sd not in rec_.get('閉じ線', {}):
                    rep['problems'].append(f'閉じ目: 枠「closed_{sd}」から閉じた線を読めませんでした。まばたきは目の形からの推定になります')
            if not rec_.get('元絵の両眼軸'):
                rep['problems'].append('両眼の傾き: 元絵と照らし合わせられませんでした。黒目の位置から推定します')
    except Exception as e:      # 壊れたPNG・戻せない など。候補フォルダーの外は何も変えていない
        m = f'戻せませんでした: {type(e).__name__}: {e}'; rep['problems'].append(m); rep['blocks'].append(m)
    rep['採用できる'] = not rep['blocks']
    _write_json(os.path.join(d, 'report.json'), rep)
    return rep


def adopt(cdir, kind, cid):
    """候補を採用する(明示した時だけ)。顔は spec.json の face_split も入れる。"""
    if not re_ok(cid): raise ValueError('候補の名前が正しくありません')
    d = os.path.join(_cand_root(cdir, kind), cid)
    rep = json.load(open(os.path.join(d, 'report.json'), encoding='utf-8'))
    if not rep.get('採用できる'): raise ValueError('この候補は検査で止まっています: ' + ' / '.join(rep.get('blocks', [])))
    lay = json.load(open(os.path.join(d, 'layout.json'), encoding='utf-8'))
    if ldregions.sha1(os.path.join(cdir, lay['ref_file'])) != lay.get('ref_sha1'):
        raise ValueError('立ち絵(R00)がこの候補を作った時と違うので採用できません')
    old = json.load(open(_adopt_file(cdir, kind), encoding='utf-8')) if os.path.exists(_adopt_file(cdir, kind)) else None
    _write_json(_adopt_file(cdir, kind), dict(id=cid, at=time.strftime('%Y-%m-%d %H:%M:%S'), version=rep.get('version'),
                                               前回=old and old.get('id')))
    if kind == 'face': _set_spec(cdir, face_split=True)
    return adopted(cdir, kind)


def unadopt(cdir, kind):
    """採用をやめる(候補は消さない)。顔は spec.json の face_split を外し、元の F01 の道に戻す。"""
    f = _adopt_file(cdir, kind)
    if os.path.exists(f): os.replace(f, f[:-5] + '_やめた.json')
    if kind == 'face': _set_spec(cdir, face_split=False)


def _set_spec(cdir, **kw):
    sp = os.path.join(cdir, 'spec.json')
    s = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
    s.update(kw); _write_json(sp, s)


def re_ok(cid): return bool(cid) and all(ch.isdigit() or ch in '-abcdef' for ch in cid) and len(cid) < 40


if __name__ == '__main__':
    cmd, cdir, kind = sys.argv[1:4]
    if cmd == 'make':
        p, lay = make_for(cdir, kind); print(json.dumps(p, ensure_ascii=False, indent=1))
    elif cmd == 'inspect':
        rep = inspect(cdir, kind, sys.argv[4]); print(json.dumps(dict(id=rep['id'], 採用できる=rep['採用できる'], blocks=rep['blocks'], problems=rep['problems']), ensure_ascii=False, indent=1))
    elif cmd == 'adopt':
        print(json.dumps(adopt(cdir, kind, sys.argv[4])['id'], ensure_ascii=False))
    elif cmd == 'unadopt':
        unadopt(cdir, kind); print('採用をやめました')
