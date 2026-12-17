# 裏返った三角形の数と、そのうち一番上に描かれて見えてしまう画素の数(ヒンジ方式)
import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from rd import run, area
from rr import render
side=sys.argv[1]; hg=sys.argv[2]; s=tuple(float(v) for v in sys.argv[3].split(','))
if hg!='old': os.environ['HINGE']=hg
else: os.environ.pop('HINGE',None)
poses=[(u,f)+s for u in (-40,-20,0,20,40,60) for f in range(0,136,15)]
D=run(side,poses,'vf'); T=D['T']; o=area(D['x'],D['y'],T)
R=render(side,poses,'vf')
tot=0; vis=0; worst=(0,None); minr=9
for k,p in enumerate(poses):
    px,py=D['P'][k][0],D['P'][k][1]; r=area(px,py,T)/np.where(o!=0,o,1); fl=np.nonzero(r<=0)[0]
    tot+=len(fl); minr=min(minr,r.min())
    last=R[k]['last']; m=np.isin(last,fl)&(last>=0); c=int(m.sum()); vis+=c
    if c>worst[0]: worst=(c,p[:2])
print(side,hg,'裏返り三角形(延べ)',tot,'見える画素(延べ)',vis,'最悪',worst,'最小面積比',round(float(minr),3))
j=[float(v) for v in open(f'/root/work/youmu/cs/joints_{side}.txt').read().split()]
S=np.array(j[0:2]);E=np.array(j[2:4]);W=np.array(j[4:6]); U=(S-E)/np.linalg.norm(S-E); Fd=(W-E)/np.linalg.norm(W-E)
rx=D['x']-E[0]; ry=D['y']-E[1]; fore=(rx*Fd[0]+ry*Fd[1])>(rx*U[0]+ry*U[1])
same=(fore[T].sum(1)%3)==0; ns=0
for k,p in enumerate(poses):
    px,py=D['P'][k][0],D['P'][k][1]; r=area(px,py,T)/np.where(o!=0,o,1); ns+=int(((r<=0)&same).sum())
print('  片側だけの三角形の裏返り(延べ)',ns,' 境目をまたぐ三角形の数',int((~same).sum()))
