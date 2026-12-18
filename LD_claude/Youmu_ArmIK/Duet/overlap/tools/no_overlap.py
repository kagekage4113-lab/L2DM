import sys; sys.path.insert(0,'/root/work/youmu/ovl'); from ovl import *
import numpy as np
L_=Side('L',Y+'/Arms/L','original'); R_=Side('R',Y+'/Arms/R','original')
SH=dict(SO=.4,SR=.3,SH=.35,OFF=.15,SOFT=.3)
# 1) 何も重ならない姿勢: 基準姿勢・腕を横へ
P=[(0,L_.REST,1,0,R_.REST,1),(40,L_.REST,1,40,R_.REST,1),(-20,L_.REST-30,1,-20,R_.REST-30,1)]
a=run(P,('original','original'),dict(LW=0,SO=0,SR=0,SH=0)); b=run(P,('original','original'),SH)
for i in range(len(P)):
    A=np.asarray(scene(a[i]).convert('RGB')).astype(int); B=np.asarray(scene(b[i]).convert('RGB')).astype(int)
    print('pose',P[i][:3],'changed px',(np.abs(A-B).max(2)>0).sum())
# 2) 腕組みの全体
c=run([(-40,124,1,-35,114,1)],('rest','rest'),dict(LW=0,SO=0,SR=0,SH=0))[0]; d=run([(-40,124,1,-35,114,1)],('rest','rest'),SH)[0]
box=(500,500,1250,1150)
W=Image.new('RGB',(1500,650)); W.paste(scene(c).crop(box).convert('RGB'),(0,0)); W.paste(scene(d).crop(box).convert('RGB'),(750,0)); W.save('/tmp/ovl_t4.png')
