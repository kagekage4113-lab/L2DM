import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from cross import *
m=MeshArm(); S=m.S; L=525.74
P=lambda pts,n: list(np.concatenate([np.linspace(pts[i],pts[i+1],n) for i in range(len(pts)-1)]))
paths={
 '止めた目標(つかんだだけ)':[m.Wr.copy()]*120,
 '腕組みへ入って戻る':P([m.Wr,np.array([760,1050.]),np.array([930,880.]),np.array([760,1050.]),m.Wr],90),
 '肩のすぐ横を通る':P([S+np.array([-0.3*L,0.4*L]),S+np.array([0.05*L,0.0]),S+np.array([0.3*L,-0.2*L])],150),
 '届かない円を一周':[S+1.3*L*np.array([math.cos(t),math.sin(t)]) for t in np.linspace(math.pi/2,math.pi/2+2*math.pi,720)],
 '伸び切りを出入り':P([S+np.array([-0.5*L,0]),S+np.array([-1.5*L,0]),S+np.array([-0.5*L,0])],200),
 '胸の前を左右に':P([np.array([700,1000.]),np.array([1050,900.]),np.array([700,1000.])],200),
}
res={}
def dragin(path,speed=2.0):
    a=m.Wr.copy(); b=np.array(path[0],float); n=max(2,int(np.hypot(*(b-a))/speed))
    return list(np.linspace(a,b,n))+list(path)
for n,path in paths.items():
    path=dragin(path)
    k=LimitedIK(m.S,m.E,m.Wr); prevE=None; prevW=None; mx=0; mxw=0; flips=0; amin=9
    for i,T in enumerate(path):
        k.solve(np.array(T,float),1/60)
        S_,e,w=k.joints()
        if prevE is not None: mx=max(mx,float(np.hypot(*(e-prevE)))); mxw=max(mxw,float(np.hypot(*(w-prevW))))
        prevE,prevW=e,w
        if i%5==0:
            mt=metrics(m,m.deform(k.tu,k.tf)); flips=max(flips,mt['flips']); amin=min(amin,mt['area_min'])
    tm=max(float(np.hypot(*(np.array(path[i+1])-np.array(path[i])))) for i in range(len(path)-1)) if len(path)>1 else 0
    res[n]=dict(frames=len(path),target_step_max=round(tm,1),elbow_step_max=round(mx,1),wrist_step_max=round(mxw,1),flips_max=flips,area_min=round(amin,3),
                end_interior=round(k.interior(),2))
    print(n,res[n])
json.dump(res,open('cont.json','w'),ensure_ascii=False,indent=1)
