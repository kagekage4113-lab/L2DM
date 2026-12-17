# 新しい LDElbowProfile が、(1) 補正 0 で元の Deform と同じ (2) 外側の形1・飾り1 では Codex 版と同じ形 (3) 外側の形0・影0 で元と同じ、を確かめる
import numpy as np, sys; sys.path.insert(0,'/root/work/youmu/cs'); from rd import run, area
res={}
for side in 'LRM':
    P=[]
    for fl in [0,45,90,120,135]:
        for c,t,tw in [(1,.35,0),(1,1,1),(.5,0,-1)]: P.append([20,fl,c,t,tw,.8])
    new=run(side,P,'eqn'); old=run(side,P,'eqo',legacy=True)
    dpos=max(float(np.abs(a[0]-b[0]).max()+np.abs(a[1]-b[1]).max()) for a,b in zip(new['P'],old['P']))
    # 補正 0 と、外側の形 0・影 0 は元の形
    Z=[[20,fl,0,.35,0,.8,1,.35] for fl in [0,45,90,120,135]]+[[20,fl,1,1,1,0,0,.35] for fl in [0,45,90,120,135]]+[[20,fl,0,.35,0,.8] for fl in [0,45,90,120,135]]
    z=run(side,Z,'eqz'); base=run(side,[[20,fl,0,0,0,0] for fl in [0,45,90,120,135]],'eqb',legacy=True)
    d0=max(float(np.abs(z['P'][i][0]-base['P'][i%5][0]).max()+np.abs(z['P'][i][1]-base['P'][i%5][1]).max()) for i in range(15))
    white=all((z['P'][i][2]==255).all() for i in range(15))
    flips=0
    A0=area(new['x'],new['y'],new['T'])
    for p in new['P']: flips+=int((area(p[0],p[1],new['T'])*np.sign(A0)<=0).sum())
    res[side]=dict(codex_same_shape_maxdiff=dpos,off_maxdiff=d0,off_white=white,flips=flips,detail_mean=float(new['det'].mean()),detail_gt05=int((new['det']>.5).sum()),n=int(new['n']))
print(res)
