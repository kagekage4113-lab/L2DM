"""ID 00: 1パーツの座標検証(切り抜き ⇔ 全体画像 ⇔ Unity)。既存の画像・JSON には書き込まない。

使い方(L2DM のルートで):
    python ld/tools/check_rig_coords.py --char Reimu --part hair_side_L --out work/rig-tests/00-Reimu-side-L

出力: overlay.png(重ね図)、overlay_zoom.png(根元の拡大)、placement.png(立ち絵の上の配置)、metrics.json、report.md
"""
import argparse
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # ld/
from autorig import preview as pv                       # noqa: E402
from autorig.coords import Placement                    # noqa: E402
from autorig.mask import PartError, bbox, iou, load_alpha, to_mask   # noqa: E402
from autorig.source import load_part, project_root, sha256           # noqa: E402

EXPORT_THRESHOLD = 0.004   # ld.py export_unity の切り抜き(L.bbox(alpha, 0.004))


def place_back(part_mask, pl, canvas_shape):
    """切り抜きのマスクを、配置どおりに全体画像へ戻す(全体の各画素の中心を画像ローカルへ写し、最近傍で読む)。"""
    H, W = canvas_shape
    out = np.zeros((H, W), bool)
    # 影響範囲だけ計算する
    x0 = int(np.floor(pl.x)) - 1; y0 = int(np.floor(pl.y)) - 1
    x1 = int(np.ceil(pl.x + pl.w * pl.scale)) + 1; y1 = int(np.ceil(pl.y + pl.h * pl.scale)) + 1
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return out
    cy, cx = np.mgrid[y0:y1, x0:x1].astype(np.float64) + 0.5
    u, v = pl.canvas_to_img(cx, cy)
    iu = np.floor(u).astype(int); iv = np.floor(v).astype(int)
    ok = (iu >= 0) & (iu < pl.w) & (iv >= 0) & (iv < pl.h)
    sub = np.zeros(cx.shape, bool)
    sub[ok] = part_mask[iv[ok], iu[ok]]
    out[y0:y1, x0:x1] = sub
    return out


def compare(full, back):
    r, inter, uni = iou(full, back)
    return dict(iou=round(r, 6), both=inter, full_only=int(np.count_nonzero(full & ~back)),
                part_only=int(np.count_nonzero(back & ~full)), mismatch=int(np.count_nonzero(full ^ back)))


def roundtrip(pl, points):
    """各点を 画像→全体→画像 と 画像→Unityローカル→ワールド→全体→画像 の2経路で往復。誤差は全体画像の px。"""
    rows = []
    for name, (u, v) in points.items():
        cx, cy = pl.img_to_canvas(u, v)
        u1, v1 = pl.canvas_to_img(cx, cy)
        lx, ly = pl.img_to_local(u, v)
        wx, wy = pl.local_to_world(lx, ly)
        cx2, cy2 = pl.world_to_canvas(wx, wy)              # Unity 経路で全体画像へ
        wx2, wy2 = pl.canvas_to_world(cx, cy)               # 全体画像からワールドへ(組み立てと同じ式)
        lx3, ly3 = pl.world_to_local(wx2, wy2)
        u3, v3 = pl.local_to_img(lx3, ly3)
        e_canvas = float(np.hypot(u1 - u, v1 - v) * pl.scale)
        e_unity = float(np.hypot(u3 - u, v3 - v) * pl.scale)
        e_paths = float(np.hypot(cx2 - cx, cy2 - cy))     # 2つの式が同じ位置を指すか
        rows.append(dict(point=name, img=[round(u, 3), round(v, 3)], canvas=[round(cx, 3), round(cy, 3)],
                         unity_local=[round(lx, 5), round(ly, 5)], unity_world=[round(wx, 5), round(wy, 5)],
                         err_canvas_px=e_canvas, err_unity_px=e_unity, err_between_paths_px=e_paths))
    return rows


def test_points(pl, roots):
    w, h = pl.w, pl.h
    p = {'左上の画素中心': (0.5, 0.5), '右上の画素中心': (w - 0.5, 0.5), '左下の画素中心': (0.5, h - 0.5),
         '右下の画素中心': (w - 0.5, h - 0.5), '中央': (w / 2.0, h / 2.0)}
    for r in roots:
        p['根元: ' + r['source']] = tuple(r['img'])
    return p


