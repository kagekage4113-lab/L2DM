#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""緑背景から切ったパーツの、縁の「緑のゴミ」を消す。
使い方: python Tools/despill_parts.py フォルダ [フォルダ...]   (中の PNG を上書き。reference_* / *_元.png は除く)
やること: ①緑が強い画素は透明に寄せる ②緑かぶりを抑える ③半透明の縁の色を、内側の色で置き換える。
必要: python3, numpy, opencv-python, Pillow
"""
import sys, glob, os
import numpy as np, cv2
from PIL import Image

def despill(path):
    im=np.asarray(Image.open(path).convert('RGBA')).astype(np.float32); rgb=im[...,:3]; a=im[...,3]/255
    mx=np.maximum(rgb[...,0],rgb[...,2]); ex=np.clip(rgb[...,1]-mx,0,255)
    a2=a*(1-np.clip((ex-8)/40,0,1)); rgb[...,1]=np.minimum(rgb[...,1],mx+2)
    edge=(a>0.02)&(a<0.98)
    if edge.any():
        solid=(a>=0.98).astype(np.float32)
        blur=cv2.blur(rgb*solid[...,None],(7,7)); w=cv2.blur(solid,(7,7)); fill=blur/np.maximum(w[...,None],1e-3)
        use=edge&(w>0.05); rgb[use]=fill[use]
    Image.fromarray(np.dstack([rgb,a2*255]).clip(0,255).astype(np.uint8)).save(path)

if __name__=="__main__":
    for d in sys.argv[1:]:
        for p in glob.glob(os.path.join(d,'*.png')):
            b=os.path.basename(p)
            if b.startswith('reference') or '_元' in b: continue
            despill(p)
    print("done")
