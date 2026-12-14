"""F4 common mouth and brow geometry. Local geometry at R00 scale, no character lookup."""
import cv2
import numpy as np
import ldlib as L

def largest(m):
    k, lab, st, _ = cv2.connectedComponentsWithStats(m.astype('uint8'),8)
    return lab==1+int(st[1:,4].argmax()) if k>1 else np.zeros_like(m,bool)

def mouth_shapes():
    """Five supersampled paths. Small /i/ and oval /u/ are speech, not poses."""
    ret=[]
    for name in L.MOUTH_ORDER:
        x,y=np.meshgrid(np.linspace(-1.02,1.02,300),np.linspace(-.03,1.03,192))
        z=np.maximum(0,1-x*x)
        narrow=name=='mouth_i'
        rounded=name in ('mouth_u','mouth_o')
        if rounded:
            h=z**.51; top=.5-.5*h; bot=.5+.5*h
        elif narrow:
            top=.14-.1*x*x; bot=.08+.88*z**.68
        else:
            top=.16-.14*z**.8; bot=.17+.81*z**.66
        dist=np.minimum((1-abs(x))*1.15,np.minimum(y-top,bot-y))
        outline=.083 if narrow else (.067 if rounded else .048)
        color=np.zeros((*x.shape,3),'float32')
        color[:]=[.43,.17,.20]
        color+=np.clip(y[...,None],0,1)*np.float32([.24,.14,.10])
        tongue=y>.57+.28*x*x
        color[tongue]=[.91,.53,.54]
        if name!='mouth_u':
            teeth=y<( (.70-.30*x*x) if narrow else .19-.075*x*x )
            color[teeth]=[.995,.97,.94]
        else: color[y<.15]=[.67,.34,.32]
        color[dist<outline]=[.34,.145,.15]
        ret.append(np.dstack([color,(dist>=0).astype('float32')]))
    return ret

def speech_size(name,tw,th):
    # Width and height are measured in the same units as OPENEKO_MOUTH.
    return {'mouth_i':(39,10),'mouth_u':(15,16),'mouth_o':(27,29)}.get(name,(tw,th))

def brow_from_ref(ref,box,eye,lash):
    """Find a thin curved ridge above the lid, excluding vertical hair edges."""
    l,t,r,b=map(int,box)
    W,H=ref.W,ref.H
    l=max(0,l); r=min(W,r); t=max(0,t); b=min(H,b)
    if r-l<7 or b-t<4: raise ValueError('眉の範囲が狭すぎます')
    rgb=ref.rgb
    lum=rgb@np.float32([.299,.587,.114])
    ew=eye[2]-eye[0]
    a=lash[...,3] if lash is not None else None
    mask=largest(a>.45) if a is not None else None
    bounds=L.bbox(mask.astype('float32'),.3) if mask is not None else None
    lid=bounds[1] if bounds else eye[1]+(eye[3]-eye[1])*.32
    line=np.median(lash[mask,:3],axis=0) if bounds else np.float32([.29,.18,.16])
    x=np.arange(l+int(.045*(r-l)),r-int(.045*(r-l)))
    u=np.linspace(0,1,len(x))
    w=len(x)
    y0=np.clip(lid-.29*w,t+1,b-2)
    # Search a bank of quadratic arcs, with a prior on lid clearance.
    d=max(2,round(.065*w))
    y=np.arange(t,b)[:,None]
    mid=lum[t:b,x]
    contrast=np.minimum(lum[np.maximum(0,y-d),x],lum[np.minimum(H-1,y+d),x])-mid
    score=np.clip((contrast-.025)*3,0,1)*np.clip((.85-mid)*4,0,1)
    c,s,h=np.meshgrid(np.arange(t+1,b-1),np.linspace(-.23,.23,13),[0,.04,.08,.12],indexing='ij')
    axis=c.ravel()[:,None]+w*(s.ravel()[:,None]*(u-.5)+h.ravel()[:,None]*(4*(u-.5)**2-.33))
    yi=np.rint(axis).astype(int)
    valid=(yi>=t)&(yi<b)&(axis<lid-.095*w)
    hits=score[np.clip(yi-t,0,b-t-1),np.arange(w)]*valid
    q=hits.mean(1)-.12*abs(c.ravel()-y0)/w-.08*abs(s.ravel())
    idx=q.argmax()
    ok=hits[idx]>.23
    use=q[idx]>.135 and ok.sum()>.23*w and np.ptp(x[ok])>.33*w
    if use:
        curve=axis[idx]
        color=np.median(rgb[yi[idx,ok],x[ok]],axis=0)
        ink=.78*color+.22*line
    else:
        curve=y0+.055*w*(4*(u-.5)**2-.33)
        ink=.75*line+.25*np.array([.69,.48,.44])
    curve=np.clip(curve,t,b-1)
    thickness=np.clip(w*.039,1.35,2.9)*(.16+.84*np.sin(np.pi*u)**.64)
    out=np.zeros_like(ref.rgba)
    out[t:b,x,:3]=ink
    out[t:b,x,3]=np.clip(.5+.5*thickness-abs(curve-y),0,1)
    return out,dict(method='R00' if use else 'arc',y=round(float(curve.mean()),2),support=int(ok.sum()),width=w)


def fill_base(layers,ref,lay):
    boxes=lay['base_boxes']
    stats={}
    for side in 'LR':
        layers['brow_'+side],stats[side]=brow_from_ref(
            ref,boxes['brow'+side],boxes['eye'+side],layers.get('lash_'+side))
    x,y,r,b=boxes['mouth']
    high={}
    for name,shape in zip(L.MOUTH_ORDER,mouth_shapes()):
        key='mouth_smile' if name=='mouth_joy' else name
        high[key]=shape
        tw,th=speech_size(name,*L.OPENEKO_MOUTH[name])
        scale=min((r-x)/46,(b-y)/30)
        w,h=max(2,round(tw*scale)),max(2,round(th*scale))
        i,j=round((x+r-w)/2),round((y+b-h)/2)
        tile=cv2.resize(shape,(w,h),interpolation=cv2.INTER_AREA)
        layer=np.zeros_like(ref.rgba)
        L0,T,R,B=max(0,i),max(0,j),min(ref.W,i+w),min(ref.H,j+h)
        if R<=L0 or B<=T: raise ValueError('口の範囲が画面外です')
        layer[T:B,L0:R]=tile[T-j:B-j,L0-i:R-i]
        layers[key]=layer
    return high,stats
