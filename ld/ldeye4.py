# -*- coding: utf-8 -*-
"""目の4枠化(Duet_Eye4): 白目・閉じ線・二重を、R00 と左右の「まつ毛」「黒目」だけから作る。

キャラ名・ID・ファイル名では分けない。画像から測れるもの(目の幅・角度・線の太さ・色・左右差)だけで決める。
左右は画面から見た向き(L=画面左)。座標は R00 の画素。

  auto_white(ref, lash, iris, lower=None, nasal=0)
                                           … 白目の RGBA(R00 と同じ大きさ)と記録。作れない時は (None, 記録) で理由を返す
                                             (元絵とまつ毛の位置が合わない時も作らない。nasal=目頭の向き +1=画面右)
  auto_closed(lash, white, iris)           … 閉じ線(ldsplitface._closed_stroke と同じ形: 中心=R00 の y、反り)
  auto_fold(ref, lash, brow, line_color, hair) … 二重の線の RGBA。眉(R09)と髪の層の所は拾わない。拾えない時は (None, 記録)
  settings(spec)                           … spec.json の "eye_auto" を読む(無ければ全部オフ = 今までと同じ)

白目の自動選択では従来の形と、まつ毛・下まぶたから描いた開口を比較する。
開口の色はR00の統計から決める。従来の形を残す場合にも内側の穴と肌色を補正する。
"""
import numpy as np, cv2

# 調整できる値(どれも目幅・線の太さに対する割合。キャラごとの値は持たない)
P = dict(
    angle_max=25.0,        # 目の傾きの上限(度)
    pad=.45,               # 目の箱のまわりに取る余白(目幅に対する割合)
    seed_band=.30,         # 白目の色を測る、黒目の横の帯の幅(黒目の幅に対する割合)
    skin_drop=(.30, .55),  # 肌の色を測る高さ: 黒目の下端から、目幅のこの割合の帯
    min_contrast=7.0,      # 白目と肌の色の差(Lab)がこれ未満なら、色で白目を分けられない
    min_seed=12,           # 白目の色を測る画素がこれ未満なら、白目が見えない(隠れている)とみなす
    under_lash=.45,        # 白目を上まつ毛の下にもぐらせる量(上まつ毛の厚みに対する割合、最大 3px)
    close_frac=.16,        # 目頭・目尻で、下まぶたを上まぶたへ寄せて閉じる長さ(目幅に対する割合)
    leak=1.30,             # 白目の範囲が、まつ毛の幅のこれ倍を超えたら「広がりすぎ」
    corner_out=.06,        # 目頭・目尻を、まつ毛の端からこれ以上外に置かない(目幅に対する割合)
    occl_warn=.25,         # 目の開いた所のうち、肌・白目・黒目・線のどれでもない画素(髪など)がこれ以上なら「隠れている」
)
CLOSE = dict(depth=.42,    # 閉じ線の中心: 目頭と目尻を結ぶ線から、開いた目の下まぶたまでのこの割合だけ下
             arc=.030)     # 閉じ線の下向きの反り(目幅に対する割合。ldsplitface.fit_blink の反りと同じ単位)
FOLD = dict(band=(.05, .55),  # 二重を探す高さ: 上まつ毛の上の縁から、目幅のこの割合の帯
            min_len=.22, max_len=.95,   # 線の長さ(目幅に対する割合)
            max_thick=.75,              # 線の太さの上限(上まつ毛の厚みに対する割合)
            parallel=.35,               # 上まつ毛の上の縁との距離のばらつきの上限(平均距離に対する割合)
            one_line=.10,               # 列ごとに2本以上・縦に長い所がこの割合を超えたら、二重ではない(髪の筋の交わりなど)
            gap=.70)                    # 線とまつ毛の間に肌が見える列の割合の下限


def settings(spec):
    """spec.json の eye_auto。true なら全部オン。{"white":..,"closed":..,"fold":..,"four":..}。無ければ全部オフ。
    four=true は4枠の試験: 白目・二重・閉じ目の入力枠を読まない(白目・閉じ線・二重はすべて自動)。"""
    v = (spec or {}).get('eye_auto')
    if v is True: v = dict(white=True, closed=True, fold=True)
    v = dict(v or {})
    if v.get('four'): v.update(white=True, closed=True, fold=True)
    return dict(white=bool(v.get('white')), closed=bool(v.get('closed')), fold=bool(v.get('fold')), four=bool(v.get('four')),
                fallback=v.get('fallback', not v.get('four')))   # 作れなかった時、入力の白目に戻すか(4枠の試験では戻さない)


# ------------------------------------------------------------------ 色
def _lab(rgb):
    return cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)


def _main_lash(a, th=.4):
    n, lab, st, _ = cv2.connectedComponentsWithStats((a > th).astype(np.uint8))
    if n < 2: return None
    k = 1 + int(np.argmax(st[1:, 4]))
    return lab == k


def _bottom_edge(m):
    W = m.shape[1]; up = np.full(W, np.nan)
    xs = np.nonzero(m.any(0))[0]
    for x in xs: up[x] = np.nonzero(m[:, x])[0].max()
    return up


