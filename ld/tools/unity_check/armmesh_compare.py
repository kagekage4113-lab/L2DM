# armik_check.sh の 3) 用: 網目の計算の C# の結果を Python の結果と比べる。 python3 armmesh_compare.py mesh_py.txt mesh_cs.txt
import sys, numpy as np
def load(p):
    L=open(p).read().split('\n'); i=1 if L[0].count(' ')>2 else 0
    nv,nt=map(int,L[i].split()); i+=1
    V=np.array([list(map(float,l.split())) for l in L[i:i+nv]]); i+=nv
    T=np.array([list(map(int,l.split())) for l in L[i:i+nt]]); i+=nt
    poses=[]
    while i<len(L):
        if L[i].startswith('pose'):
            poses.append(np.array([list(map(float,l.split())) for l in L[i+1:i+1+nv]])); i+=1+nv
        else: i+=1
    return V,T,poses
Vp,Tp,Pp=load(sys.argv[1]); Vc,Tc,Pc=load(sys.argv[2]); bad=0
if Vp.shape!=Vc.shape or Tp.shape!=Tc.shape:
    print('   頂点・三角形の数が違う', Vp.shape, Vc.shape, Tp.shape, Tc.shape); sys.exit(1)
dv=np.abs(Vp[:,:2]-Vc[:,:2]).max(); dw=np.abs(Vp[:,2:]-Vc[:,2:]).max()
same=(Tp==Tc).all(1).mean()
print(f'   頂点 {len(Vp)}・三角形 {len(Tp)}(同じ数)。頂点の位置の差 最大 {dv:.4f}px、重みの差 最大 {dw:.5f}')
print(f'   三角形の描く順が同じ割合 {same*100:.2f}%(同じ重みの並びの差だけなら見た目は変わらない)')
bad+=(dv>1e-3)+(dw>1e-3)+(set(map(tuple,np.sort(Tp,1)))!=set(map(tuple,np.sort(Tc,1))))
for k,(a,b) in enumerate(zip(Pp,Pc)):
    d=np.abs(a-b).max(); print(f'   回転の組{k+1}: 動かした頂点の差 最大 {d:.4f}px'); bad+=d>.05
print('   合格(頂点・重み 0.001 以内、三角形の組は同じ、動かした頂点 0.05px 以内)' if bad==0 else '   不合格'); sys.exit(1 if bad else 0)
