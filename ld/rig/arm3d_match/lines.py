# お手本の線のうち、立体の重なりだけでは出ない所を探す(指と指の間だけ。手のひらの線や爪は入れない)
import os
import pic; from pic import *
def skel(b):
    b=b.astype(np.uint8); o=np.zeros_like(b); k=cv2.getStructuringElement(cv2.MORPH_CROSS,(3,3))
    while b.any(): e=cv2.erode(b,k); o|=b&~cv2.dilate(e,k)&1; b=e
    return o>0
def cand(a):
    run,dr,n=a; r=pic.one((run,dr,n,'','OpenekoFull')); n,s,lab,im,F,li=r; name=SIGN[n]; c=drawn(name); L=c['lab']; H,W=L.shape; sk=skel(c['li']>.45); ins=nd.distance_transform_edt(L>0)>.045*W0
    ys,xs=np.nonzero(sk&ins&c['area']); keep=np.zeros((H,W),bool); g=int(.05*W0)
    for y,x in zip(ys,xs):
        w=L[max(0,y-g):y+g+1,max(0,x-g):x+g+1]; l=c['li'][max(0,y-g):y+g+1,max(0,x-g):x+g+1]<.2; u,k=np.unique(w[l],return_counts=True); u=[int(a) for a,b in zip(u,k) if b>.12*k.sum() and a>0]
        if len(u)>1: keep[y,x]=max(u)>1
    far=nd.distance_transform_edt(~(li>.5))>.025*W0; miss=keep&far; return n,im,keep,miss,c,s['q'],pic.one.sh
if __name__=='__main__':
    with Pool(2) as p: R=p.map(cand,[('r','dd',n) for n in SIGN],chunksize=1)
    pickle.dump(R,open('seam.pkl','wb')); V=[]
    for n,im,k,m,c,q,sh in R:
        i=im.copy(); i[nd.binary_dilation(k)]=(60,120,255); i[nd.binary_dilation(m)]=(255,0,0); j=np.repeat((255-c['li']*255).clip(0,255)[...,None],3,2).astype(np.uint8); i=np.hstack([j,i]); V.append(cv2.copyMakeBorder(i,0,max(0,850-len(i)),0,max(0,1180-i.shape[1]),cv2.BORDER_CONSTANT,value=(255,255,255))[:850,:1180])
    cv2.imwrite('lines.png',cv2.resize(np.vstack([np.hstack(V[k:k+4]) for k in (0,4)]),None,fx=.42,fy=.42,interpolation=cv2.INTER_AREA)[...,::-1])