def root_candidates(inp, mask):
    pl = inp.placement
    out = []
    if inp.rig_hair and inp.rig_hair.get('pivot'):
        cx, cy = inp.rig_hair['pivot']
        u, v = pl.canvas_to_img(cx, cy)
        out.append(dict(source='ld_rig.json hair.pivot', canvas=[cx, cy], img=[u, v]))
    if inp.rig_sway and inp.rig_sway.get('anchor'):
        cx, cy = inp.rig_sway['anchor']
        u, v = pl.canvas_to_img(cx, cy)
        out.append(dict(source='ld_rig.json sway.anchor', canvas=[cx, cy], img=[u, v]))
    b = bbox(mask)
    if b is not None:
        top = b[1]
        rows = mask[top:top + 3]
        xs = np.nonzero(rows)[1]
        u, v = float(xs.mean()) + 0.5, float(top)
        out.append(dict(source='マスクの上端(切り口)の中央', canvas=list(pl.img_to_canvas(u, v)), img=[u, v]))
    # LDSwayBend: anchor が無いときは、網の上端の中央(ローカル (0, maxY))
    u, v = pl.w / 2.0, 0.0
    out.append(dict(source='LDSwayBend の anchor 未設定時(絵の上端の中央)', canvas=list(pl.img_to_canvas(u, v)), img=[u, v]))
    for r in out:
        u, v = r['img']
        inside = 0 <= u <= pl.w and 0 <= v <= pl.h
        r['inside_image'] = bool(inside)
        iu, iv = int(np.floor(u)), int(np.floor(v))
        r['on_mask'] = bool(inside and 0 <= iu < pl.w and 0 <= iv < pl.h and mask[iv, iu])
        if not inside:
            r['note'] = '画像の外。中央へは移さずそのまま記録'
        elif not r['on_mask']:
            # いちばん近い不透明画素までの距離
            ys, xs = np.nonzero(mask)
            d = np.hypot(xs + 0.5 - u, ys + 0.5 - v).min() if len(xs) else float('nan')
            r['note'] = f'透明な所(最寄りの絵まで {d:.1f} px)'
        r['img'] = [round(float(u), 3), round(float(v), 3)]
        r['canvas'] = [round(float(c), 3) for c in r['canvas']]
    return out


def synthetic_cases(part_alpha, threshold):
    """霊夢では scale・flip が使われていない時に、合成した配置で式を試す(実素材の確認とは別)。"""
    m = to_mask(part_alpha, threshold)
    h, w = m.shape
    res = []
    for sc, fl in ((1.0, True), (2.0, False), (2.0, True), (3.0, True)):
        pl = Placement('synthetic', x=37.0, y=21.0, w=w, h=h, canvas_w=w * sc + 80, canvas_h=h * sc + 60, scale=sc, flip=fl)
        H, W = int(pl.canvas_h), int(pl.canvas_w)
        # 「正解の全体画像」を、配置とは別の書き方(拡大と反転を numpy で直接)で作る
        big = np.repeat(np.repeat(m, int(sc), 0), int(sc), 1)
        if fl:
            big = big[:, ::-1]
        truth = np.zeros((H, W), bool); truth[21:21 + big.shape[0], 37:37 + big.shape[1]] = big
        back = place_back(m, pl, (H, W))
        cmpd = compare(truth, back)
        rt = roundtrip(pl, test_points(pl, []))
        res.append(dict(scale=sc, flip=fl, mask=cmpd, max_err_px=max(max(r['err_canvas_px'], r['err_unity_px'], r['err_between_paths_px']) for r in rt),
                        corner_check={r['point']: r['canvas'] for r in rt if r['point'] == '左上の画素中心'}))
    return res


