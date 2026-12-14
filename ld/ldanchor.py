"""Parent-constrained placement, R00 coordinates. Only the child moves."""
from dataclasses import dataclass
import cv2
import numpy as np

def bounds(a, threshold=.24):
    if a is None:return None
    m=a>threshold
    x=np.flatnonzero(m.any(axis=0))
    if not x.size:return None
    y=np.flatnonzero(m.any(axis=1))
    return int(x[0]),int(y[0]),int(x[-1]+1),int(y[-1]+1)

@dataclass
class Window:
    # Absolute bounds of the search image and permitted child centres.
    box: tuple
    center: tuple
    radius: tuple
    parent: np.ndarray
    ink: np.ndarray
    span: float
    reliability: np.ndarray

    def fit(self,layer,variants,lower=False):
        """Weighted line contrast vs a surrounding ring. Reject out-of-parent matches.
        The original is a real candidate; no edit for a tie or weak evidence.
        """
        src=bounds(layer[...,3],.10)
        if not src:return layer,dict(status='empty')
        l,t,r,b=src
        cx,cy=(l+r-1)/2,(t+b-1)/2
        x0,y0,x1,y1=self.box
        span=self.span
        patch=layer[t:b,l:r,3].astype('f')
        if patch.sum()<2:return layer,dict(status='sparse')
        rx,ry=self.radius
        ex,ey=self.center
        if patch.shape[1]>2*span or patch.shape[0]>span:
            return layer,dict(status='oversize')
        pad=max(2,round(.055*span))
        # Do not let a blink highlight or a dark iris win over the eyelid.
        img=self.ink*self.reliability
        def corr(a,m):return cv2.matchTemplate(a,m,cv2.TM_CCORR)
        original=-1.;best=-1.;chosen=None
        for scale,angle in variants:
            unit=scale==1. and angle==0
            h,w=patch.shape
            M=cv2.getRotationMatrix2D(((w-1)/2,(h-1)/2),angle,scale)
            # Preserve the parity of dimensions so identity has zero resampling.
            pw=int(np.ceil((abs(M[0,0])*w+abs(M[0,1])*h-w)/2))+pad
            ph=int(np.ceil((abs(M[1,0])*w+abs(M[1,1])*h-h)/2))+pad
            M[:,2]+=(pw,ph)
            shape=(w+2*pw,h+2*ph)
            if shape[0]>x1-x0 or shape[1]>y1-y0:continue
            a=cv2.warpAffine(patch,M,shape)
            if a.sum()<1.:continue
            ring=cv2.dilate(a,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*pad+1,)*2))-a
            if ring.sum()<1:continue
            a/=a.sum();ring/=ring.sum()
            hit=corr(img,a)/np.maximum(.1,corr(self.reliability,a))
            bg=corr(img,ring)/np.maximum(.1,corr(self.reliability,ring))
            cover=corr(self.parent,a)
            yy,xx=np.ogrid[:hit.shape[0],:hit.shape[1]]
            x=xx+x0+(shape[0]-1)/2;y=yy+y0+(shape[1]-1)/2
            dx=(x-ex)/rx;dy=(y-ey)/ry
            prior=dx*dx+dy*dy
            move=np.hypot(x-cx,y-cy)/span
            ok=(abs(dx)<=1)&(abs(dy)<=1)&(cover>.90)
            # Outliers are never allowed to compete with a plausible match.
            line=hit-.8*bg
            score=line-.045*prior-.028*np.minimum(move,1.)-.055*(1-np.minimum(cover,1.))
            score-=.14*abs(scale-1.)+.0016*abs(angle)
            if unit:
                ox,oy=l-pw-x0,t-ph-y0
                if 0<=oy<len(hit) and 0<=ox<hit.shape[1] and ok[oy,ox]:
                    original=float(score[oy,ox])
            score[~ok]=-2.
            _,val,_,(i,j)=cv2.minMaxLoc(score)
            if val>best:
                best=val
                chosen=(int(i+x0+pw-l),int(j+y0+ph-t),scale,angle,float(line[j,i]),float(cover[j,i]),float(bg[j,i]))
        rec=dict(status='keep',before=round(original,4) if original!=-1 else None,score=round(best,4))
        if chosen is None or chosen[4]<(.127 if lower else .29) or chosen[4]-.2*chosen[-1]<(.063 if lower else .13):
            rec['status']='uncertain' if original<0 else 'weak'
            return layer,rec
        dx,dy,scale,angle,line,cover,_=chosen
        rec['candidate']=[dx,dy,scale,angle]
        rec['parent']=round(min(1.,cover),3)
        if best-original<(.09 if lower else .10):return layer,rec
        if not dx and not dy and scale==1. and not angle:return layer,rec
        if best<(.072 if lower else .21):return layer,rec
        M=cv2.getRotationMatrix2D((float(cx),float(cy)),angle,scale)
        M[:,2]+=(dx,dy)
        out=np.zeros_like(layer)
        # Resample premultiplied RGB in a small ROI. Translate without wrap.
        roi=layer[t:b,l:r].copy()
        roi[...,:3]*=roi[...,3:]
        M[:,2]+=M[:,:2]@np.array([l,t])-[x0,y0]
        part=cv2.warpAffine(roi,M,(x1-x0,y1-y0))
        part[...,:3]/=np.maximum(part[...,3:],1.e-6)
        out[y0:y1,x0:x1]=part
        rec['status']='move'
        return out,rec

