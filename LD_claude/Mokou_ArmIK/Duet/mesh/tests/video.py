import sys,subprocess,os; sys.path.insert(0,'/root/work/mokou/mesh')
from cross import *
m=MeshArm(); os.makedirs('vframes',exist_ok=True)
kL=LimitedIK(m.S,m.E,m.Wr); kR=LimitedIK(m.S,m.E,m.Wr)
TL=np.array([930,880.]); TR=np.array([940,935.])
def lerp(a,b,n): return [a+(b-a)*t for t in np.linspace(0,1,n)]
# 左右とも手首をつかんで腕組みへ、少し止めて、ほどいて戻す(右は少し遅れて動く)
seqL=lerp(m.Wr,np.array([800,1060.]),18)+lerp(np.array([800,1060.]),TL,18)+[TL]*24+lerp(TL,np.array([800,1060.]),15)+lerp(np.array([800,1060.]),m.Wr,15)+[m.Wr]*10
seqR=[m.Wr]*6+lerp(m.Wr,np.array([800,1070.]),15)+lerp(np.array([800,1070.]),TR,15)+[TR]*24+lerp(TR,np.array([800,1070.]),15)+lerp(np.array([800,1070.]),m.Wr,15)+[m.Wr]*10
n=min(len(seqL),len(seqR))
for f in range(n):
    for _ in range(4):           # 60Hz で4回解いて 15fps の1コマ
        kL.solve(seqL[f]); kR.solve(seqR[f])
    im,_,_=render_pair(m,kL,kR,crop=(380,560,1350,1320),marks=False)
    d=ImageDraw.Draw(im); d.rectangle((0,0,im.width,30),fill=(0,0,0))
    d.text((8,4),f"Python での再現(Unity ではない)  左の肘 {kL.interior():.0f}°  右の肘 {kR.interior():.0f}°",font=F,fill=(255,255,255))
    im.save(f'vframes/{f:04d}.png')
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','15','-i','vframes/%04d.png','-pix_fmt','yuv420p','-vf','scale=776:608','cross_mesh.mp4'])
print('frames',n)
