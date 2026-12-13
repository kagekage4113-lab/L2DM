import numpy as np, cv2, json, os
from PIL import Image
OUT='/mnt/user-data/outputs/claude_openeko_bang'
L=lambda n: np.array(Image.open(os.path.join(OUT,n)).convert('RGBA')).astype(np.float32)
ref=L('/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png') if False else np.array(Image.open('/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png').convert('RGBA')).astype(np.float32)
layers=[L('forehead_underlay_full.png'),L('hair_underlay_full.png'),L('rest_without_lock_full.png'),L('bang_center_full.png')]
H,W=ref.shape[:2]
def over(dst,src):
    a=src[...,3:4]/255; da=dst[...,3:4]/255
    oa=a+da*(1-a)
    oc=(src[...,:3]*a+dst[...,:3]*da*(1-a))/np.maximum(oa,1e-6)
    return np.dstack([oc,oa*255])
def shift(img,dx,dy,ang=0,piv=(668,170)):
    M=cv2.getRotationMatrix2D(piv,-ang,1.0); M[0,2]+=dx; M[1,2]+=dy
    return cv2.warpAffine(img,M,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=(0,0,0,0))
def comp(dx=0,dy=0,ang=0):
    c=np.zeros((H,W,4),np.float32)
    for i,l in enumerate(layers):
        c=over(c,shift(l,dx,dy,ang) if i==3 else l)
    return c
fig=(ref[...,3]>0)
res={}
c0=comp()
d=np.abs(c0[...,:3]-ref[...,:3]).max(2)
reg=np.zeros((H,W),bool); reg[90:340,590:760]=True
res['rest_diff_gt8_px_in_roi']=int(((d>8)&fig&reg).sum()); res['rest_diff_max']=float(d[fig&reg].max())
res['rest_roi_px']=int((fig&reg).sum()); res['rest_alpha_lt250_px']=int(((c0[...,3]<250)&fig&reg).sum())
tests={'right7_up4':(7,-4,0),'left7_down4':(-7,4,0),'right12_down8':(12,8,0),'left12_up8':(-12,-8,0),'rot+6':(0,0,6),'rot-6':(0,0,-6)}
for k,(dx,dy,a) in tests.items():
    c=comp(dx,dy,a)
    holes=((c[...,3]<250)&fig&reg).sum()
    # 肌色混入: 動かした束の縁(アルファ0.05-0.95)の画素のうち肌色に近いもの
    ls=shift(layers[3],dx,dy,a); e=(ls[...,3]>12)&(ls[...,3]<243)
    lum=0.299*ls[...,0]+0.587*ls[...,1]+0.114*ls[...,2]
    skinlike=e&(lum>150)&(ls[...,0]>ls[...,2]+6)
    res[k]=dict(holes_alpha_lt250=int(holes),edge_px=int(e.sum()),edge_skin_like_px=int(skinlike.sum()))
# 元の一括抽出(アルファ=マスクのみ・色は元絵のまま)との比較: 縁の肌色混入
M=np.load('M.npy'); 
def skinlike_edge_naive():
    b=cv2.dilate(M.astype(np.uint8),np.ones((3,3),np.uint8))>0; e=b&~(cv2.erode(M.astype(np.uint8),np.ones((3,3),np.uint8))>0)
    lum=0.299*ref[...,0]+0.587*ref[...,1]+0.114*ref[...,2]
    return int((e&(lum>150)&(ref[...,0]>ref[...,2]+6)).sum()), int(e.sum())
res['naive_cut_edge_skin_like_px/edge_px']=skinlike_edge_naive()
json.dump(res,open(os.path.join(OUT,'check_results.json'),'w'),ensure_ascii=False,indent=1)
print(json.dumps(res,ensure_ascii=False,indent=1))
# 目視用モンタージュ(白・暗背景)
def bgcomp(c,col): 
    a=c[...,3:4]/255; return (c[...,:3]*a+np.array(col,np.float32)*(1-a)).clip(0,255).astype(np.uint8)
crops=[]
for k,(dx,dy,a) in [('rest',(0,0,0))]+list(tests.items()):
    c=comp(dx,dy,a)
    for col in ((255,255,255),(40,40,48)):
        crops.append(bgcomp(c,col)[90:340,600:750])
row1=np.hstack(crops[0:6]); row2=np.hstack(crops[6:12]); row3=np.hstack(crops[12:14])
pad=np.zeros((250,150*4,3),np.uint8)
sheet=np.vstack([row1,row2,np.hstack([row3,pad])])
Image.fromarray(sheet).resize((sheet.shape[1]*2,sheet.shape[0]*2),Image.NEAREST).save(os.path.join(OUT,'check_sheet.png'))
# 下地だけ・束だけの確認
Image.fromarray(bgcomp(layers[0],(0,255,0))[90:340,600:750]).resize((450,750),Image.NEAREST).save('under_skin_view.png')
