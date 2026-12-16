import sys,math; sys.path.insert(0,'/root/work/mokou/mesh')
from scene import *
from ik import LimitedIK
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
def pose(m,T,n=240):
    k=LimitedIK(m.S,m.E,m.Wr)
    for i in range(n): k.solve(T)
    return k
def metrics(m,P):
    A0=tri_area(m.V0,m.T); A=tri_area(P,m.T); r=A/A0
    flips=int((r<=0).sum())
    e=lambda Q:np.concatenate([np.hypot(*(Q[m.T[:,i]]-Q[m.T[:,(i+1)%3]]).T) for i in range(3)])
    s=e(P)/e(m.V0)
    return dict(flips=flips, area_min=round(float(r.min()),3), area_max=round(float(r.max()),3),
                edge_min=round(float(s.min()),3), edge_max=round(float(s.max()),3))
def render_pair(m,kL,kR,front='L',crop=(380,560,1350,1320),marks=True):
    cv=body_canvas()
    PL=m.deform(kL.tu,kL.tf); PR=m.deform(kR.tu,kR.tf)
    order=[('R',PR),('L',PL)] if front=='L' else [('L',PL),('R',PR)]
    for nm,P in order: draw_arm(cv,m,P,mirror=(nm=='R'))
    im=to_img(cv)
    if marks:
        d=ImageDraw.Draw(im)
        for k,mir in ((kL,False),(kR,True)):
            for p in k.joints():
                x,y=p; x=2*CX-x if mir else x
                d.ellipse((x-5,y-5,x+5,y+5),outline=(0,0,255),width=2)
    return im.crop(crop) if crop else im, PL, PR
if __name__=='__main__':
    m=MeshArm()
    TL=np.array([930,880.]); TR=np.array([940,935.])   # poses.py の「腕組み」と同じ目標
    kL=pose(m,TL); kR=pose(m,TR)
    for nm,k,T in (('左',kL,TL),('右',kR,TR)):
        S,e,w=k.joints(); print(nm,'内角',round(k.interior(),1),'手首と目標の差',round(float(np.hypot(*(w-T))),1),'肩の回り',round(math.degrees(k.tu),1))
    im,PL,PR=render_pair(m,kL,kR)
    print('網目 左',metrics(m,PL),'右',metrics(m,PR))
    im.save('cross.png')
