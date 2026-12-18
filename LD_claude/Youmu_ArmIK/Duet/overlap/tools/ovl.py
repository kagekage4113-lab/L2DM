# 両腕と手を体の絵に重ね、重なった所の線と影(LDArmOverlapMath、mono)を入れて描く
import sys, os, json, math, subprocess; sys.path.insert(0,'/root/work/youmu/reach'); sys.path.insert(0,'/root/work/youmu/cs')
import numpy as np
from PIL import Image
import reach
CS='/root/work/youmu/cs'; Y='/root/work/youmu/wt/unity_test/Assets/LD/Youmu04'
OX,OY,CW,CH=150,0,1450,1750; CX=864.
def R2(v,a): c,s=math.cos(a),math.sin(a); return np.array([c*v[0]-s*v[1], s*v[0]+c*v[1]])
class Side:
    def __init__(s,side,layout_dir,hand_name):
        j=[float(v) for v in open(f'{CS}/joints_{side}.txt').read().split()]
        s.side=side; s.S=np.array(j[0:2]); s.E=np.array(j[2:4]); s.W=np.array(j[4:6])
        a,b=s.E-s.S,s.W-s.E; s.REST=-math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a@b))
        L=json.load(open(layout_dir+'/arm_layout.json')); h=[x for x in L['hands'] if x['name']==hand_name][0]
        s.hand=Image.open(layout_dir+'/'+h['file']).convert('RGBA'); s.hxy=(h['x'],h['y'])
    def M(s,u,p1,k):
        ur=math.radians(u); fr=math.radians(s.REST-p1); E2=s.S+k*R2(s.E-s.S,ur); W2=E2+R2(s.W-s.E,ur+fr)
        A=math.radians(u+s.REST-p1); c,sn=math.cos(-A),math.sin(-A); tx,ty=-(W2[0]-OX),-(W2[1]-OY)
        return (c,-sn,c*tx-sn*ty+s.W[0]-s.hxy[0], sn,c,sn*tx+c*ty+s.W[1]-s.hxy[1])
    def hand_img(s,u,p1,k,mirror):
        im=s.hand.transform((CW,CH),Image.AFFINE,s.M(u,p1,k),resample=Image.BILINEAR)
        f=Image.new('RGBA',(1728,2304)); f.alpha_composite(im,(OX,OY))
        return f.transpose(Image.FLIP_LEFT_RIGHT) if mirror else f
def run(poses,hand,env,sides=None):
    """poses: [(uL,fL,kL,uR,fR,kR)]、hand: (L の手の名前, R の手の名前) → [(R 層, L 層, R 手, L 手)] 全体の絵の大きさ"""
    L=Side('L',Y+'/Arms/L',hand[0]); R=Side('R',Y+'/Arms/R',hand[1])
    hl=[]
    for p in poses:
        for sd,(u,f,k) in ((L,p[0:3]),(R,p[3:6])):
            fn=f'/tmp/ovl_h{sd.side}.bin'; np.array(sd.hand)[...,3].astype(np.uint8).tofile(fn)
            m=sd.M(u,f,k); hl.append(f"{fn} {sd.hand.size[0]} {sd.hand.size[1]} "+' '.join(f'{v:.6f}' for v in m)+f" 1 {127 if sd.side=='L' else 124}")
    open('/tmp/ovl_hands.txt','w').write('\n'.join(hl)+'\n')
    open('/tmp/ovl_p.txt','w').write('\n'.join(' '.join(str(float(v)) for v in p) for p in poses)+'\n')
    e={k:v for k,v in os.environ.items() if k not in ('HINGE','SEAM','SEAMLINE','TH','WF','WCAP','FSU','FFS','BILINEAR','LW','LS','SO','SR','SH','OFF','SOFT','DIR','FADE')}
    e.update(SEAM='3',SEAMLINE='1',TH='0',WF='1',WCAP='8',BILINEAR='1',HINGE='1,1,3,2'); e.update({k:str(v) for k,v in env.items()})
    r=subprocess.run(['mono',CS+'/ovl.exe',f'{CS}/alpha_L.bin',f'{CS}/joints_L.txt',f'{CS}/rgba_L.bin',f'{CS}/alpha_R.bin',f'{CS}/joints_R.txt',f'{CS}/rgba_R.bin','/tmp/ovl_p.txt','/tmp/ovl_hands.txt',str(CX),str(OX),str(OY),str(CW),str(CH),'/tmp/ovl_o.bin'],env=e,capture_output=True,text=True)
    if r.returncode: print(r.stderr); raise SystemExit(1)
    run.log=r.stderr
    raw=np.fromfile('/tmp/ovl_o.bin',np.uint8); per=CW*CH*4; out=[]
    for i,p in enumerate(poses):
        lay=[]
        for j in range(2):
            a=raw[(2*i+j)*per:(2*i+j+1)*per].reshape(CH,CW,4); f=Image.new('RGBA',(1728,2304)); f.alpha_composite(Image.fromarray(a.copy(),'RGBA'),(OX,OY)); lay.append(f)
        out.append((lay[0],lay[1],R.hand_img(*p[3:6],True),L.hand_img(*p[0:3],False)))
    return out
_body=None; _over=None
def scene(layers):
    global _body,_over
    if _body is None: _body=reach.layer(0,124).convert('RGBA'); _over=reach.layer(129,10**6).convert('RGBA')
    c=_body.copy(); rl,ll,rh,lh=layers
    for x in (rh,rl,lh,ll): c.alpha_composite(x)
    c.alpha_composite(_over); bg=Image.new('RGBA',c.size,(205,225,245,255)); bg.alpha_composite(c); return bg
