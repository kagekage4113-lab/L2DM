import numpy as np, json
from PIL import Image
from rd import run, area
A='/root/work/youmu/wt/unity_test/Assets/LD/Youmu04/Arms/'
res={}
for side in 'LR':
    tex=np.array(Image.open(A+side+'/arm.png').convert('RGBA')); lay=json.load(open(A+side+'/arm_layout.json')); tl=lay['armTopLeft']
    poses=[];keys=[]
    for flex in range(120,136):
        for c in (0,.25,.5,.75,1):
            for t in (0,.35,1):
                for tw in (-1,0,1):
                    if c==0 and (t,tw)!=(0,0): continue
                    for u in (0,):
                        poses.append((u,flex,c,t,tw,.8)); keys.append((flex,c,t,tw,u))
    D=run(side,poses,'deep'); T=D['T']; o=area(D['x'],D['y'],T)
    # 三角形ごとの元の濃さ(三角形の中を細かく見た最大と平均)
    x0=D['x']-tl['x']; y0=D['y']-tl['y']; h,w=tex.shape[:2]
    bc=np.array([(a,b,1-a-b) for a in np.linspace(0,1,7) for b in np.linspace(0,1,7) if a+b<=1])
    sx=(bc@np.stack([x0[T[:,0]],x0[T[:,1]],x0[T[:,2]]])).T; sy=(bc@np.stack([y0[T[:,0]],y0[T[:,1]],y0[T[:,2]]])).T
    al=tex[np.clip(np.round(sy).astype(int),0,h-1),np.clip(np.round(sx).astype(int),0,w-1),3]
    amax=al.max(1); amean=al.mean(1)
    rows=[]
    for k,(px,py,g) in zip(keys,D['P']):
        r=area(px,py,T)/o; i=int(np.argmin(r)); vis=amax>=26
        iv=int(np.argmin(np.where(vis,r,9)))
        rows.append(dict(flex=k[0],c=k[1],t=k[2],tw=k[3],min=float(r.min()),tri=i,tri_amax=int(amax[i]),
            vis_min=float(r[iv]),vis_tri=iv,vis_amax=int(amax[iv]),flipped=int((r<=0).sum()),
            small=int((r<.05).sum()),small_vis=int(((r<.05)&vis).sum()),
            cx=float(x0[T[i]].mean()),cy=float(y0[T[i]].mean()),vcx=float(x0[T[iv]].mean()),vcy=float(y0[T[iv]].mean()),
            disp_area=float(abs(area(px,py,T)[i])/2)))
    res[side]=rows
    print(side,'rest',D['rest'],'half width',D['hw'])
    for r in rows:
        if r['t']==.35 and r['tw']==0 and r['c'] in (0,.5,1):
            print(' flex %3d c=%.2f min %.4f tri %5d a=%3d (%.0f,%.0f) | vis min %.4f tri %5d a=%3d (%.0f,%.0f) small<5%% %d vis %d flip %d'%(r['flex'],r['c'],r['min'],r['tri'],r['tri_amax'],r['cx'],r['cy'],r['vis_min'],r['vis_tri'],r['vis_amax'],r['vcx'],r['vcy'],r['small'],r['small_vis'],r['flipped']))
    allmin=min(rows,key=lambda r:r['min']); print(' worst over all settings:',allmin)
json.dump(res,open('/root/work/youmu/deep.json','w'))
