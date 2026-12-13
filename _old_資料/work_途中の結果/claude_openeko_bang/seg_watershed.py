import numpy as np, cv2, json
from PIL import Image
from skimage.segmentation import watershed
from scipy import ndimage as ndi
P='/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png'
im=np.array(Image.open(P).convert('RGBA')); rgb=im[...,:3].astype(np.float32); al=im[...,3]
lum=(0.299*rgb[...,0]+0.587*rgb[...,1]+0.114*rgb[...,2])
x0,y0,x1,y1=560,80,780,345
R=(slice(y0,y1),slice(x0,x1))
# skin = bright & warm ; hair = rest (opaque)
skin=(lum>165)&(rgb[...,0]>rgb[...,2]+6)&(al>0)
skin=ndi.binary_opening(skin,iterations=1)
hair=(al>0)&~skin
# keep dark+purple highlight; remove ear/others by ROI only
hair_r=hair[R]
k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9))
bh=cv2.morphologyEx(lum.astype(np.uint8),cv2.MORPH_BLACKHAT,k).astype(np.float32)
elev=cv2.GaussianBlur(bh,(0,0),0.8)[R]
seeds=json.load(open('seeds.json')); names=[n for n in seeds if n!='skin']
mk=np.zeros(hair_r.shape,np.int32)
for i,n in enumerate(names,1):
    for (x,y) in seeds[n]: cv2.circle(mk,(x-x0,y-y0),3,i,-1)
mk[~hair_r]=0
lab=watershed(elev,mk,mask=hair_r)
out=np.zeros(lum.shape,np.int32); out[R]=lab
np.save('lab.npy',out); json.dump(names,open('names.json','w')); np.save('skin.npy',skin)
S=6
cols={'central':(255,0,0),'left':(0,200,0),'right':(0,120,255),'other':(150,0,200)}
g=np.clip((rgb/255)**0.4,0,1); a3=(al/255.)[...,None]; base=((g*a3+0.8*(1-a3))*255).astype(np.uint8)
ov=base.copy()
for i,n in enumerate(names,1):
    m=out==i; c=np.array(cols.get(n,(255,255,255))); ov[m]=(0.5*ov[m]+0.5*c).astype(np.uint8)
Image.fromarray(ov).crop((600,90,760,340)).resize((160*S,250*S),Image.NEAREST).save('ov2.png')
print({n:int((out==i).sum()) for i,n in enumerate(names,1)})
