"""スカートと脚の接触(試作)を、同じ操作の順番で 旧 / オフ / オン 比べる(Cloth.md の B)。

使い方(ld/ から): python3 tools/skirt_leg_contact.py [--off-only] <出力フォルダ> <キャラのフォルダ> [<キャラのフォルダ> ...]
  キャラのフォルダ: ld.py build の結果(out/unity/Parts/sway_skirt.png、out/unity/Layout/*.json、out/basematch/leg.json)がある所。
出力: <出力フォルダ>/結果.json、表.md、<キャラ>_*.png

旧 = origin/main の meshcloth.py(git show で読む)。オフ = 今の meshcloth.py で「脚との接触」を切ったもの。
旧とオフは、すべての試験の、すべてのフレームの点の位置が同じかを比べる(オフで今まで通りか)。
キャラ名では処理を変えない。部品の絵・固定線・脚の縁(脚の原型の選別が残したもの)だけで決まる。
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from autorig import build as B, cloth_check as CC, dispatch as D, meshcloth as C3  # noqa: E402
from autorig.mask import load_alpha  # noqa: E402

PART = 'sway_skirt'


def old_module():
    src = subprocess.run(['git', 'show', 'origin/main:ld/autorig/meshcloth.py'], cwd=HERE, capture_output=True, text=True, check=True).stdout
    d = tempfile.mkdtemp()
    f = os.path.join(d, 'meshcloth_old.py'); open(f, 'w', encoding='utf8').write(src)
    spec = importlib.util.spec_from_file_location('meshcloth_old', f)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def load_char(root):
    out = Path(root) / 'out'
    layout = out / 'unity/Layout'
    rig = json.loads((layout / 'ld_rig.json').read_text(encoding='utf8'))
    items = {it['name']: it for it in json.loads((layout / 'rough_layout.json').read_text(encoding='utf8'))['items']}
    if PART not in items:
        return None
    item = items[PART]
    path = out / 'unity/Parts' / (PART + '.png')
    alpha = load_alpha(path)
    pv = next((p.get('pivot') or p.get('anchor') for p in rig.get('sway', []) if p['name'] == PART), None)
    anchor = (pv[0] - item['x'], pv[1] - item['y']) if pv else None
    legs, src = B._contact_legs(out, item, (alpha.shape[1], alpha.shape[0]))
    from PIL import Image
    rgba = np.asarray(Image.open(path).convert('RGBA'))
    return dict(alpha=alpha, anchor=anchor, legs=legs, src=src, rgba=rgba)


def make_cloth(mod, ch, contact, legs=True):
    fixed, cx, _, _ = CC.analyze(ch['alpha'], D.FLARED, ch['anchor'])
    s = mod.Settings(); s.wind = 0.0
    if hasattr(s, 'leg_contact'):
        s.leg_contact = contact
    from autorig.unity_port import SpriteMesh, TOP
    sm = SpriteMesh(ch['alpha'], CC.GRID['cols'], CC.GRID['rows'], TOP, True, 0.1)
    cl = mod.MeshCloth(sm, cx, fixed, s)
    if hasattr(cl, 'set_legs'):
        cl.set_legs(ch['legs'] if legs else None)
    return cl


def hem_links(cl):
    """裾の横のつなぎ: 列ごとのいちばん下の使う点どうしの、縦横のつなぎ。"""
    C = cl.sm.cols
    low = {}
    for v in np.flatnonzero(cl.active & (cl.inv > 0)):
        i, j = v % (C + 1), v // (C + 1)
        if i not in low or cl.rest[v, 1] < cl.rest[low[i], 1]:
            low[i] = v
    hv = set(low.values())
    return np.array([k for k, (a, b) in enumerate(cl.links) if cl.kind[k] == 0 and a in hv and b in hv], int)


# ---------------------------------------------------------------- 操作の順番(フレームごとの出来事)
def scenarios(cl, fps):
    W = cl.sm.w / cl.sm.ppu
    L = cl.length_local
    g, seg = CC.grab_point(cl)
    side = seg[max(0, len(seg) // 8)] if len(seg) > 2 else g      # 裾の左寄り(端の少し内側)
    F = lambda s: max(1, int(round(s * fps)))
    S = {}
    S['止まっている'] = [None] * F(3)

    ev = []
    A = 0.03 * W
    xs = [A * np.sin(2 * np.pi * 0.6 * f / fps) for f in range(F(4) + 1)]
    for f in range(F(4)):
        ev.append(('move', xs[f + 1] - xs[f]))
    ev += [None] * F(3)
    S['ふつうの体の揺れ'] = ev

    def move(total, secs):
        n = F(secs)
        return [('move', total / n)] * n
    S['大きく左右に動いて急に止まる'] = move(0.2 * W, 0.15) + [None] * F(1.5) + move(-0.4 * W, 0.15) + [None] * F(6)
    S['とても大きく振る(強い入力)'] = move(0.35 * W, 0.15) + [None] * F(1.5) + move(-0.7 * W, 0.15) + [None] * F(6)

    def pinch(v, dx, dy, up, hold, rel):
        n = F(up)
        e = [('grab', v)] + [('drag', (dx * (f + 1) / n, dy * (f + 1) / n)) for f in range(n)]
        return e + [None] * F(hold) + [('release',)] + [None] * F(rel)
    S['真ん中をつまむ'] = pinch(g, 0, 0.25 * L, 0.5, 1.0, 5.0)
    S['横をつまむ'] = pinch(side, 0, 0.25 * L, 0.5, 1.0, 5.0)
    S['ななめにつまむ'] = pinch(side, 0.15 * W, 0.25 * L, 0.5, 1.0, 5.0)
    S['強くつまんで引く(強い入力)'] = pinch(side, 0.35 * W, 0.6 * L, 0.1, 0.5, 5.0)
    return S


def run(cl, events, fps, toggle_at=None, record=False):
    """出来事を順に流す。toggle_at: (フレーム, オン/オフ) 途中で「脚との接触」を切り替える。"""
    cl.reset()
    hem = hem_links(cl)
    has = getattr(cl, 'contact_v', np.zeros(0)).size > 0
    viol, stretch, dev, frames, ok, last_in = [], 0.0, [], [], True, 0
    start = None; t0 = time.perf_counter()
    for f, e in enumerate(events):
        if toggle_at and f == toggle_at[0]:
            cl.s.leg_contact = toggle_at[1]
        delta = None
        if e is not None:
            last_in = f
            if e[0] == 'move':
                delta = [[1, 0, -e[1]], [0, 1, 0]]
            elif e[0] == 'grab':
                cl.grab_nearest(cl.shown()[e[1]], 1e9); start = cl.shown()[e[1]].copy()
            elif e[0] == 'drag':
                cl.move_grab(start + np.array(e[1]))
            elif e[0] == 'release':
                cl.release()
        cl.step(1 / fps, delta)
        P = cl.shown()
        ok &= bool(np.isfinite(P).all())
        if has:
            viol.append(float(cl.contact_over().max()) * cl.sm.ppu)
        if hem.size:
            a, b = cl.links[hem, 0], cl.links[hem, 1]
            Lh = np.linalg.norm(cl.p[b] - cl.p[a], axis=1)
            stretch = max(stretch, float((Lh / cl.rest_len[hem] - 1).max()))
        dev.append(float(np.abs(P - cl.rest).max()) * cl.sm.ppu)
        if record:
            frames.append(P.copy())
    ms = (time.perf_counter() - t0) * 1000 / max(1, len(events))
    dev = np.array(dev)
    after = dev[last_in + 1:]
    rec = None
    if after.size:
        above = np.flatnonzero(after >= 1.0)
        rec = 0.0 if above.size == 0 else ((above[-1] + 1) / fps if above[-1] + 1 < after.size else None)
    v = np.array(viol) if viol else np.zeros(0)
    longest = 0; cur = 0
    for x in v:
        cur = cur + 1 if x > 1.0 else 0; longest = max(longest, cur)
    return dict(viol_px=float(v.max()) if v.size else None, viol_frames=longest, hem_stretch=stretch * 100,
                jitter_px=float(dev.max()), end_px=float(dev[-1]), recovery_s=rec, ms=ms, finite=ok,
                frames=frames, dev=dev, viol=v)


# ---------------------------------------------------------------- 図
def picture(cl, ch, P, title):
    from PIL import Image, ImageDraw
    img, m = C3.render(cl, ch['rgba'], P, order=cl.tris)
    bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
    d = ImageDraw.Draw(bg)
    for L in ch['legs'] or []:
        poly = [(x + m, y + m) for x, y in zip(L['left'], L['y'])] + [(x + m, y + m) for x, y in zip(L['right'][::-1], L['y'][::-1])]
        d.polygon(poly, fill=(246, 214, 190, 255))
    bg.alpha_composite(img)
    d = ImageDraw.Draw(bg)
    for k, L in enumerate(ch['legs'] or []):
        xs = L['left'] if k == 0 else L['right']
        d.line([(x + m, y + m) for x, y in zip(xs, L['y'])], fill=(220, 0, 0, 255), width=2)
    if getattr(cl, 'contact_v', np.zeros(0)).size:
        over = cl.contact_over(cl.home + (P - cl.rest)) * cl.sm.ppu
        sm = cl.sm
        for v, o in zip(cl.contact_v, over):
            x = P[v, 0] * sm.ppu + sm.pivot[0] + m; y = sm.h - (P[v, 1] * sm.ppu + sm.pivot[1]) + m
            col = (220, 0, 0, 255) if o > 1 else (0, 140, 255, 255)
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=col)
    d.text((8, 8), title, fill=(0, 0, 0, 255))
    return bg


def crop_pair(a, b, pad=10):
    from PIL import Image
    al = np.maximum(np.asarray(a)[..., :3].min(-1), np.asarray(b)[..., :3].min(-1)) < 250
    ys, xs = np.nonzero(al)
    box = (max(0, xs.min() - pad), 0, min(a.width, xs.max() + pad), min(a.height, ys.max() + pad))
    a, b = a.crop(box), b.crop(box)
    o = Image.new('RGBA', (a.width * 2 + 10, a.height), (255, 255, 255, 255))
    o.paste(a, (0, 0)); o.paste(b, (a.width + 10, 0))
    return o.convert('RGB')


OFF_ONLY = False


def main():
    global OFF_ONLY
    args = sys.argv[1:]
    if args and args[0] == '--off-only':
        OFF_ONLY = True; args = args[1:]
    outdir = Path(args[0]); outdir.mkdir(parents=True, exist_ok=True)
    OLD = old_module()
    allres = {}
    lines = ['| キャラ | 試験 | fps | 入り込み最大 px(オフ→オン) | 1px 超えが続いたフレーム(オフ→オン) | 裾の伸び %(オフ→オン) | 戻るまで 秒(オフ→オン) | 1フレームの計算 ms(オフ→オン) | 旧とオフ |',
             '|---|---|---|---|---|---|---|---|---|']
    if OFF_ONLY:
        lines.insert(0, 'オフだけを回したので、矢印の左右はどちらもオフの値。見る所は最後の列「旧とオフ」。\n')
    for root in args[1:]:
        name = Path(root).name
        ch = load_char(root)
        if ch is None:
            allres[name] = dict(対象='対象外(スカートの布が無い)'); lines.append(f'| {name} | 対象外(スカートの布が無い) |||||||| '); continue
        if ch['legs'] is None and not OFF_ONLY:
            allres[name] = dict(対象='脚のデータが無い(接触は使えない。今まで通り)'); lines.append(f'| {name} | 脚のデータが無い |||||||| '); continue
        res = dict(脚の形=ch['src'])
        for fps in (60, 30, 120):
            old = make_cloth(OLD, ch, False); off = make_cloth(C3, ch, False); on = make_cloth(C3, ch, True)
            res.setdefault('接触する点の数', int(on.contact_v.size))
            S = scenarios(on, fps)
            if OFF_ONLY and fps != 60:
                continue
            names = list(S) if fps == 60 else ['大きく左右に動いて急に止まる', '横をつまむ', '強くつまんで引く(強い入力)']
            for nm in names:
                ro = run(old, S[nm], fps, record=True); rf = run(off, S[nm], fps, record=True)
                rn = rf if OFF_ONLY else run(on, S[nm], fps, record=True)
                same = all(np.array_equal(a, b) for a, b in zip(ro['frames'], rf['frames']))
                key = f'{nm} {fps}fps'
                res[key] = dict(旧とオフが同じ=same, オフ={k: v for k, v in rf.items() if k not in ('frames', 'dev', 'viol')},
                                オン={k: v for k, v in rn.items() if k not in ('frames', 'dev', 'viol')})
                f2 = lambda x: '-' if x is None else (f'{x:.2f}' if isinstance(x, float) else str(x))
                lines.append(f"| {name} | {nm} | {fps} | {f2(rf['viol_px'])} → {f2(rn['viol_px'])} | {rf['viol_frames']} → {rn['viol_frames']} | "
                             f"{rf['hem_stretch']:.1f} → {rn['hem_stretch']:.1f} | {f2(rf['recovery_s'])} → {f2(rn['recovery_s'])} | {rf['ms']:.1f} → {rn['ms']:.1f} | {'同じ' if same else '違う'} |")
                if not OFF_ONLY and fps == 60 and nm != '止まっている':
                    k = int(np.argmax(rf['viol'])) if rf['viol'].size else int(np.argmax(rf['dev']))
                    a = picture(off, ch, rf['frames'][k], f'off  frame {k}'); b = picture(on, ch, rn['frames'][k], f'on  frame {k}')
                    crop_pair(a, b).save(outdir / f'{name}_{nm}.png')
        if OFF_ONLY:
            allres[name] = res; print(name, 'done', flush=True); continue
        # 途中で切り替える
        on = make_cloth(C3, ch, True); off = make_cloth(C3, ch, False)
        S = scenarios(on, 60); ev = S['大きく左右に動いて急に止まる']
        sw = {}
        for label, start_on, at in (('オン→オフ', True, 20), ('オフ→オン', False, 20)):
            cl = make_cloth(C3, ch, start_on)
            r = run(cl, ev, 60, toggle_at=(at, not start_on))
            sw[label] = dict(数でない値が出ない=r['finite'], 最後の形のずれpx=r['end_px'], 戻るまで秒=r['recovery_s'])
        res['途中で切り替え(60fps、大きく動かす)'] = sw
        # 脚のデータが無い時
        miss = make_cloth(C3, ch, True, legs=False)
        rm = run(miss, ev, 60, record=True); rf = run(off, ev, 60, record=True)
        res['脚のデータが無い時(オンにしても)'] = dict(オフと同じ=all(np.array_equal(a, b) for a, b in zip(rm['frames'], rf['frames'])))
        # 作った直後の形(落ち着いた形)がオフと同じか
        res['落ち着いた形がオフと同じ'] = bool(np.array_equal(on.home, off.home))
        allres[name] = res
        print(name, 'done', flush=True)
    (outdir / '結果.json').write_text(json.dumps(allres, ensure_ascii=False, indent=1), encoding='utf8')
    (outdir / '表.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
