#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成AIの出力を取り込み、見えている画素を元絵に固定して、描き足し部分だけ採用する。
使い方: python finish_part.py パックのフォルダ 生成画像.png 出力フォルダ
手順: (1) 大きさを合わせる (2) 位置を微調整(ECC) (3) 緑を透過 (4) 見える部分は元絵の画素に置き換え (5) 描き足し部分(元絵に無い所)だけ生成を採用
出力: part_completed_full.png / completion_mask.png / report.json
report の model_match = 生成が元絵の見える部分をどれだけ保ったか(固定する前)。プロンプト改善の指標。
"""
import sys, os, json, numpy as np, cv2
from PIL import Image
from l2dm_common import *
from scipy import ndimage as ndi

def main(pack, gen_p, out):
    os.makedirs(out, exist_ok=True)
    meta = json.load(open(os.path.join(pack, 'meta.json'), encoding='utf-8')); W, H = meta['canvas']
    ref = load_rgba(meta['reference']); F, skin = segment_part(ref, meta['part'])
    gen = np.array(Image.open(gen_p).convert('RGB')); notes = []
    gh, gw = gen.shape[:2]
    if abs(gw/gh - W/H) > 0.02: notes.append('縦横比が元絵と違う(%dx%d)。位置合わせが当てにならない' % (gw, gh))
    if (gw, gh) != (W, H): gen = np.array(Image.fromarray(gen).resize((W, H), Image.LANCZOS)); notes.append('大きさを %dx%d から合わせた' % (gw, gh))
    # 位置の微調整: 元絵の見える部分の明るさ画像に、生成を重ねる(ECC, アフィン)。失敗したらそのまま
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)); F_al = F.copy(); F_al[:80] = False   # 位置合わせには、頭頂付近(生成の丸みと元絵がずれやすい)を使わない
    Fd = cv2.dilate(F_al.astype(np.uint8), kern)
    # 比べる相手: 元絵の「見える部分 F だけ」を緑の背景に置いた画像(生成は F 以外を緑にしてあるはず)
    ref_on_green = np.zeros((H, W, 3), np.uint8); ref_on_green[:] = (0, 255, 0); ref_on_green[F] = ref[...,:3][F]
    a_ref = (cv2.cvtColor(ref_on_green, cv2.COLOR_RGB2GRAY).astype(np.float32)/255) ** 0.5
    a_gen = (cv2.cvtColor(gen, cv2.COLOR_RGB2GRAY).astype(np.float32)/255) ** 0.5
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-7)
    wm = np.eye(2, 3, dtype=np.float32); aligned = gen; shift = [0.0, 0.0, 1.0]
    try:
        sc = 0.25; blur = lambda im, s_: cv2.GaussianBlur(im, (0, 0), s_)
        w0 = np.eye(2, 3, dtype=np.float32)
        cc0, w0 = cv2.findTransformECC(cv2.resize(blur(a_ref, 3), None, fx=sc, fy=sc), cv2.resize(blur(a_gen, 3), None, fx=sc, fy=sc), w0,
                                       cv2.MOTION_TRANSLATION, crit, cv2.resize(Fd, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST), 3)
        wm[:, 2] = w0[:, 2] / sc
        cc, wm = cv2.findTransformECC(blur(a_ref, 1.2), blur(a_gen, 1.2), wm, cv2.MOTION_AFFINE, crit, Fd, 5)
        aligned = cv2.warpAffine(gen, wm, (W, H), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        shift = [float(wm[0,2]), float(wm[1,2]), float(np.sqrt(abs(np.linalg.det(wm[:, :2]))))]; notes.append('ECC相関 %.3f' % cc)
        if abs(shift[2]-1) > 0.08 or max(abs(shift[0]), abs(shift[1])) > 0.1*min(W, H):
            notes.append('位置合わせの結果が大きすぎる。失敗の疑い(そのまま使わず生成をやり直すこと)')
    except cv2.error as e: notes.append('位置合わせに失敗(そのまま使う): ' + str(e)[:80])
    # 生成が元絵の見える部分をどれだけ保ったか(固定する前)
    a_key, gen_rgb = chroma_key(aligned)
    d = np.abs(gen_rgb - ref[...,:3].astype(np.float32)).max(2)
    model_match = float(((d <= 24) & F).sum() / F.sum()); gen_fg_in_F = float((a_key[F] > 0.5).mean())
    # 元絵の見える部分 F のうち、生成が「前髪」と見なした所だけを使う(眉の線・耳のふちなど、前髪でないものを外す)
    F0 = F.copy(); gen_fg = ndi.binary_dilation(a_key > 0.5, iterations=3)
    F = ndi.binary_opening(F & gen_fg, iterations=1)
    lab_, n_ = ndi.label(F); F = lab_ == (1 + int(np.argmax(ndi.sum(F, lab_, range(1, n_+1)))))
    notes.append('元絵の見える部分のうち、生成の前景と重ならず外した画素: %d' % int(F0.sum() - F.sum()))
    Image.fromarray((F*255).astype(np.uint8)).save(os.path.join(out, 'visible_used_mask.png'))
    # 固定: 見える部分は元絵の画素。描き足しは「生成の前景 かつ 見える部分の外」
    col, alpha, ring, d_sk = edge_alpha(ref, F, skin)
    comp_mask = (a_key > 0.5) & ~F & ~ring
    comp_mask = cv2.morphologyEx(comp_mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    # 描き足しの縁は 1px ぼかす。見える部分との境は、見える側を優先
    soft = cv2.GaussianBlur((comp_mask | F).astype(np.float32), (0, 0), 0.8) * a_key   # 見える部分に接する側はぼかさない(縦の細い線を防ぐ)
    out_rgb = col.copy(); out_a = alpha.copy()
    # 箱の切り口(元絵の髪が箱の外へ続いている縁)は、人工の境目。そこは元絵への固定を弱め、生成となじませる(幅10px)
    outside_hair = (ref[...,3] > 0) & ~skin & ~F
    art_edge = ndi.binary_dilation(outside_hair, iterations=2) & F
    w = np.clip(ndi.distance_transform_edt(~art_edge) / 10.0, 0, 1)
    blend = F & (w < 1) & (a_key > 0.5)
    out_rgb[blend] = (w[blend, None]*col[blend] + (1-w[blend, None])*gen_rgb[blend])
    use = comp_mask & (alpha < 0.5)
    out_rgb[use] = gen_rgb[use]; out_a[use] = np.maximum(out_a[use], soft[use])
    res = np.dstack([out_rgb.clip(0, 255), out_a * 255]).astype(np.uint8)
    Image.fromarray(res).save(os.path.join(out, 'part_completed_full.png'))
    Image.fromarray((comp_mask * 255).astype(np.uint8)).save(os.path.join(out, 'completion_mask.png'))
    rep = dict(seam_blend_px=int(((F & (w < 1) & (a_key > 0.5))).sum()), model_match_in_visible=round(model_match, 4), generated_foreground_covers_visible=round(gen_fg_in_F, 4),
               visible_px=int(F.sum()), completion_px=int(comp_mask.sum()), alignment_shift_dx_dy_scale=shift, notes=notes)
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
if __name__ == '__main__':
    if len(sys.argv) < 4: raise SystemExit(__doc__)
    main(*sys.argv[1:4])
