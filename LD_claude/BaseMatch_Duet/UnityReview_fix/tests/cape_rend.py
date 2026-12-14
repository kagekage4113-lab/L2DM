import sys,runpy,json,numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.argv=['x','Alice','sway_cape','/root/work/tiechk/cape_py2','/root/work/repo']
g=runpy.run_path('/root/work/repo/ld/tools/unity_check/meshcloth_dump_ref.py')
cl=g['cl']; C3=g['C3']
rgba=np.array(Image.open('/root/work/repo/chars/Alice/out/unity/Parts/sway_cape.png').convert('RGBA'))
font=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',22)
tiles=[]
for v,lab in [('old','直す前'),('new','直した後')]:
    for t,tl in [('0','単体で起動'),('4.9','別のシーンから入る')]:
        for f in ['10','80']:
            P=np.array(json.load(open(f'shots/{v}_t{t}_f{f}.json')))
            im,_=C3.render(cl,rgba,pts=P,margin=180)
            bg=Image.new('RGBA',im.size,(60,60,60,255)); bg.alpha_composite(im); im=bg.convert('RGB')
            d=ImageDraw.Draw(im); d.text((8,6),f'{lab} {tl} {f}フレーム目',fill=(255,255,255),font=font)
            tiles.append(im)
w,h=tiles[0].size
o=Image.new('RGB',(w*4,h*2),'white')
for i,im in enumerate(tiles): o.paste(im,((i%4)*w,(i//4)*h))
o.save('/root/work/tiechk/alice_cape_start.png'); print(o.size)
