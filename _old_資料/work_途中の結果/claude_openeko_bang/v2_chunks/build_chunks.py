# L2DM 前髪 v2: ML2D と同じ粒度(前髪全体を1枚 → base + 左/中/右の塊)を、元絵から直接作る。 Claude 2026-12-10
import numpy as np, cv2, json, os
from PIL import Image
from scipy import ndimage as ndi
OUT='/mnt/user-data/outputs/claude_openeko_bang/v2_chunks'
ref=np.array(Image.open('/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png').convert('RGBA'))
H,W=ref.shape[:2]; rgb=ref[...,:3].astype(np.float32); al=ref[...,3].astype(np.float32)/255
lum=(0.299*rgb[...,0]+0.587*rgb[...,1]+0.114*rgb[...,2])
skin=ndi.binary_opening((lum>165)&(rgb[...,0]>rgb[...,2]+6)&(rgb[...,1]>rgb[...,2]+4)&(al>0),iterations=1)
hair=(al>0)&~skin
# --- 前髪の範囲(目視で決めた箱。目・まつ毛は避ける) ---
X0,X1,Y0=585,775,75
F=np.zeros((H,W),bool)
F[Y0:296,X0:X1]=True; F[296:322,640:715]=True
F&=hair
F=ndi.binary_opening(F,iterations=1); F=ndi.binary_fill_holes(F)
lab,n=ndi.label(F); sizes=ndi.sum(F,lab,range(1,n+1)); F=lab==(1+int(np.argmax(sizes)))
ys,xs=np.where(F); bx0,bx1,by0,by1=xs.min(),xs.max()+1,ys.min(),ys.max()+1
print('front hair bbox',bx0,by0,bx1,by1,'px',int(F.sum()))
# --- 縁: 肌に接する縁はアルファを混合比から求め、色は内部の色にする(v1と同じ) ---
ero=ndi.binary_erosion(F,iterations=3)
_,idx_in=ndi.distance_transform_edt(~ero,return_indices=True); hair_ref=rgb[idx_in[0],idx_in[1]]
d_sk,idx_sk=ndi.distance_transform_edt(~skin,return_indices=True); skin_ref=rgb[idx_sk[0],idx_sk[1]]
near=(d_sk<=2.5)&F
a_mix=np.clip(np.linalg.norm(skin_ref-rgb,axis=2)/(np.linalg.norm(skin_ref-hair_ref,axis=2)+1e-3),0,1)
alpha=F.astype(np.float32)*al; alpha[near]=np.minimum(alpha[near],a_mix[near])
ring=ndi.binary_dilation(F,iterations=1)&~F&~skin&(d_sk<=3)
alpha[ring]=np.clip(a_mix[ring]*0.5,0,1)*al[ring]
col=rgb.copy(); e=near|ring; col[e]=hair_ref[e]
# --- ML2D の割り方(make_chunks.py hair と同じ式): フレームは前髪の外接矩形 ---
def sm(x,a,b): t=np.clip((x-a)/max(1e-6,b-a),0,1); return t*t*(3-2*t)
fw=bx1-bx0; fh=by1-by0
xf=(np.arange(W)[None,:]-bx0)/fw; yf=(np.arange(H)[:,None]-by0)/fh
l0,l1,r0,r1,b0,b1=0.30,0.455,0.57,0.73,0.46,0.70
Rw=sm(xf,r0,r1)*np.ones((H,1)); Lw=(1-sm(xf,l0,l1))*np.ones((H,1)); Cw=np.clip(1-Lw-Rw,0,1)
Bw=(1-sm(yf,b0,b1))*np.ones((1,W))
# ML2D は塊を「下の帯」(band0=0.28 から下)だけにしている。ここは hair_front2_L/C/R が y=235/443=0.53 から下だったのを踏襲
band=sm(yf,0.42,0.47)*np.ones((1,W))      # 塊は、下地(base)が消え始める所から。ここより上は base だけで不透明
A=alpha
interior=(A>=0.95)
def pack(a): return np.dstack([col.clip(0,255),np.clip(a,0,1)*255]).astype(np.uint8)
# base: 内部は Bw、縁(A<1)は塊のある帯より下では出さない(縁が二重に濃くならないように)
a_base=np.where(interior|(yf<0.42),Bw*A,0.0)
# 塊: 左→中→右の順に重ねたとき、重ね合わせの結果が目標(A*band)になるように、各層のアルファを逐次に決める
T=A*band; cumL=T*Lw; cumLC=T*(Lw+Cw)
aL=np.clip(cumL,0,1)
aC=np.clip((cumLC-aL)/np.maximum(1-aL,1e-6),0,1)
aR=np.clip((T-cumLC)/np.maximum(1-cumLC,1e-6),0,1)
parts={'base':pack(a_base),'L':pack(aL),'C':pack(aC),'R':pack(aR)}
# --- 額(肌)の下地: 見えている肌の色を延ばして、前髪の下を埋める。前髪の範囲のうち、頭頂より下 ---
valid=skin&(al>0)
d_v,idx_v=ndi.distance_transform_edt(~valid,return_indices=True)
nearsk=rgb[idx_v[0],idx_v[1]]
skin_rgb=cv2.GaussianBlur(nearsk,(0,0),4)
face_rows=(np.arange(H)[:,None]>=by0+int(0.30*fh))
skin_zone=ndi.binary_dilation(F,iterations=3)&face_rows
fore=np.dstack([skin_rgb.clip(0,255),skin_zone*255]).astype(np.uint8)
# --- 残り(前髪を抜いた元絵) ---
rest=ref.copy(); hole=F|(ring&(d_sk<=3)); rest[hole,3]=0
def save(a,n): Image.fromarray(a).save(os.path.join(OUT,n))
for k,v in parts.items():
    save(v,'hair_front_%s_full.png'%k); save(v[by0:by1,bx0:bx1],'hair_front_%s.png'%k)
save(fore,'forehead_underlay_full.png'); save(rest,'rest_without_front_hair_full.png')
mk=np.zeros((H,W),np.uint8); mk[F]=255; save(mk,'visible_mask_front_hair.png')
pv={}
for k,(xa,xb) in {'L':(0,0.455),'C':(0.30,0.73),'R':(0.57,1)}.items():
    pv[k]=[float(bx0+0.5*(xa+xb)*fw), float(by0+0.53*fh)]   # 暫定: 塊の根元(帯の上端)の中央
info=dict(canvas=[W,H],frame_origin_xy=[int(bx0),int(by0)],frame_size=[int(fw),int(fh)],
  split=dict(l0=l0,l1=l1,r0=r0,r1=r1,base_b0=b0,base_b1=b1,band_start=0.50),
  pivot_candidates_root_xy=pv,pivot_note='暫定。ML2Dは Set Hair Tip Pivots で毛先寄りに直した。値は未突合',
  draw_order_bottom_to_top=['forehead_underlay_full','rest_without_front_hair_full','hair_front_base_full','hair_front_L_full','hair_front_C_full','hair_front_R_full'],
  front_hair_visible_px=int(F.sum()))
json.dump(info,open(os.path.join(OUT,'placement.json'),'w'),ensure_ascii=False,indent=1)
np.save('F.npy',F); print(json.dumps(info,ensure_ascii=False))
