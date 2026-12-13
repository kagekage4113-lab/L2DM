#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""まぶたの「間のコマ」と、メッシュワープ用データ(.bytes)を作る。

使い方(プロジェクトのルートで):
    python Tools/make_lid_frames.py frames   # 5枚(開き,f1..f4)の間に3枚ずつ → _s{k}_{1..3}.png を作る(17コマ)
    python Tools/make_lid_frames.py warp     # 17コマ → Assets/Openeko/LidWarp/eye_{a,b}_warp.bytes を作る
    python Tools/make_lid_frames.py all      # 上の2つを順に
    python Tools/make_lid_frames.py verify   # 今あるファイルと、作り直した結果の違いを表示(上書きしない)
    オプション: --parts Assets/Openeko/Parts  --out Assets/Openeko/LidWarp  --eyes a b

必要: python3, numpy, opencv-python(cv2), Pillow
前提: Parts に eye_open_{a,b}_{lash,crease,opening}.png と _f1〜_f4.png がある(同じキャンバスの透過PNG)。

.bytes の形式(リトルエンディアン):
    int32 x5: gx, gy, K, W, H  (格子の点数 33x21 / コマ数 17 / 絵の幅・高さ)
    float32 x2 x (K*gx*gy): まつ毛の頂点の位置 [コマ][頂点] = (x, y)  絵の中のピクセル座標(上が原点)
    float32 x2 x (K*gx*gy): 二重の頂点の位置
    int8 x (K*W*H): 目の開きの形の符号つき距離 x4(内側がプラス)
