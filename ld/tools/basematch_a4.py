"""A4: 顔だけ・脚だけ・両方を自動採用した組み立てを、今まで通りの組み立てと比べる。

使い方(ld/ から):
  python3 tools/basematch_a4.py <出力先> <組み立てた根> キャラ ...
  <組み立てた根>/<変種>/<キャラ> に、変種ごとの組み立て済みのキャラがあること。
  変種: cur(今まで通り = 比較のみ) / face(顔だけ自動採用) / leg(脚だけ自動採用) / both(両方を自動採用)。
  spec.json の basematch に {"face": "auto", "leg": "compare"} のように書いて組み立てる。cur は必須、他は無ければ飛ばす。

出すもの:
  表.md、全結果.json
  <キャラ>_<変種>.png … 元絵 / 今まで通り / その変種 / 差(緑=増えた、赤=減った)を同じ倍率で。下の段は顔と脚の拡大(2倍)
  <キャラ>_<変種>_口.png … 顔を採用した時だけ。口の層を全部の形に差し替えた合成を、今まで通りと並べる(止まった絵。Unity の動きではない)

悪くなった所の見つけ方(どのキャラも同じ):
  part_match.py と同じ数え方の、部品ごとの「周りの一致」「見えている所の一致」と全体の一致を、今まで通りと比べる。
  TOL より下がった部品を「悪化」とする。変わった層の一覧も出す(採用した部位以外の層が変わっていないか)。
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import part_match as pm
from basematch_report import FONT

VARIANTS = ('face', 'leg', 'both')
NAMES = dict(cur='今まで通り', face='顔だけ自動採用', leg='脚だけ自動採用', both='両方を自動採用')
TOL = .002      # 部品の一致がこれより下がったら悪化(画素の丸めの揺れより大きい)


def verdicts(cdir):
    out = {}
    for part in ('face', 'leg'):
        p = os.path.join(cdir, 'out', 'basematch', part + '.json')
        if not os.path.isfile(p): out[part] = dict(判定='記録なし'); continue
        v = json.load(open(p, encoding='utf-8')).get('結果', {})
        out[part] = {k: v.get(k) for k in ('判定', '採用', '推薦', '次点', '理由', '警告') if v.get(k) is not None}
    return out


def zone_scores(cdir, part, pick):
    p = os.path.join(cdir, 'out', 'basematch', part + '.json')
    if not os.path.isfile(p): return None
    sc = json.load(open(p, encoding='utf-8')).get('採点', {})
    def z(i):
        s = sc.get(i) or {}
        return {k: dict(IoU=round(v['IoU'], 4), 最大ずれpx=round(v['最大ずれpx'], 1)) for k, v in (s.get('zones') or {}).items()
                if isinstance(v, dict) and v.get('IoU') is not None}, s.get('defects')
    if pick in (None, 'current'): return None
    (zc, dc), (zn, dn) = z('current'), z(pick)
    return dict(現行=zc, 採用=zn, 現行の傷=dc, 採用の傷=dn)


def changed_layers(a, b):
    la, lb = os.path.join(a, 'out', 'layers'), os.path.join(b, 'out', 'layers')
    names = sorted(set(os.listdir(la)) | set(os.listdir(lb)))
    ch = []
    for n in names:
        pa, pb = os.path.join(la, n), os.path.join(lb, n)
        if not (os.path.isfile(pa) and os.path.isfile(pb)): ch.append(n[:-4] + '(片方だけ)'); continue
        x, y = np.asarray(Image.open(pa)), np.asarray(Image.open(pb))
        if x.shape != y.shape or not np.array_equal(x, y): ch.append(n[:-4])
    return ch


def measure(cdir):
    _, _, rows, summ = pm.measure(cdir)
    return {'まとめ': summ, '部品': rows}


def parts_of(meas):
    return meas['部品']


def worse_parts(mc, mv):
    pc, pv = parts_of(mc), parts_of(mv)
    bad, better = [], []
    for k, v in pc.items():
        w = pv.get(k)
        if not isinstance(v, dict) or v.get('採点') is False or v.get('周りの一致') is None: continue
        if not isinstance(w, dict) or w.get('採点') is False or w.get('周りの一致') is None: bad.append(f'{k}: 測れない'); continue
        for m in ('周りの一致', '見えている所の一致'):
            if w[m] < v[m] - TOL: bad.append(f'{k} {m} {v[m]:.3f}→{w[m]:.3f}')
            elif w[m] > v[m] + TOL: better.append(f'{k} {m} {v[m]:.3f}→{w[m]:.3f}')
    a, b = mc['まとめ']['全体の一致'], mv['まとめ']['全体の一致']
    if b < a - TOL: bad.append(f'全体 {a:.4f}→{b:.4f}')
    return bad, better


def rgb_on(x, bg=.82):
    return x[..., :3] * x[..., 3:] + bg * (1 - x[..., 3:])


def diff_map(a, b):
    """緑=b で増えた、赤=b で減った、灰=同じ(色の差 TOL 以内)。"""
    base = rgb_on(a) * .35 + .65
    da = a[..., 3] > .5; db = b[..., 3] > .5
    col = np.abs(a[..., :3] - b[..., :3]).max(-1) > pm.TOL
    out = base.copy()
    out[da & db & col] = (.95, .6, .1)
    out[db & ~da] = (0.1, .75, .2); out[da & ~db] = (.9, .15, .1)
    return out


def bbox(m, H, W, pad=20):
    ys, xs = np.nonzero(m)
    if ys.size == 0: return None
    return max(0, xs.min() - pad), max(0, ys.min() - pad), min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1)


def zoom(x, box, s=2):
    x0, y0, x1, y1 = box
    c = (np.clip(x[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8)
    im = Image.fromarray(c)
    return im.resize((im.width * s, im.height * s), Image.NEAREST)


def boxes(cdir, layers, H, W):
    """顔の枠(face_base の層)と、脚の枠(体の層のうち、スカートより下)。"""
    d = dict(layers)
    out = {}
    if 'face_base' in d: out['顔'] = bbox(d['face_base'][..., 3] > .5, H, W)
    if 'body' in d:
        b = d['body'][..., 3] > .5
        sk = d.get('sway_skirt')
        top = int(np.nonzero(sk[..., 3] > .5)[0].mean()) if sk is not None and (sk[..., 3] > .5).any() else int(H * .6)
        m = b.copy(); m[:top] = False
        out['脚'] = bbox(m, H, W)
    return {k: v for k, v in out.items() if v is not None}


def picture(path, ref, cc, cv, label, zb):
    H, W = ref.shape[:2]
    tiles = [('元絵', rgb_on(ref)), ('今まで通り', rgb_on(cc)), (label, rgb_on(cv)), ('差(緑=増えた 赤=減った 橙=色違い)', diff_map(cc, cv))]
    s = min(1.0, 420 / W)
    tw, th = int(W * s), int(H * s)
    row2 = []
    for k, b in zb.items():
        for t, im in (('元絵', rgb_on(ref)), ('今まで通り', rgb_on(cc)), (label, rgb_on(cv)), ('差', diff_map(cc, cv))):
            row2.append((f'{k}・{t}', zoom(im, b)))
    w2 = sum(i.width for _, i in row2) if row2 else 0
    h2 = max((i.height for _, i in row2), default=0)
    C = Image.new('RGB', (max(tw * 4, w2), th + 30 + (h2 + 30 if row2 else 0)), (255, 255, 255)); d = ImageDraw.Draw(C)
    for i, (t, im) in enumerate(tiles):
        C.paste(Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize((tw, th), Image.LANCZOS), (i * tw, 30)); d.text((i * tw + 4, 4), t, fill=(0, 0, 0), font=FONT)
    x = 0
    for t, im in row2:
        C.paste(im, (x, th + 60)); d.text((x + 4, th + 34), t, fill=(0, 0, 0), font=FONT); x += im.width
    C.save(path)


def mouth_sheet(path, cur_dir, var_dir, label):
    """口の層を全部の形に差し替えた合成(顔の枠の拡大)。上 = 今まで通り、下 = 採用。"""
    rows = []
    lc = pm.stack(cur_dir); H, W = lc[0][1].shape[:2]
    fb = boxes(cur_dir, lc, H, W).get('顔')             # 同じ枠・同じ倍率で並べる
    if fb is None: return False
    for cdir in (cur_dir, var_dir):
        layers = pm.stack(cdir)
        act = [n for n, _ in layers if n.startswith('mouth')]
        lay_dir = os.path.join(cdir, 'out', 'layers')
        forms = sorted(f[:-4] for f in os.listdir(lay_dir) if f.startswith('mouth_'))
        if not act: return False
        row = []
        for f in forms:
            rep = {act[0]: pm.load(os.path.join(lay_dir, f + '.png'))}
            row.append((f, zoom(rgb_on(pm.compose(layers, H, W, rep)), fb, 1)))
        rows.append(row)
    w = sum(i.width for _, i in rows[0]); h = rows[0][0][1].height
    C = Image.new('RGB', (w + 140, 2 * (h + 26)), (255, 255, 255)); d = ImageDraw.Draw(C)
    for r, (name, row) in enumerate(zip(('今まで通り', label), rows)):
        y = r * (h + 26); d.text((4, y + 30), name, fill=(0, 0, 0), font=FONT); x = 140
        for t, im in row:
            C.paste(im, (x, y + 26)); d.text((x + 2, y + 2), t, fill=(0, 0, 0), font=FONT); x += im.width
    C.save(path)
    return True


def main():
    out, root, chars = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    res = {}
    lines = ['| キャラ | 変種 | 顔の判定 | 脚の判定 | 全体の一致(今まで→変種) | 悪くなった部品 | 良くなった部品 | 変わった層 |', '|---|---|---|---|---|---|---|---|']
    for c in chars:
        cur = os.path.join(root, 'cur', c)
        if not os.path.isfile(os.path.join(cur, 'out', 'unity', 'Layout', 'rough_layout.json')):
            res[c] = dict(状態='今まで通りの組み立てが無い'); continue
        mc = measure(cur)
        layers_c = pm.stack(cur); H, W = layers_c[0][1].shape[:2]
        ref = pm.load(os.path.join(cur, 'source', '立ち絵.png'))
        cc = pm.compose(layers_c, H, W)
        r = dict(今まで通り=dict(判定=verdicts(cur), 全体の一致=mc['まとめ']['全体の一致']))
        for v in VARIANTS:
            vd = os.path.join(root, v, c)
            if not os.path.isfile(os.path.join(vd, 'out', 'unity', 'Layout', 'rough_layout.json')): continue
            mv = measure(vd)
            bad, better = worse_parts(mc, mv)
            vv = verdicts(vd)
            ch = changed_layers(cur, vd)
            rv = dict(判定=vv, 全体の一致=mv['まとめ']['全体の一致'], 悪くなった部品=bad, 良くなった部品=better, 変わった層=ch,
                      顔の範囲ごと=zone_scores(vd, 'face', vv['face'].get('採用')), 脚の範囲ごと=zone_scores(vd, 'leg', vv['leg'].get('採用')))
            r[NAMES[v]] = rv
            adopted = [p for p in ('face', 'leg') if vv[p].get('判定') == '自動採用']
            if adopted:
                layers_v = pm.stack(vd); cv = pm.compose(layers_v, H, W)
                zb = {k: b for k, b in boxes(cur, layers_c, H, W).items() if (k == '顔' and 'face' in adopted) or (k == '脚' and 'leg' in adopted)}
                picture(os.path.join(out, f'{c}_{v}.png'), ref, cc, cv, NAMES[v], zb)
                if 'face' in adopted:
                    rv['口の差し替え'] = mouth_sheet(os.path.join(out, f'{c}_{v}_口.png'), cur, vd, NAMES[v])
            fmt = lambda p: f"{vv[p].get('判定')}" + (f" {vv[p].get('採用')}" if vv[p].get('採用') not in (None, 'current') else '')
            lines.append(f"| {c} | {NAMES[v]} | {fmt('face')} | {fmt('leg')} | {mc['まとめ']['全体の一致']:.4f}→{mv['まとめ']['全体の一致']:.4f} | "
                         f"{'、'.join(bad) or 'なし'} | {'、'.join(better) or 'なし'} | {'、'.join(ch) or 'なし'} |")
        res[c] = r
        print(c, 'done', flush=True)
    json.dump(res, open(os.path.join(out, '全結果.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(out, '表.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
