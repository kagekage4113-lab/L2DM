from PIL import Image; import numpy as np, json, cv2, sys
d=sys.argv[1]
L=json.load(open(d+'/out/unity/Layout/rough_layout.json',encoding='utf-8'))['items']
r=np.asarray(Image.open(d+'/source/立ち絵.png').convert('RGBA')).astype(np.float32)/255
H,W=r.shape[:2]
can=np.zeros((H,W,3),np.float32); top=np.full((H,W),'',object)
for it in sorted(L,key=lambda i:i['order']):
    if not it['active']: continue
    im=np.asarray(Image.open(f"{d}/out/unity/Parts/{it['png']}.png").convert('RGBA')).astype(np.float32)/255
    h,w=im.shape[:2]; x,y=it['x'],it['y']; X1,Y1=min(x+w,W),min(y+h,H); im=im[:Y1-y,:X1-x]
    a=im[...,3:]; sub=can[y:Y1,x:X1]; sub[:]=sub*(1-a)+im[...,:3]*a
    t=top[y:Y1,x:X1]; t[im[...,3]>.6]=it['name']
lab=lambda c: cv2.cvtColor(np.clip(c,0,1).astype(np.float32),cv2.COLOR_RGB2Lab)
Lr,Lc=lab(r[...,:3]),lab(can)
op=r[...,3]>.9
hsv=cv2.cvtColor((r[...,:3]*255).astype(np.uint8),cv2.COLOR_RGB2HSV_FULL)
hue0=None
print('部品  画素  L(元/今)  ΔE平均   | 元絵も髪の所だけ: 画素 L(元/今) ΔE')
for n in sorted(set(top.ravel())):
    if not n.startswith('hair'): continue
    m=(top==n)&op
    if m.sum()<200: continue
    dd=np.sqrt(((Lr[m]-Lc[m])**2).sum(1))
    # 元絵も髪の色の所(その部品の色合いに近く、鮮やかな所)
    hm=np.median(cv2.cvtColor((can*255).astype(np.uint8),cv2.COLOR_RGB2HSV_FULL)[m][:,0])
    m2=m&(np.abs(hsv[...,0].astype(int)-int(hm))<8)&(hsv[...,1]>70)
    d2=np.sqrt(((Lr[m2]-Lc[m2])**2).sum(1)) if m2.sum() else np.array([0])
    print(f"{n:18s} {m.sum():6d}  {np.median(Lr[m][:,0]):.0f}/{np.median(Lc[m][:,0]):.0f}  {dd.mean():5.1f}   | {m2.sum():6d} {np.median(Lr[m2][:,0]) if m2.sum() else 0:.0f}/{np.median(Lc[m2][:,0]) if m2.sum() else 0:.0f} {d2.mean():5.1f}")
