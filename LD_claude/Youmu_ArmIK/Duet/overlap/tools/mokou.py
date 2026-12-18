import sys,os,subprocess,numpy as np; from PIL import Image
CS='/root/work/youmu/cs'; OX,OY,CW,CH=150,0,1450,1750
open('/tmp/ovm_p.txt','w').write('-40 133 0.63 0 -9.5 1\n-30 120 1 0 -9.5 1\n')
open('/tmp/ovm_h.txt','w').write('-\n'*4)
def go(env,fn):
    e=dict(os.environ); e.update(SEAM='3',SEAMLINE='1',TH='0',WF='1',WCAP='8',BILINEAR='1',HINGE='1,1,3,2'); e.update(env)
    r=subprocess.run(['mono',CS+'/ovl.exe',f'{CS}/alpha_M.bin',f'{CS}/joints_M.txt',f'{CS}/rgba_M.bin',f'{CS}/alpha_R.bin',f'{CS}/joints_R.txt',f'{CS}/rgba_R.bin','/tmp/ovm_p.txt','/tmp/ovm_h.txt','864',str(OX),str(OY),str(CW),str(CH),fn],env=e,capture_output=True,text=True)
    print(r.stderr[-600:]); return np.fromfile(fn,np.uint8).reshape(-1,CH,CW,4)
a=go(dict(LW='0',SO='0',SR='0',SH='0'),'/tmp/ovm_a.bin'); b=go(dict(SO='.4',SR='.3',SH='.35',OFF='.15',SOFT='.3'),'/tmp/ovm_b.bin')
ims=[]
for k in (1,3):
    for arr in (a,b):
        bg=Image.new('RGBA',(CW,CH),(205,225,245,255)); bg.alpha_composite(Image.fromarray(arr[k].copy(),'RGBA')); ims.append(bg)
ys,xs=np.nonzero(a[1][...,3]); x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max()
W=Image.new('RGB',(4*(x1-x0+10),y1-y0))
for i,im in enumerate(ims): W.paste(im.crop((x0,y0,x1,y1)).convert('RGB'),(i*(x1-x0+10),0))
W.save('/tmp/ovm.png'); print(W.size)