def fit_eye(ref,face,iris,other,upper,lower,side):
    """Anchor one eyelid to the face and the ipsilateral pupil.
    Opposite pupil defines the midline, not a forced horizontal symmetry.
    """
    ib=bounds(iris[...,3],.48) if iris is not None else None
    ub=bounds(upper[...,3],.24) if upper is not None else None
    if not ib or not ub or face is None:return upper,lower,dict(status='missing')
    l,t,r,b=ib
    iw,ih=r-l,b-t
    if min(iw,ih)<6 or not .32<iw/ih<1.9:return upper,lower,dict(status='iris')
    cx=(l+r-1)/2;cy=(t+b-1)/2
    sign=1 if side=='L' else -1
    ob=bounds(other[...,3],.45) if other is not None else None
    span=float(np.clip(ub[2]-ub[0],1.55*iw,2.6*iw))
    H,W=face.shape
    if ob:
        ox=(ob[0]+ob[2]-1)/2;oy=(ob[1]+ob[3]-1)/2
        if sign*(ox-cx)<.86*span or abs(oy-cy)>.65*abs(ox-cx):
            return upper,lower,dict(status='pair')
        split=(cx+ox)/2
    else:split=cx+sign*span
    x0=max(0,int(cx-span*1.22));x1=min(W,int(cx+span*1.22+1))
    y0=max(0,int(cy-1.14*span));y1=min(H,int(cy+.95*span+1))
    sl=np.s_[y0:y1,x0:x1]
    faceROI=np.asarray(face[sl]>.33,'f')
    if (faceROI[iris[sl][...,3]>.48]).mean()<.88:return upper,lower,dict(status='outside')
    # The lash tip can extend slightly beyond the face contour.
    margin=max(1,round(.035*span))
    parent=cv2.dilate(faceROI,np.ones((2*margin+1,)*2,'uint8'))
    parent[:,sign*(np.arange(x0,x1)-split)>0]=0
    rgb=ref[sl]
    ink=np.ascontiguousarray((1-rgb[...,:3]@np.array([.299,.587,.114],'f'))*rgb[...,3],'f')
    reliable=np.ascontiguousarray((1-.77*iris[sl][...,3])*rgb[...,3],'f')
    # Expect the upper arc near the iris top. A short outer hook offsets its centre.
    win=Window((x0,y0,x1,y1),(cx-sign*.08*span,t+.085*span),(.245*span,.215*span),parent,ink,span,reliable)
    variants=[(s,a) for s in (1.,.92,1.08,.84,1.16) for a in (0,-8,8)]
    up,info=win.fit(upper,variants)
    note=dict(upper=info)
    if info['status'] in ('oversize','uncertain','empty'):return upper,lower,note
    if lower is None:return up,lower,note
    lb=bounds(lower[...,3],.24)
    if (lb is None or lb[2]-lb[0]<max(6,.15*span) or lb[2]-lb[0]>.94*span
        or lb[3]-lb[1]>.42*(lb[2]-lb[0])
        or np.count_nonzero(lower[lb[1]:lb[3],lb[0]:lb[2],3]>.24)<max(10,.86*(lb[2]-lb[0]))):
        note['lower']=dict(status='sparse')
        return up,lower,note
    # Lower rim should be close to the pupil bottom. Ignore tiny detached dots.
    ul,ut,ur,ub=bounds(up[...,3],.15)
    center=float(np.clip(cx,ul+.26*(ur-ul),ur-.26*(ur-ul)))
    win.center=(center,b-1)
    win.radius=(.275*span,max(2.,.12*span))
    win.reliability=np.ascontiguousarray((1-.94*iris[sl][...,3])*rgb[...,3],'f')
    low,note['lower']=win.fit(lower,[(1.,0)],lower=True)
    # A lower stroke already near the rim should not slide sideways onto
    # a dark pupil outline when there is no evidence of vertical error.
    if low is not lower:
        dx,dy=note['lower']['candidate'][:2]
        if abs(dy)<.045*span and (info['status']!='move' or info.get('before') is not None and info['before']>.26):
            note['lower']['status']='keep'
            low=lower
    return up,low,note


