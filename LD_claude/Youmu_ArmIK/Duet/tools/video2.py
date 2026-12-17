# 曲げ伸ばしの動画: 0→135→0 度。上 妖夢(左)、下 妹紅。左から 前回(引き込み0) / 今回の標準(0.5) / 引き込み1
import numpy as np, subprocess, os, sys
from PIL import Image, ImageDraw
import vlib as V
from common import F
W,H=V.W,V.H; angs=V.angs
cols=[('L','妖夢 前回',0),('L','妖夢 今回の標準',.5),('L','妖夢 引き込み1',1),('M','妹紅 前回',0),('M','妹紅 今回の標準',.5),('M','妹紅 引き込み1',1)]
FR=[V.frames(s,(1,.35,0,.8,1,.5,pl)) for s,_,pl in cols]
d='/tmp/vidf2'; os.makedirs(d,exist_ok=True)
for i,a in enumerate(angs):
    C=Image.new('RGB',(W*3,2*(H+36)),'white'); dr=ImageDraw.Draw(C)
    for k,(_,lab,_) in enumerate(cols):
        x=(k%3)*W; y=(k//3)*(H+36); dr.text((x+8,y+6),lab,fill='black',font=F); C.paste(FR[k][i],(x,y+36))
    dr.text((W*3-110,6),f'{a:5.1f}度',fill='black',font=F); C.save(f'{d}/f{i:03d}.png')
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','24','-i',f'{d}/f%03d.png','-c:v','libx264','-pix_fmt','yuv420p','/root/work/youmu/bend_pull.mp4'],check=True)
print('ok')