"""
import argparse, os, struct, sys
import numpy as np
import cv2
from PIL import Image

GX, GY = 33, 21         # 格子の点数
SUBS = 3                # 各コマの間に作る枚数
LAYERS = ("lash", "crease", "opening")


def name(eye, layer, k=None):
    base = "eye_open_%s_%s" % (eye, layer)
    return base if k is None else "%s_f%d" % (base, k)


def sub_name(eye, layer, k, j):
    return "eye_open_%s_%s_s%d_%d" % (eye, layer, k, j)


def load(parts, n):
    return np.asarray(Image.open(os.path.join(parts, n + ".png")).convert("RGBA"), dtype=np.float32) / 255.0


def save(parts, n, a):
    Image.fromarray(np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(parts, n + ".png"))


def key_frames(parts, eye, layer):
    return [load(parts, name(eye, layer, None if k == 0 else k)) for k in range(5)]


CENTROID = True   # 2コマの重心のずれを先に合わせてから、流れを求める(動きが大きい2コマでも線を追える)


def _centroid(a):
    w = a[..., 3]; s = w.sum()
    if s < 1e-3: return None
    ys, xs = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    return np.array([(xs * w).sum() / s, (ys * w).sum() / s], np.float32)


def flow(a, b):
    """a(x) ≒ b(x+F(x)) となる F を、透明度から求める(線の動きを追う)。
    CENTROID が True のときは、重心のずれ d を先に引いてから流れを求め、F = d + 残りの流れ にする"""
    d = np.zeros(2, np.float32)
    if CENTROID:
        ca, cb = _centroid(a), _centroid(b)
        if ca is not None and cb is not None: d = (cb - ca).astype(np.float32)
    h, w = a.shape[:2]
    ga = (cv2.GaussianBlur(a[..., 3], (0, 0), 1.2) * 255).astype(np.uint8)
    gb = (cv2.GaussianBlur(b[..., 3], (0, 0), 1.2) * 255).astype(np.uint8)
    if d.any():
        # b'(x) = b(x + d)
        M = np.float32([[1, 0, -d[0]], [0, 1, -d[1]]])
        gb = cv2.warpAffine(gb, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    f = dis.calc(ga, gb, None)
    return f + d[None, None, :]


def remap(img, fx, fy):
    return cv2.remap(img, fx, fy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def premul(a):
    o = a.copy(); o[..., :3] *= o[..., 3:4]; return o


def unpremul(a):
    o = a.copy(); al = np.maximum(o[..., 3:4], 1e-4); o[..., :3] = np.where(o[..., 3:4] > 1e-4, o[..., :3] / al, 0); return o


def interpolate(a, b, t, fab, fba):
    """A と B の途中(t=0..1)の絵。双方向の流れで両側から寄せて混ぜる"""
    h, w = a.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    pa, pb = premul(a), premul(b)
    # 出力 p のとき、A 側は p + t*Fba(p)、B 側は p + (1-t)*Fab(p)(近似)
    ra = remap(pa, gx + t * fba[..., 0], gy + t * fba[..., 1])
    rb = remap(pb, gx + (1 - t) * fab[..., 0], gy + (1 - t) * fab[..., 1])
    return unpremul((1 - t) * ra + t * rb)


def signed_dist_f(frame_rgba):
    """符号つき距離(ピクセル、内側がプラス)。空の絵は、ずっとマイナス"""
    m = (frame_rgba[..., 3] >= 0.5).astype(np.uint8)
    if m.sum() == 0:
        return np.full(m.shape, -31.0, np.float32)
    din = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    dout = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    return np.clip(np.where(m > 0, din - 0.5, -(dout - 0.5)), -31.0, 31.0).astype(np.float32)


def interpolate_shape(a, b, t):
    """目の開き(白い形)用: 2コマの符号つき距離を混ぜて、0のところを切り取る"""
    d = (1 - t) * signed_dist_f(a) + t * signed_dist_f(b)
    o = np.ones(a.shape, np.float32)
    o[..., 3] = np.clip(d + 0.5, 0.0, 1.0)
    return o


def make_frames(parts, eyes):
    for eye in eyes:
        for layer in LAYERS:
            kf = key_frames(parts, eye, layer)
            for k in range(4):
                fab, fba = flow(kf[k], kf[k + 1]), flow(kf[k + 1], kf[k])
                for j in range(1, SUBS + 1):
                    t = j / float(SUBS + 1)
                    img = interpolate_shape(kf[k], kf[k + 1], t) if layer == "opening" else interpolate(kf[k], kf[k + 1], t, fab, fba)
                    save(parts, sub_name(eye, layer, k, j), img)
            print("frames", eye, layer)


def all_frames(parts, eye, layer):
    kf = key_frames(parts, eye, layer)
    out = []
    for k in range(5):
        out.append(kf[k])
        if k < 4:
            for j in range(1, SUBS + 1):
                out.append(load(parts, sub_name(eye, layer, k, j)))
    return out


def track(frames):
    """格子の点を、コマからコマへ流れに乗せて追いかける。戻り値 [K, gx*gy, 2](x,y ピクセル)"""
    h, w = frames[0].shape[:2]
    xs = np.linspace(0, w - 1, GX, dtype=np.float32); ys = np.linspace(0, h - 1, GY, dtype=np.float32)
    gxs, gys = np.meshgrid(xs, ys)
    p = np.stack([gxs.ravel(), gys.ravel()], 1)
    out = [p.copy()]
    for k in range(len(frames) - 1):
        f = flow(frames[k], frames[k + 1])
        fx = cv2.remap(f[..., 0], p[:, 0].reshape(GY, GX), p[:, 1].reshape(GY, GX), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        fy = cv2.remap(f[..., 1], p[:, 0].reshape(GY, GX), p[:, 1].reshape(GY, GX), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        p = p + np.stack([fx.ravel(), fy.ravel()], 1)
        p[:, 0] = np.clip(p[:, 0], 0, w - 1); p[:, 1] = np.clip(p[:, 1], 0, h - 1)
        out.append(p.copy())
    return np.stack(out).astype(np.float32)


def sdf(frame_rgba):
    m = (frame_rgba[..., 3] >= 0.5).astype(np.uint8)
    din = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    dout = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    d = np.where(m > 0, din - 0.5, -(dout - 0.5))
    d = np.clip(np.nan_to_num(d, nan=0.0, posinf=31.0, neginf=-31.0), -31.0, 31.0)
    return np.rint(d * 4.0).astype(np.int8)


def make_warp(parts, out, eye):
    lash = all_frames(parts, eye, "lash"); crease = all_frames(parts, eye, "crease"); op = all_frames(parts, eye, "opening")
    K = len(lash); h, w = lash[0].shape[:2]
    assert K == 17, "17コマ必要です(frames を先に)"
    pl, pc = track(lash), track(crease)
    sd = np.stack([sdf(f) for f in op])
    path = os.path.join(out, "eye_%s_warp.bytes" % eye)
    with open(path, "wb") as f:
        f.write(struct.pack("<5i", GX, GY, K, w, h))
        f.write(pl.astype("<f4").tobytes()); f.write(pc.astype("<f4").tobytes()); f.write(sd.astype("i1").tobytes())
    print("warp", eye, "→", path, os.path.getsize(path), "bytes")
    return path


def read_bytes(path):
    b = open(path, "rb").read()
    gx, gy, K, W, H = struct.unpack("<5i", b[:20]); n = gx * gy; o = 20
    pl = np.frombuffer(b, "<f4", K * n * 2, o).reshape(K, n, 2); o += K * n * 8
    pc = np.frombuffer(b, "<f4", K * n * 2, o).reshape(K, n, 2); o += K * n * 8
    sd = np.frombuffer(b, "i1", K * W * H, o).reshape(K, H, W)
    return pl, pc, sd


def verify(parts, out, eyes):
    import tempfile
    for eye in eyes:
        tmp = tempfile.mkdtemp()
        make_warp(parts, tmp, eye)
        a = read_bytes(os.path.join(out, "eye_%s_warp.bytes" % eye)); b = read_bytes(os.path.join(tmp, "eye_%s_warp.bytes" % eye))
        for nm, x, y in (("まつ毛の頂点", a[0], b[0]), ("二重の頂点", a[1], b[1])):
            d = np.linalg.norm(x - y, axis=2)
            print("[%s] %s: 平均のずれ %.2f px / 最大 %.2f px" % (eye, nm, d.mean(), d.max()))
        d = np.abs(a[2].astype(int) - b[2].astype(int)); print("[%s] 開きの形: 平均 %.2f / 一致しない点 %.2f%%" % (eye, d.mean(), 100.0 * (d > 4).mean()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["frames", "warp", "all", "verify"])
    ap.add_argument("--parts", default="Assets/Openeko/Parts"); ap.add_argument("--out", default="Assets/Openeko/LidWarp")
    ap.add_argument("--eyes", nargs="+", default=["a", "b"])
    ap.add_argument("--no-centroid", action="store_true", help="重心合わせをしない(昔のオペねこと同じ作り方。verify用)")
    a = ap.parse_args()
    global CENTROID
    if a.no_centroid: CENTROID = False
    if a.cmd in ("frames", "all"): make_frames(a.parts, a.eyes)
    if a.cmd in ("warp", "all"):
        os.makedirs(a.out, exist_ok=True)
        for e in a.eyes: make_warp(a.parts, a.out, e)
    if a.cmd == "verify": verify(a.parts, a.out, a.eyes)


if __name__ == "__main__":
    main()
