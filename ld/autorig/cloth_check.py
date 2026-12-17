"""つまめる網目の布(meshcloth.py、Unity の LDMeshCloth.cs と同じ計算)の、固定線の決め方と動きの確かめ方。

ld.py build(autorig/build.py)と ld/tools/autorig_meshcloth.py の両方が使う。
キャラ名・部品名では処理を変えない。部品の種類(dispatch.py。spec.json の Gemini の説明と形で決まる)と絵の形だけで決める。
"""
import numpy as np

from . import dispatch as D
from . import export
from . import meshcloth as C3
from .mask import PartError
from .parts import shoulder as SH
from .parts import skirt
from .unity_port import SpriteMesh, TOP

KINDS = (D.FLARED, D.SHOULDER)         # つまめる布にする種類(垂れる細いものは今の揺れ方のまま)

FPS = 60
GRID = dict(cols=16, rows=14)          # LDMeshCloth.cs の初期値と同じ
LIFT_SHARE = 0.25                      # 持ち上げる高さ(布の長さに対する割合)
SWAY_SHARE = 0.15                      # 体を横に動かす量(絵の幅に対する割合)


# ---------------------------------------------------------------- 入力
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
    narrow = far < cl.s.grab_radius * cl.sm.w / cl.sm.ppu      # 裾の端まで、一緒に上がる横の広さに入る
    return dict(narrow=narrow, lift=lift, drift=drift, pinch=pch, lift_center=lc, lift_side=ls, side_ratio=ls / max(1e-6, lc), sway=sway,
                k=getattr(cl, 'size_scale', 1.0))


def check(m):
    """measure() の結果を、Unity で触ったときに困らないかの試験にかける。[(名前, 合否, 詳細)]
    px の境目は基準の大きさの絵のもの。大きい絵(meshcloth.size_scale が 1 より大きい)は同じ割合だけ境目も広げる
    (大きい布は同じ形で大きく動くので、同じ見え方なら px のずれも大きい)。"""
    s, p, h = m['sway'], m['pinch'], m['pinch']['hist']
    k = float(m.get('k', 1.0))
    back = int(np.argmax(np.abs(h) < 2 * k)) if (np.abs(h) < 2 * k).any() else -1
    big = '' if k <= 1.0 else f'(大きい絵: 境目 ×{k:.2f})'
    return [
        ('止まっているとき描いた形からずれない', m['drift'] < 0.5 * k, f"{m['drift']:.2f} px" + big),
        ('体を動かすと固定点は体と一緒・裾は遅れてついてきて戻る',
         s['pinned_px'] < 0.01 * k and s['peak_px'] >= 2 * k and s['stretch'] < 0.08 and s['end_px'] < 1.0 * k,
         f"遅れ {s['peak_px']:.1f} px、伸び {s['stretch']*100:.1f}%、戻り {s['end_px']:.2f} px" + big),
        ('つまんだ点が指についてくる', p['grab_err'] < 1.0 * k, f"{p['grab_err']:.2f} px" + big),
        ('つまんだ所がいちばん上がる', m['narrow'] or m['side_ratio'] < 0.9, f"端 / 真ん中 {m['side_ratio']:.2f}"),
        ('持ち上げても伸びない', p['stretch'] < 0.08, f"{p['stretch']*100:.1f}%"),
        ('離してもプリンのように揺れない', h.min() > -2 * k and crossings(h, 1.0 * k) == 0 and 0 <= back <= FPS,
         f"沈み {h.min():.1f} px、行き来 {crossings(h, 1.0 * k)} 回" + big),
    ]


def make(part, kind, alpha, anchor, sha256, threshold=0.1):
    """つまめる布のデータ(autocloth_<部品名>.json の中身)と、試験の結果を返す。
    試験に通らないときも中身は返す(書くかどうかは呼ぶ側が決める)。"""
    fixed, cx, status, warns = analyze(alpha, kind, anchor, threshold)
    cl = build(alpha, cx, fixed, threshold=threshold)
    g, seg = grab_point(cl)
    if g < 0:
        raise PartError('つまめる点がありません(全部が固定されています)')
    tests = check(measure(cl, g, seg))
    d = export.cloth_to_dict(part, kind, alpha, cx, fixed, status, warns, sha256, threshold)
    return d, tests


