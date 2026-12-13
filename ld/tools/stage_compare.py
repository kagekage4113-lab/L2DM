"""工程ごとのずれ比較。どの段階でずれが始まるかを、部品ごとに並べて数える。

  python ld/tools/stage_compare.py chars/Koishi            # 作った後(ld.py build の後)に実行
  python ld/tools/stage_compare.py chars/Koishi --out 比較先フォルダ [--ref 基準の立ち絵.png]

並べる段階(左から)
  R00       基準の立ち絵(source/立ち絵.png)
  入力      Gemini の画像をR00の大きさに戻した物(C2は列を切り出した直後。直す前)
  切り出し  gemini/_sheet/ の切り出し(C2は列ごとの位置補正の後)
  最終      out/layers の層(位置合わせ・後処理の後)を部品ごとに重ねた物。帽子の裏地など隠れる層も含む
  合成      out/check_合成.png
赤い線は R00 の線(輪郭と描線)。

数えるもの(切り出しと最終)
  線のずれpx   部品の外形線から R00 の線までの平均距離(15px で打ち切り。小さいほど良い)
  外形の一致   部品の外形の画素のうち、R00 の線から 2px 以内の割合
  はみ出し     部品の不透明部のうち、R00 で透明な所の割合
  色の一致     部品の不透明部のうち、R00 と RGB 各差 25/255 以内の割合(参考)
  画素数       部品の不透明画素(部品が消えて点だけ上がっていないかの確認)
キャラ専用の座標や倍率は使わない。spec.json の部品の一覧と、作った層の名前だけを使う。
"""
import argparse, json, os, sys
import numpy as np
import cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ldlib as L, ldfive

FIXED = [('R01', '体(C1)', ('body', 'body_front', 'collar_back')),
         ('R04', '後ろ髪(H01)', ('hair_back',)),
         ('R05', '前髪(H01)', ('hair_front',)),
         ('R06', '横髪(H01)', ('hair_side',))]


def groups(spec):
    out = list(FIXED)
    for a in spec.get('accessories', []):
        out.append((a['id'], a['label'], (a['part'],)))
    for s in spec.get('sway', []):
        out.append((s['id'], s['label'], ('sway_' + s['part'],)))
    return out


def rgba(p):
    with Image.open(p) as im: return np.asarray(im.convert('RGBA')).astype(np.float32) / 255


def union(layers_dir, prefixes):
    acc = None
    for f in sorted(os.listdir(layers_dir)):
        n = f[:-4]
        if n.startswith('shadow_') or not any(n == p or n.startswith(p + '_') for p in prefixes): continue
        x = rgba(os.path.join(layers_dir, f))
        acc = x if acc is None else L.over(acc, x)
    return acc


def raw_inputs(cdir, spec, ref):
    """C2 の列を R00 の大きさに戻しただけの画像(位置補正の前)。部品の id → RGB"""
    get = lambda r: L.raw_files(os.path.join(cdir, 'gemini'), r)
    sheet = ldfive.active_sheet(spec, get)
    res = {}
    if sheet:
        cols = ldfive.columns(spec)
        with Image.open(sheet) as img:
            w, h = img.size
            for i, items in enumerate(cols):
                cell = img.crop((round(i * w / len(cols)), 0, round((i + 1) * w / len(cols)), h)).convert('RGB')
                cell = np.asarray(cell.resize((ref.W, ref.H), Image.LANCZOS))
                for x in items: res[x['id']] = cell
    for rid, src in (('R01', 'C1'),):
        fs = get(src)
        if fs:
            with Image.open(fs[-1]) as im: res[rid] = np.asarray(im.convert('RGB').resize((ref.W, ref.H), Image.LANCZOS))
    return res


def measure(ref, layer):
    if layer is None: return None
    a = layer[..., 3] > .5
    n = int(a.sum())
    if n == 0: return dict(画素数=0)
    xs, ys = L.contour_points(layer[..., 3])
    d = np.minimum(ref.dt[ys.astype(int), xs.astype(int)], 15) if len(xs) else np.zeros(0)   # ldlib.chamfer と同じく 15px で打ち切り
    vis = a & ref.opaque
    col = np.abs(layer[..., :3] - ref.rgb).max(2)[vis] <= 25 / 255 if vis.any() else np.zeros(0)
    return dict(線のずれpx=round(float(d.mean()), 2) if len(d) else None,
                外形の一致=round(float((d <= 2).mean()), 3) if len(d) else None,
                はみ出し=round(float((a & ~ref.opaque).sum() / n), 3),
                色の一致=round(float(col.mean()), 3) if len(col) else None,
                画素数=n)


