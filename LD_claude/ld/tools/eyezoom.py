# Unity と同じく、拡大した画面の1画素ごとにシェーダーを計算して目を描く(開き目)。かくかく確認用
import json,sys,numpy as np,cv2
from PIL import Image
def run(d,out,S=6,gaze=None,mask=True):
    face=json.load(open(d+'/out/unity/Layout/ld_face.json',encoding='utf-8'))
    lay=json.load(open(d+'/out/unity/Layout/rough_layout.json',encoding='utf-8'))
    pos={i['name']:(i['x'],i['y']) for i in lay['items']}
    L=lambda n: np.asarray(Image.open(d+'/out/unity/Parts/'+n+'.png').convert('RGBA')).astype(np.float32)/255
    fb=L('face_base'); fx,fy=pos['face_base']; tiles=[]
    for e in face['eyes']:
        x0,y0,w,h=e['x'],e['y'],e['w'],e['h']
        py,px=np.mgrid[0:h*S,0:w*S].astype(np.float32)/S+.5/S
        sm=lambda img: cv2.remap(img,px-.5,py-.5,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0)
        can=sm(np.ascontiguousarray(fb[y0-fy:y0-fy+h,x0-fx:x0-fx+w,:3]))
        xs=np.arange(w)+.5
        u=np.interp(px,xs,e['up']); lo=np.interp(px,xs,e['lo'])
        sat=lambda v:np.clip(v,0,1)
        for k,mode in (('white',0),('iris',1),('lower',3),('crease',4),('lash',2)):
            if k not in e['layers']: continue
            img=L(f"eye_{k}_{e['name']}")
            if mode==1:
                g=0 if gaze is None else (e['gazeMinX'] if gaze=='min' else e['gazeMaxX'])
                img=np.roll(img,g,1)
                if mask: img=img.copy(); img[...,3]*=L(f"eye_white_{e['name']}")[...,3]
            s=sm(img)
            if mode in (0,1): s[...,3]*=sat(py-u+.5)*sat(lo-py+.5)
            can=can*(1-s[...,3:])+s[...,:3]*s[...,3:]
        tiles.append(can)
    hh=max(t.shape[0] for t in tiles)
    im=np.concatenate([np.pad(t,((0,hh-t.shape[0]),(0,8),(0,0)),constant_values=1) for t in tiles],1)
    Image.fromarray((np.clip(im,0,1)*255).astype(np.uint8)).save(out)
if __name__=='__main__': run(sys.argv[1],sys.argv[2],gaze=(sys.argv[3] if len(sys.argv)>3 else None),mask=(len(sys.argv)<5))
