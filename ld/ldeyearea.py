"""白目をまぶたの開口として作る。座標は目尻が左、目頭が右。
元絵の肌・白の判別で開口の画素を足し引きしない。色は領域確定後に塗る。
"""
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d, median_filter

def _project(src):
    return np.clip(src,0,1)

def _measure(lash,iris,lower):
    import ldeye4 as E
    m=E._main_lash(lash,.34)
    im=iris>.48
    if m is None or im.sum()<12:return None
    iy,ix=np.nonzero(im)
    cy,cx=iy.mean(),ix.mean()
    y,x=np.nonzero(m)
    l,r=int(x.min()),int(x.max())
    span=r-l+1
    if span<14 or not l+.16*span<cx<r or not .16<np.ptp(ix)/span<.89:return None
    # Find the short downward hook of the outer eyelash. A common column can
    # contain a long upper stroke, an opening, and the end of the hook.
    edge=E._bottom_edge(m)
    crown=E._top_edge(m)
    tip=l+int(np.argmax(edge[l:l+max(3,int(.44*span))]))
    if tip<l+.075*span:tip=l+int(.15*span)
    xx=np.arange(l,r+1)
    base=float(np.percentile(edge[l+int(.32*span):l+int(.82*span)],20))
    thick=max(1.,float(np.percentile((edge-crown)[l:r+1],45)+1))
    bottom=float(iy.max()+.5)
    anchors=np.array([],int);line=np.zeros_like(edge)
    if lower is not None and lower.max()>.12:
        sub=lower>max(.11,.32*float(lower.max()))
        ly,lx=np.nonzero(sub)
        ok=(abs(ly-bottom)<.14*span)&(lx>l+.28*span)&(lx<l+.92*span)
        anchors=np.unique(lx[ok])
        if len(anchors):
            for k in anchors:line[k]=np.min(ly[ok&(lx==k)])+.65
            level=float(np.percentile(line[anchors],82))
            if abs(level-bottom)<.095*span and len(anchors)>=max(3,.09*span):
                bottom=.12*bottom+.88*level
    height=bottom-base
    if not .25*span<height<.96*span or cy<base-.13*span:return None
    # The highest point of the hook can have a short overhang. Follow the
    # part of the upper line that faces the pupil, stopping before the tail.
    a=float(np.clip(tip,l+.105*span,l+.33*span))
    b=r-.025*span
    for col in range(int(a)-1,int(l+.51*span)):
        ys=np.flatnonzero(m[:,col])
        gaps=np.flatnonzero(np.diff(ys)>max(2,.026*span))
        if len(gaps) and ys[gaps[-1]+1]>base+.22*height:edge[col]=ys[gaps[-1]]
    # Small gaps are interpolated, with no excursion down into the eye.
    good=(xx>tip)&(xx<=l+.94*span)&(edge[xx]<base+.6*height)
    if good.sum()<.28*span:return None
    ids=xx[good]
    vals=edge[ids]
    d=np.polyfit((ids-l)/span,vals,2)
    for _ in range(2):
        fit=np.polyval(d,(ids-l)/span)
        valid=np.abs(vals-fit)<max(2.,.08*height)
        if valid.sum()>.28*span:d=np.polyfit((ids[valid]-l)/span,vals[valid],2)
    pred=np.polyval(d,(xx-l)/span)
    observed=gaussian_filter1d(median_filter(edge[xx],3),max(.55,.009*span))
    top=pred+np.clip(observed-pred,-.05*height,.06*height)
    top=np.minimum(top,edge[xx])-np.clip(.27*thick,.7,2.6)
    top=np.maximum(top,crown[xx]+.45)
    top=gaussian_filter1d(top,max(.42,.007*span))
    middle=float(np.clip(.5*cx+.5*(a+b)*.5,a+.36*(b-a),b-.36*(b-a)))
    if len(anchors)>=.08*span:
        center=np.median(anchors[line[anchors]>=np.percentile(line[anchors],60)])
        middle=np.clip(.5*middle+.5*center,a+.34*(b-a),b-.34*(b-a))
    return dict(l=l,r=r,span=span,top=top,xx=xx,middle=middle,a=a,b=b,bottom=bottom,
                height=height,anchors=anchors,line=line,iris=im,lash=m,cy=cy,cx=cx)

def _contour(v,outer,inner,k1,k2):
    w=v['span'];xx=v['xx'];mid=v['middle'];top=v['top']
    a=v['a']+outer*w;b=v['b']+inner*w
    # Each half of the lower lid arrives horizontally at its deepest point.
    x=np.arange(max(0,int(np.ceil(a))),min(v['iris'].shape[1],int(np.floor(b))+1))
    if len(x)<6:return None
    u=_project(np.where(x<mid,(x-a)/(mid-a),(b-x)/(b-mid)))
    end=np.where(x<mid,np.interp(a,xx,top),np.interp(b,xx,top))
    low=end+(v['bottom']-end)*(u*(2-u))**np.where(x<mid,k1,k2)
    # Pin the line to confirmed lower eyelash pixels; isolated dots are optional.
    anc=v['anchors'];yy=v['line']
    if len(anc)>=max(3,.07*w):
        valid=(np.abs(np.interp(anc,x,low)-yy[anc])<.10*w)&(anc>a)&(anc<b)
        ids=anc[valid]
        if len(ids)>1:
            corr=np.interp(x,np.r_[a,ids,b],np.r_[0.,yy[ids]-np.interp(ids,x,low),0.])
            low+=gaussian_filter1d(corr,max(1.,.026*w))*.87
    y=np.arange(v['iris'].shape[0])[:,None]
    start=np.interp(x,xx,top)
    alpha=np.zeros(v['iris'].shape,np.float32)
    alpha[:,x]=_project(np.minimum(y-start,low-y)+.5)*_project(np.minimum(x-a,b-x)+.5)
    return alpha

