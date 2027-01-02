# お手本の絵を、腕が真下の向きの大きな絵(手首の太さ 約168px)にして、線で区切られた所を見る
import sys,os,glob,json,pickle; import cv2,numpy as np; HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE+'/..'); import arm3d_hands as H
src=os.path.abspath(sys.argv[1]); os.chdir(os.environ['LD_MATCH']); m=src+'/marks.json'; marks=json.load(open(m if os.path.exists(m) else HERE+'/../arm3d/hand_marks.json')); out={}
for f in sorted(f for f in glob.glob(src+'/*.png') if os.path.basename(f) in marks):
    b=os.path.basename(f); name=next(v for k,v in sorted(H.NAMES.items(),key=lambda q:-len(q[0])) if k in b); im=cv2.cvtColor(cv2.imread(f),cv2.COLOR_BGR2RGB); mk=marks[b]; pts=mk['points']
    if mk.get('left'): im=np.ascontiguousarray(im[:,::-1]); pts=[None if q is None else [im.shape[1]-q[0],*q[1:]] for q in pts]
    sh,li,al,_=H.layers(im); d=H.axis(al); (sh,li,al,ins),ang,M=H.upright([sh,li,al,np.ones_like(al)],d); E,y0,w,end=H.wrist(al,ins); H.tidy(sh,li,al,E,y0,w); cut=int(min(y0+.95*w,end)); mid=(E[y0,0]+E[y0,1])/2; rows,cols=np.nonzero(al[:cut]>.02); t,l,r=rows.min()-20,cols.min()-20,cols.max()+21
    P=np.array([[np.nan]*3 if p is None else [*(M@[p[0],p[1],1]-[l,t]),p[2]] for p in pts]); out[name]=dict(line=li[t:cut,l:r],a=al[t:cut,l:r],shade=sh[t:cut,l:r],P=P,wrist=(mid-l,y0-t),w=w); print(name,out[name]['a'].shape,round(w))
pickle.dump(out,open('cells.pkl','wb'))
V=[]
for n,c in out.items():
    s=(c['a']>.5)&(c['line']<.45); k,lab=cv2.connectedComponents(s.astype(np.uint8),connectivity=4); rng=np.random.RandomState(3); col=rng.randint(70,255,(k,3)); col[0]=0; i=col[lab].astype(np.uint8); i[c['a']<.5]=255
    for j,p in enumerate(c['P']):
        if np.isfinite(p[0]): cv2.circle(i,(int(p[0]),int(p[1])),4,(255,0,0) if p[2]==1 else (0,0,255),-1); cv2.putText(i,str(j),(int(p[0])+4,int(p[1])),0,.5,(0,0,0),1)
    q=np.full((720,520,3),255,np.uint8); i=i[:720,:520]; q[:i.shape[0],:i.shape[1]]=i; V.append(q)
cv2.imwrite('cells.png',np.vstack([np.hstack(V[:4]),np.hstack(V[4:])])[...,::-1])
