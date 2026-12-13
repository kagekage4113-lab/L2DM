"""つまめる網目の布(Unity の LDMeshCloth.cs と同じ計算)を、スカートやケープで確かめる。

使い方(L2DM のルートで):
  python ld/tools/autorig_meshcloth.py --char Reimu --part sway_skirt --out work/rig-tests/18-Reimu-skirt
  python ld/tools/autorig_meshcloth.py --char Reimu --part sway_skirt --out ... --to-layout
     (--to-layout: chars/<キャラ>/out/unity/Layout/autocloth_<部品名>.json も書く。ld.py の install で Unity へ渡る)

部品の種類は spec.json の説明と形だけで決める(dispatch.py)。キャラ名や部品名では処理を変えない。
  広がる布(スカートなど): 腰の固定線 = skirt.py の固定行
  肩で留まる布(ケープなど): 肩の固定線 = shoulder.py の一枚ごとの固定線
  垂れる細いもの(ネクタイなど): 対象外(今の LDSwayBend / OpenekoHair のまま)

出力(--out。chars/ の中には書かない):
  meshcloth.png 左から「止まっているとき」「裾の真ん中をつまんで持ち上げた所(絵)」「同じ所(網。黄色 = 固定)」「体を横に動かした時」
  release.png   つまんだ指を離した後の、つまんだ点の高さ(元の形からの差)の時間の流れ
  metrics.json / report.md / autocloth_<部品名>.json
Unity では確かめていない(Python で同じ計算をしただけ)。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import meshcloth as C3  # noqa: E402
from autorig import dispatch as D  # noqa: E402
from autorig import export, preview  # noqa: E402
from autorig.mask import PartError  # noqa: E402
from autorig.parts import shoulder as SH  # noqa: E402
from autorig.parts import skirt  # noqa: E402
from autorig.source import load_part, project_root, sha256 as file_sha256  # noqa: E402
from autorig.unity_port import SpriteMesh, TOP  # noqa: E402

FPS = 60
GRID = dict(cols=16, rows=14)          # LDMeshCloth.cs の初期値と同じ
LIFT_SHARE = 0.25                      # 持ち上げる高さ(布の長さに対する割合)
SWAY_SHARE = 0.15                      # 体を横に動かす量(絵の幅に対する割合)


# ---------------------------------------------------------------- 入力
def spec_entry(root, char, part):
    p = os.path.join(root, 'chars', char, 'spec.json')
    name = part[5:] if part.startswith('sway_') else part
    if os.path.exists(p):
        for e in (json.load(open(p, encoding='utf-8')).get('sway') or []):
            if str(e.get('part', '')).strip().lower() == name.lower():
                return e
    return {'part': name}


def analyze(alpha, kind, anchor, threshold=0.1):
    """種類ごとに固定線と中心 x を返す。(fixed_lines, center_x, status, warnings)"""
    H, W = alpha.shape
    if kind == D.FLARED:
        r = skirt.analyze(alpha, threshold, anchor_img=anchor)
        ys, xs = np.nonzero(alpha >= threshold * 255)
        cx = anchor[0] if anchor is not None else (xs.min() + xs.max() + 1) / 2
        return [r.grid[r.fixed_rows - 1]], float(cx), r.status, list(r.warnings)
    if kind == D.SHOULDER:
        r = SH.analyze(alpha, threshold, anchor_img=anchor)
        return [p.fixed for p in r.panels], float(r.center_x), r.status, list(r.warnings)
    raise PartError(f'種類 {kind} はつまめる布の対象外です(垂れる細いものは今の揺れ方のまま)')


def build(alpha, center_x, fixed, settings=None, threshold=0.1, wind=False):
    """wind=False: 風を止めて作る(つまむ・体を動かす試験は風なしで比べる)。"""
    if settings is None:
        settings = C3.Settings()
        if not wind:
            settings.wind = 0.0
    sm = SpriteMesh(alpha, GRID['cols'], GRID['rows'], TOP, True, threshold)
    return C3.MeshCloth(sm, center_x, fixed, settings)


# ---------------------------------------------------------------- 動かし方
def px(cl, v):
    return v * cl.sm.ppu


def grab_point(cl):
    """裾(いちばん下の自由な行)の、その行の絵の真ん中の点。キャラによらず形だけで決める。"""
    C = cl.sm.cols
    free = np.flatnonzero(cl.active & (cl.inv > 0.99))
    if free.size == 0:
        return -1, []
    lo = free[np.argmin(cl.rest[free, 1])]
    j = lo // (C + 1)
    row = [v for v in free if v // (C + 1) == j]
    # 続いている区間(一枚ごと)に分け、いちばん長い区間の真ん中
    row.sort(key=lambda v: v % (C + 1))
    segs, cur = [], [row[0]]
    for v in row[1:]:
        if v % (C + 1) == cur[-1] % (C + 1) + 1:
            cur.append(v)
        else:
            segs.append(cur); cur = [v]
    segs.append(cur)
    seg = max(segs, key=len)
    return seg[len(seg) // 2], seg


def settle_drift(cl, seconds=3.0):
    cl.reset()
    for _ in range(int(seconds * FPS)):
        cl.step(1 / FPS)
    return float(px(cl, np.abs(cl.shown()[:, :2] - cl.rest[:, :2]).max()))


def pinch(cl, g, lift, up_s=0.5, hold_s=1.0, release_s=2.0):
    cl.reset()
    cl.grab_nearest(cl.shown()[g, :2], 1e9)
    start = cl.shown()[g, :2].copy()
    n_up = int(up_s * FPS)
    for f in range(n_up):
        cl.move_grab(start + np.array([0.0, lift * (f + 1) / n_up])); cl.step(1 / FPS)
    for _ in range(int(hold_s * FPS)):
        cl.step(1 / FPS)
    held = cl.shown().copy(); order = cl.draw_order().copy()
    stretch = cl.stretch_max()
    err = float(px(cl, np.linalg.norm(held[g, :2] - (start + [0, lift]))))
    cl.release()
    hist = []
    for _ in range(int(release_s * FPS)):
        cl.step(1 / FPS); hist.append(px(cl, cl.shown()[g, 1] - cl.rest[g, 1]))
    return dict(held=held, order=order, stretch=stretch, grab_err=err, hist=np.array(hist))


def body_sway(cl, shift_local, move_s=0.2, hold_s=4.0):
    """体を shift_local だけ横へ動かして止める。ローカル座標で見ると、点が反対へ流される。"""
    cl.reset()
    n = int(move_s * FPS); step_dx = shift_local / n
    peak, peak_pts, stretch, pin_err = 0.0, None, 0.0, 0.0
    fixed = np.flatnonzero(cl.active & (cl.pin >= 1))
    for f in range(n + int(hold_s * FPS)):
        delta = [[1, 0, -step_dx], [0, 1, 0]] if f < n else None
        cl.step(1 / FPS, delta)
        S = cl.shown()
        if f == n + FPS // 4:
            snap = S.copy()
        d = float(px(cl, np.abs(S[:, 0] - cl.rest[:, 0]).max()))
        if d > peak:
            peak, peak_pts = d, (S.copy(), cl.draw_order().copy())
        stretch = max(stretch, cl.stretch_max())
        if fixed.size:
            pin_err = max(pin_err, float(px(cl, np.abs(S[fixed, :2] - cl.rest[fixed, :2]).max())))
    end = float(px(cl, np.abs(cl.shown()[:, :2] - cl.rest[:, :2]).max()))
    return dict(peak_px=peak, peak=peak_pts, snap=snap, stretch=stretch, pinned_px=pin_err, end_px=end)


def wind_run(cl, seconds=6.0, shots=(2.0, 3.5, 5.0)):
    """初期値の風を当てる。裾の横の動きの幅・いちばんの伸び・固定点のずれ・数でない値が出ないか。"""
    cl.reset()
    fixed = np.flatnonzero(cl.active & (cl.pin >= 1))
    free = np.flatnonzero(cl.active & (cl.pin < 1))
    lo, hi, stretch, pin_err, ok, pics = np.inf, -np.inf, 0.0, 0.0, True, []
    for f in range(int(seconds * FPS)):
        cl.step(1 / FPS)
        S = cl.shown()
        if not np.isfinite(S).all():
            ok = False; break
        if f >= FPS:
            dx = S[free, 0] - cl.rest[free, 0]
            lo, hi = min(lo, float(dx.min())), max(hi, float(dx.max()))
        stretch = max(stretch, cl.stretch_max())
        if fixed.size:
            pin_err = max(pin_err, float(px(cl, np.abs(S[fixed] - cl.rest[fixed]).max())))
        if any(abs((f + 1) / FPS - t) < 0.5 / FPS for t in shots):
            pics.append((S.copy(), cl.draw_order().copy()))
    return dict(range_px=float(px(cl, hi - lo)) if ok else float('nan'), stretch=stretch, pinned_px=pin_err, finite=ok, pics=pics)


def crossings(hist, tol=1.0):
    s = np.sign(np.where(np.abs(hist) < tol, 0, hist)); s = s[s != 0]
    return int((np.diff(s) != 0).sum()) if s.size else 0


# ---------------------------------------------------------------- 試験
def synth_skirt(W=200, H=150):
    a = np.zeros((H, W), np.uint8)
    for y in range(8, H - 6):
        t = (y - 8) / (H - 14); half = 45 + 50 * t
        a[y, int(W / 2 - half):int(W / 2 + half)] = 255
    return a


def run_tests(alpha, cl, kind, anchor, fixed, center_x, res_main):
    tests = []
    add = lambda n, ok, d: tests.append(dict(name=n, ok=bool(ok), detail=d))
    m = res_main
    add('止まっているとき、描いた形から 0.5 px 以上ずれない(3 秒)', m['drift'] < 0.5, f"ずれ最大 {m['drift']:.3f} px")
    s = m['sway']
    add('体を動かしても、固定した点は体と一緒に動く(体から 0.01 px 以内)', s['pinned_px'] < 0.01, f"ずれ最大 {s['pinned_px']:.4f} px")
    add('体を動かすと裾が遅れてついてくる(2 px 以上)・布が 8% より伸びない・4 秒で 1 px 以内に戻る',
        s['peak_px'] >= 2 and s['stretch'] < 0.08 and s['end_px'] < 1.0,
        f"遅れ最大 {s['peak_px']:.1f} px、伸び最大 {s['stretch']*100:.1f}%、4 秒後のずれ {s['end_px']:.2f} px")
    p = m['pinch']
    add('つまんだ点が指から 1 px 以内', p['grab_err'] < 1.0, f"{p['grab_err']:.3f} px")
    name = 'つまんで持ち上げると、つまんだ所がいちばん上がる(同じ裾の端は、真ん中の 90% より上がらない。端まで指の腹に入る狭い布は比べない)'
    if m['narrow']:
        add(name, True, f"裾の端まで指の腹の中に入るので比べない(端 / 真ん中 = {m['side_ratio']:.2f})")
    else:
        add(name, m['side_ratio'] < 0.9, f"端 / 真ん中 = {m['side_ratio']:.2f}(真ん中 {m['lift_center']:.1f} px、端 {m['lift_side']:.1f} px)")
    add('持ち上げても、布が 8% より伸びない', p['stretch'] < 0.08, f"伸び最大 {p['stretch']*100:.1f}%")
    h = p['hist']
    back = int(np.argmax(np.abs(h) < 2)) if (np.abs(h) < 2).any() else -1
    add('離してもプリンのように揺れない(元の形より 2 px 以上沈まない・1 px を超えて行き来しない・1 秒以内に 2 px 以内へ戻る)',
        h.min() > -2 and crossings(h) == 0 and 0 <= back <= FPS,
        f"いちばん沈んだ所 {h.min():.2f} px、行き来 {crossings(h)} 回、2 px 以内に戻るまで {back} フレーム")
    # 風
    w = wind_run(build(alpha, center_x, fixed, wind=True))
    res_main['wind'] = w
    add('初期値の風を当てると裾がはためく(横に 2 px 以上動く)・布が 8% より伸びない・固定点は動かない',
        w['finite'] and w['range_px'] >= 2 and w['stretch'] < 0.08 and w['pinned_px'] < 0.01,
        f"横の動きの幅 {w['range_px']:.1f} px、伸び最大 {w['stretch']*100:.1f}%、固定点のずれ {w['pinned_px']:.4f} px")
    # 毎回同じ
    cl2 = build(alpha, center_x, fixed)
    g, _ = grab_point(cl2)
    p2 = pinch(cl2, g, m['lift'])
    add('同じ入力で毎回同じ動き', np.array_equal(p2['held'], p['held']) and np.array_equal(p2['hist'], p['hist']), '')
    # 左右反転
    H, W = alpha.shape
    am = alpha[:, ::-1].copy()
    fm = [np.c_[W - np.asarray(L, float)[::-1, 0], np.asarray(L, float)[::-1, 1]] for L in fixed]
    clm = build(am, W - center_x, fm)
    a, b = settle_drift(cl), settle_drift(clm)
    sw = body_sway(cl, 0.15 * W / cl.sm.ppu)['snap']
    swm = body_sway(clm, -0.15 * W / cl.sm.ppu)['snap']
    Cc = cl.sm.cols
    mirror = [cl.sm.index(Cc - (v % (Cc + 1)), v // (Cc + 1)) for v in range(cl.n)]
    dd = np.abs(sw[:, 0] + swm[mirror, 0]).max() * cl.sm.ppu
    dy = np.abs(sw[:, 1] - swm[mirror, 1]).max() * cl.sm.ppu
    add('左右反転した絵で、反対へ体を動かすと鏡写しに動く(動かし終えて 0.25 秒後の形。0.5 px 以内)', max(dd, dy) < 0.5 and abs(a - b) < 0.5,
        f"x のずれ {dd:.3f} px、y のずれ {dy:.3f} px、止まっているときのずれ {a:.3f} / {b:.3f} px")
    # 合成した台形のスカート(キャラ無し)
    S = synth_skirt()
    try:
        fl, cx, st, _ = analyze(S, D.FLARED, (100, 14))
        cs = build(S, cx, fl)
        gs, segs = grab_point(cs)
        ms = measure(cs, gs, segs)
        ok = ms['drift'] < 0.5 and ms['side_ratio'] < 0.5 and ms['pinch']['grab_err'] < 1 and ms['pinch']['hist'].min() > -2
        add('合成した台形のスカート(初めて見る形): 同じ試験に通る', ok,
            f"ずれ {ms['drift']:.3f} px、端 / 真ん中 {ms['side_ratio']:.2f}、指から {ms['pinch']['grab_err']:.2f} px、沈み {ms['pinch']['hist'].min():.2f} px")
    except PartError as e:
        add('合成した台形のスカート(初めて見る形): 同じ試験に通る', False, str(e))
    import autorig_skirt  # noqa: E402
    add('スカートの今の調整値(プリーツスカートのプリセット)は変えていない',
        autorig_skirt.SKIRT_PRESET == dict(name='プリーツスカート', pinned_range=0.06, pinned_fade=0.15, grid_cols=14, grid_rows=10, alpha_threshold=0.1), '')
    return tests


def measure(cl, g, seg):
    lift = LIFT_SHARE * cl.length_local
    drift = settle_drift(cl)
    pch = pinch(cl, g, lift)
    H = pch['held']
    ends = [seg[0], seg[-1]]
    lc = px(cl, H[g, 1] - cl.rest[g, 1])
    ls = max(px(cl, H[v, 1] - cl.rest[v, 1]) for v in ends)
    sway = body_sway(cl, SWAY_SHARE * cl.sm.w / cl.sm.ppu)
    far = max(abs(cl.rest[v, 0] - cl.rest[g, 0]) for v in ends)
    narrow = far < cl.s.grab_radius * cl.sm.w / cl.sm.ppu      # 裾の端まで指の腹の中に入る
    return dict(narrow=narrow, lift=lift, drift=drift, pinch=pch, lift_center=lc, lift_side=ls, side_ratio=ls / max(1e-6, lc), sway=sway)


# ---------------------------------------------------------------- 図
def figure(cl, rgba, m):
    rest, mg = C3.render(cl, rgba, pts=cl.rest, order=cl.tris)
    held, _ = C3.render(cl, rgba, pts=m['pinch']['held'], order=m['pinch']['order'])
    mesh, _ = C3.render(cl, rgba, pts=m['pinch']['held'], order=m['pinch']['order'], mesh=True)
    sw, _ = C3.render(cl, rgba, pts=m['sway']['peak'][0], order=m['sway']['peak'][1])
    tiles = [rest, held, mesh, sw]
    tw, th = tiles[0].size
    out = Image.new('RGBA', (tw * 4, th), (40, 40, 40, 255))
    for k, t in enumerate(tiles):
        bg = preview.rgba_on_checker(np.asarray(t), 1, dim=1.0).convert('RGBA')
        out.paste(bg, (k * tw, 0))
    d = ImageDraw.Draw(out)
    titles = ['止まっているとき', 'つまんで持ち上げた所', '同じ所の網(黄 = 固定)', '体を横に動かした時']
    try:
        from PIL import ImageFont
        font = preview.font(14) if hasattr(preview, 'font') else ImageFont.load_default()
    except Exception:  # noqa: BLE001
        font = None
    for k, t in enumerate(titles):
        d.text((k * tw + 6, 6), t, fill=(255, 255, 255), font=font)
    return out


def wind_figure(cl, rgba, pics):
    tiles = [C3.render(cl, rgba, pts=P, order=o)[0] for P, o in pics]
    if not tiles:
        return None
    tw, th = tiles[0].size
    out = Image.new('RGBA', (tw * len(tiles), th), (40, 40, 40, 255))
    for k, t in enumerate(tiles):
        out.paste(preview.rgba_on_checker(np.asarray(t), 1, dim=1.0).convert('RGBA'), (k * tw, 0))
    return out


def release_plot(hist):
    W, H = 480, 200
    img = Image.new('RGB', (W, H), (30, 30, 30)); d = ImageDraw.Draw(img)
    top = max(1.0, float(hist.max())); bot = min(-1.0, float(hist.min()))
    Y = lambda v: 10 + (top - v) / (top - bot) * (H - 20)
    d.line([(0, Y(0)), (W, Y(0))], fill=(120, 120, 120))
    pts = [(i / max(1, len(hist) - 1) * (W - 1), Y(v)) for i, v in enumerate(hist)]
    d.line(pts, fill=(80, 200, 255), width=2)
    return img


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description='つまめる網目の布を確かめる')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--root', default=None); ap.add_argument('--threshold', type=float, default=0.1)
    ap.add_argument('--to-layout', action='store_true')
    a = ap.parse_args(); root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
        alpha = pin.part_alpha
        anchor = None
        if pin.rig_sway and pin.rig_sway.get('anchor'):
            anchor = tuple(pin.placement.canvas_to_img(*pin.rig_sway['anchor']))
        ch = D.choose(spec_entry(root, a.char, a.part), alpha)
        fixed, cx, status, warns = analyze(alpha, ch.kind, anchor, a.threshold)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    cl = build(alpha, cx, fixed, threshold=a.threshold)
    g, seg = grab_point(cl)
    m = measure(cl, g, seg)
    rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    figure(cl, rgba, m).save(os.path.join(out, 'meshcloth.png'))
    release_plot(m['pinch']['hist']).save(os.path.join(out, 'release.png'))
    tests = run_tests(alpha, cl, ch.kind, anchor, fixed, cx, m)
    wf = wind_figure(cl, rgba, m['wind']['pics'])
    if wf is not None:
        wf.save(os.path.join(out, 'wind.png'))
    d = export.cloth_to_dict(a.part, ch.kind, alpha, cx, fixed, status, warns, file_sha256(pin.part_png), a.threshold)
    err = export.validate_cloth(json.loads(json.dumps(d)), alpha.shape[1], alpha.shape[0], export.alpha_hash(alpha))
    tests.append(dict(name='書き出した JSON を読み込み側と同じ確認で読める', ok=err is None, detail=err or ''))
    export.write(os.path.join(out, f'autocloth_{a.part}.json'), d)
    wrote = None
    if a.to_layout:
        wrote = os.path.join(root, 'chars', a.char, 'out', 'unity', 'Layout', f'autocloth_{a.part}.json')
        export.write(wrote, d)
    p, s = m['pinch'], m['sway']
    summary = dict(kind=ch.kind, kind_from=ch.by, status=status, grid=GRID, vertices=int(cl.active.sum()),
                   pinned=int((cl.active & (cl.pin >= 1)).sum()), drift_px=round(m['drift'], 3),
                   lift_px=round(px(cl, m['lift']), 1), lift_center_px=round(m['lift_center'], 1), lift_side_px=round(m['lift_side'], 1),
                   side_ratio=round(m['side_ratio'], 3), pinch_stretch=round(p['stretch'], 4),
                   grab_err_px=round(p['grab_err'], 3), release_min_px=round(float(p['hist'].min()), 2), release_crossings=crossings(p['hist']),
                   sway_peak_px=round(s['peak_px'], 1), sway_stretch=round(s['stretch'], 4), sway_end_px=round(s['end_px'], 3),
                   wind_range_px=round(m['wind']['range_px'], 1), wind_stretch=round(m['wind']['stretch'], 4))
    mtx = dict(char=a.char, part=a.part, warnings=warns, summary=summary, settings=vars(C3.Settings()), tests=tests,
               all_tests_ok=all(t['ok'] for t in tests), wrote_layout=wrote)
    json.dump(mtx, open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    L = [f'# つまめる布 {a.char} / {a.part}\n',
         f"種類: {ch.kind}(決め方: {ch.by})、判定 {status}、網 {GRID['cols']}×{GRID['rows']}、使う点 {summary['vertices']}(固定 {summary['pinned']})\n",
         f"- 止まっているときのずれ: {summary['drift_px']} px",
         f"- 裾の真ん中を {summary['lift_px']} px 持ち上げた: 真ん中 {summary['lift_center_px']} px、同じ裾の端 {summary['lift_side_px']} px(比 {summary['side_ratio']})、"
         f"伸び {summary['pinch_stretch']*100:.1f}%",
         f"- 離した後: いちばん沈んだ所 {summary['release_min_px']} px、1 px を超える行き来 {summary['release_crossings']} 回",
         f"- 体を絵の幅の {int(SWAY_SHARE*100)}% 横へ動かした: 裾の遅れ最大 {summary['sway_peak_px']} px、伸び {summary['sway_stretch']*100:.1f}%、4 秒後のずれ {summary['sway_end_px']} px",
         f"- 初期値の風(強さ {C3.Settings().wind}): 裾の横の動きの幅 {summary['wind_range_px']} px、伸び {summary['wind_stretch']*100:.1f}%(ほかの試験は風なし)",
         '\n## 気になる点\n'] + ([f'- {x}' for x in warns] or ['- なし'])
    L.append('\n## 試験\n'); L += [f"- {'合格' if t['ok'] else '不合格'}: {t['name']} ({t['detail']})" for t in tests]
    if wrote:
        L.append(f'\nUnity 用に書き出した: {os.path.relpath(wrote, root)}')
    open(os.path.join(out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n'); print('\n'.join(L))


if __name__ == '__main__':
    main()
