# 帽子枠(猫耳・ヘッドセット)の前後関係を、元絵との差で決める。 python order_test.py 元絵 髪フォルダ 帽子枠フォルダ 出力
import sys, numpy as np, cv2, itertools, json, os
from PIL import Image
ref_p, hd, ad, out = sys.argv[1:5]; os.makedirs(out, exist_ok=True)
ref = np.array(Image.open(ref_p).convert('RGBA')); H, W = ref.shape[:2]; R = ref[..., :3].astype(np.float32); ra = ref[..., 3] > 128
ld = lambda d, n: np.array(Image.open(f'{d}/{n}.png')).astype(np.float32) / 255
P = {n: ld(hd, n) for n in ['H1_後ろ髪', 'B2_首', 'B1_体', 'B3_顔の土台', 'H2_横髪_画面左', 'H3_横髪_画面右', 'H4_前髪']}
P.update({n: ld(ad, n) for n in ['E1_猫耳_画面左', 'E2_猫耳_画面右', 'E3_ヘッドセット']})
def comp(order):
    c = np.zeros((H, W, 3), np.float32); a = np.zeros((H, W), np.float32)
    for n in order:
        x = P[n]; al = x[..., 3]; c = x[..., :3] * 255 * al[..., None] + c * (1 - al[..., None]); a = al + a * (1 - al)
    return c, a
base = ['H1_後ろ髪', 'B2_首', 'B1_体', 'B3_顔の土台']
side = ['H2_横髪_画面左', 'H3_横髪_画面右']; fr = ['H4_前髪']
ears = ['E1_猫耳_画面左', 'E2_猫耳_画面右']; hs = ['E3_ヘッドセット']
V = {
 '全部いちばん上': base + side + fr + ears + hs,
 '耳=上 ヘッドセット=前髪の下': base + side + hs + fr + ears,
 '耳=前髪の下 ヘッドセット=前髪の下': base + side + ears + hs + fr,
 '耳=後ろ髪の上 ヘッドセット=横髪の上前髪の下': base[:1] + ears + base[1:] + side + hs + fr,
 '耳=上 ヘッドセット=横髪の下': base + hs + side + fr + ears,
}
res = {}; rows = []
for k, o in V.items():
    c, a = comp(o); m = ra & (a > .5); d = np.abs(c - R).max(2)
    res[k] = dict(元絵と色差24超のpx=int(((d > 24) & m).sum()), 全体の一致率=round(float(1 - ((d > 24) & m).sum() / m.sum()), 4), 元絵の外へ出るpx=int(((a > .5) & ~ra).sum()))
    img = np.where((a > .5)[..., None], c, 255).astype(np.uint8); img[(d > 24) & m] = (img[(d > 24) & m] * .3 + np.array([255, 0, 0]) * .7).astype(np.uint8)
    rows.append(cv2.resize(img[0:480, 440:1000], (420, 360)))
    print(k, res[k])
Image.fromarray(np.concatenate([np.concatenate(rows[:3], 1), np.concatenate(rows[3:] + [np.zeros_like(rows[0])], 1)], 0)).save(f'{out}/order_compare.png')
json.dump(res, open(f'{out}/order.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
