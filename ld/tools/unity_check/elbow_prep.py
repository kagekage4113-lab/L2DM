# elbow_check.sh 用: arm_layout.json と腕の絵から、確かめの材料(rgba.bin・joints.txt)を作る
#   rgba.bin: 1行目 "幅 高さ"、続けて上の行から RGBA。joints.txt: 肩・肘・手首・手の中心・絵の左上・網目の間隔・肩の向き・手を別の絵にするか
import json, sys, os
from PIL import Image
lay, step, sep, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
d = json.load(open(lay)); im = Image.open(os.path.join(os.path.dirname(lay), d['armTexture'])).convert('RGBA')
w, h = im.size
open(os.path.join(out, 'rgba.bin'), 'wb').write(f'{w} {h}\n'.encode() + im.tobytes())
hc = d.get('handCenter') or {'x': 2*d['wrist']['x']-d['elbow']['x'], 'y': 2*d['wrist']['y']-d['elbow']['y']}
J = [d['shoulder']['x'], d['shoulder']['y'], d['elbow']['x'], d['elbow']['y'], d['wrist']['x'], d['wrist']['y'], hc['x'], hc['y'],
     d['armTopLeft']['x'], d['armTopLeft']['y'], float(step), 50.0, float(sep)]
open(os.path.join(out, 'joints.txt'), 'w').write(' '.join(repr(float(v)) for v in J))
