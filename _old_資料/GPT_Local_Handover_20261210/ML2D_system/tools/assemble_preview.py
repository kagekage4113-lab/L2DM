#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""パーツを立ち絵の上に並べた確認画像と、rough_layout.json を作る。
使い方:
  python Tools/assemble_preview.py --spec Characters/Reimu/layout/spec.json --standing Characters/Reimu/source/standing_A.png --out Characters/Reimu/layout
spec.json の形(座標は立ち絵の画素。左上が原点):
  {"canvasW":1369,"canvasH":1149,"items":[
    {"name":"face_base","file":"Characters/Reimu/parts_B1/face_base.png","png":"face_base","order":12,
     "w":255,"cx":688,"top":166,"flip":false,"active":true}, ...]}
  大きさ: "scale"(倍率) か "w"(パーツの絵のある部分の横幅=画素)。 横位置: "cx"(中心) か "left"。 縦位置: "cy"(中心) か "top"。
出力: _assembled.png(パーツだけ) / _overlay.png(立ち絵と半々に重ねる) / rough_layout.json(Unity の Build Rough Avatar 用。x,y は絵の左上)
"""
import argparse, json, os
import numpy as np
from PIL import Image

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--spec",required=True); ap.add_argument("--standing"); ap.add_argument("--out",required=True); a=ap.parse_args()
    sp=json.load(open(a.spec,encoding="utf-8")); W,H=sp["canvasW"],sp["canvasH"]
    os.makedirs(a.out,exist_ok=True); items=sorted(sp["items"],key=lambda i:i["order"])
    canvas=Image.new("RGBA",(W,H),(0,0,0,0)); out=[]
    for it in items:
        im=Image.open(it["file"]).convert("RGBA"); bb=im.getchannel("A").point(lambda v:255 if v>20 else 0).getbbox() or (0,0,im.width,im.height)
        bw=bb[2]-bb[0]; bh=bb[3]-bb[1]
        s=it.get("scale") or it["w"]/float(bw)
        tw,th=bw*s,bh*s
        x0=it["left"] if "left" in it else it["cx"]-tw/2
        y0=it["top"] if "top" in it else it["cy"]-th/2
        px=x0-bb[0]*s; py=y0-bb[1]*s   # 絵(余白込み)の左上
        if "imgx" in it: px=it["imgx"]; py=it["imgy"]   # 絵の左上を直接指定(余白込みの画像用)
        r=dict(name=it["name"],png=it["png"],x=round(px,1),y=round(py,1),scale=round(s,4),flip=bool(it.get("flip",False)),order=it["order"],active=bool(it.get("active",True)))
        out.append(r)
        if not r["active"]: continue
        t=im.resize((max(1,round(im.width*s)),max(1,round(im.height*s))),Image.LANCZOS)
        if r["flip"]: t=t.transpose(Image.FLIP_LEFT_RIGHT)
        layer=Image.new("RGBA",(W,H),(0,0,0,0)); layer.paste(t,(round(px),round(py))); canvas=Image.alpha_composite(canvas,layer)
    json.dump(dict(canvasW=W,canvasH=H,items=out),open(os.path.join(a.out,"rough_layout.json"),"w"),indent=2,ensure_ascii=False)
    bg=Image.new("RGBA",(W,H),(40,40,40,255)); asm=Image.alpha_composite(bg,canvas); asm.convert("RGB").save(os.path.join(a.out,"_assembled.png"))
    if a.standing:
        st=Image.open(a.standing).convert("RGBA").resize((W,H)); Image.blend(st,asm,0.5).convert("RGB").save(os.path.join(a.out,"_overlay.png"))
    print("書き出し:",a.out)
if __name__=="__main__": main()
