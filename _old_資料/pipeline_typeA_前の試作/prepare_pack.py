#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成AI(Gemini のアプリ等)に渡す一式を作る。 使い方: python prepare_pack.py 元絵.png front_hair 出力フォルダ
出力: input.png(元絵を緑背景に置いたもの。これをアプリに貼る) / prompt.txt(これを貼る) / visible_mask.png / meta.json
"""
import sys, os, json, numpy as np
from PIL import Image
from l2dm_common import *

COMMON = """【共通ルール(必ず守る)】
- 添付した立ち絵の画像を「編集」して作る。新しく描き直さない。
- キャンバスの大きさ、パーツの位置・大きさ・形・線の太さ・色は、一切変えない(動かさない、拡大縮小しない、トリミングしない)。
- 指定したパーツ以外は、全部、単色の緑(#00FF00)で塗りつぶす。影・床・文字・ラベル・枠は入れない。
- 1回に、指定した1パーツだけ出す。
- 他のパーツの下に隠れて見えない部分は、自然に描き足す(のりしろ)。つながる所は、ぎりぎりで切らず、隣のパーツの下に隠れる分まで10〜20%長めに続ける。描き足した所以外は、立ち絵の絵をそのまま残す。
- 毛先は、途中で切れた形にせず、先まで閉じた自然な形にする。髪の上端も、他の髪の下に隠れる所まで続ける。
- 出したあと「描き足した所」を一言で報告する。できなかった所は正直に書く。
"""
PART_TEXT = {
 "front_hair": """【今回のパーツ】
前髪の束だけを残して、他をすべて緑にした画像を、1枚で出してください。
含める: 額の上から垂れている前髪の束全体(左・中・右)。生え際の根元から毛先まで。
含めない: 顔、肌、目、眉、耳、ヘッドセット、横髪、後ろ髪、体、服。
""",
}
def main(ref_p, part, out):
    os.makedirs(out, exist_ok=True)
    ref = load_rgba(ref_p); H, W = ref.shape[:2]
    a = ref[...,3:4].astype(np.float32)/255
    g = (ref[...,:3]*a + np.array([0,255,0], np.float32)*(1-a)).clip(0,255).astype(np.uint8)
    Image.fromarray(g).save(os.path.join(out, 'input.png'))
    F, skin = segment_part(ref, part); Image.fromarray((F*255).astype(np.uint8)).save(os.path.join(out, 'visible_mask.png'))
    open(os.path.join(out, 'prompt.txt'), 'w', encoding='utf-8').write(COMMON + "\n" + PART_TEXT[part])
    json.dump(dict(part=part, canvas=[W, H], reference=os.path.abspath(ref_p), visible_px=int(F.sum())),
              open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('出力:', out, '\n  1) input.png を Gemini に貼る  2) prompt.txt の中身を貼る  3) 出てきた画像をファイルで保存')
if __name__ == '__main__':
    if len(sys.argv) < 4: raise SystemExit(__doc__)
    main(*sys.argv[1:4])
