# 0/45/90/120/135 度: 肩・手首のずれ、最小面積、裏返り、不透明な画素数(輪郭の大きさ)。補正なし / 今回(標準)
import numpy as np, json
from rd import run, area
from rr import render
out={}
for side in 'LRM':
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    P=[]
    for a in (0,45,90,120,135): P+= [(0,a,0,.35,0,.8,1,.5),(0,a,1,.35,0,.8,1,.5)]
    D=run(side,P,'met'); x,y,T=D['x'],D['y'],D['T']; A0=area(x,y,T)
    L1=np.hypot(j[2]-j[0],j[3]-j[1]); L2=np.hypot(j[4]-j[2],j[5]-j[3])
    nearS=np.hypot(x-j[0],y-j[1])<.15*L1; nearW=np.hypot(x-j[4],y-j[5])<.15*L2
    R=render(side,P,'met')
    rows=[]
    for k,a in enumerate((0,45,90,120,135)):
        p0,p1=D['P'][2*k],D['P'][2*k+1]
        sd=float(np.hypot(p1[0]-p0[0],p1[1]-p0[1])[nearS].max()); wd=float(np.hypot(p1[0]-p0[0],p1[1]-p0[1])[nearW].max())
        r0=area(p0[0],p0[1],T)/A0; r1=area(p1[0],p1[1],T)/A0
        o0=int((R[2*k]['img'][:,:,3]>=128).sum()); o1=int((R[2*k+1]['img'][:,:,3]>=128).sum())
        rows.append(dict(angle=a,shoulder_px=round(sd,4),wrist_px=round(wd,4),minA_off=round(float(r0.min()),4),minA_on=round(float(r1.min()),4),flips_off=int((r0<=0).sum()),flips_on=int((r1<=0).sum()),opaque_off=o0,opaque_on=o1))
        print(side,rows[-1])
    out[side]=rows
json.dump(out,open('/root/work/youmu/metrics.json','w'),ensure_ascii=False,indent=1)
