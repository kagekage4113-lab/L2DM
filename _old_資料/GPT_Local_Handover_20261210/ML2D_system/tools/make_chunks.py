#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""揺らす「塊」の絵を作る(前髪を左・中・右に、リボンを左右の羽と中央の土台に)。霊夢で動いた割り方を、そのままツールにした。

  前髪:   hair_front.png → hair_front2_L / _C / _R(横に3分割。境目はなだらかに混ぜて、足すと元の絵になる)
          + hair_front2_base(上から途中までを不透明、下へ向かって消える土台。塊が揺れて境目が開いても、下が透けない)
  リボン: ribbon.png → ribbon_L / _R(外側は不透明、中央側はなだらかに消える羽) + ribbon_base(中央の帯だけの土台)
          土台は、羽が透けている所の下にだけ敷く(全体を二重に重ねない。重ねると動いたときに二重に見える)

使い方:
  python Tools/make_chunks.py hair   入力/hair_front.png  出力フォルダ
  python Tools/make_chunks.py ribbon 入力/ribbon.png      出力フォルダ
数字(割合)は --fade などで変えられる。キャラによって髪の形が違うときは、まず霊夢の数字で作ってから見る。
"""
import sys, os, argparse
import numpy as np
from PIL import Image

def smooth(x, a, b):
    t = np.clip((x - a) / max(1e-6, (b - a)), 0, 1)
    return t * t * (3 - 2 * t)

def save(rgb, a, path):
    out = np.dstack([rgb, np.clip(a, 0, 255).astype(np.uint8)]).astype(np.uint8)
    Image.fromarray(out, 'RGBA').save(path)

def hair(src, out, a):
    im = np.array(Image.open(src).convert('RGBA')); H, W = im.shape[:2]
    x = np.arange(W)[None, :] / W; y = np.arange(H)[:, None] / H
    R = smooth(x, a.r0, a.r1) * np.ones((H, 1)); L = (1 - smooth(x, a.l0, a.l1)) * np.ones((H, 1)); C = np.clip(1 - L - R, 0, 1)
    base = (1 - smooth(y, a.b0, a.b1)) * np.ones((1, W))
    al = im[:, :, 3].astype(float); rgb = im[:, :, :3]
    for n, w in (('L', L), ('C', C), ('R', R), ('base', base)):
        save(rgb, al * w, os.path.join(out, 'hair_front2_%s.png' % n))
    print('前髪を割った:', out)

def ribbon(src, out, a):
    im = np.array(Image.open(src).convert('RGBA')); H, W = im.shape[:2]
    x = np.arange(W)[None, :] / W
    L = (1 - smooth(x, a.s0, a.s1)) * np.ones((H, 1)); R = smooth(x, 1 - a.s1, 1 - a.s0) * np.ones((H, 1))
    base = ((x >= a.band0) & (x <= 1 - a.band0)).astype(float) * np.ones((H, 1))
    al = im[:, :, 3].astype(float); rgb = im[:, :, :3]
    save(rgb, al * L, os.path.join(out, 'ribbon_L.png')); save(rgb, al * R, os.path.join(out, 'ribbon_R.png'))
    save(rgb, al * base, os.path.join(out, 'ribbon_base.png'))
    print('リボンを割った:', out)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('kind', choices=['hair', 'ribbon']); ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--l0', type=float, default=0.30); ap.add_argument('--l1', type=float, default=0.455)
    ap.add_argument('--r0', type=float, default=0.57);  ap.add_argument('--r1', type=float, default=0.73)
    ap.add_argument('--b0', type=float, default=0.46);  ap.add_argument('--b1', type=float, default=0.70)
    ap.add_argument('--s0', type=float, default=0.30);  ap.add_argument('--s1', type=float, default=0.40)
    ap.add_argument('--band0', type=float, default=0.28)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    (hair if a.kind == 'hair' else ribbon)(a.src, a.out, a)
