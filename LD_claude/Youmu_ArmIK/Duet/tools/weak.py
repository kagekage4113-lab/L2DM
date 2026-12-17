import numpy as np
from rd import run
sets={'標準 引き込み0':(1,.35,0,.8,1,.5,0),'標準 引き込み0.5':(1,.35,0,.8,1,.5,.5),'標準 引き込み1':(1,.35,0,.8,1,.5,1),'張り1ひねり1 全部1':(1,1,1,1,1,1,1),'張り0ひねり-1 飾り0':(1,0,-1,.8,1,0,0),'強さ.5':(.5,1,-1,.8,1,.5,.5)}
for side in 'LRM':
    for name,s in sets.items():
        poses=[(u,fl)+s for u in range(-40,101,20) for fl in range(-10,136,5)]
        D=run(side,poses,'wk'); us=np.array([p[3] for p in D['P']])
        bad=[(poses[i][0],poses[i][1],round(float(us[i]),2)) for i in np.nonzero(us<1)[0]]
        print(side,name,'弱めた',len(bad),'最小',round(float(us.min()),3),bad[:6])
