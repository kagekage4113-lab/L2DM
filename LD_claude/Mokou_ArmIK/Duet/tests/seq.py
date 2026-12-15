import sys, math; sys.path.insert(0,'/root/work/mokou')
from rig import *
for n in IMG: IMG[n]=Image.open(f'/root/work/mokou/parts/{n}_c.png')
def drag(a,frm,to,n=40,hold=20,log=None):
    frm,to=np.array(frm,float),np.array(to,float)
    for i in range(1,n+1):
        k=i/n; k=k*k*(3-2*k); T=frm+(to-frm)*k; r=a.solve(T)
        if log is not None: log.append((T.copy(),a.tu,a.tf,a.cur,r))
    for i in range(hold):
        r=a.solve(to)
        if log is not None: log.append((to.copy(),a.tu,a.tf,a.cur,r))
    return to
def targets(a):
    S=a.S; L=a.L1+a.L2; d90=math.hypot(a.L1,a.L2)
    return [('基準姿勢',a.W.copy()),
      ('腕を横に開く',S+np.array([-L*1.05,20.])),
      ('肘を約90度',S+d90*np.array([math.sin(math.radians(35)),math.cos(math.radians(35))])),
      ('胸元に手を寄せる',np.array([840.,800.])),
      ('手を振る(上げた所)',S+np.array([-260.,-170.]))]
