# 手首を動かしてから元の位置へ戻した時、腕も手も基準姿勢に戻るか(Unity の検証で残った 4.22 度の差)
import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from hands import *
import json
m=MeshArm(order=('fore','upper'),wrist_bend=False); hs=HandSet()
def path(pts,n=40):
    out=[]
    for a,b in zip(pts[:-1],pts[1:]):
        for i in range(n): out.append(a+(b-a)*(i+1)/n)
    return out
res=[]
for name,via in (('腕組みの位置へ行って戻る',[np.array([930,880.])]),('横へ開いて戻る',[m.S+np.array([-600,20.])]),('体の向こうで肩を止めて戻る',[np.array([1200,1000.]),np.array([700,1300.])])):
    L=Rigged(m,hs); R=Rigged(m,hs)
    for a in (L,R): a.rule.prev=a.rule.name
    pts=[m.Wr.copy()]+via+[m.Wr.copy()]
    for T in path(pts)+[m.Wr]*90:
        solve_pair(L,R,T,m.Wr,1)
    r=dict(name=name,shoulder_deg=round(math.degrees(L.k.tu),3),elbow_deg=round(math.degrees(L.k.tf),3),hand=L.rule.name,turn_deg=round(math.degrees(L.rule.th),3))
    # 戻す仕組みが無い時(以前の動き)
    L.k.rest_snap=0
    res.append(r); print(r)
json.dump(res,open('hand_return.json','w'),ensure_ascii=False,indent=1)
