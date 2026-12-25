"""オペねこ全身の顔の土台に、作り直した顔の土台(鼻を守る直しで組んだ写し)の鼻の帯だけを移す。ほかの所は今のまま。"""
import json, numpy as np, cv2, sys
from PIL import Image
sys.path.insert(0,'/root/work/youmu/wt/ld'); import ldlib as L
R='/root/work/youmu/wt'; NEW='/tmp/OFN/out/unity'
def lay_of(U): 
    lay=json.load(open(U+'/Layout/rough_layout.json')); return lay, {i['name']:i for i in lay['items']}
lay,it=lay_of(NEW); W,H=lay['canvasW'],lay['canvasH']
def placed(U,name):
    _,I=lay_of(U); i=I[name]; a=np.array(Image.open(U+'/Parts/'+i['png']+'.png').convert('RGBA')).astype(np.float32)/255
    o=np.zeros((H,W,4),np.float32); o[i['y']:i['y']+a.shape[0],i['x']:i['x']+a.shape[1]]=a; return o,i,a.shape
new,_,_=placed(NEW,'face_base')
eb=max(float(np.nonzero(placed(NEW,n)[0][...,3]>.3)[0].max()) for n in ('eye_white_L','eye_white_R'))
ml=json.load(open('/root/work/mouthfix/log.json'))['new']; fw=np.ptp(np.nonzero(new[...,3]>.5)[1])
ncx=(ml['x0']+ml['x1'])/2; zone=np.zeros((H,W),np.uint8); zone[int(eb):int(min(ml['yl'],ml['yr'])-2), int(ncx-.12*fw):int(ncx+.12*fw)+1]=1
zone=cv2.dilate(zone,np.ones((9,9),np.uint8)).astype(np.float32); w=cv2.GaussianBlur(zone,(0,0),2)*zone
print('鼻の帯', int(eb), int(min(ml['yl'],ml['yr'])-2), int(ncx-.12*fw), int(ncx+.12*fw))
def fix(U):
    cur,i,sh=placed(U,'face_base'); diff=np.abs(cur-new).max(-1)
    m=w*np.clip(cv2.GaussianBlur((diff>.01).astype(np.float32),(0,0),1.5)*2,0,1)
    out=cur*(1-m[...,None])+new*m[...,None]
    crop=out[i['y']:i['y']+sh[0],i['x']:i['x']+sh[1]]; L.save_rgba(crop,U+'/Parts/'+i['png']+'.png'); print('直した',U,'変えた画素',int((m>.02).sum()))
    return out
for U in (R+'/chars/OpenekoFull/out/unity', R+'/unity_test/Assets/LD/OpenekoFull', R+'/unity_test/Assets/LD/OpenekoFull_Nod'): fix(U)
# layers は画面の大きさの絵
p=R+'/chars/OpenekoFull/out/layers/face_base.png'; cur=np.array(Image.open(p).convert('RGBA')).astype(np.float32)/255
diff=np.abs(cur-new).max(-1); m=w*np.clip(cv2.GaussianBlur((diff>.01).astype(np.float32),(0,0),1.5)*2,0,1)
L.save_rgba(cur*(1-m[...,None])+new*m[...,None],p); print('直した layers 変えた画素',int((m>.02).sum()))
