#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目のパーツシート(B-4)から、層(白目・黒目・まつ毛・二重・目の開き)を、同じキャンバスに揃えて書き出す。

手順:
  1) シートを切り出す(Tools/split_sheet.py)。2通り必要:
     python Tools/split_sheet.py eye_sheet.png --merge 8 --min-area 100 --out DIR8 --names comp_a comp_b white_a white_b iris_a iris_b lash_a lash_b crease_a crease_b opening_a opening_b
     python Tools/split_sheet.py eye_sheet.png --merge 1 --min-area 100 --out DIR1 --names comp_a comp_arc_a comp_b comp_arc_b white_a white_b iris_a iris_b lash_a lash_arc_a lash_b lash_arc_b crease_a crease_b opening_a opening_b
     (シートの並びが違うときは、--list で下見して名前の順番を直す)
  2) python Tools/make_eye_layers.py DIR8 DIR1 --out 出力フォルダ
出力: eye_open_{a,b}_{white,iris,lash,crease,opening,lowerlash(空),reference}.png と _registration.json
仕組み: 完成形の目(comp)を見本にして、各層の「倍率と位置」を、テンプレートマッチで探して合わせる。
  黒目=色で / まつ毛=暗い画素の形で / 白目・開き=目の内側の形で。二重の弧は、完成形の弧をそのまま使う。
