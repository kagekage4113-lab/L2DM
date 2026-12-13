"""ID 06: ネクタイの形(結び目・くびれ・中心線・幅・裾・下の端)を読み、確認図と数値を出す。

使い方(L2DM のルートで):
  python ld/tools/autorig_tie.py --char Reimu --part sway_tie --out work/rig-tests/06-Reimu-tie

出力(--out。chars/ の中には書かない):
  shape.png    解析結果(結び目の固定域・くびれ・中心線・節・裾・下の端)
  pinning.png  今の OpenekoCloth(ネクタイのプリセット)が動かさない点と、結び目から決めた固定域の比較
  tests.png    頑丈さの試験の図
  metrics.json / report.md
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import preview  # noqa: E402
from autorig.mask import PartError  # noqa: E402
from autorig.parts import tie  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig.unity_port import SpriteMesh, TOP, smoothstep, clamp01  # noqa: E402

# OpenekoCloth のプリセット 2(ネクタイ)の値(ld/unity/Sway/Runtime/OpenekoCloth.cs と同じ)
TIE_PRESET = dict(pinned_range=0.18, pinned_fade=0.1, grid_cols=3, grid_rows=12, alpha_threshold=0.1)


def mobility(t, p, fade):
    if t <= p:
        return 0.0
    return smoothstep(0.0, 1.0, clamp01((t - p) / max(0.0001, fade)))


def draw_tie(rgba, r, k=4):
    img = preview.rgba_on_checker(rgba, k, dim=0.55)
    a = np.asarray(img).copy()
    mask = rgba[..., 3].astype(np.float32) / 255.0 > r.threshold
    e = np.repeat(np.repeat(preview.mask_edge(mask), k, 0), k, 1)
    a[e] = (235, 235, 235)
    # 結び目(固定域)を黄色に薄く塗る
    y0, y1 = r.knot_rows
    km = np.zeros_like(mask); km[y0:y1] = mask[y0:y1]
    kb = np.repeat(np.repeat(km, k, 0), k, 1)
    a[kb] = (a[kb] * 0.5 + np.array([255, 220, 0]) * 0.5).astype(np.uint8)
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    P = lambda p: (p[0] * k, p[1] * k)
    d.line([(0, r.neck_y * k), (r.width * k, r.neck_y * k)], fill=(255, 220, 0), width=1)
    for edge, col in ((r.left_edge, (255, 140, 0)), (r.right_edge, (255, 140, 0))):
        d.line([P(p) for p in edge], fill=col, width=2)
    d.line([P(p) for p in r.hem], fill=(0, 255, 255), width=2)
    d.line([P(p) for p in r.centerline], fill=(60, 230, 90) if not r.tails else (90, 90, 90), width=3 if not r.tails else 1)
    for t in r.tails:   # 尾が分かれているときは、尾ごとの中心線を太く描く
        d.line([P(p) for p in t['centerline']], fill=(60, 230, 90), width=3)
    f = preview.font(max(10, 3 * k))
    for j, p in enumerate(r.nodes):
        x, y = P(p); rr = 2 + k
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(70, 140, 255), outline=(255, 255, 255))
        d.text((x + rr + 2, y - rr - 2), str(j), fill=(255, 255, 255), font=f)
    for p, col in ((r.root, (255, 0, 255)), (r.tip, (0, 255, 255))):
        x, y = P(p); preview.cross(d, x, y, 3 * k, col, 3)
    rows = [((235, 235, 235), '輪郭'), ((255, 220, 0), '結び目 = 固定域(黄色)とくびれの線'),
            ((60, 230, 90), '中心線' if not r.tails else f'尾ごとの中心線({len(r.tails)} 本、灰色の細い線は全体の中心線)'),
            ((70, 140, 255), '節(等弧長)'), ((255, 140, 0), '布の左右の輪郭'), ((0, 255, 255), '裾の線と下の端'), ((255, 0, 255), '根元(結び目の端)')]
    return preview.legend(img, rows, size=13)[0]


def cloth_pinning(alpha, r, auto=True):
    """今の OpenekoCloth(ネクタイのプリセット・根元は自動)で、網の点ごとの「根元からの位置」と動かない点を求め、
    結び目から決めた固定域(くびれより上だけ動かさない)と比べる。"""
    p = TIE_PRESET
    sm = SpriteMesh(alpha, p['grid_cols'], p['grid_rows'], TOP, auto, p['alpha_threshold'])
    H, W = alpha.shape
    mask = alpha.astype(np.float32) / 255.0 > p['alpha_threshold']
    out = []
    for v, (lx, ly) in enumerate(sm.rest):
        u, y = lx * 100 + W / 2, H / 2 - ly * 100
        xi, yi = min(W - 1, max(0, int(u))), min(H - 1, max(0, int(y)))
        # 点のまわり(半マス)に絵があるか
        rx, ry = W / p['grid_cols'] / 2, H / p['grid_rows'] / 2
        near = mask[max(0, int(y - ry)):min(H, int(y + ry) + 1), max(0, int(u - rx)):min(W, int(u + rx) + 1)].any()
        mob = mobility(sm.along[v], p['pinned_range'], p['pinned_fade'])
        knot = r.knot_rows[0] <= y <= r.knot_rows[1] if r.root_side == 'top' else r.knot_rows[0] <= y <= r.knot_rows[1]
        below_neck = y > r.neck_y + 0.5 * (H / p['grid_rows']) if r.root_side == 'top' else y < r.neck_y - 0.5 * (H / p['grid_rows'])
        # 案: 中心線の弧長で位置を測る(列ごとに根元を探さない)。くびれまでの長さの割合を固定範囲にする
        ys = r.centerline[:, 1]; order = np.argsort(ys)
        a_c = float(np.interp(y, ys[order], r.s[order])) / r.length
        mob_c = mobility(a_c, r.fixed_length / r.length, p['pinned_fade'])
        out.append(dict(v=v, img=[round(u, 2), round(y, 2)], along=round(float(sm.along[v]), 4), mobility=round(mob, 4),
                        along_centerline=round(a_c, 4), mobility_centerline=round(mob_c, 4),
                        near_pixels=bool(near), in_knot=bool(knot), below_neck=bool(below_neck)))
    wrong_pinned = [o for o in out if o['near_pixels'] and o['below_neck'] and o['mobility'] <= 0.0]
    knot_moving = [o for o in out if o['near_pixels'] and o['in_knot'] and o['mobility'] > 0.0]
    return sm, out, wrong_pinned, knot_moving


def count_pins(rows, key):
    near = [o for o in rows if o['near_pixels']]
    return dict(pinned=sum(1 for o in near if o[key] <= 0), pinned_below_neck=sum(1 for o in near if o['below_neck'] and o[key] <= 0),
                moving_inside_knot=sum(1 for o in near if o['in_knot'] and o[key] > 0))


def draw_pinning(rgba, r, sm, rows, k=4, key='mobility'):
    img = preview.rgba_on_checker(rgba, k, dim=0.45); d = ImageDraw.Draw(img)
    H, W = rgba.shape[:2]
    y0, y1 = r.knot_rows
    d.rectangle([0, y0 * k, W * k - 1, y1 * k], outline=(255, 220, 0), width=2)
    for o in rows:
        x, y = o['img'][0] * k, o['img'][1] * k
        if not o['near_pixels']:
            d.ellipse((x - 2, y - 2, x + 2, y + 2), outline=(90, 90, 90)); continue
        if o[key] <= 0:
            col = (255, 40, 40) if o['below_neck'] else (255, 255, 255)
            d.rectangle((x - 6, y - 6, x + 6, y + 6), fill=col, outline=(0, 0, 0))
        else:
            t = o[key]; d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(int(70 - 10 * t), int(140 + 90 * t), int(255 - 165 * t)), outline=(0, 0, 0))
    rows_l = [((255, 255, 255), '今の設定で動かない点(結び目の中 = 正しい)'), ((255, 40, 40), '今の設定で動かない点(くびれより下 = 意図しない固定)'),
              ((70, 140, 255), '動く点(青=硬い → 緑=柔らかい)'), ((255, 220, 0), '結び目から決めた固定域')]
    return preview.legend(img, rows_l, size=12)[0]


# ---------------------------------------------------------------- 試験
def synth_tie(W=70, H=120, knot=(4, 30), neck=24, neck_w=14, knot_w=22, hem_w=60):
    """結び目(上の四角)+ くびれ + 下へ広がる台形 + とがった裾。くびれの正解は neck 行。"""
    a = np.zeros((H, W), np.uint8)
    for y in range(knot[0], H - 4):
        if y < neck - 6:
            w = knot_w
        elif y <= neck:
            w = knot_w + (neck_w - knot_w) * (y - (neck - 6)) / 6.0
        else:
            w = neck_w + (hem_w - neck_w) * min(1.0, (y - neck) / (H * 0.6))
        x0 = int(round(W / 2 - w / 2)); x1 = int(round(W / 2 + w / 2)); a[y, x0:x1] = 255
    for y in range(H - 12, H - 4):      # 裾の尖り
        cut = int((y - (H - 12)) * 3.2); a[y, :W // 2 - 30 + cut] = 0; a[y, W // 2 + 30 - cut:] = 0
    return a, neck


def run_tests(alpha, base, anchor):
    tests = []; figs = []

    def add(name, ok, detail):
        tests.append(dict(name=name, ok=bool(ok), detail=detail))
    try:
        tie.analyze(np.zeros((40, 30), np.uint8)); add('空の画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('空の画像はエラーにする', True, str(e))
    rng = np.random.default_rng(5); noise = np.zeros((100, 60), np.uint8)
    for _ in range(20):
        y, x = rng.integers(0, 98), rng.integers(0, 58); noise[y:y + 2, x:x + 2] = 255
    try:
        tie.analyze(noise); add('ノイズだけの画像はエラーにする', False, 'エラーにならなかった')
    except PartError as e:
        add('ノイズだけの画像はエラーにする', True, str(e))
    # 合成ネクタイ: くびれの正解との差
    sa, neck_true = synth_tie()
    rs = tie.analyze(sa, anchor_img=(35, 2))
    err = abs(rs.neck_y - (neck_true + 0.5))
    add('合成のネクタイ: くびれを正しく見つける', err <= 3 and rs.info['waist_found'], f'正解 y={neck_true + 0.5}、見つけた y={rs.neck_y:.1f}(差 {err:.1f} px、許容 3 px)')
    add('合成のネクタイ: 下の端の尖りを根元にしない', rs.root_side == 'top' and rs.root[1] < 10 and rs.tip[1] > 100, f'根元 y={rs.root[1]:.1f}、下の端 y={rs.tip[1]:.1f}')
    figs.append(('合成のネクタイ', sa, rs))
    # 上下反転 + anchor も下: 根元を下と判断し、同じ形になる
    H = alpha.shape[0]
    af = alpha[::-1].copy(); anc_f = None if anchor is None else (anchor[0], H - anchor[1])
    rf = tie.analyze(af, anchor_img=anc_f)
    d_neck = abs((H - rf.neck_y) - base.neck_y)
    cl_back = rf.centerline.copy(); cl_back[:, 1] = H - cl_back[:, 1]
    n = min(len(cl_back), len(base.centerline)); dcl = float(np.max(np.hypot(*(cl_back[:n] - base.centerline[:n]).T)))
    add('上下反転(結び目が下): 根元を下と判断し、同じ形になる', rf.root_side == 'bottom' and d_neck < 1e-6 and dcl < 1e-6,
        f'根元の向き {rf.root_side}、くびれの差 {d_neck:.2e} px、中心線の差 {dcl:.2e} px')
    figs.append(('上下反転', af, rf))
    # 左右反転
    W = alpha.shape[1]
    am = alpha[:, ::-1].copy(); anc_m = None if anchor is None else (W - anchor[0], anchor[1])
    rm = tie.analyze(am, anchor_img=anc_m)
    clm = rm.centerline.copy(); clm[:, 0] = W - clm[:, 0]
    n = min(len(clm), len(base.centerline)); dm = float(np.max(np.hypot(*(clm[:n] - base.centerline[:n]).T)))
    add('左右反転: 反転した中心線になる', dm < 0.5 and abs(rm.neck_y - base.neck_y) < 1e-6, f'中心線の最大のずれ {dm:.3f} px')
    # 離れたノイズ
    pad = np.zeros((alpha.shape[0], W + 30), np.uint8); pad[:, :W] = alpha
    for _ in range(10):
        y, x = rng.integers(0, alpha.shape[0] - 3), rng.integers(W + 6, W + 27); pad[y:y + 2, x:x + 2] = 255
    rn = tie.analyze(pad, anchor_img=anchor)
    n = min(len(rn.centerline), len(base.centerline)); dn = float(np.max(np.hypot(*(rn.centerline[:n] - base.centerline[:n]).T)))
    add('離れたノイズを足しても形が同じ', dn < 1e-6 and rn.neck_y == base.neck_y, f'中心線の最大のずれ {dn:.2e} px')
    # 乱数も髪用の分岐処理も使わない: 2 回解析して完全に一致し、コードに乱数・分岐の呼び出しが無い
    r2 = tie.analyze(alpha, anchor_img=anchor)
    same = np.array_equal(r2.centerline, base.centerline) and np.array_equal(r2.nodes, base.nodes)
    src = open(tie.__file__, encoding='utf-8').read()
    banned = [w for w in ('random', 'side_hair', 'branch', 'phase') if w in src]
    add('乱数・髪用の分岐・束の位相差を使わない', same and not banned, f"2 回の結果が一致: {same}、コード中の該当語: {banned or 'なし'}")
    # くびれの無い形(長方形)は review にする
    rect = np.zeros((100, 40), np.uint8); rect[5:95, 10:30] = 255
    rr = tie.analyze(rect)
    add('くびれの無い形は「人が見て確かめる」にする', rr.status == 'review' and not rr.info['waist_found'], f'判定 {rr.status}')
    figs.append(('くびれの無い長方形', rect, rr))
    # 結び目の下で 2 本の尾に分かれる形(リボン): 尾ごとの中心線が絵の中を通る。1 本の形では尾を作らない
    rib = np.zeros((130, 90), np.uint8)
    rib[4:22, 30:60] = 255                                   # 結び目
    rib[22:30, 38:52] = 255                                  # くびれ
    rib[30:40, 25:65] = 255                                  # 尾の分かれ目の上
    for y in range(40, 124):                                 # 左右の尾(下へ少し開く)
        o = int((y - 40) * 0.15)
        rib[y, 24 - o:38 - o] = 255; rib[y, 52 + o:66 + o] = 255
    rt = tie.analyze(rib)
    rtm = tie.analyze(rib[:, ::-1].copy())
    ok_t = len(rt.tails) == 2 and all(t['inside_ratio'] == 1.0 for t in rt.tails) and rt.status == 'ready'
    mir = len(rtm.tails) == 2 and all(abs(a['length'] - b['length']) < 1.0 for a, b in zip(rt.tails, rtm.tails[::-1]))
    add('尾が 2 本のリボン: 尾ごとに中心線を引き、どちらも絵の中を通る',
        ok_t, f"尾 {len(rt.tails)} 本、絵の中の割合 {[t['inside_ratio'] for t in rt.tails]}、判定 {rt.status}")
    add('尾が 2 本のリボン: 左右反転すると、尾の左右が入れ替わり、長さの差が 1 px 未満', mir, f"長さ {[round(t['length'], 2) for t in rt.tails]}")
    add('尾が 1 本の合成ネクタイ: 尾に分けない', rs.tails == [], f"尾 {len(rs.tails)} 本")
    figs.append(('尾が 2 本のリボン(合成)', rib, rt))
    return tests, figs


def to_rgba(alpha):
    o = np.zeros(alpha.shape + (4,), np.uint8); o[..., :3] = (230, 180, 100); o[..., 3] = alpha
    return o


def main():
    ap = argparse.ArgumentParser(description='ネクタイの形を読む(ID 06)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1); ap.add_argument('--nodes', type=int, default=8)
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
    res = tie.analyze(pin.part_alpha, a.threshold, anchor_img=anchor, n_nodes=a.nodes)
    draw_tie(rgba, res).save(os.path.join(out, 'shape.png'))
    sm, rows, wrong, knot_moving = cloth_pinning(pin.part_alpha, res)
    preview.side_by_side([draw_pinning(rgba, res, sm, rows), draw_pinning(rgba, res, sm, rows, key='mobility_centerline')],
                         titles=[f"今: 列ごとに根元を探す(固定範囲 {TIE_PRESET['pinned_range']})",
                                 f"案: 中心線の弧長で測る(固定範囲 {res.fixed_length / res.length:.2f})"]).save(os.path.join(out, 'pinning.png'))
    # 今の Inspector だけでできる設定: 「根元の線を絵から自動で見つける」をオフにし、「動かない範囲」= くびれの高さ / 絵の高さ
    rec = round((res.neck_y if res.root_side == 'top' else pin.part_alpha.shape[0] - res.neck_y) / pin.part_alpha.shape[0], 2)
    save = TIE_PRESET['pinned_range']; TIE_PRESET['pinned_range'] = rec
    _, rws_off, _, _ = cloth_pinning(pin.part_alpha, res, auto=False)
    TIE_PRESET['pinned_range'] = save
    setting_only = dict(auto_detect_root=False, pinned_range=rec, **count_pins(rws_off, 'mobility'))
    sweep = {}
    for pr in (0.18, round(res.fixed_length / res.length, 2), 0.35):
        TIE_PRESET_SAVE = TIE_PRESET['pinned_range']; TIE_PRESET['pinned_range'] = pr
        _, rws, _, _ = cloth_pinning(pin.part_alpha, res); sweep[str(pr)] = count_pins(rws, 'mobility')
        TIE_PRESET['pinned_range'] = TIE_PRESET_SAVE
    tests, figs = run_tests(pin.part_alpha, res, anchor)
    preview.side_by_side([draw_tie(to_rgba(al), r, 3) for _, al, r in figs], titles=[t for t, _, _ in figs]).save(os.path.join(out, 'tests.png'))

    near = [o for o in rows if o['near_pixels']]
    m = dict(char=a.char, part=a.part, status=res.status, warnings=res.warnings, root_side=res.root_side,
             anchor_img=None if anchor is None else [round(v, 3) for v in anchor],
             knot_rows=list(res.knot_rows), neck_y=res.neck_y, neck_width=round(res.neck_width, 2),
             length_px=round(res.length, 2), fixed_length_px=round(res.fixed_length, 2), fixed_ratio=res.info['fixed_ratio'],
             root=[round(v, 3) for v in res.root], tip=[round(v, 3) for v in res.tip],
             nodes=[[round(float(x), 2), round(float(y), 2)] for x, y in res.nodes], info=res.info,
             current_cloth=dict(preset=TIE_PRESET, vertices_near_pixels=len(near), pinned_near_pixels=sum(1 for o in near if o['mobility'] <= 0),
                                pinned_below_neck=len(wrong), moving_inside_knot=len(knot_moving),
                                pinned_below_neck_list=[o['img'] for o in wrong], pinned_range_sweep=sweep),
             setting_only=setting_only,
             proposal_centerline=dict(pinned_range=round(res.fixed_length / res.length, 4), **count_pins(rows, 'mobility_centerline')),
             tests=tests, all_tests_ok=all(t['ok'] for t in tests))
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=float)
    L = [f'# ID 06 ネクタイの形を読む: {a.char} / {a.part}\n',
         f'- 判定: **{res.status}**(ready = そのまま使える / review = 人が見て確かめる)',
         f"- 根元(結び目)の向き: {'上' if res.root_side == 'top' else '下'}(ld_rig の anchor {'あり' if anchor else 'なし'})",
         f'- 結び目: y={res.knot_rows[0]}〜{res.knot_rows[1]}、くびれ y={res.neck_y:.1f}(幅 {res.neck_width:.1f} px、下の最大幅 {res.info["below_max_width"]} px)',
         f'- 中心線の長さ {res.length:.1f} px、固定域 {res.fixed_length:.1f} px(長さの {res.info["fixed_ratio"]*100:.1f}%)、中心線が絵の中 {res.info["inside_ratio"]*100:.1f}%(固定域より先は {res.info["inside_ratio_free"]*100:.1f}%。固定域の中で外に出た点 {res.info["outside_in_knot"]} 点は上の縁の切れ込み)',
         f'- 下の端: ({res.tip[0]:.1f}, {res.tip[1]:.1f})',
         f"- 今の OpenekoCloth(ネクタイのプリセット: 固定範囲 {TIE_PRESET['pinned_range']}、網 {TIE_PRESET['grid_cols']}×{TIE_PRESET['grid_rows']})と比べると: "
         f"絵のある点 {len(near)} 個のうち動かない点 {m['current_cloth']['pinned_near_pixels']} 個、そのうち**くびれより下なのに動かない点 {len(wrong)} 個**、結び目の中なのに動く点 {len(knot_moving)} 個"]
    pc = m['proposal_centerline']
    L.append(f"- 固定範囲を変えても今のやり方では直らない: " + '、'.join(f"{k} → くびれより下の固定 {v['pinned_below_neck']} 個" for k, v in sweep.items())
             + '(外側の列は絵の上端が低いので、そこを根元とみなしてしまう)')
    L.append(f"- 案(中心線の弧長で測り、固定範囲 {pc['pinned_range']:.2f})では: 動かない点 {pc['pinned']} 個、くびれより下の固定 {pc['pinned_below_neck']} 個、結び目の中で動く点 {pc['moving_inside_knot']} 個")
    so = setting_only
    L.append(f"- **今の Inspector の設定だけで直す案**: 「根元の線を絵から自動で見つける」をオフ、「動かない範囲」を {so['pinned_range']:.2f} にすると、"
             f"動かない点 {so['pinned']} 個、くびれより下の固定 {so['pinned_below_neck']} 個、結び目の中で動く点 {so['moving_inside_knot']} 個(Python で網を再現して数えた値。Unity では未確認)")
    for wn in res.warnings:
        L.append(f'- 注意: {wn}')
    L.append('\n## 頑丈さの試験\n')
    for t in tests:
        L.append(f"- {'合格' if t['ok'] else '不合格'}: {t['name']}({t['detail']})")
    L.append('\n図: shape.png(形)、pinning.png(今の設定で動かない点)、tests.png(合成・反転・くびれの無い形)')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
