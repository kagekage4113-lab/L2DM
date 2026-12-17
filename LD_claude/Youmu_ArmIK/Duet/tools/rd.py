import numpy as np, subprocess, os
def run(side, poses, tag='x', legacy=False):
    pf=f'/tmp/poses_{tag}_{side}.txt'; open(pf,'w').write('\n'.join(' '.join(repr(float(v)) for v in p) for p in poses)+'\n')
    of=f'/tmp/out_{tag}_{side}.bin'
    subprocess.run(['mono','/root/work/youmu/cs/'+('elbow_legacy.exe' if legacy else 'elbow.exe'),f'/root/work/youmu/cs/alpha_{side}.bin',f'/root/work/youmu/cs/joints_{side}.txt',pf,of,f'/root/work/youmu/cs/rgba_{side}.bin']+(['legacy'] if legacy else []),check=True,capture_output=True)
    b=open(of,'rb').read(); o=0
    def take(dt,c):
        nonlocal o; a=np.frombuffer(b,dt,c,o); o+=a.nbytes; return a
    n,nt=take('<i4',2); rest,hw=take('<f4',2)
    T=take('<i4',nt*3).reshape(-1,3); x=take('<f4',n); y=take('<f4',n); ws=take('<f4',n); we=take('<f4',n)
    m=take('<i4',1)[0]; P=[]
    for k in range(m):
        px=take('<f4',n); py=take('<f4',n); g=take('u1',n); us=float(take('<f4',1)[0]); P.append((px,py,g,us))
    det=None if legacy else take('<f4',n)
    return dict(n=n,T=T,x=x,y=y,ws=ws,we=we,rest=float(rest),hw=float(hw),P=P,det=det)
def area(x,y,T):
    a,b,c=T[:,0],T[:,1],T[:,2]
    return (x[b]-x[a])*(y[c]-y[a])-(x[c]-x[a])*(y[b]-y[a])
