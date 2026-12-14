# 影(落ち影): 影を落とす物(スカート・前髪・あご・まつ毛・帽子など)の下に、受ける物(脚・額・首・白目)へ落ちる影。
# 影の量は、元の絵(R00)から測る: 影を落とす物の下の縁から下へ、受ける側の明るさが、どこまで・どれだけ暗いか。
# 測れない時(R00 で隠れている・見える所が少ない)は、種類ごとの初期値を使う。AI は使わない。
# 受ける物は「影の無い、明るい1色」にしておき、影は別の層にして、影を落とす物と一緒に動かす(Unity 側)。
# 影は「掛け算」: 層の色 = 暗くする割合(R/G/B)、不透明度 = 影の濃さ。下の色 × (1 - 濃さ × (1 - 割合))。色は付けない。
import numpy as np, cv2

LUMA = np.array([.299, .587, .114], np.float32)

# 種類ごとの初期値: (いちばん暗い所の明るさの比, 影の幅 px, 色の比 R/G/B)
DEFAULTS = {
    'skirt': (.72, 16, (.86, .76, .78)),
    'chin':  (.78, 12, (.90, .80, .80)),
    'hair':  (.84, 9,  (.92, .84, .85)),
    'lash':  (.80, 5,  (.86, .86, .92)),
    'hat':   (.70, 26, (.86, .78, .80)),
    'acc':   (.82, 8,  (.90, .84, .85)),
}

SMOOTH = {'skirt': 15, 'chin': 1, 'hair': 3, 'lash': 1, 'hat': 9, 'acc': 3}   # 下の縁をなめらかにする幅(px): フリルのすき間などで影が切れないように

def caster_bottom(ca, smooth=1):
    """列ごとの、影を落とす物の一番下の行(無い列は -1)。smooth>1 なら、となりの列の低い方に合わせてなめらかに"""
    H, W = ca.shape
    rows = np.arange(H)[:, None]
    yb = np.where(ca, rows, -1).max(0).astype(np.float32)
    if smooth > 1:
        has = yb >= 0
        k = int(smooth) | 1
        mx = cv2.dilate(yb[None, :], np.ones((1, k), np.uint8))[0]          # となりの列の、低い方(大きい y)
        sm = cv2.blur(mx[None, :], (k, 1))[0]
        yb = np.where(has, np.maximum(yb, sm), -1)
    return np.round(yb).astype(np.int32)

def measure(ref, caster_a, recv_vis, kind, max_d=40, log=None, name=''):
    """R00 で、影を落とす物の下から下へ、受ける側の明るさの比を測る。
    戻り値: dict(prof=影の濃さ(0..1)の配列[距離], color=いちばん暗い所の色, rmin, width, measured)"""
    H, W = caster_a.shape
    ca = caster_a > .5
    yb = caster_bottom(ca, SMOOTH.get(kind, 1))
    Y = np.arange(H)[:, None]
    dy = Y - yb[None, :]
    ok = recv_vis & (yb[None, :] >= 0) & (dy >= 1) & (dy <= max_d)
    lum = ref.rgb @ LUMA
    rmin0, width0, tint0 = DEFAULTS.get(kind, DEFAULTS['acc'])
    res = dict(kind=kind, measured=False)
    lit_px = recv_vis & (((dy > max_d * .7) & (dy <= max_d * 2.5)) | (yb[None, :] < 0))
    if lit_px.sum() < 30: lit_px = recv_vis
    if ok.sum() >= 40 and lit_px.sum() >= 30:
        lit_l = float(np.percentile(lum[lit_px], 60)); lit_c = np.median(ref.rgb[lit_px & (lum >= np.percentile(lum[lit_px], 40))], 0)
        r = np.full(max_d + 1, np.nan, np.float32)
        for d in range(1, max_d + 1):
            m = ok & (dy == d)
            if m.sum() >= 4: r[d] = float(np.median(lum[m])) / max(lit_l, 1e-3)
        good = np.isfinite(r)
        if good.sum() >= 5:
            rr = np.interp(np.arange(max_d + 1), np.nonzero(good)[0], r[good])
            rr = np.clip(rr, 0, 1)
            # 縁のすぐ下(1〜2px)は、影を落とす物の輪郭線が混ざるので使わない。3px 目から
            rr[:3] = rr[3]
            rr = np.maximum.accumulate(rr)                        # 下へ行くほど明るくなる(戻らない)
            rmin = float(rr[3:7].min())
            if rmin < .97:
                width = int(np.argmax(rr >= .97)) if (rr >= .97).any() else max_d
                near = ok & (dy >= 3) & (dy <= 6)
                dark_c = np.median(ref.rgb[near], 0) if near.sum() >= 5 else lit_c * np.array(tint0)
                tint = np.clip(dark_c / np.maximum(lit_c, 1e-3), .3, 1.0)
                prof = np.clip((1 - rr) / max(1e-3, 1 - rmin), 0, 1); prof[0] = prof[1]
                res.update(prof=prof, color=lit_c * tint, lit=lit_c, rmin=round(rmin, 3), width=width, measured=True)
    if not res['measured']:
        d = np.arange(max_d + 1)
        prof = np.clip(1 - d / float(width0), 0, 1) ** 1.3; prof[0] = 1
        lit_c = np.median(ref.rgb[recv_vis], 0) if recv_vis.sum() > 10 else np.array([1, .9, .85], np.float32)
        res.update(prof=prof, color=lit_c * np.array(tint0), lit=lit_c, rmin=rmin0, width=width0)
    res['tint'] = np.clip(res['color'] / np.maximum(res['lit'], 1e-3), .2, 1.0).astype(np.float32)
    if log is not None:
        log['影_' + name] = dict(種類=kind, R00から測った=res['measured'], いちばん暗い所の明るさ=res['rmin'], 幅px=res['width'],
                                 色=[round(float(c), 2) for c in res['color']])
    return res

