"""採点。観測(observe.py)は候補によらず固定。数値は丸める前に判定に使う。"""
import numpy as np

def face_scores(obs, cand_rgba):
    """あごの線の一致。左ほお・あご先・右ほおの3つに分けて、高さの帯の重なり(IoU)と最大ずれpx。"""
    jaw = obs['jaw']; d = obs['eye_dist']; cx = obs['eye_mid'][0]
    from .observe import jaw_profile, cand_skin
    cp = jaw_profile(cand_skin(cand_rgba), obs['seed'], sorted(jaw), obs['y0'], obs['y1'])
    zones = dict(左ほお=lambda x: x < cx - .3 * d, あご先=lambda x: abs(x - cx) <= .3 * d, 右ほお=lambda x: x > cx + .3 * d)
    res = {}
    for name, f in zones.items():
        xs = [x for x in jaw if f(x)]
        if len(xs) < 5: res[name] = dict(観測列=len(xs), IoU=None, 最大ずれpx=None); continue
        hr = np.array([jaw[x] - obs['y0'] for x in xs], np.float32)
        hc = np.array([cp.get(x, obs['y1']) - obs['y0'] if x in cp else 0 for x in xs], np.float32)
        miss = sum(1 for x in xs if x not in cp)
        iou = float(np.minimum(hr, hc).sum() / max(1., np.maximum(hr, hc).sum()))
        dev = np.abs(hr - hc)
        res[name] = dict(観測列=len(xs), IoU=iou, 最大ずれpx=float(dev.max()), 平均ずれpx=float(dev.mean()), 線なし列=miss)
    allx = sorted(jaw)
    if allx:
        dv = [abs(jaw[x] - cp[x]) for x in allx if x in cp]
        res['全体'] = dict(観測列=len(allx), 最大ずれpx=float(max(dv)) if dv else None,
                         最大ずれ_目の間隔比=float(max(dv) / d) if dv else None)
    return res


def holes_and_protrusion(obs, cand_rgba):
    """見えている顔の肌(元絵)を候補がおおっていない画素(穴)と、あごの線より下へ出た画素(突出)。観測列だけ。"""
    a = cand_rgba[..., 3] > .5; sk = obs['skin']; hole = prot = 0
    for x, y in obs['jaw'].items():
        col = a[obs['y0']:y, x]; hole += int((~col & sk[obs['y0']:y, x]).sum())
        prot += int(a[y + 3:obs['y1'], x].sum())    # 線の太さぶん(3px)は許す
    return dict(穴px=hole, 突出px=prot)
