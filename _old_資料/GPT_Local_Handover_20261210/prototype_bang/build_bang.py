# L2DM 前髪・額 試作 (Claude, 2026-12-10)  入力: bustup_reference.png (1369x1149) と seeds.json (束の種点)
import numpy as np, cv2, json, os
from PIL import Image
from scipy import ndimage as ndi
OUT='/mnt/user-data/outputs/claude_openeko_bang'
P='/mnt/user-data/uploads/Openeko_2D/Assets/Openeko/Parts/bustup_reference.png'
ref=np.array(Image.open(P).convert('RGBA')); H,W=ref.shape[:2]
rgb=ref[...,:3].astype(np.float32); al=ref[...,3].astype(np.float32)/255
lum=(0.299*rgb[...,0]+0.587*rgb[...,1]+0.114*rgb[...,2])
lab=np.load('lab.npy'); names=json.load(open('names.json')); skin=np.load('skin.npy')
M=lab==(names.index('central')+1)
M=ndi.binary_opening(M,iterations=1)           # バリ除去
M=ndi.binary_fill_holes(M)
ys,xs=np.where(M); bx0,bx1,by0,by1=xs.min(),xs.max()+1,ys.min(),ys.max()+1
print('lock bbox',bx0,by0,bx1,by1,'px',int(M.sum()))
# ---- 1. 毛束の縁: 肌に接する縁だけ、アルファを混合から求め、色は毛束内部の色にする ----
ero=ndi.binary_erosion(M,iterations=3)
d_in,idx_in=ndi.distance_transform_edt(~ero,return_indices=True)       # 最寄りの内部画素
hair_ref=rgb[idx_in[0],idx_in[1]]
d_sk,idx_sk=ndi.distance_transform_edt(~skin,return_indices=True)
skin_ref=rgb[idx_sk[0],idx_sk[1]]
near_skin=(d_sk<=2.5)&M
denom=np.linalg.norm(skin_ref-hair_ref,axis=2)+1e-3
a_mix=np.clip(np.linalg.norm(skin_ref-rgb,axis=2)/denom,0,1)
alpha=M.astype(np.float32)*al
alpha[near_skin]=np.minimum(alpha[near_skin],a_mix[near_skin]*1.0)
# 肌の側に1px広がる混合画素(肌でも毛でもない縁)を拾う
ring=ndi.binary_dilation(M,iterations=1)&~M&~skin
alpha[ring]=np.clip(a_mix[ring]*0.5,0,1)[...,]*al[ring]
# 毛束どうしの境は 0.7px のぼかし
soft=cv2.GaussianBlur(M.astype(np.float32),(0,0),0.7)
nb_hair=(d_sk>2.5)
alpha=np.where(nb_hair&(M|ring), np.maximum(alpha,soft*M),alpha)
col=rgb.copy(); edge=near_skin|ring
col[edge]=hair_ref[edge]
# 上端(他の髪の下に隠れる側)は 14px かけて消す(ML2D の base と同じ考え方)
top=by0; fade=np.clip((np.arange(H)[:,None]-top)/14.0,0,1)
alpha=alpha*np.where(M,fade,1)
lockA=np.dstack([col.clip(0,255),alpha*255]).astype(np.uint8)
# ---- 2. 毛束を抜いた残り(揺れの下に見える所は下地で埋める) ----
mov=dict(dx=12,dy=8)                      # 想定する移動量の上限(px)。これで下地の範囲を決める
sw=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*mov['dx']+1,2*mov['dy']+1))
exposed=cv2.dilate(M.astype(np.uint8),sw)>0                # 動いたとき下から見え得る範囲(束の可動範囲)
HAIRLINE=None
# 背後が肌か髪かを、行ごとに決める: 束の両隣(同じ行で最も近い束の外の画素)の種類で判定
oh=(lab>0)&~M            # 他の毛束
isskin=skin
back_skin=np.zeros((H,W),bool)
for y in range(by0,by1):
    row=M[y]
    if not row.any(): continue
    xs_=np.where(row)[0]
    for x in xs_:
        l=x-1
        while l>=0 and M[y,l]: l-=1
        r=x+1
        while r<W and M[y,r]: r+=1
        dl=x-l; dr=r-x
        t_l=isskin[y,l] if l>=0 else False; t_r=isskin[y,r] if r<W else False
        nearer_skin = t_l if dl<dr else (t_r if dr<dl else (t_l and t_r))
        back_skin[y,x]=nearer_skin
