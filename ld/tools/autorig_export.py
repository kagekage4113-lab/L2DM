"""ID 02: 横髪の解析結果を JSON(autorig_<部品名>.json)に書き出し、Unity で見えるはずの位置の表を作る。

使い方(L2DM のルートで):
  python ld/tools/autorig_export.py --char Reimu --part hair_side_L --out work/rig-tests/02-Reimu-side-L
  python ld/tools/autorig_export.py --char Reimu --part hair_side_L --out work/rig-tests/02-Reimu-side-L --to-layout

--to-layout を付けると、chars/<キャラ>/out/unity/Layout/autorig_<部品名>.json にも書く(新しいファイル。既存のファイルは上書きしない。
同じ名前のファイルがあるときは --force が必要)。そのあと「python ld/ld.py install」等で Unity へコピーすると、
Assets/LD/<名前>/Layout/ に入る(Layout の中は1段だけコピーされるので、サブフォルダにはしない)。

出力(--out):
  autorig_<部品名>.json   Unity が読むデータ
  expected_unity.md / .json  節の位置(画像ローカル px → Unity のローカル・ワールド)。Unity のギズモと見比べる用
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import export  # noqa: E402
from autorig.mask import PartError  # noqa: E402
from autorig.parts import side_hair  # noqa: E402
from autorig.source import load_part, project_root, sha256  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description='横髪の自動リギングのデータを書き出す(ID 02)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1); ap.add_argument('--nodes', type=int, default=8)
    ap.add_argument('--to-layout', action='store_true'); ap.add_argument('--force', action='store_true')
    ap.add_argument('--root', default=None)
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('--out が chars/ の中です。Layout に置くときは --to-layout を使ってください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    pivot_img = tuple(pin.placement.canvas_to_img(*pin.rig_hair['pivot'])) if pin.rig_hair and pin.rig_hair.get('pivot') else None
    try:
        res = side_hair.analyze(pin.part_alpha, a.threshold, n_nodes=a.nodes, pivot_img=pivot_img)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    d = export.strand_to_dict(a.part, 'side_hair', res, sha256(pin.part_png), pin.part_alpha)
    h, w = pin.part_alpha.shape
    err = export.validate(d, w, h, export.alpha_hash(pin.part_alpha))
    if err:
        sys.exit(f'書き出したデータの確認で失敗: {err}')
    name = f'autorig_{a.part}.json'
    export.write(os.path.join(out, name), d)
    wrote = [os.path.join(out, name)]
    if a.to_layout:
        dst = os.path.join(os.path.dirname(pin.layout_path), name)
        if os.path.exists(dst) and not a.force:
            sys.exit(f'{dst} がすでにあります。上書きするなら --force')
        export.write(dst, d); wrote.append(dst)

    pl = pin.placement
    rows = []
    for i, (u, v) in enumerate(res.nodes):
        lx, ly = pl.img_to_local(u, v)
        wx, wy = pl.local_to_world(lx, ly)
        cx, cy = pl.img_to_canvas(u, v)
        rows.append(dict(node=i, s=round(float(res.node_s[i]), 2), img=[round(float(u), 3), round(float(v), 3)], canvas=[round(cx, 3), round(cy, 3)],
                         local=[round(lx, 5), round(ly, 5)], world=[round(wx, 5), round(wy, 5)]))
    ox, oy = pl.object_world_position()
    exp = dict(part=a.part, object_world_position=[round(ox, 5), round(oy, 5)], scale=pl.scale, flip=pl.flip, nodes=rows,
               note='world は Avatar の root が原点・回転なし・拡縮 1、親の拡縮なしのとき。Python で計算した期待値で、Unity では未確認')
    with open(os.path.join(out, 'expected_unity.json'), 'w', encoding='utf-8') as f:
        json.dump(exp, f, ensure_ascii=False, indent=1)
    L = [f'# ID 02 Unity で見えるはずの節の位置: {a.char} / {a.part}\n',
         f'GameObject の位置(ワールド): ({ox:.5f}, {oy:.5f})、scale {pl.scale}、flip {pl.flip}\n',
         '| 節 | 根元からの長さ px | 画像ローカル px | 全体画像 px | Unity ローカル | Unity ワールド |', '|---|---|---|---|---|---|']
    for r in rows:
        L.append(f"| {r['node']} | {r['s']} | {r['img'][0]}, {r['img'][1]} | {r['canvas'][0]}, {r['canvas'][1]} | {r['local'][0]}, {r['local'][1]} | {r['world'][0]}, {r['world'][1]} |")
    L.append('\nUnity では、部品を選ぶとシーンビューに節(水色の丸)と中心線が出る。その位置がこの表の「Unity ワールド」と合えば、座標の受け渡しは正しい(Unity では未確認)。')
    with open(os.path.join(out, 'expected_unity.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    size = os.path.getsize(wrote[0])
    print(f'書き出し: {wrote}({size} bytes)、alphaHash {d["image"]["alphaHash"]}、status {d["status"]}')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
