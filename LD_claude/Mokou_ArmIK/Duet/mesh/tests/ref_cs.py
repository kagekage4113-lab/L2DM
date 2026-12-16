# C# (LDArmIK・LDArmMeshMath) と比べるための Python の答えを書く。
#   使い方: python3 ref_cs.py <出力フォルダ>
#   ik_in.txt / ik_py.txt: 腕IK(1行目 肩・肘・手首、以後 "目標x 目標y dt" か "reset")と Python の肘・手首・肘の曲げ(度)
#   alpha.bin: 腕の絵の濃さ(1行目 "幅 高さ 左上x 左上y"、続けて上の行から 0〜255)
#   mesh_py.txt: 網目の頂点・重み・三角形の順と、いくつかの回転での頂点
#   hand_in.txt / hand_py.txt: 手の入れ替え(腕を組んでいるか)と手首の返しの、ばらばらな入力と Python の答え
import sys, math, numpy as np; sys.path.insert(0,'/root/work/mokou/mesh')
from meshrig import MeshArm
from ik import LimitedIK
OUT=sys.argv[1]
m=MeshArm(order=("fore","upper"),wrist_bend=False); S=m.S; L=float(np.hypot(*(m.E-m.S))+np.hypot(*(m.Wr-m.E)))   # 手を別の絵にした腕(Unity に入れる形)
P=lambda pts,n: list(np.concatenate([np.linspace(pts[i],pts[i+1],n) for i in range(len(pts)-1)]))
def dragin(path,speed=2.0):
    a=m.Wr.copy(); b=np.array(path[0],float); n=max(2,int(np.hypot(*(b-a))/speed))
    return list(np.linspace(a,b,n))+list(path)
paths=[[m.Wr.copy()]*120,
 dragin(P([m.Wr,np.array([760,1050.]),np.array([930,880.]),np.array([760,1050.]),m.Wr],90)),
 dragin(P([S+np.array([-0.3*L,0.4*L]),S+np.array([0.05*L,0.0]),S+np.array([0.3*L,-0.2*L])],150)),
 dragin([S+1.3*L*np.array([math.cos(t),math.sin(t)]) for t in np.linspace(math.pi/2,math.pi/2+2*math.pi,720)]),
 dragin(P([S+np.array([-0.5*L,0]),S+np.array([-1.5*L,0]),S+np.array([-0.5*L,0])],200)),
 dragin(P([np.array([700,1000.]),np.array([1050,900.]),np.array([700,1000.])],200)),
 dragin(P([np.array([500,500.]),np.array([700,300.]),np.array([1100,700.])],150))]
lines=[' '.join('%.6f'%v for v in [*m.S,*m.E,*m.Wr])]; out=[]
for p in paths:
    k=LimitedIK(m.S,m.E,m.Wr); lines.append('reset'); out.append('reset')
    for T in p:
        lines.append('%.6f %.6f %.8f'%(T[0],T[1],1/60)); k.solve(np.array(T,float),1/60); _,e,w=k.joints()
        out.append('%f %f %f %f %f'%(e[0],e[1],w[0],w[1],math.degrees(k.flex())))
open(f'{OUT}/ik_in.txt','w').write('\n'.join(lines)+'\n'); open(f'{OUT}/ik_py.txt','w').write('\n'.join(out)+'\n')
# 網目
A=np.clip(np.round(m.tex[...,3]*255),0,255).astype(np.uint8); h,w=A.shape
hm=np.asarray(__import__('rig').IMG['hand'])[...,3]>128
with open(f'{OUT}/alpha.bin','wb') as f:
    f.write(('%d %d %d %d\n'%(w,h,m.org[0],m.org[1])).encode()); f.write(A.tobytes())
hc=m.jw.ac; hcv=np.array([math.cos(hc),math.sin(hc)])
poses=[(0,0,0),(0.3,0.5,0),(-0.6,1.2,0.2),(1.5,2.2,-0.3),(-0.69,2.3,0)]
with open(f'{OUT}/mesh_py.txt','w') as f:
    f.write('%f %f %f %f %f %f %f %f 0\n'%(*m.S,*m.E,*m.Wr,*(m.Wr+hcv*100)))   # 最後の 0: 手首で袖口を曲げない
    f.write('%d %d\n'%(len(m.V0),len(m.T)))
    for i in range(len(m.V0)): f.write('%f %f %f %f %f\n'%(m.V0[i,0],m.V0[i,1],m.ws[i],m.we[i],m.ww[i]))
    for t in m.T: f.write('%d %d %d\n'%tuple(t))
    for (u,fl,th) in poses:
        P2=m.deform(u,fl,th); f.write('pose %f %f %f\n'%(u,fl,th))
        for v in P2: f.write('%f %f\n'%tuple(v))
print(len(paths),'本の動き', len(lines)-1,'行 / 網目', len(m.V0),'頂点', len(m.T),'三角形')
# 手の入れ替えと手首の返し
from hands import hand_cross, hand_turn, hand_across
from ik import wrap
rng=np.random.default_rng(7); hin=[]; hpy=[]
for i in range(3000):
    s0=np.array([718.,695.]); w=rng.uniform([450,600],[1250,1400]); oS=np.array([1010.,695.])+rng.normal(0,5,2)
    oE=oS+rng.uniform([-120,150],[150,260]); near=rng.uniform(.3,1.2); d0=rng.uniform(-3,3); tu=rng.uniform(-1.5,1.5); tf=rng.uniform(-.2,2.4)
    rad=math.radians(rng.uniform(5,40)); uln=math.radians(rng.uniform(5,60)); cur=rng.uniform(-1,1); dt=1/60; sec=rng.uniform(0,.3)
    c,q=hand_cross(s0,w,oS,oE,near); t=hand_turn(d0,tu,tf,w,q,math.degrees(rad),math.degrees(uln)) if c else 0.0
    k=1-math.exp(-dt/sec) if sec>0 else 1.0; f=cur+k*wrap(t-cur)
    hin.append(' '.join('%.6f'%v for v in [s0[0],w[0],w[1],oS[0],oS[1],oE[0],oE[1],near,d0,tu,tf,rad,uln,cur,dt,sec]))
    hpy.append('%d %f %f %f %f %d'%(int(c),q[0],q[1],t,f,int(hand_across(s0,w,oS))))
open(f'{OUT}/hand_in.txt','w').write('\n'.join(hin)+'\n'); open(f'{OUT}/hand_py.txt','w').write('\n'.join(hpy)+'\n')
print('手の計算',len(hin),'通り(組んでいる',sum(int(l[0]) for l in hpy),')')