def make_layer(caster_a, m, under=8, blur_x=1.5):
    """影の層(全キャンバス)。影を落とす物の下の縁から、測った濃さで下へ。物の下(隠れる所)にも少し入れる(揺れた時にすき間が出ない)"""
    H, W = caster_a.shape
    ca = caster_a > .5
    yb = caster_bottom(ca, SMOOTH.get(m.get('kind'), 1))
    Y = np.arange(H)[:, None]
    dy = (Y - yb[None, :]).astype(np.int32)
    prof = m['prof']; n = len(prof)
    a = np.zeros((H, W), np.float32)
    sel = (yb[None, :] >= 0) & (dy >= -under) & (dy < n)
    a[sel] = prof[np.clip(dy[sel], 0, n - 1)]
    if blur_x > 0: a = cv2.GaussianBlur(a, (0, 0), sigmaX=blur_x, sigmaY=.5)
    out = np.zeros((H, W, 4), np.float32); out[..., :3] = m['tint']; out[..., 3] = np.clip(a, 0, 1)   # 色 = 暗くする割合
    return out

def multiply(under_rgb, shadow, mask=None):
    """掛け算で影を重ねる: 下の色 × (1 - 濃さ × (1 - 割合))"""
    a = shadow[..., 3:] * (1 if mask is None else np.clip(mask, 0, 1)[..., None])
    return under_rgb * (1 - a * (1 - shadow[..., :3]))

def apply(receiver, shadow, recv_alpha=None):
    """確認用: 受ける物の形の中だけに影を重ねた画像(休んでいる時の見た目)"""
    s = shadow.copy()
    ra = receiver[..., 3] if recv_alpha is None else recv_alpha
    s[..., 3] *= np.clip(ra, 0, 1)
    return s

def flatten(layer, recv_vis_rest, lit, outline_lum=.55):
    """受ける物の、元の絵の影(焼き込み)を消す: 輪郭線ではない中の画素の明るさを、明るい色にそろえる(色むらは少し残す)"""
    x = layer.copy()
    lum = x[..., :3] @ LUMA; lit_l = float(lit @ LUMA)
    inner = (x[..., 3] > .5) & (lum > outline_lum * lit_l)
    k = np.clip(lit_l / np.maximum(lum, 1e-3), 1, 1.6)
    x[..., :3] = np.where(inner[..., None], np.clip(x[..., :3] * k[..., None], 0, 1), x[..., :3])
    return x

def skirt_profile(layer, ref, body, caster, visible, measurement, log):
    """左右で裾の影の深さが異なる時、肌の明暗の境界を列別に測る。
    裾直下が暗く、その下が連続して明るい列だけを採用。動かす影には肌の絵を転写しない。
    """
    if not measurement['measured'] or measurement['rmin']>.89: return
    yb = caster_bottom(caster>.5,SMOOTH['skirt']).astype(int)
    width=measurement['width']
    if width<7: return
    H,W = visible.shape
    dy = np.arange(1,len(measurement['prof']))[:,None]
    row = np.clip(yb+dy,0,H-1)
    x = np.arange(W)
    lit = body[row,x,:3] @ LUMA
    ratio = (ref.rgb[row,x] @ LUMA)/np.maximum(lit,.01)
    valid = visible[row,x] & (lit>.70) & (yb>0) & (row<H-1)
    dark = valid & (ratio<.87) & (ratio>.5)
    bright = valid & (ratio>.935)
    # 終端をハイライト一画素で誤認しない。
    run=bright[:-3]&bright[1:-2]&bright[2:-1]&bright[3:]
    chosen=run.any(0)&(dark[2:7].sum(0)>=4)
    depth=run.argmax(0)+1
    chosen &= (depth>=.46*width)&(depth<=1.65*width)
    cols=x[chosen]
    if len(cols)<20: return
    good=[]
    for group in np.split(cols,np.flatnonzero(np.diff(cols)>4)+1):
        if len(group)>=8: good.append(group)
    if len(good)<2: return
    medians=[float(np.median(depth[g])) for g in good]
    if max(medians)-min(medians)<max(3,.14*width): return
    use=np.concatenate(good)
    edge=np.interp(x,use,depth[use]+yb[use]).astype(np.float32)
    edge=cv2.GaussianBlur(edge[None,:],(0,0),2.0)[0]
    # 裾の移動に備え脚の端にも少し広げる。スリット列は呼び出し側で除外する。
    weights=np.zeros(W,np.float32)
    for g in good:
        weights=np.maximum(weights,np.clip(1-np.maximum(g[0]-x,x-g[-1])/max(8,width*.75),0,1))
    Y=np.arange(H)[:,None]
    profile=np.clip((edge-Y)/max(3,.18*width),0,1)
    alpha=layer[:,:,3]
    ok=(yb>0)&(Y>=yb-6)&(Y<yb+len(measurement['prof']))
    alpha[:]=np.where(ok,alpha+(profile-alpha)*weights,alpha)
    log['裾の影の深さpx']=medians
