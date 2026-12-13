# -*- coding: utf-8 -*-
"""型A(オペねこ型)パイプラインの共通部品。 Claude 2026-12-10  必要: numpy, opencv-python, scipy, Pillow"""
import numpy as np, cv2, json
from PIL import Image
from scipy import ndimage as ndi

def load_rgba(p): return np.array(Image.open(p).convert('RGBA'))
def is_skin(rgb, al=None):
    lum = 0.299*rgb[...,0] + 0.587*rgb[...,1] + 0.114*rgb[...,2]
    m = (lum > 165) & (rgb[...,0] > rgb[...,2] + 6) & (rgb[...,1] > rgb[...,2] + 4)
    return ndi.binary_opening(m & (True if al is None else al > 0), iterations=1)

# 部品の定義。box = 元絵の画素座標(目視で決めた範囲)。型が増えたらここに足す
PARTS = {
  "front_hair": dict(box=[585, 50, 775, 296], extra_boxes=[[640, 296, 715, 322]],
                     note="前髪の束(額の上から垂れる部分)。目・まつ毛・眉は含めない"),
}

def segment_part(ref, name):
    """元絵から、その部品の「見えている画素」の領域 F(bool)を求める。箱の中の、肌でない不透明画素"""
    H, W = ref.shape[:2]; rgb = ref[...,:3].astype(np.float32); al = ref[...,3]
    skin = is_skin(rgb, al); hair = (al > 0) & ~skin
    d = PARTS[name]; F = np.zeros((H, W), bool)
    x0, y0, x1, y1 = d['box']; F[y0:y1, x0:x1] = True
    for (a, b, c, e) in d.get('extra_boxes', []): F[b:e, a:c] = True
    F &= hair
    F = ndi.binary_fill_holes(ndi.binary_opening(F, iterations=1))
    lab, n = ndi.label(F); sizes = ndi.sum(F, lab, range(1, n+1)); F = lab == (1 + int(np.argmax(sizes)))
    return F, skin

def edge_alpha(ref, F, skin):
    """肌に接する縁だけ、アルファを混合比から求め、色は内部の色にする。戻り: (col[H,W,3], alpha[H,W] 0..1, ring)"""
    rgb = ref[...,:3].astype(np.float32); al = ref[...,3].astype(np.float32)/255
    ero = ndi.binary_erosion(F, iterations=3)
    _, ii = ndi.distance_transform_edt(~ero, return_indices=True); hair_ref = rgb[ii[0], ii[1]]
    d_sk, si = ndi.distance_transform_edt(~skin, return_indices=True); skin_ref = rgb[si[0], si[1]]
    near = (d_sk <= 2.5) & F
    a_mix = np.clip(np.linalg.norm(skin_ref-rgb, axis=2)/(np.linalg.norm(skin_ref-hair_ref, axis=2)+1e-3), 0, 1)
    alpha = F.astype(np.float32)*al; alpha[near] = np.minimum(alpha[near], a_mix[near])
    ring = ndi.binary_dilation(F, iterations=1) & ~F & ~skin & (d_sk <= 3)
    alpha[ring] = np.clip(a_mix[ring]*0.5, 0, 1)*al[ring]
    col = rgb.copy(); e = near | ring; col[e] = hair_ref[e]
    return col, alpha, ring, d_sk

def chroma_key(rgb, g_min=150, rb_max=110):
    """緑背景(#00FF00)を透過にする。戻り: (alpha 0..1, despill した rgb)。縁の緑かぶりは、緑を赤青の大きい方まで落として消す"""
    r, g, b = rgb[...,0].astype(np.float32), rgb[...,1].astype(np.float32), rgb[...,2].astype(np.float32)
    greenness = g - np.maximum(r, b)
    a = 1 - np.clip((greenness - 40) / 110.0, 0, 1)
    out = rgb.astype(np.float32).copy(); out[...,1] = np.minimum(g, np.maximum(r, b) + 6)
    return a, out

def smoothstep(x, a, b):
    t = np.clip((x - a)/max(1e-6, b - a), 0, 1); return t*t*(3 - 2*t)
