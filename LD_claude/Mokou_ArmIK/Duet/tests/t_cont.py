import sys, math; sys.path.insert(0,'/root/work/mokou')
from seq import *
def run(name,path,a=None):
    a=a or Arm(); a.reset()
    for T in np.linspace(a.W,path[0],120): a.solve(T)
    for i in range(30): a.solve(path[0])
    prevE=None; prevW=None; worst=(0,None); flips=0; pc=a.cur
    out=[]
    step=max(np.linalg.norm(path[i+1]-path[i]) for i in range(len(path)-1))
    for T in path:
        a.solve(T); e,w=a.wrist()
        if prevE is not None:
            j=np.linalg.norm(e-prevE)
            if j>worst[0]: worst=(j,T.copy())
        if a.cur!=pc: flips+=1; pc=a.cur
        prevE=e
    print(f'{name}: 目標の1フレームの動き 最大{step:.1f}px / 肘の1フレームの動き 最大{worst[0]:.1f}px, 向きの切り替え{flips}回')
    return worst[0]
a=Arm(); S=a.S; L=a.L1+a.L2
P=lambda pts,n: np.concatenate([np.linspace(pts[i],pts[i+1],n) for i in range(len(pts)-1)])
res={}
# 1) 肩のすぐ近くを横切る(真下から真上へ、肩の1px横を通る)
res['肩のすぐ横を通る']=run('肩のすぐ横を通る',P([S+np.array([1,L*0.8]),S+np.array([1,-L*0.8])],400))
# 2) 肩の真上を通る
res['肩の上を通る']=run('肩の点を通る',P([S+np.array([0,L*0.8]),S,S+np.array([0,-L*0.8])],200))
# 3) 伸び切りの外を回る(届かない円を一周)
th=np.linspace(math.pi/2,math.pi/2+2*math.pi,720); res['届かない円を一周']=run('届かない円(1.3倍)を一周',np.stack([S+1.3*L*np.array([math.cos(t),math.sin(t)]) for t in th]))
# 4) 伸び切りを出入り
res['伸び切りを出入り']=run('伸び切りを出入り(真横)',P([S+np.array([-0.5*L,0]),S+np.array([-1.5*L,0]),S+np.array([-0.5*L,0])],200))
# 5) 曲げたまま肩の高さを上下にまたぐ
res['曲げたまま肩の高さをまたぐ']=run('曲げたまま肩の高さをまたぐ',P([S+np.array([-0.4*L,0.3*L]),S+np.array([-0.4*L,-0.3*L]),S+np.array([-0.4*L,0.3*L])],200))
# 6) 半径0.6Lで一周
res['半径0.6で一周']=run('半径0.6Lで一周',np.stack([S+0.6*L*np.array([math.cos(t),math.sin(t)]) for t in th]))