def error_cases():
    """欠損・空画像で、対象名と理由が分かるエラーになるか。"""
    out = []
    try:
        load_alpha('/nonexistent/hair_side_X.png', 'Test/hair_side_X')
        out.append(dict(case='画像なし', ok=False, message='エラーになりませんでした'))
    except PartError as e:
        out.append(dict(case='画像なし', ok=True, message=str(e)))
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'empty.png')
        Image.new('RGBA', (8, 8), (0, 0, 0, 0)).save(p)
        try:
            load_alpha(p, 'Test/empty')
            out.append(dict(case='空画像', ok=False, message='エラーになりませんでした'))
        except PartError as e:
            out.append(dict(case='空画像', ok=True, message=str(e).replace(td, '<一時フォルダ>')))
    try:
        load_part('NoSuchChar', 'hair_side_L')
        out.append(dict(case='キャラなし', ok=False, message='エラーになりませんでした'))
    except PartError as e:
        out.append(dict(case='キャラなし', ok=True, message=str(e).replace(project_root(), '<L2DM>')))
    try:
        load_part('Reimu', 'no_such_part')
        out.append(dict(case='パーツなし', ok=False, message='エラーになりませんでした'))
    except (PartError, KeyError) as e:
        out.append(dict(case='パーツなし', ok=True, message=str(e).replace(project_root(), '<L2DM>')))
    return out


def draw_overlay(full, back, pl, roots, out_dir, threshold, margin=24, k=3):
    H, W = full.shape
    x0 = max(0, int(pl.x) - margin); y0 = max(0, int(pl.y) - margin)
    x1 = min(W, int(np.ceil(pl.x + pl.w * pl.scale)) + margin); y1 = min(H, int(np.ceil(pl.y + pl.h * pl.scale)) + margin)
    img = pv.upscale(pv.mask_overlay(full[y0:y1, x0:x1], back[y0:y1, x0:x1]), k)
    d = ImageDraw.Draw(img)
    # 切り抜きの枠
    d.rectangle(((pl.x - x0) * k, (pl.y - y0) * k, (pl.x - x0 + pl.w * pl.scale) * k - 1, (pl.y - y0 + pl.h * pl.scale) * k - 1), outline=(255, 210, 0))
    cols = [(255, 0, 255), (0, 255, 120), (255, 160, 0), (120, 220, 255)]
    for i, r in enumerate(roots):
        cx, cy = r['canvas']
        pv.cross(d, (cx - x0) * k, (cy - y0) * k, 7, cols[i % len(cols)], 2)
    rows = [((210, 210, 210), '一致(両方にある)'), ((235, 60, 60), '全体画像だけ'), ((60, 120, 255), '切り抜きだけ'),
            ((255, 210, 0), '切り抜きの枠')] + [(cols[i % len(cols)], '根元候補: ' + r['source']) for i, r in enumerate(roots)]
    img2, _ = pv.legend(img, rows + [((0, 0, 0), f'アルファ閾値 {threshold}(両方同じ) / {k}倍')], size=13)
    img2.save(os.path.join(out_dir, 'overlay.png'))
    # 根元の拡大(上端から 24px)
    kz = 8
    zy0 = max(0, int(pl.y) - 6); zy1 = min(H, int(pl.y) + 30)
    zx0 = max(0, int(pl.x) - 6); zx1 = min(W, int(np.ceil(pl.x + pl.w * pl.scale)) + 6)
    z = pv.upscale(pv.mask_overlay(full[zy0:zy1, zx0:zx1], back[zy0:zy1, zx0:zx1]), kz)
    dz = ImageDraw.Draw(z)
    for i, r in enumerate(roots):
        cx, cy = r['canvas']
        pv.cross(dz, (cx - zx0) * kz, (cy - zy0) * kz, 12, cols[i % len(cols)], 2)
    z2, _ = pv.legend(z, rows[:3] + [(cols[i % len(cols)], r['source']) for i, r in enumerate(roots)] + [((0, 0, 0), f'根元まわり {kz}倍')], size=13)
    z2.save(os.path.join(out_dir, 'overlay_zoom.png'))


