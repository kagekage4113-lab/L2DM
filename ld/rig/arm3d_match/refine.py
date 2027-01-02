# 実際の網目の輪郭と、お手本の輪郭を近づける(点どうしを結んで、形の直しの量を解く。数回くり返す)
import sys,json; from solve import *; from scipy.spatial import cKDTree
ST=.05; STZ=.03; SM=.5; RI=.10; SMR=1.2
def edges(name):
    c=drawn(name)
    if 'ed' in c: return c['ed']
    L=c['lab']; H,W=L.shape; order=order_of(name); rank=np.zeros(8,int); rank[0]=-1; rank[1]=0
    for k,f in enumerate(order): rank[f+2]=9-k
    c['rank']=rank; o={}
    for g in range(1,7):
        m=L==g; ph=(nd.distance_transform_edt(~m)-nd.distance_transform_edt(m))/W0; ph=nd.gaussian_filter(ph,1.2); gy,gx=np.gradient(ph); pts=[]
        e=m&~nd.binary_erosion(m); ys,xs=np.nonzero(e); 
        for y,x in zip(ys,xs):
            nb=L[max(0,y-2):y+3,max(0,x-2):x+3].ravel(); nb=nb[nb!=g]
            if len(nb)==0 or y>=H-3: continue
            h=np.bincount(nb).argmax()
            if rank[h]>rank[g] or h and c['dc'][y,x]: continue
            n=np.array([gx[y,x],-gy[y,x]]); n/=np.linalg.norm(n)+1e-9; pts.append(((x-c['wx'])/W0+n[0]*.5/W0,(c['wy']-y)/W0+n[1]*.5/W0,*n,float(h==0)))
        o[g]=np.array(pts).reshape(-1,5)
    c['ed']=o; return o
def ours(d,P,name):
    c=drawn(name); H,W=c['lab'].shape; im,de=raster(d,P,(H,W),c['wx'],c['wy'],True); edges(name); o={}
    sh=lambda a,dy,dx:np.roll(a,(dy,dx),(0,1))
    for g in range(1,7):
        m=im==g; n=np.zeros((H,W,2)); own=np.zeros((H,W),bool); bg=own.copy()
        for dy,dx in((0,1),(0,-1),(1,0),(-1,0)):
            q=sh(im,dy,dx); z=sh(de,dy,dx); e=m&(q!=g)&((q==0)|(de-z>.10)); own|=e; bg|=m&(q==0); n[e]+=[-dx,dy]
        ph=nd.gaussian_filter((~m).astype(float),2); gy,gx=np.gradient(ph); ys,xs=np.nonzero(own); nn=np.c_[gx[ys,xs],-gy[ys,xs]]; nn/=np.linalg.norm(nn,axis=1,keepdims=True)+1e-9; o[g]=np.c_[(xs-c['wx'])/W0+nn[:,0]*.5/W0,(c['wy']-ys)/W0+nn[:,1]*.5/W0,nn,bg[ys,xs]]
    return o,im
def weights(d,pts):
    q=d.r/d.W*[(-1 if d.right else 1),1,1]; w=np.exp(-((q[:,None]-pts[None])**2).sum(2)/(2*SIG**2))+1e-9; w=w/w.sum(1,keepdims=True)*smooth((d.along-2)/.2)[:,None]; n=len(q); A=np.zeros((n,5*K+M)); S=np.where(d.part>=0,d.share,0)
    for f in range(5):
        v=d.part==f; top=d.far[v&(d.share>.9)].max(); i=np.clip(48*(d.far[v]+.5)/(top+.5),0,48); j=np.minimum(47,i.astype(int)); t=(i-j)[:,None]; A[v,f*K:f*K+K]=(B[j]*(1-t)+B[j+1]*t)*S[v][:,None]
    A[:,5*K:]=w*(1-S)[:,None]; return A
