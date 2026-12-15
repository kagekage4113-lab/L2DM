import numpy as np, json
from PIL import Image
from scipy import ndimage
A=np.asarray(Image.open('parts/A01_key.png')); C=np.asarray(Image.open('parts/C1_key.png'))
m=A[...,3]>8; lab,k=ndimage.label(A[...,3]>128)
# 各部品は大きい連結成分 + その周り(半透明の縁)
boxes={'body':(375,423,497,1215),'upper':(1835,180,203,473),'fore':(1710,701,254,493),'hand':(1684,1250,116,266)}
T={'body':(1.3939,-5.6,-16.7),'upper':(0.6892,-661.2,514.0),'fore':(0.7277,-717.4,348.4),'hand':(0.7222,-705.8,271.0)}
ids={'body':2,'upper':1,'fore':3,'hand':4}
grow=ndimage.binary_dilation
parts={}
for n,(x,y,w,h) in boxes.items():
    own=grow(lab==ids[n],iterations=4)
    x0,y0,x1,y1=x-4,y-4,x+w+4,y+h+4
    p=A[y0:y1,x0:x1].copy(); p[...,3]=np.where(own[y0:y1,x0:x1],p[...,3],0)
    Image.fromarray(p).save(f'parts/{n}.png'); parts[n]=(x0,y0)
json.dump({'origin':parts,'T':T},open('parts/meta.json','w'),indent=1)
