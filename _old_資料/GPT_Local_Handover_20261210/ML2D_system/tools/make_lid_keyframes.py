#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""霊夢など新キャラ用: 開き目の層(B-4 → make_eye_layers.py の出力)と、半目・閉じ目(B-3のeyesrc)から、
まぶたの5キーフレーム(開き, f1..f4)の層(まつ毛/二重/目の開き)を作る。
  開き=B-4 / f2=半目 / f4=閉じ目 / f1,f3=その間(流れで補間)
その後 `python Tools/make_lid_frames.py all --parts 出力 --out LidWarp` で17コマと .bytes を作る。

使い方:
  python Tools/make_lid_keyframes.py --eye-layers Characters/Reimu/eye_layers --b3 Characters/Reimu/parts_B3 --out Characters/Reimu/lid_parts
仕組み: B-3の開き目(eyesrc_*_open)を、B-4の完成形に合わせて倍率と位置を探し、同じ倍率で半目・閉じ目を置く
  (半目は下まぶた側の絵で位置を探す。閉じ目は、開き目の下端の少し上に線が来るように置く)。
  半目は「濃い色の帯=まつ毛」「その下=目の開き」「離れた細い弧=二重」に自動で分ける。
必要: python3, numpy, opencv-python, Pillow, 同じフォルダの make_lid_frames.py
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
from PIL import Image
import make_lid_frames as mlf
import numpy as np, cv2, json
from PIL import Image
def L(p): return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32)/255
SC={}
B3DIR=None
def sc(e,n):
    t=L(os.path.join(B3DIR,'eyesrc_%s_%s.png'%(e,n))); return cv2.resize(t,None,fx=SC[e],fy=SC[e],interpolation=cv2.INTER_AREA)

def match(R,t,mask_rgb):
    r=cv2.matchTemplate(R,(t[...,:3]*t[...,3:4]).astype(np.float32),cv2.TM_SQDIFF,mask=mask_rgb); v,_,mn,_=cv2.minMaxLoc(r); return v/(t[...,3].sum()*3),mn
def comps(a):
    m=(a[...,3]>0.5).astype(np.uint8); n,lab,st,cen=cv2.connectedComponentsWithStats(m,connectivity=8); return n,lab,st,cen
def split_state(t, kind, thr=0.30, capmul=1.1):
    """t: RGBA. returns dict crease,lash,opening (RGBA same size as t)"""
    h,w=t.shape[:2]; n,lab,st,cen=comps(t)
    ids=[i for i in range(1,n) if st[i,4]>=12]
    tot=sum(st[i,4] for i in ids)
    # crease: topmost component, thin (area small) and above the main mass
    main=max(ids,key=lambda i:st[i,4])
    crease=None
    cand=[i for i in ids if i!=main and cen[i][1]<cen[main][1] and st[i,4]<0.25*st[main,4] and st[i,3]<0.25*h+8]
    if cand: crease=min(cand,key=lambda i:cen[i][1])
    cm=(lab==crease) if crease else np.zeros((h,w),bool)
    small=[i for i in ids if i!=main and i!=crease]  # tiny bottom lashes -> dropped
    body=(lab==main)
    z=lambda:np.zeros((h,w,4),np.float32)
    out=dict(crease=z(),lash=z(),opening=z())
    out['crease'][cm]=t[cm]
    luma=0.299*t[...,0]+0.587*t[...,1]+0.114*t[...,2]
    if kind=='closed':
        out['lash'][body]=t[body]; return out,0
    dark=(luma<thr)&body
    runs=np.zeros(w,int); ended=np.zeros(w,bool); top=np.zeros(w,int)
    for x in range(w):
        ys=np.where(body[:,x])[0]
        if len(ys)==0: continue
        y0=ys[0]; y=y0
        while y<h and body[y,x] and dark[y,x]: y+=1
        runs[x]=y-y0; top[x]=y0; ended[x]=(y<h and body[y,x])
    big=runs[runs>=12]; med=np.percentile(big,20) if len(big) else 8
    cap=int(round(med*capmul))+1
    xs=np.array([x for x in range(w) if 15<=runs[x]<=cap+2])
    yl=np.array([top[x]+runs[x] for x in xs],float)
    co=np.polyfit(xs,yl,2)
    X=np.arange(w); ylow=np.polyval(co,X)
    # outside the fitted x-range keep the edge flat-ish (no wild extrapolation)
    lo,hi=xs.min(),xs.max()
    ylow[X<lo]=np.polyval(co,lo); ylow[X>hi]=np.polyval(co,hi)
    Y=np.arange(h)[:,None]
    lash=body&(Y<ylow[None,:])
    rest=body&~lash
    n2,l2,s2,_=cv2.connectedComponentsWithStats(rest.astype(np.uint8),connectivity=4)
    if n2>1:
        k=1+np.argmax(s2[1:,4]); rest=(l2==k)
    nori=body&(Y>=(ylow[None,:]-6))&(X[None,:]>=lo)&(X[None,:]<=hi)
    nori&=(cv2.dilate(rest.astype(np.uint8),np.ones((15,15),np.uint8))>0)
    out['lash'][lash]=t[lash]
    # opening: solid white lens (like B-4): fill = rest + overlap into lash band
    op=nori|rest
    cl=cv2.morphologyEx(op.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))>0
    out['opening'][cl]=1.0
    return out,cap

