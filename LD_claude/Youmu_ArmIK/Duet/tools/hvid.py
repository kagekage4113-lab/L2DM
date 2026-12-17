import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from common import F
import composite as cp
s=(1,.35,0,.8,1,.5,.5,1); box=(470,560,1260,1250); sc=.6
W=int((box[2]-box[0])*sc); H=int((box[3]-box[1])*sc)
out='/root/work/youmu/hinge_out/frames'; os.makedirs(out,exist_ok=True)
N=48; k=0
path=[(t, -30*t, 135*t) for t in np.linspace(0,1,N)]
path=path+path[::-1]
for i,(t,u,f) in enumerate(path):
    G=Image.new('RGB',(2*W,H+34),'white'); d=ImageDraw.Draw(G)
    for j,(lab,hg) in enumerate((('Unityで見た形','old'),('新しい曲げ方','.5,1,3,2'))):
        C=cp.scene((u,f)+s,(u,f)+s,hg).crop(box).resize((W,H),Image.LANCZOS)
        bg=Image.new('RGBA',C.size,(226,232,238,255)); bg.alpha_composite(C); G.paste(bg.convert('RGB'),(j*W,34))
        d.text((j*W+8,6),f'{lab}  肩{u:.0f} 肘{f:.0f}',fill='black',font=F)
    G.save(f'{out}/{i:03d}.png')