def refine(d,name,sh,pm,F,pts,its=6,log=None):
    """sh・pm: 今の直し(手の向き)。返り値: 新しい直し"""
    A=weights(d,pts); P=d.P.copy(); X0=np.vstack([(sh[:,:,:3]@F).reshape(-1,3),pm@F]); G0=sh[:,:,3].ravel(); X=X0.copy(); G=G0.copy(); E=edges(name); N_=5*K+M; nv=d.n@frame(d)[...] if False else None
    vn=np.stack([d.sg*(d.n[:,0]*d.up[1]-d.n[:,1]*d.up[0]),d.n[:,0]*d.up[0]+d.n[:,1]*d.up[1]],1); rad=np.array([d.line[f,24,3]/d.W for f in range(5)]); D2=np.diff(np.eye(K),2,axis=0)
    e=d.hand; e=np.vstack([e[:,:2],e[:,1:],e[:,[2,0]]]); e=e[e[:,0]<e[:,1]]; mixd=np.abs(A[e[:,0]]-A[e[:,1]]).sum(1); ln=np.linalg.norm(d.r[e[:,0]]-d.r[e[:,1]],axis=1)/d.W; pick=np.flatnonzero((d.along[e]>2.02).all(1)&(ln>1e-4)); sc=(mixd/np.maximum(ln,1e-4))[pick]; pick=pick[np.argsort(-sc)[:3000]]; SE=(A[e[pick,0]]-A[e[pick,1]])/np.maximum(ln[pick],.01)[:,None]; SE*=np.sqrt(600/len(pick)); qr=d.r/d.W; TR=[]
    for f in range(5):      # 指の付け根は、となりの手のひらと一緒に動く
        v=np.flatnonzero((d.part==f)&(np.abs(d.far)<.12)&(d.share>.5)); q0=qr[v].mean(0); k_=np.flatnonzero((d.share<.4)&(d.along>2.1)&(np.linalg.norm(qr-q0,axis=1)<.28)); 
        if len(k_)>2: a=-A[k_].mean(0); a[f*K:f*K+K]+=B[S0:S0+4].mean(0); TR.append(a)
    SE=np.vstack([SE,np.array(TR)*TW/ST])
    for it in range(its):
        O,im=ours(d,P,name); far=max(.10,.35*.75**it); R=[]; Y=[]
        for g in range(1,7):
            a,b=O[g],E[g]
            if len(a)<4 or len(b)<4: continue
            # 外側(背景と接する所)は、手全体の輪郭どうしで合わせる
            for bg in (1,0):
                aa=a[a[:,4]==bg]; bb=b[b[:,4]==bg] if not bg else np.vstack([E[h][E[h][:,4]==1] for h in range(1,7) if len(E[h])])
                if bg and g>1: bb=np.vstack([b[b[:,4]==1],E[1][E[1][:,4]==1]]) 
                if len(aa)<4 or len(bb)<4: continue
                v=np.flatnonzero(d.vl==g); ta=cKDTree(P[v,:2]); tb=cKDTree(np.c_[bb[:,:2],bb[:,2:4]*.12]); l,i=tb.query(np.c_[aa[:,:2],aa[:,2:4]*.12]); ok=(l<far)&((aa[:,2:4]*bb[i,2:4]).sum(1)>.2); s=aa[ok]; t=bb[i[ok]]; pairs=[(s[:,:2],t)]
                own=bb if not bg else b[b[:,4]==1]
                if len(own)>3: tc=cKDTree(np.c_[aa[:,:2],aa[:,2:4]*.12]); l,i=tc.query(np.c_[own[:,:2],own[:,2:4]*.12]); ok=(l<far*1.3)&((own[:,2:4]*aa[i,2:4]).sum(1)>.2); pairs.append((aa[i[ok],:2],own[ok]))
                for s,t in pairs:
                    if len(s)==0: continue
                    l,j=ta.query(s); k=l<.06; j=v[j[k]]; s,t=s[k],t[k]; n=t[:,2:4]; dd=((t[:,:2]-s)*n).sum(1); r=np.zeros((len(s),2*N_+5*K)); r[:,:N_]=A[j]*n[:,:1]; r[:,N_:2*N_]=A[j]*n[:,1:]; f=d.part[j]; m=f>=0; grow=np.where(m,rad[np.maximum(f,0)],0)*(vn[j]*n).sum(1).clip(0,1); r[:,2*N_:]=A[j][:,:5*K]*grow[:,None]; w=np.sqrt(1/(1+(dd/.08)**2))*(1 if bg else INNER); R.append(r*w[:,None]); Y.append(dd*w)
        # お手本で線1本で接している指どうしは、奥の指を手前の指の下まで寄せて、すき間を作らない
        b0=d.base; CC=[]; RR=[]; c_=drawn(name); Lc=c_['lab']; order=order_of(name)
        for f in range(5): cc=b0.proj(b0.line[f,:,:3])[:,:2]+B@X[f*K:f*K+K,:2]; CC.append(cc); RR.append(b0.line[f,:,3]/b0.W*np.exp(B@G[f*K:f*K+K]))
        for x in range(1,5):
            for y in range(x+1,5):
                a_,b_=order[x],order[y]
                for j in range(S0+8,N,2):
                    D=np.linalg.norm(CC[a_][S0:]-CC[b_][j],axis=1); i=D.argmin()+S0; D=D.min(); S_=RR[a_][i]+RR[b_][j]
                    if not .93*S_<D<1.45*S_: continue
                    u=(CC[a_][i]-CC[b_][j])/D; gap=[CC[b_][j]+u*(RR[b_][j]+t*(D-S_)) for t in (-.3,0,.5,1,1.3)]; px=[Lc[min(Lc.shape[0]-1,max(0,int(c_['wy']-p[1]*W0))),min(Lc.shape[1]-1,max(0,int(c_['wx']+p[0]*W0)))] for p in gap]
                    if not set(px)<={a_+2,b_+2}: continue
                    r=np.zeros((1,2*N_+5*K)); r[0,b_*K:b_*K+K]=B[j]*u[0]; r[0,N_+b_*K:N_+b_*K+K]=B[j]*u[1]; r[0,2*N_+b_*K:2*N_+b_*K+K]=B[j]*RR[b_][j]; R.append(r*TOUCH); Y.append(np.array([(D-.9*S_)*TOUCH]))
        R=np.vstack(R); Y=np.r_[*Y]; c=np.sqrt(len(Y)/1200); J=[R/c]; y=[Y/c]; n=2*N_+5*K
        # なめらかに・大きく動かさない(今までの分も合わせた全体で)
        for ax in range(2):
            for f in range(5): a=np.zeros((K-2,n)); a[:,ax*N_+f*K:ax*N_+f*K+K]=D2*SM; J.append(a); y.append(-D2@X[f*K:f*K+K,ax]*SM)
            a=np.zeros((N_,n)); a[:,ax*N_:ax*N_+N_]=np.eye(N_)*RI; J.append(a); y.append(-(X[:,ax]-X0[:,ax])*RI)
        for ax in range(2): a=np.zeros((N_,n)); RT=np.r_[np.full(5*K,.02),np.full(M,RP)]; a[:,ax*N_:ax*N_+N_]=np.diag(RT); J.append(a); y.append(-X[:,ax]*RT)
        for ax in range(2): a=np.zeros((len(SE),n)); a[:,ax*N_:ax*N_+N_]=SE*ST; J.append(a); y.append(-SE@X[:,ax]*ST)
        for f in range(5): a=np.zeros((K-2,n)); a[:,2*N_+f*K:2*N_+f*K+K]=D2*SMR; J.append(a); y.append(-D2@G[f*K:f*K+K]*SMR)
        a=np.zeros((5*K,n)); a[:,2*N_:]=np.eye(5*K)*.35; J.append(a); y.append(-G*.35)
        q=np.linalg.lstsq(np.vstack(J),np.r_[*y],rcond=None)[0]; dx=np.c_[q[:N_],q[N_:2*N_]]; dg=q[2*N_:]; X[:,:2]+=dx; G+=dg; P[:,:2]+=A@dx+vn*((A[:,:5*K]@dg)*np.where(d.part>=0,rad[np.maximum(d.part,0)],0))[:,None]
    X[:,2]=zfit(d,name,X,G,SE)
    sh=sh.copy(); sh[:,:,:3]=(X[:5*K]@F.T).reshape(5,K,3); sh[:,:,3]=G.reshape(5,K); return sh,X[5*K:]@F.T,P
