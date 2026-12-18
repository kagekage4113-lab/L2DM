# 線と影を薄くした調整の見比べ: 現状(線と影なし)・前回(2e0f043 の標準、切り口の太さは近い値)・今回(今の標準)
import sys; sys.path.insert(0,'/root/work/youmu/ovl'); from ovl import *
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',26)
RR=Side('R',Y+'/Arms/R','original').REST
V=[('現状',dict(LW=0,CUT=0,SO=0,SR=0,SH=0)),
   ('前回',dict(LW=1,LS=1,CW=1.1,SO=.4,SR=.3,SH=.35,OFF=.15,SOFT=.3)),
   ('今回',dict())]
cases=[('elbow',(-40,133,.63,0,RR,1),('rest','original'),(740,600,940,880)),
       ('cross',(-40,124,1,-35,114,1),('rest','rest'),(760,780,1030,1000)),
       ('palm',(-10,120,1,0,RR,1),('rest','rest'),(930,640,1180,900))]
out=sys.argv[1]
for name,p,h,box in cases:
    w,hh=box[2]-box[0],box[3]-box[1]; sc=2; W_,H_=int(w*sc),int(hh*sc)
    S=Image.new('RGB',(len(V)*(W_+10),H_+44),'white'); d=ImageDraw.Draw(S)
    for i,(lab,env) in enumerate(V):
        im=scene(run([p],h,env)[0]).crop(box).convert('RGB').resize((W_,H_),Image.LANCZOS)
        S.paste(im,(i*(W_+10),44)); d.text((i*(W_+10)+8,6),lab,fill='black',font=F)
    S.save(f'{out}/thin_{name}.png'); print(name,S.size)