# ---------------------------------------------------------------- 後ろの布(体を囲むスカートの、脚の奥の側)
def tie_run(front, back, tie, fg, lift, sway_local):
    """前の布をつまんで持ち上げる・体を横に動かす。後ろの布は横の端で前の布につながる(meshcloth.Tie)。
    毎フレーム 前.step → tie.apply → 後ろ.step(LDMeshCloth.cs と同じ順)。"""
    def frame(delta=None):
        front.step(1 / FPS, delta); tie.apply(); back.step(1 / FPS, delta)
    front.reset(); back.reset()
    for _ in range(int(3.0 * FPS)):
        frame()
    drift = float(px(back, np.abs(back.shown() - back.rest).max()))
    front.grab_nearest(front.shown()[fg], 1e9)
    start = front.shown()[fg].copy()
    stretch, ok = 0.0, True
    for f in range(int(0.5 * FPS)):
        front.move_grab(start + [0.0, lift * (f + 1) / int(0.5 * FPS)]); frame()
        stretch = max(stretch, back.stretch_max())
    for _ in range(FPS):
        frame(); stretch = max(stretch, back.stretch_max())
    front.release()
    for _ in range(int(5.0 * FPS)):
        frame(); stretch = max(stretch, back.stretch_max())
        ok &= bool(np.isfinite(back.p).all())
    end_lift = float(px(back, np.abs(back.shown() - back.rest).max()))
    front.reset(); back.reset()
    n = int(0.2 * FPS); dx = sway_local / n; s_stretch = 0.0
    for f in range(n + int(4.0 * FPS)):
        frame([[1, 0, -dx], [0, 1, 0]] if f < n else None)
        s_stretch = max(s_stretch, back.stretch_max())
        ok &= bool(np.isfinite(back.p).all())
    end_sway = float(px(back, np.abs(back.shown() - back.rest).max()))
    return dict(drift=drift, stretch=stretch, end_lift=end_lift, sway_stretch=s_stretch, end_sway=end_sway, finite=ok,
                k=getattr(back, 'size_scale', 1.0))


def tie_check(r):
    k = float(r.get('k', 1.0))            # 大きい絵は px の境目を同じ割合だけ広げる(check と同じ)
    big = '' if k <= 1.0 else f'(大きい絵: 境目 ×{k:.2f})'
    return [
        ('後ろの布: 止まっているとき描いた形からずれない', r['drift'] < 0.5 * k, f"{r['drift']:.2f} px" + big),
        ('後ろの布: 前の裾を持ち上げても伸びない', r['stretch'] < 0.08, f"{r['stretch']*100:.1f}%"),
        ('後ろの布: 体を動かしても伸びない', r['sway_stretch'] < 0.08, f"{r['sway_stretch']*100:.1f}%"),
        ('後ろの布: 離す・止めると元の形へ戻る', r['finite'] and r['end_lift'] < 1.0 * k and r['end_sway'] < 1.0 * k,
         f"{r['end_lift']:.2f} px / {r['end_sway']:.2f} px" + big),
    ]


def make_back(part, front_part, front_alpha, front_anchor, back_alpha, offset_px, sha256, threshold=0.1):
    """後ろの布(脚の奥)のデータと試験の結果。前の布(front_part)の横の端につなぐ。
    offset_px: 後ろの布の絵の左上から見た、前の布の絵の左上の位置(画像 px、下が +)。
    固定線は後ろの布の絵の形から測る。中心は前の布の中心を写したもの。"""
    ffixed, fcx, _, _ = analyze(front_alpha, D.FLARED, front_anchor, threshold)
    anchor = None if front_anchor is None else (front_anchor[0] + offset_px[0], front_anchor[1] + offset_px[1])
    fixed, cx, status, warns = analyze(back_alpha, D.FLARED, anchor, threshold)
    front = build(front_alpha, fcx, ffixed, threshold=threshold)
    back = build(back_alpha, cx, fixed, threshold=threshold)
    fg, _ = grab_point(front)
    if fg < 0:
        raise PartError('前の布につまめる点がありません')
    # 後ろの布のローカル → 前の布のローカル(どちらも絵の真ん中が原点、上が +)
    bh, bw = back_alpha.shape; fh, fw = front_alpha.shape
    ox = (bw / 2 - offset_px[0] - fw / 2) / back.sm.ppu
    oy = -(bh / 2 - offset_px[1] - fh / 2) / back.sm.ppu
    tie = C3.Tie(back, front, offset=(ox, oy))
    r = tie_run(front, back, tie, fg, LIFT_SHARE * front.length_local, SWAY_SHARE * front.sm.w / front.sm.ppu)
    d = export.cloth_to_dict(part, D.FLARED, back_alpha, cx, fixed, status, warns, sha256, threshold)
    d.update(tieTo=front_part, tieShare=C3.TIE_SHARE)
    return d, tie_check(r)
