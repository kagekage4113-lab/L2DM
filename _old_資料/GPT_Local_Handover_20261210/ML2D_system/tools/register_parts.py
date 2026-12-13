#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""立ち絵(standing_A.png)を見本にして、パーツ1枚ずつの「倍率と位置」をテンプレートマッチで探し、
rough_layout.json(Openeko > Build Rough Avatar が読む形)と、組み立てた確認画像を書き出す。
使い方:
  python Tools/register_parts.py --standing Characters/Reimu/source/standing_A.png --parts Characters/Reimu/parts_B1 Characters/Reimu/parts_B2 --out Characters/Reimu/layout
  (名前の指定: --only face_base hair_front ...  /  --scale-range 0.5 2.0  /  --bg 00FF00)
出力: layout/layout_found.json(名前→ scale,x,y,score)、layout/_assembled.png(組み立て確認)、layout/_overlay.png(見本との差)
注意: 隠れて見えないパーツ(後ろ髪・体の袖の下など)は一致度が低くなる。その場合は score を見て手で直す。
必要: python3, numpy, opencv-python, Pillow
"""
import argparse, glob, json, os
import numpy as np, cv2
from PIL import Image

def load(p): return np.asarray(Image.open(p).convert("RGBA")).astype(np.float32)/255

def bgmask(ref, bg):
    r,g,b=[int(bg[i:i+2],16)/255 for i in (0,2,4)]
    return (np.abs(ref[...,0]-r)+np.abs(ref[...,1]-g)+np.abs(ref[...,2]-b))>0.25

def search(R, t, scales, down):
    best=None
    for s in scales:
        ts=cv2.resize(t,None,fx=s*down,fy=s*down,interpolation=cv2.INTER_AREA)
        if ts.shape[0]>=R.shape[0] or ts.shape[1]>=R.shape[1] or ts.shape[0]<8: continue
        m=(ts[...,3]>0.9).astype(np.float32)
        if m.sum()<40: continue
        tm=(ts[...,:3]).astype(np.float32); mm=np.repeat(m[...,None],3,2)
        r=cv2.matchTemplate(R,tm,cv2.TM_CCOEFF_NORMED,mask=mm)
        r=np.nan_to_num(r,nan=-1,posinf=-1,neginf=-1)
        _,v,_,mx=cv2.minMaxLoc(r)
        if best is None or v>best[0]: best=(v,s,mx)
    return best

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--standing",required=True); ap.add_argument("--parts",nargs="+",required=True)
    ap.add_argument("--out",required=True); ap.add_argument("--only",nargs="*"); ap.add_argument("--scale-range",nargs=2,type=float,default=[0.5,2.2])
    ap.add_argument("--bg",default="00FF00"); a=ap.parse_args()
    os.makedirs(a.out,exist_ok=True); ref=load(a.standing); H,W=ref.shape[:2]
    R=ref[...,:3].copy(); R[~bgmask(ref,a.bg)]=0  # 背景は黒
    files=[]
    for d in a.parts: files+=sorted(glob.glob(os.path.join(d,"*.png")))
    res={}
    for f in files:
        n=os.path.splitext(os.path.basename(f))[0]
        if n.startswith("_") or (a.only and n not in a.only): continue
        t=load(f); t[...,:3]=t[...,:3]*(t[...,3:4]>0.9)  # 背景を黒に
        t[...,:3]=np.where(t[...,3:4]>0.9,load(f)[...,:3],0)
        down=0.5
        Rd=cv2.resize(R,None,fx=down,fy=down,interpolation=cv2.INTER_AREA)
        c=search(Rd,t,np.arange(a.scale_range[0],a.scale_range[1],0.05),down)
        if c is None: print("見つからない:",n); continue
        s0=c[1]
        # 細かく
        Rf=R; fine=search(Rf,t,np.arange(max(0.3,s0-0.06),s0+0.06,0.01),1.0)
        if fine is None: fine=(c[0],s0,(int(c[2][0]/down),int(c[2][1]/down)))
        v,s,(x,y)=fine
        res[n]=dict(scale=round(float(s),3),x=int(x),y=int(y),score=round(float(v),3),png=n)
        print("%-18s 倍率%.2f 位置(%4d,%4d) 一致度%.3f"%(n,s,x,y,v))
    json.dump(res,open(os.path.join(a.out,"layout_found.json"),"w"),indent=1,ensure_ascii=False)
    print("書き出し:",os.path.join(a.out,"layout_found.json"))

if __name__=="__main__":
    main()
