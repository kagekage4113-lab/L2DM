# 腕だけを並べる: side out settings "label=hg[|seam[|line]];..." "u,f;u,f;..."
import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from rr import render
from common import F
side=sys.argv[1]; out=sys.argv[2]; s=tuple(float(v) for v in sys.argv[3].split(','))
rows=[tuple(r.split('=')) for r in sys.argv[4].split(';')]
P=[tuple(float(v) for v in q.split(',')) for q in sys.argv[5].split(';')]
tiles=[]
for lab,hg in rows:
    for k in ('HINGE','SEAM','SEAMLINE'): os.environ.pop(k,None)
    q=hg.split('|'); os.environ['HINGE']=q[0]
    if len(q)>1: os.environ['SEAM']=q[1]
    if len(q)>2: os.environ['SEAMLINE']=q[2]
    tiles.append([r['img'] for r in render(side,[p+s for p in P],'ag')])
a=np.zeros(tiles[0][0].shape[:2],bool)
for row in tiles:
    for im in row: a|=im[...,3]>0
ys,xs=np.nonzero(a); x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max()
sc=float(os.environ.get('SC','.5')); W=int((x1-x0)*sc); H=int((y1-y0)*sc)
C=Image.new('RGB',(150+W*len(P),40+H*len(rows)),'white'); d=ImageDraw.Draw(C)
for k,p in enumerate(P): d.text((150+k*W+5,8),f'肩{p[0]:g} 肘{p[1]:g}',fill='black',font=F)
for r,(lab,_) in enumerate(rows):
    d.text((3,40+r*H+H//2),lab,fill='black',font=F)
    for k,im in enumerate(tiles[r]):
        t=Image.fromarray(im[y0:y1,x0:x1],'RGBA').resize((W,H),Image.LANCZOS); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
        C.paste(bg.convert('RGB'),(150+k*W,40+r*H))
C.save(out); print(C.size)