def _tone(mask,top,y,x,ref,iris,lash):
    # Only use robust statistics for the light and shaded colours. No source
    # pixel (including iris rims, skin or hair) is copied into the texture.
    depth=y-top
    sample=(mask>.85)&(iris<.06)&(lash<.06)&(ref[...,3]>.85)
    rgb=ref[...,:3]
    white=sample&(rgb.min(2)>.80)&(np.ptp(rgb,axis=2)<.105)&(rgb[...,0]-rgb[...,2]<.045)
    light=np.array([1.,.99,.987])
    if white.sum()>=5:light=np.clip(np.percentile(rgb[white],73,axis=0),.958,1.)
    h=max(1.,np.ptp(np.where(mask>.5)[0]))
    shade=sample&(depth<.37*h)&(rgb.min(2)>.48)&(rgb.max(2)<.94)&(np.ptp(rgb,axis=2)<.16)&(rgb[...,0]-rgb[...,2]<.04)
    if shade.sum()>=5:
        dark=np.median(rgb[shade],axis=0)
        dark=np.clip(dark,np.maximum(.64,dark.mean()-.05),min(.96,dark.mean()+.05))
        extent=np.clip(np.percentile(depth[shade],72),.07*h,.29*h)
    else:
        dark=np.array([.84,.825,.855]);extent=.16*h
    t=_project(.5+(depth-extent)/max(2.,.20*h))
    return (dark+(light-dark)*(t*t*(3-2*t))[...,None]).astype(np.float32)

def region(ref,lash,iris,lower=None,nasal=1,guide=True):
    import ldeye4 as E
    fr,info=E.eye_frame(lash,iris)
    if fr is None:return None,dict(理由=info)
    direction=-1 if nasal<0 else 1
    def local(src):
        return fr.to_local(np.ascontiguousarray(src,np.float32))[:,::direction]
    la=local(lash[...,3]);ir=local(iris[...,3]);lo=local(lower[...,3]) if lower is not None else None
    v=_measure(la,ir,lo)
    if v is None:return None,dict(理由='上下のまぶたと瞳の位置を特定できません')
    R=local(ref.rgba)
    y,x=np.indices(la.shape)
    top=np.interp(x,v['xx'],v['top'])
    alpha=_contour(v,-.04,.012,.62,.35)
    if alpha is None or (alpha>.5).sum()<15:return None,dict(理由='開口が小さすぎます')
    rgb=_tone(alpha,top,y,x,R,ir,la)
    if guide:
        alpha=_choose(v,alpha,R,ir,la,rgb,info)
    info['下まぶた支点数']=len(v['anchors'])
    info['開口幅']=int(np.ptp(np.where(alpha>.5)[1])+1)
    # Rotate premultiplied to keep subpixel edges neutral.
    pre=np.dstack([rgb*alpha[...,None],alpha])
    result=fr.to_global(np.ascontiguousarray(pre[:,::direction]))
    result[...,:3]/=np.maximum(1e-6,result[...,3:])
    return _project(result),info

def _choose(v,initial,R,ir,la,rgb,info):
    """Select complete arcs, never remove individual pixels by colour."""
    yy,xx=np.indices(ir.shape)
    span=v['span']
    ref=R[...,:3]
    # Continuously weight evidence of visible neutral white. If the reference
    # is obscured or uninformative, only the geometry and pupil support remain.
    near=(abs(xx-v['cx'])<.5*span)&(yy>v['bottom'])&(yy<v['bottom']+.36*span)
    warm=near&(R[...,3]>.9)&(ref.min(2)>.60)&(ref[...,0]>ref[...,2])
    warmth=float(np.median((ref[...,0]-ref[...,2])[warm])) if warm.sum()>=12 else .12
    neutral=_project((max(.055,warmth*.66)-(ref[...,0]-ref[...,2]))/.055)
    bright=_project((ref.min(2)-.54)/.21)*_project((.21-np.ptp(ref,axis=2))/.105)
    prob=neutral*bright
    evidence=(R[...,3]>.9)&(ir<.15)&(la<.16)
    weights=(2*prob-.93)*evidence
    if warmth<.045 or (initial*evidence*prob).sum()<.014*span**2:weights*=.16
    weights=np.where(ir>.48,1.6,weights)
    # Endpoints must stay on the lash; handle left and right halves independently.
    result=initial.copy(); choices=[]
    for left in [True,False]:
        half=(xx<v['middle']) if left else (xx>=v['middle'])
        best=-np.inf
        for shift in ((-.08,-.045,-.015,.015,.045) if left else (-.055,-.02,.012,.038)):
            for k in (.26,.42,.62,.86,1.16):
                mask=_contour(v,shift if left else 0,0 if left else shift,k,k)
                if mask is None:continue
                prior=.0035*((k-(.68 if left else .42))/.44)**2+.003*(shift/.05)**2
                score=(mask*half*weights).sum()/span**2-prior
                if score>best:
                    best=score;choice=[shift,k];result[half]=mask[half]
        choices.append(choice)
    info['目尻と目頭の型']=choices
    return result

