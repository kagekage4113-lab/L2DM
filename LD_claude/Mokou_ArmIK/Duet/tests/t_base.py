import numpy as np, sys
sys.path.insert(0,'/root/work/mokou')
from rig import *
from PIL import ImageDraw
C=Image.open('/root/work/mokou/parts/C1_key.png')
for order in [('hand','fore','upper'),('upper','fore','hand'),('fore','hand','upper'),('hand','upper','fore')]:
    a=Arm(order=order); r=render([a],bg=(0,0,0,0))
    R=np.asarray(r).astype(float); Cn=np.asarray(C).astype(float)
    # 画面左の腕の範囲で比べる
    y0,y1,x0,x1=600,1260,480,800
    ra,ca=R[y0:y1,x0:x1,3]>128,Cn[y0:y1,x0:x1,3]>128
    iou=(ra&ca).sum()/(ra|ca).sum()
    both=ra&ca; diff=np.abs(R[y0:y1,x0:x1,:3]-Cn[y0:y1,x0:x1,:3])[both].mean()
    print(order,'IoU %.4f'%iou,'色差 %.1f'%diff)
