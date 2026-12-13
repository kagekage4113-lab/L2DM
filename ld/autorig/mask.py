"""マスク(アルファ)の読み込みと比べ方。キャラ名では分岐しない。"""
import os
import numpy as np
from PIL import Image


class PartError(Exception):
    """対象名と理由が分かるエラー。"""


def load_alpha(path, name=None):
    """PNG のアルファを 0〜255 の uint8 で返す。無い・空なら PartError。"""
    tag = name or os.path.basename(path)
    if not os.path.exists(path):
        raise PartError(f'{tag}: 画像がありません: {path}')
    im = Image.open(path)
    if im.mode != 'RGBA':
        im = im.convert('RGBA')
    a = np.array(im)[..., 3]
    if a.size == 0 or int(a.max()) == 0:
        raise PartError(f'{tag}: 画像が空です(不透明な画素がありません): {path}')
    return a


def to_mask(alpha_u8, threshold):
    """threshold は 0〜1。alpha/255 > threshold を「絵がある」とする(ldlib.bbox と同じ向き)。"""
    return alpha_u8.astype(np.float32) / 255.0 > threshold


def bbox(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def iou(a, b):
    inter = int(np.count_nonzero(a & b)); uni = int(np.count_nonzero(a | b))
    return (inter / uni if uni else 1.0), inter, uni


def components(mask):
    """4近傍のラベリング(scipy なしで動く簡単な実装)。(labels, 各成分の画素数リスト)"""
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32); sizes = []
    cur = 0
    for y0 in range(h):
        row = mask[y0]
        for x0 in np.flatnonzero(row & (lab[y0] == 0)):
            if lab[y0, x0]:
                continue
            cur += 1; n = 0; stack = [(y0, x0)]; lab[y0, x0] = cur
            while stack:
                y, x = stack.pop(); n += 1
                for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = cur; stack.append((yy, xx))
            sizes.append(n)
    return lab, sizes


def largest_component(mask, min_ratio=0.0):
    """いちばん大きい成分だけ残す。min_ratio 以上の大きさの成分は残す(0 なら最大のみ)。"""
    lab, sizes = components(mask)
    if not sizes:
        return mask.copy(), sizes
    big = int(np.argmax(sizes)) + 1
    keep = np.zeros(len(sizes) + 1, bool); keep[big] = True
    if min_ratio > 0:
        for i, s in enumerate(sizes):
            if s >= min_ratio * sizes[big - 1]:
                keep[i + 1] = True
    return keep[lab], sizes
