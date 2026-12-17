# 上腕の内側の縁に沿った縮み方: 肘からの距離(肘の太さ半分 r の何倍か)ごとの「今の長さ / 元の長さ」
import numpy as np, sys, json
from rd import run
def profile(side,poses,legacy=False):
    j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    S=np.array(j[0:2]);E=np.array(j[2:4]);W=np.array(j[4:6])
    D=run(side,poses,'strain',legacy=legacy); x,y=D['x'],D['y']; r=D['hw']
    u=(S-E)/np.linalg.norm(S-E); n=np.array([-u[1],u[0]])
    fo=(W-E)/np.linalg.norm(W-E)
    P=np.stack([x,y],1)-E; t=P@u; d=P@n
    out=[]
    for k,pose in enumerate(poses):
        px,py=D['P'][k][0],D['P'][k][1]; Q=np.stack([px,py],1)-E; tq=Q@u
        res={}
        for sgn in (1,-1):
            # 縁: 同じ t の帯の中で、その側にいちばん出ている頂点
            bins=np.arange(0,4.01,.25)*r; ts=[];tp=[]
            for b0,b1 in zip(bins[:-1],bins[1:]):
                m=(t>=b0)&(t<b1)&(sgn*d>0)
                if m.sum()==0: ts.append(np.nan);tp.append(np.nan);continue
                i=np.nonzero(m)[0][np.argmax(sgn*d[m])]; ts.append(t[i]); tp.append(tq[i])
            ts=np.array(ts);tp=np.array(tp)
            res[sgn]=dict(t_r=list(np.round(ts/r,2)),ratio=list(np.round(np.diff(tp)/np.diff(ts),3)))
        out.append(res)
    return out,float(r)
if __name__=='__main__':
    for side in 'LM':
        poses=[(0,a,0,.35,0,.8,1,.5) for a in (90,120,135)]
        o,r=profile(side,poses)
        for a,res in zip((90,120,135),o):
            for sgn in (1,-1): print(side,a,'side',sgn,'ratios(0→4r)',res[sgn]['ratio'])