必要: python3, numpy, opencv-python, Pillow
"""
import sys, os, json, argparse
import numpy as np, cv2
from PIL import Image
D=D1=None

def L(p): return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32)/255.0
def scaled(img,s):
    h,w=img.shape[:2]; return cv2.resize(img,(max(2,int(round(w*s))),max(2,int(round(h*s)))),interpolation=cv2.INTER_AREA if s<1 else cv2.INTER_LINEAR)
def search(target, templ, mask, scales, method=cv2.TM_CCORR_NORMED):
    best=(-1,None)
    for s in scales:
        t=scaled(templ,s); m=scaled(mask,s)
        if t.shape[0]>target.shape[0] or t.shape[1]>target.shape[1]: continue
        r=cv2.matchTemplate(target.astype(np.float32),t.astype(np.float32),method,mask=np.repeat(m[...,None],t.shape[2],2).astype(np.float32) if t.ndim==3 else m.astype(np.float32))
        r=np.nan_to_num(r,nan=-1,posinf=-1,neginf=-1)
        _,mx,_,loc=cv2.minMaxLoc(r)
        if mx>best[0]: best=(mx,(s,loc[0],loc[1]))
    return best
def pad(img,p):  # 余白を足す(はみ出しても探せるように)
    return cv2.copyMakeBorder(img,p,p,p,p,cv2.BORDER_CONSTANT,value=0)
def run(e):
    comp=L('%s/comp_%s.png'%(D,e)); P=30
    ca=pad(comp[...,3],P); crgb=pad(comp[...,:3]*comp[...,3:4],P)
    res={}
    # iris: RGBで合わせる
    ir=L('%s/iris_%s.png'%(D,e)); sc,pos=search(crgb, ir[...,:3]*ir[...,3:4], ir[...,3], np.arange(0.55,1.21,0.02))
    res['iris']=(sc,pos); 
    # lash: 暗い画素
    lash=L('%s/lash_%s.png'%(D1,e))
    luma=comp[...,:3].mean(2); dark=((luma<0.42)&(comp[...,3]>0.5)).astype(np.float32); dk=pad(dark,P)
    sc,pos=search(dk, lash[...,3], np.ones_like(lash[...,3]), np.arange(0.7,1.31,0.02)); res['lash']=(sc,pos)
    return comp,res,P
M=24  # キャンバスの余白
def place(canvas, layer, s, x, y):
    """layer(RGBA float)をs倍して、(x,y)に重ねる(通常のアルファ合成)"""
    t=scaled(layer,s) if abs(s-1)>1e-3 else layer
    h,w=t.shape[:2]; H,W=canvas.shape[:2]
    x0,y0=max(0,x),max(0,y); x1,y1=min(W,x+w),min(H,y+h)
    if x1<=x0 or y1<=y0: return
    src=t[y0-y:y1-y,x0-x:x1-x]; dst=canvas[y0:y1,x0:x1]
    a=src[...,3:4]; out_a=a+dst[...,3:4]*(1-a)
    rgb=(src[...,:3]*a+dst[...,:3]*dst[...,3:4]*(1-a))/np.maximum(out_a,1e-6)
    canvas[y0:y1,x0:x1,:3]=rgb; canvas[y0:y1,x0:x1,3:4]=out_a
def layer_canvas(layer,s,x,y,W,H):
    c=np.zeros((H,W,4),np.float32); place(c,layer,s,x,y); return c
def solve(e):
    comp=L('%s/comp_%s.png'%(D,e)); ch,cw=comp.shape[:2]; P=40
    pa=lambda a: pad(a,P)
    out={}
    # 黒目
    ir=L('%s/iris_%s.png'%(D,e)); sc,(s,x,y)=search(pa(comp[...,:3]*comp[...,3:4]), ir[...,:3]*ir[...,3:4], ir[...,3], np.arange(0.55,1.21,0.01)); out['iris']=(ir,s,x-P,y-P,sc)
    # まつ毛(本体)と二重の細い弧
    luma=comp[...,:3].mean(2); dark=((luma<0.42)&(comp[...,3]>0.5)).astype(np.float32)
    lash=L('%s/lash_%s.png'%(D1,e)); sc,(s,x,y)=search(pa(dark), lash[...,3], np.ones_like(lash[...,3]), np.arange(0.9,1.11,0.01)); out['lash']=(lash,s,x-P,y-P,sc)
    arc=L('%s/lash_arc_%s.png'%(D1,e)); sc,(s,x,y)=search(pa(dark), arc[...,3], np.ones_like(arc[...,3]), np.arange(0.9,1.11,0.01)); out['arc']=(arc,s,x-P,y-P,sc)
    # 目の内側 = 完成形から、まつ毛と弧を除いた所
    lr=layer_canvas(out['lash'][0],out['lash'][1],out['lash'][2],out['lash'][3],cw,ch)[...,3]
    ar=layer_canvas(out['arc'][0],out['arc'][1],out['arc'][2],out['arc'][3],cw,ch)[...,3]
    inner=((comp[...,3]>0.5)&(cv2.dilate(np.maximum(lr,ar),np.ones((5,5)))<0.2)).astype(np.float32)
    for nm in ('white','opening'):
        ly=L('%s/%s_%s.png'%(D,nm,e)); sc,(s,x,y)=search(pa(inner), ly[...,3], np.ones_like(ly[...,3]), np.arange(0.7,1.31,0.01)); out[nm]=(ly,s,x-P,y-P,sc)
    cr=L('%s/crease_%s.png'%(D,e)); out['crease']=(cr,None,None,None,None)
    return comp,out
def compose(out,cw,ch):
    cv=np.zeros((ch,cw,4),np.float32)
    ly,s,x,y,_=out['white']; place(cv,ly,s,x,y)
    ir=layer_canvas(*[out['iris'][i] for i in range(4)],cw,ch)
    op=layer_canvas(*[out['opening'][i] for i in range(4)],cw,ch)[...,3:4]
    ir[...,3:4]*=op; 
    a=ir[...,3:4]; oa=a+cv[...,3:4]*(1-a); cv[...,:3]=(ir[...,:3]*a+cv[...,:3]*cv[...,3:4]*(1-a))/np.maximum(oa,1e-6); cv[...,3:4]=oa
    for k in ('lash','arc'):
        ly,s,x,y,_=out[k]; place(cv,ly,s,x,y)
    return cv

def main():
    global D, D1
    ap=argparse.ArgumentParser(); ap.add_argument("dir8"); ap.add_argument("dir1"); ap.add_argument("--out",default="eye_layers"); ap.add_argument("--margin",type=int,default=20)
    a=ap.parse_args(); D=a.dir8; D1=a.dir1; os.makedirs(a.out,exist_ok=True); meta={}
    for e in "ab":
        comp,out=solve(e); ch,cw=comp.shape[:2]; W,H=cw+a.margin*2,ch+a.margin*2
        def put(name,layer,s,x,y):
            c=layer_canvas(layer,s,x+a.margin,y+a.margin,W,H)
            Image.fromarray((c.clip(0,1)*255+0.5).astype(np.uint8),"RGBA").save(os.path.join(a.out,"eye_open_%s_%s.png"%(e,name)))
        for k,nm in (("white","white"),("iris","iris"),("lash","lash"),("opening","opening")):
            ly,s,x,y,sc=out[k]; put(nm,ly,s,x,y); meta["%s_%s"%(e,nm)]=dict(scale=float(s),x=int(x),y=int(y),score=round(float(sc),3))
        # 二重: 完成形の弧を、そのまま(等倍で見つける)
        ca=L("%s/comp_arc_%s.png"%(D1,e)); P=40
        sc,(s,x,y)=search(pad(comp[...,:3]*comp[...,3:4],P), ca[...,:3]*ca[...,3:4], ca[...,3], np.arange(0.97,1.04,0.01))
        put("crease",ca,1.0,x-P,y-P); meta["%s_crease"%e]=dict(scale=1.0,x=int(x-P),y=int(y-P),score=round(float(sc),3))
        Image.fromarray(np.zeros((H,W,4),np.uint8),"RGBA").save(os.path.join(a.out,"eye_open_%s_lowerlash.png"%e))
        c=np.zeros((H,W,4),np.float32); c[a.margin:a.margin+ch,a.margin:a.margin+cw]=comp
        Image.fromarray((c*255+0.5).astype(np.uint8),"RGBA").save(os.path.join(a.out,"eye_open_%s_reference.png"%e))
        meta["%s_canvas"%e]=[W,H]
        low=[k for k,v in meta.items() if isinstance(v,dict) and v.get("score",1)<0.6 and k.startswith(e)]
        if low: print("WARN 一致度が低い層(見て確認):",low)
    json.dump(meta,open(os.path.join(a.out,"_registration.json"),"w"),indent=1,ensure_ascii=False); print("書き出し:",a.out)

if __name__=="__main__":
    main()
