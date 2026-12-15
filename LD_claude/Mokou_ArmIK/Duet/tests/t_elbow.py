import sys; sys.path.insert(0,'/root/work/mokou')
from rig import *
from PIL import ImageDraw, ImageFont
font=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
C=Image.open('/root/work/mokou/C1.jpeg').convert('RGBA')
tiles=[(C,'C1')]
for o in [('hand','fore','upper'),('upper','fore','hand')]:
    tiles.append((render([Arm(order=o)]),'奥→手前: '+'・'.join({'hand':'手','fore':'前腕','upper':'上腕'}[x] for x in o)))
box=(570,820,780,1010); sc=2
w,h=(box[2]-box[0])*sc,(box[3]-box[1])*sc
o=Image.new('RGB',(w*3,h+28)); d=ImageDraw.Draw(o)
for i,(im,t) in enumerate(tiles):
    o.paste(im.convert('RGB').crop(box).resize((w,h),Image.LANCZOS),(i*w,28)); d.text((i*w+4,3),t,fill=(255,255,255),font=font)
box=(690,600,800,760)
w2,h2=(box[2]-box[0])*3,(box[3]-box[1])*3
o2=Image.new('RGB',(w2*2,h2+28)); d2=ImageDraw.Draw(o2)
for i,(im,t) in enumerate(tiles[:2]):
    o2.paste(im.convert('RGB').crop(box).resize((w2,h2),Image.LANCZOS),(i*w2,28)); d2.text((i*w2+4,3),t,fill=(255,255,255),font=font)
o.save('elbow.png'); o2.save('shoulder.png')
