"""ID 11: 前髪の一束と、動かさない土台(hair_front_base)の接合域を求め、一束だけ曲げて生え際を比べる。

使い方(L2DM のルートで):
  python ld/tools/autorig_front_hair.py --char Reimu --part hair_front_1 --out work/rig-tests/11-Reimu-front1

比べるもの(どちらも束だけを動かし、土台は変形させない):
  上端から曲げる: 束の絵の上端を根元にして曲げる(土台を見ない。今のやり方に近い)
  接合域で固定:   土台が十分に見えている所までは動かさず、土台が消えるまでの間で動きを徐々に入れる
角度は ±10°(ID 04 の頭の傾きと同じ)。これは見た目の比較用の静止した姿勢で、揺れの計算(Unity)ではありません。

出力(--out。chars/ の中には書かない):
  hairline.png  生え際の拡大比較  /  shadow.png  影と顔の境界  /  tests.png  /  metrics.json / report.md
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import preview  # noqa: E402
from autorig.mask import PartError  # noqa: E402
from autorig.parts import front_hair as fh  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402

ANGLES = (10.0, -10.0)


def layer(root, char, name):
    p = os.path.join(root, 'chars', char, 'out', 'layers', name + '.png')
    return np.asarray(Image.open(p).convert('RGBA')) if os.path.exists(p) else None


def dilate(m, r):
    out = m.copy()
    for _ in range(r):
        o = out.copy()
        o[1:] |= out[:-1]; o[:-1] |= out[1:]; o[:, 1:] |= out[:, :-1]; o[:, :-1] |= out[:, 1:]
        out = o
    return out


def composite(layers, W, H):
    img = Image.new('RGBA', (W, H), (52, 52, 58, 255))
    for rgba in layers:
        img.alpha_composite(Image.fromarray(rgba))
    return img


def evaluate(j, strand, base, behind_a, shadow, face_a, fmap, bbox):
    H, W = strand.shape[:2]
    moved = fh.warp_rgba(strand, fmap, bbox)
    sa = strand[..., 3]; ma = moved[..., 3]
    ys, xs = np.nonzero(sa >= 25)
    nx, ny = fmap(xs + 0.5, ys + 0.5)
    disp = np.hypot(nx - xs - 0.5, ny - ys - 0.5)
    cols = np.arange(j.x0, j.x1) + 0.5
    in_fixed = (ys + 0.5) <= np.interp(xs + 0.5, cols, j.strong)
    ba = base[..., 3] if base is not None else np.zeros_like(sa)
    ghost = (ba[ys, xs] >= 25) & (disp > 1.0)
    holes = (sa >= 128) & (ma < 128) & (ba < 128) & (behind_a < 128)
    r = dict(max_move_in_fixed_px=round(float(disp[in_fixed].max()) if in_fixed.any() else 0.0, 3),
             max_move_px=round(float(disp.max()), 2),
             ghost_px=int(ghost.sum()), holes_px=int(holes.sum()))
    res = dict(moved=moved, ghost=(ys[ghost], xs[ghost]), holes=holes)
    if shadow is not None:
        sh_m = fh.warp_rgba(shadow, fmap, bbox)
        s0 = shadow[..., 3] >= 25; s1 = sh_m[..., 3] >= 25
        face_out0 = int((s0 & (face_a < 128)).sum()); face_out1 = int((s1 & (face_a < 128)).sum())
        near_new = dilate(ma >= 128, 4)
        near_old = dilate(sa >= 128, 4)
        det_static = int((s0 & ~near_new).sum()); det_follow = int((s1 & ~near_new).sum()); det_orig = int((s0 & ~near_old).sum())
        r.update(shadow_px=int(s0.sum()), shadow_outside_face_before=face_out0, shadow_outside_face_after_follow=face_out1,
                 shadow_detached_original=det_orig, shadow_detached_if_static=det_static, shadow_detached_if_follow=det_follow)
        res['shadow_moved'] = sh_m
    return r, res


def draw_lines(d, j, k, ox, oy):
    cols = np.arange(j.x0, j.x1) + 0.5
    d.line([((x - ox) * k, (y - oy) * k) for x, y in zip(cols, j.strong)], fill=(255, 0, 255), width=2)
    d.line([((x - ox) * k, (y - oy) * k) for x, y in zip(cols, j.end)], fill=(0, 255, 255), width=2)


def main():
    ap = argparse.ArgumentParser(description='前髪の接合域(ID 11)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--base', default='hair_front_base'); ap.add_argument('--shadow', default=None)
    ap.add_argument('--root', default=None)
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=True)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    items = sorted(pin.layout['items'], key=lambda it: it['order'])
    strand = layer(root, a.char, a.part)
    base = layer(root, a.char, a.base)
    shadow_name = a.shadow or ('shadow_' + a.part)
    shadow = layer(root, a.char, shadow_name)
    face = layer(root, a.char, 'face_base')
    H, W = strand.shape[:2]
    base_before = None if base is None else base.copy()
    j = fh.junction(strand[..., 3], None if base is None else base[..., 3])
    # 束の後ろにあるもの(束・土台・影以外の、使われているレイヤー)
    behind = np.zeros((H, W), np.float32)
    act_layers_under, act_layers_over = [], []
    s_order = next(it['order'] for it in items if it['name'] == a.part)
    for it in items:
        if not it.get('active', True) or it['name'] in (a.part, shadow_name):
            continue
        L_ = layer(root, a.char, it['png'])
        if L_ is None:
            continue
        (act_layers_under if it['order'] <= s_order else act_layers_over).append((it['name'], L_))
        if it['name'] != a.base:
            behind = np.maximum(behind, L_[..., 3].astype(np.float32))
    face_a = face[..., 3] if face is not None else np.zeros((H, W), np.uint8)
    ys, xs = np.nonzero(strand[..., 3] >= 10)
    pad = 24
    bbox = (int(max(0, xs.min() - pad)), int(max(0, ys.min() - pad)), int(min(W - 1, xs.max() + pad)), int(min(H - 1, ys.max() + pad)))
    results = {}
    renders = []
    for pin_mode, label in (('top', '上端から曲げる'), ('junction', '接合域で固定')):
        for ang in ANGLES:
            r, res = evaluate(j, strand, base, behind, shadow, face_a, fh.bend_field(j, ang, pin_mode), bbox)
            results[f'{pin_mode}_{ang:+.0f}'] = r
            renders.append((f'{label} {ang:+.0f}°', res))

    # 生え際の拡大図
    zx0, zy0 = max(0, j.x0 - 16), max(0, int(j.top.min()) - 22)
    zx1, zy1 = min(W, j.x1 + 16), min(H, int(j.tip_y) + 14)
    k = 4

    def zoom(moved, extra=None):
        img = composite([l for _, l in act_layers_under] + [moved] + [l for _, l in act_layers_over], W, H)
        z = img.crop((zx0, zy0, zx1, zy1)).resize(((zx1 - zx0) * k, (zy1 - zy0) * k), Image.NEAREST)
        d = ImageDraw.Draw(z)
        draw_lines(d, j, k, zx0, zy0)
        if extra:
            gy, gx = extra['ghost']
            for y, x in zip(gy, gx):
                if zx0 <= x < zx1 and zy0 <= y < zy1:
                    d.rectangle(((x - zx0) * k, (y - zy0) * k, (x - zx0) * k + k - 1, (y - zy0) * k + k - 1), outline=(255, 40, 40))
            hy, hx = np.nonzero(extra['holes'])
            for y, x in zip(hy, hx):
                if zx0 <= x < zx1 and zy0 <= y < zy1:
                    d.rectangle(((x - zx0) * k, (y - zy0) * k, (x - zx0) * k + k - 1, (y - zy0) * k + k - 1), fill=(255, 230, 0))
        return z
    panels = [zoom(strand)] + [zoom(res['moved'], res) for _, res in renders]
    titles = ['元の絵'] + [t for t, _ in renders]
    sbs = preview.side_by_side(panels[:3], titles=titles[:3]); sbs2 = preview.side_by_side(panels[3:], titles=titles[3:])
    canvas = Image.new('RGB', (max(sbs.width, sbs2.width), sbs.height + sbs2.height), (0, 0, 0))
    canvas.paste(sbs, (0, 0)); canvas.paste(sbs2, (0, sbs.height))
    canvas = preview.legend(canvas, [((255, 0, 255), '固定線(土台が十分に見えている下端)'), ((0, 255, 255), '終わりの線(土台が消える所)'),
                                     ((255, 40, 40), '土台の薄い部分と束がずれた画素(継ぎ目)'), ((255, 230, 0), '束が動いて後ろが何も無くなった画素(穴)')], size=13)[0]
    canvas.save(os.path.join(out, 'hairline.png'))

    # 影と顔の境界(影は束と同じ曲げで動かす場合と、置いたままの場合)
    if shadow is not None:
        sp = []
        for name, res in (('元の絵', None), ('接合域で固定 +10° 影も動かす', renders[2][1]), ('接合域で固定 +10° 影は置いたまま', renders[2][1])):
            img = Image.new('RGBA', (W, H), (52, 52, 58, 255))
            if face is not None:
                img.alpha_composite(Image.fromarray(face))
            sh = shadow if res is None or '置いたまま' in name else res['shadow_moved']
            shv = sh.copy(); shv[..., :3] = (60, 0, 160); shv[..., 3] = np.where(sh[..., 3] >= 25, 200, 0)
            img.alpha_composite(Image.fromarray(shv))
            st = strand if res is None else res['moved']
            stv = st.copy(); stv[..., 3] = (st[..., 3] * 0.55).astype(np.uint8)
            img.alpha_composite(Image.fromarray(stv))
            z = img.crop((zx0, zy0, zx1, zy1 + 10)).resize(((zx1 - zx0) * 3, (zy1 + 10 - zy0) * 3), Image.NEAREST)
            d = ImageDraw.Draw(z)
            fm = (face_a >= 128)
            e = fm & ~(np.roll(fm, 1, 0) & np.roll(fm, -1, 0) & np.roll(fm, 1, 1) & np.roll(fm, -1, 1))
            ey, ex = np.nonzero(e[zy0:zy1 + 10, zx0:zx1])
            for y, x in zip(ey, ex):
                d.point((x * 3 + 1, y * 3 + 1), fill=(255, 255, 255))
            sp.append(z)
        img = preview.side_by_side(sp, titles=['元の絵', '+10° 影も同じ曲げで動かす', '+10° 影は置いたまま'])
        preview.legend(img, [((60, 0, 160), '影(shadow_*)'), ((255, 255, 255), '顔の輪郭')], size=13)[0].save(os.path.join(out, 'shadow.png'))

    # 試験
    tests = []

    def add(name, ok, detail):
        tests.append(dict(name=name, ok=bool(ok), detail=detail))
    try:
        fh.junction(np.zeros((40, 40), np.uint8), None); add('空の画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('空の画像はエラーにする', True, str(e))
    jn = fh.junction(strand[..., 3], None)
    add('土台が無いときは束の上端を固定線にして「人が見て確かめる」にする', jn.status == 'review' and np.allclose(jn.strong, fh._smooth(jn.top, max(1, int(round(0.03 * len(jn.top)))))),
        f'判定 {jn.status}')
    if base is not None:
        jm = fh.junction(strand[:, ::-1, 3].copy(), base[:, ::-1, 3].copy())
        d = float(np.max(np.abs(jm.strong[::-1] - j.strong)))
        add('左右反転: 固定線も反転する', d < 1e-6 and jm.x0 == W - j.x1, f'固定線の最大のずれ {d:.2e} px')
        add('土台は変形させない(土台の画像は一切変わらない)', np.array_equal(base, base_before), '土台の画素を比べて一致')
    jr = results['junction_+10']; tr = results['top_+10']
    add('接合域で固定: 固定線より上の束は動かない', jr['max_move_in_fixed_px'] == 0.0, f"固定域での最大移動 {jr['max_move_in_fixed_px']} px")
    j2 = fh.junction(strand[..., 3], None if base is None else base[..., 3])
    add('同じ入力なら同じ結果(乱数・位相差を使わない)', np.array_equal(j2.strong, j.strong) and np.array_equal(j2.end, j.end), '2 回の結果が一致')
    # 合成: 縦の帯の上に、上から薄れる土台
    sy = np.zeros((120, 80), np.uint8); sy[20:110, 30:50] = 255
    by = np.zeros((120, 80), np.uint8)
    for y in range(0, 60):
        by[y, 20:60] = int(255 * np.clip((60 - y) / 30.0, 0, 1))
    js = fh.junction(sy, by)
    exp_strong = 45 + 1  # 255*(60-y)/30 >= 127.5 となる最後の行 y=45
    exp_end = 57 + 1     # >= 25.5 となる最後の行 y=57
    add('合成: 固定線と終わりの線の位置', abs(float(np.median(js.strong)) - exp_strong) <= 1 and abs(float(np.median(js.end)) - exp_end) <= 1,
        f"固定線 {np.median(js.strong):.1f}(正解 {exp_strong})、終わりの線 {np.median(js.end):.1f}(正解 {exp_end})")

    m = dict(char=a.char, part=a.part, base=a.base, shadow=shadow_name if shadow is not None else None,
             shadow_active_in_layout=next((it.get('active', True) for it in items if it['name'] == shadow_name), None),
             status=j.status, warnings=j.warnings, info=j.info, pivot=[round(v, 2) for v in j.pivot],
             strong_line_median_y=round(float(np.median(j.strong)), 2), end_line_median_y=round(float(np.median(j.end)), 2),
             top_median_y=round(float(np.median(j.top)), 2), tip_y=j.tip_y, angles=list(ANGLES), results=results,
             tests=tests, all_tests_ok=all(t['ok'] for t in tests))
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=float)
    i = j.info
    L = [f'# ID 11 前髪の接合域: {a.char} / {a.part}(土台 {a.base})\n',
         f'- 判定: **{j.status}**',
         f"- 束の上端 y≈{m['top_median_y']}、固定線 y≈{m['strong_line_median_y']}、終わりの線 y≈{m['end_line_median_y']}、束の下端 y={j.tip_y:.0f}(キャンバス)",
         f"- 固定域は束の長さ {i['length_px']} px のうち {i['fixed_px_median']} px({i['fixed_ratio']*100:.0f}%)、そこから {i['fade_px_median']} px かけて動きを入れる",
         '', '| 姿勢 | 固定域での最大移動 px | 最大移動 px | 継ぎ目の画素 | 穴の画素 |' + (' 影が顔の外(影も動かす) | 束から離れた影: 置いたまま / 動かす |' if shadow is not None else ''),
         '|---|---|---|---|---|' + ('---|---|' if shadow is not None else '')]
    for key, r in results.items():
        mode, ang = key.split('_')
        row = f"| {'上端から曲げる' if mode == 'top' else '接合域で固定'} {ang}° | {r['max_move_in_fixed_px']} | {r['max_move_px']} | {r['ghost_px']} | {r['holes_px']} |"
        if shadow is not None:
            row += f" {r['shadow_outside_face_before']} → {r['shadow_outside_face_after_follow']} | {r['shadow_detached_if_static']} / {r['shadow_detached_if_follow']}(元 {r['shadow_detached_original']}) |"
        L.append(row)
    if shadow is not None:
        L.append(f"\n影 {shadow_name}: rough_layout では {'使われている' if m['shadow_active_in_layout'] else '使われていない(active=false)'}。影の画素 {results['junction_+10']['shadow_px']}。")
    for wn in j.warnings:
        L.append(f'- 注意: {wn}')
    L.append('\n## 試験\n')
    for t in tests:
        L.append(f"- {'合格' if t['ok'] else '不合格'}: {t['name']}({t['detail']})")
    L.append('\n図: hairline.png(生え際の拡大比較)、shadow.png(影と顔の境界)')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
