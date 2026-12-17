import sys, os; sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from rd import run
side=sys.argv[1]; s=(0,.35,0,.8,1,.5,.5,0)
poses=[(u,120)+s for u in (-40,-20,0,20,40)]
for lab,hg in (('今','old'),('新',sys.argv[2])):
    os.environ.pop('HINGE',None)
    if hg!='old': os.environ['HINGE']=hg
    D=run(side,poses,'te'); x,y=D['x'],D['y']; top=y<=y.min()+6
    # 体に接する側(右半分=体の側)
    cx=np.median(x[top]); inner=top&(x>=cx); outer=top&(x<cx)
    out=[]
    for k,p in enumerate(poses):
        px,py=D['P'][k][0],D['P'][k][1]; d=np.hypot(px-x,py-y)
        out.append(f"肩{p[0]}: 体の側 {d[inner].max():.1f}px / 外の側 {d[outer].max():.1f}px")
    print(lab,side,'付け根の上の縁の動き(最大)', ' ; '.join(out))
