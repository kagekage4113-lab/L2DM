"""ID 16・17: 肩に掛かる布(振り分けの SHOULDER)の肩の固定区間・左右の自由端・格子を読み、布の計算につなぐ。

使い方(L2DM のルートで):
  python ld/tools/autorig_shoulder.py --char Alice --part sway_cape --out work/rig-tests/16-Alice-cape

出力(--out。chars/ の中には書かない):
  shoulder.png  肩の輪郭・固定線・左右の縁・自由端(内側 / 外側)・裾・格子
  pinning.png   今の OpenekoCloth(プリセット「マント・ケープ」)で動かない点と、肩の固定線の比較
  motion.png    Python の布の計算(体を横に動かして止める)の、いちばん振れた時と止まった後の形
  metrics.json / report.md
キャラ名や部品名で処理は変えない。Unity では確かめていない(Python で同じ考え方の計算をしただけ)。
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
from autorig.parts import shoulder as SH  # noqa: E402
from autorig.parts import skirt  # noqa: E402
from autorig import cloth_sim  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig.unity_port import SpriteMesh, TOP  # noqa: E402

# OpenekoCloth のプリセット 5(マント・ケープ)。pinnedFade は既定の 0.15(ld/unity/Sway/Runtime/OpenekoCloth.cs)
CAPE_PRESET = dict(name='マント・ケープ', pinned_range=0.1, pinned_fade=0.15, grid_cols=12, grid_rows=14, alpha_threshold=0.1)
# スカートの値(ID 08・09)。この試験では読むだけで変えない。変わっていないことを試験で確かめる
SKIRT_PRESET_EXPECTED = dict(name='プリーツスカート', pinned_range=0.06, pinned_fade=0.15, grid_cols=14, grid_rows=10, alpha_threshold=0.1)


def to_rgba(alpha):
    a = np.asarray(alpha, np.uint8)
    return np.dstack([np.full(a.shape, 200, np.uint8)] * 3 + [a])


def draw(rgba, r, k=2.0, grid=True):
    img = preview.rgba_on_checker(rgba, 1, dim=0.5)
    W, H = img.size
    img = img.resize((int(W * k), int(H * k)), Image.NEAREST)
    d = ImageDraw.Draw(img)
    P = lambda p: (float(p[0]) * k, float(p[1]) * k)
    for p in r.panels:
        g = p.grid
        if grid:
            for a, b, kind in p.links:
                col = (255, 220, 0) if a[0] < p.fixed_rows and b[0] < p.fixed_rows else (120, 200, 255)
                d.line([P(g[a]), P(g[b])], fill=col, width=1)
            for c in p.cut_links:
                d.line([P(g[c[0]]), P(g[c[1]])], fill=(255, 40, 40), width=3)
        d.line([P(q) for q in p.shoulder], fill=(255, 255, 255), width=3)
        d.line([P(q) for q in p.fixed], fill=(255, 0, 255), width=3)
        d.line([P(q) for q in p.left], fill=(0, 230, 120), width=3)
        d.line([P(q) for q in p.right], fill=(0, 230, 120), width=3)
        d.line([P(q) for q in p.hem], fill=(0, 255, 255), width=2)
        if grid:
            for j in range(g.shape[0]):
                for i in range(g.shape[1]):
                    x, y = P(g[j, i])
                    if j < p.fixed_rows:
                        d.rectangle((x - 3, y - 3, x + 3, y + 3), fill=(255, 255, 255), outline=(0, 0, 0))
                    else:
                        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(70, 140, 255), outline=(0, 0, 0))
        for side, e in p.ends.items():
            x, y = P(e)
            col = (255, 150, 0) if side == p.inner else (255, 40, 40)
            d.ellipse((x - 8, y - 8, x + 8, y + 8), fill=col, outline=(0, 0, 0), width=2)
    cx = r.center_x * k
    d.line([(cx, 0), (cx, H * k)], fill=(160, 160, 160), width=1)
    rows = [((255, 255, 255), '肩の輪郭(固定区間の上の縁)'), ((255, 0, 255), '肩の固定線(ここより上は動かない)'),
            ((0, 230, 120), '左右の縁'), ((0, 255, 255), '裾'), ((255, 40, 40), '外側の自由端'), ((255, 150, 0), '内側の自由端(中心の線に近い方)'),
            ((160, 160, 160), '布全体の中心(anchor の x)')]
    if grid:
        rows += [((70, 140, 255), '動く点'), ((255, 40, 40), '透明な所をまたぐので切ったつなぎ')]
    return preview.legend(img, rows, size=12)[0]


def mobility(t, p, fade):
    from autorig.unity_port import smoothstep, clamp01
    if t <= p:
        return 0.0
    return smoothstep(0.0, 1.0, clamp01((t - p) / max(0.0001, fade)))


def fixed_y_at(r, x):
    for p in r.panels:
        if p.fixed[0, 0] - 0.5 <= x <= p.fixed[-1, 0] + 0.5:
            return float(np.interp(x, p.fixed[:, 0], p.fixed[:, 1]))
    return np.nan


def cloth_pinning(alpha, r, preset, auto=True):
    """今の OpenekoCloth の考え方(上からの割合 pinned_range より上は動かない)で、網の点ごとに動くかを調べ、
    肩の固定線と比べる。in_band: 肩の固定線より上(動かないのが正しい)。free_side: 肩の固定区間の外の列(垂れ下がる縁)。"""
    sm = SpriteMesh(alpha, preset['grid_cols'], preset['grid_rows'], TOP, auto, preset['alpha_threshold'])
    H, W = alpha.shape
    mask = alpha.astype(np.float32) / 255.0 > preset['alpha_threshold']
    out = []
    for v, (lx, ly) in enumerate(sm.rest):
        u, y = lx * 100 + W / 2, H / 2 - ly * 100
        rx, ry = W / preset['grid_cols'] / 2, H / preset['grid_rows'] / 2
        near = mask[max(0, int(y - ry)):min(H, int(y + ry) + 1), max(0, int(u - rx)):min(W, int(u + rx) + 1)].any()
        fy = fixed_y_at(r, u)
        mob = mobility(sm.along[v], preset['pinned_range'], preset['pinned_fade'])
        in_band = (not np.isnan(fy)) and y <= fy + 0.5
        out.append(dict(v=v, img=[round(u, 2), round(y, 2)], mobility=round(mob, 4), near_pixels=bool(near),
                        in_band=bool(in_band), free_side=bool(np.isnan(fy))))
    return sm, out


def count(rows):
    near = [o for o in rows if o['near_pixels']]
    return dict(near=len(near), pinned=sum(1 for o in near if o['mobility'] <= 0),
                pinned_outside_shoulder=sum(1 for o in near if not o['in_band'] and o['mobility'] <= 0),
                moving_in_shoulder=sum(1 for o in near if o['in_band'] and o['mobility'] > 0))


def draw_pinning(rgba, r, rows):
    img = preview.rgba_on_checker(rgba, 1, dim=0.45)
    img = img.resize((img.width * 2, img.height * 2), Image.NEAREST); d = ImageDraw.Draw(img)
    for p in r.panels:
        d.line([(x * 2, y * 2) for x, y in p.fixed], fill=(255, 0, 255), width=3)
    for o in rows:
        if not o['near_pixels']:
            continue
        x, y = o['img'][0] * 2, o['img'][1] * 2
        if o['mobility'] <= 0:
            col = (255, 255, 255) if o['in_band'] else (255, 40, 40)
            d.rectangle((x - 4, y - 4, x + 4, y + 4), fill=col, outline=(0, 0, 0))
        elif o['in_band']:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 160, 0), outline=(0, 0, 0))
        else:
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(70, 140, 255), outline=(0, 0, 0))
    rows_l = [((255, 255, 255), '動かない点(肩の固定線より上 = 正しい)'), ((255, 40, 40), '動かない点(肩の外や固定線より下 = 意図しない固定)'),
              ((255, 160, 0), '肩の固定線より上なのに動く点'), ((70, 140, 255), '動く点'), ((255, 0, 255), '肩の固定線')]
    return preview.legend(img, rows_l, size=12)[0]


# ---------------------------------------------------------------- 試験
def synth_cape(W=240, H=150, gap=True, slope=0.0):
    """左右二枚の肩掛け。上の辺(肩)は slope の傾きで外へ下がり、外側の縁は外へ広がって垂れる。肩の正解は上の辺。"""
    a = np.zeros((H, W), np.uint8)
    cx = W // 2
    for x in range(W):
        dxc = abs(x + 0.5 - cx)
        if gap and dxc < 6 + 0.0:
            continue
        top = 10 + slope * max(0.0, dxc - 30)
        for y in range(int(top), H - 10):
            t = (y - 10) / (H - 20)
            half = 80 + 25 * t
            if dxc <= half:
                a[y, x] = 255
    return a


def run_tests(alpha, base, anchor):
    tests = []
    add = lambda n, ok, d: tests.append(dict(name=n, ok=bool(ok), detail=d))
    H, W = alpha.shape
    # 左右反転: 一枚の数、固定区間、自由端が鏡写し(1 px 以内)
    am = alpha[:, ::-1].copy(); anc_m = None if anchor is None else (W - anchor[0], anchor[1])
    rm = SH.analyze(am, anchor_img=anc_m)
    ok = len(rm.panels) == len(base.panels)
    dmax = 0.0
    if ok:
        for p, q in zip(base.panels, rm.panels[::-1]):
            dmax = max(dmax, abs(p.fixed_x[0] - (W - q.fixed_x[1])), abs(p.fixed_x[1] - (W - q.fixed_x[0])),
                       np.hypot(p.ends['left'][0] - (W - q.ends['right'][0]), p.ends['left'][1] - q.ends['right'][1]),
                       np.hypot(p.ends['right'][0] - (W - q.ends['left'][0]), p.ends['right'][1] - q.ends['left'][1]))
            ok &= (p.inner == {'left': 'right', 'right': 'left', '': ''}[q.inner])
    add('左右反転: 一枚の数・肩の固定区間・自由端・内側と外側が鏡写し(1 px 以内)', ok and dmax <= 1.0, f'{len(rm.panels)} 枚 / {len(base.panels)} 枚、ずれ最大 {dmax:.2f} px')
    # 同じ入力で毎回同じ
    r2 = SH.analyze(alpha, anchor_img=anchor)
    add('同じ入力で毎回同じ格子', all(np.allclose(p.grid, q.grid) for p, q in zip(base.panels, r2.panels)), f'{len(r2.panels)} 枚')
    # 余白を足しても同じ(位置だけずれる)
    pad = np.pad(alpha, ((7, 3), (11, 5)))
    rp = SH.analyze(pad, anchor_img=None if anchor is None else (anchor[0] + 11, anchor[1] + 7))
    dp = max((float(np.abs(p.grid - (q.grid - (11, 7))).max()) for p, q in zip(base.panels, rp.panels)), default=np.inf)
    add('余白を足しても同じ格子(位置だけずれる)', len(rp.panels) == len(base.panels) and dp < 1e-6, f'ずれ最大 {dp:.2e} px')
    # 空・ノイズだけ → エラーで止まる
    try:
        SH.analyze(np.zeros((40, 40), np.uint8)); e1 = False
    except PartError:
        e1 = True
    nz = np.zeros((60, 60), np.uint8); nz[5, 5] = nz[30, 40] = 255
    try:
        SH.analyze(nz); e2 = False
    except PartError:
        e2 = True
    add('空の画像・点のノイズだけの画像は格子を作らずに理由を返す', e1 and e2, f'空 {e1} / ノイズ {e2}')
    # 合成: 二枚の肩掛け。肩の固定線は上の辺から band の高さ、内側の端は中心側
    S = synth_cape()
    rs = SH.analyze(S, anchor_img=(120, 10 + 12))
    okp = len(rs.panels) == 2 and rs.panels[0].inner == 'right' and rs.panels[1].inner == 'left'
    fy = max(float(np.abs(p.fixed[:, 1] - (10 + 12 + 0.75)).max()) for p in rs.panels) if okp else np.inf
    add('合成(二枚の肩掛け、肩は水平): 二枚に分け、固定線は肩から帯の厚みの所、内側の端は中心側', okp and fy <= 1.5, f'{len(rs.panels)} 枚、固定線の高さのずれ最大 {fy:.2f} px')
    # 合成: 肩が外へ 45 度より急に下がる → 固定区間は平らな所だけ(外の斜めは垂れる縁)
    S2 = synth_cape(slope=1.6)
    rs2 = SH.analyze(S2, anchor_img=(120, 22))
    fs = [p.info['fixed_share'] for p in rs2.panels]
    okf = len(rs2.panels) == 2 and all(0.15 < f < 0.6 for f in fs)
    add('合成(肩が外へ急に下がる): 固定区間は平らな肩だけで、急な所は動く縁にする', okf, f'固定区間の横幅の割合 {fs}')
    # 合成: 前が開いていない一枚(中心をまたぐ) → 一枚、両端とも外側
    S3 = synth_cape(gap=False)
    rs3 = SH.analyze(S3, anchor_img=(120, 22))
    add('合成(前が閉じた一枚): 一枚として扱い、両端とも外側', len(rs3.panels) == 1 and rs3.panels[0].inner == '', f'{len(rs3.panels)} 枚、内側 {rs3.panels[0].inner!r}')
    return tests


def main():
    ap = argparse.ArgumentParser(description='肩に掛かる布の肩の固定区間・自由端・格子と布の計算')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1); ap.add_argument('--cols', type=int, default=6); ap.add_argument('--rows', type=int, default=5)
    ap.add_argument('--root', default=None)
    a = ap.parse_args(); root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
        anchor = None
        if pin.rig_sway and pin.rig_sway.get('anchor'):
            anchor = tuple(pin.placement.canvas_to_img(*pin.rig_sway['anchor']))
        res = SH.analyze(pin.part_alpha, a.threshold, anchor_img=anchor, cols=a.cols, rows=a.rows)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    draw(rgba, res).save(os.path.join(out, 'shoulder.png'))
    sm, rows = cloth_pinning(pin.part_alpha, res, CAPE_PRESET)
    draw_pinning(rgba, res, rows).save(os.path.join(out, 'pinning.png'))
    cur = count(rows)
    # 今の Inspector だけでできる設定: 「根元の線を絵から自動で見つける」をオフ、「動かない範囲」= 肩の固定線の高さ(中央値)/ 絵の高さ
    Hh = pin.part_alpha.shape[0]
    rec = round(float(np.median(np.concatenate([p.fixed[:, 1] for p in res.panels]))) / Hh, 2)
    _, rows_off = cloth_pinning(pin.part_alpha, res, dict(CAPE_PRESET, pinned_range=rec), auto=False)
    setting_only = dict(auto_detect_root=False, pinned_range=rec, **count(rows_off))
    tests = run_tests(pin.part_alpha, res, anchor)
    # 布の計算(Python): 体を横に動かして止める
    sim = cloth_sim.run_panels(res, pin.part_alpha.shape)
    cloth_sim.draw_motion(rgba, res, sim).save(os.path.join(out, 'motion.png'))
    tests += cloth_sim.tests(res, sim)
    import autorig_skirt  # noqa: E402  スカートの試験の道具(同じフォルダ)
    same = autorig_skirt.SKIRT_PRESET == SKIRT_PRESET_EXPECTED
    tests.append(dict(name='スカートの調整値(プリーツスカートのプリセット)は変わっていない', ok=bool(same),
                      detail=f"今の値 {autorig_skirt.SKIRT_PRESET}"))
    mtx = dict(char=a.char, part=a.part, status=res.status, warnings=res.warnings, anchor_img=None if anchor is None else [round(v, 3) for v in anchor],
               info=res.info, current_cloth=dict(preset=CAPE_PRESET, **cur), setting_only=setting_only, motion=sim['summary'], tests=tests,
               all_tests_ok=all(t['ok'] for t in tests),
               panels=[dict(index=p.index, fixed=[[round(float(x), 2), round(float(y), 2)] for x, y in p.fixed],
                            grid=[[[round(float(x), 2), round(float(y), 2)] for x, y in row] for row in p.grid],
                            fixed_rows=p.fixed_rows, links=[[list(l[0]), list(l[1]), l[2]] for l in p.links],
                            cut_links=[[list(c[0]), list(c[1]), c[2], c[3]] for c in p.cut_links]) for p in res.panels])
    json.dump(mtx, open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    L = [f'# 肩に掛かる布 {a.char} / {a.part}\n', f'判定: **{res.status}**  {len(res.panels)} 枚、固定の厚み {res.band:.1f} px、中心 x {res.center_x:.1f}\n',
         '| 一枚 | 肩の固定区間 x | 横幅に対する割合 | 左の自由端 | 右の自由端 | 内側の端 | 点 | 切ったつなぎ | 覆い方 |', '|---|---|---|---|---|---|---|---|---|']
    for p in res.info['panel_info']:
        L.append(f"| {res.info['panel_info'].index(p)} | {p['fixed_x']} | {p['fixed_share']} | {p['ends']['left']} | {p['ends']['right']} | {p['inner']} | {p['vertices']} | {p['cut_links']} | {p['cover_ratio']*100:.1f}% |")
    L.append(f"\n今の OpenekoCloth(プリセット「{CAPE_PRESET['name']}」、固定範囲 {CAPE_PRESET['pinned_range']}): 絵の上の点 {cur['near']}、動かない点 {cur['pinned']}"
             f"(うち肩の固定線より外 {cur['pinned_outside_shoulder']})、肩の固定線より上なのに動く点 {cur['moving_in_shoulder']}")
    L.append(f"\n今の Inspector だけでの案(根元の自動検出をオフ、動かない範囲 {rec}): 動かない点 {setting_only['pinned']}"
             f"(うち肩の固定線より外 {setting_only['pinned_outside_shoulder']})、肩の固定線より上なのに動く点 {setting_only['moving_in_shoulder']}。"
             "肩が斜めの布では、上からの割合だけでは肩に沿えないので、格子の固定行を渡す接続が要る")
    s_ = sim['summary']
    L.append(f"\n布の計算(Python、体を {s_['body_shift_px']} px 横へ動かして止める): 肩の固定点の体からのずれ最大 {s_['fixed_max_px']} px、"
             f"自由端の遅れ最大 {s_['end_lag_max_px']} px、止めて {s_['settle_steps']} 歩後の元の形からのずれ最大 {s_['rest_error_px']} px")
    L.append('\n## 気になる点\n'); L += [f'- {x}' for x in res.warnings] or ['- なし']
    L.append('\n## 試験\n'); L += [f"- {'合格' if t['ok'] else '不合格'}: {t['name']} ({t['detail']})" for t in tests]
    open(os.path.join(out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n'); print('\n'.join(L))


if __name__ == '__main__':
    main()
