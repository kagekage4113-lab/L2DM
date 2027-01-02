#!/usr/bin/env python3
"""review.sh 用: 1体ごとの絵の一覧と、全体のまとめを作る。  review_sheet.py <作業> <出力> <キャラ ...>"""
import glob, json, os, struct, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
W, OUT, NAMES = sys.argv[1], sys.argv[2], sys.argv[3:]
# 気にする境目。裏返りは1つでも、伸びは 99% の三角形が元の2.5倍まで、毛先の開きとぴくつきは見て分かる大きさ
STRETCH, GAP, JITTER = 2.5, 22.0, 3.0


def font(n):
    """日本語の書ける字を探す。無ければ None(番号だけ書く)"""
    try: f = subprocess.run(['fc-list', ':lang=ja', 'file'], capture_output=True, text=True).stdout.split('\n')
    except OSError: f = []
    f = [x.strip().rstrip(':') for x in f if x.strip()] + [p for p in ('C:/Windows/Fonts/meiryo.ttc', 'C:/Windows/Fonts/msgothic.ttc') if os.path.exists(p)]
    f.sort(key=lambda p: ('unifont' in p.lower(), 'bold' in p.lower(), p)); return ImageFont.truetype(f[0], n) if f else None


def pic(path):
    b = open(path, 'rb').read(); w, h = struct.unpack('<ii', b[:8]); return Image.fromarray(np.frombuffer(b[8:], np.uint8).reshape(h, w, 3))


def sheet(c, rep):
    d = f'{W}/o_{c}'; f = font(14); cells = []
    for p in rep['poses']:
        bad = [m for m in p['meshes'] if m['flipped'] or m['stretchP99'] > STRETCH]; im = [pic(f'{d}/{p["id"]}_bust.rgb')]; z = f'{d}/{p["id"]}_face.rgb'
        if os.path.exists(z): im.append(pic(z))
        cells.append((p['name'] if f else p['id'], im, bool(bad)))
    for i in range(6): cells.append((f'髪 {i + 1}' if f else f'hair {i + 1}', [pic(f'{d}/hair_{i}.rgb')], False))
    w = max(i.width for _, im, _ in cells for i in im) + 6; rows, cols = [], 9; big = [x for x in cells if len(x[1]) == 2]; small = [x for x in cells if len(x[1]) == 1]
    for group in (big, small): rows += [group[i:i + cols] for i in range(0, len(group), cols)]
    hs = [max(sum(i.height for i in im) for _, im, _ in r) + 24 for r in rows]; S = Image.new('RGB', (w * cols, sum(hs)), 'white'); g = ImageDraw.Draw(S); y = 0
    for r, h in zip(rows, hs):
        for k, (name, im, bad) in enumerate(r):
            g.text((k * w + 4, y + 3), name + (' ※' if bad else ''), fill=(200, 30, 30) if bad else (40, 40, 40), font=f); t = y + 22
            for i in im: S.paste(i, (k * w + 2, t)); t += i.height
        y += h
    S.save(f'{OUT}/{c}.jpg', quality=90)


lines = []
for c in NAMES:
    p = f'{W}/o_{c}/report.json'
    if not os.path.exists(p): lines.append((99999, f'| {c} | 止まった | | | | |')); continue
    rep = json.load(open(p, encoding='utf8')); rep['character'] = c; json.dump(rep, open(f'{OUT}/{c}.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1); sheet(c, rep)
    num = lambda x: 1e9 if x == 'inf' else x
    flips = {}; worst = (0, '', '')
    for q in rep['poses']:
        for m in q['meshes']:
            m['stretchP99'] = num(m['stretchP99']); m['stretchMax'] = num(m['stretchMax'])
            if m['flipped']: flips.setdefault(m['mesh'], {})[q['name']] = m['flipped']
            if m['stretchP99'] > worst[0]: worst = (m['stretchP99'], m['mesh'], q['name'])
    jit = max(max(v['headMax'], v['hairP99']) for v in rep['motion'].values()); gap = rep['fringe']['maxGapPx']; n = sum(sum(v.values()) for v in flips.values())
    f = '、'.join(f'{k} {sum(v.values())}(いちばん多いのは「{max(v, key=v.get)}」)' for k, v in sorted(flips.items(), key=lambda x: -sum(x[1].values()))[:3]) or 'なし'
    mark = lambda bad, s: f'**{s}**' if bad else s
    lines.append((n * 10 + worst[0] + jit, f'| [{c}]({c}.jpg) | {mark(n > 0, f)} | {mark(worst[0] > STRETCH, f"{worst[0]:.2f}倍 {worst[1]}「{worst[2]}」")} | {mark(gap > GAP, f"{gap:.1f}px")} | {mark(jit > JITTER, f"{jit:.2f}")} | {rep["note"] or "なし"} |'))
head = f'''# 出来ばえの自動の点検

上ほど、見た方がよい所が多い。**太字**は、決めた境目を超えた所(裏返り 1つ以上、伸び {STRETCH}倍、毛先の開き {GAP:.0f}px、ぴくつき {JITTER:.0f})。数字は「見る所」を教えるだけなので、絵の一覧(※の付いた姿勢)を目で見て決める。

| キャラ | 網目の裏返り | いちばん伸びた所(99%の三角形) | 首を振った時の前髪の開き | 動きのぴくつき(px/コマ²) | 注意 |
|---|---|---|---|---|---|
'''
open(f'{OUT}/まとめ.md', 'w', encoding='utf8').write(head + '\n'.join(l for _, l in sorted(lines, key=lambda x: -x[0])) + '\n'); print(open(f'{OUT}/まとめ.md', encoding='utf8').read())
