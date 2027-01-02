import sys,json; from m import *; from multiprocessing import Pool
K=8; ER=.35; ORD=[0,4,3,2,1]; ORDB=[1,2,3,4,0]; N=49
def basis():
    """指の真ん中の線 49 点 × 動かす所 K 個(付け根〜先)。なめらかな山"""
    from scipy.interpolate import BSpline
    k=3; t=np.r_[[0]*k,np.linspace(0,1,K-k+1),[1]*k]; x=np.clip((np.arange(N)-S0)/(N-1-S0),0,1); return np.stack([np.nan_to_num(BSpline(t,np.eye(K)[i],k)(np.minimum(x,1-1e-9))) for i in range(K)],1)
def s0(d): return 0
S0=10
B=basis()
def fingers(d,name,reg=.06,base=None):
    c=drawn(name); L=c['lab']; H,W=L.shape; st=5; ys,xs=np.mgrid[1-60:H:st,1-90:W+90:st]; far=(ys<0)|(xs<0)|(xs>=W); yc,xc=ys.clip(0),xs.clip(0,W-1); lab=np.where(far,0,L[yc,xc]).ravel(); dc=(~far&c['dc'][yc,xc]).ravel(); X=np.c_[(xs.ravel()-c['wx'])/W0,(c['wy']-ys.ravel())/W0]; keep=X[:,1]>.1; X,lab,dc=X[keep],lab[keep],dc[keep]; order=order_of(name); out=[]; rep=[]
    for f in range(5):
        C=d.proj(d.line[f,:,:3]); R=d.line[f,:,3]/d.W*d.D/(d.D-d.line[f,:,2]); front=[g+2 for g in order[:order.index(f)]]; free=np.isin(lab,front)|dc; ins=(lab==f+2); near=(np.linalg.norm(X[:,None]-C[None,::4,:2],axis=2).min(1)<.9)
        seen=(lab==f+2).sum()*st*st/W0**2; fr=S0+(4 if f==0 else 0)
        I=ins&near; O=~ins&~free&near&(lab!=1); M=near&~free&(lab==1); tip=C[-1,1]<C[S0:,1].max()-.25; fp=S0+13 if tip and f>0 and True else fr; x=np.r_[X[I],X[O],X[M]]; lo=np.r_[np.full(I.sum()+O.sum(),fr),np.full(M.sum(),fp)]; bad=np.arange(N)[None,fr:]<lo[:,None]; sg=np.r_[np.ones(I.sum()),-np.ones(O.sum()+M.sum())]; w=st/W0*np.ones(len(x))*12
        pad=150; lp=np.pad(L,((pad,0),(pad,pad)),constant_values=0); dp=np.pad(c['dc'],((pad,0),(pad,pad))); al=(lp==f+2)|dp|np.isin(lp,front); ph=[]
        for q_ in (al,al|(lp==1)): h=(nd.distance_transform_edt(~q_)-nd.distance_transform_edt(q_))/W0; h=nd.gaussian_filter(h,2); ph.append((h,*np.gradient(h)))
        D2=np.diff(np.eye(K),2,axis=0); u=slice(fr,N)
        def parts(q): q=q.reshape(K,3); return C[:,:2]+B@q[:,:2],R*np.exp(B@q[:,2])
        def fun(q,jac=False):
            c2,r2=parts(q); v=x[:,None]-c2[None,u]; l=np.linalg.norm(v,axis=2)+1e-9; s=l-r2[None,u]+bad*9; i=s.argmin(1); j=np.arange(len(x)); sd=s[j,i]; act=(sg*sd>0); res=np.where(act,sg*sd,0)*w; Q=q.reshape(K,3); hh=[]; HJ=[]
            for (h,hy,hx),a0,a1 in ((ph[0],max(fr,fp),N),(ph[1],fr,max(fr,fp))):
                if a1<=a0: continue
                c_=c2[a0:a1]; co=[c['wy']-c_[:,1]*W0+pad,c_[:,0]*W0+c['wx']+pad]; v0=nd.map_coordinates(h,co,order=1,mode='nearest')+.8*r2[a0:a1]; on=v0>0; hh.append(np.where(on,v0,0)*1.2)
                if jac: gx=nd.map_coordinates(hx,co,order=1,mode='nearest')*W0; gy=-nd.map_coordinates(hy,co,order=1,mode='nearest')*W0; j_=np.zeros((a1-a0,K,3)); j_[:,:,0]=(gx*on*1.2)[:,None]*B[a0:a1]; j_[:,:,1]=(gy*on*1.2)[:,None]*B[a0:a1]; j_[:,:,2]=(.8*r2[a0:a1]*on*1.2)[:,None]*B[a0:a1]; HJ.append(j_.reshape(a1-a0,-1))
            g=np.r_[(Q[:,:2]*reg).ravel(),Q[:,2]*ER,(D2@Q[:,:2]*.10).ravel(),(D2@Q[:,2])*.3]
            if not jac: return np.r_[res,*hh,g]
            b=B[u][i]; n=-v[j,i]/l[j,i][:,None]; a=(act*sg*w)[:,None]; J=np.zeros((len(x),K,3)); J[:,:,0]=a*n[:,:1]*b; J[:,:,1]=a*n[:,1:]*b; J[:,:,2]=-a*(r2[u][i])[:,None]*b; E=np.eye(3*K).reshape(3*K,K,3)
            G=np.array([np.r_[(e[:,:2]*reg).ravel(),e[:,2]*ER,(D2@e[:,:2]*.10).ravel(),(D2@e[:,2])*.3] for e in E]).T; return np.vstack([J.reshape(len(x),-1),*HJ,G])
        q=least_squares(fun,np.zeros(3*K),jac=lambda q:fun(q,True),max_nfev=25).x if seen>.008 else np.zeros(3*K); out.append(q.reshape(K,3)); rep.append((round(seen,2),round(float(np.abs(q.reshape(K,3)[:,:2]).max()),2),round(float(np.exp(q.reshape(K,3)[:,2]).min()),2),round(float(np.exp(q.reshape(K,3)[:,2]).max()),2)))
    return np.array(out),rep
def show(d,name,Q):
    c=drawn(name); H,W=c['lab'].shape; im=np.where(c['lab']>0,1,0).astype(np.uint8); order=order_of(name)
    for f in order[::-1]:
        C=d.proj(d.line[f,:,:3])[:,:2]+B@Q[f][:,:2]; R=d.line[f,:,3]/d.W*d.D/(d.D-d.line[f,:,2])*np.exp(B@Q[f][:,2])
        for i in range(S0,N): cv2.circle(im,(int(c['wx']+C[i,0]*W0),int(c['wy']-C[i,1]*W0)),max(1,int(R[i]*W0)),f+2,-1,cv2.LINE_8)
    return view(name,im)
def one(n): d=Dump(f'dn/{n}.bin'); Q,r=fingers(d,SIGN[n]); return n,Q,r,show(d,SIGN[n],Q)
if __name__=='__main__':
    with Pool(4) as p: R=p.map(one,list(SIGN),chunksize=1)
    V=[]
    for n,Q,r,i in R: print(JA[n],r); V.append(cv2.copyMakeBorder(i,0,max(0,850-len(i)),0,max(0,1180-i.shape[1]),cv2.BORDER_CONSTANT,value=(255,255,255))[:850,:1180])
    cv2.imwrite('x.png',cv2.resize(np.vstack([np.hstack(V[:4]),np.hstack(V[4:])]),None,fx=.45,fy=.45,interpolation=cv2.INTER_AREA)[...,::-1])
