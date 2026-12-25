# 緑背景の画像から、パーツを抜き出す(共通の処理)。透明度は緑っぽさから決め、色は「緑と混ざった分」を差し引いて本来の色に戻す。
# python key_unmix.py 入力画像 出力PNG [元絵の幅 高さ]
import sys, numpy as np, cv2
from PIL import Image
def inside_weight(gr, start=30, width=150, band=3, flood_th=60, flood_px=10):
    """背景の緑から band px より内側を 1 にする重み。
    緑のスカートや緑の瞳など、絵の中の緑は背景と輪郭線で隔てられているので、
    緑っぽさだけで透明にしたり緑を抑えたりしない。背景に接する縁(band px)だけを従来どおり抜く。
    毛先のすき間のような細い緑(純粋な緑まで届かない)は、背景から緑っぽさ flood_th 以上の画素を伝って
    flood_px px までを背景の続きとみなす(輪郭線で隔てられた服の緑には届かない)。"""
    bg = gr > start + .8 * width
    if not bg.any() or band is None: return np.zeros(gr.shape, np.float32)
    if flood_px:
        conn = gr > flood_th; k = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        for _ in range(int(flood_px)):
            nb = cv2.dilate(bg.astype(np.uint8), k).astype(bool) & conn
            if (nb == bg).all(): break
            bg = nb | bg
    d = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 3)
    t = np.clip((d - band) / 2.0, 0, 1)
    return (t * t * (3 - 2 * t)).astype(np.float32)

def key_unmix(rgb, W=None, H=None, start=30, width=150, solid_th=0.9, strong_despill=False, band=3, keep_from=15, keep_full=40):
    """start/width: 緑っぽさがいくつから透明になり始め、どれだけで消え切るか。明るい色の縁に緑が残るときは start を下げる
    band: 背景から何 px までを縁として抜くか。None で従来どおり(画像全体を緑っぽさだけで抜く)
    keep_from/keep_full: 内側で、緑っぽさ(G-max(R,B))がいくつから元の色を残し始め、いくつで元の色のままにするか"""
    im = rgb.astype(np.float32)
    gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2])
    B = np.median(im[gr > 200], 0) if (gr > 200).any() else np.array([0, 255, 0], np.float32)   # 実際の背景の緑
    inner = inside_weight(gr, start, width, band)
    a = np.maximum(1 - np.clip((gr - start) / float(width), 0, 1), inner)
    # 混ざった色 P = a*C + (1-a)*B → C = (P - (1-a)B) / a
    # 不透明な所: 緑かぶりを抑える
    C = im.copy()
    C[..., 1] = np.minimum(C[..., 1], np.maximum(C[..., 0], C[..., 2]))
    if strong_despill:   # 緑が本来ない部品だけ: 緑を赤と青の平均まで抑える(緑の髪・服には使わない)
        C[..., 1] = np.minimum(C[..., 1], (C[..., 0] + C[..., 2]) / 2 + 4)
    # 縁(半透明)の色: 色合いは、すぐ内側の不透明な所から取る(暗い髪が紫に寄らない)。
    # 暗さだけは「緑と混ざった分を差し引いた色」から取る(細い暗い輪郭線が、内側の明るい色でまだらにならない)
    solid = a > solid_th
    if solid.any():
        from scipy import ndimage as ndi
        _, (iy, ix) = ndi.distance_transform_edt(~solid, return_indices=True)
        Ci = C[iy, ix]
        Cu = ((im - (1 - a[..., None]) * B) / np.maximum(a[..., None], 0.25)).clip(0, 255)
        lum = lambda x: x[..., 0] * .299 + x[..., 1] * .587 + x[..., 2] * .114
        Cu_l = np.minimum(lum(Cu), Cu[..., 0] * .5 + Cu[..., 2] * .5 + 1e-3 + 255 * 0)   # 差し引いた色の明るさ(緑の残りは数えない)
        r = np.clip((Cu[..., 0] * .5 + Cu[..., 2] * .5) / np.maximum(Ci[..., 0] * .5 + Ci[..., 2] * .5, 1.0), 0.15, 1.0)
        edge = ~solid
        C[edge] = (Ci * r[..., None])[edge]
    # 背景から離れた内側の、はっきり緑の所だけは元の色のまま(緑の服・瞳の色を灰色にしない)。
    # 緑が少しかぶっただけの所(緑っぽさ keep_from 未満)は、これまでどおり緑かぶりを抑える
    k = np.clip((gr - keep_from) / float(keep_full - keep_from), 0, 1)
    keep = inner * k * k * (3 - 2 * k)
    C = C * (1 - keep[..., None]) + im * keep[..., None]
    if W:
        C = cv2.resize(C, (W, H), interpolation=cv2.INTER_LINEAR); a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return np.dstack([C.clip(0, 255), (a * 255).clip(0, 255)]).astype(np.uint8)
if __name__ == '__main__':
    src, dst = sys.argv[1:3]; W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (None, None)
    Image.fromarray(key_unmix(np.array(Image.open(src).convert('RGB')), W, H)).save(dst); print(dst)