def reconnect(ref,face,upper,iris,info):
    """Rescue only a detached pupil after a confirmed upper-lid correction.
    Require a better match to the iris texture AND renewed lid contact.
    """
    if info.get('upper',{}).get('status')!='move':return iris
    l,t,r,b=bounds(iris[...,3],.10)
    iw,ih=r-l,b-t
    d=round(.43*max(iw,ih))
    if min(l,t,face.shape[1]-r,face.shape[0]-b)<d:return iris
    box=np.s_[t-d:b+d,l-d:r+d]
    a=iris[t:b,l:r,3]
    ink=upper[box][...,3]
    pad=max(1,round(.05*iw))
    rim=cv2.dilate(ink,np.ones((2*pad+1,)*2,'uint8'))
    if (a*rim[d:d+ih,d:d+iw]).sum()>.1*iw:return iris
    weights=a.copy()
    weights[:int(ih*.2)]*=.33
    err=cv2.matchTemplate(ref[box][...,:3],iris[t:b,l:r,:3],cv2.TM_SQDIFF,
                          mask=np.sqrt(weights))/(weights.sum()*3)
    yy,xx=np.mgrid[-d:d+1,-d:d+1]
    score=err+.008*((xx/iw)**2+(yy/ih)**2)
    j,k=np.unravel_index(score.argmin(),score.shape)
    y,x=int(j-d),int(k-d)
    if (err[d,d]<.025 or err[j,k]>.55*err[d,d] or err[j,k]>.046 or y>=0
        or (a*rim[j:j+ih,k:k+iw]).sum()<.24*iw
        or (a*ink[j:j+ih,k:k+iw]).sum()>.30*a.sum()
        or (a*face[t+y:b+y,l+x:r+x]).sum()<.94*a.sum()):
        info['detached']=True
        return iris
    layer=np.zeros_like(iris)
    layer[t+y:b+y,l+x:r+x]=iris[t:b,l:r]
    info['iris']=dict(shift=[x,y],error=[round(float(v),4) for v in (err[d,d],err[j,k])])
    return layer


def place(ref,face,iris,other,upper,lower,side):
    """Evaluate a move in context. The suggested lower lid and pupil travel
    with it only if the result is accepted. Never alter the source layers.
    """
    up,lo,info=fit_eye(ref.rgba,face,iris,other,upper,lower,side)
    ir=reconnect(ref.rgba,face,up,iris,info)
    # For small, ambiguous corrections, check the same surrounding white
    # on both sides of the pupil. Do not reward matching a different line.
    if ir is iris and (up is not upper or lo is not lower):
        import ldeyearea, ldeye4
        l,t,r,b=bounds(upper[...,3])
        dx,dy=info['upper'].get('candidate',[0,0])[:2] if up is not upper else (0,0)
        if np.hypot(dx,dy)<.15*(r-l):
            def score(a,q):
                mask,_=ldeyearea.region(ref,a,ir,q,1 if side=='L' else -1)
                if mask is None:return None
                return ldeye4._white_score(ref,mask,a,ir,q)
            before,after=score(upper,lower),score(up,lo)
            info['white_check']=[before,after]
            if before is not None and (after is None or after<before-1.):
                for k in ('upper','lower'):
                    if info.get(k,{}).get('status')=='move':info[k]['status']='keep_white'
                return upper,lower,iris,info
    return up,lo,ir,info
