# legs_check.sh 用: 立ち絵の部品と骨から、脚を分けた素材(ld/rig/legs.py)と、仮の Unity で組み立てる材料を作る。
#   python3 legs_prep.py <Parts と Layout のあるフォルダ> <rig.json のあるフォルダ> <出力>
#   avatar.txt: size 幅 高さ / item 名前 親 x y 絵の幅 絵の高さ 描く順 / tex 名前 ファイル。絵は 1行目 "幅 高さ"、続けて上の行から RGBA
import os, shutil, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rig import legs as G


def raw(im, p):
    with open(p, 'wb') as f:
        f.write(f'{im.shape[1]} {im.shape[0]}\n'.encode() + im.tobytes())


parts, rig, out = sys.argv[1:4]
G.write(parts, rig, out, log=lambda m: print('  ', m))
shutil.copy(os.path.join(rig, 'rig.json'), out)
ls, L = G.Layers(parts), []
L.append(f'size {ls.W} {ls.H}')
for i, it in enumerate(ls.items):
    raw(it['im'], f'{out}/{i}.bin')
    L.append(f"item {it['name']} {it['parent'] or '-'} {it['x']} {it['y']} {it['im'].shape[1]} {it['im'].shape[0]} {it['order']} {i}.bin")
for n in ('leg_L', 'leg_R', 'body_rest'):
    if os.path.exists(f'{out}/{n}.png'):
        raw(np.asarray(Image.open(f'{out}/{n}.png').convert('RGBA')), f'{out}/{n}.bin'); L.append(f'tex {n} {n}.bin')
open(f'{out}/avatar.txt', 'w').write('\n'.join(L) + '\n')
