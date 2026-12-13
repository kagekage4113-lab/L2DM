#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""完成した前髪(part_completed_full.png)を、ML2D と同じ割り方で base + 左/中/右の塊に分け、
額の下地・残りの元絵と一緒に出力し、測定器の設定ファイル(config.json)も作る。
使い方: python split_chunks.py パックのフォルダ 完成フォルダ(finish_partの出力) 出力フォルダ
切り口 cut=.534 / baseのフェード .597→.705 / 縦の切れ目 .30,.70付近(隙間の列を自動で探す)は、ML2D実物パーツの測定値。引数で変えられる。
"""
import sys, os, json, argparse, numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from l2dm_common import *

def main(a):
    meta = json.load(open(os.path.join(a.pack, 'meta.json'), encoding='utf-8')); W, H = meta['canvas']
    ref = load_rgba(meta['reference']); rgb = ref[...,:3].astype(np.float32); F, skin = segment_part(ref, meta['part'])
    used = os.path.join(a.done, 'visible_used_mask.png')
    if os.path.exists(used): F = np.array(Image.open(used).convert('L')) > 127   # finish_part が実際に使った範囲
    part = load_rgba(os.path.join(a.done, 'part_completed_full.png')).astype(np.float32)
    col = part[...,:3]; A = part[...,3]/255
    ys, xs = np.where(A > 0.02); bx0, bx1, by0, by1 = xs.min(), xs.max()+1, ys.min(), ys.max()+1; fw, fh = bx1-bx0, by1-by0
    xf = (np.arange(W)[None,:] - bx0)/fw; yf = (np.arange(H)[:,None] - by0)/fh
    # ML2D実物パーツ(hair_front2_base/L/C/R)を測って決めた形式:
    #  描画順: chunk が奥、base が手前(baseのフェードがchunkの切り口に少しかぶさる)
    #  chunk = 水平に「ばっつん」切った毛先(境目はぼかさない)。上端は base が不透明な所に置く
    #  base  = 前髪全体。下側だけ透明にフェードする(切り口より下で 1→0)
    # 揺れて回転しても、chunk の切り口は不透明な base の上に乗るので隙間が出ない。
    cut = a.cut; ok = (yf >= cut)
    def valley(x0):   # 縦の切れ目は、毛先の少ない列(隙間)を探して置く
        lo, hi = int(bx0 + (x0-0.06)*fw), int(bx0 + (x0+0.06)*fw)
        cnt = ((A[int(by0+cut*fh):, lo:hi] > 0.5)).sum(0); return (lo + int(np.argmin(cnt))) if hi > lo else int(bx0 + x0*fw)
    xl, xr = valley(a.xl), valley(a.xr)
    X = np.arange(W)[None,:]*np.ones((H,1))
    pack = lambda al: np.dstack([col.clip(0,255), np.clip(al,0,1)*255]).astype(np.uint8)
    fade = 1 - np.clip((yf - a.f0)/(a.f1 - a.f0), 0, 1)
    a_base = A*fade*np.ones((1,W))
    aL = A*ok*(X < xl); aC = A*ok*((X >= xl) & (X < xr)); aR = A*ok*(X >= xr)
    # 額の下地(見えている肌の最寄りの色を延ばす)
    valid = skin & (ref[...,3] > 0); _, iv = ndi.distance_transform_edt(~valid, return_indices=True)
    skin_rgb = cv2.GaussianBlur(rgb[iv[0], iv[1]], (0,0), 4)
    zone = ndi.binary_dilation((A > 0.5) | F, iterations=3) & (np.arange(H)[:,None] >= by0 + int(0.30*fh))
    fore = np.dstack([skin_rgb.clip(0,255), zone*255]).astype(np.uint8)
    col2, alpha2, ring, d_sk = edge_alpha(ref, F, skin)
    rest = ref.copy(); rest[F | ring, 3] = 0
    os.makedirs(a.out, exist_ok=True); S = lambda arr, n: Image.fromarray(arr).save(os.path.join(a.out, n))
    S(pack(a_base), 'hair_front_base_full.png'); S(pack(aL), 'hair_front_L_full.png'); S(pack(aC), 'hair_front_C_full.png'); S(pack(aR), 'hair_front_R_full.png')
    S(fore, 'forehead_underlay_full.png'); S(rest, 'rest_without_front_hair_full.png')
    piv = {k: [float(bx0 + 0.5*(xa+xb)*fw), float(by0 + a.cut*fh)] for k, (xa, xb) in {'L': (0, (xl-bx0)/fw), 'C': ((xl-bx0)/fw, (xr-bx0)/fw), 'R': ((xr-bx0)/fw, 1)}.items()}
    cfg = dict(reference=os.path.abspath(meta['reference']), roi=[int(max(0,bx0-20)), int(max(0,by0-20)), int(min(W,bx1+20)), int(min(H,by1+20))],
      layers=[dict(file='forehead_underlay_full.png'), dict(file='rest_without_front_hair_full.png'),
              dict(file='hair_front_L_full.png', group='L'), dict(file='hair_front_C_full.png', group='C'), dict(file='hair_front_R_full.png', group='R'),
              dict(file='hair_front_base_full.png')],   # 毛先(ばっつん)が下、base(下側フェード)が手前
      groups={k: dict(pivot=v) for k, v in piv.items()},
      poses={'C右10': {'C':[10,0,0]}, 'C左10': {'C':[-10,0,0]}, 'C回転+6': {'C':[0,0,6]}, 'C回転-6': {'C':[0,0,-6]},
             '全部ゆれ': {'L':[0,0,-6], 'C':[0,0,6], 'R':[0,0,-6]}, '全部ゆれ逆': {'L':[0,0,6], 'C':[0,0,-6], 'R':[0,0,6]}}, out='result')
    json.dump(cfg, open(os.path.join(a.out, 'config.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('出力:', a.out, ' 測定: python measure_parts.py', os.path.join(a.out, 'config.json'))
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('pack'); ap.add_argument('done'); ap.add_argument('out')
    for k, v in dict(cut=.534, f0=.597, f1=.705, xl=.30, xr=.70).items(): ap.add_argument('--'+k, type=float, default=v)
    main(ap.parse_args())
