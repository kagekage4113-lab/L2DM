"""根元が一つで下で房に分かれる部品の枝と、枝ごとの重みを確かめる(ロードマップ ID 13〜15)。

使い方(L2DM のルートで):
  python ld/tools/autorig_branches.py --char <キャラ> --part <部品名> --out work/rig-tests/branches
出力: branches.png(枝ごとに色分け)、weights.png(枝ごとの重み)、pull.png(一本だけ引いた形)、metrics.json、report.md。
キャラ名や部品名で処理は変えない。試験は、どの部品にもそのまま使える形の性質だけを見る。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from autorig.mask import PartError  # noqa: E402
from autorig.parts import branches as B  # noqa: E402
from autorig.source import load_part, project_root  # noqa: E402
from autorig import preview  # noqa: E402

PALETTE = [(230, 60, 60), (60, 140, 240), (250, 190, 30), (40, 190, 90), (190, 80, 220), (20, 200, 210),
           (250, 120, 30), (120, 120, 255), (160, 220, 40), (240, 90, 160), (100, 70, 40), (0, 120, 120)]


def color(i):
    return PALETTE[i % len(PALETTE)]


def to_rgba(alpha):
    a = np.asarray(alpha, np.uint8)
    return np.dstack([np.full(a.shape, 200, np.uint8)] * 3 + [a])


def checker(w, h, s=8):
    yy, xx = np.mgrid[0:h, 0:w]
    v = np.where(((yy // s) + (xx // s)) % 2 == 0, 90, 120).astype(np.uint8)
    return Image.fromarray(np.dstack([v, v, v, np.full_like(v, 255)]), 'RGBA')


def draw_branches(rgba, res, scale=2):
    h, w = rgba.shape[:2]
    bg = checker(w, h); bg.alpha_composite(Image.fromarray(rgba, 'RGBA'))
    im = bg.resize((w * scale, h * scale), Image.NEAREST); d = ImageDraw.Draw(im)
    for b in res.branches:
        c = color(b.index)
        pts = [tuple(p * scale) for p in b.path]
        d.line(pts, fill=(255, 255, 255), width=2)
        k = int(np.searchsorted(b.s, b.own_from))
        d.line(pts[k:], fill=c, width=5)
        x, y = b.path[k] * scale; d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(255, 255, 255), width=2)
        tx, ty = np.array(b.tip) * scale
        d.ellipse([tx - 6, ty - 6, tx + 6, ty + 6], fill=c, outline=(0, 0, 0))
        d.text((tx + 8, ty - 8), str(b.index), fill=(255, 255, 255))
    for dr in res.dropped:
        tx, ty = np.array(dr['tip']) * scale
        d.line([tx - 6, ty - 6, tx + 6, ty + 6], fill=(255, 0, 0), width=3); d.line([tx - 6, ty + 6, tx + 6, ty - 6], fill=(255, 0, 0), width=3)
    return im


def draw_weights(rgba, res, w):
    h, wd = rgba.shape[:2]
    col = np.zeros((h, wd, 3))
    for b in res.branches:
        col += w[b.index][..., None] * np.array(color(b.index))[None, None]
    a = rgba[..., 3]
    out = np.dstack([col.clip(0, 255).astype(np.uint8), a])
    bg = checker(wd, h); bg.alpha_composite(Image.fromarray(out, 'RGBA'))
    return bg.resize((wd * 2, h * 2), Image.NEAREST)


def warp(rgba, disp):
    """各画素を disp だけ動かした絵(前に動かす: 近い方の画素で埋める簡単な方式。確認用)。"""
    h, w = rgba.shape[:2]
    out = np.zeros_like(rgba)
    ys, xs = np.nonzero(rgba[..., 3] > 0)
    ty = np.clip(np.round(ys + disp[ys, xs, 1]).astype(int), 0, h - 1); tx = np.clip(np.round(xs + disp[ys, xs, 0]).astype(int), 0, w - 1)
    out[ty, tx] = rgba[ys, xs]
    return out


def pull_metrics(res, w, mask, k, vec):
    """枝 k を引いたときの数字。
    other_tip_max: ほかの枝の芯(毛先側の半分)の動きの最大(引いた量に対する割合)。
    other_body_mean: ほかの枝の体(その枝の重みが一番大きい画素、毛先側の半分)の平均の動き。房どうしが触れていると大きくなる。
    joint_jump: 根元と分かれ目のまわり(根元から、分かれ目より枝の太さ 1 本分先まで)で、隣り合う画素の動きの差の最大。
    any_jump: 部品全体で、隣り合う画素の動きの差の最大。"""
    disp = B.pull(res, w, k, vec)
    v = float(np.hypot(*vec))
    G = res.geo
    b = res.branches[k]
    g0 = float(G[b.own_px[0, 0], b.own_px[0, 1]])
    other, body = [], []
    top = np.argmax(w, 0)
    for o in res.branches:
        if o.index == k:
            continue
        op = o.own_px[len(o.own_px) // 2:]
        other.append(float(np.max(np.hypot(*disp[op[:, 0], op[:, 1]].T))) / v)
        go = float(G[o.own_px[0, 0], o.own_px[0, 1]]); gt = float(G[o.own_px[-1, 0], o.own_px[-1, 1]])
        sel = mask & (top == o.index) & (G >= 0.5 * (go + gt))
        if sel.any():
            body.append(float(np.hypot(*disp[sel].T).mean()) / v)
    joint = mask & (G >= 0) & (G <= g0 + max(2.0, b.width_at_split))
    jj, ja = 0.0, 0.0
    H, W = mask.shape
    for dy, dx in ((0, 1), (1, 0)):
        a_ = mask[:H - dy, :W - dx] & mask[dy:, dx:]
        dd = np.hypot(*(disp[dy:, dx:] - disp[:H - dy, :W - dx]).transpose(2, 0, 1))
        if a_.any():
            ja = max(ja, float(dd[a_].max()))
            jt = a_ & (joint[:H - dy, :W - dx] | joint[dy:, dx:])
            if jt.any():
                jj = max(jj, float(dd[jt].max()))
    own = max(1.0, b.length - b.own_from)
    return disp, dict(branch=k, other_tip_max=round(max(other) if other else 0.0, 4),
                      other_body_mean=round(max(body) if body else 0.0, 4),
                      joint_jump_per_pull=round(jj / v, 4), any_jump_per_pull=round(ja / v, 4),
                      even_stretch_step=round(1.0 / own, 4))


def run_tests(alpha, res, w):
    tests = []
    add = lambda n, ok, d: tests.append(dict(name=n, ok=bool(ok), detail=d))
    m = alpha.astype(np.float32) / 255.0 > res.threshold
    tot = w.sum(0)
    add('重みは絵の上で合計 1、外で 0、負にならない', np.allclose(tot[m], 1.0, atol=1e-6) and np.all(tot[~m] == 0) and w.min() >= 0,
        f'合計の最小 {tot[m].min():.6f}・最大 {tot[m].max():.6f}')
    r2 = B.analyze(alpha)
    add('同じ入力で毎回同じ枝', len(r2.branches) == len(res.branches) and all(np.allclose(a.path, b.path) for a, b in zip(r2.branches, res.branches)), f'{len(r2.branches)} 本')
    H, W = alpha.shape
    G = res.geo
    tol = max(3.0, 0.01 * H)
    def matched(tips_a, tips_b, t):
        return [min((np.hypot(p[0] - q[0], p[1] - q[1]) for q in tips_b), default=np.inf) <= t for p in tips_a]
    rm = B.analyze(alpha[:, ::-1].copy())
    tips = [(W - b.tip[0], b.tip[1]) for b in rm.branches]
    base = [b.tip for b in res.branches]
    ok_a = matched(base, tips, tol); ok_b = matched(tips, base, tol)
    # 合わない毛先が、元の絵で同じくらい長い(根元からの道のりの差が 2% 以内)別の毛先なら、同点の選び方の違い
    def tie(p):
        x, y = int(min(p[0], W - 1)), int(min(p[1], H - 1))
        near = G[max(0, y - 3):y + 4, max(0, x - 3):x + 4]
        gmax = max(float(G[int(min(b.tip[1], H - 1)), int(min(b.tip[0], W - 1))]) for b in res.branches)
        return near.size > 0 and float(near.max()) >= 0.98 * gmax
    ties = [p for p, o in zip(tips, ok_b) if not o and tie(p)]
    nbad = sum(not o for o in ok_b)
    mir_ok = len(rm.branches) == len(res.branches) and (nbad == 0 or len(ties) == nbad)
    add(f'左右反転: 同じ数の枝、毛先は {tol:.0f} px 以内(部品の高さの 1% か 3 px の大きい方)', mir_ok,
        f'{len(rm.branches)} 本 / {len(res.branches)} 本、合わない毛先 {sum(not o for o in ok_a)} 本'
        + (f'(同じくらい長い毛先が二つあり、どちらを幹に選ぶかの同点の違い)' if ties and not all(ok_a) else ''))
    big = np.kron(alpha, np.ones((2, 2), np.uint8))
    rb = B.analyze(big)
    t1 = [b.tip for b in res.branches]; t2 = [(b.tip[0] / 2, b.tip[1] / 2) for b in rb.branches]
    c1 = [b for b, o in zip(res.branches, matched(t1, t2, tol)) if b.margin >= 1.25 and not o]
    c2 = [b for b, o in zip(rb.branches, matched(t2, t1, tol)) if b.margin >= 1.25 and not o]
    add('2 倍に拡大: 境目からはっきり離れた枝(境目の 1.25 倍以上)は、もう一方の大きさでも枝として見つかる', not c1 and not c2,
        f'{len(rb.branches)} 本 / {len(res.branches)} 本、片方にしか無いはっきりした枝 {len(c1) + len(c2)} 本')
    # 一本ずつ引く(引く量は、その枝だけの長さの 2 割)
    pm = []
    for b in res.branches:
        vec = (0.2 * (b.length - b.own_from), 0.0)
        _, pmi = pull_metrics(res, w, m, b.index, vec)
        pm.append(pmi)
    worst_other = max((p['other_tip_max'] for p in pm), default=0.0)
    add('一本だけ引く: ほかの枝の芯(毛先側の半分)の動きは引いた量の 5% 未満', worst_other < 0.05, f'最大 {worst_other*100:.2f}%')
    # 根元と分かれ目: 枝を均等に伸ばしたときでも、隣り合う画素は「引いた量 ÷ その枝だけの長さ」ずつずれる(裂け目ではない)。
    # その 2 倍か、引いた量の 5% の大きい方を超える差を裂け目とみなす
    bad = [p for p in pm if p['joint_jump_per_pull'] >= max(0.05, 2.0 * p['even_stretch_step'])]
    wj = max((p['joint_jump_per_pull'] / max(0.05, 2.0 * p['even_stretch_step']) for p in pm), default=0.0)
    add('一本だけ引く: 根元と分かれ目のまわりに裂け目が無い', not bad,
        f'限度に対して最大 {wj:.2f} 倍' + (f'(枝 {[p["branch"] for p in bad]})' if bad else ''))
    wa = max((p['any_jump_per_pull'] for p in pm), default=0.0)
    add('一本だけ引く: 部品のどこにも、はっきり割れる所が無い(隣り合う画素の動きの差が、引いた量の 25% 未満)', wa < 0.25, f'最大 {wa*100:.2f}%')
    # 手で塗った重みはそのまま残る
    K = len(res.branches)
    if K >= 2:
        ov = np.zeros_like(w); ys, xs = np.nonzero(m)
        sel = (ys % 7 == 0) & (xs % 5 == 0)
        ov[0, ys[sel], xs[sel]] = 0.25; ov[1, ys[sel], xs[sel]] = 0.75
        w2 = B.weights(alpha, res, override=ov)
        ok = np.allclose(w2[0, ys[sel], xs[sel]], 0.25) and np.allclose(w2[1, ys[sel], xs[sel]], 0.75) and np.allclose(w2[:, ~m], 0)
        unp = m.copy(); unp[ys[sel], xs[sel]] = False
        add('手で塗った重みはそのまま残り、塗っていない所は変わらない', ok and np.allclose(w2[:, unp], w[:, unp]), f'塗った画素 {int(sel.sum())}')
    # 合成: 根元が一つで 3 本に分かれる形 → 3 本。2 本の短い割れ目(境目より短い)は枝にしない
    S = np.zeros((220, 160), np.uint8); S[0:80, 30:130] = 255
    for x0 in (30, 65, 100):
        S[80:210, x0:x0 + 30] = 255
    S[185:210, 108:114] = 0     # 3 本目の毛先にだけ短い割れ目(房の太さより短い)
    rs = B.analyze(S)
    add('合成: 3 本の房は 3 本の枝、毛先の短い割れ目は枝にしない', len(rs.branches) == 3, f'{len(rs.branches)} 本(捨てた候補 {rs.info["candidates"] - len(rs.branches)})')
    return tests, pm


def main():
    ap = argparse.ArgumentParser(description='枝分かれする部品の枝と重みの試験')
    ap.add_argument('--char', required=True); ap.add_argument('--part', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threshold', type=float, default=0.1); ap.add_argument('--min-branch', type=float, default=0.12)
    ap.add_argument('--root', default=None)
    a = ap.parse_args(); root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    try:
        pin = load_part(a.char, a.part, root, need_layer=False)
        res = B.analyze(pin.part_alpha, a.threshold, min_branch=a.min_branch)
    except PartError as e:
        sys.exit(f'エラー: {e}')
    rgba = np.asarray(Image.open(pin.part_png).convert('RGBA'))
    w = B.weights(pin.part_alpha, res)
    m = pin.part_alpha.astype(np.float32) / 255.0 > res.threshold
    draw_branches(rgba, res).save(os.path.join(out, 'branches.png'))
    draw_weights(rgba, res, w).save(os.path.join(out, 'weights.png'))
    tests, pm = run_tests(pin.part_alpha, res, w)
    figs = []
    for b in res.branches[:4]:
        disp, _ = pull_metrics(res, w, m, b.index, (0.2 * (b.length - b.own_from), 0.0))
        figs.append(Image.fromarray(warp(rgba, disp), 'RGBA'))
    if figs:
        preview.side_by_side([Image.fromarray(rgba, 'RGBA')] + figs,
                             titles=['元'] + [f'枝 {b.index} だけ右へ引く' for b in res.branches[:4]]).save(os.path.join(out, 'pull.png'))
    mtx = dict(char=a.char, part=a.part, status=res.status, warnings=res.warnings, info=res.info, pull=pm, tests=tests,
               all_tests_ok=all(t['ok'] for t in tests))
    json.dump(mtx, open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    L = [f'# 枝分かれ {a.char} / {a.part}\n', f'判定: **{res.status}**  枝 {len(res.branches)} 本(この枝だけの長さが {res.info["limit_px"]} px 以上)\n',
         '| 枝 | 毛先 (x, y) | 全体の長さ | 分かれ目 | この枝だけ | 境目の何倍 | 絵の中 |', '|---|---|---|---|---|---|---|']
    for b in res.info['branches']:
        L.append(f"| {b['index']} | {b['tip']} | {b['length']} | {b['own_from']} | {b['own_length']} | {b['margin']} | {b['inside_ratio']*100:.1f}% |")
    if res.dropped:
        L.append('\n境目に近い長さで捨てた候補: ' + ', '.join(f"{d['tip']}({d['own_length']} px、{d['margin']} 倍)" for d in res.dropped))
    L.append('\n## 気になる点\n'); L += [f'- {x}' for x in res.warnings] or ['- なし']
    L.append('\n## 試験\n'); L += [f"- {'合格' if t['ok'] else '不合格'}: {t['name']} ({t['detail']})" for t in tests]
    open(os.path.join(out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n'); print('\n'.join(L))


if __name__ == '__main__':
    main()
