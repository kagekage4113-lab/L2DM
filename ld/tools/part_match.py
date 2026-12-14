"""部品ごとの一致率(目・眉・口・顔・髪・服・飾り…)。build が書いた層と元絵だけを読み、生成の処理とは独立に採点する。

使い方(プロジェクト直下から):
  python ld/tools/part_match.py chars/Sanae [--out 出力先] [--probe]

読むもの: <キャラ>/source/立ち絵.png, <キャラ>/out/layers/*.png, <キャラ>/out/unity/Layout/rough_layout.json
出すもの: 出力先/<名前>_部品.json, <名前>_部品.md(表), <名前>_部品.png(悪い順に 元絵 / 合成 / 差 の切り抜き)

キャラ専用の値はない。部品のまとまりは層の名前の決まり(eye_*_L, brow_*, hair_front* …)だけで決める。
数え方(どの部品も同じ):
  見えている所の一致 … 合成でその部品がいちばん上に見えている画素のうち、元絵と色の差が0.1以内の割合
  周りの一致       … その部品が見えている範囲を少し広げた枠の中で、元絵か合成に何かある画素のうち、
                       両方にあって色の差が0.1以内の割合(欠け・はみ出し・別の部品の色ずれも下げる)
  ずらし診断(--probe) … その部品の層だけを動かす・拡大縮小すると周りの一致がどこまで上がるか(上がり幅)。
                       上がり幅が大きい部品は、位置か大きさの決め方が合っていない。
                       速さのため影を除き、大きい部品は縮めて測るので、上がり幅だけを見る(今の値そのものは表の値と少し違う)。
                       小さい部品(目など)は、まとまりの中の層ごとにも測る
色の差は全体の数値(report.md の「元絵と同じ色の割合」)と同じ、RGB の各成分の差の最大。
"""
import argparse, json, os, re
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

TOL = .1           # 色の差の許容(全体の数値と同じ)
MARGIN = .25       # 周りの枠: 見えている範囲の幅・高さに対して広げる割合
MARGIN_MIN = 4     # 周りの枠: 最低限広げる画素
MIN_VISIBLE = 30   # これより見えていない部品は採点しない
LOW = .8           # 周りの一致がこれ未満の部品を「低い」とする

# 層の名前 → 部品のまとまり。上から順に最初に当てはまったもの
GROUPS = [
    (r'^eye_.*_L$', '目_L'), (r'^eye_.*_R$', '目_R'),
    (r'^brow_L$', '眉_L'), (r'^brow_R$', '眉_R'),
    (r'^mouth', '口'),
    (r'^(face_base|shadow_chin)$', '顔の土台'), (r'^neck$', '首'),
    (r'^(hair_front|shadow_hair_front)', '前髪'),
    (r'^hair_side_L', '横髪_L'), (r'^hair_side_R', '横髪_R'),
    (r'^hair_back', '後ろ髪'),
    (r'^ear_L', '耳_L'), (r'^ear_R', '耳_R'),
    (r'^(body|body_front|collar_back|shadow_skirt|skirt_inside|skirt_back)$', '体と服'),
    (r'^sway_(.+)$', '揺れもの_{0}'),
    (r'^acc', '飾り'),
]


def group_of(name, acc_parts=()):
    base = name[:-5] if name.endswith('_back') else name
    if base in acc_parts: return '飾り_' + base          # spec.json の accessories の part 名(帽子・ヘッドセットなど)
    for pat, g in GROUPS:
        m = re.match(pat, name)
        if m: return g.format(*m.groups())
    return 'その他_' + name


def load(p):
    return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255


def over(dst, src):
    a = src[..., 3:]
    out = dst.copy()
    out[..., 3:] = a + dst[..., 3:] * (1 - a)
    out[..., :3] = (src[..., :3] * a + dst[..., :3] * dst[..., 3:] * (1 - a)) / np.maximum(out[..., 3:], 1e-6)
    return out


def stack(cdir):
    lay = json.load(open(os.path.join(cdir, 'out', 'unity', 'Layout', 'rough_layout.json'), encoding='utf-8'))
    items = [(i, it) for i, it in enumerate(lay['items']) if it.get('active', True)]
    items.sort(key=lambda t: (t[1]['order'], t[0]))
    layers = []
    for _, it in items:
        p = os.path.join(cdir, 'out', 'layers', it['png'] + '.png')
        if os.path.isfile(p): layers.append((it['name'], load(p)))
    return layers


def compose(layers, H, W, replace=None):
    c = np.zeros((H, W, 4), np.float32)
    for n, x in layers:
        c = over(c, replace.get(n, x) if replace else x)
    return c