def draw_placement(inp, back, out_dir, margin=60, k=2):
    """立ち絵の上に、戻した切り抜きの輪郭を描く(配置の重ね図)。"""
    src = os.path.join(project_root(), 'chars', inp.char, 'source', '立ち絵.png')
    if not os.path.exists(src):
        return None
    base = Image.open(src).convert('RGB')
    pl = inp.placement
    H, W = back.shape
    x0 = max(0, int(pl.x) - margin); y0 = max(0, int(pl.y) - margin)
    x1 = min(W, int(pl.x + pl.w * pl.scale) + margin); y1 = min(H, int(pl.y + pl.h * pl.scale) + margin)
    crop = base.crop((x0, y0, x1, y1)).resize(((x1 - x0) * k, (y1 - y0) * k), Image.NEAREST)
    a = np.asarray(crop).astype(np.float32)
    m = back[y0:y1, x0:x1]
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    e = np.repeat(np.repeat(edge, k, 0), k, 1)
    a[e] = (0, 255, 255)
    img = Image.fromarray(a.astype(np.uint8))
    img2, _ = pv.legend(img, [((0, 255, 255), '切り抜きを配置どおりに戻した輪郭(立ち絵の上)')], size=13)
    p = os.path.join(out_dir, 'placement.png'); img2.save(p)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description='ID 00: 座標検証')
    ap.add_argument('--char', required=True)
    ap.add_argument('--part', required=True)
    ap.add_argument('--out', required=True, help='結果の出力先(新しいフォルダ。既存の out は使わない)')
    ap.add_argument('--threshold', type=float, default=0.1, help='アルファ閾値 0〜1(両方の画像で同じ値を使う。既定 0.1 = 揺れの網と同じ)')
    ap.add_argument('--root', default=None, help='L2DM のルート(省略時はこのファイルの場所から)')
    a = ap.parse_args(argv)
    root = a.root or project_root()
    out_dir = a.out if os.path.isabs(a.out) else os.path.join(root, a.out)
    chars_dir = os.path.join(root, 'chars')
    if os.path.commonpath([os.path.abspath(out_dir), chars_dir]) == chars_dir:
        raise SystemExit('出力先を chars/ の中にはできません(既存の結果を守るため)')
    os.makedirs(out_dir, exist_ok=True)

    inp = load_part(a.char, a.part, root)
    pl = inp.placement
    H, W = int(inp.layout['canvasH']), int(inp.layout['canvasW'])
    res = dict(char=a.char, part=a.part, threshold=a.threshold, inputs={})
    for k, p in (('part_png', inp.part_png), ('layer_png', inp.layer_png), ('rough_layout', inp.layout_path), ('ld_rig', inp.rig_path)):
        res['inputs'][k] = dict(path=os.path.relpath(p, root).replace('\\', '/'), sha256=sha256(p) if os.path.exists(p) else None)
    pm = to_mask(inp.part_alpha, a.threshold); fm = to_mask(inp.layer_alpha, a.threshold)
    res['image'] = dict(canvas=[W, H], layer_size=[int(inp.layer_alpha.shape[1]), int(inp.layer_alpha.shape[0])],
                        part_size=[pl.w, pl.h], part_bbox_opaque=bbox(pm), layer_bbox_opaque=bbox(fm),
                        part_transparent_ratio=round(1 - float(pm.mean()), 4),
                        part_margin_px=(lambda b: [b[0], b[1], pl.w - b[2], pl.h - b[3]])(bbox(to_mask(inp.part_alpha, EXPORT_THRESHOLD))))
    res['layout_item'] = inp.item
    res['parent'] = dict(layout=inp.item.get('parent'),
                         unity='BuildAvatar: HeadPivot の子(item.parent=head)。LD メニュー4で <名前>_Pivot(ld_rig の pivot の位置)を間にはさむ',
                         pivots=inp.layout.get('pivots'))
    res['rig_hair'] = inp.rig_hair; res['rig_sway'] = inp.rig_sway
    roots = root_candidates(inp, pm)
    res['root_candidates'] = roots
    rt = roundtrip(pl, test_points(pl, roots))
    res['roundtrip'] = rt
    res['roundtrip_max_px'] = max(max(r['err_canvas_px'], r['err_unity_px'], r['err_between_paths_px']) for r in rt)
    back = place_back(pm, pl, (H, W))
    res['mask'] = compare(fm, back)
    # 切り抜きの時と同じ閾値でも比べる(閾値の違いで差が出ないか)
    res['mask_at_export_threshold'] = compare(to_mask(inp.layer_alpha, EXPORT_THRESHOLD), place_back(to_mask(inp.part_alpha, EXPORT_THRESHOLD), pl, (H, W)))
    # 切り抜きの外にはみ出した絵(全体画像にあって切り抜きの枠の外)
    frame = place_back(np.ones_like(pm), pl, (H, W))
    res['layer_outside_crop'] = int(np.count_nonzero(fm & ~frame))
    # 1px ずらした比較(メモリ上だけ)
    shifted = Placement(**{**pl.__dict__, 'x': pl.x + 1})
    res['shift_test_x_plus_1px'] = compare(fm, place_back(pm, shifted, (H, W)))
    res['shift_detected'] = res['shift_test_x_plus_1px']['mismatch'] > 0
    # 画素の値まで同じか(アルファ全段階)
    ys, xs = np.mgrid[0:pl.h, 0:pl.w]
    cx, cy = pl.img_to_canvas(xs + 0.5, ys + 0.5)
    ix, iy = np.floor(cx).astype(int), np.floor(cy).astype(int)
    ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
    diff = np.zeros(pm.shape, int); diff[ok] = np.abs(inp.part_alpha[ok].astype(int) - inp.layer_alpha[iy[ok], ix[ok]].astype(int))
    res['alpha_value_diff'] = dict(max=int(diff.max()), pixels_differ=int(np.count_nonzero(diff)))
    res['synthetic'] = synthetic_cases(inp.part_alpha, a.threshold)
    res['errors'] = error_cases()
    res['notes'] = inp.notes
    scale_flip_used = [it['name'] for it in inp.layout['items'] if float(it.get('scale', 1)) != 1.0 or it.get('flip')]
    res['scale_or_flip_used_in_layout'] = scale_flip_used

    # 判定
    passed = (res['roundtrip_max_px'] <= 0.5 and res['mask']['mismatch'] == 0 and res['shift_detected']
              and all(s['mask']['mismatch'] == 0 and s['max_err_px'] <= 0.5 for s in res['synthetic'])
              and all(e['ok'] for e in res['errors']))
    res['verdict'] = '合格' if passed else '検証待ち'

    draw_overlay(fm, back, pl, roots, out_dir, a.threshold)
    draw_placement(inp, back, out_dir)
    with open(os.path.join(out_dir, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, 'report.md'), 'w', encoding='utf-8') as f:
        f.write(report(res, a, root))
    print(f"{a.char}/{a.part}: {res['verdict']}  往復誤差 最大 {res['roundtrip_max_px']:.2e} px / マスク不一致 {res['mask']['mismatch']} 画素 / "
          f"1px ずらし {res['shift_test_x_plus_1px']['mismatch']} 画素 → {out_dir}")
    return res


