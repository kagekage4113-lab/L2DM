"""ID 08: スカートの形を読み、腰の固定帯と、左右の輪郭から裾へ広がる格子を作る。

使い方(L2DM のルートで):
  python ld/tools/autorig_skirt.py --char Reimu --part sway_skirt --out work/rig-tests/08-Reimu-skirt

出力(--out。chars/ の中には書かない):
  grid.png     格子(固定する行・つなぎ・切ったつなぎ・裾)
  pinning.png  今の OpenekoCloth(プリーツスカートのプリセット)で動かない点と、腰の固定線の比較
  tests.png    頑丈さの試験の図
  metrics.json / report.md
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
from autorig.parts import skirt  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig.unity_port import SpriteMesh, TOP, smoothstep, clamp01  # noqa: E402

# OpenekoCloth のプリセット 0(プリーツスカート)。pinnedFade は既定の 0.15(ld/unity/Sway/Runtime/OpenekoCloth.cs)
SKIRT_PRESET = dict(name='プリーツスカート', pinned_range=0.06, pinned_fade=0.15, grid_cols=14, grid_rows=10, alpha_threshold=0.1)


def mobility(t, p, fade):
    if t <= p:
        return 0.0
    return smoothstep(0.0, 1.0, clamp01((t - p) / max(0.0001, fade)))


def draw_grid(rgba, r, k=1.6):
    img = preview.rgba_on_checker(rgba, 1, dim=0.5)
    W, H = img.size
    img = img.resize((int(W * k), int(H * k)), Image.NEAREST)
    d = ImageDraw.Draw(img)
    P = lambda p: (float(p[0]) * k, float(p[1]) * k)
    g = r.grid
    for a, b, kind in r.links:
        col = (255, 220, 0) if a[0] < r.fixed_rows and b[0] < r.fixed_rows else (120, 200, 255)
        d.line([P(g[a]), P(g[b])], fill=col, width=2)
    for c in r.cut_links:
        a, b = c[0], c[1]
        d.line([P(g[a]), P(g[b])], fill=(255, 40, 40), width=3)
    d.line([P(p) for p in r.hem], fill=(0, 255, 255), width=2)
    d.line([P(p) for p in r.waist], fill=(255, 0, 255), width=3)
    for j in range(g.shape[0]):
        for i in range(g.shape[1]):
            x, y = P(g[j, i]); rr = 4
            if j < r.fixed_rows:
                d.rectangle((x - rr, y - rr, x + rr, y + rr), fill=(255, 255, 255), outline=(0, 0, 0))
            else:
                d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(70, 140, 255), outline=(0, 0, 0))
    rows = [((255, 0, 255), '腰の固定線'), ((255, 255, 255), '固定する点(帯の上の縁と腰の固定線)'), ((70, 140, 255), '動く点'),
            ((120, 200, 255), 'つなぎ(縦・横)'), ((255, 220, 0), '固定帯のつなぎ'), ((255, 40, 40), '透明な所をまたぐので切ったつなぎ'),
            ((0, 255, 255), '裾の線(フリルの切れ目に入らない高さ)')]
    return preview.legend(img, rows, size=13)[0]


def waist_y_at(r, x):
    return np.interp(x, r.waist[:, 0], r.waist[:, 1], left=np.nan, right=np.nan)


def cloth_pinning(alpha, r, preset, auto=True):
    sm = SpriteMesh(alpha, preset['grid_cols'], preset['grid_rows'], TOP, auto, preset['alpha_threshold'])
    H, W = alpha.shape
    mask = alpha.astype(np.float32) / 255.0 > preset['alpha_threshold']
    cell = H / preset['grid_rows']
    # 案: 腰の固定線から裾までの縦の割合(固定線より上は 0)
    hem_y = lambda x: np.interp(x, r.hem[:, 0], r.hem[:, 1])
    out = []
    for v, (lx, ly) in enumerate(sm.rest):
        u, y = lx * 100 + W / 2, H / 2 - ly * 100
        rx, ry = W / preset['grid_cols'] / 2, H / preset['grid_rows'] / 2
        near = mask[max(0, int(y - ry)):min(H, int(y + ry) + 1), max(0, int(u - rx)):min(W, int(u + rx) + 1)].any()
        wy = waist_y_at(r, u)
        wy_ref = wy if not np.isnan(wy) else float(np.nanmax(r.waist[:, 1]))
        mob = mobility(sm.along[v], preset['pinned_range'], preset['pinned_fade'])
        in_band = (not np.isnan(wy)) and y <= wy + 0.5
        below = y > wy_ref + 0.5 * cell
        t = clamp01((y - wy_ref) / max(1.0, hem_y(u) - wy_ref))
        mob_p = 0.0 if y <= wy_ref else mobility(t, 0.0, preset['pinned_fade'])
        out.append(dict(v=v, img=[round(u, 2), round(y, 2)], along=round(float(sm.along[v]), 4), mobility=round(mob, 4),
                        mobility_waist=round(mob_p, 4), near_pixels=bool(near), in_band=bool(in_band), below_waist=bool(below)))
    return sm, out


def count(rows, key):
    near = [o for o in rows if o['near_pixels']]
    return dict(near=len(near), pinned=sum(1 for o in near if o[key] <= 0),
                pinned_below_waist=sum(1 for o in near if o['below_waist'] and o[key] <= 0),
                moving_in_band=sum(1 for o in near if o['in_band'] and o[key] > 0))


def draw_pinning(rgba, r, rows, key, k=1.0):
    img = preview.rgba_on_checker(rgba, 1, dim=0.45); d = ImageDraw.Draw(img)
    d.line([tuple(p) for p in r.waist], fill=(255, 0, 255), width=2)
    for o in rows:
        x, y = o['img']
        if not o['near_pixels']:
            continue
        if o[key] <= 0:
            col = (255, 40, 40) if o['below_waist'] else (255, 255, 255)
            d.rectangle((x - 4, y - 4, x + 4, y + 4), fill=col, outline=(0, 0, 0))
        elif o['in_band']:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 160, 0), outline=(0, 0, 0))
        else:
            t = o[key]; d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(int(70 - 10 * t), int(140 + 90 * t), int(255 - 165 * t)), outline=(0, 0, 0))
    rows_l = [((255, 255, 255), '動かない点(腰の帯の中 = 正しい)'), ((255, 40, 40), '動かない点(腰より下 = 意図しない固定)'),
              ((255, 160, 0), '腰の帯の中なのに動く点'), ((70, 140, 255), '動く点(青=硬い → 緑=柔らかい)'), ((255, 0, 255), '腰の固定線')]
    return preview.legend(img, rows_l, size=12)[0]


# ---------------------------------------------------------------- 試験
def synth_skirt(W=200, H=160, top=10, band=12, waist=(70, 130), hem_y=150, hem=(10, 190), slit=False):
    """台形のスカート。上の帯は waist の幅、下へ広がって裾は hem の幅。腰の線の正解は top + band。"""
    a = np.zeros((H, W), np.uint8)
    for y in range(top, hem_y):
        t = 0.0 if y < top + band else (y - top - band) / max(1, hem_y - top - band)
        x0 = waist[0] + (hem[0] - waist[0]) * t; x1 = waist[1] + (hem[1] - waist[1]) * t
        a[y, int(round(x0)):int(round(x1))] = 255
    if slit:   # 裾の中央に深い切れ込み
        for y in range(hem_y - 60, hem_y):
            w = int((y - (hem_y - 60)) * 0.35) + 1
            a[y, W // 2 - w:W // 2 + w] = 0
    return a, top + band


def run_tests(alpha, base, anchor):
    tests = []; figs = []

    def add(name, ok, detail):
        tests.append(dict(name=name, ok=bool(ok), detail=detail))
    try:
        skirt.analyze(np.zeros((40, 30), np.uint8)); add('空の画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('空の画像はエラーにする', True, str(e))
    rng = np.random.default_rng(7); noise = np.zeros((120, 120), np.uint8)
    for _ in range(25):
        y, x = rng.integers(0, 118), rng.integers(0, 118); noise[y:y + 2, x:x + 2] = 255
    try:
        skirt.analyze(noise); add('ノイズだけの画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('ノイズだけの画像はエラーにする', True, str(e))
    sa, wy_true = synth_skirt()
    rs = skirt.analyze(sa, anchor_img=(100, wy_true))
    err = float(np.max(np.abs(rs.waist[:, 1] - wy_true)))
    add('合成のスカート: 腰の固定線の高さ', err <= 2.0, f'正解 y={wy_true}、ずれの最大 {err:.2f} px(許容 2 px)')
    ok = rs.info['vertices_outside'] == 0 and rs.info['cut_links'] == 0 and rs.info['flipped_quads'] == 0 and rs.info['cover_ratio'] > 0.95
    add('合成のスカート: 点がすべて絵の中、切ったつなぎ 0、裏返り 0、覆う割合 95% 超', ok,
        f"外の点 {rs.info['vertices_outside']}、切ったつなぎ {rs.info['cut_links']}、裏返り {rs.info['flipped_quads']}、覆う割合 {rs.info['cover_ratio']*100:.1f}%")
    figs.append(('合成のスカート', sa, rs))
    ss, _ = synth_skirt(slit=True)
    rsl = skirt.analyze(ss, anchor_img=(100, wy_true))
    # 切れ込みをまたぐ横のつなぎが、つながれていないか
    md = ss > 25
    bad = 0
    for a_, b_, kind in rsl.links:
        outer = (kind == 'v' and a_[1] in (0, rsl.grid.shape[1] - 1)) or (kind == 'h' and a_[0] == rsl.grid.shape[0] - 1)
        if not outer and skirt._inside_ratio(md, rsl.grid[a_], rsl.grid[b_]) < 0.85:
            bad += 1
    add('切れ込みのあるスカート: 透明な所をまたいでつながない(点も切れ込みに入らない)', bad == 0 and rsl.info['vertices_outside'] == 0,
        f"つないだまま透明をまたぐ内側のつなぎ {bad}、切れ込みに入った点 {rsl.info['vertices_outside']}、切ったつなぎ {rsl.info['cut_links']}、裏返り {rsl.info['flipped_quads']}")
    figs.append(('切れ込みのあるスカート', ss, rsl))
    # 中に穴(透明)がある形: 穴をまたぐつなぎは切り、判定は「人が見て確かめる」
    sh, _ = synth_skirt()
    sh[70:120, 85:115] = 0
    rh = skirt.analyze(sh, anchor_img=(100, wy_true))
    mh = sh > 25; badh = 0
    for a_, b_, kind in rh.links:
        outer = (kind == 'v' and a_[1] in (0, rh.grid.shape[1] - 1)) or (kind == 'h' and a_[0] == rh.grid.shape[0] - 1)
        if not outer and skirt._inside_ratio(mh, rh.grid[a_], rh.grid[b_]) < 0.85:
            badh += 1
    add('穴のある形: 穴をまたぐつなぎを切り、人が見て確かめるにする', rh.info['cut_links'] > 0 and badh == 0 and rh.status == 'review',
        f"切ったつなぎ {rh.info['cut_links']}、つないだまま穴をまたぐもの {badh}、判定 {rh.status}")
    figs.append(('穴のある形', sh, rh))
    W = alpha.shape[1]
    am = alpha[:, ::-1].copy(); anc_m = None if anchor is None else (W - anchor[0], anchor[1])
    rm = skirt.analyze(am, anchor_img=anc_m)
    gm = rm.grid[:, ::-1].copy(); gm[..., 0] = W - gm[..., 0]
    dm = float(np.max(np.hypot(*(gm - base.grid).reshape(-1, 2).T)))
    add('左右反転: 反転した格子になる', dm < 1.0, f'格子の点の最大のずれ {dm:.3f} px')
    H = alpha.shape[0]
    af = alpha[::-1].copy(); anc_f = None if anchor is None else (anchor[0], H - anchor[1])
    rf = skirt.analyze(af, anchor_img=anc_f)
    gf = rf.grid.copy(); gf[..., 1] = H - gf[..., 1]
    df = float(np.max(np.hypot(*(gf - base.grid).reshape(-1, 2).T)))
    add('上下反転(腰が下): 腰を下と判断し、同じ格子になる', rf.root_side == 'bottom' and df < 1e-6, f'腰の向き {rf.root_side}、最大のずれ {df:.2e} px')
    pad = np.zeros((alpha.shape[0], W + 40), np.uint8); pad[:, :W] = alpha
    for _ in range(12):
        y, x = rng.integers(0, alpha.shape[0] - 3), rng.integers(W + 8, W + 37); pad[y:y + 2, x:x + 2] = 255
    rn = skirt.analyze(pad, anchor_img=anchor)
    dn = float(np.max(np.hypot(*(rn.grid - base.grid).reshape(-1, 2).T)))
    add('離れたノイズを足しても格子が同じ', dn < 1e-6, f'最大のずれ {dn:.2e} px')
    r2 = skirt.analyze(alpha, anchor_img=anchor)
    src = open(skirt.__file__, encoding='utf-8').read()
    banned = [w for w in ('random', 'side_hair', 'phase') if w in src]
    add('乱数・髪用の処理を使わない', np.array_equal(r2.grid, base.grid) and not banned, f"2 回の結果が一致、コード中の該当語: {banned or 'なし'}")
    return tests, figs


def to_rgba(alpha):
    o = np.zeros(alpha.shape + (4,), np.uint8); o[..., :3] = (210, 80, 80); o[..., 3] = alpha
    return o


def main():
    ap = argparse.ArgumentParser(description='スカートの形を読む(ID 08)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1)
    ap.add_argument('--cols', type=int, default=8); ap.add_argument('--rows', type=int, default=6)
    ap.add_argument('--root', default=None)
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    anchor = None
    if pin.rig_sway and pin.rig_sway.get('anchor'):
        anchor = tuple(pin.placement.canvas_to_img(*pin.rig_sway['anchor']))
    res = skirt.analyze(pin.part_alpha, a.threshold, anchor_img=anchor, cols=a.cols, rows=a.rows)
    draw_grid(rgba, res).save(os.path.join(out, 'grid.png'))
    sm, rows = cloth_pinning(pin.part_alpha, res, SKIRT_PRESET)
    preview.side_by_side([draw_pinning(rgba, res, rows, 'mobility'), draw_pinning(rgba, res, rows, 'mobility_waist')],
                         titles=[f"今: 列ごとに根元を探す(固定範囲 {SKIRT_PRESET['pinned_range']})", '案: 腰の固定線より上だけ固定']).save(os.path.join(out, 'pinning.png'))
    tests, figs = run_tests(pin.part_alpha, res, anchor)
    preview.side_by_side([draw_grid(to_rgba(al), r, 2) for _, al, r in figs], titles=[t for t, _, _ in figs]).save(os.path.join(out, 'tests.png'))
    cur = count(rows, 'mobility'); prop = count(rows, 'mobility_waist')
    # 今の Inspector だけでできる設定: 「根元の線を絵から自動で見つける」をオフ、「動かない範囲」= 腰の固定線の高さ(中央値)/ 絵の高さ
    Hh = pin.part_alpha.shape[0]
    wy_med = float(np.median(res.waist[:, 1])) if res.root_side == 'top' else Hh - float(np.median(res.waist[:, 1]))
    rec = round(wy_med / Hh, 2)
    _, rows_off = cloth_pinning(pin.part_alpha, res, dict(SKIRT_PRESET, pinned_range=rec), auto=False)
    setting_only = dict(auto_detect_root=False, pinned_range=rec, **count(rows_off, 'mobility'))
    m = dict(char=a.char, part=a.part, status=res.status, warnings=res.warnings, root_side=res.root_side,
             anchor_img=None if anchor is None else [round(v, 3) for v in anchor], band_px=round(res.band, 2),
             grid_cols=a.cols, grid_rows=a.rows, fixed_rows=res.fixed_rows,
             grid=[[[round(float(x), 2), round(float(y), 2)] for x, y in row] for row in res.grid],
             cut_links=[[list(c[0]), list(c[1]), c[2], c[3]] for c in res.cut_links], info=res.info,
             current_cloth=dict(preset=SKIRT_PRESET, **cur), proposal_waist=prop, setting_only=setting_only,
             tests=tests, all_tests_ok=all(t['ok'] for t in tests))
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=float)
    i = res.info
    L = [f'# ID 08 スカートの格子: {a.char} / {a.part}\n',
         f'- 判定: **{res.status}**(ready = そのまま使える / review = 人が見て確かめる)',
         f"- 腰の向き: {'上' if res.root_side == 'top' else '下'}、帯の太さ {res.band:.1f} px(ld_rig の anchor {'から' if anchor else 'が無いので高さの 8%'})",
         f"- 腰の幅 {i['waist_width']:.0f} px、裾の幅 {i['hem_width']:.0f} px、格子 {a.cols}×{a.rows}(上の 2 行を固定)、点 {i['vertices']} 個",
         f"- 点が絵の外: {i['vertices_outside']} 個、裏返った四角形: {i['flipped_quads']} 個、格子が絵を覆う割合 {i['cover_ratio']*100:.1f}%(はみ出し {i['spill_ratio']*100:.2f}%)",
         f"- つなぎ {i['links']} 本、透明な所をまたぐので切ったつなぎ {i['cut_links']} 本"]
    for c in res.cut_links:
        L.append(f"  - 切った: 行{c[0][0]}列{c[0][1]} → 行{c[1][0]}列{c[1][1]}({'横' if c[2] == 'h' else '縦'}、絵の上にあるのは {c[3]*100:.0f}%)")
    L.append(f"- 今の OpenekoCloth(プリセット「{SKIRT_PRESET['name']}」、固定範囲 {SKIRT_PRESET['pinned_range']}、網 {SKIRT_PRESET['grid_cols']}×{SKIRT_PRESET['grid_rows']}): "
             f"絵のある点 {cur['near']} 個のうち動かない点 {cur['pinned']} 個、**腰より下なのに動かない点 {cur['pinned_below_waist']} 個**、腰の帯の中なのに動く点 {cur['moving_in_band']} 個")
    L.append(f"- 案(腰の固定線より上だけ固定): 動かない点 {prop['pinned']} 個、腰より下の固定 {prop['pinned_below_waist']} 個、帯の中で動く点 {prop['moving_in_band']} 個")
    so = setting_only
    L.append(f"- **今の Inspector の設定だけで直す案**: 「根元の線を絵から自動で見つける」をオフ、「動かない範囲」を {so['pinned_range']:.2f} にすると、"
             f"動かない点 {so['pinned']} 個、腰より下の固定 {so['pinned_below_waist']} 個、帯の中で動く点 {so['moving_in_band']} 個(Python で網を再現して数えた値。Unity では未確認)")
    if i['outline_links_on_concave_edge']:
        L.append(f"- 輪郭がへこんでいて少し外に出る外周のつなぎ {len(i['outline_links_on_concave_edge'])} 本(つないだまま。裾のフリルの張り出しなど)")
    for wn in res.warnings:
        L.append(f'- 注意: {wn}')
    L.append('\n## 頑丈さの試験\n')
    for t in tests:
        L.append(f"- {'合格' if t['ok'] else '不合格'}: {t['name']}({t['detail']})")
    L.append('\n図: grid.png(格子)、pinning.png(今の設定で動かない点)、tests.png(合成・切れ込み)')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
