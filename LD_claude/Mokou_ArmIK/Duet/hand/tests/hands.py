# 手を腕の網目から分け、手首の支点の子として描く。差分の手を入れ替え、手首を人の範囲で返す。
# 手を替える規則(汎用): 手首が反対の腕の上腕に近い(=腕を組んでいる)時は「腕に添える手」にし、
# 手先が反対の上腕(いちばん近い所)へ向くよう手首を返す(上腕に手を添える)。
# 手首が体の中心線を越えただけ(上腕から遠い)の時も「腕に添える手」にする(手のひらが上を向いて浮かないように)。
import sys, math, json, numpy as np
sys.path.insert(0,'/root/work/mokou/mesh'); sys.path.insert(0,'/root/work/mokou')
from scene import *
from ik import LimitedIK, wrap
HD='/root/work/mokou/hand/out/c1'
class HandSet:
    def __init__(s):
        s.info=json.load(open(f'{HD}/hands_c1.json')); s.tex={}
        for n in s.info:
            a=np.asarray(Image.open(f'{HD}/hand_{n}.png')).astype(np.float32)/255.; a[...,:3]*=a[...,3:4]; s.tex[n]=a
def hand_cross(s0,w,oppS,oppE,near_frac):
    """腕を組んでいるか: 手首が体の中心線(両肩の真ん中)を越え、反対の上腕の近くにある。
    戻り値 (組んでいるか, 反対の上腕でいちばん近い点)"""
    u=oppE-oppS; L=float(np.hypot(*u)); t=float(np.clip((w-oppS)@u/(L*L),0,1)); q=oppS+t*u
    dist=float(np.hypot(*(w-q))); cx=(s0[0]+oppS[0])/2
    across=np.sign(w[0]-cx)!=np.sign(s0[0]-cx)
    return bool(dist<near_frac*L and across), q
def hand_across(s0,w,oppS):
    """手首が体の中心線(両肩の真ん中)を越えて反対側にあるか"""
    cx=(s0[0]+oppS[0])/2; return bool(np.sign(w[0]-cx)!=np.sign(s0[0]-cx))
def hand_turn(d0,tu,tf,w,q,radial_deg,ulnar_deg):
    """手先を q へ向ける手首の回り(正が小指側)。人の範囲で止める"""
    th=wrap(math.atan2(q[1]-w[1],q[0]-w[0])-(d0+tu+tf))
    return max(-math.radians(radial_deg),min(math.radians(ulnar_deg),th))
class HandRule:
    near_frac=0.8        # 反対の上腕までの距離が、上腕の長さのこの割合より近く、
                         # 手首が体の中心線を越えていれば「腕を組んでいる」
    # 手の甲がこちらを向いた絵では、画面の中で手首が回るのは横への曲げ(親指側・小指側)だけ。
    # 人は親指側へ約20度、小指側へ約35度まで。
    radial_max_deg=20.0; ulnar_max_deg=35.0
    follow_sec=0.08      # 手首の回りが追いつく時間
    fade_sec=0.12        # 手の絵を入れ替える時の重ね合わせの時間
    def __init__(s,W,hand_dir0):
        s.W=np.asarray(W,float); s.d0=math.atan2(hand_dir0[1],hand_dir0[0]); s.th=0.0; s.name='original'; s.mix=1.0
    def update(s,k,oppS,oppE,dt=1/60):
        S,e,w=k.joints()
        crossed,q=hand_cross(S,w,oppS,oppE,s.near_frac)
        want='rest' if hand_across(S,w,oppS) else 'original'   # 体の前を横切ったら手の甲を見せる手に
        th=hand_turn(s.d0,k.tu,k.tf,w,q,s.radial_max_deg,s.ulnar_max_deg) if crossed else 0.0
        dist=float(np.hypot(*(w-q)))/float(np.hypot(*(oppE-oppS)))
        a=1-math.exp(-dt/s.follow_sec); s.th+=a*wrap(th-s.th)
        if want!=s.name: s.name=want; s.mix=0.0
        s.mix=min(1.0,s.mix+dt/s.fade_sec)
        return dict(crossed=bool(crossed),dist_frac=dist)
def hand_quad(hs,name,W,ang):
    """手の絵(C1、回転なし)を手首 W のまわりに ang 回した四隅"""
    x0,y0=hs.info[name]['top_left']; w,h=hs.info[name]['size']
    P=np.array([[x0,y0],[x0+w,y0],[x0+w,y0+h],[x0,y0+h]],float)
    return rotate(P,W,ang)
def draw_hand(cv,hs,name,P4,mirror=False,alpha=1.0):
    tex=hs.tex[name]*alpha; h,w=tex.shape[:2]
    UV=np.array([[0,0],[w,0],[w,h],[0,h]],float); T=np.array([[0,1,2],[0,2,3]])
    raster(cv,tex,P4,UV,T,CX if mirror else None)
class Rigged:
    """腕1本: 網目(袖)+手"""
    def __init__(s,m,hs):
        s.m=m; s.hs=hs; s.k=LimitedIK(m.S,m.E,m.Wr)
        c=np.array(hs.info['original']['centroid']); s.rule=HandRule(m.Wr,c-m.Wr)
    def wrist_angle(s): return s.k.tu+s.k.tf+s.rule.th
    def draw(s,cv,mirror):
        S,e,w=s.k.joints(); ang=s.k.tu+s.k.tf
        # 手(袖の下)
        for nm,al in ((s.rule.prev if s.rule.mix<1 else None,1-s.rule.mix),(s.rule.name,s.rule.mix)):
            if nm is None or al<=0: continue
            # 手は手首の支点ごと動く: 元の位置で th 回してから、腕の回転で運ぶ
            P=hand_quad(s.hs,nm,s.m.Wr,s.rule.th)
            P=rotate(rotate(P,s.m.E,s.k.tf),s.m.S,s.k.tu)
            draw_hand(cv,s.hs,nm,P,mirror,al)
        P=s.m.deform(s.k.tu,s.k.tf,0.0); draw_arm(cv,s.m,P,mirror)
def mirror_pt(p): return np.array([2*CX-p[0],p[1]])
def solve_pair(L,R,TL,TR,n=240):
    for i in range(n):
        L.k.solve(TL); R.k.solve(TR)
        SR,eR,_=R.k.joints(); SL,eL,_=L.k.joints()
        for A,oS,oE in ((L,mirror_pt(SR),mirror_pt(eR)),(R,mirror_pt(SL),mirror_pt(eL))):
            prev=A.rule.name; A.rule.prev=prev if not hasattr(A.rule,'prev') else A.rule.prev
            before=A.rule.name; info=A.rule.update(A.k,oS,oE)
            if A.rule.name!=before: A.rule.prev=before
            A.info=info
