"""ID 01: 横髪の形(切り口・中心線・幅・節)を読み、確認図と数値を出す。

使い方(L2DM のルートで):
  python ld/tools/autorig_side_hair.py --char Reimu --part hair_side_L --out work/rig-tests/01-Reimu-side-L

出力(--out のフォルダ。chars/ の中には書かない):
  centerline.png  解析結果の図(輪郭・中心線・幅・固定域・節、比較用に今の OpenekoHair の毛束と外接枠中央の線)
  tests.png       頑丈さの試験の図(合成した S 字・左右反転・ノイズ追加)
  metrics.json / report.md
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import preview  # noqa: E402
from autorig.mask import PartError  # noqa: E402
from autorig.parts import side_hair  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig.unity_port import Hair, HairSettings, trs  # noqa: E402


def local_to_img(p, w, h, ppu=100.0):
    return np.array([p[0] * ppu + w / 2.0, h - (p[1] * ppu + h / 2.0)])


def current_strand_px(alpha):
    """今の OpenekoHair(プリセット 1・自動の根元)が作る毛束の節を画像ローカル px で返す。"""
    hair = Hair(alpha, HairSettings(1), trs((0, 0), 0))
    h, w = alpha.shape
    return np.array([local_to_img(p, w, h) for p in hair.restJ])


def inside_ratio_of_polyline(mask, pts, step=1.0):
    pts = np.asarray(pts, float); out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(a + (b - a) * t)
    out.append(pts[-1]); out = np.array(out)
    h, w = mask.shape
    xi = np.clip(np.floor(out[:, 0]).astype(int), 0, w - 1); yi = np.clip(np.floor(out[:, 1]).astype(int), 0, h - 1)
    ok = (out[:, 0] >= 0) & (out[:, 0] < w) & (out[:, 1] >= 0) & (out[:, 1] < h)
    return float((mask[yi, xi] & ok).mean())


# ---------------------------------------------------------------- 試験用の合成画像
def synth_s_curve(w=80, h=220, amp=18, width=14):
    yy, xx = np.mgrid[0:h, 0:w]
    cx = w / 2 + amp * np.sin((yy + 0.5) / h * 2 * math.pi)
    half = width / 2 * (1 - 0.6 * (yy / h))
    m = (np.abs(xx + 0.5 - cx) <= half) & (yy >= 4)
    a = (m * 255).astype(np.uint8)
    return a, (lambda y: w / 2 + amp * math.sin(y / h * 2 * math.pi))


def run_tests(base_alpha, base_res, pivot_img):
    tests = []; figs = []

    def add(name, ok, detail):
        tests.append(dict(name=name, ok=bool(ok), detail=detail))

    # 空の画像
    try:
        side_hair.analyze(np.zeros((50, 30), np.uint8)); add('空の画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('空の画像はエラーにする', True, str(e))
    # ノイズだけ
    rng = np.random.default_rng(3); noise = np.zeros((120, 60), np.uint8)
    for _ in range(25):
        y, x = rng.integers(0, 118), rng.integers(0, 58); noise[y:y + 2, x:x + 2] = 255
    try:
        side_hair.analyze(noise); add('ノイズだけの画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('ノイズだけの画像はエラーにする', True, str(e))
    # 本物 + 離れたノイズ: 中心線が変わらない
    a2 = base_alpha.copy(); h, w = a2.shape
    pad = np.zeros((h, w + 30), np.uint8); pad[:, :w] = a2
    for _ in range(12):
        y, x = rng.integers(0, h - 3), rng.integers(w + 8, w + 27); pad[y:y + 2, x:x + 2] = 255
    r2 = side_hair.analyze(pad, pivot_img=pivot_img)
    n = min(len(r2.centerline), len(base_res.centerline))
    dmax = float(np.max(np.hypot(*(r2.centerline[:n] - base_res.centerline[:n]).T)))
    add('離れたノイズを足しても中心線が同じ', dmax < 1e-6, f'最大のずれ {dmax:.2e} px、警告 {len(r2.warnings)} 件')
    # 合成 S 字
    s_alpha, truth = synth_s_curve()
    rs = side_hair.analyze(s_alpha)
    err = float(np.max([abs(p[0] - truth(p[1])) for p in rs.centerline if 6 < p[1] < s_alpha.shape[0] - 6]))
    gaps = np.diff(rs.node_s)
    add('S 字の束: 中心線が絵の中だけを通る', rs.info['inside_ratio'] == 1.0, f"絵の中の割合 {rs.info['inside_ratio']*100:.1f}%(外接枠の中央の線は {rs.info['baseline_bbox_center_inside']*100:.1f}%)")
    add('S 字の束: 本当の中心からのずれが小さい', err < 2.0, f'最大 {err:.2f} px(許容 2 px)')
    add('S 字の束: 節が等弧長', float(gaps.max() - gaps.min()) < 1e-6, f'節の間隔 {gaps.min():.2f}〜{gaps.max():.2f} px')
    figs.append(('合成した S 字', s_alpha, rs))
    # 左右反転
    am = base_alpha[:, ::-1].copy()
    piv_m = None if pivot_img is None else (w - pivot_img[0], pivot_img[1])
    rm = side_hair.analyze(am, pivot_img=piv_m)
    mir = rm.centerline.copy(); mir[:, 0] = w - mir[:, 0]
    n = min(len(mir), len(base_res.centerline))
    dm = float(np.max(np.hypot(*(mir[:n] - base_res.centerline[:n]).T)))
    add('左右反転した画像で、反転した中心線になる', dm < 0.5, f'最大のずれ {dm:.3f} px')
    figs.append(('左右反転', am, rm))
    figs.append(('離れたノイズ追加', pad, r2))
    return tests, figs


def to_rgba(alpha, rgb=(200, 160, 150)):
    h, w = alpha.shape; out = np.zeros((h, w, 4), np.uint8); out[..., :3] = rgb; out[..., 3] = alpha
    return out


def main():
    ap = argparse.ArgumentParser(description='横髪の中心線・幅・節を読む(ID 01)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1); ap.add_argument('--nodes', type=int, default=8)
    ap.add_argument('--root', default=None)
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out)
    if os.path.commonpath([out, os.path.abspath(os.path.join(root, 'chars'))]) == os.path.abspath(os.path.join(root, 'chars')):
        sys.exit('出力先が chars/ の中です。元のデータを汚さないよう、別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    pivot_img = None
    if pin.rig_hair and pin.rig_hair.get('pivot'):
        pivot_img = tuple(pin.placement.canvas_to_img(*pin.rig_hair['pivot']))
    res = side_hair.analyze(pin.part_alpha, a.threshold, n_nodes=a.nodes, pivot_img=pivot_img)
    h, w = pin.part_alpha.shape
    mask = pin.part_alpha.astype(np.float32) / 255 > a.threshold
    cur = current_strand_px(pin.part_alpha)
    cur_inside = inside_ratio_of_polyline(mask, cur)
    bx = res.info['baseline_center_x']; ys = np.flatnonzero(mask.any(1))
    base_line = np.array([[bx, ys[0]], [bx, ys[-1] + 1]], float)
    fig = preview.draw_strand(rgba, res, 4, [(base_line, (255, 140, 0), '外接枠の中央の直線'), (cur, (255, 90, 200), '今の OpenekoHair の毛束')])
    fig.save(os.path.join(out, 'centerline.png'))

    tests, figs = run_tests(pin.part_alpha, res, pivot_img)
    ims = [preview.draw_strand(to_rgba(al), r, 3) for _, al, r in figs]
    preview.side_by_side(ims, titles=[t for t, _, _ in figs]).save(os.path.join(out, 'tests.png'))

    m = dict(char=a.char, part=a.part, image=dict(width=w, height=h), status=res.status, warnings=res.warnings,
             length_px=round(res.length, 2), fixed_length_px=round(res.fixed_length, 2), fixed_source=res.fixed_source,
             root=[round(v, 3) for v in res.root], tip=[round(v, 3) for v in res.tip],
             nodes=[[round(float(x), 2), round(float(y), 2)] for x, y in res.nodes],
             centerline_inside_ratio=res.info['inside_ratio'],
             compare=dict(bbox_center_line_inside=res.info['baseline_bbox_center_inside'],
                          bbox_center_line_inside_all_alpha=res.info['baseline_all_alpha_inside'],
                          current_openeko_strand_inside=round(cur_inside, 4),
                          current_openeko_strand_px=[[round(float(x), 2), round(float(y), 2)] for x, y in cur]),
             info=res.info, tests=tests, all_tests_ok=all(t['ok'] for t in tests))
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=float)
    L = []
    L.append(f'# ID 01 横髪の形を読む: {a.char} / {a.part}\n')
    L.append(f'- 判定: **{res.status}**(ready = そのまま使える / review = 人が見て確かめる)')
    L.append(f'- 長さ {res.length:.1f} px、固定域 {res.fixed_length:.1f} px({res.fixed_source})')
    L.append(f"- 中心線が絵の中を通る割合: **{res.info['inside_ratio']*100:.1f}%**")
    L.append(f"- 比較: 外接枠の中央の直線 {res.info['baseline_bbox_center_inside']*100:.1f}%(本体のかたまりだけ)/ {res.info['baseline_all_alpha_inside']*100:.1f}%(離れた小片も含めた外接枠)")
    L.append(f'- 比較: 今の OpenekoHair(横髪プリセット)の毛束 {cur_inside*100:.1f}%')
    L.append(f"- 幅: 平均 {res.info['mean_width']} px、最大 {res.info['max_width']} px")
    for wn in res.warnings:
        L.append(f'- 注意: {wn}')
    L.append('\n## 頑丈さの試験\n')
    for t in tests:
        L.append(f"- {'合格' if t['ok'] else '不合格'}: {t['name']}({t['detail']})")
    L.append('\n図: centerline.png(本物の横髪)、tests.png(合成の S 字・左右反転・ノイズ追加)')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
