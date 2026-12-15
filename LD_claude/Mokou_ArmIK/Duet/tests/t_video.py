import sys, math, subprocess, os; sys.path.insert(0,'/root/work/mokou')
from seq import *
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',22)
CX=864.0
L=Arm(); R=Arm(pre=mirror(CX)); L.reset(); R.reset()
mir=lambda p: np.array([2*CX-p[0],p[1]])
S=L.S; Lt=L.L1+L.L2
def path(pts,ns):
    out=[]
    for (p,q),n in zip(zip(pts,pts[1:]),ns):
        for i in range(1,n+1): k=i/n; k=k*k*(3-2*k); out.append(np.array(p)+(np.array(q)-np.array(p))*k)
    return out
base=L.W.copy()
openT=S+np.array([-Lt*1.05,20.]); upT=S+np.array([-0.6,-0.8])*Lt*1.1; wave=S+np.array([-260.,-170.])
lp=path([base,openT,openT,upT,wave],[50,15,40,40])
for c in range(3): lp+=path([wave,wave+np.array([90,0]),wave],[18,18])
lp+=path([wave,wave],[20])
# 右の腕(画面右)は別に動かす: 胸元へ寄せて戻す(左右独立)
rp=path([base,base,np.array([840.,800.]),np.array([840.,800.]),base],[60,60,40,len(lp)-160-1 if len(lp)>161 else 1])
rp=rp[:len(lp)]+[base]*max(0,len(lp)-len(rp))
os.makedirs('frames',exist_ok=True)
for f,(tl,tr) in enumerate(zip(lp,rp)):
    L.solve(tl); R.solve(tr)
    im=render([L,R]).convert('RGB').crop((80,80,1650,1400)).resize((785,660),Image.LANCZOS)
    d=ImageDraw.Draw(im); d.text((8,6),'Python での再現(Unity ではない)',fill=(0,0,0),font=F)
    for t in [tl,mir(tr)]:
        x,y=(t[0]-80)/2,(t[1]-80)/2; d.line([x-8,y,x+8,y],fill=(0,0,255),width=2); d.line([x,y-8,x,y+8],fill=(0,0,255),width=2)
    im.save(f'frames/{f:04d}.png')
print(len(lp))
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','30','-i','frames/%04d.png','-pix_fmt','yuv420p','-vf','scale=784:660','arm_ik.mp4'])
