import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from rr import render
from common import F
side=sys.argv[1]; out=sys.argv[2]; s=tuple(float(v) for v in sys.argv[3].split(','))
rows=[tuple(r.split('=')) for r in sys.argv[4].split(';')]   # label=corner,bend,pin  (label=old で今の形)
FL=[int(v) for v in (sys.argv[5] if len(sys.argv)>5 else '30,90,115,135').split(',')]; u=float(sys.argv[6]) if len(sys.argv)>6 else -20
for k in ('REACHR','FADER'): os.environ.pop(k,None)
tiles=[]
for lab,hg in rows:
    os.environ.pop('HINGE',None)
    if hg!='old': os.environ['HINGE']=hg
    tiles.append([r['img'] for r in render(side,[(u,f)+s for f in FL],'hg')])
a=np.zeros(tiles[0][0].shape[:2],bool)
for row in tiles:
    for im in row: a|=im[...,3]>0
ys,xs=np.nonzero(a); x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max()
sc=float(os.environ.get('SC','.5')); W=int((x1-x0)*sc); H=int((y1-y0)*sc)
C=Image.new('RGB',(150+W*len(FL),40+H*len(rows)),'white'); d=ImageDraw.Draw(C)
for k,f in enumerate(FL): d.text((150+k*W+5,8),f'肘{f}',fill='black',font=F)
for r,(lab,_) in enumerate(rows):
    d.text((3,40+r*H+H//2),lab,fill='black',font=F)
    for k,im in enumerate(tiles[r]):
        t=Image.fromarray(im[y0:y1,x0:x1],'RGBA').resize((W,H),Image.LANCZOS); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
        C.paste(bg.convert('RGB'),(150+k*W,40+r*H))
C.save(out); print(C.size)