def zfit(d,name,X,G,SE):
    """奥行き: 手前の指が奥の指・手のひらにめり込まないだけ前後させる。網目は引き伸ばさない。d は直しの前の形"""
    b=d.base; order=order_of(name); C=[]; R=[]
    for f in range(5): c=b.proj(b.line[f,:,:3]); c[:,:2]+=B@X[f*K:f*K+K,:2]; C.append(c); R.append(b.line[f,:,3]/b.W*np.exp(B@G[f*K:f*K+K]))
    rows=[]; rhs=[]; n=5*K+M; back=name=='fist_back'
    for x in range(5):
        for y in range(x+1,5):
            a_,b_=order[x],order[y]; fold=any(g>0 and (C[g][-1,1]<C[g][S0:,1].max()-.25) for g in (a_,b_)) or name=='fist_back'
            for i in range(S0 if fold and not back else S0+4 if back else S0+12,N,2):
                if back and y!=x+1: break
                D=np.linalg.norm(C[b_][S0:,:2]-C[a_][i,:2],axis=1); S=R[a_][i]+R[b_][S0:]
                for j in np.flatnonzero(D<(1.1 if fold else .85)*S)[::2]:
                    if not fold and j<12: continue
                    r=np.zeros(n); r[a_*K:a_*K+K]=B[i]; r[b_*K:b_*K+K]-=B[S0+j]; rows.append(r); rhs.append(C[b_][S0+j,2]-C[a_][i,2]+(.55 if back else 1)*np.sqrt(max(0,R[b_][S0+j]**2-max(0,D[j]-R[a_][i])**2))+(.08 if back else .32 if fold else .05)*S[j])
    w=weights(b,d.pts); pv=b.proj(b.v); k0=np.flatnonzero((b.share<.5)&(b.along>2.05)); pv=pv[k0]; pv[:,:2]+=w[k0]@X[:,:2]
    back=name=='fist_back'
    for f in range(1,5):      # 曲げた指は、先の方が付け根の方より手前(甲から見た時は奥)
        if not (C[f][-1,1]<C[f][S0:,1].max()-.25 or back): continue
        for i in range(S0,S0+(14 if back else 10),2):
            for j in range(S0+(19 if back else 24),N,2):
                S=R[f][i]+R[f][j]; D=np.linalg.norm(C[f][i,:2]-C[f][j,:2]); sg=-1 if back else 1
                if D<.9*S: r=np.zeros(n); r[f*K:f*K+K]=sg*(B[j]-B[i]); rows.append(r); rhs.append((.8 if back else .55)*np.sqrt(S*S-D*D)-sg*(C[f][j,2]-C[f][i,2]))
    if back:
        for f in range(1,5):
            for i in range(S0+22,N,2):
                k=np.flatnonzero(np.linalg.norm(pv[:,:2]-C[f][i,:2],axis=1)<.12)
                if len(k)>3: m=k[np.argsort(pv[k,2])[int(.9*len(k))]]; r=w[k0[m]].copy(); r[f*K:f*K+K]-=B[i]; rows.append(r); rhs.append(C[f][i,2]+1.25*R[f][i]-pv[m,2])
    for f in range(5):
        tip=C[f][-1,1]<C[f][S0:,1].max()-.25
        for i in range(S0+(16 if tip or f==0 else 99),N,2):
            e=np.linalg.norm(pv[:,:2]-C[f][i,:2],axis=1); k=np.flatnonzero(e<.12)
            if len(k)>3 and name!='fist_back': m=k[np.argsort(pv[k,2])[int(.9*len(k))]]; r=-w[k0[m]].copy(); r[f*K:f*K+K]+=B[i]; rows.append(r); rhs.append(pv[m,2]+.35*R[f][i]-C[f][i,2])
    D2=np.diff(np.eye(K),2,axis=0); reg=[np.diag(np.r_[np.full(5*K,.12),np.full(M,.5)]),SE*STZ]
    for f in range(5): a=np.zeros((K-2,n)); a[:,f*K:f*K+K]=D2*.3; reg.append(a)
    reg=np.vstack(reg); z=np.zeros(n); Rw=np.array(rows).reshape(-1,n); h=np.array(rhs)
    for _ in range(12):
        on=Rw@z<h; z=np.linalg.lstsq(np.vstack([Rw[on]*8,reg]),np.r_[h[on]*8,np.zeros(len(reg))],rcond=None)[0]
    return z
