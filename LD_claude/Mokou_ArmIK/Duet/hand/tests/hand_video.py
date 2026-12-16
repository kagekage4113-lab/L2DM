# 手を分けた腕で、腕を組んでほどく動画(Python での再現)。手が「腕に添える手」に替わり、手首が返る所を見る
import sys,subprocess,os; sys.path.insert(0,'/root/work/mokou/mesh')
from hands import *
from PIL import ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
m=MeshArm(order=('fore','upper'),wrist_bend=False); hs=HandSet(); os.makedirs('hvframes',exist_ok=True)
L=Rigged(m,hs); R=Rigged(m,hs)
for a in (L,R): a.rule.prev=a.rule.name
TL=np.array([930,880.]); TR=np.array([940,935.])
def lerp(a,b,n): return [a+(b-a)*t for t in np.linspace(0,1,n)]
seqL=lerp(m.Wr,np.array([800,1060.]),18)+lerp(np.array([800,1060.]),TL,18)+[TL]*24+lerp(TL,np.array([800,1060.]),15)+lerp(np.array([800,1060.]),m.Wr,15)+[m.Wr]*10
seqR=[m.Wr]*6+lerp(m.Wr,np.array([800,1070.]),15)+lerp(np.array([800,1070.]),TR,15)+[TR]*24+lerp(TR,np.array([800,1070.]),15)+lerp(np.array([800,1070.]),m.Wr,15)+[m.Wr]*10
n=min(len(seqL),len(seqR)); log=[]
for f in range(n):
    solve_pair(L,R,seqL[f],seqR[f],4)    # 60Hz で4回解いて 15fps の1コマ
    cv=body_canvas(); R.draw(cv,True); L.draw(cv,False); im=to_img(cv,(380,560,1350,1320))
    d=ImageDraw.Draw(im); d.rectangle((0,0,im.width,30),fill=(0,0,0))
    d.text((8,4),f"Python での再現(Unity ではない)  左の手 {L.rule.name} {math.degrees(L.rule.th):+.0f}°  右の手 {R.rule.name} {math.degrees(R.rule.th):+.0f}°",font=F,fill=(255,255,255))
    im.save(f'hvframes/{f:04d}.png'); log.append((L.rule.name,round(math.degrees(L.k.tu),2),round(math.degrees(L.k.tf),2)))
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','15','-i','hvframes/%04d.png','-pix_fmt','yuv420p','-vf','scale=776:608','cross_hands.mp4'])
print('frames',n,'最後',log[-1])
