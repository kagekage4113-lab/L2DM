import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from rd import run, area
side=sys.argv[1]; os.environ['HINGE']=sys.argv[2]; s=tuple(float(v) for v in sys.argv[3].split(','))
poses=[(u,f)+s for u in (-40,0,40,80) for f in (0,60,90,135)]
D=run(side,poses,'f2'); T=D['T']; o=area(D['x'],D['y'],T); hw=D['hw']
j=[float(v) for v in open(f'/root/work/youmu/cs/joints_{side}.txt').read().split()]
S=np.array(j[0:2]);E=np.array(j[2:4]);W=np.array(j[4:6]); U=(S-E)/np.linalg.norm(S-E); Fd=(W-E)/np.linalg.norm(W-E)
cx=D['x'][T].mean(1)-E[0]; cy=D['y'][T].mean(1)-E[1]
for k,p in enumerate(poses):
    px,py=D['P'][k][0],D['P'][k][1]; r=area(px,py,T)/np.where(o!=0,o,1); fl=np.nonzero(r<=0)[0]
    a=(cx*U[0]+cy*U[1])/hw; b=(cx*Fd[0]+cy*Fd[1])/hw
    print(p[:2],len(fl), 'along-upper(hp):',np.round(np.percentile(a[fl],[0,50,100]),1) if len(fl) else '', 'along-fore:',np.round(np.percentile(b[fl],[0,50,100]),1) if len(fl) else '')
