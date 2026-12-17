import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from rr import render, origin
from common import F
side=sys.argv[1]; out=sys.argv[2]; s=tuple(float(v) for v in sys.argv[3].split(','))
rows=[tuple(r.split('=')) for r in sys.argv[4].split(';')]
US=[float(v) for v in sys.argv[5].split(',')]; fl=float(sys.argv[6])
tiles=[]
for lab,hg in rows:
    os.environ.pop('HINGE',None)
    if hg!='old': os.environ['HINGE']=hg
    tiles.append([r['img'] for r in render(side,[(u,fl)+s for u in US],'sg')])
ref=render(side,[(0,float(open('/root/work/youmu/cs/joints_'+side+'.txt').read().split()[0])*0+0)+s],'sr')[0]['img'] if False else None
a=np.zeros(tiles[0][0].shape[:2],bool)
for row in tiles:
    for im in row: a|=im[...,3]>0
ys,xs=np.nonzero(a); x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max()
sc=float(os.environ.get('SC','.45')); W=int((x1-x0)*sc); H=int((y1-y0)*sc)
j=[float(v) for v in open(f'/root/work/youmu/cs/joints_{side}.txt').read().split()]; ox,oy=origin(side)
C=Image.new('RGB',(150+W*len(US),40+H*len(rows)),'white'); d=ImageDraw.Draw(C)
for k,u in enumerate(US): d.text((150+k*W+5,8),f'肩{u:g} 肘{fl:g}',fill='black',font=F)
for r,(lab,_) in enumerate(rows):
    d.text((3,40+r*H+H//2),lab,fill='black',font=F)
    for k,im in enumerate(tiles[r]):
        t=Image.fromarray(im[y0:y1,x0:x1],'RGBA').resize((W,H),Image.LANCZOS); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
        dd=ImageDraw.Draw(bg); sx,sy=(j[0]-ox-x0)*sc,(j[1]-oy-y0)*sc; dd.ellipse((sx-3,sy-3,sx+3,sy+3),outline=(255,0,0,255))
        C.paste(bg.convert('RGB'),(150+k*W,40+r*H))
C.save(out); print(C.size)
