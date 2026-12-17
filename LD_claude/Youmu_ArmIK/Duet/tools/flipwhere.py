import numpy as np, os, sys
os.environ['NOGUARD']='1'
from rd import run
def where(side,pose):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    S=np.array(j[0:2]);E=np.array(j[2:4])
    D=run(side,[pose],'fw'); x,y=D['x'],D['y']; T=D['T']; r=float(D['hw'])
    px,py=D['P'][0][0],D['P'][0][1]
    def ar(X,Y): a,b,c=T[:,0],T[:,1],T[:,2]; return (X[b]-X[a])*(Y[c]-Y[a])-(X[c]-X[a])*(Y[b]-Y[a])
    o=ar(x,y); m=o!=0; ratio=np.where(m,ar(px,py)/np.where(m,o,1),9)
    u=(S-E)/np.linalg.norm(S-E); n=np.array([-u[1],u[0]])
    cx=x[T].mean(1)-E[0]; cy=y[T].mean(1)-E[1]; tu=(cx*u[0]+cy*u[1])/r; di=(cx*n[0]+cy*n[1])/r
    idx=np.argsort(ratio)[:6]
    return [(round(float(ratio[i]),3),round(float(tu[i]),2),round(float(di[i]),2)) for i in idx], int((ratio<.005).sum())
for side in 'LM':
    for pl in (0,1):
        print(side,'135 pull',pl,where(side,(0,135,1,.35,0,.8,1,.5,pl)))
