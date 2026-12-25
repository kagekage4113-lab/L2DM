# rig_core_check.sh 用: 共通の部品を試す材料(部品の絵・骨・姿勢)を、リポジトリにある妖夢の絵から作る。 python3 rig_core_prep.py <unity_test/Assets> <出力>
#   関節の位置は試験用に手で置いた値(絵から測るのは ld/rig/measure.py の仕事)。部品そのものにはキャラごとの値は無い。
#   out/<名前>/rgba.bin(1行目 "幅 高さ 左上x 左上y"、続けて上の行から RGBA)、spec.txt(骨・関節の列・姿勢)
import json, os, sys
import numpy as np
from PIL import Image
A, OUT = sys.argv[1], sys.argv[2]
Y = A + '/LD/Youmu04'
lay = json.load(open(Y + '/Layout/rough_layout.json'))


def flat(names, box):
    C = Image.new('RGBA', (lay['canvasW'], lay['canvasH']), (0, 0, 0, 0))
    for it in sorted(lay['items'], key=lambda i: i['order']):
        if it['active'] and names(it['png']):
            im = Image.open(f"{Y}/Parts/{it['png']}.png").convert('RGBA')
            C.alpha_composite(im.transpose(Image.FLIP_LEFT_RIGHT) if it['flip'] else im, (it['x'], it['y']))
    return C.crop(box), box[:2]


HEAD = lambda n: n.startswith(('neck', 'face', 'eye', 'mouth', 'brow', 'hair', 'acc'))
# 名前 頭x 頭y 先x 先y 太さ
B = {'Hips': (862, 1060, 862, 985, 300), 'Spine': (862, 985, 862, 860, 235), 'Chest': (862, 860, 862, 620, 265),
     'Neck': (864, 612, 864, 545, 74), 'Head': (864, 545, 864, 230, 74),
     'RightUpperLeg': (782, 1120, 786, 1635, 190), 'RightLowerLeg': (786, 1635, 786, 2085, 104), 'RightFoot': (786, 2085, 796, 2235, 66),
     'LeftUpperLeg': (946, 1120, 941, 1635, 190), 'LeftLowerLeg': (941, 1635, 941, 2085, 104), 'LeftFoot': (941, 2085, 931, 2235, 66)}
parts = {}
body, _ = flat(lambda n: n == 'body', (0, 0, lay['canvasW'], lay['canvasH']))
legs = [('右脚', 'Right', (560, 1000, 862, 2300)), ('左脚', 'Left', (862, 1000, 1160, 2300))]
P = [(h, k, a) for h in (-15, 0, 20, 45) for k in (0, 30, 60, 90, 120, 140) for a in (-20, 0, 20)]
for nm, s, box in legs:
    parts[nm] = (body.crop(box), box[:2], [s + 'UpperLeg', s + 'LowerLeg', s + 'Foot'], 1, P)
parts['胴'] = (body.crop((560, 560, 1160, 1300)), (560, 560), ['Hips', 'Spine', 'Chest'], 0, [(a, b) for a in range(-10, 11, 5) for b in range(-10, 11, 5)])
im, o = flat(HEAD, (560, 100, 1200, 1000))
parts['首と頭'] = (im, o, ['Neck', 'Head'], 1, [(a, b) for a in range(-15, 16, 5) for b in range(-15, 16, 5)])
im, o = flat(lambda n: n == 'neck', (560, 100, 1200, 1000))
parts['首'] = (im, o, ['Neck', 'Head'], 1, [(a, b) for a in range(-15, 16, 5) for b in range(-15, 16, 5)])
# 仮の脚: 腕の絵を脚とみなして、同じ設定の膝で曲げる(設計.md の確かめ方)
a = json.load(open(Y + '/Arms/R/arm_layout.json'))
arm, tl = Image.open(Y + '/Arms/R/arm.png').convert('RGBA'), (round(a['armTopLeft']['x']), round(a['armTopLeft']['y']))
S, E, W = [np.array([a[k]['x'], a[k]['y']]) for k in ('shoulder', 'elbow', 'wrist')]
B2 = dict(B, RightUpperLeg=(*S, *E, 65), RightLowerLeg=(*E, *W, 65), LeftUpperLeg=(*(S + [400, 0]), *(E + [400, 0]), 65))
parts['仮の脚'] = (arm, tl, ['RightUpperLeg', 'RightLowerLeg'], 1, [(h, k) for h in range(-15, 46, 15) for k in range(0, 141, 10)])
for nm, (im, o, chain, pin, poses) in parts.items():
    d = f'{OUT}/{nm}'
    os.makedirs(d, exist_ok=True)
    im.save(d + '/part.png')
    open(d + '/rgba.bin', 'wb').write(f'{im.width} {im.height} {o[0]} {o[1]}\n'.encode() + im.tobytes())
    with open(d + '/spec.txt', 'w') as f:
        for k, v in (B2 if nm == '仮の脚' else B).items():
            f.write('bone ' + k + ' ' + ' '.join(repr(float(q)) for q in v) + '\n')
        f.write(f"chain {pin} {' '.join(chain)}\nstep 6\n")
        for p in poses:
            f.write('pose ' + ' '.join(repr(float(q)) for q in p) + '\n')
print(' '.join(parts))
