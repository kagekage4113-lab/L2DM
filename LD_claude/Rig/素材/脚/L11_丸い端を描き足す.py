import numpy as np, sys
from PIL import Image
P,OUT=sys.argv[1],sys.argv[2]
im=np.asarray(Image.open(P).convert('RGB')).astype(float)
g=im[...,1];r=im[...,0];b=im[...,2]
fg=~((g>170)&(r<140)&(b<140))
ys,xs=np.nonzero(fg); top=ys.min()
row=np.nonzero(fg[top+3])[0]; xl,xr=row.min(),row.max()
xc=(xl+xr)/2; hw=(xr-xl)/2+0.5; h=(xr-xl)/3
line=np.array([50,30,18.]); lw=3.2
GREEN=np.array([0,255,0.])
out=im.copy(); y0=int(top-h-4)
for y in range(y0, top):
    for x in range(int(xl-3), int(xr+4)):
        dx=(x-xc)/hw; dy=(top-y)/h; rr=np.hypot(dx,dy)
        gn=np.hypot(dx/hw,dy/h)
        dist=(1-rr)*rr/gn if rr>1e-6 else min(hw,h)
        ym=top+3
        skin=im[ym,x] if fg[ym,x] and not (im[ym,x].sum()<300) else im[top+40,int(xc)]
        if dist<=-0.5: col=GREEN
        elif dist<0.5: a=dist+0.5; col=GREEN*(1-a)+line*a
        elif dist<lw: col=line
        elif dist<lw+1: a=dist-lw; col=line*(1-a)+skin*a
        else: col=skin
        out[y,x]=col
o=Image.fromarray(out.clip(0,255).astype(np.uint8)); o.save(OUT)
o.crop((int(xl-60),y0-60,int(xr+60),top+160)).resize((2*(int(xr-xl)+120),2*(top+160-y0+60))).save(OUT+'.crop.png')
print('top',top,'cap h',round(h),'width',xr-xl)