def top_owner(layers, H, W):
    """合成で画素ごとにいちばん上に見えている層(不透明度 0.5 以上で上書き)"""
    own = np.full((H, W), -1, np.int32)
    for k, (_, x) in enumerate(layers):
        own[x[..., 3] > .5] = k
    return own


def agree(ref, comp, m):
    """枠 m の中で: 元絵か合成に何かある画素のうち、両方にあって色の差が TOL 以内の割合"""
    op = ref[..., 3] > .5; ca = comp[..., 3] > .5
    d = np.abs(comp[..., :3] - ref[..., :3]).max(2)
    any_ = (op | ca) & m; same = op & ca & (d <= TOL) & m
    return float(same.sum()) / max(1, int(any_.sum())), dict(
        欠け=int((op & ~ca & m).sum()), はみ出し=int((ca & ~op & m).sum()), 色違い=int((op & ca & (d > TOL) & m).sum()), 画素=int(any_.sum()))


def box_of(m):
    ys, xs = np.nonzero(m)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def grow(b, H, W):
    x0, y0, x1, y1 = b
    mx = max(MARGIN_MIN, int(MARGIN * (x1 - x0))); my = max(MARGIN_MIN, int(MARGIN * (y1 - y0)))
    return max(0, x0 - mx), max(0, y0 - my), min(W, x1 + mx), min(H, y1 + my)


def warp(x, s, dx, dy, cx, cy):
    M = np.float32([[s, 0, cx - s * cx + dx], [0, s, cy - s * cy + dy]])
    return cv2.warpAffine(x, M, (x.shape[1], x.shape[0]), flags=cv2.INTER_LINEAR, borderValue=0)


PROBE_LAYERS_BELOW = 6000   # 見えている画素がこれ未満のまとまりは、層ごとにも動かして測る
PROBE_SIDE = 160   # ずらし診断は、枠の長い辺をこの画素数に縮めて行う(大きい部品でも時間を一定にする)


