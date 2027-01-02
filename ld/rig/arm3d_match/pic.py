# 仮の Unity が描いた絵そのもので測る。お手本と同じ「線で区切られた所」の分け方を、両方の絵に同じ印で使う
import sys,os,subprocess; from m import *; from multiprocessing import Pool
def rd(f): b=open(f,'rb').read(); W,H=np.frombuffer(b,'i4',2); return np.frombuffer(b,np.uint8,offset=8).reshape(H,W,-1)[...,:3]
U=420.
def still(a):
    run,dr,n,st,scene=a; os.makedirs(dr,exist_ok=True); env=dict(os.environ,ARM3D_SET=st,MINPX='0'); subprocess.run(['mono',run+'/run.exe','still',run+'/'+scene,f'{dr}/_{n}',str(int(U)),n.replace('cheer','=cheer').replace('think','=think') if 1 else n],env=env,check=True,stdout=subprocess.DEVNULL); i=rd(f'{dr}/_{n}/0.rgb').copy(); os.remove(f'{dr}/_{n}/0.rgb'); return i
def cut(i,d,name,q):
    """絵から手を切り出し、お手本と同じ向き・大きさにする"""
    c=drawn(name); H,W=c['lab'].shape; h,w=i.shape[:2]; r=SC[0]*U/420; X,Y=np.meshgrid(np.arange(-PD,W+PD),np.arange(-PD,H+PD)); p=np.stack([(X-c['wx'])/W0,(c['wy']-Y)/W0],-1); R=np.array([[np.cos(q[1]),-np.sin(q[1])],[np.sin(q[1]),np.cos(q[1])]])*q[0]; p=(p-q[2:])@np.linalg.inv(R).T; x,y=p[...,0]*d.sg,p[...,1]; f=d.flat(d.wrist); sx=f[0]+(x*d.up[1]+y*d.up[0])*d.W; sy=f[1]+(-x*d.up[0]+y*d.up[1])*d.W
    return cv2.remap(i,(w/2+OXV[0]+(sx-d.cx)*r).astype(np.float32),(OYV[0]-sy*r).astype(np.float32),cv2.INTER_AREA if 0 else cv2.INTER_LINEAR,borderValue=(237,237,237))
OX=0
def OY(h): return OYV[0]
OYV=[722]; PD=150
def one(a):
    run,dr,n,st,scene=a; i=still(a); d=Dump(f'{dr}/{n}.bin'); name=SIGN[n]; s=score(d,d.P,name); k=2.2; c=drawn(name)
    h=i.shape[0]
    big=cut(i,d,name,s['q']); solid=s['im']>0; H,W=solid.shape; b0=(big.astype(float).mean(2)<135); b0&=~nd.binary_dilation(nd.binary_opening(b0,np.ones((11,11))),np.ones((5,5))); dk=nd.distance_transform_edt(~b0).clip(0,12); e=solid&~nd.binary_erosion(solid,iterations=1); e[int(c['wy']-.25*W0):]=0; ys,xs=np.nonzero(e); ys,xs=ys[::3],xs[::3]; nc=nd.distance_transform_edt(~nd.binary_dilation(e))
    bst=min((dk[ys+a+PD,xs+b+PD].mean(),a,b) for a in range(-PD,PD+1,3) for b in range(-PD,PD+1,3)); bst=min((dk[(ys+a+PD).clip(0,H+2*PD-1),(xs+b+PD).clip(0,W+2*PD-1)].mean(),a,b) for a in range(max(-PD,bst[1]-3),min(PD,bst[1]+3)+1) for b in range(max(-PD,bst[2]-3),min(PD,bst[2]+3)+1)); im=big[bst[1]+PD:bst[1]+PD+H,bst[2]+PD:bst[2]+PD+W] if abs(bst[1])<=PD and abs(bst[2])<=PD else None; g=im.astype(float); lum=g.mean(2); li=(lum<135).astype(np.float32)
    # 場所だけを、画面の線とお手本の線で合わせ直す(±6画素=手首の太さの 3.5% まで)
    dl=nd.distance_transform_edt(~(c['li']>.45)).clip(0,10); ys,xs=np.nonzero((li>.5)&nd.binary_dilation(solid,iterations=3)); k=ys<c['wy']-.3*W0; ys,xs=ys[k][::3],xs[k][::3]; v=min((dl[(ys+a).clip(0,H-1),(xs+b).clip(0,W-1)].mean(),a,b) for a in range(-6,7) for b in range(-6,7)); one.sh=v; mv=lambda z:np.roll(z,(v[1],v[2]),(0,1)); solid=mv(solid); li=mv(li); im=mv(im); s['im']=mv(s['im'])
    L=c['lab']; mk=c['mk'].copy(); mk[~solid]=0; lab=np.where(solid,geod(li*1.,mk,solid),0); A=c['area']; N=A&~c['dc']; F={}
    for f in range(5):
        if (L==f+2).sum()>.012*W0*W0: a_=(L==f+2)&N; b=(lab==f+2)&N; F[f]=(a_&b).sum()/max(1,(a_|b).sum())
    # 線: 濃い線どうしが、手首の太さの 4% 以内にある割合
    one.best=bst; return n,s,lab,im,F,li
