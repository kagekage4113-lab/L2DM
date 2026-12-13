# v24: 閉じた形 = 目頭と目じりを結ぶまっすぐな線(U 字ではなく)。下まぶたは閉じきる時だけ上がる。にっこりは跳ねと縦の部分を消す
import eyesim as E, eyesim_v23 as V23, numpy as np, cv2
def write_v24(e, lid, smile, raise_, variant, lowerRaiseRate=.35, smileLift=.15):
    w=e['w']; up=np.array(e['up'],np.float32); lo_=np.array(e['lo'],np.float32); xa,xb=e['xa'],e['xb']
    Lo=lambda x: lo_[x]-raise_*lowerRaiseRate*(lo_[x]-up[x]); loA,loB=Lo(xa),Lo(xb)
    arcH=max(1,xb-xa)*smileLift; out=np.zeros((w,4),np.float32); L=max(0,lid)
    for x in range(w):
        up0,lo0,lo=up[x],lo_[x],Lo(x)
        k=np.clip((x-xa)/max(1,xb-xa),0,1); chord=loA+(loB-loA)*k
        arc=chord-arcH*4*k*(1-k)
        closed=chord+(arc-chord)*smile            # ふつうは、まっすぐな線。笑い目は弧
        u=up0+lid*(closed-up0)
        lo=lo+L*smile*(closed-lo)
        lo=lo+(u-lo)*L**3                         # 閉じきる時だけ、下まぶたも上がって合わさる
        lo=max(lo,u); out[x]=(u,lo,up0,lo0)
    return out
E.write_curve=write_v24
orig=E.render_layer
def rl(img,mode,cv,T,smile,e,variant,**k):
    s=V23.mk(False)(img,mode,cv,T,smile,e,variant,**k)
    shut=np.clip((T-.82)/.17,0.,1.)
    shut=shut*shut*(3-2*shut)
    if mode==3: s[...,3]*=1-shut
    if mode!=2: return s
    # 笑い目: 跳ね(目頭・目じりより外)と、線より上に飛び出た縦の部分を消す(回したあとの絵で)
    H,W=img.shape[:2]; py,px=np.mgrid[0:H,0:W].astype(np.float32); sat=lambda v: np.clip(v,0,1)
    u=cv[:,0][None].repeat(H,0); sm=sat(smile*T*2)
    outD=np.maximum(e['xa']-px,px-e['xb'])
    s[...,3]*=(1-sm*sat((outD+3)/3.))*(1-sm*sat(((u-py)-4)/3.))
    if shut>0 and e['xb']>e['xa']:
        span=e['xb']-e['xa']; mid=(e['xa']+e['xb'])/2.
        x=int(mid); y=int(np.clip(round(cv[x,2]-2),0,H-1))
        ink=img[y,x]
        color=ink[:3] if ink[3]>.3 else np.array([.21,.13,.1])
        t=(px+.5-mid)/span
        cap=sat(span*(.5-np.abs(t))+.5)
        radius=max(.6,span*.083*(1-k.get('thin',.45)))*np.sqrt(sat(1-4*t*t))
        line=cap*sat(radius+.5-np.abs(py+.5-u+.6))
        s[...,:3]=s[...,:3]*(1-shut)+color*shut
        s[...,3]=s[...,3]*(1-shut)+line*shut
    return s
E.render_layer=rl
