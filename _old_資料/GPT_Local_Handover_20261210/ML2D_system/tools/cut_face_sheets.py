#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPTの顔パーツのシート(緑背景)を、1つずつの透明PNGに切り出す(霊夢で動いた方式)。
使い方:
  目の層シート(3600x880: 左→右 完成形/白目/黒目/まつ毛/二重/目の開き、上段=a 下段=b):
    python Tools/cut_face_sheets.py eyelayers シート.png --out Characters/X/eyes_cut      → dir8/ dir1/ を作る
    python Tools/make_eye_layers.py Characters/X/eyes_cut/dir8 Characters/X/eyes_cut/dir1 --out Characters/X/eye_layers
  目の3状態シート(1800x880: 開き/半目/閉じ、上段=a 下段=b):
    python Tools/cut_face_sheets.py eyestates シート.png --out Characters/X/parts_B3     → eyesrc_{a,b}_{open,half,closed}.png
    python Tools/make_lid_keyframes.py --eye-layers Characters/X/eye_layers --b3 Characters/X/parts_B3 --out Characters/X/lid_parts
    python Tools/make_lid_frames.py all --parts Characters/X/lid_parts --out Characters/X/lid_warp
  眉・口シート(眉8: 通常a,b/悲しみa,b/喜びa,b/怒りa,b 、口9: 閉/あ/い/う/え/お/笑顔/への字/平ら。並びは固まり単位で自動):
    python Tools/cut_face_sheets.py brows_mouths シート.png --out Characters/X/bm
必要: python3, numpy, opencv-python, Pillow(同じフォルダの check_inplace.py)
"""
import sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
from PIL import Image
from check_inplace import keyed_alpha

def key(rgb):
    a=keyed_alpha(rgb,[0,255,0]); f=rgb.astype(np.float32)
    g=np.minimum(f[...,1],np.maximum(f[...,0],f[...,2])); out=f.copy(); out[...,1]=np.where(a<1,g,f[...,1])
    return np.dstack([out,a*255]).clip(0,255).astype(np.uint8)
def crop(rgba,pad=4):
    ys,xs=np.where(rgba[...,3]>8)
    return rgba[max(0,ys.min()-pad):ys.max()+pad+1, max(0,xs.min()-pad):xs.max()+pad+1]
def save(rgba,path): os.makedirs(os.path.dirname(path),exist_ok=True); Image.fromarray(rgba).save(path)

def eyelayers(sh,out):
    names=['comp','white','iris','lash','crease','opening']
    for ri,e in enumerate('ab'):
        for ci,n in enumerate(names):
            rg=key(sh[ri*440:(ri+1)*440, ci*600:(ci+1)*600]); save(crop(rg),f'{out}/dir8/{n}_{e}.png')
            if n=='lash': save(crop(rg),f'{out}/dir1/lash_{e}.png')
            if n=='comp':
                m=cv2.dilate((rg[...,3]>40).astype(np.uint8),np.ones((3,3),np.uint8))
                nl,lab,st,_=cv2.connectedComponentsWithStats(m); big=1+np.argmax(st[1:,4])
                main=np.where((lab==big)[...,None],rg,0).astype(np.uint8); rest=np.where(((lab!=big)&(lab>0))[...,None],rg,0).astype(np.uint8)
                save(crop(main),f'{out}/dir1/comp_{e}.png'); save(crop(rest),f'{out}/dir1/comp_arc_{e}.png'); save(crop(rest),f'{out}/dir1/lash_arc_{e}.png')
def eyestates(sh,out):
    for ri,e in enumerate('ab'):
        for ci,n in enumerate(['open','half','closed']):
            save(crop(key(sh[ri*440:(ri+1)*440, ci*600:(ci+1)*600])),f'{out}/eyesrc_{e}_{n}.png')
def brows_mouths(sh,out):
    rg=key(sh); m=(rg[...,3]>40).astype(np.uint8)
    k=cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(41,41)))
    n,lab,st,cen=cv2.connectedComponentsWithStats(k)
    items=[(i,cen[i][1],cen[i][0]) for i in range(1,n) if st[i,4]>800]
    H=sh.shape[0]; brow=[t for t in items if t[1]<H*0.41]; mouth=[t for t in items if t[1]>=H*0.41]
    def order(ts,tol):
        rows=[]
        for t in sorted(ts,key=lambda t:t[1]):
            if rows and abs(rows[-1][0][1]-t[1])<tol: rows[-1].append(t)
            else: rows.append([t])
        return [t for r in rows for t in sorted(r,key=lambda t:t[2])]
    bn=['normal_a','normal_b','sad_a','sad_b','joy_a','joy_b','angry_a','angry_b']; mn=['closed','a','i','u','e','o','smile','frown','flat']
    for names,lst in ((bn,order(brow,150)),(mn,order(mouth,150))):
        if len(lst)!=len(names): print('WARN: 数が合わない',len(lst),len(names))
        for nm,t in zip(names,lst):
            part=np.where((lab==t[0])[...,None],rg,0).astype(np.uint8); save(crop(part),f'{out}/{nm}.png')
if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument('kind',choices=['eyelayers','eyestates','brows_mouths']); ap.add_argument('sheet'); ap.add_argument('--out',required=True); a=ap.parse_args()
    sh=np.asarray(Image.open(a.sheet).convert('RGB')); {'eyelayers':eyelayers,'eyestates':eyestates,'brows_mouths':brows_mouths}[a.kind](sh,a.out); print('書き出し:',a.out)
