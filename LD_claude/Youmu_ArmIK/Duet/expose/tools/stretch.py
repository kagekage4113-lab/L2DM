# 姿勢ごとの網目の伸び(三角形が一番伸びた向きの倍率)。汎用: 腕の絵と関節の位置だけ
import sys, os, subprocess, numpy as np
sys.path.insert(0,'/root/work/youmu/expose'); from expose import CS
def run(side,poses):
    e={k:v for k,v in os.environ.items() if k not in ('HINGE','SEAM','SEAMLINE','TH','WF','WCAP','FSU','FFS','BILINEAR')}
    e.update(HINGE='1,1,3,2',SEAM='3',SEAMLINE='1',TH='0',WF='1',WCAP='8',BILINEAR='1')
    out=None; cx=cy=None
    for u,p,kk in poses:
        ee=dict(e); 
        if kk<1: ee['FSU']=str(kk)
        open('/tmp/st_p.txt','w').write(' '.join(str(float(v)) for v in (u,p,1,.35,0,.8,1,.5,.5,1))+'\n')
        subprocess.run(['mono',CS+'/stretch.exe',f'{CS}/alpha_{side}.bin',f'{CS}/joints_{side}.txt','/tmp/st_p.txt',f'{CS}/rgba_{side}.bin','/tmp/st_o.bin'],check=True,env=ee)
        raw=open('/tmp/st_o.bin','rb').read(); n=int(np.frombuffer(raw[:4],np.int32)[0]); f=np.frombuffer(raw[4:],np.float32)
        cx,cy,s=f[:n],f[n:2*n],f[2*n:3*n]
        out=np.stack([s]) if out is None else np.vstack([out,s])
    return cx,cy,out
if __name__=='__main__':
    side=sys.argv[1]; k=float(sys.argv[2]); exec(open('/root/work/youmu/expose/_rest.py').read()) if False else None
    import math
    j=[float(v) for v in open(f'{CS}/joints_{side}.txt').read().split()]
    S,E,W=np.array(j[0:2]),np.array(j[2:4]),np.array(j[4:6]); a,b=E-S,W-E; REST=-math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a@b))
    ps=[(u,p,1.) for u in range(-40,101,10) for p in range(0,136,15)]+[(u,p,1-(1-k)*min(max(-u/20,0),1)) for u in (-40,-30,-20) for p in range(60,136,15)]
    cx,cy,s=run(side,ps)
    np.savez_compressed(f'/root/work/youmu/expose/stretch_{side}.npz',cx=cx,cy=cy,s=s,poses=np.array(ps),S=S,E=E,W=W)
    mx=s.max(0); flip=(s<0).sum()
    print(side,'tris',len(cx),'flips',int(flip),'max',float(mx.max()),'>1.3',int((mx>1.3).sum()),'>1.6',int((mx>1.6).sum()),'>2',int((mx>2).sum()))
    i=np.argsort(-mx)[:8]
    for t in i:
        pi=int(np.argmax(s[:,t])); print('  tri',t,'at',round(float(cx[t])),round(float(cy[t])),'x',round(float(mx[t]),2),'pose',ps[pi])