def _select(ref,lash,iris,lower,nasal,old):
    """Compare against the original, using one fixed evaluation window for both shapes."""
    import ldeye4 as E
    new,info=region(ref,lash,iris,lower,nasal)
    if new is None:
        return old,dict(info,採用=False)
    # Guard against an already detached iris. Expanding the opening to chase
    # the misplaced part cannot fix that input.
    y,x=np.where(iris[...,3]>.5)
    hit=float(np.mean(new[y,x,3]>.45))
    old_hit=float(np.mean(old[y,x,3]>.45)) if old is not None else 0.
    info['瞳の重なり']=round(hit,3)
    if hit<max(.46,old_hit-.115):
        return old,dict(info,採用=False,理由='まつ毛と瞳の位置を確認してください')
    if old is None:
        return new,dict(info,採用=True)
    def score(p):
        return E._white_score(ref,p,lash,iris,lower)
    before,after=score(old),score(new)
    info['同一窓の白目F1']=[before,after]
    # Ignore tiny gains on an already clean opening. Reject a drift away
    # from the reference, or a comparison that lost all visible white.
    approve=before is None or (after is not None and after>=before+.35)
    if before is not None and after is not None and after>=before-1. and not E._continuous_lid(old):
        approve=True
    # A zero estimate is often an occluded or off-centre iris. Refuse
    # an automatic substitution if a wider window favours the current mask.
    if approve and before is not None and before<15:
        a=E._white_score(ref,old,lash,iris,lower,pad=8)
        b=E._white_score(ref,new,lash,iris,lower,pad=8)
        if a is not None and (b is None or b<a-1.):approve=False
    if not approve:
        if after is not None and before is not None and before>after+8:
            info['理由']='白目と元絵が大きく異なります。まつ毛・瞳の配置を確認してください'
        return old,dict(info,採用=False)
    return new,dict(info,採用=True)

def _seal(layer,info):
    """Fill only gaps with mask support above AND below, within the main eye.
    For a retained outline, replace warm contamination with the same lid-depth tone
    as adjacent sclera. Never take colour from the skin behind the sprite.
    """
    import ldlib as L
    box=L.bbox(layer[...,3],.35)
    if box is None:return layer
    x,y,r,b=box
    patch=layer[y:b,x:r]
    a=patch[...,3]
    rgb=patch[...,:3]
    comp=a>.45
    count,lab,stats,_=cv2.connectedComponentsWithStats(comp.astype(np.uint8))
    if count<2:return layer
    primary=lab==(1+int(np.argmax(stats[1:,4])))
    ink=np.where(primary,a,0.)
    fill=np.minimum(np.maximum.accumulate(ink,axis=0),np.maximum.accumulate(ink[::-1],axis=0)[::-1])
    fixed=fill>a+.006
    # Red on its own is not skin. Keep a cool purple lid shadow.
    warm=(rgb[...,0]-rgb[...,2]>.055)&(rgb[...,0]-rgb[...,1]>.02)&(rgb[...,1]-rgb[...,2]>.015)&(a>.02)
    if not (fixed.any() or warm.any()):return layer
    ys=np.arange(b-y)[:,None]
    depth=ys-np.argmax(primary,axis=0)
    valid=primary&~warm&(a>.85)&(rgb.min(2)>.44)
    cols=np.full((b-y,3),np.nan)
    for i in range(b-y):
        src=rgb[valid&(depth==i)]
        if len(src)>=2:cols[i]=np.median(src,axis=0)
    ok=np.isfinite(cols[:,0])
    if ok.any():
        for c in range(3):cols[:,c]=np.interp(np.arange(b-y),np.where(ok)[0],cols[ok,c])
    else:cols[:]=[1.,.99,.99]
    out=layer.copy()
    dst=out[y:b,x:r]
    fix=warm|fixed
    dst[...,:3][fix]=cols[np.clip(depth[fix],0,b-y-1)]
    dst[...,3]=np.maximum(a,fill)
    info['内部の補完px']=int(fixed.sum())
    info['暖色の除去px']=int(warm.sum())
    return out

def select(ref,lash,iris,lower,nasal,old):
    result,info=_select(ref,lash,iris,lower,nasal,old)
    if result is not None:
        clean=_seal(result,info)
        if clean is not result:
            if not info.get('採用'):
                info['輪郭を維持']=True
            info['採用']=True
        result=clean
    return result,info
