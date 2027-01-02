# 見つけた線を、手の骨に付いた3次元の点に直して、サインの一覧(ld_arm3d_hands.json)の seam に書く。お手本に無い線が出る所は spots に書く
import json; from lines import *
def thin(b):
    b=np.pad(b.astype(np.uint8),1)
    while True:
        ch=0
        for s in (0,1):
            P=[np.roll(b,v,(0,1)) for v in((1,0),(1,-1),(0,-1),(-1,-1),(-1,0),(-1,1),(0,1),(1,1))]; n=sum(P); t=sum((P[i]==0)&(P[(i+1)%8]==1) for i in range(8)); p2,p4,p6,p8=P[0],P[2],P[4],P[6]
            c=(p2*p4*p6==0)&(p4*p6*p8==0) if s==0 else (p2*p4*p8==0)&(p2*p6*p8==0); d=(b==1)&(n>=2)&(n<=6)&(t==1)&c; ch+=d.sum(); b[d]=0
        if not ch: return b[1:-1,1:-1]>0
def front(d):
    """写した場所ごとの、一番手前の面の、手の骨から見た場所"""
    V=(d.v-d.wrist)@d.H/d.W*[-d.sg,1,1]; return V
def hit(d,V,p):
    T=d.tri; P=d.P; a,b,c=P[T[:,0],:2],P[T[:,1],:2],P[T[:,2],:2]; A=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1]); ok=abs(A)>1e-12; l1=((p[0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(p[1]-a[:,1]))/np.where(ok,A,1); l2=((b[:,0]-a[:,0])*(p[1]-a[:,1])-(p[0]-a[:,0])*(b[:,1]-a[:,1]))/np.where(ok,A,1); l0=1-l1-l2; i=np.nonzero(ok&(l0>=-1e-9)&(l1>=-1e-9)&(l2>=-1e-9))[0]
    if not len(i): return None
    K=np.c_[l0,l1,l2][i]; z=(K*P[T[i],2]).sum(1); j=z.argmax(); return (K[j][:,None]*V[T[i[j]]]).sum(0)
if __name__=='__main__':
    R=pickle.load(open('seam.pkl','rb')); HJ=sys.argv[1]; J=json.load(open(HJ)); G=16
    for n,im,keep,miss,c,q,sh in R:
        name=SIGN[n]; d=Dump(f'dd/{n}.bin'); V=front(d); L=c['lab']; H,W=L.shape; g=int(.05*W0); two=np.zeros((H,W),bool); R_0=np.array([[np.cos(q[1]),-np.sin(q[1])],[np.sin(q[1]),np.cos(q[1])]])*q[0]
        for y,x in zip(*np.nonzero(keep)):
            w=L[max(0,y-g):y+g+1,max(0,x-g):x+g+1]; l=c['li'][max(0,y-g):y+g+1,max(0,x-g):x+g+1]<.2; u,k=np.unique(w[l],return_counts=True); two[y,x]=sum(1 for a,b in zip(u,k) if a>1 and b>.1*k.sum())>1 
        cc,nc=nd.label(nd.binary_dilation(miss&two,iterations=6)); out=[]; li=(im.astype(float).mean(2)<135); dr=nd.distance_transform_edt(~li)
        for i in range(1,nc+1):
            z=(cc==i)&miss&two; ys,xs=np.nonzero(z); 
            if len(xs)<5: continue
            z=two&(nd.distance_transform_edt(~z)<.12*W0); cz,_=nd.label(nd.binary_dilation(z,iterations=3)); z&=cz==cz[ys[0],xs[0]]; ys,xs=np.nonzero(z); p=np.c_[xs,ys].astype(float); m=p.mean(0); ax=np.linalg.svd(p-m,full_matrices=False)[2][0]; t=(p-m)@ax; ln=np.ptp(t)
            if ln<.16*W0: continue
            gp=np.median(dr[(cc==i)&miss&two])
            if gp<.045*W0: print(JA[n],'近くに線あり',round(gp,1)); continue
            e=np.linspace(t.min(),t.max(),G); q_=np.array([np.average(p,axis=0,weights=np.exp(-((t-a)/(.02*W0))**2/2)+1e-12) for a in e]); q_=np.array([q_[max(0,j-1):j+2].mean(0) if 0<j<G-1 else q_[j] for j in range(G)])
            a,b=(dr[int(v[1]),int(v[0])] for v in (q_[0],q_[-1])); 
            if a>b: q_=q_[::-1]; a,b=b,a
            th=np.linspace(1,.3,G) if b>.03*W0 else np.ones(G); R_=np.array([[np.cos(q[1]),-np.sin(q[1])],[np.sin(q[1]),np.cos(q[1])]])*q[0]; o=[]
            for v,w in zip(q_,th):
                s=((np.array([(v[0]-sh[2]-c['wx'])/W0,(c['wy']-(v[1]-sh[1]))/W0])-q[2:])@np.linalg.inv(R_).T); h=hit(d,V,s)
                if h is None: o=None; break
                o+=[*h,w]
            print(JA[n],'長さ',round(ln/W0,2),'端の離れ',round(a),round(b),'入れる' if o else '面が無い')
            if o: out+=[round(float(x),4) for x in o]
        # お手本に無い線: 今の絵の中の線のうち、お手本の線から離れた所
        di=nd.distance_transform_edt(np.pad(L>0,1))[1:-1,1:-1]; lr=thin(li&(di>.05*W0)&c['area']); dw=nd.distance_transform_edt(~(c['li']>.4)); bad=lr&(dw>.05*W0); sp=[]; Q=[v for v in np.argwhere(bad)]
        while Q:
            v=Q[0]; Q=[w for w in Q if np.linalg.norm(w-v)>.07*W0]; near=[w for w in np.argwhere(bad) if np.linalg.norm(w-v)<=.07*W0]; v=np.mean(near,0); rr=min(.08,(dw[int(v[0]),int(v[1])]/W0)*.9); s=((np.array([(v[1]-sh[2]-c['wx'])/W0,(c['wy']-(v[0]-sh[1]))/W0])-q[2:])@np.linalg.inv(R_0).T); h=hit(d,V,s)
            if h is not None and len(near)>=(2 if name=='fist_back' else 9): sp+=[round(float(x),4) for x in(*h,rr)]; cv2.circle(im,(int(v[1]),int(v[0])),int(rr*W0),(255,0,0),1)
        print(JA[n],'お手本に無い線の所',len(sp)//4)
        for h in J['hands']:
            if h['name'] in (name,n): h['spots']=sp
        for h in J['hands']:
            if h['name'] in (name,n): h['seam']=out; print(n,len(out))
    open(sys.argv[2],'w').write(json.dumps(J,ensure_ascii=False,indent=1)+'\n')
