import numpy as np, json
from scipy import ndimage as ndi
from rd import run, area
from rr import render
res={}
for side in 'LR':
    poses=[(0,fl,c,.35,0,.8) for fl in range(120,136) for c in (0,1)]+[(0,fl,1,t,tw,.8) for fl in (124,130,135) for t in (0,1) for tw in (-1,1)]
    M=run(side,[(0,0,0,0,0,0)],'m'); T=M['T']; we=M['we']
    side_of=(we[T].mean(1)>.5)   # True: 前腕の側
    R=render(side,poses,'ov')
    rows=[]
    for p,r in zip(poses,R):
        cnt,first,last=r['cnt'],r['first'],r['last']
        m2=cnt>=2; fi=first[m2]; la=last[m2]
        share=np.array([len(set(T[a])&set(T[b]))>0 for a,b in zip(fi,la)]) if fi.size else np.zeros(0,bool)
        nonadj=~share
        sa=side_of[fi[nonadj]]; sb=side_of[la[nonadj]]
        uu=int(((~sa)&(~sb)).sum()); ff=int((sa&sb).sum()); uf=int((sa!=sb).sum())
        fore_on_top=int(((~sa)&sb).sum()); upper_on_top=int((sa&(~sb)).sum())
        mask=cnt>0; filled=ndi.binary_fill_holes(mask); holes=filled&~mask
        lab,nh=ndi.label(holes); sizes=ndi.sum(holes,lab,range(1,nh+1)) if nh else []
        big=[int(s) for s in sizes if s>=2]
        # 半透明の縁まで含めた見た目の穴(描いたαが 0.5 未満)
        vis=r['img'][:,:,3]>=128; vh=ndi.binary_fill_holes(vis)&~vis; lab2,nv=ndi.label(vh); s2=ndi.sum(vh,lab2,range(1,nv+1)) if nv else []
        rows.append(dict(flex=p[1],c=p[2],t=p[3],tw=p[4],overlap_px=int(m2.sum()),nonadj_px=int(nonadj.sum()),upper_upper=uu,fore_fore=ff,upper_fore=uf,fore_on_top=fore_on_top,upper_on_top=upper_on_top,holes=big,vis_holes=[int(s) for s in s2 if s>=2]))
    res[side]=rows
    for x in rows: print(side,x)
json.dump(res,open('/root/work/youmu/overlap.json','w'))