def probe(ref, layers, names, roi, H, W):
    """まとまりの層をいっしょに動かした時の、周りの一致の最良。
    下の層・上の層は先に重ねておき、動かすまとまりだけを差し替える(層の間の順番は、まとまりの一番下の位置で代表する)"""
    x0, y0, x1, y1 = roi
    pad = max(8, int(.3 * max(x1 - x0, y1 - y0)))
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    f = min(1.0, PROBE_SIDE / max(X1 - X0, Y1 - Y0))
    def cut(x):
        c = x[Y0:Y1, X0:X1]
        return c if f == 1.0 else cv2.resize(c, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ks = [k for k, (n, _) in enumerate(layers) if n in names]
    first = ks[0]
    r = cut(ref); h, w = r.shape[:2]
    below = compose([(n, cut(x)) for k, (n, x) in enumerate(layers) if k < first and n not in names], h, w)
    above = [(n, cut(x)) for k, (n, x) in enumerate(layers) if k > first and n not in names]
    above = compose(above, h, w) if above else np.zeros((h, w, 4), np.float32)
    grp = compose([(n, cut(x)) for n, x in layers if n in names], h, w)
    m = np.zeros((h, w), bool)
    m[int((y0 - Y0) * f):int(np.ceil((y1 - Y0) * f)), int((x0 - X0) * f):int(np.ceil((x1 - X0) * f))] = True
    if not (grp[..., 3] > .1).any(): return None
    bx = box_of(grp[..., 3] > .1); cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
    size = max(bx[2] - bx[0], bx[3] - bx[1])
    rng = max(3, int(round(size * .15)))
    def score(s, dx, dy):
        c = over(over(below, warp(grp, s, dx, dy, cx, cy)), above)
        return agree(r, c, m)[0]
    base = score(1.0, 0, 0)
    best = (base, 1.0, 0, 0)
    st = max(1, rng // 3)
    for s in np.round(np.arange(.7, 1.61, .05), 2):
        for dy in range(-rng, rng + 1, st):
            for dx in range(-rng, rng + 1, st):
                v = score(float(s), dx, dy)
                if v > best[0] + 1e-9: best = (v, float(s), dx, dy)
    _, s0, dx0, dy0 = best
    for s in np.round(np.arange(s0 - .04, s0 + .041, .02), 3):
        for dy in range(dy0 - st, dy0 + st + 1):
            for dx in range(dx0 - st, dx0 + st + 1):
                v = score(float(s), dx, dy)
                if v > best[0] + 1e-9: best = (v, float(s), dx, dy)
    return dict(今=round(base, 3), 最良=round(best[0], 3), 上がり幅=round(best[0] - base, 3),
                倍率=round(best[1], 2), 横px=int(round(best[2] / f)), 縦px=int(round(best[3] / f)), 縮めて測った=round(f, 3))


def measure(cdir, do_probe=False):
    ref = load(os.path.join(cdir, 'source', '立ち絵.png'))
    H, W = ref.shape[:2]
    layers = stack(cdir)
    comp = compose(layers, H, W)
    chk = os.path.join(cdir, 'out', 'check_合成.png')
    same_as_build = None
    if os.path.isfile(chk):
        # 採点は build が書いた合成で行う(影は掛け算で入っている)。層を重ね直した物とは形(不透明度)が同じかだけ確かめる
        b = load(chk); same_as_build = round(float((np.abs(b[..., 3] - comp[..., 3]) < 2 / 255).mean()), 4); comp = b
    own = top_owner([(n, x) for n, x in layers if not n.startswith('shadow_')], H, W)
    layers = [(n, x) for n, x in layers if not n.startswith('shadow_')]
    d = np.abs(comp[..., :3] - ref[..., :3]).max(2)
    op = ref[..., 3] > .5
    groups = {}
    try: spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8'))
    except (OSError, ValueError): spec = {}
    acc_parts = {a.get('part') for a in spec.get('accessories', []) if a.get('part') and a.get('part') != 'acc'}
    for k, (n, _) in enumerate(layers): groups.setdefault(group_of(n, acc_parts), []).append(k)
    names = [n for n, _ in layers]
    rows = {}
    for g, ks in groups.items():
        vis = np.isin(own, ks)
        if vis.sum() < MIN_VISIBLE:
            rows[g] = dict(層=[names[k] for k in ks], 見えている画素=int(vis.sum()), 採点=False); continue
        roi = grow(box_of(vis), H, W)
        m = np.zeros((H, W), bool); m[roi[1]:roi[3], roi[0]:roi[2]] = True
        a, cnt = agree(ref, comp, m)
        row = dict(層=[names[k] for k in ks], 見えている画素=int(vis.sum()),
                   見えている所の一致=round(float(((d <= TOL) & op & vis).sum()) / int(vis.sum()), 3),
                   周りの一致=round(a, 3), 周りの枠=list(roi), **{'周りの' + k: v for k, v in cnt.items()})
        # 層ごと(まとまりの中の内訳)
        per = {}
        for k in ks:
            v = own == k
            if v.sum() >= MIN_VISIBLE:
                per[names[k]] = dict(見えている画素=int(v.sum()), 見えている所の一致=round(float(((d <= TOL) & op & v).sum()) / int(v.sum()), 3))
        row['層ごと'] = per
        if do_probe:
            row['ずらし診断'] = probe(ref, layers, {names[k] for k in ks}, roi, H, W)
            if len(ks) > 1 and vis.sum() < PROBE_LAYERS_BELOW:
                for n_, v_ in per.items(): v_['ずらし診断'] = probe(ref, layers, {n_}, roi, H, W)
        rows[g] = row
    # 左右の組で片方だけ無い層
    present = set(names)
    lonely = sorted(n for n in present if re.search(r'_[LR]$', n) and (n[:-1] + ('R' if n.endswith('L') else 'L')) not in present)
    whole_same = float(((d <= TOL) & op & (comp[..., 3] > .5)).sum()) / max(1, int((op & (comp[..., 3] > .5)).sum()))
    summ = dict(全体の一致=round(whole_same, 4), build合成との一致=same_as_build,
                左右の片方だけある層=lonely, 低い部品=[g for g, r in sorted(rows.items(), key=lambda t: t[1].get('周りの一致', 9)) if r.get('採点') is not False and r['周りの一致'] < LOW])
    return ref, comp, rows, summ


# ------------------------------------------------------------------ 出力
FONTS = ['C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/YuGothM.ttc', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
         '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc']


def font(sz=14):
    for f in FONTS:
        if os.path.isfile(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def on_gray(x):
    a = x[..., 3:]; return x[..., :3] * a + .16 * (1 - a)


def diff_img(ref, comp):
    op = ref[..., 3] > .5; ca = comp[..., 3] > .5
    d = np.abs(comp[..., :3] - ref[..., :3]).max(2)
    out = np.zeros(ref.shape[:2] + (3,), np.float32) + .12
    out[op] = .45
    out[op & ca & (d > TOL)] = (.8, .2, .2)
    out[op & ~ca] = (1, .95, 0)
    out[ca & ~op] = (1, 0, 1)
    return out


def sheet(ref, comp, rows, path, title):
    """悪い順に、部品ごとの 元絵 / 合成 / 差 を並べた1枚"""
    items = [(g, r) for g, r in rows.items() if r.get('採点') is not False]
    items.sort(key=lambda t: t[1]['周りの一致'])
    R, C, D = on_gray(ref), on_gray(comp), diff_img(ref, comp)
    cell = 150; f = font(14); fs = font(12)
    W_ = 3 * cell + 260; H_ = 30 + len(items) * (cell + 8)
    img = Image.new('RGB', (W_, H_), (24, 24, 24)); dr = ImageDraw.Draw(img)
    dr.text((8, 6), title + '   左から 元絵 / 合成 / 差(黄=欠け 赤=色違い 紫=はみ出し)', font=f, fill=(230, 230, 230))
    y = 30
    for g, r in items:
        x0, y0, x1, y1 = r['周りの枠']
        s = cell / max(x1 - x0, y1 - y0)
        for k, src in enumerate((R, C, D)):
            im = Image.fromarray((np.clip(src[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8))
            im = im.resize((max(1, int((x1 - x0) * s)), max(1, int((y1 - y0) * s))), Image.NEAREST if s > 1 else Image.LANCZOS)
            img.paste(im, (k * cell, y))
        col = (255, 120, 120) if r['周りの一致'] < LOW else (220, 220, 220)
        tx = 3 * cell + 10
        dr.text((tx, y), g, font=f, fill=col)
        dr.text((tx, y + 20), f"周りの一致 {r['周りの一致']:.3f}", font=fs, fill=col)
        dr.text((tx, y + 38), f"見えている所 {r['見えている所の一致']:.3f}", font=fs, fill=(200, 200, 200))
        dr.text((tx, y + 56), f"欠け {r['周りの欠け']} 色違い {r['周りの色違い']} はみ出し {r['周りのはみ出し']}", font=fs, fill=(200, 200, 200))
        p = r.get('ずらし診断')
        if p and p['上がり幅'] >= .02:
            dr.text((tx, y + 74), f"動かすと +{p['上がり幅']:.3f}(倍率{p['倍率']} 横{p['横px']} 縦{p['縦px']})", font=fs, fill=(255, 200, 90))
        y += cell + 8
    img.save(path)


def table(rows, summ, name):
    L = [f'# {name} 部品ごとの一致率', '',
         f"- 全体の一致: {summ['全体の一致']}", f"- 層を重ね直した形と build の合成の一致(読み直しの確認): {summ["build合成との一致"]}",
         *([] if summ['build合成との一致'] is not None else ['- 注意: out/check_合成.png が無いので、層を重ね直して採点した(影の掛け算が入らないため、首や顔の値は低めに出る)。build し直すと正しく測れる']),
         f"- 左右の片方だけある層: {', '.join(summ['左右の片方だけある層']) or 'なし'}",
         f"- 周りの一致が {LOW} 未満: {', '.join(summ['低い部品']) or 'なし'}", '',
         '| 部品 | 周りの一致 | 見えている所の一致 | 欠け | 色違い | はみ出し | 見えている画素 | まとめて動かすと |', '|---|---|---|---|---|---|---|---|']
    items = sorted(rows.items(), key=lambda t: t[1].get('周りの一致', 9))
    for g, r in items:
        if r.get('採点') is False:
            L.append(f"| {g} | 採点せず(見えている画素 {r['見えている画素']}) | | | | | | |"); continue
        p = r.get('ずらし診断')
        ps = (f"+{p['上がり幅']:.3f}(倍率{p['倍率']} 横{p['横px']} 縦{p['縦px']})" if p['上がり幅'] >= .01 else '上がらない') if p else ''
        L.append(f"| {g} | {r['周りの一致']} | {r['見えている所の一致']} | {r['周りの欠け']} | {r['周りの色違い']} | {r['周りのはみ出し']} | {r['見えている画素']} | {ps} |")
    sub = []
    for g, r in items:
        for n, v in r.get('層ごと', {}).items():
            p = v.get('ずらし診断')
            if p and p['上がり幅'] >= .02: sub.append(f"| {g} | {n} | {v['見えている所の一致']} | +{p['上がり幅']:.3f} | {p['倍率']} | {p['横px']} | {p['縦px']} |")
    if sub:
        L += ['', '## 層だけを動かすと上がる所(上がり幅 0.02 以上)', '', '| 部品 | 層 | 見えている所の一致 | 上がり幅 | 倍率 | 横px | 縦px |', '|---|---|---|---|---|---|---|'] + sub
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('char'); ap.add_argument('--out'); ap.add_argument('--name'); ap.add_argument('--probe', action='store_true')
    a = ap.parse_args()
    name = a.name or os.path.basename(os.path.normpath(a.char))
    out = a.out or os.path.join(a.char, 'out', 'part_match')
    os.makedirs(out, exist_ok=True)
    ref, comp, rows, summ = measure(a.char, a.probe)
    json.dump(dict(まとめ=summ, 部品=rows), open(os.path.join(out, name + '_部品.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(out, name + '_部品.md'), 'w', encoding='utf-8').write(table(rows, summ, name))
    sheet(ref, comp, rows, os.path.join(out, name + '_部品.png'), name)
    print(table(rows, summ, name))


if __name__ == '__main__':
    main()
