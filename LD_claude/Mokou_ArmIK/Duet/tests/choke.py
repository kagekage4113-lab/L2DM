import numpy as np, sys
from PIL import Image
from scipy import ndimage
# 部品の縁の明るい筋(緑抜きの残り)を消す: アルファを1px内側へ寄せる
px=float(sys.argv[1]) if len(sys.argv)>1 else 1
for n in ['body','upper','fore','hand']:
    src=f'/root/work/mokou/parts/{n}.png'
    p=np.asarray(Image.open(src)).copy()
    a=p[...,3].astype(float)/255
    inside=ndimage.distance_transform_edt(a>0.5)   # 不透明側の縁からの距離
    na=np.clip((inside-px)/1.0,0,1)*np.clip(a*1.0,0,1)
    na=np.where(inside>px+1, a, na)
    p[...,3]=(na*255).astype(np.uint8)
    Image.fromarray(p).save(f'/root/work/mokou/parts/{n}_c.png')
