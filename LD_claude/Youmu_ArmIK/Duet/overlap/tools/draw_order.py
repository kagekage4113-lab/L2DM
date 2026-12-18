import sys; sys.path.insert(0,'/root/work/youmu/ovl'); from ovl import *
import numpy as np
RR=Side('R',Y+'/Arms/R','original').REST
P=[(-40,133,.63,0,RR,1),(-40,124,1,-35,114,1),(-10,120,1,0,RR,1),(0,-9.57,1,0,RR,1),(-20,90,1,-20,60,1),(30,135,1,30,135,1)]
off=dict(LW=0,CUT=0,SO=0,SR=0,SH=0)
a=run(P,('rest','rest'),off); b=run(P,('rest','rest'),dict(ORIG='1',**off))
for i in range(len(P)):
    for j in range(2):
        A=np.asarray(a[i][j]).astype(int); B=np.asarray(b[i][j]).astype(int)
        print(P[i][:3],'RL'[j],'diff px',(np.abs(A-B).max(2)>2).sum())
