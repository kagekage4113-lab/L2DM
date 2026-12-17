# 曲げ伸ばしの動画: 0→135→0 度。左から 妖夢 補正なし / 今回、妹紅 補正なし / 今回
import numpy as np, math, subprocess, os
from PIL import Image, ImageDraw
from rr import render, origin
from rd import run
from common import F
W,H=300,330
angs=list(np.linspace(0,135,46))+list(np.linspace(135,0,46))[1:]
def frames(side,s):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]; ox,oy=origin(side)
    hw=run(side,[(0,0,0,0,0,0)],'hwv')['hw']; sc=40/hw
    ex,ey=j[2]-ox,j[3]-oy; sx,sy=j[0]-ox,j[1]-oy; ang=math.degrees(math.atan2(sx-ex,-(sy-ey)))
    R=render(side,[(0,float(a))+s for a in angs],'vid'); out=[]
    for r in R:
        im=Image.fromarray(r['img'],'RGBA').rotate(-ang,center=(ex,ey),resample=Image.BICUBIC)
        im=im.resize((int(im.width*sc),int(im.height*sc)),Image.LANCZOS); cx,cy=ex*sc,ey*sc
        t=im.crop((int(cx-W*.42),int(cy-H*.55),int(cx-W*.42)+W,int(cy-H*.55)+H)); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t); out.append(bg.convert('RGB'))
    return out
cols=[('L',(0,.35,0,.8,1,.5),'妖夢 補正なし'),('L',(1,.35,0,.8,1,.5),'妖夢 今回'),('M',(0,.35,0,.8,1,.5),'妹紅 補正なし'),('M',(1,.35,0,.8,1,.5),'妹紅 今回')]
F2=[frames(s,p) for s,p,_ in cols]
d='/tmp/vidf'; os.makedirs(d,exist_ok=True)
for i,a in enumerate(angs):
    C=Image.new('RGB',(W*4,H+40),'white'); dr=ImageDraw.Draw(C)
    for k,(_,_,lab) in enumerate(cols): dr.text((k*W+8,8),lab,fill='black',font=F); C.paste(F2[k][i],(k*W,40))
    dr.text((W*4-120,8),f'{a:5.1f}度',fill='black',font=F); C.save(f'{d}/f{i:03d}.png')
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','24','-i',f'{d}/f%03d.png','-c:v','libx264','-pix_fmt','yuv420p','/root/work/youmu/bend.mp4'],check=True)
print('ok',len(angs))
