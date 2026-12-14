"""Measure perturbation recovery on existing LD builds without changing them."""
from pathlib import Path
from types import SimpleNamespace
import argparse, csv, sys
import cv2
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ldanchor as A

def sample(d):
    ref=Image.open(d/'source'/'立ち絵.png').convert('RGBA')
    layers=d/'out'/'layers'
    face=Image.open(layers/'face_base.png').convert('RGBA').getchannel('A')
    if face.size!=ref.size or not face.getbbox():
        raise ValueError('元絵と顔のサイズ・範囲を確認してください')
    x,y,r,b=face.getbbox()
    w,h=r-x,b-y
    roi=(max(0,x-w//3),max(0,y-h//6),min(ref.width,r+w//3),min(ref.height,b+h//6))
    def get(k,s):
        p=layers/f'eye_{k}_{s}.png'
        if k=='lower' and not p.exists():return None
        with Image.open(p) as img:
            if img.size!=ref.size:raise ValueError(p.name)
            return np.asarray(img.convert('RGBA').crop(roi),'f')/255
    return SimpleNamespace(rgba=np.asarray(ref.crop(roi),'f')/255),np.asarray(face.crop(roi),'f')/255, {s: [get(k,s) for k in ('lash','iris','lower')] for s in 'LR'}

def dice(a,b):
    if a is None or b is None:return ''
    x,y=a[...,3],b[...,3]
    if x.sum()+y.sum()==0:return ''
    return round(float(200*np.minimum(x,y).sum()/(x.sum()+y.sum())),1)

def perturb(a,dx,dy,scale=1.,angle=0):
    if a is None:return None
    y,x=np.where(a[...,3]>.2)
    if not len(x):return a
    m=cv2.getRotationMatrix2D((float(x.mean()),float(y.mean())),angle,scale)
    m[:,2]+=(dx,dy)
    return cv2.warpAffine(a,m,(a.shape[1],a.shape[0]))

def rows(d):
    ref,f,eyes=sample(d)
    for sd,(l,i,q) in eyes.items():
        other=eyes['R' if sd=='L' else 'L'][1]
        u,v,_,info=A.place(ref,f,i,other,l,q,sd)
        width=np.ptp(np.where(l[...,3]>.24)[1])+1
        for label,x,y,scale,angle in [('normal',0,0,1.,0),('down',.12,.17,1.,0),('up',-.16,-.13,1.,0),('large',.14,.12,1.16,8),('small',-.13,-.15,.86,-8)]:
            dx,dy=round(x*width),round(y*width)
            test=perturb(l,dx,dy,scale,angle)
            low=perturb(q,dx,dy)
            a,b,_,rec=A.place(ref,f,i,other,test,low,sd)
            yield [d.name,sd,label,dice(test,l),dice(a,l),dice(a,u),rec.get('upper',{}).get('status',rec.get('status')),dice(low,q),dice(b,q),rec.get('lower',{}).get('status','-'),rec.get('iris',{}).get('shift','')]

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('chars',type=Path)
    ap.add_argument('--output',type=Path,required=True,help='new CSV file')
    args=ap.parse_args()
    data=[]
    for d in sorted(args.chars.iterdir()):
        if not d.is_dir():continue
        try: data.extend(list(rows(d)))
        except (OSError,ValueError) as e:print('skip',d.name,e,file=sys.stderr)
    if not data:raise SystemExit('No usable built eyes')
    with args.output.open('x',encoding='utf-8-sig',newline='') as file:
        writer=csv.writer(file)
        writer.writerow(['name','side','case','before','after','vs_normal_fit','upper','lower_before','lower_after','lower','pupil_shift'])
        writer.writerows(data)
    print('rows',len(data))

if __name__=='__main__':main()
