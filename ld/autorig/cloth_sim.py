"""格子の布の簡単な計算(Python。Unity の OpenekoCloth と同じ考え方: 固定する点・つなぎの長さを保つ拘束・元の形へ戻るばね・減衰)。
形を読む処理(skirt / shoulder)が作った格子が、布として動かしたときに「固定した所が離れない」「端が遅れて動く」
「止めると元の形に戻る」かを確かめるためのもの。Unity での見え方の代わりではない(Unity では確かめていない)。

格子: (行, 列, 2) の点、上から fixed_rows 行を固定。links: [((行, 列), (行, 列), 種類)]。
"""
import numpy as np
from PIL import Image, ImageDraw

from . import preview


def _links(grid, links):
    nr, nc = grid.shape[:2]
    idx = lambda a: a[0] * nc + a[1]
    st = [(idx(a), idx(b)) for a, b, *_ in links]
    have = set(st) | set((b, a) for a, b in st)
    extra = []
    # 斜め(四角の 4 辺がつながっている所だけ)と、一つ飛ばし(折れにくさ)
    for j in range(nr - 1):
        for i in range(nc - 1):
            a, b, c, d = idx((j, i)), idx((j, i + 1)), idx((j + 1, i + 1)), idx((j + 1, i))
            if (a, b) in have and (b, c) in have and (c, d) in have and (d, a) in have:
                extra += [(a, c), (b, d)]
    for j in range(nr):
        for i in range(nc):
            for dj, di in ((0, 2), (2, 0)):
                if j + dj < nr and i + di < nc:
                    m_ = idx((j + dj // 2, i + di // 2))
                    a, b = idx((j, i)), idx((j + dj, i + di))
                    if (a, m_) in have and (m_, b) in have:
                        extra.append((a, b))
    return np.array(st + extra, int), len(st)


def simulate(grid, fixed_rows, links, body_shift, move_steps=12, hold_steps=200, damping=0.12, shape_k=0.04,
             iterations=12, stretch=0.95):
    """体を body_shift (dx, dy) px だけ move_steps 歩かけて動かし、その後止めて hold_steps 歩。
    返す: 各歩の点の位置 (T, N, 2)、体のずれ (T, 2)。"""
    nr, nc = grid.shape[:2]
    rest = grid.reshape(-1, 2).astype(float)
    N = len(rest)
    fixed = np.zeros(N, bool); fixed[:fixed_rows * nc] = True
    L, nst = _links(grid, links)
    L0 = np.hypot(*(rest[L[:, 0]] - rest[L[:, 1]]).T)
    deg = np.maximum(1.0, np.bincount(L.ravel(), minlength=N).astype(float))
    p = rest.copy(); prev = rest.copy()
    frames, body = [], []
    T = move_steps + hold_steps
    sh = np.asarray(body_shift, float)
    for t in range(T + 1):
        s = min(1.0, t / max(1, move_steps)); s = s * s * (3 - 2 * s)
        b = sh * s
        tgt = rest + b
        v = (p - prev) * (1.0 - damping)
        prev = p.copy()
        p = p + v + shape_k * (tgt - p)
        p[fixed] = tgt[fixed]
        for _ in range(iterations):
            d = p[L[:, 1]] - p[L[:, 0]]
            ln = np.maximum(1e-9, np.hypot(*d.T))
            corr = (stretch * (ln - L0) / ln)[:, None] * d
            # 固定点とのつなぎは、動く側だけが全部直す。動く点どうしは半分ずつ。点ごとに、つながる数で割る(ヤコビ法)
            wa = np.where(fixed[L[:, 0]], 0.0, np.where(fixed[L[:, 1]], 1.0, 0.5))
            wb = np.where(fixed[L[:, 1]], 0.0, np.where(fixed[L[:, 0]], 1.0, 0.5))
            acc = np.zeros_like(p)
            np.add.at(acc, L[:, 0], corr * wa[:, None])
            np.add.at(acc, L[:, 1], -corr * wb[:, None])
            p = p + acc / deg[:, None]
            p[fixed] = tgt[fixed]
        frames.append(p.copy()); body.append(b.copy())
    return np.array(frames), np.array(body), L[:nst], L0[:nst]


def quad_flips(grid_shape, pts):
    nr, nc = grid_shape[:2]
    g = pts.reshape(nr, nc, 2)
    n = 0
    for j in range(nr - 1):
        for i in range(nc - 1):
            q = np.array([g[j, i], g[j, i + 1], g[j + 1, i + 1], g[j + 1, i]])
            if 0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]) <= 0:
                n += 1
    return n


