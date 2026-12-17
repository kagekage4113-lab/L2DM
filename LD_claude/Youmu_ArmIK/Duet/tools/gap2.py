# V字のすき間: 肘のまわり(半径 3r)で、凸包の中にあって腕で埋まっていない面積(px)。引き込み 0・0.5・1
import numpy as np, json
from skimage.morphology import convex_hull_image
from rr import render, origin
from rd import run
out={}
for side in 'LRM':
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]; ox,oy=origin(side); ex,ey=j[2]-ox,j[3]-oy
    hw=run(side,[(0,0,0,0,0,0)],'g0')['hw']; R=3*hw; res={}
    for pl in (0,.5,1):
        Rr=render(side,[(0,a,1,.35,0,.8,1,.5,pl) for a in (90,120,135)],'gap2')
        for a,r in zip((90,120,135),Rr):
            yy,xx=np.mgrid[:r['img'].shape[0],:r['img'].shape[1]]; disk=(xx-ex)**2+(yy-ey)**2<=R*R
            m=(r['img'][:,:,3]>=128)&disk; res[f'{a},{pl}']=int((convex_hull_image(m)&~m).sum())
    out[side]=res; print(side,res)
json.dump(out,open('/root/work/youmu/gap_pull.json','w'),ensure_ascii=False,indent=1)
