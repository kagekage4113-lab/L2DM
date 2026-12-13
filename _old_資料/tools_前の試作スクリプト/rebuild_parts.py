# 全パーツを共通の緑抜き(key_unmix)で作り直し、前髪を分け、Unity 用に切り出して配置を更新する
import numpy as np, json, os, sys, subprocess, importlib.util
from PIL import Image
spec = importlib.util.spec_from_file_location('k', 'key_unmix.py'); k = importlib.util.module_from_spec(spec); spec.loader.exec_module(k)
U = '/mnt/user-data/uploads/'; OUT = 'out_v2'; os.makedirs(OUT, exist_ok=True)
W, H = 1369, 1149
RAW = {'B2_首': '57c95c43', 'B1_体': 'e916b671', 'B3_顔の土台': '8133eac6', 'H1_後ろ髪': '72dff57c', 'H2_横髪_画面左': '6cb39307',
       'H3_横髪_画面右': 'e2a6520b', 'H4_前髪': '957b635e', 'E1_猫耳_画面左': '7e378a30', 'E2_猫耳_画面右': '3129a1f4', 'E3_ヘッドセット': '2c2d571b'}
for n, p in RAW.items():
    Image.fromarray(k.key_unmix(np.array(Image.open(U + p + '-image.webp').convert('RGB')), W, H)).save(f'{OUT}/{n}.png')
ref = '/mnt/user-data/uploads/L2DM/GPT_Local_Handover_20261210/ML2D_system/sample_openeko/Parts/bustup_reference.png'
subprocess.run(['python3', 'sway_test.py', OUT, OUT + '/sway', ref], check=True, capture_output=True)
src = {'hair_back': 'H1_後ろ髪', 'neck': 'B2_首', 'body': 'B1_体', 'face_base': 'B3_顔の土台', 'hair_side_L': 'H2_横髪_画面左', 'hair_side_R': 'H3_横髪_画面右',
       'hair_front_L': 'sway/hair_front_L', 'hair_front_C': 'sway/hair_front_C', 'hair_front_R': 'sway/hair_front_R', 'hair_front_base': 'sway/hair_front_base',
       'headset': 'E3_ヘッドセット', 'ear_L': 'E1_猫耳_画面左', 'ear_R': 'E2_猫耳_画面右'}
P = sys.argv[1]; os.makedirs(P, exist_ok=True); pos = {}
for n, f in src.items():
    im = Image.open(f'{OUT}/{f}.png').convert('RGBA'); a = np.array(im)[..., 3]
    ys, xs = np.where(a > 0); x0, x1, y0, y1 = max(xs.min() - 2, 0), min(xs.max() + 3, W), max(ys.min() - 2, 0), min(ys.max() + 3, H)
    im.crop((x0, y0, x1, y1)).save(f'{P}/{n}.png'); pos[n] = (int(x0), int(y0))
json.dump(pos, open(f'{P}/_pos.json', 'w'))
print(pos)
