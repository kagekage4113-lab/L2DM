import numpy as np, sys
from width import inner_width
from rd import run
for side in 'LM':
    for a in (90,120,135):
        for pl in (0,.5,1):
            w,r=inner_width(side,[(0,a,1,.35,0,.8,1,.5,pl)],tag='pc')
            D=run(side,[(0,a,1,.35,0,.8,1,.5,pl)],'pc2')
            print(side,a,'引き込み',pl,'used',round(float(D['P'][0][3]),2),'縁px',np.round(w[0],0))