def put(t,pos,W,H):
    c=np.zeros((H,W,4),np.float32); x,y=pos; h,w=t.shape[:2]; hh=min(h,H-y); ww=min(w,W-x); c[y:y+hh,x:x+ww]=t[:hh,:ww]; return c
def smooth_mask(a,sig=1.5):
    m=cv2.GaussianBlur(a[...,3],(0,0),sig); o=np.ones_like(a); o[...,3]=np.clip((m-0.5)*4+0.5,0,1); return o

def main():
    global B3DIR
    ap=argparse.ArgumentParser(); ap.add_argument("--eye-layers",required=True); ap.add_argument("--b3",required=True); ap.add_argument("--out",required=True)
    ap.add_argument("--closed-lift",type=int,default=12,help="閉じ目の線を、開き目の下端からどれだけ上に置くか(px)")
    a=ap.parse_args(); B3DIR=a.b3; os.makedirs(a.out,exist_ok=True); meta={}
    for e in "ab":
        ref=L(os.path.join(a.eye_layers,"eye_open_%s_reference.png"%e)); H,W=ref.shape[:2]
        R=(ref[...,:3]*ref[...,3:4]).astype(np.float32); src=L(os.path.join(B3DIR,"eyesrc_%s_open.png"%e)); best=None
        for s in np.arange(0.8,1.6,0.01):
            t=cv2.resize(src,None,fx=s,fy=s,interpolation=cv2.INTER_AREA)
            if t.shape[0]>H or t.shape[1]>W: continue
            v,mn=match(R,t,np.repeat(t[...,3:4],3,2).astype(np.float32))
            if best is None or v<best[0]: best=(v,s,mn)
        SC[e]=float(best[1]); print(e,"B-3の開き目 → B-4: 倍率 %.2f 位置 %s 誤差 %.3f"%(best[1],best[2],best[0]))
        hf=sc(e,"half"); v,hp=match(R,hf,np.repeat(hf[...,3:4],3,2).astype(np.float32)); print(e,"半目の位置",hp,"誤差 %.3f"%v)
        ly={n:L(os.path.join(a.eye_layers,"eye_open_%s_%s.png"%(e,n))) for n in("lash","crease","opening")}
        kf={0:ly}
        for k,state in((2,"half"),(4,"closed")):
            t=sc(e,state); o,_=split_state(t,state)
            if state=="half": pos=hp
            else:
                x=int(round(hp[0]+hf.shape[1]/2-t.shape[1]/2)); ys=np.where((ly["opening"][...,3]>0.5).any(1))[0]; ybot=ys.max()
                yy=np.where((o["lash"][...,3]>0.5).any(1))[0]; cy=(yy.min()+yy.max())/2; pos=(x,int(round(ybot-a.closed_lift-cy)))
            Ld={n:put(o[n],pos,W,H) for n in o}
            Ld["opening"]=smooth_mask(Ld["opening"])*(Ld["opening"][...,3:4]>0.01) if state=="half" else np.zeros((H,W,4),np.float32)
            kf[k]=Ld
        for layer in("lash","crease","opening"):
            for k in (1,3):
                p,q=kf[k-1][layer],kf[k+1][layer]
                img=mlf.interpolate_shape(p,q,0.5) if layer=="opening" else mlf.interpolate(p,q,0.5,mlf.flow(p,q),mlf.flow(q,p))
                kf.setdefault(k,{})[layer]=img
            for k in range(5): mlf.save(a.out,mlf.name(e,layer,None if k==0 else k),kf[k][layer])
        meta[e]=dict(scale=SC[e],half_pos=[int(hp[0]),int(hp[1])])
    json.dump(meta,open(os.path.join(a.out,"_keyframes.json"),"w"),indent=1)
    print("書き出し:",a.out,"→ 次: python Tools/make_lid_frames.py all --parts",a.out,"--out LidWarp先")

if __name__=="__main__":
    main()
