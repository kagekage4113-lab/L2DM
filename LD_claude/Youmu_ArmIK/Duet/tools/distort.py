import numpy as np
from PIL import Image
from rd import run, area
def tex(side):
    p='/root/work/youmu/wt/unity_test/Assets/OpenekoLD/ArmIK/Mokou/arm_sleeve.png' if side=='M' else f'/root/work/youmu/wt/unity_test/Assets/LD/Youmu04/Arms/{side}/arm.png'
    return np.array(Image.open(p).convert('RGBA')).astype(int)
def stretch(x0,y0,px,py,T):
    # 三角形ごとの伸び(特異値の比、1=形そのまま)と面積比
    a,b,c=T[:,0],T[:,1],T[:,2]
    e1=np.stack([x0[b]-x0[a],y0[b]-y0[a]],1); e2=np.stack([x0[c]-x0[a],y0[c]-y0[a]],1)
    f1=np.stack([px[b]-px[a],py[b]-py[a]],1); f2=np.stack([px[c]-px[a],py[c]-py[a]],1)
    E=np.stack([e1,e2],2); Fm=np.stack([f1,f2],2); J=Fm@np.linalg.inv(E)
    s=np.linalg.svd(J,compute_uv=False); return s[:,0]/s[:,1], s[:,0]*s[:,1]
for side,label,sel in [('L','妖夢のボタン',lambda t:(t[:,:,2]-t[:,:,0]>25)&(t[:,:,3]>200)&(t[:,:,0]<190)),('M','妹紅のベルト',lambda t:(t[:,:,0]-t[:,:,1]>90)&(t[:,:,3]>200))]:
    t=tex(side); m=sel(t); j=[float(v) for v in open(f'joints_{side}.txt').read().split()]
    for ang in (45,90,125,135):
        for tt in (.35,1):
            D=run(side,[(0,ang,0,tt,0,.8),(0,ang,1,tt,0,.8)],'ds'); T=D['T']
            cx=(D['x'][T].mean(1)-j[8]).round().astype(int); cy=(D['y'][T].mean(1)-j[9]).round().astype(int)
            cx=np.clip(cx,0,t.shape[1]-1); cy=np.clip(cy,0,t.shape[0]-1); inside=m[cy,cx]
            r0,a0=stretch(D['x'],D['y'],D['P'][0][0],D['P'][0][1],T); r1,a1=stretch(D['x'],D['y'],D['P'][1][0],D['P'][1][1],T)
            if inside.sum()==0: print(label,'none'); continue
            print(f'{label} {ang}度 張り{tt}: 三角形{inside.sum()} 伸び 補正なし 最大{r0[inside].max():.3f} → あり {r1[inside].max():.3f} / 面積 なし {a0[inside].min():.3f}-{a0[inside].max():.3f} あり {a1[inside].min():.3f}-{a1[inside].max():.3f}')
