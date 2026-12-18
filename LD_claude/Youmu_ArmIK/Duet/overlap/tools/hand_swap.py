import sys; sys.path.insert(0,'/root/work/youmu/ovl'); from ovl import *
import numpy as np
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',24)
RR=Side('R',Y+'/Arms/R','original').REST
p=(-30,112,1,0,RR,1)
lay=run([p],('rest','original'),dict(LW=0,SO=0,SR=0,SH=0))[0]
A=Side('L',Y+'/Arms/L','original'); B=Side('L',Y+'/Arms/L','rest')
ha=A.hand_img(*p[0:3],False); hb=B.hand_img(*p[0:3],False)
def mul(im,a): x=np.asarray(im).copy(); x[...,3]=(x[...,3]*a).astype(np.uint8); return Image.fromarray(x)
def sc(hands):
    rl,ll,rh,_=lay
    c=reach.layer(0,124).convert('RGBA')
    for x in [rh,rl]+hands+[ll]: c.alpha_composite(x)
    c.alpha_composite(reach.layer(129,10**6).convert('RGBA')); bg=Image.new('RGBA',c.size,(205,225,245,255)); bg.alpha_composite(c); return bg
ys,xs=np.nonzero(np.maximum(np.asarray(ha)[...,3],np.asarray(hb)[...,3])); box=(xs.min()-60,ys.min()-60,xs.max()+60,ys.max()+60)
# 60fps の1コマずつ。前回: 古い手が手前のことがあり 0.12 秒(7コマ)かけて消える。今回: 古い手は奥、0.04 秒(3コマ)で消える
fs=1/60
def old_a(k,sec): return max(0.,1-k*fs/sec)
V=[('替える前',[ha])]+[(f'前回 {k}コマ目',[hb,mul(ha,old_a(k,.12))]) for k in (1,3,5)]+[(f'今回 {k}コマ目',[mul(ha,old_a(k,.04)),hb]) for k in (1,2)]+[('替えた後',[hb])]
w,h=box[2]-box[0],box[3]-box[1]; S=Image.new('RGB',(len(V)*(w+10),h+40),'white'); d=ImageDraw.Draw(S)
for i,(lab,hs) in enumerate(V): S.paste(sc(hs).crop(box).convert('RGB'),(i*(w+10),40)); d.text((i*(w+10)+5,6),lab,fill='black',font=F)
S.save(sys.argv[1]); print(S.size)
