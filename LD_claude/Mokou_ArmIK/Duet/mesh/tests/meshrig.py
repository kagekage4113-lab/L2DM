# 腕を1枚の網目にして、肩・肘・手首の支点を軸に伸び縮みさせる(関節の点そのものは動かない)
import sys, math, json, numpy as np
sys.path.insert(0,'/root/work/mokou')
import rig
from PIL import Image
for n in rig.IMG: rig.IMG[n]=Image.open(f'/root/work/mokou/parts/{n}_c.png')
W,H=rig.W,rig.H

def arm_texture(order=('hand','fore','upper'),pad=6):
    a=rig.Arm(); c=Image.new('RGBA',(W,H),(0,0,0,0))
    M=a.mats()
    for n in order: rig.draw(c,n,M[n])
    x0,y0,x1,y1=c.getbbox(); x0-=pad;y0-=pad;x1+=pad;y1+=pad
    return np.asarray(c.crop((x0,y0,x1,y1))).astype(np.float32)/255., (x0,y0)

def build_mesh(tex,org,step=6,thr=0.02):
    h,w=tex.shape[:2]; A=tex[...,3]
    nx=int(math.ceil(w/step)); ny=int(math.ceil(h/step))
    xs=np.minimum(np.arange(nx+1)*step,w-1); ys=np.minimum(np.arange(ny+1)*step,h-1)
    keep=np.zeros((ny,nx),bool)
    for j in range(ny):
        for i in range(nx):
            keep[j,i]=A[ys[j]:ys[j+1]+1, xs[i]:xs[i+1]+1].max()>thr
    # 1マス広げる(縁の半透明を切らない)
    k2=keep.copy(); k2[1:]|=keep[:-1]; k2[:-1]|=keep[1:]; k2[:,1:]|=keep[:,:-1]; k2[:,:-1]|=keep[:,1:]; keep=k2
    vid=-np.ones((ny+1,nx+1),int); V=[]; UV=[]; T=[]
    def v(i,j):
        if vid[j,i]<0: vid[j,i]=len(V); V.append((xs[i]+org[0],ys[j]+org[1])); UV.append((xs[i],ys[j]))
        return vid[j,i]
    for j in range(ny):
        for i in range(nx):
            if keep[j,i]:
                a,b,c,d=v(i,j),v(i+1,j),v(i+1,j+1),v(i,j+1); T+=[(a,b,c),(a,c,d)]
    V=np.array(V,float); T=np.array(T,int)
    a,b,c=V[T[:,0]],V[T[:,1]],V[T[:,2]]
    ar=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
    return V,np.array(UV,float),T[np.abs(ar)>1e-6]

def angdiff(a,b): return np.abs((a-b+np.pi)%(2*np.pi)-np.pi)

class Joint:
    """支点 J。親の向き(親の骨の側)と子の向きの間を、角度で 0→1 につなぐ。
    cone: 骨の向きからこの角度以内は動きを丸ごと親/子に合わせる(固い所)。
    reach: 支点からこの距離より遠い所は、どちら側かだけで 0/1 を決める(遠くの絵を曲げない)。"""
    def __init__(s,J,parent_dir,child_dir,cone_deg=20,reach=110,fade=40):
        s.J=np.array(J,float); s.ap=math.atan2(parent_dir[1],parent_dir[0]); s.ac=math.atan2(child_dir[1],child_dir[0])
        s.cone=math.radians(cone_deg); s.reach=reach; s.fade=fade
        s.axis=np.array(child_dir,float)/np.linalg.norm(child_dir)-np.array(parent_dir,float)/np.linalg.norm(parent_dir)
    def weight(s,P):
        d=P-s.J; r=np.hypot(d[:,0],d[:,1]); phi=np.arctan2(d[:,1],d[:,0])
        dp=np.maximum(angdiff(phi,s.ap)-s.cone,0); dc=np.maximum(angdiff(phi,s.ac)-s.cone,0)
        wa=np.where(dp+dc>1e-9, dp/np.maximum(dp+dc,1e-9), np.where(angdiff(phi,s.ac)<angdiff(phi,s.ap),1.,0.))
        wa=np.where(r<1e-6,.5,wa)
        wh=((d@s.axis)>0).astype(float)
        k=np.clip((r-s.reach)/s.fade,0,1); k=k*k*(3-2*k)
        return wa*(1-k)+wh*k

def rotate(P,c,ang):
    ca,sa=np.cos(ang),np.sin(ang); d=P-c
    return np.stack([c[0]+ca*d[:,0]-sa*d[:,1], c[1]+sa*d[:,0]+ca*d[:,1]],1)

