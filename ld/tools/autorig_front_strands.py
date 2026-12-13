"""ID 12: 前髪の束のすべてに、一つずつ接合域を求めて適用し、束ごとの動きの値を絵の性質だけから決める。

使い方(L2DM のルートで):
  python ld/tools/autorig_front_strands.py --char Reimu --out work/rig-tests/12-Reimu-front

束は rough_layout の中の「hair_front_<番号>」(LD の分け方が付ける名前)を全部使う。値は名前や番号では決めない。
確かめること:
  ・同じ入力なら毎回まったく同じ結果(乱数なし)
  ・束の順番や名前を入れ替えても、束ごとの値が変わらない
  ・絵全体を 2 倍にしても値がほぼ同じ(大きさに依らない)
  ・左右反転すると、遅れと位相が左右反転する
  ・束どうしが一斉に板のように動かない(先の角度の山の時刻・角度の差)
  ・それぞれの束の固定域(土台と重なる所)は、曲げても動かない
出力: angles.png(束ごとの先の角度の時間変化)、frames.png(生え際の連続図)、metrics.json、report.md
"""
import argparse
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from autorig import preview  # noqa: E402
from autorig import strand_motion as smo  # noqa: E402
from autorig.parts import front_hair as fh  # noqa: E402
from autorig.source import project_root  # noqa: E402

STRAND_RE = re.compile(r'^hair_front_\d+$')
# 値を決めるコードに出てはいけない語(キャラ名、束の番号、乱数)。土台の名前 hair_front_base は警告文にだけ出るので対象外
BANNED = (r'Reimu', r'Sanae', r'Marisa', r'Mokou', r'Meiling', r'Alice', r'Openeko', r'hair_front_\d', r'random', r'shuffle')


def code_without_docs(path):
    """説明文(docstring)とコメントを除いたコード。説明文の中の例の名前で試験が落ちないようにする。"""
    import ast
    tree = ast.parse(open(path, encoding='utf-8').read())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body and \
                isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], 'value', None), ast.Constant) \
                and isinstance(node.body[0].value.value, str):
            node.body = node.body[1:] or [ast.Pass()]
    return ast.unparse(tree)


COLORS = [(255, 90, 90), (90, 200, 255), (120, 230, 120), (255, 200, 60), (220, 120, 255), (255, 150, 200), (160, 160, 255), (200, 255, 160)]


def load_layer(root, char, name):
    p = os.path.join(root, 'chars', char, 'out', 'layers', name + '.png')
    return np.asarray(Image.open(p).convert('RGBA')) if os.path.exists(p) else None


def bbox(mask):
    ys, xs = np.nonzero(mask)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def analyze_all(strands, base_a, face_a, rules):
    """strands: [(名前, アルファ)]。返す: 名前 → (junction, facts, motion)。名前は記録用。"""
    if base_a is not None and (base_a > 25).any():
        hx0, _, hx1, _ = bbox(base_a > 25)
    else:  # 土台が無いときは、束をまとめた横幅を頭の幅とみなす
        allm = np.any([a > 25 for _, a in strands], axis=0); hx0, _, hx1, _ = bbox(allm)
    fy = bbox(face_a > 25) if face_a is not None else None
    face_h = (fy[3] - fy[1]) if fy else float(strands[0][1].shape[0]) * 0.25
    out = {}
    for name, a in strands:
        j = fh.junction(a, base_a)
        f = smo.facts_from_masks(name, a > 25, j, face_h, hx0, hx1)
        out[name] = (j, f, smo.motion_from_facts(f, rules))
    return out


def peak_time(t, th, after=0.2):
    sel = t >= after
    i = int(np.argmax(np.abs(th[sel])))
    return float(t[sel][i]), float(th[sel][i])


def lag_ms(t, a, b, max_s=0.3):
    """二つの束の動きの時間のずれ(相互相関がいちばん高くなるずらし幅)。山の時刻をそのまま比べると、
    ほぼ同じ高さの山が二つあるときに別の山を拾ってしまうので、この測り方にする。"""
    dt = t[1] - t[0]; n = int(round(max_s / dt))
    a = a - a.mean(); b = b - b.mean(); best = (-np.inf, 0)
    for s_ in range(-n, n + 1):
        x, y = (a[s_:], b[:len(b) - s_]) if s_ >= 0 else (a[:s_], b[-s_:])
        c = float(np.dot(x, y))
        if c > best[0]:
            best = (c, s_)
    return round(abs(best[1]) * dt * 1000, 1)


