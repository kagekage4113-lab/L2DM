import sys, os, subprocess, numpy as np
sys.path.insert(0,'/root/work/youmu/expose'); from expose import *
from PIL import Image, ImageDraw
def rgba(side,u,p,k=1.):
    e={k2:v for k2,v in os.environ.items() if k2 not in ('HINGE','SEAM','SEAMLINE','TH','WF','WCAP','FSU','FFS','BILINEAR')}
    e.update(HINGE='1,1,3,2',SEAM='3',SEAMLINE='1',TH='0',WF='1',WCAP='8',BILINEAR='1')
    if k<1: e['FSU']=str(k)
    open('/tmp/vs_p.txt','w').write(' '.join(str(float(v)) for v in (u,p,1,.35,0,.8,1,.5,.5,1))+'\n')
    subprocess.run(['mono',CS+'/raster.exe',f'{CS}/alpha_{side}.bin',f'{CS}/joints_{side}.txt','/tmp/vs_p.txt',f'{CS}/rgba_{side}.bin','/tmp/vs_o.bin',str(OX),str(OY),str(CW),str(CH)],check=True,env=e)
    raw=np.fromfile('/tmp/vs_o.bin',np.uint8)[:CW*CH*4].reshape(CH,CW,4); return Image.fromarray(raw,'RGBA')
def heat(side,npz,below):
    d=np.load(npz); s=d['s']; mx=s.max(0); fl=(s<0).any(0)
    base=Image.new('RGBA',(CW,CH),(245,245,245,255)); 
    if below is not None: b=Image.fromarray(below,'RGBA'); b.putalpha(Image.fromarray((below[...,3]*.35).astype(np.uint8))); base.alpha_composite(b)
    arm=rgba(side,0,REST(side)); a=np.array(arm); a[...,3]=(a[...,3]*.45).astype(np.uint8); base.alpha_composite(Image.fromarray(a))
    dr=ImageDraw.Draw(base)
    for x,y,m,f in zip(d['cx']-OX,d['cy']-OY,mx,fl):
        c=(150,0,200) if f else (230,0,0) if m>2 else (255,140,0) if m>1.6 else (240,210,0) if m>1.3 else None
        if c: dr.rectangle([x-1,y-1,x+1,y+1],fill=c+(255,))
    return base
def REST(side):
    j=[float(v) for v in open(f'{CS}/joints_{side}.txt').read().split()]; S,E,W=np.array(j[0:2]),np.array(j[2:4]),np.array(j[4:6]); a,b=E-S,W-E
    return -math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a@b))
def onbg(im,below):
    base=Image.new('RGBA',(CW,CH),(245,245,245,255))
    if below is not None: base.alpha_composite(Image.fromarray(below,'RGBA'))
    base.alpha_composite(im); return base
