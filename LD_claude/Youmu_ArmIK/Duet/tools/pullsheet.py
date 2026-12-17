import sys; sys.path.insert(0,'/root/work/youmu/cs')
from PIL import Image, ImageDraw
from common import aligned, F
ANG=[90,120,135]; W,H=300,320
rows=[('補正なし',(0,.35,0,.8,1,.5,0)),('前回(引き込み0)',(1,.35,0,.8,1,.5,0)),('今回の標準(0.5)',(1,.35,0,.8,1,.5,.5)),('引き込み1',(1,.35,0,.8,1,.5,1))]
arms=[('L','妖夢 左'),('R','妖夢 右'),('M','妹紅 長袖')]
out=sys.argv[1]
C=Image.new("RGB",(150+W*len(ANG)*len(arms),40+H*len(rows)),'white'); d=ImageDraw.Draw(C)
for j,(side,name) in enumerate(arms):
    for i,a in enumerate(ANG): d.text((150+(j*len(ANG)+i)*W+10,8),f'{name} {a}度',fill='black',font=F)
for r,(lab,s) in enumerate(rows):
    d.text((3,40+r*H+H//2),lab,fill='black',font=F)
    for j,(side,name) in enumerate(arms):
        for i,a in enumerate(ANG):
            t=aligned(side,(0,a)+s,size=(W,H)); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
            C.paste(bg.convert('RGB'),(150+(j*len(ANG)+i)*W,40+r*H))
C.save(out); print(C.size)
