import numpy as np, subprocess, json
from scipy import ndimage as ndi
CW,CH=900,850
def origin(side):
    j=[float(v) for v in open(f'/root/work/youmu/cs/joints_{side}.txt').read().split()]
    return j[0]-450,j[1]-250
def render(side,poses,tag='r',legacy=False):
    pf=f'/tmp/rp_{tag}_{side}.txt'; open(pf,'w').write('\n'.join(' '.join(repr(float(v)) for v in p) for p in poses)+'\n')
    of=f'/tmp/ro_{tag}_{side}.bin'; ox,oy=origin(side)
    subprocess.run(['mono','/root/work/youmu/cs/'+('raster_legacy.exe' if legacy else 'raster.exe'),f'/root/work/youmu/cs/alpha_{side}.bin',f'/root/work/youmu/cs/joints_{side}.txt',pf,f'/root/work/youmu/cs/rgba_{side}.bin',of,str(ox),str(oy),str(CW),str(CH)]+(['legacy'] if legacy else []),check=True)
    b=np.fromfile(of,np.uint8); per=CW*CH*4+CW*CH+CW*CH*8; out=[]
    for k in range(len(poses)):
        c=b[k*per:(k+1)*per]
        img=c[:CW*CH*4].reshape(CH,CW,4); cnt=c[CW*CH*4:CW*CH*5].reshape(CH,CW)
        fl=c[CW*CH*5:].view('<i4').reshape(2,CH,CW)
        out.append(dict(img=img,cnt=cnt,first=fl[0],last=fl[1]))
    return out
