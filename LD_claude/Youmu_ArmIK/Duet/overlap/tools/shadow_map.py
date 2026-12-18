import sys; sys.path.insert(0,'/root/work/youmu/ovl'); from ovl import *
import numpy as np
RR=Side('R',Y+'/Arms/R','original').REST
P=[(-40,133,.63, 0,RR,1), (-40,124,1,-35,114,1)]
SH=dict(LW=0,SO=.4,SR=.3,SH=.35,OFF=float(sys.argv[1]),SOFT=float(sys.argv[2]))
boxes=[(750,590,960,860),(760,780,1030,1000)]
out=[]
for k,(p,h) in enumerate([(P[:1],('rest','original')),(P[1:],('rest','rest'))]):
    a=np.asarray(scene(run(p,h,dict(LW=0,SO=0,SR=0,SH=0))[0]).convert('RGB')).astype(float)
    b=np.asarray(scene(run(p,h,SH)[0]).convert('RGB')).astype(float)
    d=(a-b).mean(2); print(k,'max dark',d.max(),'pixels>3',(d>3).sum(),'lighter',(d<-1).sum())
    x0,y0,x1,y1=boxes[k]; dd=d[y0:y1,x0:x1]
    im=Image.fromarray(np.clip(255-dd*6,0,255).astype(np.uint8)).resize(((x1-x0)*2,(y1-y0)*2))
    out.append(im)
W=Image.new('L',(sum(i.width for i in out)+10,max(i.height for i in out)),255)
W.paste(out[0],(0,0)); W.paste(out[1],(out[0].width+10,0)); W.save(sys.argv[3])
