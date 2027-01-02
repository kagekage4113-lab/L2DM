import sys,json; from fit import *
M=22; SIG=.3
def palm_points(d):
    q=d.r/d.W*[d.sg*-1,1,1]; q=d.r/d.W; q=q*[(-1 if d.right else 1),1,1]; i=np.flatnonzero((d.share<.5)&(d.along>2.08)); P=[i[np.argmin(q[i,0])]]
    while len(P)<M: D=np.min(np.linalg.norm(q[i][:,None]-q[P][None],axis=2),1); P.append(i[D.argmax()])
    return q[P]
def frame(d):
    """画面の右・上・手前(手首の太さが1)→ 手の骨の向き(右手の値)"""
    R=np.c_[[d.sg*d.up[1],-d.sg*d.up[0],0],[d.up[0],d.up[1],0],[0,0,1]]; return np.diag([-1 if d.right else 1,1,1])@d.H.T@R
def depth(d,name,Q):
    """手前にある指ほど手前へ。重なる所で、指どうし・手のひらにめり込まない奥行きにする"""
    order=order_of(name); C=[]; R=[]
    for f in range(5): c=d.proj(d.line[f,:,:3]); c[:,:2]+=B@Q[f][:,:2]; C.append(c); R.append(d.line[f,:,3]/d.W*np.exp(B@Q[f][:,2]))
    pv=d.proj(d.v)[(d.share<.5)&(d.along>2.05)]; rows=[]; 
    def add(a,i,b,j,need): rows.append((a,i,b,j,need))
    for x in range(5):
        for y in range(x+1,5):
            a,b=order[x],order[y]
            for i in range(S0,N,2):
                D=np.linalg.norm(C[b][S0:,:2]-C[a][i,:2],axis=1); S=R[a][i]+R[b][S0:]
                for j in np.flatnonzero(D<.85*S)[::2]: add(a,i,b,S0+j,C[b][S0+j,2]-C[a][i,2]+.75*np.sqrt(max(0,S[j]**2-D[j]**2)))
    for f in range(5):
        tip=C[f][-1,1]<C[f][S0:,1].max()-.25
        for i in range(S0+(14 if tip or f==0 else 99),N,2):
            e=np.linalg.norm(pv[:,:2]-C[f][i,:2],axis=1); k=e<.12
            if k.sum()>3 and name!='fist_back': add(f,i,-1,0,np.percentile(pv[k,2],90)+.35*R[f][i]-C[f][i,2])
    def fun(q):
        q=q.reshape(5,K); z=q@B.T; h=[max(0,n-(z[a,i]-(z[b,j] if b>=0 else 0))) for a,i,b,j,n in rows]; return np.r_[np.array(h)*1.,(q*.25).ravel(),(np.diff(q,2,axis=1)*.3).ravel()]
    z=least_squares(fun,np.zeros(5*K),max_nfev=12).x.reshape(5,K); return z
def palm(d,P,name,pts,Qz,step=1.):
    """手のひらの外側の形を、お手本へ寄せる Δ(点ごと、画面の向き)"""
    c=drawn(name); L=c['lab']; H,W=L.shape; im=raster(d,P,(H,W),c['wx'],c['wy']); q=d.r/d.W*[(-1 if d.right else 1),1,1]; fade=smooth((d.along-2)/.2)
    w=np.exp(-((q[:,None]-pts[None])**2).sum(2)/(2*SIG**2)); w=w/w.sum(1,keepdims=True)*fade[:,None]
    T=(L>0); S=im>0; ph=nd.gaussian_filter((nd.distance_transform_edt(~T)-nd.distance_transform_edt(T))/W0,1.5); gy,gx=np.gradient(ph); ed=S&~nd.binary_erosion(S); ys,xs=np.nonzero(ed&(im==1)); y=(c['wy']-ys)/W0; x=(xs-c['wx'])/W0; k=(y>.12); ys,xs,x,y=ys[k],xs[k],x[k],y[k]; n=np.c_[gx[ys,xs],-gy[ys,xs]]*W0; n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-6; D=-(ph[ys,xs])[:,None]*n; on=np.abs(ph[ys,xs])<.3; x,y,D=x[on],y[on],D[on]
    cand=np.flatnonzero((d.along>1.95)&(d.share<.5)); from scipy.spatial import cKDTree; dist,i=cKDTree(P[cand,:2]).query(np.c_[x,y]); ok=dist<.06; A=w[cand[i[ok]]]; b=D[ok]; wt=np.sqrt(300/max(1,len(b)))
    X0,SH=Qz; rows=[A*wt]; rhs=[np.c_[A@X0[:,:2]+b*step,A@X0[:,2]*0+(A@X0)[:,2]]*wt]
    jr=d.r[(d.share<.5)].mean(0)
    for f in range(5):
        v=np.flatnonzero((d.part==f)&(np.abs(d.far)<.12)); q0=q[v].mean(0); n_=np.flatnonzero((d.share<.5)&(d.along>2.1)&(np.linalg.norm(q-q0,axis=1)<(.3 if f else .25)))
        if len(n_)==0: continue
        k=min(12,len(n_)); n_=n_[np.linspace(0,len(n_)-1,k).astype(int)]; t=TIE*np.sqrt(20/k); rows.append(w[n_]*t); rhs.append(np.repeat(SH[f][None],k,0)*t)
    rows.append(np.eye(M)*RID); rhs.append(np.zeros((M,3))); return np.linalg.lstsq(np.vstack(rows),np.vstack(rhs),rcond=None)[0]
TIE=.8; RID=.5
def smooth(t): t=np.clip(t,0,1); return t*t*(3-2*t)
def one(a):
    n,it=a; d=Dump(f'dn/{n}.bin'); name=SIGN[n]; F=frame(d); pts=palm_points(d)
    if it==0:
        Q,_=fingers(d,name); z=depth(d,name,Q); g=1.  # 遠近の倍率はごく小さい
        sh=np.zeros((5,K,4))
        for f in range(5): sh[f,:,:3]=np.c_[Q[f][:,:2],z[f]]@F.T; sh[f,:,3]=Q[f][:,2]
        return n,sh,np.zeros((M,3)),pts
    J=json.load(open('hands.json')); h=next(h for h in J['hands'] if h['name']==name); sh=np.array(h['shape']).reshape(5,K,4); X0=np.array(h['palmShape']).reshape(M,3)@F; SH=[(B[S0:S0+4]@sh[f,:,:3]).mean(0)@F for f in range(5)]
    e=Dump(f'dd/{n}.bin'); return n,None,palm(e,e.P,name,pts,(X0,SH))@F.T,pts
if __name__=='__main__':
    it=int(sys.argv[1]); J=json.load(open('hands0.json' if it==0 else 'hands.json'))
    with Pool(4) as p: R=p.map(one,[(n,it) for n in SIGN],chunksize=1)
    for n,sh,pm,pts in R:
        h=next(h for h in J['hands'] if h['name']==SIGN[n])
        if it==0: h['shape']=np.round(sh,3).ravel().tolist(); h['palmShape']=[0.]*(3*M); J['palmAt']=np.round(pts,3).ravel().tolist() if n=='wave' else J['palmAt']
        else: h['palmShape']=np.round(pm.ravel(),3).tolist()
    json.dump(J,open('hands.json','w'),ensure_ascii=False,indent=1)
