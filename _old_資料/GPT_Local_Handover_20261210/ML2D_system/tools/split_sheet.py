#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""緑(単色)背景のパーツシートを、1つ1つの透過PNGに切り出す。

使い方:
    python Tools/split_sheet.py シート.png --names face_base hair_front hair_back ... --out 出力フォルダ
  - --names: シートの中のパーツ名を、読む順番(上の段の左から右 → 次の段…)に並べる。数が合わないと、見つかった物の一覧を出して止まる。
  - --bg RRGGBB: 背景色(省略すると、画像の縁の色から自動で決める)
  - --pad N: 切り出しの余白(ピクセル)。既定 6
  - --merge N: 近くの欠片を同じパーツとして束ねる距離(ピクセル)。既定 6
  - --min-area N: これより小さい欠片は、ごみとして捨てる(ピクセル)。既定 400
  - --list: 名前を付けずに、見つかった物の位置だけ表示する(名前を決めるための下見)
出力: <out>/<名前>.png(透過)と、_preview.png(確認用の一覧)。
必要: python3, numpy, opencv-python, Pillow
仕組み: 背景の緑の「強さ」から透明度を求め、縁の緑かぶりは、背景色を引き算して取り除く(白いフリンジも緑のフリンジも出ない)。
"""
import argparse, os, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw


def key(rgb, bg):
    """透明度と、緑かぶりを取り除いた色を返す。bg: 背景色(3値)"""
    p = rgb.astype(np.float32); bg = np.array(bg, np.float32)
    # 背景との「緑方向の差」: 背景が緑なら、G が R,B より飛び抜けて大きい量
    gx = p[..., 1] - np.maximum(p[..., 0], p[..., 2])
    bgx = max(1.0, bg[1] - max(bg[0], bg[2]))
    alpha = np.clip(1.0 - np.maximum(gx, 0) / bgx, 0.0, 1.0)
    alpha[gx > bgx * 0.94] = 0.0                      # ほぼ背景
    alpha[alpha > 0.96] = 1.0
    a3 = alpha[..., None]
    fg = np.where(a3 > 0.03, (p - (1 - a3) * bg) / np.maximum(a3, 0.03), p)
    return alpha, np.clip(fg, 0, 255)


def rows_order(boxes):
    """読む順(段ごとに、上から下・左から右)に並べ替える"""
    idx = sorted(range(len(boxes)), key=lambda i: boxes[i][1] + boxes[i][3] / 2.0)
    rows = []
    for i in idx:
        x, y, w, h = boxes[i]
        for r in rows:
            ry0 = min(boxes[j][1] for j in r); ry1 = max(boxes[j][1] + boxes[j][3] for j in r)
            ov = min(y + h, ry1) - max(y, ry0)
            if ov > 0.4 * min(h, ry1 - ry0): r.append(i); break
        else: rows.append([i])
    out = []
    for r in sorted(rows, key=lambda r: min(boxes[j][1] for j in r)):
        out += sorted(r, key=lambda j: boxes[j][0])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet"); ap.add_argument("--names", nargs="*", default=[]); ap.add_argument("--out", default="split_out")
    ap.add_argument("--bg", default=None); ap.add_argument("--pad", type=int, default=6); ap.add_argument("--merge", type=int, default=6)
    ap.add_argument("--min-area", type=int, default=400); ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    rgb = np.asarray(Image.open(a.sheet).convert("RGB")); H, W = rgb.shape[:2]
    if a.bg: bg = [int(a.bg[i:i + 2], 16) for i in (0, 2, 4)]
    else:
        edge = np.concatenate([rgb[:3].reshape(-1, 3), rgb[-3:].reshape(-1, 3), rgb[:, :3].reshape(-1, 3), rgb[:, -3:].reshape(-1, 3)])
        bg = np.median(edge, axis=0)
    alpha, fg = key(rgb, bg)
    solid = (alpha > 0.5).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (a.merge * 2 + 1, a.merge * 2 + 1))
    grown = cv2.dilate(solid, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(grown, connectivity=8)
    comps = []
    for i in range(1, n):
        area = int((solid[lab == i]).sum())
        if area >= a.min_area: comps.append((i, tuple(int(v) for v in st[i, :4]), area))
    boxes = [c[1] for c in comps]; order = rows_order(boxes) if comps else []
    print("見つかったパーツ: %d 個(背景色 %s)" % (len(comps), [int(v) for v in bg]))
    for r, j in enumerate(order):
        x, y, w, h = boxes[j]; print("  %d: x=%d y=%d  %dx%d  面積 %d" % (r + 1, x, y, w, h, comps[j][2]))
    if a.list: return
    if len(a.names) != len(comps):
        print("ERROR 名前の数(%d)と、見つかった数(%d)が合いません。--list で下見して、--names か --merge/--min-area を直してください" % (len(a.names), len(comps))); sys.exit(1)
    os.makedirs(a.out, exist_ok=True)
    tiles = []
    for name, j in zip(a.names, order):
        i, (x, y, w, h), area = comps[j]
        x0, y0 = max(0, x - a.pad), max(0, y - a.pad); x1, y1 = min(W, x + w + a.pad), min(H, y + h + a.pad)
        region = (lab[y0:y1, x0:x1] == i)
        region = cv2.dilate(region.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))).astype(bool)
        al = alpha[y0:y1, x0:x1] * region
        out = np.dstack([fg[y0:y1, x0:x1], al * 255.0]).round().astype(np.uint8)
        out[..., :3][al < 0.01] = 0
        im = Image.fromarray(out, "RGBA"); im.save(os.path.join(a.out, name + ".png")); tiles.append((name, im))
        print("保存 %s.png (%dx%d)" % (name, im.width, im.height))
    # 確認用: 市松模様の上に並べる
    cols = 4; cw = max(t[1].width for t in tiles) + 20; ch = max(t[1].height for t in tiles) + 40
    rowsn = (len(tiles) + cols - 1) // cols; sheet = Image.new("RGB", (cols * cw, rowsn * ch), (200, 200, 200))
    d = ImageDraw.Draw(sheet)
    for q in range(0, sheet.width, 20):
        for r in range(0, sheet.height, 20):
            if (q // 20 + r // 20) % 2: d.rectangle([q, r, q + 19, r + 19], fill=(235, 235, 235))
    for t, (name, im) in enumerate(tiles):
        ox, oy = (t % cols) * cw + 10, (t // cols) * ch + 30; sheet.paste(im, (ox, oy), im); d.text((ox, oy - 18), name, fill=(0, 0, 0))
    sheet.save(os.path.join(a.out, "_preview.png")); print("確認用: %s" % os.path.join(a.out, "_preview.png"))


if __name__ == "__main__":
    main()
