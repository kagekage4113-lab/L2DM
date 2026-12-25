"""Export rigid forearms only when both hanging sleeves can be isolated."""
import cv2
import numpy as np
import ldlib as L


def _fill_holes(alpha, span, pivot_y):
    # 親指と指の間の小さい穴を、検出用のマスクだけ埋める。穴の横の細い指が縮めた時に切れて、手が2つに分かれるのを防ぐ。
    # 袖と胴の間の細長いすき間は、腕と服を分ける手がかりなので埋めない(肘より十分下の、小さく短い穴だけ)。
    count, labels, stats, _ = cv2.connectedComponentsWithStats((alpha <= .60).astype('uint8'), connectivity=4)
    holes = [i for i in range(1, count) if stats[i, 4] < (.07 * span) ** 2 and max(stats[i, 2], stats[i, 3]) < .13 * span
             and stats[i, 1] > pivot_y + .35 * span and stats[i, 0] > 0 and stats[i, 1] + stats[i, 3] < alpha.shape[0]]
    return np.where(np.isin(labels, holes), 1, alpha) if holes else alpha


def _find_pair(alpha, span, pivot_y):
    # 肘の少し上から見る。袖口と服の短い接触は、検出用のマスクだけ縮めて分離する。
    start = pivot_y - round(.07 * span)
    if start < 0 or pivot_y >= len(alpha): return None
    slab = _fill_holes(alpha, span, pivot_y)[start:]
    for ratio in (0, .012, .024, .036):
        r = round(ratio * span)
        m = (slab > (.60 if r else .25)).astype('uint8')
        if r:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r + 1, 2*r + 1))
            m = cv2.erode(m, kernel)
        count, labels, stats, centers = cv2.connectedComponentsWithStats(m)
        found = []
        for side in 'LR':
            ids = [i for i in range(1, count) if stats[i, 1] < pivot_y - start
                   and .60 * span < stats[i, 3] < 1.55 * span
                   and stats[i, 2] < .55 * span and stats[i, 4] > .04 * span**2
                   and (centers[i, 0] < alpha.shape[1] / 2) == (side == 'L')]
            if len(ids) != 1: break
            idx = ids[0]
            row = np.flatnonzero(labels[pivot_y - start] == idx)
            if not row.size or not .06 * span < len(row) + 2*r < .28 * alpha.shape[1]: break
            # 下端で途中切れする胴や、左右の脚を腕とみなさない。
            if stats[idx, 1] + stats[idx, 3] >= len(slab): break
            found.append((side, idx, int(round((row[0] + row[-1]) / 2))))
        if len(found) != 2: continue
        left, right = [v[2] for v in found]
        if right - left < .55 * span or (alpha[pivot_y, left:right] > .5).mean() < .40: continue
        gap = alpha[pivot_y, left:right] < .25
        mid = len(gap) // 2
        if not gap[:mid].any() or not gap[mid:].any(): continue
        if r:
            # 元の輪郭画素を最寄りの芯に戻す。服や隣の部品へ膨張させない。
            dist, near = cv2.distanceTransformWithLabels(1-m, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_CCOMP)
            ids = np.zeros(near.max()+1, np.int32)
            ids[near[m > 0]] = labels[m > 0]
            labels = np.where((slab > 0) & (dist <= 2*r+3), ids[near], 0)
        return found, labels, start, r
    return None


def split(parts, waist, chest=None):
    if 'body' not in parts: return None
    b, f = parts['body'], parts.get('body_front')
    alpha = b[..., 3] if f is None else np.maximum(b[..., 3], f[..., 3])
    box = L.bbox(b[..., 3], .5)
    if box is None: return None
    top = box[1]
    if not waist:
        # ズボンや一体の服は胸の位置から胴の長さを見積もり、実際の袖の分離で検証。
        if not chest or not chest.get('L') or not chest.get('R'): return None
        chest_y = (chest['L'][1] + chest['R'][1]) / 2
        waist = top + round((chest_y - top) * 1.8)
    span = int(waist - top)
    if span < 100: return None
    pivot_y = int(waist - round(span * .07))
    pair = _find_pair(alpha, span, pivot_y)
    if pair is None: return None
    found, labels, start, r = pair
    source = b if f is None else np.where((f[..., 3] > b[..., 3])[..., None], f, b)
    body, front = b.copy(), f.copy() if f is not None else None
    arms, elbows = {}, []
    yy = np.arange(len(b))[:, None]
    for side, idx, x in found:
        region = np.zeros(alpha.shape, bool)
        region[start:] = labels == idx
        if not r:
            region = cv2.dilate(region.astype('uint8'), np.ones((5,5),np.uint8)) > 0
        arm = source.copy()
        arm[..., 3] *= region * np.clip((yy - pivot_y + 6) / 4, 0, 1)
        if L.bbox(arm[..., 3], .5) is None: return None
        cut = region * np.clip((yy - pivot_y - 2) / 4, 0, 1)
        body[..., 3] *= 1 - cut
        if front is not None: front[..., 3] *= 1 - cut
        arms['forearm_' + side] = arm
        elbows.append(dict(name='forearm_' + side, pivot=[x, pivot_y], side=1 if side == 'L' else -1))
    return body, front, arms, elbows

