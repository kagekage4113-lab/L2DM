# 上腕の内側の幅の変化: 肘からの距離 t(肘の太さ半分 r の倍)ごとに、内側の縁が腕の軸からどれだけ寄ったか(px)
import numpy as np, sys
from rd import run
INNER_SIGN={'L':1,'R':1,'M':1}
def inner_width(side,poses,legacy=False,tag='w'):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    S=np.array(j[0:2]);E=np.array(j[2:4]);W=np.array(j[4:6])
    D=run(side,poses,tag,legacy=legacy); x,y=D['x'],D['y']; r=float(D['hw'])
    u=(S-E)/np.linalg.norm(S-E); n=np.array([-u[1],u[0]])
    if INNER_SIGN[side]<0: n=-n          # n = 前腕が曲がってくる側(内側)。基準姿勢の前腕は少し外へ反っているので、曲げた姿勢で決めた向き
    P=np.stack([x,y],1)-E; t=P@u; d=P@n
    bins=np.arange(0,5.01,.5)*r; rows=[]
    for k in range(len(poses)):
        Q=np.stack([D['P'][k][0],D['P'][k][1]],1)-E
        row=[]
        for b0,b1 in zip(bins[:-1],bins[1:]):
            m=(t>=b0)&(t<b1)
            row.append(np.nan if m.sum()==0 else (Q[m]@n).max()-d[m].max())
        rows.append(row)
    return np.array(rows),r
if __name__=='__main__':
    for side in sys.argv[1:] or 'LM':
        for a in (90,120,135):
            for lab,p in (('補正なし',(0,a,0,.35,0,.8,1,.5)),('補正あり',(0,a,1,.35,0,.8,1,.5))):
                w,r=inner_width(side,[p])
                print(side,a,lab,'内側の縁の移動px(0〜5r, .5r刻み)',np.round(w[0],1))
