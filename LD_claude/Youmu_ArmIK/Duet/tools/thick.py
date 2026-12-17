# 曲げた時の腕の太さ ÷ 元の太さ。肘からの距離(肘の太さの半分 r の倍)ごと。上腕は上腕の向き、前腕は前腕の回った向きで測る
import numpy as np, sys, json
from rd import run
def ang(a,b): return np.arctan2(a[0]*b[1]-a[1]*b[0],a@b)
def thickness(side,poses,tag='th'):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    S=np.array(j[0:2]);E=np.array(j[2:4]);W=np.array(j[4:6])
    D=run(side,poses,tag); x,y=D['x'],D['y']; r=float(D['hw'])
    iw=np.argmin((x-W[0])**2+(y-W[1])**2)
    P0=np.stack([x,y],1)-E
    u=(S-E)/np.linalg.norm(S-E); fo=(W-E)/np.linalg.norm(W-E)
    out=[]
    for k in range(len(poses)):
        Q=np.stack([D['P'][k][0],D['P'][k][1]],1)-E
        th=ang(W-E,Q[iw]); c,s=np.cos(-th),np.sin(-th); Qb=Q@np.array([[c,s],[-s,c]])  # 前腕を元の向きへ戻す
        row={}
        for seg,ax,QQ in (('上腕',u,Q),('前腕',fo,Qb)):
            n=np.array([-ax[1],ax[0]]); t=P0@ax/r
            vals=[]
            for b0 in np.arange(0,4,.5):
                m=(t>=b0)&(t<b0+.5)
                if m.sum()<3: vals.append(np.nan); continue
                w0=(P0[m]@n).max()-(P0[m]@n).min(); w1=(QQ[m]@n).max()-(QQ[m]@n).min()
                vals.append(round(float(w1/w0),3))
            row[seg]=vals
        out.append(row)
    return out
if __name__=='__main__':
    sets=[('補正なし',(0,.35,0,.8,1,.5,0)),('前回',(1,.35,0,.8,1,.5,0)),('引き込み0.5',(1,.35,0,.8,1,.5,.5)),('引き込み1',(1,.35,0,.8,1,.5,1))]
    res={}
    for side in 'LM':
        for a in (90,135):
            for lab,s in sets:
                o=thickness(side,[(0,a)+s])[0]; res[f'{side},{a},{lab}']=o
                print(side,a,lab.ljust(8),'上腕',o['上腕'],' 前腕',o['前腕'])
    json.dump(res,open('/root/work/youmu/thick.json','w'),ensure_ascii=False)
