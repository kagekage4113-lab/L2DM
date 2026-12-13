# 緑背景の画像から、パーツを抜き出す(共通の処理)。透明度は緑っぽさから決め、色は「緑と混ざった分」を差し引いて本来の色に戻す。
# python key_unmix.py 入力画像 出力PNG [元絵の幅 高さ]
import sys, numpy as np, cv2
from PIL import Image
def key_unmix(rgb, W=None, H=None, start=30, width=150, solid_th=0.9, strong_despill=False):
    """start/width: 緑っぽさがいくつから透明になり始め、どれだけで消え切るか。明るい色の縁に緑が残るときは start を下げる"""
    im = rgb.astype(np.float32)
    gr = im[..., 1] - np.maximum(im[..., 0], im[..., 2])
    B = np.median(im[gr > 200], 0) if (gr > 200).any() else np.array([0, 255, 0], np.float32)   # 実際の背景の緑
    a = 1 - np.clip((gr - start) / float(width), 0, 1)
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
    if W:
        C = cv2.resize(C, (W, H), interpolation=cv2.INTER_LINEAR); a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return np.dstack([C.clip(0, 255), (a * 255).clip(0, 255)]).astype(np.uint8)
if __name__ == '__main__':
    src, dst = sys.argv[1:3]; W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (None, None)
    Image.fromarray(key_unmix(np.array(Image.open(src).convert('RGB')), W, H)).save(dst); print(dst)
