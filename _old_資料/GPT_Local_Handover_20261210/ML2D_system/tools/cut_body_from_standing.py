#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""立ち絵(緑背景)から、体の部分(首から下: えり・肩・腕・袖・アスコット・胴)を、そのまま1枚に切り抜く。
GPTで体を描き直すと、立ち絵と形が合わなくなるため、体は立ち絵そのものを使う方式。
  - 背景は色の混ざりを戻して透明にする(緑の縁が残らない)
  - 髪の毛が体の前にかかっている部分は取り除き、まわりの色でうめる(髪は髪パーツが描く)
  - 首は、あごの下のところを上へ引き伸ばして、顔の下に隠れる分を足す(うなずきで隙間が出ない)
使い方:
  python Tools/cut_body_from_standing.py --standing Characters/Reimu/source/standing_A.png --out Characters/Reimu/parts_cut \\
      --top 500 --neck-x 688 --neck-extend 70
出力: body_cut.png(切り抜いた絵) と body_cut.json(キャンバス上の左上 x,y)
必要: python3, numpy, opencv-python, Pillow
"""
import argparse, json, os
import numpy as np, cv2
from PIL import Image

def keyed(rgb, bg):
    f=rgb.astype(np.float32); bgx=float(bg[1]-max(bg[0],bg[2]))
    a=1.0-np.clip((f[...,1]-np.maximum(f[...,0],f[...,2]))/bgx,0,1)
    a=np.where(a<0.04,0,a)
    al=np.maximum(a,1e-3)[...,None]
    c=(f-(1-a[...,None])*np.array(bg,np.float32))/al
    return np.clip(c,0,255), a

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--standing",required=True); ap.add_argument("--out",required=True)
    ap.add_argument("--top",type=int,default=500,help="これより上は切り抜かない(あごの高さ)")
    ap.add_argument("--neck-x",type=int,default=688); ap.add_argument("--neck-extend",type=int,default=70)
    ap.add_argument("--hair-area",type=int,default=40,help="髪とみなす暗い塊の最小面積(探す範囲の中だけ)")
    ap.add_argument("--close-size",type=int,default=121,help="髪の跡をうめる範囲を決める輪郭の閉じ具合(px)")
    ap.add_argument("--hair-rows",type=int,default=140,help="髪を探す範囲(--top から下へ何行)")
    ap.add_argument("--hair-inner-l",type=int,default=570,help="この x より左だけ髪を探す(左側)")
    ap.add_argument("--hair-inner-r",type=int,default=810,help="この x より右だけ髪を探す(右側)")
    a=ap.parse_args(); os.makedirs(a.out,exist_ok=True)
    im=np.asarray(Image.open(a.standing).convert("RGB")); H,W=im.shape[:2]
    bg=np.median(np.concatenate([im[:6,:6].reshape(-1,3),im[:6,-6:].reshape(-1,3)]),0)
    col,al=keyed(im,bg)
    body=(al>0.02); body[:a.top]=False
    hsv=cv2.cvtColor(col.astype(np.uint8),cv2.COLOR_RGB2HSV)
    # 髪: 肩のまわり(左右の外側)にある、暗い茶色の大きな塊だけ。赤いリボンの影や、えりの線は取らない
    zone=np.zeros((H,W),bool); zone[a.top:a.top+a.hair_rows,:a.hair_inner_l]=True; zone[a.top:a.top+a.hair_rows,a.hair_inner_r:]=True
    zone[a.top:a.top+45,:]=True   # あごの下〜首のよこ(後ろ髪が見える所)
    dark=(hsv[...,2]<125)&(al>0.5)&body&zone
    n,lab,st,_=cv2.connectedComponentsWithStats(dark.astype(np.uint8),connectivity=8)
    hair=np.zeros((H,W),bool)
    for i in range(1,n):
        if st[i,4]>=a.hair_area: hair|=(lab==i)
    # 髪のまわりのにじみ(茶色い縁)も髪に入れる。赤い飾り(R が大きい)は入れない
    halo=(cv2.dilate(hair.astype(np.uint8),np.ones((15,15),np.uint8))>0)&(col[...,0]<170)&(hsv[...,2]<190)&(al>0.2)
    hair=hair|halo
    hair=cv2.dilate(hair.astype(np.uint8),np.ones((5,5),np.uint8))>0
    keep=body&~hair
    # 色が不確かな縁(半透明)は、すぐ内側の色で置きかえる(緑の縁・にじみを消す)
    sure=(al>0.85)&keep
    base=cv2.inpaint(np.where(sure[...,None],col,0).astype(np.uint8),(~sure&(keep|hair)).astype(np.uint8)*255,3,cv2.INPAINT_TELEA)
    # 髪を除いた所: 近く(30px以内)だけ周りの色でうめる。それより外は透明
    near=cv2.dilate(keep.astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(61,61)))>0
    closed=cv2.morphologyEx(keep.astype(np.uint8),cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(a.close_size,a.close_size)))>0   # 髪を除いた輪郭の内側だけうめる(外側の髪は透明に)
    fill=hair&near&closed&~keep
    out=base.copy(); alpha=np.where(keep,al,np.where(fill,1.0,0.0))
    # 小さなごみ(外れた点)を消す
    m=(alpha>0.02).astype(np.uint8); n2,l2,s2,_=cv2.connectedComponentsWithStats(m,connectivity=8)
    big=np.zeros((H,W),bool)
    for i in range(1,n2):
        if s2[i,4]>=2000: big|=(l2==i)
    alpha=np.where(big,alpha,0.0)
    # 首の引き伸ばし(あごの下の行を上へ)
    row=a.top+4; seg=np.where(alpha[row]>0.5)[0]
    seg=seg[(seg>a.neck_x-90)&(seg<a.neck_x+90)]
    seg=np.array([x for x in seg if out[row,x,0]>200 and out[row,x,1]>140 and out[row,x,2]>120])   # 肌の色の所だけ(髪は引き伸ばさない)
    if len(seg):
        x0,x1=int(seg.min()),int(seg.max())
        for y in range(a.top-a.neck_extend,a.top):
            out[y,x0:x1+1]=out[row,x0:x1+1]; alpha[y,x0:x1+1]=1.0
    ys,xs=np.where(alpha>0.02); y0,y1,x0,x1=ys.min(),ys.max()+1,xs.min(),xs.max()+1
    rgba=np.dstack([out,(np.clip(alpha,0,1)*255).astype(np.uint8)])[y0:y1,x0:x1]
    Image.fromarray(rgba,"RGBA").save(os.path.join(a.out,"body_cut.png"))
    json.dump(dict(x=int(x0),y=int(y0),w=int(x1-x0),h=int(y1-y0),canvasW=W,canvasH=H),open(os.path.join(a.out,"body_cut.json"),"w"),indent=1)
    print("body_cut.png",rgba.shape[1],"x",rgba.shape[0],"位置",x0,y0,"/ 髪を除いた画素",int(hair.sum()))
if __name__=="__main__": main()
