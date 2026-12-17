import json,sys,numpy as np
from PIL import Image
A='/root/work/youmu/wt/unity_test/Assets/LD/Youmu04/Arms/'
for s in 'LR':
    d=json.load(open(A+s+'/arm_layout.json')); im=np.array(Image.open(A+s+'/'+d['armTexture']).convert('RGBA'))
    h,w=im.shape[:2]
    open(f'alpha_{s}.bin','wb').write(f'{w} {h} 0 0\n'.encode()+im[:,:,3].tobytes())
    tl=d['armTopLeft']; J=[d['shoulder']['x'],d['shoulder']['y'],d['elbow']['x'],d['elbow']['y'],d['wrist']['x'],d['wrist']['y'],d['handCenter']['x'],d['handCenter']['y'],tl['x'],tl['y'],3,50,1]
    open(f'joints_{s}.txt','w').write(' '.join(repr(float(v)) for v in J))
