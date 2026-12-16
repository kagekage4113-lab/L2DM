# 可動域つきの2本の腕の IK。関節の点は動かさない(肩は固定、肘と手首は骨の長さのまま)。
# 肘: 体の側へ曲がる向きだけ(曲げ 0〜flex_max 度)、逆へは ext_max 度まで(元の絵の少しの反り)。
# 肩: 上腕を外へ上げる向きに abd_max 度まで、体の前へ寄せる向きに add_max 度まで。
import math, numpy as np
wrap=lambda x:(x+math.pi)%(2*math.pi)-math.pi
class LimitedIK:
    flex_max=135.0; ext_max=5.0; abd_max=100.0; add_max=40.0; max_deg_sec=600.0; follow_sec=0.06
    rest_snap=0.03   # 手首の目標が基準の手首からこの割合(腕の長さ)以内なら、基準姿勢そのものへ戻す
    def __init__(s,S,E,Wr,flex_sign=-1.0,abd_sign=1.0):
        s.S,s.E,s.W=map(lambda v:np.array(v,float),(S,E,Wr))
        s.L1=np.linalg.norm(s.E-s.S); s.L2=np.linalg.norm(s.W-s.E)
        s.au0=math.atan2(*(s.E-s.S)[::-1]); s.af0=math.atan2(*(s.W-s.E)[::-1])
        s.fs=flex_sign; s.ab=abd_sign
        s.f0=wrap(s.af0-s.au0)*s.fs     # 元の絵の曲げ(体の側を正)。妹紅は -3.7 度(少し反っている)
        s.reset()
    def reset(s): s.tu=0.0; s.tf=0.0
    def flex(s): return s.f0+s.tf*s.fs          # 今の曲げ(度ではなくラジアン、体の側が正)
    def limits_f(s): return -math.radians(s.ext_max), math.radians(s.flex_max)
    def limits_u(s):
        a,b=-math.radians(s.add_max),math.radians(s.abd_max)
        return (a,b) if s.ab>0 else (-b,-a)
    def target_angles(s,T):
        if s.rest_snap>0 and float(np.hypot(*(T-s.W)))<=s.rest_snap*(s.L1+s.L2): return 0.0,0.0
        v=T-s.S; d=float(np.hypot(*v))
        flo,fhi=s.limits_f()
        # 距離から曲げの大きさ
        c=(s.L1**2+s.L2**2-d*d)/(2*s.L1*s.L2); c=max(-1,min(1,c)); mag=math.pi-math.acos(c)
        cur=s.flex()
        f= -mag if (mag<=-flo and cur<0) else mag          # 反りの範囲の中では今の側を保つ(つかんだだけで変わらない)
        f=max(flo,min(fhi,f))
        # その曲げで手首が目標の向きに来るよう上腕を回す
        rel=f*s.fs                                          # 前腕の向き - 上腕の向き
        off=s.L1*np.array([1,0])+s.L2*np.array([math.cos(rel),math.sin(rel)])
        au=math.atan2(v[1],v[0])-math.atan2(off[1],off[0])
        tu=wrap(au-s.au0); lo,hi=s.limits_u()
        if not (lo<=tu<=hi):
            # 肩が可動域の外: 胴を突き抜けて反対の端へ飛ばないよう、今いる側の端で止める
            near_lo=abs(wrap(tu-lo))<=abs(wrap(tu-hi))           # 目標に近い方の端
            if abs(s.tu-lo)<math.radians(1): tu=lo                 # すでに端にいるなら、その端で待つ
            elif abs(s.tu-hi)<math.radians(1): tu=hi
            else: tu=lo if near_lo else hi
            # 肘の位置が決まったので、前腕を目標へ向ける(届く範囲で一番近い姿勢)
            e=s.S+s.L1*np.array([math.cos(s.au0+tu),math.sin(s.au0+tu)])
            rel=wrap(math.atan2(*(T-e)[::-1])-(s.au0+tu))
            f=max(flo,min(fhi,rel*s.fs))
        tf=(f-s.f0)*s.fs
        return tu,tf
    def solve(s,T,dt=1/60):
        tu,tf=s.target_angles(np.array(T,float))
        lim=math.radians(s.max_deg_sec)*dt if s.max_deg_sec>0 else 1e9
        k=1-math.exp(-dt/s.follow_sec) if s.follow_sec>0 else 1.0   # 追いつく速さ(この秒数で残りの約63%)
        s.tu+=max(-lim,min(lim,k*wrap(tu-s.tu))); s.tf+=max(-lim,min(lim,k*wrap(tf-s.tf)))
    def joints(s):
        au=s.au0+s.tu; e=s.S+s.L1*np.array([math.cos(au),math.sin(au)])
        af=au+(s.af0-s.au0)+s.tf; w=e+s.L2*np.array([math.cos(af),math.sin(af)]); return s.S,e,w
    def interior(s):
        S,e,w=s.joints(); u=S-e; f=w-e
        return math.degrees(math.acos(max(-1,min(1,u@f/np.linalg.norm(u)/np.linalg.norm(f)))))
