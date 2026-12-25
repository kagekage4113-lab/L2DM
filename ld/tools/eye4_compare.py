# -*- coding: utf-8 -*-
"""目の比較画像(Duet_Eye4 用)。元絵(R00)と、いくつかの作り方(従来・白目自動 など)の目を、姿勢ごとに並べる。
目の描画は tools/eye4_sim.py(Unity のシェーダーと同じ式を Python で計算したもの)。Unity で撮った絵ではない。

    python tools/eye4_compare.py --ref <R00.png> --out <出力.png> 従来=<キャラのフォルダ> 白目自動=<キャラのフォルダ> ...

いちばん右の列は、元絵に白目の輪郭を重ねたもの(1つ目の作り方=青、2つ目=赤)。
"""
import os, sys, json, argparse
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(__file__))
import eye4_sim as S

FONT = None
for f in ('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', 'C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/msgothic.ttc'):
    if os.path.exists(f): FONT = f; break


def font(sz):
    return ImageFont.truetype(FONT, sz) if FONT else ImageFont.load_default()


def to_img(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def build(ref_path, variants, out, poses=S.POSES, zoom=4, pad=10):
    ref = np.asarray(Image.open(ref_path).convert('RGB')).astype(np.float32) / 255
    data = [(lab, S.load(d)) for lab, d in variants]
    face0 = data[0][1][0]
    names = [e['name'] for e in face0['eyes']]
    cols = ['元絵'] + [p[0] for p in poses] + ['輪郭(青=%s 赤=%s)' % (data[0][0], data[1][0] if len(data) > 1 else '-')]
    rows = []                         # (見出し, [タイル])
    for n in names:
        eyes = {lab: next(e for e in f[0]['eyes'] if e['name'] == n) for lab, f in data}
        # どの作り方でも同じ範囲で切る(いちばん広い範囲)
        bx0 = min(e['x'] for e in eyes.values()); by0 = min(e['y'] for e in eyes.values())
        bx1 = max(e['x'] + e['w'] for e in eyes.values()); by1 = max(e['y'] + e['h'] for e in eyes.values())
        crop = ref[by0:by1, bx0:bx1]
        for k, (lab, (face, lay, pos, img)) in enumerate(data):
            e = eyes[lab]
            tiles = [crop if k == 0 else np.ones_like(crop)]
            for pn, lid, gz in poses:
                base = S.face_base(None, pos, img, e)
                c, _ = S.draw_eye(face, pos, img, e, lid, gz, base)
                t = np.ones_like(crop)
                oy, ox = e['y'] - by0, e['x'] - bx0
                t[oy:oy + c.shape[0], ox:ox + c.shape[1]] = c[:t.shape[0] - oy, :t.shape[1] - ox]
                tiles.append(t)
            if k == 0:
                ov = crop.copy() * .55 + .45
                for j, (lab2, (f2, l2, p2, img2)) in enumerate(data[:2]):
                    wimg = img2('eye_white_' + n)
                    if wimg is None or ('eye_white_' + n) not in p2: continue
                    px, py = p2['eye_white_' + n]
                    m = np.zeros(crop.shape[:2], np.uint8)
                    hh, ww = wimg.shape[:2]
                    ya, xa = py - by0, px - bx0
                    Y0, X0 = max(0, ya), max(0, xa); Y1, X1 = min(m.shape[0], ya + hh), min(m.shape[1], xa + ww)
                    m[Y0:Y1, X0:X1] = (wimg[Y0 - ya:Y1 - ya, X0 - xa:X1 - xa, 3] > .5)
                    big = cv2.resize(ov, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST) if j == 0 else big
                    cs, _ = cv2.findContours(cv2.resize(m, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                    cv2.drawContours(big, cs, -1, (0, 0, 1) if j == 0 else (1, 0, 0), 2)
                tiles.append(('big', big))
            else:
                tiles.append(np.ones_like(crop))
            rows.append(('%s目 %s' % ('画面左の' if n == 'L' else '画面右の', lab), tiles))
    # 並べる
    th, tw = rows[0][1][0].shape[0] * zoom, rows[0][1][0].shape[1] * zoom
    head, lw = 34, 220
    W = lw + len(cols) * (tw + pad); H = head + len(rows) * (th + pad)
    canvas = Image.new('RGB', (W, H), (255, 255, 255)); dr = ImageDraw.Draw(canvas)
    for j, c in enumerate(cols):
        dr.text((lw + j * (tw + pad) + 4, 6), c, fill=(0, 0, 0), font=font(18))
    for i, (lab, tiles) in enumerate(rows):
        y = head + i * (th + pad)
        dr.text((6, y + th // 2 - 12), lab, fill=(0, 0, 0), font=font(20))
        for j, t in enumerate(tiles):
            if isinstance(t, tuple): im = to_img(t[1])
            else: im = to_img(t).resize((tw, th), Image.LANCZOS)
            canvas.paste(im, (lw + j * (tw + pad), y))
    canvas.save(out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref', required=True); ap.add_argument('--out', required=True); ap.add_argument('--zoom', type=int, default=4)
    ap.add_argument('variants', nargs='+')
    a = ap.parse_args()
    build(a.ref, [v.split('=', 1) for v in a.variants], a.out, zoom=a.zoom)
