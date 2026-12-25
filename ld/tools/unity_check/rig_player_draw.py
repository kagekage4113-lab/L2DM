#!/usr/bin/env python3
"""rig_player_run の draw が出した絵(<番号>_<コマ>.rgb)を、姿勢ごとに横へ並べた1枚にする。
  python3 rig_player_draw.py <draw の出力> <out.jpg> <姿勢の名前,…>"""
import glob, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def read(f):
    b = open(f, 'rb').read(); w, h = struct.unpack('<ii', b[:8]); return Image.fromarray(np.frombuffer(b[8:], np.uint8).reshape(h, w, 3))


src, out, names = sys.argv[1], sys.argv[2], sys.argv[3].split(',')
rows = [(n, [read(f) for f in sorted(glob.glob(f'{src}/{k}_*.rgb'))]) for k, n in enumerate(names)]; rows = [r for r in rows if r[1]]
m = np.max([np.abs(np.array(i).astype(int) - 237).max(2) > 6 for _, im in rows for i in im], 0); ys, xs = np.where(m); H, W = m.shape
x0, x1, y0, y1 = max(0, xs.min() - 6), min(W, xs.max() + 7), max(0, ys.min() - 6), min(H, ys.max() + 7); w, h = x1 - x0, y1 - y0
fonts = [f for f in glob.glob('/usr/share/fonts/**/*', recursive=True) if f.lower().endswith(('ttc', 'otf', 'ttf')) and any(k in f.lower() for k in ('cjk', 'gothic', 'ipa'))]; ft = ImageFont.truetype(sorted(fonts)[0], 18) if fonts else None
S = Image.new('RGB', (w * max(len(im) for _, im in rows), (h + 26) * len(rows)), (237,) * 3); D = ImageDraw.Draw(S)
for r, (n, im) in enumerate(rows):
    for c, i in enumerate(im): S.paste(i.crop((x0, y0, x1, y1)), (c * w, r * (h + 26) + 26))
    if ft: D.text((8, r * (h + 26) + 2), n, fill=(40, 40, 40), font=ft)
S.save(out, quality=88)
