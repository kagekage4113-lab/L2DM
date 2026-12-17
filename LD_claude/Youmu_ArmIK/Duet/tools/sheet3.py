# 前後比較: 同じ姿勢で 0/45/90/120/135 度。行 = 補正なし / Codex版の補正 / 今回の補正(標準値)
import sys; sys.path.insert(0,'/root/work/youmu/cs')
from PIL import Image, ImageDraw
from common import aligned, F
ANG=[0,45,90,120,135]; W,H=260,300
rows=[('補正なし',(0,.35,0,.8),False),('Codex版',(1,.35,0,.8),True),('今回(標準)',(1,.35,0,.8,1,.5),False)]
arms=[('L','妖夢 左'),('R','妖夢 右'),('M','妹紅 長袖')]
C=Image.new('RGB',(120+W*len(ANG),40+(H+34)*len(rows)*len(arms)),'white'); d=ImageDraw.Draw(C)
for i,a in enumerate(ANG): d.text((120+i*W+10,8),f'{a}度',fill='black',font=F)
y=40
for side,name in arms:
    d.text((5,y+4),name,fill='black',font=F); y+=30
    for lab,s,leg in rows:
        d.text((5,y+H//2),lab,fill='black',font=F)
        for i,a in enumerate(ANG):
            t=aligned(side,(0,a)+s,size=(W,H),legacy=leg); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
            C.paste(bg.convert('RGB'),(120+i*W,y))
        y+=H
    y+=4
C.save('/root/work/youmu/before_after.png'); print(C.size)
