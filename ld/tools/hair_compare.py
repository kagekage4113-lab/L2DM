"""髪の配置の比較(採点と比較画像)。配置の処理とは独立に、元絵と build が書いた原寸の重ねた結果だけを読む。

使い方(プロジェクト直下から):
  python ld/tools/hair_compare.py --ref chars/Sanae/source/立ち絵.png \
      --run 現行=作業コピーA/chars/Sanae/out --run 試作=作業コピーB/chars/Sanae/out --out 出力先 --name Sanae

出すもの: 出力先/<name>_全体.png・<name>_頭.png(元絵・各版・欠け/はみ出しの色分け)、<name>_数値.json
色分け: 黄=元絵にあるのに何も無い / マゼンタ=元絵の外に出た / 赤=重なっているが色の差が0.1を超える / 灰=一致
"""
import argparse, json, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def load(p):
    return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32) / 255


def measure(ref, comp):
    op = ref[..., 3] > .5; ca = comp[..., 3] > .5
    hole = op & ~ca; over = ca & ~op; both = op & ca
    d = np.abs(comp[..., :3] - ref[..., :3]).max(2)
    same = both & (d <= .1)
    area = int(op.sum())
    m = dict(元絵と同じ色の割合=round(float(same.sum() / max(1, both.sum())), 4),
             欠け画素=int(hole.sum()), はみ出し画素=int(over.sum()),
             欠け_人物比=round(float(hole.sum() / area), 5), はみ出し_人物比=round(float(over.sum() / area), 5),
             人物の画素=area)
    return m, dict(hole=hole, over=over, bad=both & ~same, both=both)


def head_box(ref):
    """元絵の人物の上端から肩あたりまで(画像の高さの 38%)。顔検出は使わない。"""
    ys, xs = np.nonzero(ref[..., 3] > .5)
    top = int(ys.min()); H, W = ref.shape[:2]
    h = int(.38 * H); cx = int(np.median(xs[ys < top + h]))
    w = int(h * .9)
    x0 = max(0, cx - w // 2); y0 = max(0, top - 10)
    return x0, y0, min(W, x0 + w), min(H, y0 + h)


def region_counts(masks, box):
    x0, y0, x1, y1 = box
    return dict(頭まわりの欠け=int(masks['hole'][y0:y1, x0:x1].sum()), 頭まわりのはみ出し=int(masks['over'][y0:y1, x0:x1].sum()))


def on_gray(img, bg=(.16, .16, .16)):
    a = img[..., 3:]
    return img[..., :3] * a + np.array(bg) * (1 - a)


def diff_img(ref, masks):
    out = np.zeros(ref.shape[:2] + (3,), np.float32) + .12
    out[ref[..., 3] > .5] = .45
    out[masks['bad']] = (.75, .2, .2)
    out[masks['hole']] = (1, .95, 0)
    out[masks['over']] = (1, 0, 1)
    return out


FONTS = ['C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/YuGothM.ttc', 'C:/Windows/Fonts/msgothic.ttc',
         '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
         '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc']


def font():
    for f in FONTS:
        if os.path.isfile(f):
            return ImageFont.truetype(f, 14), True
    return ImageFont.load_default(), False


def panel(imgs, labels, scale=1.0):
    font_, ja = font()
    if not ja:   # 日本語の字形がない環境では番号にする
        labels = [l if l.isascii() else f'#{k}' for k, l in enumerate(labels)]
    ims = [Image.fromarray((np.clip(i, 0, 1) * 255).astype(np.uint8)) for i in imgs]
    if scale != 1.0:
        ims = [i.resize((int(i.width * scale), int(i.height * scale)), Image.LANCZOS) for i in ims]
    w, h = ims[0].size
    can = Image.new('RGB', (w * len(ims), h + 18), (255, 255, 255))
    d = ImageDraw.Draw(can)
    for k, (im, lb) in enumerate(zip(ims, labels)):
        can.paste(im, (k * w, 18)); d.text((k * w + 4, 1), lb, fill=(0, 0, 0), font=font_)
    return can


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref', required=True)
    ap.add_argument('--run', action='append', required=True, help='名前=out フォルダ(check_合成.png と report.md を読む)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--name', required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ref = load(a.ref)
    box = head_box(ref)
    res, full, head, labels_f = {}, [on_gray(ref)], [on_gray(ref)[box[1]:box[3], box[0]:box[2]]], ['元絵']
    diffs, dheads = [], []
    for spec in a.run:
        nm, d = spec.split('=', 1)
        comp = load(os.path.join(d, 'check_合成.png'))
        m, masks = measure(ref, comp)
        m.update(region_counts(masks, box))
        rep = os.path.join(d, 'report.md')
        if os.path.isfile(rep):
            t = open(rep, encoding='utf-8').read()
            m['処理時間'] = next((l.split()[1] for l in t.splitlines() if l.startswith('処理時間')), None)
            sec = t.split('## 要確認', 1)[1].split('## パーツごと', 1)[0] if '## 要確認' in t else ''
            m['要確認'] = [l[2:] for l in sec.splitlines() if l.startswith('- ')]
        res[nm] = m
        full.append(on_gray(comp)); head.append(on_gray(comp)[box[1]:box[3], box[0]:box[2]]); labels_f.append(nm)
        dd = diff_img(ref, masks); diffs.append(dd); dheads.append(dd[box[1]:box[3], box[0]:box[2]])
    labs = labels_f + [n + ' 欠け・はみ出し' for n in labels_f[1:]]
    panel(full + diffs, labs, .5).save(os.path.join(a.out, f'{a.name}_全体.png'))
    panel(head + dheads, labs, 1.0).save(os.path.join(a.out, f'{a.name}_頭.png'))
    res['_頭の範囲'] = box
    json.dump(res, open(os.path.join(a.out, f'{a.name}_数値.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
