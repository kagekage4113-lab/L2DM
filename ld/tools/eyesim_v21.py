# v21 の案: カーブ = 今の動き方 + にっこりは放物線の弧。まつ毛 = 跳ねは薄くしない(にっこりだけ消す)、閉じた白目は縁も出さない、
#          にっこりの時は、カーブより上に飛び出た縦の部分(目じりのまつ毛の縦の線)を消す
import eyesim as E, numpy as np, cv2
def write_v21(e, lid, smile, raise_, variant, lowerRaiseRate=.35, smileLift=.15):
    w=e['w']; up=np.array(e['up'],np.float32); lo_=np.array(e['lo'],np.float32); xa,xb=e['xa'],e['xb']
    Lo=lambda x: lo_[x]-raise_*lowerRaiseRate*(lo_[x]-up[x]); loA,loB=Lo(xa),Lo(xb)
    sag=0; eyeH=0
    for x in range(xa,xb+1):
        k0=(x-xa)/max(1,xb-xa); sag=max(sag,Lo(x)-(loA+(loB-loA)*k0)); eyeH=max(eyeH,lo_[x]-up[x])
    arcH=sag+smileLift*eyeH; out=np.zeros((w,4),np.float32)
    for x in range(w):
        up0,lo0,lo=up[x],lo_[x],Lo(x)
        k=np.clip((x-xa)/max(1,xb-xa),0,1); chord=loA+(loB-loA)*k
        arc=chord-arcH*4*k*(1-k); closed=lo+(arc-lo)*smile
        u=up0+lid*(closed-up0); lo=lo+max(0,lid)*smile*(closed-lo); lo=max(lo,u)
        out[x]=(u,lo,up0,lo0)
    return out
orig=E.render_layer
SM_TRIM=(4.0, 7.0)
def rl(img,mode,cv,T,smile,e,variant,**k):
    H,W=img.shape[:2]; py,px=np.mgrid[0:H,0:W].astype(np.float32)
    sat=lambda v: np.clip(v,0,1); ss=lambda t: t*t*(3-2*t)
    u=cv[:,0][None].repeat(H,0); lo=cv[:,1][None].repeat(H,0); up0=cv[:,2][None].repeat(H,0)
    if mode in (0,1):
        s=orig(img,mode,cv,T,smile,e,'old',**k); s[...,3]*=sat(lo-u); return s
    if mode!=2: return orig(img,mode,cv,T,smile,e,'old',**k)
    sy=up0+(py-u)/(1-.45*T)
    closing=ss(sat((T-.7)/.3))*(1-smile)
    a=1-closing*sat(((u-py)-5)/6)
    a*=1-sat(smile*T*2)*sat(((u-py)-SM_TRIM[0])/(SM_TRIM[1]-SM_TRIM[0]))
    outD=np.maximum(e['xa']-px,px-e['xb']); a*=1-sat((outD+2)/3.)*sat(smile*T*2)
    s=cv2.remap(img,px,sy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0); s[...,3]*=np.clip(a,0,1); return s
E.write_curve=write_v21; E.render_layer=rl
