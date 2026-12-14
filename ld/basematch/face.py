"""顔の原型の選別。現行の作り方(face_from_original)を、原型ごとに同じ手順で動かして比べる。"""
import numpy as np
from . import registry, observe, score, select


def _measure(obs, fb, log):
    z = score.face_scores(obs, fb)
    zones = {k: v for k, v in z.items() if k != '全体'}
    dm = log.get('顔の土台と首', {})
    deform = float(dm.get('あごの線を伸ばした最大px', 0)) if isinstance(dm, dict) else 0.
    return dict(zones=zones, total=z.get('全体'), defects=score.holes_and_protrusion(obs, fb), deform=deform,
                scale=dm.get('横の倍率') if isinstance(dm, dict) else None)


def run(build_one, ref_rgba, eyeL, eyeR, body_top, current, mode='compare', root=None, pose='front'):
    """build_one(base) -> (face_rgba, neck_rgba, log)。current = (face, neck, log)(今まで通りの結果)。
    pose: 当てる原型の向き(spec の basematch.facePose。既定 front)。向きの自動判別はまだ無いので、違う向きの原型は当てない。
    返り値: (face, neck, 報告)。作れない・測れない時は current を返す。"""
    obs = observe.face_observation(ref_rgba, eyeL, eyeR, body_top)
    bases, rejected = registry.load_all('face', root)
    results = [dict(id='current', ok=True, **_measure(obs, current[0], current[2]))]
    made = {'current': current}
    for b in bases:
        if b['pose'] != pose:             # 向きの判別ができるまでは、指定の向き(既定 正面)の原型だけを当てる
            results.append(dict(id=b['id'], ok=False, why=f"向き {b['pose']} は当てない(この組み立ての向きは {pose}。斜め顔の自動判別はまだ無い)")); continue
        try:
            fb, nk, lg = build_one(b)
            results.append(dict(id=b['id'], ok=True, **_measure(obs, fb, lg))); made[b['id']] = (fb, nk, lg)
        except Exception as e:
            results.append(dict(id=b['id'], ok=False, why=f'{type(e).__name__}: {e}'))
    v = select.choose(results, mode)
    pick = made.get(v['採用'], current)
    rep = dict(モード=mode, 向き=pose, 観測した列=len(obs['jaw']), 外した原型=rejected, 結果=v,
               採点={r['id']: {k: r.get(k) for k in ('zones', 'total', 'defects', 'deform', 'scale', 'why') if r.get(k) is not None} for r in results})
    rep['_層'] = {i: m[0] for i, m in made.items()}      # 比較画像用(保存する側で取り出す。JSON には入れない)
    return pick[0], pick[1], rep
