#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""パーツ画像の検査。GPT などが出した絵を Unity に取り込む前に、規約どおりかを確かめる。

使い方(プロジェクトのルートで):
    python Tools/check_parts.py                       # Assets/Openeko/Parts を検査
    python Tools/check_parts.py --parts 新キャラ/Parts   # 別の場所を検査
    python Tools/check_parts.py --no-lids            # まぶたの間のコマ(_s/_m)の確認を省く
    python Tools/check_parts.py --skip ear_L ear_R   # このキャラに無いパーツを必須から外す(人間のキャラの耳など)
    python Tools/check_parts.py --extra ribbon hair_tube_L hair_tube_R   # このキャラ専用のパーツを「規約外」の警告から外す

結果は ERROR(直さないと動かない) / WARN(見て判断) / OK で表示。ERROR があると終了コード 1。
必要: python3, numpy, Pillow
"""
import argparse, os, re, sys
import numpy as np
from PIL import Image

EYES = ("a", "b")
EYE_LAYERS = ("white", "iris", "lash", "crease", "lowerlash", "opening")
LID_LAYERS = ("lash", "crease", "opening")
VOWELS = ("a", "i", "u", "e", "o", "closed")
BROWS = ("normal", "joy", "sad", "angry")
SINGLE = ["body", "body_back", "collar_back", "neck", "face_base", "hair_back", "hair_front",
          "hair_side_L", "hair_side_R", "ear_L", "ear_R", "cheek"]
OPTIONAL = {"headset", "mouth_smile", "mouth_frown", "mouth_flat", "hair_front2", "hair_front2_base", "hair_front2_L",
            "hair_front2_C", "hair_front2_R", "hair_back2", "eye_open_a_lash_smile", "eye_open_b_lash_smile"}

errors, warns = [], []
def E(m): errors.append(m)
def W(m): warns.append(m)


def expected_names(lids):
    n = list(SINGLE)
    n += ["mouth_" + v for v in VOWELS]
    n += ["brow_%s_%s" % (b, e) for b in BROWS for e in EYES]
    for e in EYES:
        n.append("eye_open_" + e)
        n += ["eye_open_%s_%s" % (e, l) for l in EYE_LAYERS]
        n += ["eye_open_%s_%s_f%d" % (e, l, k) for l in LID_LAYERS for k in range(1, 5)]
    return n


def load(p):
    im = Image.open(p)
    if im.mode != "RGBA":
        W("%s: RGBA ではありません(%s)。透過が失われている恐れ" % (os.path.basename(p), im.mode))
    return np.asarray(im.convert("RGBA"))


def bbox(a):
    ys, xs = np.nonzero(a[..., 3] > 8)
    if len(xs) == 0: return None
    return xs.min(), ys.min(), xs.max(), ys.max()


def fringe(a):
    """半透明の縁の色が、中身と極端に違う(白い縁など)かを見る。戻り値: 差(0〜255)"""
    al = a[..., 3]
    edge = (al > 10) & (al < 245); core = al >= 245
    if edge.sum() < 30 or core.sum() < 30: return 0.0
    lum = a[..., :3].astype(np.float32).mean(axis=2)
    return float(lum[edge].mean() - lum[core].mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="Assets/Openeko/Parts"); ap.add_argument("--no-lids", action="store_true")
    ap.add_argument("--skip", nargs="*", default=[]); ap.add_argument("--extra", nargs="*", default=[])
    a = ap.parse_args()
    files = {os.path.splitext(f)[0]: os.path.join(a.parts, f) for f in os.listdir(a.parts) if f.lower().endswith(".png")}
    exp = [n for n in expected_names(not a.no_lids) if n not in a.skip]

    # 1) 名前
    for n in exp:
        if n not in files: E("足りない: %s.png" % n)
    known = set(exp) | OPTIONAL | set(a.extra) | set(a.skip)
    for n in sorted(files):
        if n in known or re.search(r"_(s\d_\d|m\d)$", n): continue
        if re.search(r"(コピー|copy|\(\d+\))", n, re.I): W("コピーらしいファイル: %s.png(消し忘れ?)" % n)
        else: W("規約にない名前: %s.png" % n)

    imgs = {}
    for n, p in files.items():
        try: imgs[n] = load(p)
        except Exception as ex: E("%s.png が開けません: %s" % (n, ex))

    # 2) 空の絵・縁・白いフリンジ
    for n, im in imgs.items():
        bb = bbox(im)
        if bb is None:
            if re.search(r"opening_(f4|s3_\d|m3)$", n): continue     # ほぼ閉じたときの「目の開き」は空で正しい
            E("%s.png: 何も描かれていません(完全に透明)" % n); continue
        h, w = im.shape[:2]
        big = n in ("body", "body_back", "collar_back", "cheek")
        if re.match(r"(hair_|face_base|ear_)", n) and (bb[0] == 0 or bb[1] == 0 or bb[2] == w - 1 or bb[3] == h - 1):
            W("%s.png: 絵が画像の縁に触れています(切れている恐れ)" % n)
        fr = fringe(im)
        if fr > 70: W("%s.png: 縁が中身より明るい(白いフリンジの疑い。差 %.0f)" % (n, fr))

    # 3) 目の層は、左右それぞれ同じ大きさ
    for e in EYES:
        sizes = {}
        for n, im in imgs.items():
            if n.startswith("eye_open_%s" % e): sizes.setdefault(im.shape[1::-1], []).append(n)
        if len(sizes) > 1:
            main_size = max(sizes, key=lambda s: len(sizes[s]))
            for s, names in sizes.items():
                if s != main_size: E("目(%s)の大きさが揃っていません: %s は %s(多数派は %s)" % (e, ", ".join(sorted(names)[:4]), s, main_size))

    # 5) まぶたの並び(開き→f1..f4):目の開きの面積は減り続ける。まつ毛は下がり続ける
    for e in EYES:
        seq = ["eye_open_%s_opening" % e] + ["eye_open_%s_opening_f%d" % (e, k) for k in range(1, 5)]
        if all(s in imgs for s in seq):
            ar = [int((imgs[s][..., 3] > 127).sum()) for s in seq]
            if any(ar[i] <= ar[i + 1] and ar[i] > 0 for i in range(4)): E("目(%s)の開きの面積が減っていません: %s(f の順番か、絵の入れ違い)" % (e, ar))
            if ar[0] < 200: W("目(%s)の開きが小さすぎます(面積 %d)" % (e, ar[0]))
        ls = ["eye_open_%s_lash" % e] + ["eye_open_%s_lash_f%d" % (e, k) for k in range(1, 5)]
        if all(s in imgs for s in ls):
            cy = []
            for s in ls:
                bb = bbox(imgs[s]); cy.append(None if bb is None else (bb[1] + bb[3]) / 2.0)
            if None not in cy and any(cy[i] > cy[i + 1] + 1 for i in range(4)): E("目(%s)のまつ毛が下がっていません: %s" % (e, [round(c, 1) for c in cy]))

    # 6) 左右の差
    for l in ("opening", "iris", "lash"):
        na, nb = "eye_open_a_" + l, "eye_open_b_" + l
        if na in imgs and nb in imgs:
            ra, rb = (imgs[na][..., 3] > 127).sum(), (imgs[nb][..., 3] > 127).sum()
            if max(ra, rb) > 0 and abs(ra - rb) / float(max(ra, rb)) > 0.25: W("目の %s の左右で面積が大きく違います(a=%d / b=%d)。a/b の入れ違いかも" % (l, ra, rb))

    # 7) 間のコマ
    if not a.no_lids:
        for e in EYES:
            for l in LID_LAYERS:
                miss = [k for k in range(4) for j in (1, 2, 3) if "eye_open_%s_%s_s%d_%d" % (e, l, k, j) not in files]
                if miss: W("目(%s)の %s の間のコマが足りません(%d枚)。Tools/make_lid_frames.py frames で作る" % (e, l, len(miss)))

    print("検査: %s(%d 枚)" % (a.parts, len(files)))
    for m in errors: print("ERROR", m)
    for m in warns: print("WARN ", m)
    print("結果: ERROR %d / WARN %d" % (len(errors), len(warns)))
    if not errors and not warns: print("OK")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