class MeshArm:
    def __init__(s,step=6,cone=15,reach=100,fade=60,order=('hand','fore','upper'),shoulder_parent_deg=-50,wrist_bend=True):
        s.tex,s.org=arm_texture(order)
        s.V0,s.UV,s.T=build_mesh(s.tex,s.org,step)
        a=rig.Arm(); s.S,s.E,s.Wr=a.S,a.E,a.W
        # 手の向き: 手の絵の重心
        hm=np.asarray(rig.IMG['hand'])[...,3]>128; yy,xx=np.nonzero(hm); M=rig.base_aff('hand')
        hc=np.array([M[0,0]*xx.mean()+M[0,2], M[1,1]*yy.mean()+M[1,2]])
        up=s.E-s.S
        # 肩の固い側(体につながる側)の向き。None なら上腕の真反対。角度は画面の向き(右が0度、下が90度)
        pd=-up if shoulder_parent_deg is None else np.array([math.cos(math.radians(shoulder_parent_deg)),math.sin(math.radians(shoulder_parent_deg))])
        s.js=Joint(s.S,pd,up,cone,reach,fade)
        s.je=Joint(s.E,s.S-s.E,s.Wr-s.E,cone,reach,fade)
        s.jw=Joint(s.Wr,s.E-s.Wr,hc-s.Wr,cone,reach,fade)
        s.ws=s.js.weight(s.V0); s.we=s.je.weight(s.V0); s.ww=s.jw.weight(s.V0)
        if not wrist_bend: s.ww=np.zeros_like(s.ww)   # 手を別の絵にした時: 袖口は手首で曲げない
        # 肘から先の三角形を後に描く(深く曲げた内側で前腕が上に来る)
        key=(s.we+s.ww)[s.T].mean(1); s.T=s.T[np.argsort(key,kind='stable')]
    def deform(s,tu,tf,th=0.0):
        P=rotate(s.V0,s.Wr,th*s.ww); P=rotate(P,s.E,tf*s.we); P=rotate(P,s.S,tu*s.ws); return P
    def joints(s,tu,tf,th=0.0):
        E=rotate(s.E[None],s.S,tu)[0]; Wr=rotate(rotate(s.Wr[None],s.E,tf),s.S,tu)[0]; return s.S.copy(),E,Wr

def tri_area(P,T):
    a,b,c=P[T[:,0]],P[T[:,1]],P[T[:,2]]
    return 0.5*((b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0]))

def raster(canvas,tex,P,UV,T,mirror_cx=None):
    """三角形ごとにアフィンで絵を写す(双線形)。canvas: float RGBA (H,W,4)、上に重ねる。"""
    th,tw=tex.shape[:2]; Hc,Wc=canvas.shape[:2]
    if mirror_cx is not None: P=P.copy(); P[:,0]=2*mirror_cx-P[:,0]
    for t in T:
        p=P[t]; u=UV[t]
        x0=int(max(0,math.floor(p[:,0].min()))); x1=int(min(Wc-1,math.ceil(p[:,0].max())))
        y0=int(max(0,math.floor(p[:,1].min()))); y1=int(min(Hc-1,math.ceil(p[:,1].max())))
        if x1<x0 or y1<y0: continue
        M=np.array([[p[1,0]-p[0,0],p[2,0]-p[0,0]],[p[1,1]-p[0,1],p[2,1]-p[0,1]]])
        det=np.linalg.det(M)
        if abs(det)<1e-9: continue
        Mi=np.linalg.inv(M)
        ys,xs=np.mgrid[y0:y1+1,x0:x1+1]; qx=xs+.5-p[0,0]; qy=ys+.5-p[0,1]
        l1=Mi[0,0]*qx+Mi[0,1]*qy; l2=Mi[1,0]*qx+Mi[1,1]*qy; l0=1-l1-l2
        e=-1e-4; m=(l0>=e)&(l1>=e)&(l2>=e)
        if not m.any(): continue
        U=l0[m]*u[0,0]+l1[m]*u[1,0]+l2[m]*u[2,0]-.5; Vv=l0[m]*u[0,1]+l1[m]*u[1,1]+l2[m]*u[2,1]-.5
        U=np.clip(U,0,tw-1.001); Vv=np.clip(Vv,0,th-1.001)
        ix=U.astype(int); iy=Vv.astype(int); fx=(U-ix)[:,None]; fy=(Vv-iy)[:,None]
        c=(tex[iy,ix]*(1-fx)*(1-fy)+tex[iy,ix+1]*fx*(1-fy)+tex[iy+1,ix]*(1-fx)*fy+tex[iy+1,ix+1]*fx*fy)
        Y=ys[m]; X=xs[m]; dst=canvas[Y,X]; al=c[:,3:4]
        # 同じ画素を2つの三角形が覆う縁で二重に重ならないよう、まだ描いていない所だけ(同じ網目の中)
        canvas[Y,X]=c+dst*(1-al)   # 絵は色にアルファを掛けた形(premultiplied)で渡す