GAP=1.05; SIDE=.6; TW=.7; RP=.12; TOUCH=2.5; INNER=1.8
def job(n):
    d=Dump(f'dd/{n}.bin'); name=SIGN[n]; b=Dump(f'dn/{n}.bin'); F=frame(d); J=json.load(open('hands.json')); h=next(h for h in J['hands'] if h['name']==name); pts=np.array(J['palmAt']).reshape(M,3); d.base=b; d.pts=pts; raster(d,d.P,(10,10),0,0); sh,pm,P=refine(d,name,np.array(h['shape']).reshape(5,K,4),np.array(h['palmShape']).reshape(M,3),F,pts); return n,sh,pm,score(d,P,name,fit=False)
def text(r): return '外形 %.1f'%(100*r['out'])+' 部位 %.1f '%(100*r['same'])+str({YO[f]:round(100*v) for f,v in r['fingers'].items()})
if __name__=='__main__':
    J=json.load(open('hands.json'))
    with Pool(4) as p: R=p.map(job,list(SIGN),chunksize=1)
    for n,sh,pm,r in R:
        if len(sys.argv)>1 and n not in sys.argv[1].split(','): continue
        print('予想',JA[n],text(r)); h=next(h for h in J['hands'] if h['name']==SIGN[n]); h['shape']=np.round(sh,3).ravel().tolist(); h['palmShape']=np.round(pm,3).ravel().tolist()
    json.dump(J,open('hands.json','w'),ensure_ascii=False,indent=1)
