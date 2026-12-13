"""ID 04: 旧方式(LDSwayBend)・今の OpenekoHair(直線の背骨)・曲線対応版(自動リギングのデータ)を、同じ頭の動きで比べる。

Unity は使わず、ld/autorig/unity_port.py(C# の式を Python に写したもの)で動かす。数値・画像は Python での再現で、Unity の結果ではない。

使い方(L2DM のルートで。先に autorig_export.py で JSON を作っておく):
  python ld/tools/autorig_compare.py --char Reimu --part hair_side_L --rig work/rig-tests/02-Reimu-side-L/autorig_hair_side_L.json --out work/rig-tests/04-Reimu-side-L

動き: 頭(rough_layout の pivots.head)のまわりに、1 秒止まる → 1 秒で +角度 → −角度 → 0 と往復 → 3 秒止まる。
そよ風・何もしないときの揺れは切る(違いが動きの追従だけで出るように)。30 fps と 60 fps の2通り。

測るもの(どれも部品のローカル座標、px):
  毛先の最大のずれ / 動きが止まってから毛先が落ち着く(最大の 5% 以内)までの時間 / 最後(5 秒)の残り
  数でない値の数 / 裏返った三角形の数 / 根元のずれ(固定域の点の最大の移動)/ 毛先の点が絵の中心線からどれだけ離れて描かれるか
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
from autorig.export import alpha_hash, validate  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig.unity_port import Hair, HairSettings, SwayBend, mpoint, trs  # noqa: E402

PPU = 100.0


# ---------------------------------------------------------------- 網の扱い
def tri_area(p, tris):
    a, b, c = p[tris[:, 0]], p[tris[:, 1]], p[tris[:, 2]]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def locate(rest, tris, p):
    """点 p を含む三角形と重心座標(元の形で)。"""
    best = None
    for t in tris:
        a, b, c = rest[t]
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        if abs(np.linalg.det(m)) < 1e-14:
            continue
        u, v = np.linalg.solve(m, np.asarray(p) - a)
        w = 1 - u - v
        score = min(u, v, w)
        if best is None or score > best[0]:
            best = (score, t, np.array([w, u, v]))
    return best[1], best[2]


def tri_has_pixels(rest_local, tris, alpha, w, h):
    """三角形の中(と縁)に絵があるか。画像ローカル px に直して調べる。"""
    out = np.zeros(len(tris), bool)
    for i, t in enumerate(tris):
        pts = np.array([[p[0] * PPU + w / 2, h / 2 - p[1] * PPU] for p in rest_local[t]])
        x0, y0 = np.floor(pts.min(0)).astype(int); x1, y1 = np.ceil(pts.max(0)).astype(int)
        x0, y0 = max(0, x0 - 1), max(0, y0 - 1); x1, y1 = min(w, x1 + 1), min(h, y1 + 1)
        out[i] = x1 > x0 and y1 > y0 and (alpha[y0:y1, x0:x1] > 2).any()
    return out


def render(rgba, rest, deformed, tris, out_w, out_h, origin, k):
    """網の三角形ごとに、元の絵を変形後の位置へ貼る(区分アフィン)。rest/deformed はローカル座標。
    出力画像の px = (ローカル - origin) * PPU * k(Y は下向き)。"""
    h, w = rgba.shape[:2]
    out = np.zeros((out_h, out_w, 4), np.float32)
    src = rgba.astype(np.float32)

    def to_out(p):
        return np.stack([(p[:, 0] - origin[0]) * PPU * k, (origin[1] - p[:, 1]) * PPU * k], 1)

    def to_img(p):
        return np.stack([p[:, 0] * PPU + w / 2, h / 2 - p[:, 1] * PPU], 1)
    D = to_out(deformed); R = to_img(rest)
    for t in tris:
        d = D[t]; r = R[t]
        x0, y0 = np.floor(d.min(0)).astype(int); x1, y1 = np.ceil(d.max(0)).astype(int)
        x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(out_w, x1 + 1), min(out_h, y1 + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        m = np.array([[d[1, 0] - d[0, 0], d[2, 0] - d[0, 0]], [d[1, 1] - d[0, 1], d[2, 1] - d[0, 1]]])
        det = np.linalg.det(m)
        if abs(det) < 1e-9:
            continue
        inv = np.linalg.inv(m)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        q = np.stack([xx + 0.5 - d[0, 0], yy + 0.5 - d[0, 1]], -1) @ inv.T
        u, v = q[..., 0], q[..., 1]
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not inside.any():
            continue
        sx = r[0, 0] + u * (r[1, 0] - r[0, 0]) + v * (r[2, 0] - r[0, 0])
        sy = r[0, 1] + u * (r[1, 1] - r[0, 1]) + v * (r[2, 1] - r[0, 1])
        ix = np.clip(np.floor(sx).astype(int), 0, w - 1); iy = np.clip(np.floor(sy).astype(int), 0, h - 1)
        col = src[iy, ix]
        sel = inside & (col[..., 3] > out[y0:y1, x0:x1, 3])
        out[y0:y1, x0:x1][sel] = col[sel]
    return out.clip(0, 255).astype(np.uint8)


# ---------------------------------------------------------------- 動き
def head_angle(t, deg):
    if t < 1.0 or t > 2.0:
        return 0.0
    return deg * math.sin((t - 1.0) * 2 * math.pi)


def run(method, pin, rgba, rig, fps, deg, total=5.0, frames_at=()):
    pl = pin.placement; h, w = pin.part_alpha.shape
    ox, oy = pl.object_world_position()
    hp = pin.layout['pivots']['head']; hx, hy = pl.canvas_to_world(*hp)

    def l2w(t):
        a = head_angle(t, deg)
        return trs((hx, hy), a) @ trs((ox - hx, oy - hy), 0.0)
    m0 = l2w(0.0)
    if method == 'bend':
        sim = SwayBend(pin.part_alpha, m0, twist=0.0, flare=0.15, idle_deg=0.0)
        rest, tris = sim.rest, sim.tris
        fixed_mask = rest[:, 1] >= sim.anchor[1] - 0.04 * (sim.max_y - sim.min_y)
    else:
        if method == 'curve':
            cl = np.asarray(rig['centerline'], float).reshape(-1, 2)
            cl_local = np.array([pl.img_to_local(u, v) for u, v in cl])
            sim = Hair(pin.part_alpha, HairSettings(1), m0, curve_local=cl_local, fixed_len_local=rig['fixedLength'] / PPU)
        else:
            sim = Hair(pin.part_alpha, HairSettings(1), m0)
        rest, tris = sim.sm.rest, sim.sm.tris
        fixed_mask = sim.sm.along <= sim.s.pinned_range * 0.999
    has_px = tri_has_pixels(rest, tris, pin.part_alpha, w, h)
    a0 = tri_area(rest, tris)
    tip_img = np.asarray(rig['tip'], float); tip_img[1] -= 2.0          # 毛先の少し内側
    tip_local = np.array(pl.img_to_local(*tip_img))
    tri_t, bc = locate(rest, tris, tip_local)
    n = int(round(total * fps)); dt = 1.0 / fps
    tipd = []; flips = 0; nan = 0; root_slip = 0.0; frames = {}; strain = 0.0
    for i in range(1, n + 1):
        t = i * dt
        d = sim.update(dt, l2w(t))
        if not np.isfinite(d).all():
            nan += int((~np.isfinite(d)).sum()); continue
        ar = tri_area(d, tris)
        flips = max(flips, int(((np.sign(ar) != np.sign(a0)) & has_px & (np.abs(a0) > 1e-12)).sum()))
        ok = has_px & (np.abs(a0) > 1e-12)
        if ok.any():
            strain = max(strain, float(np.max(np.abs(ar[ok] / a0[ok] - 1.0))))
        root_slip = max(root_slip, float(np.max(np.hypot(*(d[fixed_mask] - rest[fixed_mask]).T))) * PPU if fixed_mask.any() else 0.0)
        tp = bc @ d[tri_t]
        tipd.append((t, float(np.hypot(*(tp - tip_local))) * PPU))
        for ft in frames_at:
            if abs(t - ft) < dt / 2:
                frames[ft] = d.copy()
    td = np.array(tipd)
    mx = float(td[:, 1].max()) if len(td) else float('nan')
    after = td[td[:, 0] >= 2.0]
    settle = None
    if len(after):
        bad = np.flatnonzero(after[:, 1] > 0.05 * mx)
        settle = 0.0 if len(bad) == 0 else float(after[bad[-1], 0] - 2.0 + dt)
        if len(bad) and bad[-1] == len(after) - 1:
            settle = None     # 5 秒までに落ち着かない
    peak_t = float(td[int(np.argmax(td[:, 1])), 0]) if len(td) else None
    res = dict(tip_max_px=round(mx, 2), tip_peak_time_s=peak_t, settle_after_stop_s=None if settle is None else round(settle, 3),
               residual_px=round(float(td[-1, 1]), 4), nan=nan, flipped_triangles_max=flips, root_slip_px=round(root_slip, 3), area_change_max_pct=round(strain * 100, 2),
               triangles=int(has_px.sum()), vertices=int(len(rest)))
    return res, td, sim, rest, tris, frames


def spine_offset(sim, pin, rig):
    """背骨(節)が絵の中心線からどれだけ離れているか(元の形、px)。"""
    if not isinstance(sim, Hair):
        return None
    pl = pin.placement
    cl = np.asarray(rig['centerline'], float).reshape(-1, 2)
    js = np.array([pl.local_to_img(*p) for p in sim.restJ])
    d = [float(np.min(np.hypot(cl[:, 0] - x, cl[:, 1] - y))) for x, y in js]
    return dict(max_px=round(max(d), 2), mean_px=round(float(np.mean(d)), 2))


def synthetic_input():
    """S 字に曲がった束(80×220 px)。頭の支点は束の上 90 px。"""
    from types import SimpleNamespace
    from autorig.coords import Placement
    from autorig.export import strand_to_dict
    from autorig.parts import side_hair
    w, h = 80, 220
    yy, xx = np.mgrid[0:h, 0:w]
    cx = w / 2 + 18 * np.sin((yy + 0.5) / h * 2 * math.pi)
    half = 7 * (1 - 0.6 * (yy / h))
    alpha = (((np.abs(xx + 0.5 - cx) <= half) & (yy >= 4)) * 255).astype(np.uint8)
    rgba = np.zeros((h, w, 4), np.uint8)
    stripe = ((yy // 12) % 2).astype(np.uint8)
    rgba[..., 0] = 120 + 90 * stripe; rgba[..., 1] = 70 + 40 * stripe; rgba[..., 2] = 150; rgba[..., 3] = alpha
    pl = Placement('S', 300, 300, w, h, 864, 1152)
    pin = SimpleNamespace(placement=pl, part_alpha=alpha, layout={'pivots': {'head': [340, 210]}})
    res = side_hair.analyze(alpha)
    return pin, rgba, strand_to_dict('S', 'side_hair', res, '', alpha)


def main():
    ap = argparse.ArgumentParser(description='3つの方式を Python の再現で比べる(ID 04)')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True)
    ap.add_argument('--rig', required=True, help='autorig_<部品名>.json'); ap.add_argument('--out', required=True)
    ap.add_argument('--deg', type=float, default=10.0); ap.add_argument('--root', default=None)
    ap.add_argument('--synthetic', action='store_true', help='本物の絵の代わりに、合成した S 字の束で比べる(--char/--part/--rig は無視)')
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    if a.synthetic:
        pin, rgba, rig = synthetic_input()
        a.char, a.part = '合成', 'S字の束'
    else:
        pin = load_part(a.char, a.part, root, need_layer=False)
        rig = json.load(open(a.rig, encoding='utf-8'))
        rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    h, w = pin.part_alpha.shape
    err = validate(rig, w, h, alpha_hash(pin.part_alpha))
    if err:
        sys.exit(f'データが使えません: {err}')
    methods = [('bend', '旧方式 LDSwayBend'), ('straight', '今の OpenekoHair(直線の背骨)'), ('curve', '曲線対応版(自動リギング)')]
    shots = [1.25, 1.75, 2.2]
    result = dict(char=a.char, part=a.part, deg=a.deg, note='Python での再現(unity_port.py)。Unity では未確認。', runs={})
    curves = {}; panels = []
    for fps in (30, 60):
        for key, label in methods:
            r, td, sim, rest, tris, frames = run(key, pin, rgba, rig, fps, a.deg, frames_at=shots if fps == 60 else ())
            r['spine_from_centerline'] = spine_offset(sim, pin, rig)
            result['runs'][f'{key}@{fps}'] = r
            curves[(key, fps)] = td
            if fps == 60:
                panels.append((label, rest, tris, frames))
    # 30 と 60 fps の差(フレームの速さで動きが変わらないか)
    for key, _ in methods:
        r30, r60 = result['runs'][f'{key}@30'], result['runs'][f'{key}@60']
        result['runs'][f'{key}@60']['tip_max_diff_vs_30fps_px'] = round(abs(r30['tip_max_px'] - r60['tip_max_px']), 3)
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

    # ---- 図: 各方式 × 時刻(元の形の輪郭を白で重ねる)
    k = 2; pad = 0.35
    origin = (-w / 2 / PPU - pad, h / 2 / PPU + 0.1)
    ow, oh = int((w / PPU + 2 * pad) * PPU * k), int((h / PPU + 0.4) * PPU * k)
    rest_img = None
    cols = []
    for label, rest, tris, frames in panels:
        ims = []
        base = render(rgba, rest, rest, tris, ow, oh, origin, k)
        edge = preview.mask_edge(base[..., 3] > 25)
        for ft in shots:
            im = render(rgba, rest, frames[ft], tris, ow, oh, origin, k)
            bg = preview.checker(ow, oh, 8).astype(np.float32); al = im[..., 3:4] / 255.0
            rgb = (im[..., :3] * al + bg * (1 - al)).astype(np.uint8); rgb[edge] = (255, 255, 255)
            ims.append(Image.fromarray(rgb))
        cols.append(preview.side_by_side(ims, titles=[f't={ft}s' for ft in shots]))
        rest_img = base
    sheet_h = sum(c.height + 26 for c in cols); sheet = Image.new('RGB', (max(c.width for c in cols), sheet_h), (0, 0, 0))
    d = ImageDraw.Draw(sheet); y = 0; f = preview.font(16)
    for (label, *_), c in zip(panels, cols):
        d.text((6, y + 4), label, fill=(255, 230, 120), font=f); y += 26; sheet.paste(c, (0, y)); y += c.height
    sheet.save(os.path.join(out, 'frames.png'))

    # ---- 図: 毛先のずれの時間変化
    W, H = 900, 360; g = Image.new('RGB', (W, H), (20, 20, 24)); d = ImageDraw.Draw(g)
    ymax = max(float(td[:, 1].max()) for td in curves.values()) * 1.1
    X = lambda t: 50 + (W - 70) * t / 5.0; Y = lambda v: H - 30 - (H - 60) * v / ymax
    d.line([(50, H - 30), (W - 20, H - 30)], fill=(120, 120, 120)); d.line([(50, 20), (50, H - 30)], fill=(120, 120, 120))
    for t0 in range(6):
        d.text((X(t0) - 4, H - 24), f'{t0}s', fill=(180, 180, 180), font=preview.font(12))
    d.rectangle([X(1), 20, X(2), H - 30], outline=(80, 80, 110))
    d.text((X(1) + 4, 22), f'頭が ±{a.deg:g}° 往復', fill=(160, 160, 220), font=preview.font(12))
    colors = {'bend': (255, 140, 0), 'straight': (255, 90, 200), 'curve': (80, 230, 255)}
    for (key, fps), td in curves.items():
        pts = [(X(t), Y(v)) for t, v in td]
        d.line(pts, fill=colors[key] if fps == 60 else tuple(c // 2 for c in colors[key]), width=2 if fps == 60 else 1)
    preview.legend(g, [(colors[k_], f'{lab}(濃い線 60fps / 薄い線 30fps)') for k_, lab in methods], x=W - 470, y=24, size=12)
    d.text((54, 4), '毛先のずれ(部品のローカル px)', fill=(230, 230, 230), font=preview.font(13))
    g.save(os.path.join(out, 'tip_curve.png'))

    L = [f'# ID 04 3つの方式の比較(Python での再現・Unity では未確認): {a.char} / {a.part}\n',
         f'頭のまわりに ±{a.deg:g}° を1秒で往復(1〜2秒)、前後は静止。そよ風・アイドルの揺れは切っている。\n',
         '| 方式 | fps | 毛先の最大のずれ px | 止まってから落ち着くまで s | 5秒時点の残り px | 根元のずれ px | 面積の変化 最大% | 裏返った三角形 | 数でない値 | 背骨と中心線の距離 最大/平均 px |', '|---|---|---|---|---|---|---|---|---|---|']
    for key, label in methods:
        for fps in (30, 60):
            r = result['runs'][f'{key}@{fps}']; so = r['spine_from_centerline']
            L.append(f"| {label} | {fps} | {r['tip_max_px']} | {r['settle_after_stop_s'] if r['settle_after_stop_s'] is not None else '5秒で落ち着かない'} | {r['residual_px']} | {r['root_slip_px']} | {r['area_change_max_pct']} | {r['flipped_triangles_max']} | {r['nan']} | {'-' if so is None else str(so['max_px']) + ' / ' + str(so['mean_px'])} |")
    L.append('\n図: frames.png(60fps、t=1.25s 右へ傾いた頂点 / 1.75s 左 / 2.2s 止まった直後。白い線は元の形の輪郭)、tip_curve.png(毛先のずれの時間変化)')
    L.append('\n旧方式の設定は LDSwayBend の既定値(ただし「回す割合」は髪向けの 0、アイドルの揺れは 0)。網の根元(固定域)は、旧方式は上端から長さの 4% を見ている。')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