def tile(img_rgb, box, edges, size=220):
    x0, y0, x1, y1 = box
    c = img_rgb[y0:y1, x0:x1].copy()
    e = edges[y0:y1, x0:x1]
    c[e] = (c[e] * .3 + np.array([255, 0, 0]) * .7).astype(np.uint8)
    h, w = c.shape[:2]; s = size / max(h, w)
    c = cv2.resize(c, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_NEAREST)
    out = np.full((size, size, 3), 40, np.uint8); out[:c.shape[0], :c.shape[1]] = c
    return out


def on_gray(x):
    if x is None: return None
    g = np.full(x.shape[:2] + (3,), .55, np.float32)
    return (np.clip(x[..., :3] * x[..., 3:] + g * (1 - x[..., 3:]), 0, 1) * 255).astype(np.uint8)


def run(cdir, outdir, ref_path=None):
    spec = json.load(open(os.path.join(cdir, 'spec.json'), encoding='utf-8'))
    ref = L.Ref(ref_path or os.path.join(cdir, 'source', '立ち絵.png'))
    g = cv2.cvtColor((ref.rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(g, 50, 130) > 0
    comp = rgba(os.path.join(cdir, 'out', 'check_合成.png'))
    raw = raw_inputs(cdir, spec, ref)
    os.makedirs(outdir, exist_ok=True)
    rows, table = [], []
    for rid, label, prefixes in groups(spec):
        sp = os.path.join(cdir, 'gemini', '_sheet', rid + '.png')
        cut = L.key(sp, ref.W, ref.H) if os.path.exists(sp) else None
        fin = union(os.path.join(cdir, 'out', 'layers'), prefixes)
        boxes = [b for b in (L.bbox(x[..., 3], .5) if x is not None else None for x in (cut, fin)) if b is not None]
        if not boxes: table.append((rid, label, None, None)); continue
        x0 = max(min(b[0] for b in boxes) - 12, 0); y0 = max(min(b[1] for b in boxes) - 12, 0)
        x1 = min(max(b[2] for b in boxes) + 12, ref.W); y1 = min(max(b[3] for b in boxes) + 12, ref.H)
        box = (x0, y0, x1, y1)
        ims = [on_gray(ref.rgba), raw.get(rid), on_gray(cut), on_gray(fin), on_gray(comp)]
        strip = [tile(im, box, edges) if im is not None else np.full((220, 220, 3), 40, np.uint8) for im in ims]
        rows.append(np.hstack(strip))
        table.append((rid, label, measure(ref, cut), measure(ref, fin)))
    if rows:
        head = np.full((24, rows[0].shape[1], 3), 255, np.uint8)
        Image.fromarray(np.vstack([head] + rows)).save(os.path.join(outdir, '工程比較.png'))
    lines = ['| 部品 | 段階 | 線のずれpx | 外形の一致 | はみ出し | 色の一致 | 画素数 |', '|---|---|---:|---:|---:|---:|---:|']
    for rid, label, mc, mf in table:
        for stage, m in (('切り出し', mc), ('最終', mf)):
            if m is None: lines.append(f'| {rid} {label} | {stage} | 測れない（画像なし） | | | | |'); continue
            if not m.get('画素数'): lines.append(f'| {rid} {label} | {stage} | 部品が空 | | | | 0 |'); continue
            v = lambda k: '測れない' if m.get(k) is None else m[k]
            lines.append(f"| {rid} {label} | {stage} | {v('線のずれpx')} | {v('外形の一致')} | {v('はみ出し')} | {v('色の一致')} | {m['画素数']} |")
    md = '\n'.join(['# 工程ごとのずれ　' + spec.get('display', spec.get('name', '')), '',
                    '画像の列: R00 ／ 入力(R00の大きさに戻しただけ) ／ 切り出し ／ 最終の層 ／ 合成。赤い線はR00の線。', '',
                    '![](工程比較.png)', ''] + lines) + '\n'
    open(os.path.join(outdir, '工程比較.md'), 'w', encoding='utf-8').write(md)
    json.dump({rid: dict(名前=label, 切り出し=mc, 最終=mf) for rid, label, mc, mf in table},
              open(os.path.join(outdir, '工程比較.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return table


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cdir'); ap.add_argument('--out')
    ap.add_argument('--ref', help='別の基準の立ち絵で測る(直す前と後を同じ基準で比べる時)')
    a = ap.parse_args()
    run(a.cdir, a.out or os.path.join(a.cdir, 'out', 'check_工程'), a.ref)
    print(os.path.join(a.out or os.path.join(a.cdir, 'out', 'check_工程'), '工程比較.md'))