def calib(i,d,name,r0,y0):
    from scipy.optimize import minimize
    c=drawn(name); T=raster(d,d.P,c['lab'].shape,c['wx'],c['wy'])>0; n=int(c['wy']-.2*W0); i=i.astype(np.uint8)
    def e(v): OXV[0]=v[2]*10; OYV[0]=y0+v[0]*10; SC[0]=r0*(1+.01*v[1]); q=cut(i,d,name,[1,0,0,0]).astype(int); sk=(q[...,0]>200)&(q[...,0]-q[...,2]>8)&(q[...,0]-q[...,2]<80); bg=~sk; return (T^~bg)[:n].mean()
    def e2(v): OXV[0]=v[2]*10; OYV[0]=y0+v[0]*10; SC[0]=r0*(1+.01*v[1]); q=cut(i,d,name,[1,0,0,0]).astype(int); m=int(c['wy']-.55*W0); return (T^~(np.abs(q-237).max(2)<8))[:m].mean()
    g=min((e([a,b,0]),a,b) for a in range(-16,30,3) for b in (-9,-6,-3,0,3,6)); y0+=g[1]*10; r0*=1+.01*g[2]
    v=minimize(e2,[0,0,0],method='Nelder-Mead',options=dict(initial_simplex=[[0,0,0],[2,0,0],[0,4,0],[0,0,2.]],maxfev=150)).x; print('位置合わせ',e2(v),OXV[0],OYV[0],SC[0])
SC=[2.10]; OXV=[60]

def lines(name,im,lab,solid):
    """中の線(輪郭の内側の線)が、お手本と手首の太さの5%以内で合う割合(両方向の平均)"""
    c=drawn(name); A=c['area']; d_in=nd.distance_transform_edt(c['lab']>0)>.05*W0; a=(c['li']>.5)&d_in&A; b=(im.astype(float).mean(2)<135)&(nd.distance_transform_edt(solid)>.05*W0)&A; da=nd.distance_transform_edt(~a); db=nd.distance_transform_edt(~b); return ((db[a]<.05*W0).mean(),(da[b]<.05*W0).mean())
if __name__=='__main__':
    run,dr,st,out=sys.argv[1:5]
    with Pool(3) as p: R=p.map(one,[(run,dr,n,st,'OpenekoFull') for n in SIGN],chunksize=1)
    V=[]; T=[]; pickle.dump({n:(s['out'],im,F) for n,s,lab,im,F,li in R},open(out+'.pkl','wb'))
    for n,s,lab,im,F,li in R:
        name=SIGN[n]; f,g=lines(name,im,lab,s['im']>0); T.append((JA[n],s['out'],F)); print(JA[n],'外形 %.1f'%(100*s['out']),'指(絵で) ',{YO[k]:round(100*v) for k,v in F.items()},'中の線 %.0f/%.0f'%(100*f,100*g)); c=drawn(name); A=COL[c['lab']].copy(); A[c['li']>.5]=(60,40,40); B2=COL[lab].copy(); B2[li>.5]=(60,40,40); i=np.hstack([A,B2,im]); V.append(cv2.copyMakeBorder(i,0,max(0,850-len(i)),0,max(0,1770-i.shape[1]),cv2.BORDER_CONSTANT,value=(255,255,255))[:850,:1770])
    cv2.imwrite(out,cv2.resize(np.vstack([np.hstack(V[k:k+2]) for k in range(0,8,2)]),None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA)[...,::-1])
