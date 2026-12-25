import numpy as np, json, types, sys, os
from PIL import Image
sys.path.insert(0,'/root/work/youmu/wt/ld'); import ldlib as L
R='/root/work/youmu/wt'; lg=json.load(open('/root/work/mouthfix/log.json')); mn=lg['new']; r=lg['r']; dxf,dyf=lg['shift']
a=np.array(Image.open(R+'/chars/OpenekoFull/source/立ち絵.png').convert('RGBA')); H,W=a.shape[:2]
curves={'mouth_closed':{},'mouth_smile':dict(corner=3*r),'mouth_flat':dict(corner=-4*r),'mouth_frown':dict(corner=-9*r,sag_add=-2*r),'mouth_omega':dict(shape='omega'),'mouth_chevron':dict(shape='chevron'),'mouth_smirk':dict(shape='smirk')}
full={n:L.curve_mouth(mn,H,W,**kw) for n,kw in curves.items()}
sheet=('mouth_a','mouth_i','mouth_u','mouth_o','mouth_joy','mouth_e')
dx,dy=int(round(dxf)),int(round(dyf))
def shift(e):
    s=np.zeros_like(e); h,w=e.shape[:2]; ys0,ys1=max(0,dy),min(h,h+dy); xs0,xs1=max(0,dx),min(w,w+dx)
    s[ys0:ys1,xs0:xs1]=e[ys0-dy:ys1-dy,xs0-dx:xs1-dx]; return s
def unity(folder):
    lay=json.load(open(folder+'/Layout/rough_layout.json')); assert (lay['canvasW'],lay['canvasH'])==(W,H)
    mi=[i for i in lay['items'] if i['name']=='mouth'][0]; P=folder+'/Parts/'
    w,h=Image.open(P+'mouth_closed.png').size; bx=(mi['x'],mi['y'],mi['x']+w,mi['y']+h)
    for n,f in full.items():
        c=f[bx[1]:bx[3],bx[0]:bx[2]]; assert abs(f[...,3].sum()-c[...,3].sum())<1, (folder,n)
        if not os.path.exists(P+n+'.png'): continue
        assert Image.open(P+n+'.png').size==(w,h); L.save_rgba(c,P+n+'.png')
    for n in sheet:
        if os.path.exists(P+n+'.png'):
            e=np.array(Image.open(P+n+'.png').convert('RGBA')).astype(np.float32)/255; s=shift(e); assert abs(e[...,3].sum()-s[...,3].sum())<1,(folder,n); L.save_rgba(s,P+n+'.png')
    print('直した', folder, bx)
def layers(folder):
    for n,f in full.items(): L.save_rgba(f,folder+'/'+n+'.png')
    for n in sheet:
        p=folder+'/'+n+'.png'
        if os.path.exists(p):
            e=np.array(Image.open(p).convert('RGBA')).astype(np.float32)/255; L.save_rgba(shift(e),p)
    print('直した', folder)
unity(R+'/unity_test/Assets/LD/OpenekoFull_Nod'); layers(R+'/chars/OpenekoFull/out/layers')