def run_panels(res, shape, shift_share=0.15):
    """肩の布(shoulder の結果)の一枚ずつを、体を横へ布全体の幅の shift_share 倍だけ動かして止める。"""
    H, W = shape
    x0 = min(p.bbox[0] for p in res.panels); x1 = max(p.bbox[2] for p in res.panels)
    D = round(shift_share * (x1 - x0), 1)
    out = []
    for p in res.panels:
        fr, body, L, L0 = simulate(p.grid, p.fixed_rows, p.links, (D, 0.0))
        nr, nc = p.grid.shape[:2]
        rest = p.grid.reshape(-1, 2)
        rel = fr - (rest[None] + body[:, None])                 # 体から見たずれ
        ends = [(nr - 1) * nc, nr * nc - 1]
        fixed_ix = np.arange(p.fixed_rows * nc)
        joint = [k for k, (a, b) in enumerate(L) if (a < p.fixed_rows * nc) != (b < p.fixed_rows * nc)]
        st = np.hypot(*(fr[:, L[:, 0]] - fr[:, L[:, 1]]).transpose(2, 0, 1)) / L0[None] - 1.0
        lag = np.hypot(*rel[:, ends].transpose(2, 0, 1))         # (T, 2)
        tpk = int(np.argmax(lag.max(1)))
        settle = next((t for t in range(len(fr)) if t > 12 and np.hypot(*rel[t:].transpose(2, 0, 1)).max() < 0.5), None)
        out.append(dict(index=p.index, frames=fr, body=body, peak=tpk, end_lag=lag.max(0).tolist(),
                        fixed_max=float(np.hypot(*rel[:, fixed_ix].transpose(2, 0, 1)).max()),
                        joint_stretch=float(np.abs(st[:, joint]).max()) if joint else 0.0,
                        stretch_max=float(np.abs(st).max()), flips=max(quad_flips(p.grid.shape, f) for f in fr),
                        rest_error=float(np.hypot(*rel[-1].T).max()), settle=settle, ends=ends))
    summ = dict(body_shift_px=D, fixed_max_px=round(max(o['fixed_max'] for o in out), 4),
                joint_stretch_max=round(max(o['joint_stretch'] for o in out), 4),
                stretch_max=round(max(o['stretch_max'] for o in out), 4),
                end_lag_max_px=round(max(max(o['end_lag']) for o in out), 2),
                end_lag_min_px=round(min(min(o['end_lag']) for o in out), 2),
                flipped_quads_max=max(o['flips'] for o in out),
                rest_error_px=round(max(o['rest_error'] for o in out), 3),
                settle_steps=max((o['settle'] or 10 ** 6) for o in out))
    return dict(panels=out, summary=summ)


def tests(res, sim):
    s = sim['summary']; t = []
    add = lambda n, ok, d: t.append(dict(name=n, ok=bool(ok), detail=d))
    add('布の計算: 肩の固定点は体と一緒に動き、離れない', s['fixed_max_px'] < 1e-6, f"体からのずれ最大 {s['fixed_max_px']} px")
    add('布の計算: 肩の固定線と、そのすぐ下の動く点のつなぎの伸び縮みが 10% 未満(肩の接合が保たれる)', s['joint_stretch_max'] < 0.10,
        f"最大 {s['joint_stretch_max']*100:.1f}%")
    add('布の計算: どの一枚でも左右の自由端が遅れて動く(体の移動量の 10% 以上)', s['end_lag_min_px'] >= 0.1 * s['body_shift_px'],
        f"遅れ 最小 {s['end_lag_min_px']} px / 最大 {s['end_lag_max_px']} px(体の移動 {s['body_shift_px']} px)")
    add('布の計算: 止めると元の形へ戻る(0.5 px 未満)', s['rest_error_px'] < 0.5, f"{s['settle_steps']} 歩で戻る、最後のずれ {s['rest_error_px']} px")
    add('布の計算: 動いている間に裏返る四角形が無い', s['flipped_quads_max'] == 0, f"最大 {s['flipped_quads_max']} 個")
    return t


def draw_motion(rgba, res, sim, k=2.0):
    imgs, titles = [], []
    for name, pick in (('元の形', lambda o: 0), ('いちばん振れた時', lambda o: o['peak']), ('止めた後(最後)', lambda o: len(o['frames']) - 1)):
        img = preview.rgba_on_checker(rgba, 1, dim=0.45)
        img = img.resize((int(img.width * k), int(img.height * k)), Image.NEAREST)
        pad = int(sim['summary']['body_shift_px'] * k) + 10
        canvas = Image.new('RGBA', (img.width + pad, img.height), (0, 0, 0, 255)); canvas.paste(img, (0, 0))
        d = ImageDraw.Draw(canvas)
        for p, o in zip(res.panels, sim['panels']):
            t = pick(o)
            nr, nc = p.grid.shape[:2]
            g = o['frames'][t].reshape(nr, nc, 2) * k
            g0 = (p.grid + o['body'][t]) * k
            for a, b, *_ in p.links:
                d.line([tuple(g0[a]), tuple(g0[b])], fill=(110, 110, 110), width=1)
            for a, b, *_ in p.links:
                col = (255, 220, 0) if a[0] < p.fixed_rows and b[0] < p.fixed_rows else (120, 200, 255)
                d.line([tuple(g[a]), tuple(g[b])], fill=col, width=2)
            for e in (g[-1, 0], g[-1, -1]):
                d.ellipse((e[0] - 6, e[1] - 6, e[0] + 6, e[1] + 6), fill=(255, 40, 40), outline=(0, 0, 0))
        imgs.append(canvas); titles.append(name)
    D = sim['summary']['body_shift_px']
    titles = [titles[0], f'{titles[1]}(体は右へ動いている途中。下の絵は元の位置のまま)', f'{titles[2]}(体は右へ {D} px 動いた所)']
    im = preview.side_by_side(imgs, titles=titles)
    return preview.legend(im, [((110, 110, 110), '体と一緒に動かしただけの形(遅れなし)'), ((120, 200, 255), '布の計算の形'),
                               ((255, 220, 0), '肩の固定帯'), ((255, 40, 40), '左右の自由端')], y=24, size=12)[0]