def report(r, a, root):
    L = [f"# ID 00 座標検証 {r['char']} / {r['part']}", '', f"判定: **{r['verdict']}**", '',
         '## 再現コマンド(L2DM のルートで)', '', '```', f"python ld/tools/check_rig_coords.py --char {a.char} --part {a.part} --out {a.out}" + (f' --threshold {a.threshold}' if a.threshold != 0.1 else ''), '```', '',
         '## 入力', '| 種類 | 場所 | SHA-256 |', '|---|---|---|']
    L += [f"| {k} | {v['path']} | {(v['sha256'] or '')[:16]}… |" for k, v in r['inputs'].items()]
    im = r['image']; it = r['layout_item']
    L += ['', '## 画像と配置', f"- 全体 {im['canvas'][0]}×{im['canvas'][1]}、layers の画像 {im['layer_size'][0]}×{im['layer_size'][1]}、切り抜き {im['part_size'][0]}×{im['part_size'][1]}",
          f"- 切り抜きの中の絵がある範囲(閾値 {r['threshold']}): {im['part_bbox_opaque']}、透明な割合 {im['part_transparent_ratio']}",
          f"- 切り抜きの余白(左・上・右・下、切り抜き時の閾値 {EXPORT_THRESHOLD}): {im['part_margin_px']} px",
          f"- 配置: x={it['x']} y={it['y']} scale={it['scale']} flip={it['flip']} order={it['order']} parent={it['parent']}",
          f"- 親子: {r['parent']['unity']}",
          f"- 体の支点(全体画像 px): {r['parent']['pivots']}",
          f"- ld_rig の髪の設定: {json.dumps(r['rig_hair'], ensure_ascii=False)}",
          '', '## 座標の決まり(実ファイルで確認)',
          '- 切り抜き: `ld/ld.py` export_unity の crop_save。絵の外接枠を2px広げた **左上** を item.x / item.y に書く(中心ではない)。',
          '- Unity の位置: `OpenekoBuildAvatar.cs` の Px(x, y) = ((x − W/2)/100, (H/2 − y)/100)。GameObject は Px(item.x + w·scale/2, item.y + h·scale/2) に置く。**上下の反転はここ一回だけ**。',
          '- Sprite: `OpenekoSpriteImport.cs` で pivot = 中央、PPU = 100、FullRect。画像ローカル (u, v) → Sprite ローカル ((u − w/2)/100, (h/2 − v)/100)。flip は X の符号、scale は localScale。',
          '- 親につなぐ時は SetParent(parent, true)(見た目の位置を保つ)ので、親の拡縮は二重にかからない。',
          '', '## 根元の候補', '| 出どころ | 全体画像 px | 画像ローカル px | 画像の中 | 絵の上 | メモ |', '|---|---|---|---|---|---|']
    L += [f"| {c['source']} | {c['canvas']} | {c['img']} | {'○' if c['inside_image'] else '×'} | {'○' if c['on_mask'] else '×'} | {c.get('note', '')} |" for c in r['root_candidates']]
    L += ['', '## 往復誤差(全体画像の px)', '| 点 | 画像ローカル | 全体画像 | Unity ワールド | 画像→全体→画像 | 画像→Unity→全体→画像 | 2つの式の差 |', '|---|---|---|---|---|---|---|']
    L += [f"| {x['point']} | {x['img']} | {x['canvas']} | {x['unity_world']} | {x['err_canvas_px']:.1e} | {x['err_unity_px']:.1e} | {x['err_between_paths_px']:.1e} |" for x in r['roundtrip']]
    L += [f"", f"最大 {r['roundtrip_max_px']:.2e} px(目標 0.5 px 以下)", '',
          '## マスクの重なり(全体画像のアルファ と 切り抜きを戻したアルファ)', '| 比べ方 | IoU | 一致 | 全体だけ | 切り抜きだけ | 不一致 |', '|---|---|---|---|---|---|']
    for k, t in (('mask', f"閾値 {r['threshold']}"), ('mask_at_export_threshold', f'閾値 {EXPORT_THRESHOLD}(切り抜き時)'), ('shift_test_x_plus_1px', f"閾値 {r['threshold']}・X を +1px ずらす(メモリ上)")):
        m = r[k]; L.append(f"| {t} | {m['iou']} | {m['both']} | {m['full_only']} | {m['part_only']} | {m['mismatch']} |")
    L += ['', f"- アルファの値そのもの: 差の最大 {r['alpha_value_diff']['max']}、違う画素 {r['alpha_value_diff']['pixels_differ']}",
          f"- 切り抜きの枠の外にある絵(全体画像側): {r['layer_outside_crop']} 画素",
          f"- 1px ずらしを検出: {'できた' if r['shift_detected'] else 'できなかった'}",
          '', '## 合成した配置での試験(実素材の確認とは別)',
          f"レイアウトで scale・flip を使っているパーツ: {r['scale_or_flip_used_in_layout'] or 'なし'}。式だけを、拡大・反転を numpy で直接作った正解と比べた。", '',
          '| scale | flip | 不一致画素 | 往復誤差の最大 px |', '|---|---|---|---|']
    L += [f"| {s['scale']} | {s['flip']} | {s['mask']['mismatch']} | {s['max_err_px']:.1e} |" for s in r['synthetic']]
    L += ['', '## 欠損・空画像のとき', '| 場合 | 期待どおり | 出たメッセージ |', '|---|---|---|']
    L += [f"| {e['case']} | {'○' if e['ok'] else '×'} | {e['message']} |" for e in r['errors']]
    L += ['', '## 確認図', '- overlay.png … 重ね図(灰=一致、赤=全体画像だけ、青=切り抜きだけ、黄=切り抜きの枠、十字=根元候補)',
          '- overlay_zoom.png … 根元まわりの拡大', '- placement.png … 立ち絵の上に、戻した切り抜きの輪郭', '',
          '## 既存データ', '- chars/ の画像・JSON には書き込んでいない(出力先が chars/ の中だとエラーで止まる)。', '']
    if r['notes']:
        L += ['## メモ'] + ['- ' + n for n in r['notes']]
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    try:
        main()
    except (PartError, KeyError, ValueError) as e:
        raise SystemExit(f'エラー: {e}')