under_region=ndi.binary_dilation(M,iterations=2)
skin_zone=under_region&ndi.binary_dilation(back_skin,iterations=3)
hair_zone=under_region&~skin_zone
valid=skin&(ref[...,3]>0)
roi=np.zeros((H,W),bool); roi[110:305,590:745]=True
src=ref[...,:3].copy()
unknown_skin=(~valid)&roi
filled=cv2.inpaint(src,(unknown_skin.astype(np.uint8))*255,6,cv2.INPAINT_TELEA)
sm=cv2.GaussianBlur(filled.astype(np.float32),(0,0),3)
d_v,idx_v=ndi.distance_transform_edt(~valid,return_indices=True)
near=src.astype(np.float32)[idx_v[0],idx_v[1]]
under_skin_rgb=cv2.GaussianBlur(near,(0,0),4)   # 最寄りの見えている肌の色を、なめらかに延ばす(インペイントの濁りを避ける)
a_skin=cv2.GaussianBlur(skin_zone.astype(np.float32),(0,0),1.0)*255
a_skin=np.where(skin_zone,255,a_skin*(under_region))
forehead=np.dstack([under_skin_rgb.clip(0,255),a_skin]).astype(np.uint8)
# 髪の下地: 隣の髪の色をなめらかに延ばす
hair_known=(lab>0)&~M&~skin
hsrc=ref[...,:3].copy(); hsrc[~hair_known]=0
unk=((~hair_known)&(roi|M)).astype(np.uint8)*255
inp=cv2.inpaint(hsrc,unk,8,cv2.INPAINT_TELEA)
inp=cv2.GaussianBlur(inp,(0,0),2)
a_hair=np.where(hair_zone,255,0).astype(np.float32)
a_hair=cv2.GaussianBlur(a_hair,(0,0),0.8); a_hair=np.where(hair_zone,255,a_hair*under_region)
hairfill=np.dstack([inp,a_hair]).astype(np.uint8)
# 残り(束を1px内側まで抜く。縁の見え方を保つため)
holeM=M|(ring&(d_sk<=3))   # 縁まで抜く(薄い毛先の取り残しと外形線の残像を防ぐ)
rest=ref.copy(); rest[holeM,3]=0
# ---- 3. 出力 ----
def save(a,n): Image.fromarray(a).save(os.path.join(OUT,n))
save(lockA,'bang_center_full.png'); save(forehead,'forehead_underlay_full.png'); save(hairfill,'hair_underlay_full.png'); save(rest,'rest_without_lock_full.png')
c=(by0,by1,bx0,bx1)
save(lockA[by0:by1,bx0:bx1],'bang_center.png')
mask=np.zeros((H,W),np.uint8); mask[M]=255
# 判定中: 他の束と接する縁 ±2px
nb=((lab>0)&~M)
amb=(cv2.dilate(M.astype(np.uint8),np.ones((5,5),np.uint8))>0)&(cv2.dilate(nb.astype(np.uint8),np.ones((5,5),np.uint8))>0)&ndi.binary_dilation(M,iterations=2)
mask[amb&~(mask==255)]=128; mask[amb&M&(ndi.binary_erosion(M,iterations=2)==0)]=128
save(mask,'visible_mask_center.png')
# 位置と軸
ax_pts=np.column_stack([xs,ys]).astype(np.float32); mean=ax_pts.mean(0)
tip=ax_pts[np.argmax(ax_pts[:,1])]
pivot=(mean+ (tip-mean)*0.0)  # 暫定: 重心
info=dict(canvas=[W,H],crop_origin_xy=[int(bx0),int(by0)],crop_size=[int(bx1-bx0),int(by1-by0)],
  tip_xy=[float(tip[0]),float(tip[1])],centroid_xy=[float(mean[0]),float(mean[1])],
  pivot_candidate_xy=[float(mean[0]),float(by0+0.3*(by1-by0))],pivot_note='暫定: 束の上から30%の高さ。ML2Dは毛先寄りの支点を採用していたが値は未突合。要確認',
  back_rule='束の同じ行で、最も近い束の外の画素が肌なら肌の下地、髪なら髪の下地',skin_px=int(skin_zone.sum()),hair_px=int(hair_zone.sum()),movement_assumed_px=mov,draw_order_bottom_to_top=['forehead_underlay_full','hair_underlay_full','rest_without_lock_full','bang_center_full'],
  pixels_visible=int(M.sum()),pixels_ambiguous=int((mask==128).sum()))
json.dump(info,open(os.path.join(OUT,'placement.json'),'w'),ensure_ascii=False,indent=1)
print(json.dumps(info,ensure_ascii=False))
np.save('M.npy',M)
