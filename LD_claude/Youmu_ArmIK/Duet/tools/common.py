import numpy as np, math
from PIL import Image, ImageDraw, ImageFont
from rr import render, origin
from rd import run
F=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
def aligned(side,pose,hw_target=40,size=(300,330),legacy=False):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]; ox,oy=origin(side)
    hw=run(side,[(0,0,0,0,0,0)],'hw')['hw']
    r=render(side,[pose],'al',legacy=legacy)[0]['img']
    im=Image.fromarray(r,'RGBA'); s=hw_target/hw
    ex,ey=j[2]-ox,j[3]-oy; sx,sy=j[0]-ox,j[1]-oy
    ang=math.degrees(math.atan2(sx-ex,-(sy-ey)))  # 上腕を真上へ
    im=im.rotate(-ang,center=(ex,ey),resample=Image.BICUBIC)   # PIL は反時計回りが正
    im=im.resize((int(im.width*s),int(im.height*s)),Image.LANCZOS)
    cx,cy=ex*s,ey*s; W,H=size
    return im.crop((int(cx-W*.42),int(cy-H*.55),int(cx-W*.42)+W,int(cy-H*.55)+H))
def sheet(out,angles,settings,labels):
    W,H=300,330; arms=[('L','妖夢'),('M','妹紅')]
    C=Image.new('RGB',(110+W*len(angles)*2,40+H*len(settings)),'white'); d=ImageDraw.Draw(C)
    for ai,(side,name) in enumerate(arms):
        for i,a in enumerate(angles): d.text((110+(ai*len(angles)+i)*W+10,8),f'{name} {a}度',fill='black',font=F)
    for jj,(s,lab) in enumerate(zip(settings,labels)):
        d.text((5,40+jj*H+H//2),lab,fill='black',font=F)
        for ai,(side,name) in enumerate(arms):
            for i,a in enumerate(angles):
                t=aligned(side,(0,a)+s); bg=Image.new('RGBA',t.size,(226,232,238,255)); bg.alpha_composite(t)
                C.paste(bg.convert('RGB'),(110+(ai*len(angles)+i)*W,40+jj*H))
    C.save(out)
if __name__=='__main__':
    sheet('/root/work/youmu/common_before.png',[0,90,125],[(0,.35,0,.8),(1,0,0,.8),(1,.35,0,.8),(1,1,0,.8)],['補正なし','張り0','張り.35','張り1'])
