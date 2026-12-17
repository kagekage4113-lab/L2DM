import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from common import F
import composite as cp
s=(1,.35,0,.8,1,.5,.5,1); box=(470,560,1260,1060); sc=.7
W=int((box[2]-box[0])*sc); H=int((box[3]-box[1])*sc)
out='/root/work/youmu/seam/frames'
path=[(u,20) for u in np.linspace(0,90,30)]+[(u,20+80*(90-u)/130) for u in np.linspace(90,-40,40)]+[(u,100*(u/-40)) for u in np.linspace(-40,0,16)]
for i,(u,f) in enumerate(path):
    G=Image.new('RGB',(2*W,H+34),'white'); d=ImageDraw.Draw(G)
    for j,(lab,hg) in enumerate((('前(243798b)','.5,1,3,2'),('脇を留める+線','.5,1,3,2|3|1'))):
        C=cp.scene((u,f)+s,(u,f)+s,hg).crop(box).resize((W,H),Image.LANCZOS)
        bg=Image.new('RGBA',C.size,(226,232,238,255)); bg.alpha_composite(C); G.paste(bg.convert('RGB'),(j*W,34))
        d.text((j*W+8,6),f'{lab}  肩{u:.0f} 肘{f:.0f}',fill='black',font=F)
    G.save(f'{out}/{i:03d}.png')
print(len(path))
