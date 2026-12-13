import numpy as np, cv2, json, os
from PIL import Image
OUT='/mnt/user-data/outputs/claude_openeko_bang/v2_chunks'
ref=np.array(Image.open('/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png').convert('RGBA')).astype(np.float32)
H,W=ref.shape[:2]
L=lambda n: np.array(Image.open(os.path.join(OUT,n)).convert('RGBA')).astype(np.float32)
fore,rest,base,cl,cc,cr=[L(n) for n in ['forehead_underlay_full.png','rest_without_front_hair_full.png','hair_front_base_full.png','hair_front_L_full.png','hair_front_C_full.png','hair_front_R_full.png']]
info=json.load(open(os.path.join(OUT,'placement.json'))); pv=info['pivot_candidates_root_xy']
def over(dst,src):
    a=src[...,3:4]/255; da=dst[...,3:4]/255; oa=a+da*(1-a)
    return np.dstack([(src[...,:3]*a+dst[...,:3]*da*(1-a))/np.maximum(oa,1e-6),oa*255])
def xf(img,dx,dy,ang,piv):
    M=cv2.getRotationMatrix2D(tuple(piv),-ang,1.0); M[0,2]+=dx; M[1,2]+=dy
    return cv2.warpAffine(img,M,(W,H),flags=cv2.INTER_LINEAR,borderValue=(0,0,0,0))
def comp(pose):   # pose: {'L':(dx,dy,ang),'C':..,'R':..}
    c=np.zeros((H,W,4),np.float32)
    for lay in (fore,rest,base): c=over(c,lay)
    for k,img in (('L',cl),('C',cc),('R',cr)):
        dx,dy,a=pose.get(k,(0,0,0)); c=over(c,xf(img,dx,dy,a,pv[k]))
    return c
fig=ref[...,3]>0; roi=np.zeros((H,W),bool); roi[70:340,580:780]=True
c0=comp({}); d=np.abs(c0[...,:3]-ref[...,:3]).max(2)
res=dict(rest_roi_px=int((fig&roi).sum()),rest_diff_gt8=int(((d>8)&fig&roi).sum()),rest_diff_gt24=int(((d>24)&fig&roi).sum()),rest_alpha_lt250=int(((c0[...,3]<250)&fig&roi).sum()))
poses={'C右10':{'C':(10,0,0)},'C左10':{'C':(-10,0,0)},'C下8':{'C':(0,8,0)},'C回転+6':{'C':(0,0,6)},'C回転-6':{'C':(0,0,-6)},
 '全部ゆれ(L-6,C+6,R-6)':{'L':(0,0,-6),'C':(0,0,6),'R':(0,0,-6)},'全部ゆれ逆':{'L':(0,0,6),'C':(0,0,-6),'R':(0,0,6)},'L右12':{'L':(12,0,0)},'R左12':{'R':(-12,0,0)}}
for k,p in poses.items():
    c=comp(p); holes=int(((c[...,3]<250)&fig&roi).sum())
    # 肌下地が見える量: 動かした結果が、肌下地色に近い画素のうち、元絵では髪だった所
    lum=0.299*c[...,0]+0.587*c[...,1]+0.114*c[...,2]
    ref_hair=(ref[...,3]>0)&~((0.299*ref[...,0]+0.587*ref[...,1]+0.114*ref[...,2]>165)&(ref[...,0]>ref[...,2]+6))
    skin_in_hair=int(((lum>165)&(c[...,0]>c[...,2]+6)&ref_hair&roi&(np.abs(c[...,:3]-ref[...,:3]).max(2)>24)).sum())
    res[k]=dict(holes=holes,skin_like_where_hair_was=skin_in_hair)
json.dump(res,open(os.path.join(OUT,'check_results.json'),'w'),ensure_ascii=False,indent=1); print(json.dumps(res,ensure_ascii=False,indent=1))
def bg(c,col): a=c[...,3:4]/255; return (c[...,:3]*a+np.array(col,np.float32)*(1-a)).clip(0,255).astype(np.uint8)
names=['静止']+list(poses); ps=[{}]+list(poses.values()); tiles=[]
for p in ps:
    c=comp(p); tiles.append(np.vstack([bg(c,(255,255,255))[70:340,580:780],bg(c,(40,40,48))[70:340,580:780]]))
rows=[np.hstack(tiles[i:i+5]) for i in range(0,10,5)]
sheet=np.vstack(rows); Image.fromarray(sheet).save(os.path.join(OUT,'check_sheet.png')); print(sheet.shape)
