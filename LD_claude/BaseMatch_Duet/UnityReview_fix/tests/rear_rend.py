import sys, json, numpy as np
sys.path.insert(0,'/root/work/repo/ld')
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from autorig import build as B
from autorig.cloth_check import analyze, build, D
from autorig import meshcloth as C3
font=ImageFont.truetype('/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',20)
old=json.load(open('old.json')); new=json.load(open('new.json'))
rows=[]
for char in ['Koishi','Suika']:
    out=Path('/root/work/repo/chars')/char/'out'; layout=out/'unity/Layout'
    rig=json.loads((layout/'ld_rig.json').read_text(encoding='utf8'))
    index={it['name']:it for it in json.loads((layout/'rough_layout.json').read_text(encoding='utf8'))['items']}
    pivots={p['name']:(p.get('pivot') or p.get('anchor')) for p in rig.get('sway',[])}
    bi,fi=index['skirt_back'],index['sway_skirt']; off=(fi['x']-bi['x'],fi['y']-bi['y'])
    ba=B.load_alpha(out/'unity/Parts/skirt_back.png'); pv=pivots['sway_skirt']
    fixed,cx,_,_=analyze(ba,D.FLARED,(pv[0]-fi['x']+off[0],pv[1]-fi['y']+off[1]),0.1)
    back=build(ba,cx,fixed,threshold=0.1)
    rgba=np.array(Image.open(out/'unity/Parts/skirt_back.png').convert('RGBA'))
    tiles=[]
    for lab,P in [('描いた形',back.rest),('直す前 5秒後',np.array(old[char]['snap']['300'])),('直した後 5秒後',np.array(new[char]['snap']['300']))]:
        im,m=C3.render(back,rgba,pts=P,margin=40,mesh=True)
        bg=Image.new('RGBA',im.size,(50,50,50,255)); bg.alpha_composite(im); im=bg.convert('RGB')
        d=ImageDraw.Draw(im)
        dev=np.abs(P-back.rest).max()*back.sm.ppu
        d.text((6,4),f'{char} 後ろの布 {lab}',fill=(255,255,255),font=font); d.text((6,28),f'描いた形からのずれ 最大 {dev:.1f}px',fill=(255,230,120),font=font)
        tiles.append(im)
    w,h=tiles[0].size; r=Image.new('RGB',(w*3,h)); [r.paste(t,(i*w,0)) for i,t in enumerate(tiles)]; rows.append(r)
W=max(r.width for r in rows); o=Image.new('RGB',(W,sum(r.height for r in rows)),'white'); y=0
for r in rows: o.paste(r,(0,y)); y+=r.height
o.save('rear_cmp.png'); print(o.size)
