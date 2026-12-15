import sys; sys.path.insert(0,'/root/work/mokou')
from seq import *
import rig
from PIL import ImageDraw, ImageFont
F=lambda n:ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',n)
orig=IMG['fore']
rows=[]
for hf in [None,0,-30]:
    a=Arm(); a.reset(); ts=targets(a)
    IMG['fore']=orig if hf is None else rig.elbow_mask_img(a,hide_from=hf)
    cur=a.W.copy(); row=[]
    for i,(n,T) in enumerate(ts):
        if i==4: cur=drag(a,cur,ts[1][1],n=60,hold=20)
        if i>0: cur=drag(a,cur,T,n=60,hold=30)
        e,_=a.wrist(); im=render([a]).convert('RGB')
        row.append(im.crop((int(e[0])-110,int(e[1])-110,int(e[0])+110,int(e[1])+110)).resize((300,300),Image.LANCZOS))
    base=render([Arm()]).convert('RGB'); 
    rows.append((hf,row))
IMG['fore']=orig
Z=Image.new('RGB',(5*300+170,3*300+40)); d=ImageDraw.Draw(Z)
for i,n in enumerate([t[0] for t in targets(Arm())]): d.text((170+i*300+6,8),n,fill=(255,255,255),font=F(20))
for j,(hf,row) in enumerate(rows):
    d.text((6,40+j*300+130),'そのまま' if hf is None else f'肘の奥を隠す\n(支点から{-hf:.0f}px先)',fill=(255,255,0),font=F(18))
    for i,im in enumerate(row): Z.paste(im,(170+i*300,40+j*300))
Z.save('/root/work/mokou/elbow_mask.png')
# 基準姿勢が変わらないか
a=Arm(); r0=np.asarray(render([a]).convert('RGB')).astype(int); IMG['fore']=rig.elbow_mask_img(a,0); r1=np.asarray(render([a]).convert('RGB')).astype(int)
print('基準姿勢の差 最大',np.abs(r0-r1).max(),'変わった画素',(np.abs(r0-r1).max(-1)>8).sum())
IMG['fore']=orig
