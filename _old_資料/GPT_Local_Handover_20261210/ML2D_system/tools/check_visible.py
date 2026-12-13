#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPTが「立ち絵を編集して、その部分以外を緑に」で出した複数のパーツを、立ち絵と画素で照合する。
check_inplace.py との違い: 「他のパーツが隠している所(のりしろで描き足した所)」を、減点しない。
  = どのパーツでも説明できない画素だけを「描き直し・ずれ」と数える。
使い方: python Tools/check_visible.py --standing 立ち絵.png 名前=ファイル.png 名前=ファイル.png ... [--tol 24]
出力: 各パーツの「自分で一致 %」「他パーツ込みで説明できる %」「説明できない px」と、赤で示した vis_名前.png(カレントに)
目安: 体など単独で出すもの → 説明できる 90%以上。髪など他の髪パーツの束と重なるものは、全部のパーツをまとめて渡す。
必要: python3, numpy, Pillow(同じフォルダの check_inplace.py)
"""
import sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
from check_inplace import keyed_alpha

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--standing',required=True); ap.add_argument('--tol',type=float,default=24); ap.add_argument('parts',nargs='+')
    a=ap.parse_args(); st=np.asarray(Image.open(a.standing).convert('RGB')).astype(np.float32)
    D={};M={}
    for s in a.parts:
        n,p=s.split('=',1); ly=np.asarray(Image.open(p).convert('RGB')).astype(np.float32)
        if ly.shape!=st.shape: print(n,'NG: 画像の大きさが違う',ly.shape,st.shape); continue
        m=keyed_alpha(ly.astype(np.uint8),[0,255,0])>0.95; M[n]=m; D[n]=(np.abs(ly-st).max(2)<a.tol)&m
    anyok=np.zeros(st.shape[:2],bool)
    for n in D: anyok|=D[n]
    for n in D:
        m=M[n]; print("%-12s 自分で一致 %5.1f%%  他パーツ込みで説明できる %5.1f%%  説明できない %d px"%(n,D[n][m].mean()*100,anyok[m].mean()*100,int((m&~anyok).sum())))
        v=st*0.35; v[m&~anyok]=[255,0,0]; v[D[n]]=st[D[n]]; Image.fromarray(v.clip(0,255).astype(np.uint8)).save('vis_%s.png'%n)
if __name__=="__main__": main()
