# 腕を動かせる範囲で動かした時、元の絵では腕(と手)に隠れていて新しく見える所を洗い出す(汎用: 腕の絵・体の絵・関節の位置だけを使う)
import sys, os, json, math, subprocess
import numpy as np
from PIL import Image
CS='/root/work/youmu/cs'
OX,OY,CW,CH=150,0,1450,1750
def raster(side,poses,env):
    e={k:v for k,v in os.environ.items() if k not in ('HINGE','SEAM','SEAMLINE','TH','WF','WCAP','FSU','FFS','BILINEAR')}
    e.update(HINGE='1,1,3,2',SEAM='3',SEAMLINE='1',TH='0',WF='1',WCAP='8',BILINEAR='1'); e.update(env)
    pf='/tmp/ex_p.txt'; open(pf,'w').write(''.join(' '.join(str(float(v)) for v in (u,p,1,.35,0,.8,1,.5,.5,1))+'\n' for u,p in poses))
    subprocess.run(['mono',CS+'/raster.exe',f'{CS}/alpha_{side}.bin',f'{CS}/joints_{side}.txt',pf,f'{CS}/rgba_{side}.bin','/tmp/ex_o.bin',str(OX),str(OY),str(CW),str(CH)],check=True,env=e)
    per=CW*CH*13; raw=np.fromfile('/tmp/ex_o.bin',np.uint8); out=[]
    for k in range(len(poses)): out.append(raw[k*per:k*per+CW*CH*4].reshape(CH,CW,4)[...,3]/255.)
    os.remove('/tmp/ex_o.bin'); return out
def R2(v,a): c,s=math.cos(a),math.sin(a); return np.array([c*v[0]-s*v[1], s*v[0]+c*v[1]])
class Arm:
    def __init__(s,side,hand_png,hand_xy):
        j=[float(v) for v in open(f'{CS}/joints_{side}.txt').read().split()]
        s.side=side; s.S=np.array(j[0:2]); s.E=np.array(j[2:4]); s.W=np.array(j[4:6])
        a,b=s.E-s.S,s.W-s.E; s.REST=-math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a@b))
        s.hand=Image.open(hand_png).convert('RGBA'); s.hxy=hand_xy
    def hand_alpha(s,u,p1,k=1.):
        ur=math.radians(u); fr=math.radians(s.REST-p1); E2=s.S+k*R2(s.E-s.S,ur); W2=E2+R2(s.W-s.E,ur+fr)
        A=math.radians(u+s.REST-p1); c,sn=math.cos(-A),math.sin(-A)
        # 出力の点 q → 手の絵の点: 手首を原点に戻して逆回転し、元の手首の位置へ
        tx,ty=-(W2[0]-OX),-(W2[1]-OY)
        M=(c,-sn,c*tx-sn*ty+s.W[0]-s.hxy[0], sn,c,sn*tx+c*ty+s.W[1]-s.hxy[1])
        return np.array(s.hand.transform((CW,CH),Image.AFFINE,M,resample=Image.BILINEAR))[...,3]/255.
def sweep(arm,kdepth=None):
    poses=[(u,p) for u in range(-40,101,10) for p in range(0,136,15)]
    rest=np.maximum(raster(arm.side,[(0,arm.REST)],{})[0],arm.hand_alpha(0,arm.REST))>.5
    cnt=np.zeros((CH,CW),np.int32); n=0
    for env,ps in (({},poses),)+((({'FSU':str(kdepth)},[(u,p) for u in (-40,-30,-20) for p in range(60,136,15)]),) if kdepth else ()):
        k=float(env.get('FSU',1))
        for b in range(0,len(ps),12):
            bat=ps[b:b+12]; al=raster(arm.side,bat,env)
            for (u,p),a in zip(bat,al):
                kk=1-(1-k)*min(max(-u/20,0),1)   # LDArmIK と同じ: 肩を寄せた時だけ上腕を短く
                if kk!=k: a=raster(arm.side,[(u,p)],{'FSU':str(kk)} if kk<1 else {})[0]
                cov=np.maximum(a,arm.hand_alpha(u,p,kk))>.5
                cnt+=rest&~cov; n+=1
    return rest,cnt,n
def classify(rest,cnt,n,below,torso):
    """below: 腕より奥の層を重ねた RGBA(CH,CW,4)。torso: 体の形(穴かどうかを決める行ごとの範囲に使う α)"""
    ex=cnt>0; B=below[...,3]/255.
    span=np.zeros_like(ex)
    for y in range(CH):
        xs=np.nonzero(torso[y]>.5)[0]
        if len(xs): span[y,xs[0]:xs[-1]+1]=True
    hole=ex&(B<.5)&span
    drawn=ex&(B>=.5)
    return dict(exposed=ex,hole=hole,drawn=drawn,outside=ex&(B<.5)&~span)
