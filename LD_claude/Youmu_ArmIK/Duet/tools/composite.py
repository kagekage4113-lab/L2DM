# 体の絵に両腕を重ねる(手は省く)。R は L と同じ向きの座標で計算し、体の中心で左右反転して置く
import sys, os, json; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image, ImageDraw
from rr import render, origin
from common import F
Y='/root/work/youmu/wt/unity_test/Assets/LD/Youmu04'
lay=json.load(open(Y+'/Layout/rough_layout.json')); CX=864
def base(maxorder):
    C=Image.new('RGBA',(lay['canvasW'],lay['canvasH']),(0,0,0,0))
    for it in sorted(lay['items'],key=lambda i:i['order']):
        if not it['active'] or it['order']>maxorder: continue
        im=Image.open(f"{Y}/Parts/{it['png']}.png").convert('RGBA')
        if it['flip']: im=im.transpose(Image.FLIP_LEFT_RIGHT)
        C.alpha_composite(im,(it['x'],it['y']))
    return C
def over(minorder):
    C=Image.new('RGBA',(lay['canvasW'],lay['canvasH']),(0,0,0,0))
    for it in sorted(lay['items'],key=lambda i:i['order']):
        if not it['active'] or it['order']<=minorder: continue
        im=Image.open(f"{Y}/Parts/{it['png']}.png").convert('RGBA'); C.alpha_composite(im,(it['x'],it['y']))
    return C
B=base(124); O=over(128)
def scene(pL,pR,hg):
    os.environ.pop('HINGE',None); os.environ.pop('SEAM',None); os.environ.pop('SEAMLINE',None)
    if '|' in hg:
        q=hg.split('|'); hg=q[0]; os.environ['SEAM']=q[1]
        if len(q)>2: os.environ['SEAMLINE']=q[2]
    if hg!='old': os.environ['HINGE']=hg
    C=B.copy()
    for side,p in (('L',pL),('R',pR)):
        im=Image.fromarray(render(side,[p],'cp')[0]['img'],'RGBA'); ox,oy=origin(side)
        if side=='R': im=im.transpose(Image.FLIP_LEFT_RIGHT); ox=2*CX-(ox+im.size[0])
        L=Image.new('RGBA',C.size,(0,0,0,0)); L.alpha_composite(im,(int(round(ox)),int(round(oy)))); C.alpha_composite(L)
    C.alpha_composite(O); return C
if __name__=='__main__':
    out=sys.argv[1]; s=tuple(float(v) for v in sys.argv[2].split(','))
    rows=[tuple(r.split('=')) for r in sys.argv[3].split(';')]
    poses=[tuple(float(v) for v in q.split(',')) for q in sys.argv[4].split(';')]   # uL,fL,uR,fR
    box=tuple(int(v) for v in os.environ.get('BOX','470,560,1260,1250').split(',')); sc=float(os.environ.get('SC','.5'))
    W=int((box[2]-box[0])*sc); H=int((box[3]-box[1])*sc)
    G=Image.new('RGB',(130+W*len(poses),40+H*len(rows)),'white'); d=ImageDraw.Draw(G)
    for k,p in enumerate(poses): d.text((130+k*W+5,8),f'肩{p[0]:g} 肘{p[1]:g}',fill='black',font=F)
    for r,(lab,hg) in enumerate(rows):
        d.text((3,40+r*H+H//2),lab,fill='black',font=F)
        for k,p in enumerate(poses):
            C=scene((p[0],p[1])+s,(p[2],p[3])+s,hg).crop(box).resize((W,H),Image.LANCZOS)
            bg=Image.new('RGBA',C.size,(226,232,238,255)); bg.alpha_composite(C); G.paste(bg.convert('RGB'),(130+k*W,40+r*H))
    G.save(out); print(G.size)
