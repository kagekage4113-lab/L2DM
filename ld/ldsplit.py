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
    python ldsplit.py unpack <キャラ> face|hair|c2 <返ってきたシート>   … 部品を R00 の位置に戻して split/<種類>/ に書く
"""
import os, sys, json, math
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
REFINE = dict(scale=(.9, 1.1, .02), shift=.08, accept=.85)   # 微調整: 倍率の範囲・刻み、動かす上限(枠の幅に対する割合)、動かす条件(元の距離の何倍より良ければ)
CHECK = dict(empty=.01, spill_px=40, pieces=3, piece_share=.08, piece_frame=.01, move=.12, edge_touch=.15)   # 塊として数える大きさ: 一番大きな塊の 8% か、枠の 1% の小さい方


# ---------------------------------------------------------------- 枠の決め方(種類ごと)
FACE17 = [
    # (id, 範囲, 元絵に見えるか, 依頼の文)
    ('lash_L', 'eyeL', True, 'まつ毛と上まぶた・下まぶたの線だけを残す。黒目と白目は緑にする'),
    ('white_L', 'eyeL', True, '白目だけを残す。黒目やまつ毛で隠れた所も白目でつなげて描く'),
    ('iris_L', 'eyeL', True, '黒目(瞳)だけを残す。まつ毛で隠れた上の部分も丸く描き足す'),
    ('iris_R', 'eyeR', True, '黒目(瞳)だけを残す。まつ毛で隠れた上の部分も丸く描き足す'),
    ('white_R', 'eyeR', True, '白目だけを残す。黒目やまつ毛で隠れた所も白目でつなげて描く'),
    ('lash_R', 'eyeR', True, 'まつ毛と上まぶた・下まぶたの線だけを残す。黒目と白目は緑にする'),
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

HAIR_ASK = dict(hair_front='前髪だけを残す。おでこ・眉・目・飾りは緑にする。前髪の下に隠れた毛は描かない',
                hair_side_L='画面左の横髪だけを残す。顔・服・前髪は緑にする。肩や腕で隠れた毛先を描き足す',
                hair_side_R='画面右の横髪だけを残す。顔・服・前髪は緑にする。肩や腕で隠れた毛先を描き足す',
                hair_back='後ろ髪と頭頂だけを残す。顔・前髪・横髪・体・飾りで隠れた所を描き足す')


def cells_for(kind, regions, spec=None):
    """戻り値: [{id, label, src(R00 の箱), visible, ask}] と 段ごとの数"""
    R = {r['id']: r for r in regions}
    if kind == 'face':
        miss = [k for k in ('eyeL', 'eyeR', 'browL', 'browR', 'mouth') if k not in R]
        if miss: raise ValueError('顔の範囲が足りません: ' + '、'.join(miss))
        out = []
        for cid, rid, vis, ask in FACE17:
            b = list(R[rid]['box'])
            if cid.startswith('fold'):            # 二重: 目の上半分の少し上
                h = b[3] - b[1]; b = [b[0], b[1] - int(.25 * h), b[2], b[1] + int(.55 * h)]
            out.append(dict(id=cid, label=cid, src=b, visible=vis, ask=ask, region=rid))
        return out, FACE17_ROWS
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
        lay['cells'].append(dict(id=c['id'], label=c.get('label'), visible=c.get('visible', True), ask=c.get('ask'),
                                 region=c.get('region'), frame=[int(v) for v in inner], scale=float(s), offset=[float(ox), float(oy)],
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
def _key(img_rgb):
    """緑を抜く(LD の通常の抜き方)。img_rgb: uint8"""
    tmp = os.path.join(os.environ.get('TMPDIR', '/tmp'), f'_ldsplit_{os.getpid()}.png')
    Image.fromarray(img_rgb).save(tmp)
    try:
        return L.key(tmp, img_rgb.shape[1], img_rgb.shape[0], strong_despill=True)
    finally:
        os.remove(tmp)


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
    rec['微調整'] = '動かした'
    return L.apply_similarity(layer, s_, dx, dy, (x0 + x1) / 2, (y0 + y1) / 2), rec


def unpack(sheet_path, lay, ref, refine=True):
    """戻り値: (層の辞書 id→RGBA(R00 の大きさ), 記録, 問題のリスト)"""
    W, H = lay['size']
    raw = np.array(Image.open(sheet_path).convert('RGB'))
    log = dict(返ってきた大きさ=list(raw.shape[1::-1])); problems = []
    if raw.shape[1] != W or raw.shape[0] != H:
        ra, la = raw.shape[1] / raw.shape[0], W / H
        if abs(ra / la - 1) > .03: problems.append(f'シートの縦横比が違います({raw.shape[1]}×{raw.shape[0]})。ひな形と同じ大きさで頼み直してください')
        raw = cv2.resize(raw, (W, H), interpolation=cv2.INTER_AREA)
    k = _key(raw); A = k[..., 3]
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
        if mass < CHECK['empty'] * max(1., c['expect_alpha']):
            problems.append(f"欠品: 枠「{c['id']}」が空です"); cells_log[c['id']] = rec; continue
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
        if refine and c['visible']:
            lay_, r = _refine(ref, lay_, x1 - x0, s); rec.update(r)
            mv = r.get('移動', [0, 0])
            if r.get('微調整') == '動かした' and math.hypot(*mv) > CHECK['move'] * max(c['src'][2] - c['src'][0], c['src'][3] - c['src'][1]):
                problems.append(f"ずれ: 枠「{c['id']}」は元絵の位置から大きく動かしました({mv[0]},{mv[1]}px)。重ねて確認してください")
        layers[c['id']] = np.clip(lay_, 0, 1)
        cells_log[c['id']] = rec
    log['枠ごと'] = cells_log
    return layers, log, problems


def overlay(ref, layers, path, alpha=.55):
    """確認用: 元絵(薄く)の上に戻した部品を重ねる"""
    bg = np.ones((ref.H, ref.W, 3), np.float32)
    a = ref.rgba[..., 3:4] * .35
    img = bg * (1 - a) + ref.rgb * a
    for x in layers.values():
        aa = x[..., 3:4] * alpha + x[..., 3:4] * (1 - alpha)
        img = img * (1 - aa) + x[..., :3] * aa
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(path)


# ---------------------------------------------------------------- 顔: いまの組み立てが読む形(R07〜R10)に書き出す
def face_to_requests(layers, ref, outdir):
    """R07 黒目・R08 まつ毛・R09 眉と二重(R00 と同じ大きさ、緑背景)、R10 口5つを横に並べたもの を作る。
    白目と閉じた目は white_*.png / closed_*.png(透明背景)で別に置く(いまの組み立てはまだ読まない)。"""
    os.makedirs(outdir, exist_ok=True)
    def green(names):
        c = np.zeros((ref.H, ref.W, 3), np.float32); c[..., 1] = 1
        for n in names:
            if n in layers:
                a = layers[n][..., 3:4]; c = c * (1 - a) + layers[n][..., :3] * a
        Image.fromarray((np.clip(c, 0, 1) * 255).astype(np.uint8)).save(os.path.join(outdir, '_tmp.png'))
        return c
    for rid, names in (('R07', ['iris_L', 'iris_R']), ('R08', ['lash_L', 'lash_R']), ('R09', ['brow_L', 'brow_R', 'fold_L', 'fold_R'])):
        green(names); os.replace(os.path.join(outdir, '_tmp.png'), os.path.join(outdir, rid + '.png'))
    ms = []
    for n in ('mouth_a', 'mouth_i', 'mouth_u', 'mouth_o', 'mouth_smile'):
        if n not in layers: continue
        b = L.bbox(layers[n][..., 3], .1)
        if b: ms.append(layers[n][b[1]:b[3], b[0]:b[2]])
    if len(ms) == 5:
        h = max(m.shape[0] for m in ms) + 40; w = sum(m.shape[1] for m in ms) + 40 * 6
        strip = np.zeros((h, w, 3), np.float32); strip[..., 1] = 1; x = 40
        for m in ms:
            y = (h - m.shape[0]) // 2; a = m[..., 3:4]
            strip[y:y + m.shape[0], x:x + m.shape[1]] = strip[y:y + m.shape[0], x:x + m.shape[1]] * (1 - a) + m[..., :3] * a
            x += m.shape[1] + 40
        Image.fromarray((np.clip(strip, 0, 1) * 255).astype(np.uint8)).save(os.path.join(outdir, 'R10.png'))
    for n in ('white_L', 'white_R', 'closed_L', 'closed_R'):
        if n in layers: L.save_rgba(layers[n], os.path.join(outdir, n + '.png'))
    return [r for r in ('R07', 'R08', 'R09', 'R10') if os.path.exists(os.path.join(outdir, r + '.png'))]


# ---------------------------------------------------------------- キャラのフォルダで使う
def paths(cdir, kind):
    d = os.path.join(cdir, 'sheets'); os.makedirs(d, exist_ok=True)
    return dict(sheet=os.path.join(d, kind + '.png'), guide=os.path.join(d, kind + '_枠と番号.png'),
                layout=os.path.join(d, kind + '.json'), prompt=os.path.join(d, kind + '_依頼文.txt'),
                out=os.path.join(cdir, 'split', kind))


def make_for(cdir, kind):
    data = ldregions.load(cdir) or ldregions.update(cdir)
    ref = L.Ref(os.path.join(cdir, data['ref']['file']))
    spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8')) if os.path.exists(os.path.join(cdir, 'spec.json')) else {}
    cells, rows = cells_for(kind, data['regions'], spec)
    sheet, lay = make(ref, cells, rows)
    lay.update(kind=kind, ref_sha1=data['ref']['sha1'], ref_file=data['ref']['file'])
    p = paths(cdir, kind)
    Image.fromarray(sheet).save(p['sheet']); Image.fromarray(guide(sheet, lay)).save(p['guide'])
    json.dump(lay, open(p['layout'], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(p['prompt'], 'w', encoding='utf-8').write(prompt(lay, kind, spec.get('display', '')))
    return p, lay


def unpack_for(cdir, kind, sheet_path, refine=True):
    p = paths(cdir, kind)
    lay = json.load(open(p['layout'], encoding='utf-8'))
    ref = L.Ref(os.path.join(cdir, lay['ref_file']))
    problems = []
    if ldregions.sha1(os.path.join(cdir, lay['ref_file'])) != lay.get('ref_sha1'):
        problems.append('立ち絵がひな形を作った時から変わっています。ひな形を作り直してください')
    layers, log, pr = unpack(sheet_path, lay, ref, refine)
    problems += pr
    os.makedirs(p['out'], exist_ok=True)
    for n, x in layers.items(): L.save_rgba(x, os.path.join(p['out'], n + '.png'))
    overlay(ref, layers, os.path.join(p['out'], '_重ねた確認.png'))
    if kind == 'face': log['書き出し'] = face_to_requests(layers, ref, os.path.join(p['out'], 'requests'))
    rep = dict(problems=problems, log=log)
    json.dump(rep, open(os.path.join(p['out'], 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return rep


if __name__ == '__main__':
    cmd, cdir, kind = sys.argv[1:4]
    if cmd == 'make':
        p, lay = make_for(cdir, kind); print(json.dumps(p, ensure_ascii=False, indent=1))
    elif cmd == 'unpack':
        rep = unpack_for(cdir, kind, sys.argv[4]); print(json.dumps(rep['problems'], ensure_ascii=False, indent=1))
