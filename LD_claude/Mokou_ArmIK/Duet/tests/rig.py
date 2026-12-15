import numpy as np, json, math
from PIL import Image
W,H=1728,2304
meta=json.load(open('/root/work/mokou/parts/meta.json'))
IMG={n:Image.open(f'/root/work/mokou/parts/{n}.png') for n in ['body','upper','fore','hand']}
def base_aff(n):
    s,tx,ty=meta['T'][n]; ox,oy=meta['origin'][n]
    # 部品画像の(u,v) -> C1座標: s*(u+ox)+tx
    return np.array([[s,0,s*ox+tx],[0,s,s*oy+ty],[0,0,1]],float)
def rot(c,a):
    ca,sa=math.cos(a),math.sin(a); cx,cy=c
    return np.array([[ca,-sa,cx-ca*cx+sa*cy],[sa,ca,cy-sa*cx-ca*cy],[0,0,1]],float)
def mirror(cx):
    return np.array([[-1,0,2*cx],[0,1,0],[0,0,1]],float)
def draw(canvas,n,M):
    im=IMG[n]; inv=np.linalg.inv(M)
    t=im.transform((W,H),Image.AFFINE,tuple(inv[:2].ravel()),resample=Image.BICUBIC)
    canvas.alpha_composite(t)
class Arm:
    def __init__(s,S=(718,695),E=(660,916),Wr=(566,1198),order=('hand','fore','upper'),pre=np.eye(3),limit_deg=None):
        s.S,s.E,s.W=np.array(S,float),np.array(E,float),np.array(Wr,float)
        s.L1=np.linalg.norm(s.E-s.S); s.L2=np.linalg.norm(s.W-s.E)
        s.a_u0=math.atan2(*(s.E-s.S)[::-1]); s.a_f0=math.atan2(*(s.W-s.E)[::-1])
        u,f=s.E-s.S,s.W-s.E; s.bend=np.sign(u[0]*f[1]-u[1]*f[0]) or 1.0
        s.order=order; s.pre=pre; s.reset()
    def reset(s): s.tu=0.0; s.tf=0.0; s.th=0.0; s.cur=s.bend; s.prev=s.bend; s.blend=1.0
    def wrist(s):
        a1=s.a_u0+s.tu; e=s.S+s.L1*np.array([math.cos(a1),math.sin(a1)])
        a2=s.a_f0+s.tu+s.tf; return e, e+s.L2*np.array([math.cos(a2),math.sin(a2)])
    # 肘の向き: 手首の目標が肩より下なら肘を外へ(前腕が体の側へ折れる)、上なら前腕を上へ折る。
    # 向きの切り替えは腕がほぼ伸びている時(内角 switch_deg 以上)だけ、blend_sec かけてなめらかに行う。
    switch_deg=160.0; blend_sec=0.15; min_frac=0.15; pref_margin=0.0
    soft_frac=0.04     # 伸び切りの手前を、腕の長さのこの割合だけかけてやわらかく止める(0で切る)
    max_deg_sec=600.0  # 肩と肘が1秒に回れる角度の上限(手が肩の上を通る時の急な振れを抑える)
    def pref(s,T):
        return 1.0 if T[1] < s.S[1]-s.pref_margin else -1.0
    def _angles(s,T,b):
        v=T-s.S; d=np.linalg.norm(v)
        dmin=max(abs(s.L1-s.L2),(s.L1+s.L2)*s.min_frac); dmax=(s.L1+s.L2)*(1-1e-4)
        reach=dmin<=d<=dmax
        soft=s.soft_frac*(s.L1+s.L2)
        if soft>0 and d>dmax-soft:
            ds=dmax-soft; d=ds+soft*(1-math.exp(-(d-ds)/soft))
        d=min(max(d,dmin),dmax)
        c=(s.L1**2+d**2-s.L2**2)/(2*s.L1*d); c=min(1,max(-1,c))
        a1=math.atan2(v[1],v[0]) - b*math.acos(c)
        e=s.S+s.L1*np.array([math.cos(a1),math.sin(a1)]); w=s.S+v/np.linalg.norm(v)*d
        a2=math.atan2(*(w-e)[::-1])
        tu=a1-s.a_u0; tf=(a2-a1)-(s.a_f0-s.a_u0)
        wrap=lambda x:(x+math.pi)%(2*math.pi)-math.pi
        return wrap(tu),wrap(tf),reach
    def interior(s):
        e,w=s.wrist(); u=e-s.S; f=w-e
        return math.degrees(math.acos(max(-1,min(1,np.dot(-u,f)/np.linalg.norm(u)/np.linalg.norm(f)))))
    def solve(s,T,dt=1/60):
        T=np.array(T,float)
        if np.linalg.norm(T-s.S)<1e-6: return False
        p=s.pref(T)
        if p!=s.cur and s.blend>=1 and s.interior()>=s.switch_deg:
            s.prev=s.cur; s.cur=p; s.blend=0.0
        if s.blend<1: s.blend=min(1.0,s.blend+dt/max(1e-6,s.blend_sec))
        tu1,tf1,reach=s._angles(T,s.cur)
        if s.blend<1:
            tu0,tf0,_=s._angles(T,s.prev); k=s.blend*s.blend*(3-2*s.blend)
            wrap=lambda x:(x+math.pi)%(2*math.pi)-math.pi
            tu1=tu0+wrap(tu1-tu0)*k; tf1=tf0+wrap(tf1-tf0)*k
        wrap=lambda x:(x+math.pi)%(2*math.pi)-math.pi
        lim=math.radians(s.max_deg_sec)*dt if s.max_deg_sec>0 else 1e9
        s.tu=s.tu+max(-lim,min(lim,wrap(tu1-s.tu))); s.tf=s.tf+max(-lim,min(lim,wrap(tf1-s.tf)))
        return reach
    def mats(s):
        Mu=s.pre@rot(s.S,s.tu); Mf=Mu@rot(s.E,s.tf); Mh=Mf@rot(s.W,s.th)
        return {'upper':Mu@base_aff('upper'),'fore':Mf@base_aff('fore'),'hand':Mh@base_aff('hand')}
def render(arms,bg=(0,255,0,255),body=True,size=None):
    c=Image.new('RGBA',(W,H),bg)
    if body: draw(c,'body',base_aff('body'))
    for a in arms:
        M=a.mats()
        for n in a.order: draw(c,n,M[n])
    return c

# 肘の奥を隠す: 前腕のうち、肘の支点より肩側(前腕の向きに沿って後ろ)を hide_from px から fade px かけて消す。
# 基準姿勢ではその所は上腕の下に隠れているので、見た目は変わらない。深く曲げた時に袖の中の前腕がはみ出すのを抑える。
def elbow_mask_img(arm, hide_from=0.0, fade=14.0):
    import numpy as np
    im=IMG['fore']; a=np.asarray(im).copy()
    M=base_aff('fore'); H,Wd=a.shape[:2]
    ys,xs=np.mgrid[0:H,0:Wd]
    X=M[0,0]*xs+M[0,2]; Y=M[1,1]*ys+M[1,2]          # 基準姿勢でのC1座標
    d=(arm.W-arm.E)/np.linalg.norm(arm.W-arm.E)
    t=(X-arm.E[0])*d[0]+(Y-arm.E[1])*d[1]           # 肘から手首向きの距離
    k=np.clip((t+hide_from)/fade+1,0,1)
    a[...,3]=(a[...,3]*k).astype(np.uint8)
    return Image.fromarray(a)
