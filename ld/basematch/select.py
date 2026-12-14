"""候補の採否。現行(current)を必ず候補に入れ、現行より悪くなる所が1つでもある候補は採らない。

判定は丸める前の値で行う。キャラ名による分岐は無い。
"""
MODES = ('current', 'compare', 'auto')      # それ以外の文字列は原型の ID(手動指定)
EPS_IOU = .005       # これ未満の改善は「同じ」とみなす(接戦は要確認にして現行のまま)
EPS_PX = 1.0
TOL = {'折れ角': 2, 'くねりpx': 4}   # 折れ角は度、くねりは px。これ以下の差は同じとみなす(画素の段で1〜2度ぶれる。太ももの自然な丸みは 4px まで)
TOL_IOU = .002      # 画素の丸めで動く量。これより小さい悪化は悪化とみなさない
TOL_PX = 1.5       # 最大ずれ・段差は 1.5px まで同じとみなす(縁の位置は整数の画素なので、両側で ±1px ずつぶれる)


def _zones(m):
    return {k: v for k, v in m['zones'].items() if isinstance(v, dict) and v.get('IoU') is not None}


def compare(cur, cand):
    """cand を cur と比べた結果: (悪くなった所の一覧, 良くなった量 IoU の合計, 平均ずれの改善 px)"""
    worse, gain, dpx = [], 0.0, 0.0
    zc, zn = _zones(cur), _zones(cand)
    for k, v in zc.items():
        w = zn.get(k)
        if w is None: worse.append(f'{k}: 測れない'); continue
        if w['IoU'] < v['IoU'] - TOL_IOU: worse.append(f"{k}: IoU {v['IoU']:.3f}→{w['IoU']:.3f}")
        if w['最大ずれpx'] > v['最大ずれpx'] + TOL_PX: worse.append(f"{k}: 最大ずれ {v['最大ずれpx']:.0f}→{w['最大ずれpx']:.0f}px")
        gain += w['IoU'] - v['IoU']; dpx += v.get('平均ずれpx', 0) - w.get('平均ずれpx', 0)
    for k in ('穴px', '突出px', '二重線px', 'はみ出しpx', '折れ角', 'くねりpx'):
        if cand['defects'].get(k, 0) > cur['defects'].get(k, 0) + TOL.get(k, 0):
            worse.append(f"{k} {cur['defects'].get(k, 0)}→{cand['defects'].get(k, 0)}")
    return worse, gain, dpx


def choose(results, mode='compare'):
    """results: [{id, zones, defects, deform, ok(作れたか), why}]。先頭は current。
    返り値: dict(採用=ID, 判定=自動採用/現行維持/要確認/比較のみ/対象外/手動指定, 理由, 候補ごとの判定)"""
    cur = results[0]; assert cur['id'] == 'current'
    rows, best = [], None
    if not _zones(cur):
        verdict = dict(判定='対象外', 採用='current', 理由='元絵で見える所が少なく測れない')
        return dict(verdict, 候補=[dict(id=r['id'], 判定='対象外') for r in results])
    for r in results[1:]:
        if not r.get('ok'): rows.append(dict(id=r['id'], 判定='作れない', 理由=r.get('why'))); continue
        worse, gain, dpx = compare(cur, r)
        if worse: rows.append(dict(id=r['id'], 判定='不合格', 理由=worse)); continue
        key = (-gain, -dpx, r.get('deform', 0), r['id'])
        rows.append(dict(id=r['id'], 判定='合格', IoUの改善=round(gain, 4), 平均ずれの改善px=round(dpx, 2)))
        if best is None or key < best[0]: best = (key, r, gain, dpx)
    if mode == 'current':
        v = dict(判定='現行維持', 採用='current', 理由='設定で現行のまま')
    elif mode not in MODES:                                     # 原型の ID を指定
        hit = [r for r in results if r['id'] == mode]
        if not hit or not hit[0].get('ok'):
            v = dict(判定='現行維持', 採用='current', 理由=f'指定の {mode} が作れない・見つからない')
        else:
            row = next((x for x in rows if x['id'] == mode), {})
            v = dict(判定='手動指定', 採用=mode, 理由='指定どおり', 警告=row.get('理由') if row.get('判定') != '合格' else None)
    elif best is None:
        v = dict(判定='現行維持', 採用='current', 理由='現行より良い候補が無い')
    else:
        _, r, gain, dpx = best
        if gain < EPS_IOU and dpx < EPS_PX:
            v = dict(判定='現行維持' if gain <= 0 and dpx <= 0 else '要確認', 採用='current', 理由=f'差が小さい(IoU +{gain:.4f}, 平均ずれ {dpx:+.2f}px)。現行のまま', 次点=r['id'])
        elif mode == 'auto':
            v = dict(判定='自動採用', 採用=r['id'], 理由=f'全ての範囲で現行以上(IoU +{gain:.4f}, 平均ずれ {dpx:+.2f}px)')
        else:
            v = dict(判定='比較のみ', 採用='current', 理由=f'{r["id"]} なら改善(IoU +{gain:.4f}, 平均ずれ {dpx:+.2f}px)。設定が比較のみなので現行のまま', 推薦=r['id'])
    return dict(v, 候補=rows)
