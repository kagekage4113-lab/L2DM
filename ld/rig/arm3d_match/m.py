# 手の形をお手本の絵に合わせる道具の、共通の部分: 立体の手の読み込み(Dump)、お手本の部位(drawn)、写し方(raster)、一致率(score)、指の前後(order_of)
import numpy as np,cv2,pickle,sys,os
os.chdir(os.environ['LD_MATCH'])      # 作業フォルダ(run.sh が決める)
from scipy import ndimage as nd
from scipy.optimize import least_squares
W0=168; SIGN=dict(wave='open',peace='peace',good='good',heart='heart',point='point',ok='ok',cheer='fist',think='fist_back'); JA=dict(wave='手を振る',peace='ピース',good='いいね',heart='指ハート',point='指さす',ok='オーケー',cheer='グー',think='悩む')
CELL=pickle.load(open('cells.pkl','rb')); YO=['親指','人さし指','中指','薬指','小指']
class Dump:
    def __init__(s,f):
        b=open(f,'rb').read(); s.right,n,t=np.frombuffer(b,'i4',3); q=np.frombuffer(b,'f8',offset=12,count=(len(b)-12-4*t)//8); s.D,s.cx,s.cy,s.palm,s.wide=q[:5]; q=q[5:]; s.elbow,s.wrist,hx,hy,hz=q[:15].reshape(5,3); s.H=np.c_[hx,hy,hz]; q=q[15:]; s.line=q[:5*49*4].reshape(5,49,4); q=q[5*49*4:].reshape(n,13); s.v,s.n,s.r,s.along,s.far,s.part,s.share=q[:,:3],q[:,3:6],q[:,6:9],q[:,9],q[:,10],q[:,11].astype(int),q[:,12]; s.tri=np.frombuffer(b[-4*t:],'i4').reshape(-1,3)
        s.W=s.palm*.481; u=(s.wrist-s.elbow)[:2]; s.up=u/np.linalg.norm(u) if np.linalg.norm(u)>.2*np.linalg.norm(s.wrist-s.elbow) else np.array([0,1.]); s.sg=1 if s.right else -1; s.P=s.proj(s.v)
    def flat(s,p): g=s.D/np.maximum(.2*s.D,s.D-p[...,2]); return np.stack([s.cx+(p[...,0]-s.cx)*g,s.cy+(p[...,1]-s.cy)*g],-1)
    def proj(s,p):      # 手首から見て、手首の太さが1、右手として右・腕の先が上、奥行き
        q=(s.flat(p)-s.flat(s.wrist))/s.W; return np.stack([s.sg*(q[...,0]*s.up[1]-q[...,1]*s.up[0]),q[...,0]*s.up[0]+q[...,1]*s.up[1],(p[...,2]-s.wrist[2])/s.W],-1)
LAB={}
def drawn(name):
    """お手本の部位: 0 背景、1 手のひら、2〜6 親指〜小指。line: 中の線、dc: 線の無い付け根の境"""
    if name in LAB: return LAB[name]
    c=CELL[name]; w=c['w']; k=W0/w; sz=lambda i:cv2.resize(i,None,fx=k,fy=k,interpolation=cv2.INTER_AREA); al=sz(c['a']); li=sz(c['line']); P=c['P']*[k,k,1]; wx,wy=c['wrist'][0]*k,c['wrist'][1]*k; back=name=='fist_back'
    solid=nd.binary_erosion(al>.5,iterations=2); H,W=solid.shape; mk=np.zeros((H,W),np.int32); ok=lambda j:np.isfinite(P[j,0]) and P[j,2]>=.9
    for f in range(5):
        for j in range(4*f,4*f+3):
            if not np.isfinite(P[j,0]) or not np.isfinite(P[j+1,0]): continue
            a,b=P[j,:2],P[j+1,:2]
            if ok(j) and ok(j+1): a,b=a+(b-a)*.1,b-(b-a)*.15 if j==4*f+2 else b
            elif ok(j+1) and not ok(j) and j==4*f and f>0: a=a+(b-a)*(.75 if P[j,1]>P[j+1,1] else .9)
            elif ok(j+1) and j>4*f: a=a+(b-a)*.7
            else: continue
            if back and f>0: a=P[j,:2]+(b-P[j,:2])*.55
            cv2.line(mk,tuple(int(v) for v in a),tuple(int(v) for v in b),f+2,5)
    q=CUT.get(name)
    y=min(H-3,int(wy)); cv2.line(mk,(int(wx),y),(int(wx+.05*W0),int(wy-.45*W0)),1,15)
    for p in PALM.get(name,[]): cv2.circle(mk,(int(wx+p[0]*W0),int(wy-p[1]*W0)),9,1,-1)
    mk[~solid]=0; mk0=mk; out=np.full((H,W),7,np.int32); m=mk.copy(); m[~solid]=7; cost=(np.clip(li*1.4,0,1)*220).astype(np.uint8); cost=np.maximum(cost,(np.clip(1-nd.distance_transform_edt(solid)/3,0,1)*0).astype(np.uint8))
    lab=nd.watershed_ift(np.where(li>.3,255,(np.clip(li,0,1)*250)).astype(np.uint8),m.astype(np.int16),np.ones((3,3))); geo=geod(li,m,solid); lab=np.where(solid,geo,0)
    sd=np.zeros_like(mk)      # 印は、線から離れた、その部位の真ん中だけを使う(となりの部位に印がかからないように)
    for g in range(1,7):
        reg=(lab==g)&(li<.35); r=nd.distance_transform_edt(reg); cc,nc=nd.label(reg)
        for q_ in range(1,nc+1):
            z=cc==q_
            if z.sum()<.004*W0*W0: continue
            h=r[z].max(); core=z&(r>=min(.07*W0,.6*h)); sd[z&(r>=.6*min(h,.17*W0))&(nd.distance_transform_edt(lab==g)>.05*W0)]=g
    yy=(wy-np.arange(H))/W0; area=np.broadcast_to((yy>.15)[:,None],(H,W))
    # 線の無い、手のひらと指の境のそば
    e=np.zeros((H,W),bool)
    for dy,dx in((0,1),(1,0)):
        a=lab[:H-dy,:W-dx]; b=lab[dy:,dx:]; d=(a!=b)&(np.minimum(a,b)==1); L=nd.maximum_filter(li,5)[:H-dy,:W-dx]<.4; e[:H-dy,:W-dx]|=d&L
    dc=nd.distance_transform_edt(~e)<.13*W0 if e.any() else e
    LAB[name]=dict(mk=sd,lab=lab,dc=dc,area=area,li=li,al=al,wx=wx,wy=wy,P=P); return LAB[name]
def geod(li,m,solid):
    """線を越えにくい道のりで、一番近い印の部位"""
    import heapq
    k=2; mx=nd.maximum_filter(li,2,origin=-1); H,W=(li.shape[0]+1)//2,(li.shape[1]+1)//2; c=np.where(mx[::2,::2]>.45,90.,1.);  # 細い線も切れないように、2×2 の中の一番濃い所
    s=cv2.resize(solid.astype(np.uint8),(W,H),interpolation=cv2.INTER_NEAREST)>0; M=cv2.resize(m.astype(np.float32),(W,H),interpolation=cv2.INTER_NEAREST).astype(int); D=np.full((H,W),1e9); L=np.zeros((H,W),int); q=[]
    for y,x in zip(*np.nonzero((M>0)&(M<7)&s)): D[y,x]=0; L[y,x]=M[y,x]; q.append((0.,y,x))
    heapq.heapify(q)
    while q:
        d,y,x=heapq.heappop(q)
        if d>D[y,x]: continue
        for dy,dx,w in((0,1,1),(1,0,1),(0,-1,1),(-1,0,1),(1,1,1.414),(1,-1,1.414),(-1,1,1.414),(-1,-1,1.414)):
            a,b=y+dy,x+dx
            if 0<=a<H and 0<=b<W and s[a,b]:
                e=d+w*(c[a,b]+c[y,x])/2
                if e<D[a,b]: D[a,b]=e; L[a,b]=L[y,x]; heapq.heappush(q,(e,a,b))
    L=cv2.resize(L.astype(np.float32),(m.shape[1],m.shape[0]),interpolation=cv2.INTER_NEAREST).astype(int); i=nd.distance_transform_edt(L==0,return_distances=False,return_indices=True); return L[i[0],i[1]]
CUT={}; PALM=dict(open=[(-.3,.9),(0,1.1),(.3,.9),(-.35,1.2),(.25,1.25)],ok=[(-.3,.9),(0,1.1),(.3,.9),(-.3,1.2),(.1,1.25)],good=[(0,.8),(.2,1.)],fist_back=[(0,1.1),(-.3,1.),(.3,1.)],heart=[(-.3,.5),(-.3,.8),(.2,.6),(.1,.85),(.28,.85)],peace=[(-.3,.5),(-.3,.8),(.2,.7)],point=[(-.3,.5),(-.3,.8),(.2,.7)],fist=[(-.3,.5),(-.3,.8),(.2,.7)])
def raster(d,P,shape,wx,wy,depth=False):
    """立体の手の部位(奥の面から順に塗る)。指の受け持ちが 0.3 より少ない所と、指の付け根より手前は、手のひら"""
    H,W=shape; k=2; Q=np.c_[(wx+P[:,0]*W0)*k*16,(wy-P[:,1]*W0)*k*16].round().astype(np.int32)
    if not hasattr(d,'lab'): d.hand=d.tri[(d.along[d.tri]>1.55).all(1)]; lim=np.where(d.part==0,FROM[0],FROM[1]); vl=np.where((d.part>=0)&(d.share>.3)&(d.far>lim),d.part+2,1); d.vl=vl; d.lab=np.median(np.sort(vl[d.hand],1),1).astype(int)
    t=d.hand; z=P[t,2].mean(1); o=np.argsort(z); im=np.zeros((H*k,W*k),np.uint8); Q=Q[t]
    for i in o: cv2.fillConvexPoly(im,Q[i],int(d.lab[i]),shift=4)
    if not depth: return im[::k,::k]
    de=np.full((H*k,W*k),-9,np.float32)
    for i in o: cv2.fillConvexPoly(de,Q[i],float(z[i]),shift=4)
    return im[::k,::k],de[::k,::k]
FROM=[.5,-.15]
def score(d,P,name,fit=True,grow=1):
    """一致率。fit: 大きさ・回転・場所だけを合わせて比べる"""
    c=drawn(name); L=c['lab']; H,W=L.shape; best=None
    def at(q,res=False):
        R=np.array([[np.cos(q[1]),-np.sin(q[1])],[np.sin(q[1]),np.cos(q[1])]])*q[0]; Z=P.copy(); Z[:,:2]=P[:,:2]@R.T+q[2:]; im=raster(d,Z,(H,W),c['wx'],c['wy']); im=np.where(im==0,cv2.dilate(im,np.ones((3,3),np.uint8)) if grow else im,im); return im
    def err(q):
        im=at(q); A=c['area']; return ((im>0)^(L>0))[A].sum()/((im>0)|(L>0))[A].sum()
    q=np.array([1,0,0,0.])
    if fit:
        from scipy.optimize import minimize
        q=minimize(lambda x:err(np.array([1+x[0]*.1,x[1]*.1,x[2]*.1,x[3]*.1])),np.zeros(4),method='Nelder-Mead',options=dict(initial_simplex=np.vstack([np.zeros(4),np.eye(4)*.25]),maxfev=160,xatol=.01,fatol=1e-4)).x*.1+[1,0,0,0]
    im=at(q); A=c['area']; o=dict(q=q,im=im,out=1-err(q)); F={}; N=A&~c['dc']
    for f in range(5):
        a=(L==f+2)&N; b=(im==f+2)&N
        if (L==f+2).sum()>.012*W0*W0: F[f]=(a&b).sum()/max(1,(a|b).sum())
    o['fingers']=F; u=((im>0)|(L>0))&N; o['same']=((im==L)&u).sum()/u.sum(); return o
COL=np.array([[255,255,255],[225,225,225],[250,150,120],[140,200,250],[150,230,150],[240,210,110],[210,150,240],[0,0,0]],np.uint8)
def view(name,im):
    c=drawn(name); L=c['lab']; A=COL[L].copy(); A[c['li']>.5]=(60,40,40); A[c['dc']&(L>0)]=(A[c['dc']&(L>0)]*.8).astype(np.uint8); B=COL[im].copy(); e=cv2.morphologyEx(L.astype(np.uint8),cv2.MORPH_GRADIENT,np.ones((3,3)))>0; B[e]=(220,0,0); return np.hstack([A,B])

ORDER={}
def order_of(name):
    """どの指が手前か(手前から順)。お手本で、2本の指と背景が出会う所から中へ入る線が、どちらの指の外の線からなめらかに続くかで決める"""
    if name in ORDER: return ORDER[name]
    c=drawn(name); L=c['lab']; r=.13*W0; yy,xx=np.mgrid[0:L.shape[0],0:L.shape[1]]; win={}
    for f,g in((1,2),(2,3),(3,4),(0,1)):
        a=nd.binary_dilation(L==f+2,iterations=2); b=nd.binary_dilation(L==g+2,iterations=2); o=nd.binary_dilation(L==0,iterations=2); m=a&b&o; cc,n=nd.label(m); best=0
        for k in range(1,n+1):
            p=np.argwhere(cc==k).mean(0); ring=np.abs(np.hypot(yy-p[0],xx-p[1])-r)<1.5
            pt=lambda z:(np.argwhere(z&ring).mean(0)-p)/r if (z&ring).any() else None
            i,A,B2=pt(a&b),pt(a&o),pt(b&o)
            if i is None or A is None or B2 is None: continue
            v=-(i@A)/np.linalg.norm(A)/np.linalg.norm(i)+(i@B2)/np.linalg.norm(B2)/np.linalg.norm(i)
            if abs(v)>abs(best): best=v
        win[(f,g)]=best
    # 握った指は、片方の端から順に重なる。決められる組の多い方の向きにそろえる
    t=sum(win[p] for p in((1,2),(2,3),(3,4))); o=[1,2,3,4] if t>0 else [4,3,2,1]; o=o+[0] if name=='fist_back' else [0]+o; ORDER[name]=o; return o
