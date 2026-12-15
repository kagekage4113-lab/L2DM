import sys; sys.path.insert(0,'/root/work/mokou')
from rig import *
from PIL import ImageDraw, ImageFont
font=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',22)
C=Image.open('/root/work/mokou/C1.jpeg').convert('RGBA')
a=Arm(); r=render([a])
box=(440,560,900,1300)
o=Image.new('RGB',((box[2]-box[0])*3,box[3]-box[1]+30),(0,0,0))
d=ImageDraw.Draw(o)
diff=Image.fromarray((np.abs(np.asarray(r.convert('RGB')).astype(int)-np.asarray(C.convert('RGB')).astype(int))*3).clip(0,255).astype('uint8'))
for i,(im,t) in enumerate([(C,'C1(元の絵)'),(r,'A01から組み直し'),(diff,'差(3倍)')]):
    o.paste(im.convert('RGB').crop(box),(i*(box[2]-box[0]),30)); d.text((i*(box[2]-box[0])+6,3),t,fill=(255,255,255),font=font)
for p in [a.S,a.E,a.W]:
    x,y=p[0]-box[0]+(box[2]-box[0]),p[1]-box[1]+30; d.ellipse([x-6,y-6,x+6,y+6],outline=(255,0,255),width=3)
o.save('/root/work/mokou/base_cmp.png')