def plot(series, t, head, title, w=760, h=300):
    img = Image.new('RGB', (w, h + 30), (16, 16, 20)); d = ImageDraw.Draw(img)
    f = preview.font(13); d.text((8, 6), title, fill=(230, 230, 230), font=f)
    allv = np.concatenate([s for _, s, _ in series] + [head])
    lo, hi = float(allv.min()) - 0.5, float(allv.max()) + 0.5
    X = lambda tt: 40 + (w - 50) * tt / t[-1]
    Y = lambda v: 30 + (h - 20) * (hi - v) / (hi - lo)
    d.line([(40, Y(0)), (w - 10, Y(0))], fill=(70, 70, 70))
    for k in range(int(t[-1]) + 1):
        d.text((X(k) - 4, h + 12), f'{k}s', fill=(150, 150, 150), font=f)
    d.line([(X(a), Y(b)) for a, b in zip(t, head)], fill=(140, 140, 140), width=1)
    for name, s, col in series:
        d.line([(X(a), Y(b)) for a, b in zip(t, s)], fill=col, width=2)
    return img


def main():
    ap = argparse.ArgumentParser(description='前髪の束ごとの動き(ID 12)')
    ap.add_argument('--char', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--root', default=None)
    a = ap.parse_args()
    root = a.root or project_root(); out = os.path.abspath(a.out)
    chars = os.path.abspath(os.path.join(root, 'chars'))
    if os.path.commonpath([out, chars]) == chars:
        sys.exit('出力先が chars/ の中です。別のフォルダを指定してください')
    os.makedirs(out, exist_ok=True)
    lay_dir = os.path.join(root, 'chars', a.char, 'out', 'layers')
    names = sorted(os.path.splitext(n)[0] for n in os.listdir(lay_dir) if STRAND_RE.match(os.path.splitext(n)[0]))
    if not names:
        sys.exit('hair_front_<番号> の束がありません')
    rgba = {n: load_layer(root, a.char, n) for n in names}
    base = load_layer(root, a.char, 'hair_front_base'); face = load_layer(root, a.char, 'face_base')
    base_a = None if base is None else base[..., 3]; face_a = None if face is None else face[..., 3]
    rules = smo.MotionRules()
    res = analyze_all([(n, rgba[n][..., 3]) for n in names], base_a, face_a, rules)
    t = None; sims = {}
    for n in names:
        t, th = smo.simulate(res[n][2]); sims[n] = th
    head = smo.head_angle(t)
    # 一斉に動く場合(全部の束が同じ値): 比べるため
    board_m = res[names[0]][2]
    board = {n: smo.simulate(smo.StrandMotion(n, board_m.freq_hz, board_m.gain, board_m.damping, 0.0, 0.0))[1] for n in names}

    def pairs(sim):
        rows = []
        for i in range(len(names)):
            for k in range(i + 1, len(names)):
                a_, b_ = sim[names[i]], sim[names[k]]
                rows.append(dict(a=names[i], b=names[k], peak_dt_ms=lag_ms(t, a_, b_),
                                 max_angle_diff_deg=round(float(np.max(np.abs(a_ - b_))), 3),
                                 corr=round(float(np.corrcoef(a_, b_)[0, 1]), 4)))
        return rows
    pr_new = pairs(sims); pr_board = pairs(board)
    not_board = all(p['peak_dt_ms'] >= 33 or p['max_angle_diff_deg'] >= 0.5 for p in pr_new)

    tests = []

    def add(name, ok, detail):
        tests.append(dict(name=name, ok=bool(ok), detail=detail))
    # 再現: もう一度まるごと計算
    res2 = analyze_all([(n, rgba[n][..., 3]) for n in names], base_a, face_a, rules)
    same = all(smo.as_dict(res2[n][2]) == smo.as_dict(res[n][2]) for n in names) and \
        all(np.array_equal(smo.simulate(res2[n][2])[1], sims[n]) for n in names)
    add('同じ入力なら毎回まったく同じ結果', same, '2 回目の値と角度の時間変化がビット単位で一致')
    # 順番と名前の入れ替え
    alias = {n: f'x{len(names) - i}' for i, n in enumerate(names)}
    res3 = analyze_all([(alias[n], rgba[n][..., 3]) for n in reversed(names)], base_a, face_a, rules)
    ok3 = all({k: v for k, v in smo.as_dict(res3[alias[n]][2]).items() if k != 'name'} ==
              {k: v for k, v in smo.as_dict(res[n][2]).items() if k != 'name'} for n in names)
    add('束の順番と名前を入れ替えても、束ごとの値が同じ', ok3, '名前を付け替え、逆順に処理して比較')
    # 2 倍
    up = lambda x: None if x is None else np.repeat(np.repeat(x, 2, 0), 2, 1)
    res4 = analyze_all([(n, up(rgba[n][..., 3])) for n in names], up(base_a), up(face_a), rules)
    rel = []
    for n in names:
        m1, m2 = res[n][2], res4[n][2]
        for k in ('freq_hz', 'gain', 'damping'):
            rel.append(abs(getattr(m1, k) - getattr(m2, k)) / max(1e-9, abs(getattr(m1, k))))
        rel.append(abs(m1.delay_s - m2.delay_s) / max(1e-9, rules.delay_max_s))
    add('絵全体を 2 倍にしても値がほぼ同じ', max(rel) < 0.03, f'値の差の最大 {max(rel) * 100:.2f}%(許容 3%)')
    # 左右反転
    fl = lambda x: None if x is None else x[:, ::-1].copy()
    res5 = analyze_all([(n, fl(rgba[n][..., 3])) for n in names], fl(base_a), fl(face_a), rules)
    dm = []
    for n in names:
        m1, m2 = res[n][2], res5[n][2]
        dm += [abs(m1.freq_hz - m2.freq_hz), abs(m1.damping - m2.damping), abs(m1.gain - m2.gain),
               abs((m1.delay_s + m2.delay_s) - rules.delay_max_s), abs(m1.idle_phase + m2.idle_phase)]
    add('左右反転: 速さ・大きさ・止まりやすさは同じ、遅れと位相は左右反転', max(dm) < 1e-6, f'差の最大 {max(dm):.2e}')
    add('束どうしが一斉に板のように動かない', not_board,
        '; '.join(f"{p['a']}-{p['b']}: 動きの時間のずれ {p['peak_dt_ms']} ms、角度の差 最大 {p['max_angle_diff_deg']}°" for p in pr_new))
    add('比べるため: 全部同じ値にすると一斉に動く(この試験は「板になる」ことを確かめる)',
        all(p['peak_dt_ms'] == 0 and p['max_angle_diff_deg'] < 1e-9 for p in pr_board), '全部同じ値の場合、差は 0')
    code = code_without_docs(smo.__file__) + code_without_docs(fh.__file__)
    found = [w for w in BANNED if re.search(w, code)]
    add('キャラ名・部品の番号・乱数で分けていない', not found, f"値を決めるコード(説明文とコメントを除く)中の該当語: {found or 'なし'}")
    # 固定域
    mv = []
    for n in names:
        j = res[n][0]
        amax = float(np.max(np.abs(sims[n])))
        f = fh.bend_field(j, amax, 'junction')
        ys, xs = np.nonzero(rgba[n][..., 3] >= 25)
        cols = np.arange(j.x0, j.x1) + 0.5
        fix = (ys + 0.5) <= np.interp(xs + 0.5, cols, j.strong)
        nx, ny = f(xs[fix] + 0.5, ys[fix] + 0.5)
        mv.append(float(np.max(np.hypot(nx - xs[fix] - 0.5, ny - ys[fix] - 0.5))) if fix.any() else 0.0)
    add('どの束も、固定域(土台と重なる所)は最大の曲げでも動かない', max(mv) == 0.0, f'固定域の最大移動 {max(mv)} px')

    # 図: 角度の時間変化
    ser_new = [(n, sims[n], COLORS[i % len(COLORS)]) for i, n in enumerate(names)]
    ser_b = [(n, board[n], COLORS[i % len(COLORS)]) for i, n in enumerate(names)]
    p1 = plot(ser_new, t, head * 0.1, '絵の性質から決めた値(灰色 = 頭の傾き ÷10)')
    p2 = plot(ser_b, t, head * 0.1, '比べるため: 全部同じ値(一斉に動く)')
    img = Image.new('RGB', (p1.width, p1.height + p2.height), (0, 0, 0)); img.paste(p1, (0, 0)); img.paste(p2, (0, p1.height))
    preview.legend(img, [(COLORS[i % len(COLORS)], f'{n}(長さ {res[n][1].length_rel:.2f}、太さ {res[n][1].width_ratio:.2f}、横 {res[n][1].x_rel:+.2f})')
                         for i, n in enumerate(names)], size=13)[0].save(os.path.join(out, 'angles.png'))

    # 図: 生え際の連続図(束ごとに、その時刻の角度で曲げる。頭そのものは回さない)
    H, W = base.shape[:2]
    lay = json.load(open(os.path.join(root, 'chars', a.char, 'out', 'unity', 'Layout', 'rough_layout.json'), encoding='utf-8')) \
        if os.path.exists(os.path.join(root, 'chars', a.char, 'out', 'unity', 'Layout', 'rough_layout.json')) else None
    order = [it['name'] for it in sorted(lay['items'], key=lambda it: it['order']) if it.get('active', True)] if lay else ['face_base', 'hair_front_base'] + names
    cache = {}
    x0 = min(res[n][0].x0 for n in names) - 12; x1 = max(res[n][0].x1 for n in names) + 12
    y0 = int(min(res[n][0].top.min() for n in names)) - 30; y1 = int(max(res[n][0].tip_y for n in names)) + 14
    frames = []
    for ts in (0.0, 0.30, 0.42, 0.55, 0.75):
        i = int(round(ts * 60))
        img = Image.new('RGBA', (W, H), (52, 52, 58, 255))
        for nm in order:
            if nm in names:
                j = res[nm][0]
                ys_, xs_ = np.nonzero(rgba[nm][..., 3] >= 10)
                bb = (max(0, xs_.min() - 24), max(0, ys_.min() - 24), min(W - 1, xs_.max() + 24), min(H - 1, ys_.max() + 24))
                L_ = fh.warp_rgba(rgba[nm], fh.bend_field(j, float(sims[nm][i]), 'junction'), bb) if ts > 0 else rgba[nm]
            else:
                if nm not in cache:
                    cache[nm] = load_layer(root, a.char, nm)
                L_ = cache[nm]
            if L_ is not None:
                img.alpha_composite(Image.fromarray(L_))
        z = img.crop((x0, y0, x1, y1)).resize(((x1 - x0) * 2, (y1 - y0) * 2), Image.LANCZOS).convert('RGB')
        frames.append((z, f'{ts:.2f} 秒' + ('' if ts == 0 else '  ' + '  '.join(f'{sims[n][i]:+.1f}°' for n in names))))
    preview.side_by_side([f for f, _ in frames], titles=[s for _, s in frames]).save(os.path.join(out, 'frames.png'))

    # 今の ld.py の決め方(番号順)との比較
    rig = json.load(open(os.path.join(root, 'chars', a.char, 'out', 'unity', 'Layout', 'ld_rig.json'), encoding='utf-8')) \
        if os.path.exists(os.path.join(root, 'chars', a.char, 'out', 'unity', 'Layout', 'ld_rig.json')) else {}
    cur = {h['name']: h for h in rig.get('hair', []) if h.get('name') in names}
    m = dict(char=a.char, strands=names, rules=smo.as_dict(rules),
             strands_detail={n: dict(facts=smo.as_dict(res[n][1]), motion=smo.as_dict(res[n][2]), junction=res[n][0].info,
                                     junction_status=res[n][0].status, junction_warnings=res[n][0].warnings,
                                     current_ld_rig=cur.get(n), peak=peak_time(t, sims[n])) for n in names},
             pairs=pr_new, pairs_board=pr_board, tests=tests, all_tests_ok=all(x['ok'] for x in tests))
    with open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=float)
    L = [f'# ID 12 前髪の束ごとの動き: {a.char}({len(names)} 束)\n',
         '| 束 | 動く長さ(顔の高さ比) | 太さ比 | 横の位置 | 揺れの速さ Hz | 大きさ | 止まりやすさ | 遅れ ms | 待機の位相 | 固定域 | 今の ld_rig(phase) |',
         '|---|---|---|---|---|---|---|---|---|---|---|']
    for n in names:
        fa, mo, j = res[n][1], res[n][2], res[n][0]
        c = cur.get(n)
        L.append(f"| {n} | {fa.length_rel:.3f} | {fa.width_ratio:.2f} | {fa.x_rel:+.2f} | {mo.freq_hz:.2f} | {mo.gain:.2f} | {mo.damping:.2f} | "
                 f"{mo.delay_s * 1000:.0f} | {mo.idle_phase:+.2f} | {j.info['fixed_px_median']:.0f} px({j.info['fixed_ratio'] * 100:.0f}%) | "
                 f"{c.get('phase') if c else '-'}(番号順) |")
    L.append('\n束の組ごとの差(頭を 10° 傾けて戻したとき):\n')
    for p in pr_new:
        L.append(f"- {p['a']} と {p['b']}: 動きの時間のずれ {p['peak_dt_ms']} ms、角度の差 最大 {p['max_angle_diff_deg']}°、相関 {p['corr']}")
    L.append('\n## 試験\n')
    for x in tests:
        L.append(f"- {'合格' if x['ok'] else '不合格'}: {x['name']}({x['detail']})")
    L.append('\n図: angles.png(先の角度の時間変化)、frames.png(生え際の連続図。頭は回さず、束だけ曲げた見た目)')
    L.append('\n注意: 角度の時間変化は、比べるための簡単な模型(減衰振動)で出した。Unity の OpenekoHair の揺れそのものではない。')
    with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
