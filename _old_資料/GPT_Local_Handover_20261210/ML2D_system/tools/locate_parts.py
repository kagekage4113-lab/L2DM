#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPTが立ち絵を「その場で編集」して切り出したパーツ(倍率1・平行移動だけ)が、立ち絵のどこにあるかを探す。
他のパーツに隠れている部品(後ろ髪・顔の土台・首・横髪)でも、見えている部分の画素の一致数が最大の位置を選ぶ。
  python Tools/locate_parts.py --standing 立ち絵.png --parts DIR --names hair_back neck ... [--tol 24]
出力: 名前 → 左上(x,y)、見えている画素のうち一致した割合(隠れ分があるので100%にはならない)。JSON も --json で書ける。
仕組み: 色を32色にまとめ、色ごとの2値画像の相互相関を足して「一致画素数」の地図を作る(1/4の大きさで粗く → 元の大きさで±6px を厳密に)。
"""
import argparse, json, os, sys
import numpy as np, cv2
from PIL import Image

def load(p): return np.asarray(Image.open(p).convert('RGBA'))

def locate(S, P, tol=24, K=32):
    H, W = S.shape[:2]; h, w = P.shape[:2]
    rgb = S[..., :3].reshape(-1, 3).astype(np.float32)
    idx = np.random.RandomState(0).choice(len(rgb), min(60000, len(rgb)), replace=False)
    _, _, cent = cv2.kmeans(rgb[idx], K, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5), 2, cv2.KMEANS_PP_CENTERS)
    def quant(img):
        d = ((img[..., None, :3].astype(np.float32) - cent[None, None]) ** 2).sum(-1)
        return d.argmin(-1)
    qs = quant(S); qp = quant(P); ap = P[..., 3] > 230
    f = 0.25
    sh, sw = int(H * f), int(W * f); ph, pw = max(4, int(h * f)), max(4, int(w * f))
    score = None
    for k in range(K):
        a = cv2.resize((qs == k).astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA)
        b = cv2.resize(((qp == k) & ap).astype(np.float32), (pw, ph), interpolation=cv2.INTER_AREA)
        if b.sum() < 1: continue
        r = cv2.matchTemplate(a, b, cv2.TM_CCORR)
        score = r if score is None else score + r
    # 粗い地図の上位の山を何個か拾って(近い山は1つに)、それぞれ元の大きさで厳密に数え直し、いちばん一致数の多いものを選ぶ
    sc = score.copy(); peaks = []
    for _ in range(8):
        _, v, _, mx = cv2.minMaxLoc(sc)
        if v <= 0: break
        peaks.append(mx)
        x0, y0 = max(0, mx[0] - 6), max(0, mx[1] - 6)
        sc[y0:mx[1] + 7, x0:mx[0] + 7] = 0
    # 輪郭(縁の5px)の一致は重く数える: 肌のような平らな色は、どこに置いても一致数が稼げてしまうため
    edge = ap & ~cv2.erode(ap.astype(np.uint8), np.ones((11, 11), np.uint8)).astype(bool)
    best = (-1, 0, 0)
    for mx in peaks:
        cx, cy = int(mx[0] / f), int(mx[1] / f)
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                x, y = cx + dx, cy + dy
                if x < 0 or y < 0 or x + w > W or y + h > H: continue
                diff = np.abs(S[y:y + h, x:x + w, :3].astype(int) - P[..., :3].astype(int)).sum(-1)
                ok = diff < tol * 3
                n = int((ok & ap).sum()) + 8 * int((ok & edge).sum())
                if n > best[0]: best = (n, x, y)
    n, x, y = best
    diff = np.abs(S[y:y + h, x:x + w, :3].astype(int) - P[..., :3].astype(int)).sum(-1)
    return x, y, int(((diff < tol * 3) & ap).sum()) / max(1, int(ap.sum()))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--standing', required=True); ap.add_argument('--parts', required=True)
    ap.add_argument('--names', nargs='+', required=True); ap.add_argument('--tol', type=float, default=24); ap.add_argument('--json')
    a = ap.parse_args(); S = load(a.standing); res = {}
    for n in a.names:
        p = os.path.join(a.parts, n + '.png')
        if not os.path.exists(p): print('(なし)', n); continue
        x, y, fr = locate(S, load(p), a.tol); res[n] = dict(x=x, y=y, match=round(fr, 3))
        print('%-14s 左上(%4d,%4d)  見えている画素の一致 %.0f%%' % (n, x, y, fr * 100))
    if a.json: json.dump(res, open(a.json, 'w'), ensure_ascii=False, indent=1)

if __name__ == '__main__': main()
