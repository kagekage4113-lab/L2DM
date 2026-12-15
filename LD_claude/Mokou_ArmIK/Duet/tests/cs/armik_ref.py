# Python の rig.Arm と同じ手首の目標の列を作り、Python の答えも書く
import sys, math; sys.path.insert(0,'/root/work/mokou')
from seq import *
a=Arm(); S=a.S; L=a.L1+a.L2
P=lambda pts,n: list(np.concatenate([np.linspace(pts[i],pts[i+1],n) for i in range(len(pts)-1)]))
th=np.linspace(math.pi/2,math.pi/2+2*math.pi,720)
paths=[P([a.W,S+np.array([1,L*0.8])],120)+P([S+np.array([1,L*0.8]),S+np.array([1,-L*0.8])],400),
 P([a.W,S+np.array([0,L*0.8])],120)+P([S+np.array([0,L*0.8]),S,S+np.array([0,-L*0.8])],200),
 P([a.W,S+np.array([0,1.3*L])],120)+[S+1.3*L*np.array([math.cos(t),math.sin(t)]) for t in th],
 P([a.W,S+np.array([-0.5*L,0])],120)+P([S+np.array([-0.5*L,0]),S+np.array([-1.5*L,0]),S+np.array([-0.5*L,0])],200),
 P([a.W,S+np.array([-0.4*L,0.3*L])],120)+P([S+np.array([-0.4*L,0.3*L]),S+np.array([-0.4*L,-0.3*L]),S+np.array([-0.4*L,0.3*L])],200),
 P([a.W,S+np.array([0.6*L,0])],120)+[S+0.6*L*np.array([math.cos(t),math.sin(t)]) for t in th]]
# 5つの姿勢の順(t_poses3 と同じ運び方)
ts=targets(a); seq=[]; cur=a.W.copy()
def mv(frm,to,n,hold):
    out=[]
    for i in range(1,n+1): k=i/n; k=k*k*(3-2*k); out.append(frm+(to-frm)*k)
    return out+[to]*hold
up=S+np.array([-0.6,-0.8])*L*1.1
for i,(n,T) in enumerate(ts[1:],1):
    if i==4: seq+=mv(cur,ts[1][1],60,20); cur=ts[1][1]; seq+=mv(cur,up,60,20); cur=up
    seq+=mv(cur,T,60,30); cur=T
paths.append(seq)
lines=[' '.join('%.6f'%v for v in [*a.S,*a.E,*a.W])]; out=[]
for p in paths:
    lines.append('reset'); a.reset(); out.append('reset')
    for T in p:
        lines.append('%.6f %.6f %.8f'%(T[0],T[1],1/60)); a.solve(np.array(T),1/60); e,w=a.wrist(); out.append('%f %f %f %f %f'%(e[0],e[1],w[0],w[1],a.cur))
open(sys.argv[1],'w').write('\n'.join(lines)+'\n'); open(sys.argv[2],'w').write('\n'.join(out)+'\n')
print(len(paths),'本の動き',len(lines)-1,'行')
