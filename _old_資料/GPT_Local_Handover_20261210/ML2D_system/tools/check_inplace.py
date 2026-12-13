#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPTに「立ち絵を編集して、このパーツ以外を緑にして」と頼んだ結果が、元の立ち絵と同じ位置・大きさ・絵柄かを、画素で調べる。
使い方:
  python Tools/check_inplace.py --standing 立ち絵.png --layer 後ろ髪.png [--bg 00FF00] [--tol 14] [--out 結果フォルダ]
調べること:
  1) 画像の大きさが同じか(違うなら、縮尺が変わっている)
  2) パーツが残っている画素のうち、元の立ち絵と同じ色の割合(=描き直されていない割合)
  3) ずれ・拡大縮小の推定(位置が±数pxずれていないか、倍率が1でないか)
  4) 元の絵と違う所を赤で塗った確認画像 _diff.png
  ※ 隠れていた所を描き足した部分は、元の絵と違って当然。数字は「立ち絵でそのパーツが見えていた所」で見る
    (見えていた所 = 立ち絵でパーツの色が見えていた所。簡単のため、元の絵と色が近い画素を「一致」とみなし、一致しない画素は赤で見せる)
判定の目安: 一致 90%以上・ずれ 1px 以下・倍率 1.00±0.01 なら、立ち絵と同じ座標で使える。
         一致が低い、または、ずれ・倍率がある → 画像処理で切り抜く方式に切り替える。
必要: python3, numpy, opencv-python, Pillow
"""
import argparse, os
import numpy as np, cv2
from PIL import Image

def keyed_alpha(rgb, bg):
    f=rgb.astype(np.float32); bgx=float(bg[1]-max(bg[0],bg[2]))
    a=1.0-np.clip((f[...,1]-np.maximum(f[...,0],f[...,2]))/bgx,0,1)
    return np.where(a<0.04,0,a)

def match_rate(st, ly, alpha, tol, dx=0, dy=0, s=1.0):
    h,w=ly.shape[:2]
    M=np.float32([[s,0,dx],[0,s,dy]])
    ly2=cv2.warpAffine(ly,M,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0)
    a2=cv2.warpAffine(alpha,M,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0)
    m=a2>0.95
    d=np.abs(ly2.astype(np.float32)-st.astype(np.float32)).max(2)
    return float((d[m]<tol).mean()) if m.any() else 0.0, d, m

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--standing",required=True); ap.add_argument("--layer",required=True)
    ap.add_argument("--bg",default="00FF00"); ap.add_argument("--tol",type=float,default=14); ap.add_argument("--out",default=None)
    a=ap.parse_args()
    st=np.asarray(Image.open(a.standing).convert("RGB")); ly_im=Image.open(a.layer); ly=np.asarray(ly_im.convert("RGB"))
    print("立ち絵 %dx%d / パーツ画像 %dx%d"%(st.shape[1],st.shape[0],ly.shape[1],ly.shape[0]))
    if ly.shape[:2]!=st.shape[:2]:
        print("NG: 画像の大きさが違う(縮尺が変わっている)。この画像は、立ち絵と同じ座標では使えない。"); return 1
    if ly_im.mode=="RGBA" and np.asarray(ly_im)[...,3].min()<255: alpha=np.asarray(ly_im)[...,3].astype(np.float32)/255
    else:
        bg=[int(a.bg[i:i+2],16) for i in (0,2,4)]; alpha=keyed_alpha(np.asarray(Image.open(a.layer).convert("RGB")),bg)
    r0,d,m=match_rate(st,ly,alpha,a.tol)
    print("パーツのある画素: %d / 立ち絵と同じ色の割合: %.1f%%"%(int(m.sum()),r0*100))
    # ずれ・倍率の探索(粗→細)
    best=(r0,0,0,1.0)
    for s in (0.98,0.99,1.0,1.01,1.02):
        for dy in range(-4,5):
            for dx in range(-4,5):
                if s==1.0 and dx==0 and dy==0: continue
                r,_,_=match_rate(st,ly,alpha,a.tol,dx,dy,s)
                if r>best[0]+0.01: best=(r,dx,dy,s)
    if best[1:]==(0,0,1.0): print("ずれ・倍率: 見つからない(今の位置・大きさが最良)")
    else: print("ずれ・倍率: dx=%d dy=%d 倍率%.2f にすると %.1f%% に上がる(今は %.1f%%)"%(best[1],best[2],best[3],best[0]*100,r0*100))
    out=a.out or os.path.dirname(os.path.abspath(a.layer)); os.makedirs(out,exist_ok=True)
    vis=st.copy().astype(np.float32)*0.35
    diff=m&(d>=a.tol); vis[m&~diff]=ly[m&~diff]; vis[diff]=[255,0,0]
    Image.fromarray(vis.clip(0,255).astype(np.uint8)).save(os.path.join(out,"_diff.png"))
    ok=r0>=0.90 and best[1:]==(0,0,1.0)
    print("判定:", "合格(同じ座標で使える)" if ok else "不合格(描き直し・ずれ・縮尺あり) → 画像処理の切り抜きに切り替えを検討")
    print("確認画像:",os.path.join(out,"_diff.png"),"(赤=元の絵と違う所)")
    return 0 if ok else 2
if __name__=="__main__": raise SystemExit(main())
