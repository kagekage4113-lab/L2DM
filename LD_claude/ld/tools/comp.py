import json, sys, numpy as np, cv2
from PIL import Image
d=sys.argv[1]; L=lambda n: np.asarray(Image.open(d+'/out/layers/'+n+'.png').convert('RGBA')).astype(np.float32)/255
lay=json.load(open(d+'/out/unity/Layout/rough_layout.json',encoding='utf-8'))
items=sorted(lay['items'], key=lambda i:i.get('order',0))
rig=json.load(open(d+'/out/unity/Layout/ld_rig.json',encoding='utf-8'))
SREC={x['name']:x['receiver'] for x in rig.get('shadows',[])}
def comp(skip=(), shift={}):
    c=None
    for it in items:
        n=it['name']
        if n in skip: continue
        try: x=L('mouth_closed' if n=='mouth' else n)
        except Exception: continue
        if c is None: c=np.zeros(x.shape[:2]+(3,),np.float32); c[:]=(1,0,1)
        if n in shift: x=cv2.warpAffine(x,np.float32([[1,0,shift[n][0]],[0,1,shift[n][1]]]),(x.shape[1],x.shape[0]))
        if n in SREC:
            a=x[...,3:]*L(SREC[n])[...,3:]; c=c*(1-a*(1-x[...,:3])); continue
        c=c*(1-x[...,3:])+x[...,:3]*x[...,3:]
    return c
if __name__=='__main__':
    print([(i['name'],i.get('order')) for i in items])
