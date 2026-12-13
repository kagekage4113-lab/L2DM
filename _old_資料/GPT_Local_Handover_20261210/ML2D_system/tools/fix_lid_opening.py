#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""まばたきの「目の開き」(白目・黒目の切り抜き)を、まつ毛に合わせて作り直す。
問題: make_lid_keyframes.py は、半目・閉じ目の絵から開きの形を作るので、
      「開きが中央へ縮んで消える」のに「まつ毛は下の方へ落ちていく」ことになり、閉じる直前にまつ毛が瞬間移動して見える。
直し: f1〜f3 の開き = 開いた目の開き のうち、そのコマのまつ毛の下だけを残す(下まぶた側は動かさない)。f4(閉じ)は空。
使い方: python Tools/fix_lid_opening.py --parts Characters/Reimu/lid_parts    (そのあと make_lid_frames.py all をやり直す)
  --overlap 6 : まつ毛の下端より何px上から開きを残すか(まつ毛の下に少し潜らせて、すき間を出さない)
"""
import argparse, os
import numpy as np, cv2
from PIL import Image

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--parts',required=True); ap.add_argument('--overlap',type=int,default=6); a=ap.parse_args()
    for e in 'ab':
        P=lambda part,k='': os.path.join(a.parts,'eye_open_%s_%s%s.png'%(e,part,k))
        op=np.asarray(Image.open(P('opening')).convert('RGBA')).copy(); H,W=op.shape[:2]
        for k in ('_f1','_f2','_f3','_f4'):
            la=np.asarray(Image.open(P('lash',k)).convert('RGBA'))[...,3]>40
            out=op.copy()
            if k=='_f4' or not la.any():
                # 閉じ: 開きの一番下の細い帯だけ残す(f3からなめらかにつなぐため。完全に閉じたら白目・黒目は隠れる)
                ys=np.where(op[...,3]>128)[0]; ymax=ys.max() if len(ys) else 0
                out[...,3]=(op[...,3]*(np.arange(H)[:,None]>ymax-3)).astype(np.uint8)
            else:
                # 各列のまつ毛の下端(まつ毛のない列は、左右の近い列で埋める)
                low=np.full(W,-1.0,np.float32)
                for x in range(W):
                    ys=np.where(la[:,x])[0]
                    if len(ys): low[x]=ys.max()
                xs=np.where(low>=0)[0]
                low=np.interp(np.arange(W),xs,low[xs]); low=cv2.GaussianBlur(low.reshape(1,-1),(0,0),6).ravel()
                yy=np.arange(H)[:,None]
                keep=(yy>(low[None,:]-a.overlap)).astype(np.float32)
                out[...,3]=(op[...,3]*keep).astype(np.uint8)
            Image.fromarray(out).save(P('opening',k))
        print('eye',e,'開きを作り直しました')
if __name__=="__main__": main()