def _top_edge(m):
    W = m.shape[1]; t = np.full(W, np.nan)
    for x in np.nonzero(m.any(0))[0]: t[x] = np.nonzero(m[:, x])[0].min()
    return t


# ------------------------------------------------------------------ 目ごとの座標(傾きをそろえる)
class Frame:
    """目の中心を原点に、目の傾き分だけ回した小さな作業画面。to_local / to_global で層を行き来する。"""
    def __init__(self, center, angle_deg, box, shape):
        self.cx, self.cy = center; self.angle = angle_deg
        x0, y0, x1, y1 = box; self.box = box; self.shape = shape
        self.w, self.h = x1 - x0, y1 - y0
        # R00 → 作業画面: 目の中心まわりに傾きの分だけ回して水平にし、箱の左上を原点にする
        M = np.float32(cv2.getRotationMatrix2D((float(self.cx), float(self.cy)), self.angle, 1.0))
        M[:, 2] -= np.float32([x0, y0])
        self.M = M
        self.Mi = cv2.invertAffineTransform(self.M)

    def to_local(self, img, interp=cv2.INTER_LINEAR):
        return cv2.warpAffine(img, self.M, (self.w, self.h), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    def to_global(self, img, interp=cv2.INTER_LINEAR):
        H, W = self.shape
        return cv2.warpAffine(img, self.Mi, (W, H), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    def pt_global(self, x, y):
        v = self.Mi @ np.float32([x, y, 1]); return float(v[0]), float(v[1])


def eye_frame(lash, iris):
    """上まつ毛の下の縁の両端から目の傾きを測り、目のまわりの作業画面を作る。戻り値: (Frame, 記録) / (None, 理由)"""
    H, W = lash.shape[:2]
    m = _main_lash(lash[..., 3])
    if m is None or m.sum() < 20: return None, '上まつ毛が見つからない'
    ir = iris[..., 3] > .5
    if ir.sum() < 12: return None, '黒目が見つからない'
    iy, ix = np.nonzero(ir)
    up = _bottom_edge(m); xs = np.nonzero(np.isfinite(up))[0]
    span = xs.max() - xs.min() + 1
    # 目の傾き: まつ毛の下の縁の、左右それぞれの外側 15% の点の平均を結ぶ線
    k = max(2, int(.15 * span))
    pa = (xs[:k].mean(), up[xs[:k]].mean()); pb = (xs[-k:].mean(), up[xs[-k:]].mean())
    ang = float(np.degrees(np.arctan2(pb[1] - pa[1], pb[0] - pa[0])))
    # 目の傾きは、目尻の跳ねの向きに引っ張られるので、黒目の中心を通る水平からの違いが大きい時は半分だけ使う
    ang = float(np.clip(ang, -P['angle_max'], P['angle_max']))
    cx, cy = float(ix.mean()), float(iy.mean())
    pad = int(P['pad'] * span) + 6
    ys = np.nonzero(m.any(1))[0]
    box = (max(0, int(xs.min()) - pad), max(0, int(min(ys.min(), iy.min())) - pad),
           min(W, int(xs.max()) + pad + 1), min(H, int(max(iy.max(), ys.max())) + pad + 1))
    return Frame((cx, cy), ang, box, (H, W)), dict(傾き度=round(ang, 2), まつ毛の幅px=int(span))


# ------------------------------------------------------------------ 白目
def _seeds(lab, vis, iris_m, lash_m, opaque):
    """白目の色(黒目の左右すぐ横の明るい所)と肌の色(目の下)を測る。戻り値: (白目Lab, 肌Lab, 記録)"""
    h, w = iris_m.shape
    iy, ix = np.nonzero(iris_m)
    if not len(ix): return None, None, dict(理由='黒目が無い')
    ix0, ix1, iy0, iy1 = ix.min(), ix.max(), iy.min(), iy.max(); iw, ih = ix1 - ix0 + 1, iy1 - iy0 + 1
    bw = max(2, int(P['seed_band'] * iw))
    Y = np.arange(h)[:, None]; X = np.arange(w)[None, :]
    near = cv2.dilate((iris_m | lash_m).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    rows = (Y >= iy0 + .15 * ih) & (Y <= iy1 - .2 * ih)
    side = ((X >= ix0 - bw - 1) & (X < ix0 - 1)) | ((X > ix1 + 1) & (X <= ix1 + bw + 1))
    cand = rows & side & ~near & opaque & vis
    px = lab[cand]
    skin_rows = (Y >= iy1 + P['skin_drop'][0] * iw * 1.6) & (Y <= iy1 + P['skin_drop'][1] * iw * 1.6)
    sk = lab[skin_rows & (X >= ix0) & (X <= ix1) & opaque & ~near]
    rec = dict(白目の候補px=int(len(px)), 肌の候補px=int(len(sk)))
    if len(sk) < 8: return None, None, dict(rec, 理由='目の下の肌が測れない')
    K = np.median(sk, 0)
    if len(px) < P['min_seed']: return None, K, dict(rec, 理由='黒目の横に白目が見えない(隠れているか、白目の無い絵)')
    # 横の帯の中で、肌から一番離れた半分を白目とする(帯に肌やまつ毛の縁が入っても混ざらないように)
    d = np.linalg.norm(px - K, axis=1)
    S = np.median(px[d >= np.median(d)], 0)
    rec['白目と肌の色の差'] = round(float(np.linalg.norm(S - K)), 1)
    if np.linalg.norm(S - K) < P['min_contrast']: return None, K, dict(rec, 理由='白目と肌の色が近く、色で分けられない')
    return S, K, rec


def _aligned(rgba, lash, need=.6):
    """まつ毛の層が、元絵の暗い線の上にあるか。まつ毛の濃い画素のうち、元絵でも暗い(まわりの肌とまつ毛の色の中間より暗い)割合。
    顔の部品の絵(F01・F17)と元絵(R00)の位置・大きさが合わないと低くなる"""
    lm = lash[..., 3] > .7
    if lm.sum() < 20: return True, None
    ys, xs = np.nonzero(lm); pad = 10
    y0, y1 = max(0, ys.min() - pad), min(lm.shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(lm.shape[1], xs.max() + pad + 1)
    L = _lab(np.ascontiguousarray(rgba[y0:y1, x0:x1, :3]))[..., 0]
    ll = _lab(np.ascontiguousarray(lash[y0:y1, x0:x1, :3]))[..., 0]
    m = lm[y0:y1, x0:x1]
    sk = float(np.percentile(L, 90)); line = float(np.median(ll[m]))
    agree = float((L[m] < sk - .5 * (sk - line)).mean())
    return agree >= need, round(agree, 3)


def _fit_base(xx, top, raw_bottom, measured, lower, iris, span, rec, mode='blend'):
    """Fit a lower lid in eye-local coordinates. Endpoints can have different curvatures."""
    from scipy.ndimage import gaussian_filter1d as smooth, median_filter
    n=len(xx)
    if n<9 or not iris.any():return top,raw_bottom
    sigma=max(.75,.014*span)
    center=np.clip(int(round(np.median(np.nonzero(iris)[1])-xx[0])),int(.3*n),int(.7*n))
    # Both lash ends may have short downward spikes. They must never split the aperture.
    def arch(y,sign):
        out=sign*np.asarray(y,dtype=float).copy()
        out[:center+1]=np.maximum.accumulate(out[:center+1])
        out[center:]=np.maximum.accumulate(out[center:][::-1])[::-1]
        return sign*out
    top=arch(smooth(median_filter(top,3,mode='nearest'),sigma,mode='nearest'),-1)
    # Keep a single smooth contour across eyelashes and pin its level to the lower line.
    bot=smooth(median_filter(measured,3,mode='nearest'),sigma,mode='nearest')
    y0=float(np.percentile(bot,94))
    height=max(3.,y0-top.min())
    anchors=np.zeros(n,bool)
    if lower is not None:
        line=lower[:,xx]>.34
        y=np.arange(len(line))[:,None]
        line &= abs(y-bot[None,:]) < height*.14
        anchors=line.any(0)
        if anchors.sum()>=max(3,.09*n):
            pos=np.argmax(line,axis=0)+.7
            delta=np.median((pos-bot)[anchors])
            if abs(delta)<=.095*height:
                bot[anchors]=.35*bot[anchors]+.65*pos[anchors]
                y0=float(np.percentile(bot,94))
                rec['下まつ毛の支点数']=int(anchors.sum())
    mid=int(np.clip(round(.55*center+.45*np.median(np.flatnonzero(bot>=np.percentile(bot,85)))),.32*n,.68*n))
    # Semi-ellipse, round and tapered profiles. Each half terminates at the upper lash.
    result=np.empty(n); profiles=[]
    for ids in (np.arange(mid+1),np.arange(n-1,mid-1,-1)):
        q=np.linspace(0,1,len(ids))
        y1=np.clip(top[ids[0]],top.min(),y0-.1*height)
        bases=[y1+(y0-y1)*(q*(2-q))**k for k in (.34,.50,.72,1.0,1.38)]
        losses=[np.mean(np.minimum(abs(b-bot[ids]),.18*height)*(1+anchors[ids]*1.5)) for b in bases]
        idx=int(np.argmin(losses))
        base=bases[idx];profiles.append((.34,.50,.72,1.0,1.38)[idx])
        if mode=='base': result[ids]=base
        elif mode=='lash': result[ids]=bot[ids]
        else:
            f=np.where(anchors[ids],.92,.76)
            # Damp outliers rather than copying the bottom of every visible pixel column.
            result[ids]=base+f*np.clip(bot[ids]-base,-.11*height,.11*height)
    rec['白目の型']=profiles
    result=smooth(result,sigma,mode='nearest')
    result=arch(result,1)
    # A subpixel transition at both corners. No extension filled with skin or hidden iris.
    edge=np.minimum(np.arange(n)+.5,np.arange(n)[::-1]+.5)
    u=np.clip(edge/max(2.,span*.044),0,1)
    bot=top+np.maximum(0,result-top)*u*(2-u)
    return top,bot


def _white_score(ref,white,lash,iris,lower,pad=4):
    """同一の目の範囲で、白目の候補を元絵と照合する。"""
    import ldquality
    yy,xx=np.nonzero((lash[...,3]>.02)|(iris[...,3]>.02))
    if not len(xx):return None
    x,y=max(0,int(xx.min())-pad),max(0,int(yy.min())-pad)
    r,b=min(iris.shape[1],int(xx.max())+pad+1),min(iris.shape[0],int(yy.max())+2*pad+1 if pad>4 else int(yy.max())+5)
    roi=np.s_[y:b,x:r]
    w=white[roi];ir=iris[roi].copy()
    mask=ir[...,3]>.5
    ir[...,3]*=w[...,3]
    src=ref.rgba[roi]
    bg=np.full_like(src,(.99,.89,.8,1.))
    for layer in (w,ir,lower[roi] if lower is not None else None,lash[roi]):
        if layer is not None:
            a=layer[...,3:]
            bg[...,:3]=bg[...,:3]*(1-a)+layer[...,:3]*a
    box=dict(name='L',x=0,y=0,w=r-x,h=b-y)
    return ldquality.visible_white(box,(src*255).astype(np.uint8),(bg*255).astype(np.uint8),mask)['score']

def _continuous_lid(white):
    """左右の端を除き、下まぶたが一列だけ大きく折れていないか。"""
    y,x=np.where(white[...,3]>.5)
    if len(x)<8:return False
    width=int(x.max()-x.min()+1)
    bottom=np.full(width,-1)
    np.maximum.at(bottom,x-x.min(),y)
    trim=max(2,round(width*.04))
    middle=bottom[trim:-trim]
    return len(middle)>4 and middle.min()>=0 and np.max(np.abs(np.diff(middle)))<=max(3,np.ceil(.08*width))


def auto_white(ref, lash, iris, lower=None, log=None, dbg=None, nasal=0, profile='auto'):
    """白目を作る。lash: まつ毛の層(上まつ毛。下まつ毛が混ざっていてもよい)、iris: 黒目の層、lower: 下まぶたの線の層(任意)。
    nasal: 目頭の向き(画像の右が目頭なら +1、左なら -1、分からなければ 0)。目頭側は、見えている白目の端より
    まつ毛の目頭の端まで形を延ばす(視線を目頭へ寄せた時に黒目が縦に切られないように)。延ばした所には白目の陰影を延長する。
    戻り値: (白目 RGBA(R00 の大きさ) or None, 記録)。記録の '理由' があれば作れなかった。"""
    rec = {}
    if profile=='auto':
        import ldeyearea
        prior,previous=auto_white(ref,lash,iris,lower,dbg=dbg,nasal=nasal,profile='previous')
        white,judge=ldeyearea.select(ref,lash,iris,lower,nasal,prior)
        if judge['採用']:
            info=dict(judge,方式='まぶたの領域')
        else:
            info=dict(previous,領域の検査=judge)
        if log is not None:log.update(info)
        return white,info
    if profile=='previous':
        # 同じ位置で仮合成。推定差が小さければ、視線を動かしても崩れにくい型を優先する。
        modern,info=auto_white(ref,lash,iris,lower,dbg=dbg,nasal=nasal,profile='blend')
        observed,old=auto_white(ref,lash,iris,lower,nasal=nasal,profile='old')
        if observed is not None and _continuous_lid(observed):
            a=_white_score(ref,observed,lash,iris,lower)
            b=_white_score(ref,modern,lash,iris,lower) if modern is not None else None
            if modern is None or (a is not None and b is not None and a>b+1.0):
                modern,info=observed,old
                info['元絵の輪郭を維持']=True
            info['仮合成の白目F1_元の輪郭と型']=[a,b]
        if log is not None:log.update(info)
        return modern,info
    ok, agree = _aligned(ref.rgba, lash)
    rec['まつ毛と元絵の重なり'] = agree
    if not ok: return None, dict(rec, 理由='元絵とまつ毛の位置が合わない(元絵の別の所の色を使ってしまうため)')
    fr, info = eye_frame(lash, iris)
    if fr is None: return None, dict(rec, 理由=info)
    rec.update(info)
    loc = lambda a, it=cv2.INTER_LINEAR: fr.to_local(np.ascontiguousarray(a, np.float32), it)
    R = loc(ref.rgba); la = loc(lash[..., 3]); ia = loc(iris[..., 3])
    lo_a = loc(lower[..., 3]) if lower is not None else None
    h, w = la.shape
    lab = _lab(R[..., :3]); opaque = R[..., 3] > .9
    lm = _main_lash(la)
    if lm is None: return None, dict(rec, 理由='上まつ毛が見つからない')
    others = (la > .3) & ~cv2.dilate(lm.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    up = _bottom_edge(lm); top = _top_edge(lm)
    lxs = np.nonzero(np.isfinite(up))[0]; lx0, lx1 = int(lxs.min()), int(lxs.max()); span = lx1 - lx0 + 1
    thick = float(np.nanmedian(up[lxs] - top[lxs])) + 1
    iris_m = ia > .5
    lash_m = la > .3
    S, K, srec = _seeds(lab, np.ones_like(opaque), iris_m, lash_m, opaque)
    rec.update(srec)
    if S is None: return None, rec
    dS = np.linalg.norm(lab - S, axis=2); dK = np.linalg.norm(lab - K, axis=2)
    lum = lab[..., 0]
    sclera = opaque & (dS < dK) & (lum > .5 * (S[0] + K[0]) - 25) & ~lash_m
    # 影になった白目(まつ毛の下の灰色・薄紫など): 明るさは落ちても、色み(a,b)は肌より白目に近い。線よりは明るい
    ab = lambda c: np.linalg.norm(lab[..., 1:] - c[1:], axis=2)
    line_l = float(np.median(lum[lash_m])) if lash_m.any() else 30.
    shade = opaque & (ab(S) < ab(K)) & (lum > line_l + .45 * (S[0] - line_l)) & ~lash_m & ~sclera
    sclera_all = sclera | shade
    # 上まつ毛の線(を延ばした所)より上は白目にしない。まつ毛の無い列は、端の高さで切る
    upi = np.interp(np.arange(w), lxs, up[lxs])
    Y = np.arange(h)[:, None]
    below = Y >= upi[None, :] - 1
    iris_vis = iris_m & opaque & ~(dK < .6 * dS)         # 黒目の層のうち、R00 で肌に見えない所(下まぶたで隠れた所を除く)
    # At a pointed outer lash two dark strokes can share one column. The
    # opening is between those strokes, not below the lower of the two.
    if profile!='old' and nasal and iris_m.any():
        iy,ix=np.nonzero(iris_m)
        edge=np.full(w,np.inf)
        outer=range(int(ix.mean()),lx0-1,-1) if nasal>0 else range(int(ix.mean()),lx1+1)
        for col in outer:
            dark=np.flatnonzero(lm[:,col])
            if len(dark)<2:continue
            jumps=np.flatnonzero(np.diff(dark)>=max(3,.04*span))
            if not len(jumps):continue
            for idx in jumps[::-1]:
                start,stop=dark[idx],dark[idx+1]
                gaps=sclera_all[start+1:stop,col] | iris_vis[start+1:stop,col]
                if gaps.mean()>.42 and iy.min()+.42*np.ptp(iy)<stop<=iy.max()+.08*span:
                    upi[col]=start
                    edge[col]=stop
                    break
        below=(Y>=upi[None,:]-1)&(Y<edge[None,:])
    open_ = (sclera_all | iris_vis) & below
    if lo_a is not None: open_ &= ~(lo_a > .3)
    n, labm = cv2.connectedComponents(open_.astype(np.uint8), connectivity=4)
    iy, ix = np.nonzero(iris_m)
    ks = np.bincount(labm[iy, ix], minlength=n); ks[0] = 0
    if not ks.any(): return None, dict(rec, 理由='黒目のまわりに白目がつながらない')
    from scipy import ndimage as ndi
    reg = ndi.binary_fill_holes(labm == int(np.argmax(ks)))
    reg = cv2.morphologyEx(reg.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(bool) | (reg & iris_vis)
    rx = np.nonzero(reg.any(0))[0]
    if len(rx) < 5: return None, dict(rec, 理由='白目の幅が足りない')
    rec['見える白目px'] = int((reg & sclera_all & ~iris_m).sum())
    # 隠れている所(髪など): 開いた所の推定の帯で、肌・白目・黒目・線のどれでもない画素
    ix0, ix1 = ix.min(), ix.max()
    band = below & (Y <= iy.max()) & (np.arange(w)[None, :] >= lx0) & (np.arange(w)[None, :] <= lx1)
    other = band & opaque & ~sclera_all & ~iris_vis & ~lash_m & ~(dK < 14) & (lum > 30)
    rec['隠れた割合'] = round(float(other.sum() / max(1, band.sum())), 3)
    if (rx.max() - rx.min() + 1) > P['leak'] * span:
        return None, dict(rec, 理由='白目の範囲が広がりすぎ(髪・肌と区別できない)')
    # 目頭・目尻: 見えている白目の端。ただし、まつ毛の端より外へは出さない
    lim = P['corner_out'] * span
    xa = int(max(rx.min(), lx0 - lim)); xb = int(min(rx.max(), lx1 + lim))
    xa_obs, xb_obs = xa, xb
    if nasal > 0 and xb < lx1: xb = int(lx1)          # 目頭側(右)を、まつ毛の目頭の端まで
    if nasal < 0 and xa > lx0: xa = int(lx0)          # 目頭側(左)を、まつ毛の目頭の端まで
    if xb - xa < .35 * span: return None, dict(rec, 理由='目頭・目尻を決められない(白目が見えるのがまつ毛の幅の35%未満)')
    # 下まぶた: 列ごとの白目の下の端を、なめらかにする(黒目の下は、黒目が見えている下の端)
    lo = np.full(w, np.nan)
    for x in range(xa, xb + 1):
        col = np.nonzero(reg[:, x])[0]
        if len(col): lo[x] = col.max() + .5
    ok = np.isfinite(lo)
    xx = np.arange(xa, xb + 1)
    from scipy.ndimage import median_filter, gaussian_filter1d
    seg = np.interp(xx, np.nonzero(ok)[0], lo[ok])
    seg = gaussian_filter1d(median_filter(seg, 5, mode='nearest'), max(1., .02 * span), mode='nearest')
    # 端で閉じる: 目頭・目尻の close_frac の幅で、下まぶたを上まぶた(まつ毛の下の縁)へなめらかに寄せる
    upx = upi[xa:xb + 1]
    cl = max(2., P['close_frac'] * (xb - xa))
    t = np.minimum((xx - xa) / cl, (xb - xx) / cl).clip(0, 1)
    ease = t * t * (3 - 2 * t)
    seg = upx + (np.maximum(seg, upx) - upx) * ease
    # ただし、元絵で白目が見えている所は削らない(丸い目では端の近くまで白目が縦に見える)
    # (端で閉じる所だけ。黒目の下は、なめらかにした下の縁のまま。肌の明るい所を白目と取り違えたでっぱりを戻さない)
    obs = median_filter(np.where(ok[xa:xb + 1], lo[xa:xb + 1], -1e9), 3, mode='nearest')
    zone = (ease < 1) & ((xx < ix0) | (xx > ix1))
    obs = np.where(zone & (obs > -1e8), obs, seg)
    # 端から中へ向かって下の縁が下がる一方になるようにし(列ごとのぎざぎざを消す)、少しぼかす
    mid_i = int(np.argmin(np.abs(xx - .5 * (ix0 + ix1))))
    obs[:mid_i + 1] = np.maximum.accumulate(obs[:mid_i + 1])
    obs[mid_i:] = np.maximum.accumulate(obs[mid_i:][::-1])[::-1]
    obs = gaussian_filter1d(obs, 1.0, mode='nearest')
    seg = np.where(zone, np.maximum(seg, obs), seg)
    # 白目の上の端: まつ毛の下の縁から、少しだけ上(まつ毛の下にもぐらせる。まつ毛の上には出さない)
    dive = min(3., P['under_lash'] * thick)
    topw = np.maximum(upi[xa:xb + 1] - dive, np.interp(xx, lxs, top[lxs]) + 1)
    if profile!='old':
        topw,seg=_fit_base(xx,topw,seg,np.interp(xx,np.nonzero(ok)[0],lo[ok]),lo_a,iris_m,span,rec,profile)
    mask = np.zeros((h, w), np.float32)
    for i, x in enumerate(xx):
        a0, a1 = topw[i], seg[i]
        if a1 - a0 < .5: continue
        col = np.clip(Y[:, 0] - a0 + .5, 0, 1) * np.clip(a1 - Y[:, 0] + .5, 0, 1)
        mask[:, x] = col
    if dbg is not None: dbg.update(R=R, sclera=sclera, shade=shade, reg=reg, mask=mask, lash=lash_m, iris=iris_m)
    if mask.sum() < 20: return None, dict(rec, 理由='白目の面積が足りない')
    # 色: 白目として見えている画素は元の色のまま。黒目・まつ毛で隠れた所は、見えている白目の色で埋める。
    # 埋める色は「上の縁からの深さ」ごとの、見えている白目の色の中央値(まつ毛の下の影 → 下の明るい所)。
    # 縁の1画素(肌・黒目・まつ毛と混ざった色)は使わない
    near = cv2.dilate((iris_m | lash_m | others).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    core = cv2.erode(reg.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    # 見えている白目: 元絵の色をそのまま使う。ただし黒目の縁から2画素(黒目の輪郭と混ざった色)は、視線を動かすと
    # 古い輪郭の線として見えるので使わない。まつ毛・ほかの線の縁の1画素も使わない
    iris_near = cv2.dilate(iris_m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    line_near = cv2.dilate((lash_m | others).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    keep = reg & sclera_all & ~iris_near & ~line_near
    src = reg & sclera_all & ~near                              # 埋める色を決める所: 縁から離れた、混ざっていない画素
    src_c = src & core
    if src_c.sum() >= 8: src = src_c
    rgbf = np.clip(R[..., :3], 0, 1)
    depth = np.full((h, w), np.nan, np.float32)
    depth[:, xa:xb + 1] = Y - topw[None, :]
    if src.sum() >= 6:
        lum_s = lab[..., 0][src]
        base = np.median(rgbf[src][lum_s >= np.percentile(lum_s, 50)], 0)
        dmax = int(np.ceil(np.nanmax(np.where(mask > 0, depth, np.nan)))) + 1
        prof = np.full((dmax + 1, 3), np.nan)
        dv = depth[src]; cv_ = rgbf[src]
        for k in range(dmax + 1):
            sel = np.abs(dv - k) <= 1.0
            if sel.sum() >= 3: prof[k] = np.median(cv_[sel], 0)
        okk = np.isfinite(prof[:, 0])
        if okk.any():
            ks_ = np.arange(dmax + 1); last = np.nonzero(okk)[0].max()
            for c in range(3): prof[:, c] = np.interp(ks_, ks_[okk], prof[okk, c])
            prof[last:] = base                          # 見えている所より深い所は、明るい白目の色
            prof = gaussian_filter1d(prof, 1.0, axis=0, mode='nearest')
        else:
            prof[:] = base
        di = np.clip(np.nan_to_num(depth, nan=dmax), 0, dmax).round().astype(int)
        filled = prof[di]
    else:
        filled = np.zeros((h, w, 3), np.float32)
        filled[:] = np.clip(cv2.cvtColor(S[None, None].astype(np.float32), cv2.COLOR_Lab2RGB)[0, 0], 0, 1)
    # 見えている白目のすぐ近く(3画素ほど)は、その近くの色に寄せる(影の入った白目の横に、急に明るい白が出ないように)
    if keep.sum() >= 4:
        rgb8k = (rgbf * 255).astype(np.uint8)
        near_c = cv2.inpaint(rgb8k, (~keep).astype(np.uint8) * 255, 3, cv2.INPAINT_TELEA).astype(np.float32) / 255
        dist = cv2.distanceTransform((~keep).astype(np.uint8), cv2.DIST_L2, 3)
        wn = np.exp(-dist / 2.)[..., None]
        filled = wn * near_c + (1 - wn) * filled
    fill = (mask > 0) & ~keep
    # 旧方式との比較時だけ、目頭の延長に肌色を残す。通常は白目の陰影を延ばす。
    Xc = np.arange(w)[None, :]
    ext = ((Xc > xb_obs) | (Xc < xa_obs)) & (mask > 0) & ~lash_m
    if profile=='old':keep = keep | ext
    fill = (mask > 0) & ~keep
    col = np.where(keep[..., None], rgbf, filled).astype(np.float32)
    out_l = np.dstack([col, mask]).astype(np.float32)
    # R00 の大きさへ戻す(色は不透明度を掛けてから戻し、縁を濁らせない)
    pre = out_l.copy(); pre[..., :3] *= pre[..., 3:]
    g = fr.to_global(pre)
    a = g[..., 3:]
    g[..., :3] = np.where(a > 1e-4, g[..., :3] / np.maximum(a, 1e-4), 0)
    g = np.clip(g, 0, 1)
    pa_ = fr.pt_global(xa, float(upi[xa])); pb_ = fr.pt_global(xb, float(upi[xb]))
    rec.update(目頭目尻=[[round(pa_[0], 1), round(pa_[1], 1)], [round(pb_[0], 1), round(pb_[1], 1)]],
               まつ毛の厚みpx=round(thick, 1), 隠れた所を埋めたpx=int((fill & (mask > .5)).sum()))
    if rec['隠れた割合'] >= P['occl_warn']: rec['注意'] = '目の開いた所の一部が髪などで隠れています。隠れた所は見えている所の形から延ばしました'
    if log is not None: log.update(rec)
    return g, rec


# ------------------------------------------------------------------ 閉じ線
def auto_closed(lash, white, iris):
    """開いた目の形(白目の上下の縁と目頭・目尻)から閉じ線を作る。戻り値: ldsplitface の閉じ線と同じ dict(中心=R00 の y、反り)+記録、
    作れなければ None。通常のまばたき用(笑い目の＾＾とは別。笑い目は Unity の smile がまつ毛を上へ反らせる)。"""
    m = white[..., 3] > .45
    if m.sum() < 20: return None
    xs = np.nonzero(m.any(0))[0]
    xa, xb = xs.min(), xs.max(); w = xb - xa + 1
    top = _top_edge(m); bot = _bottom_edge(m)
    k = max(1, int(.06 * w))
    ya = float(np.nanmean(top[xa:xa + k])); yb = float(np.nanmean(top[xb - k + 1:xb + 1]))
    mid = int(round((xa + xb) / 2))
    seg = slice(max(xa, mid - k), min(xb, mid + k) + 1)
    chord = (ya + yb) / 2
    low = float(np.nanmedian(bot[seg]))
    c = chord + CLOSE['depth'] * (low - chord)
    return dict(中心=round(c, 3), 反り=CLOSE['arc'], 自動=True, 目頭目尻=[int(xa), int(xb)], 開いた下の縁=round(low, 2))


# ------------------------------------------------------------------ 二重
def _fold_trim(cm):
    """二重の線を、まつ毛側の縁に沿ったなめらかな曲線(2次式)と、線の太さ(列ごとの太さの中央値)にそろえる。
    曲線から外れた列や、上へ伸びる所(髪の筋が付いたかぎ形)は落とす。"""
    cols = np.nonzero(cm.any(0))[0]
    if len(cols) < 4: return cm
    yb = np.array([np.nonzero(cm[:, x])[0].max() for x in cols], np.float64)
    T = max(1, int(round(np.median([cm[:, x].sum() for x in cols]))))
    keep = np.ones(len(cols), bool)
    for _ in range(3):
        c = np.polyfit(cols[keep], yb[keep], 2 if keep.sum() >= 6 else 1)
        res = np.abs(yb - np.polyval(c, cols))
        keep = res <= 1.5
        if keep.sum() < 4: return cm
    # 曲線からつながっている一番長い列の並びだけを残す
    best, cur, bs = (0, 0), None, 0
    for i_, k_ in enumerate(np.r_[keep, False]):
        if k_ and cur is None: cur = i_
        if not k_ and cur is not None:
            if i_ - cur > bs: bs, best = i_ - cur, (cur, i_)
            cur = None
    out = np.zeros_like(cm); yc = np.polyval(c, cols)
    for x, y in list(zip(cols, yc))[best[0]:best[1]]:
        y1 = int(round(y)); y0 = y1 - T + 1
        out[max(0, y0):y1 + 1, x] = cm[max(0, y0):y1 + 1, x] | True
    return out


def auto_fold(ref, lash, brow=None, line_color=None, hair=None):
    """R00 の上まつ毛の上に、まつ毛とほぼ平行な細い暗い線があれば二重として拾う。眉と前髪の線は拾わない。
    戻り値: (二重 RGBA or None, 記録)"""
    m = _main_lash(lash[..., 3])
    if m is None: return None, dict(理由='上まつ毛が見つからない')
    H, W = m.shape
    top = _top_edge(m); xs = np.nonzero(np.isfinite(top))[0]
    span = xs.max() - xs.min() + 1
    thick = float(np.nanmedian(_bottom_edge(m)[xs] - top[xs])) + 1
    topi = np.interp(np.arange(W), xs, top[xs])
    Y = np.arange(H)[:, None]; X = np.arange(W)[None, :]
    d = topi[None, :] - Y
    band = (d >= FOLD['band'][0] * span) & (d <= FOLD['band'][1] * span) & (X >= xs.min()) & (X <= xs.max())
    lum = ref.rgb @ np.float32([.299, .587, .114]); a = ref.rgba[..., 3]
    # 線 = 周り(縦 ±thick*2)より暗い細い所
    k = int(max(3, 2 * thick + 1)) | 1
    bg = cv2.dilate(lum, np.ones((k, 1), np.uint8))
    dark = (bg - lum > .10) & (a > .9) & band & ~(lash[..., 3] > .2)
    if brow is not None:
        dark &= ~(cv2.dilate((brow[..., 3] > .2).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    if hair is not None:
        dark &= ~(hair > .5)
    n, lab, st, cen = cv2.connectedComponentsWithStats(dark.astype(np.uint8))
    best = None; why = []
    for i in range(1, n):
        x0, y0, ww, hh, area = st[i]
        if ww < FOLD['min_len'] * span or ww > FOLD['max_len'] * span: continue
        cm = lab == i
        cols = np.nonzero(cm.any(0))[0]
        th = area / max(1, len(cols))
        if th > FOLD['max_thick'] * thick + 1: why.append('太い'); continue
        # 列ごとに1本の細い線であること(髪の筋が交わる V 字や、縦に流れる線を拾わない)
        ext = np.array([np.ptp(np.nonzero(cm[:, x])[0]) + 1 for x in cols])
        runs = np.array([int((np.diff(np.r_[0, cm[:, x].astype(np.int8), 0]) == 1).sum()) for x in cols])
        if (ext > 2 * (FOLD['max_thick'] * thick + 1)).mean() > FOLD['one_line'] or (runs > 1).mean() > FOLD['one_line']:
            why.append('1本の線でない'); continue
        yy = np.array([np.nonzero(cm[:, x])[0].mean() for x in cols])
        dist = topi[cols] - yy
        # 線とまつ毛の間に、肌(暗くない所)が少なくとも1行あること(まつ毛の上の縁や、まつ毛に付いた筋を二重にしない)
        gap = 0
        for x in cols:
            yb = np.nonzero(cm[:, x])[0].max(); t_ = int(np.floor(topi[x]))
            seg = np.arange(yb + 1, t_)
            if len(seg) and ((bg[seg, x] - lum[seg, x] <= .05) & (lash[seg, x, 3] < .2)).any(): gap += 1
        if gap < FOLD['gap'] * len(cols): why.append('まつ毛とくっついている'); continue
        if dist.mean() <= 0 or dist.std() > FOLD['parallel'] * dist.mean() + 1: why.append('まつ毛と平行でない'); continue
        # 眉の層の下の縁より下であること(眉がある時)
        sc = ww * (1 - dist.std() / max(1, dist.mean()))
        if best is None or sc > best[0]: best = (sc, cm, dict(長さ比=round(ww / span, 2), 平均の距離px=round(float(dist.mean()), 1), 太さpx=round(float(th), 1)))
    if best is None:
        return None, dict(理由='二重の線が見えない' + (f"(候補: {'、'.join(sorted(set(why)))})" if why else ''))
    _, cm, r = best
    cm = _fold_trim(cm)
    lc = np.asarray(line_color if line_color is not None else np.median(ref.rgb[cm], 0), np.float32)
    out = np.zeros((H, W, 4), np.float32); out[..., :3] = np.median(ref.rgb[cm], 0)
    soft = cv2.dilate(cm.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    bgv = np.median(bg[cm]); lnv = np.median(lum[cm])
    out[..., 3] = np.clip((bg - lum) / max(.05, bgv - lnv), 0, 1) * soft
    return out, r
