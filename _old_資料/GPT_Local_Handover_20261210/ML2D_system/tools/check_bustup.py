#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ML2D 立ち絵フォーマットの、自動でできる確認(左右対称・中央・背景・縁)。

使い方: python Tools/check_bustup.py 立ち絵.png [--bg 00FF00]
  - 背景が透過なら、そのまま。単色の背景なら --bg でその色(16進)を指定すると、人物だけを取り出して調べる。
必要: python3, numpy, Pillow
"""
import argparse, sys
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("image"); ap.add_argument("--bg", default=None)
    a = ap.parse_args()
    im = Image.open(a.image).convert("RGBA"); arr = np.asarray(im).astype(int); H, W = arr.shape[:2]
    if a.bg:
        c = [int(a.bg[i:i + 2], 16) for i in (0, 2, 4)]
        fg = np.abs(arr[..., :3] - np.array(c)).sum(axis=2) > 60
    else:
        fg = arr[..., 3] > 8
    ys, xs = np.nonzero(fg)
    if len(xs) == 0: print("ERROR 人物が見つかりません(背景の指定を確認)"); sys.exit(1)
    errs, warns = [], []
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    cx = (x0 + x1) / 2.0 / W
    if abs(cx - 0.5) > 0.06: warns.append("人物が左右の真ん中にない(中心 %.1f%%)" % (cx * 100))
    c = int(round((x0 + x1) / 2.0)); w = min(c, W - c)
    L = fg[:, c - w:c]; R = fg[:, c:c + w][:, ::-1]
    iou = (L & R).sum() / max(1, (L | R).sum())
    if iou < 0.80: errs.append("左右対称ではない(左右反転との一致 %.0f%%)。斜めを向いている/ポーズが非対称の疑い" % (iou * 100))
    elif iou < 0.90: warns.append("左右の一致がやや低い(%.0f%%)。ポーズや飾りが非対称" % (iou * 100))
    if y0 > H * 0.08: warns.append("頭の上に余白が大きい(上端から %.0f%%)" % (y0 / H * 100))
    if y1 < H - 2: warns.append("下端で人物が切れていない(体の下が見えている)。バストアップなら、画面の下端で切る")
    # 背景の単色性(四隅)
    if a.bg is None and arr[..., 3].min() > 250: warns.append("背景が透過ではない。--bg で背景色を指定してください")
    print("検査: %s (%dx%d) / 人物の範囲 x %d-%d, y %d-%d / 中心 %.1f%% / 左右一致 %.0f%%" % (a.image, W, H, x0, x1, y0, y1, cx * 100, iou * 100))
    for m in errs: print("ERROR", m)
    for m in warns: print("WARN ", m)
    print("結果: ERROR %d / WARN %d" % (len(errs), len(warns)))
    print("※ 口が閉じている・手が無い・前髪が目にかからない、などは、目で確認してください(ML2D_立ち絵フォーマット.md の 9章)")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
