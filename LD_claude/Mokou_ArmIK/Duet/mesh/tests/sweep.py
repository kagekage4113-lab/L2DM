# 可動域の中の全部の姿勢(肩・肘を 5 度おき)で網目が裏返る三角形が無いかを数える
import sys; sys.path.insert(0,'/root/work/mokou/mesh')
from cross import *
def sweep(m,step=5):
    k=LimitedIK(m.S,m.E,m.Wr); lo,hi=k.limits_u(); flo,fhi=k.limits_f()
    A0=tri_area(m.V0,m.T); tot=0; bad=0; worst=(0,None); amin=9
    for tu in np.arange(math.degrees(lo),math.degrees(hi)+1e-6,step):
        for fl in np.arange(math.degrees(flo),math.degrees(fhi)+1e-6,step):
            tf=(math.radians(fl)-k.f0)*k.fs; P=m.deform(math.radians(tu),tf)
            r=tri_area(P,m.T)/A0; n=int((r<=0).sum()); tot+=1; amin=min(amin,float(r.min()))
            if n: bad+=1
            if n>worst[0]: worst=(n,(round(tu,1),round(fl,1)))
    return dict(poses=tot,poses_with_flip=bad,worst=worst,area_min=round(amin,3))
if __name__=='__main__':
    # 決めた設定(曲げる広さ 100px、移る幅 60px)で、可動域の中を 5 度おきに全部試す
    import json; r=sweep(MeshArm()); print(r); json.dump(r,open('sweep.json','w'),ensure_ascii=False)
