# -*- coding: utf-8 -*-
"""rig.json を Python で読んだ値・絵の選び方と、C#(LDRigAsset)の答えを比べる。rig_check.sh から呼ぶ。
  rig_compare.py write <問い.txt> <Python の答え.txt> <作業フォルダ> <rig.json>...
  rig_compare.py compare <問い.txt> <Python の答え.txt> <C# の答え.txt>"""
import sys, os, json, base64, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'ld'))
from rig import store as S

E = lambda s: base64.b64encode((s or '').encode('utf-8')).decode() + '.'
J = lambda a: E('|'.join(a)); B = lambda x: int(bool(x)); F = lambda v: repr(float(v or 0))


def dump(r):
    o = [['rig', E(r['name']), E(r['left']), r['image']['w'], r['image']['h'], F(r['measured'].get('armLength')), J(r['measured']['notes'])]]
    for b in r['bones']:
        q = ['bone', E(b['name']), E(b['parent']), *map(F, b['head'] + b['tail']), F(b['width']), B(b['estimated']), F(b['confidence']), B(b['inside']), B(b.get('flip')), E(b.get('how')), J(b['params'])]
        for k, h in b['human'].items(): q += [E(k), *map(F, b['limits'].get(k, [0, 0]) + h)]
        o.append(q)
    for p in r['params']: o.append(['param', E(p['id']), E(p['bone']), E(p['kind']), *map(F, [p['min'], p['max'], p['default'], *p['human']]), E(p.get('note'))])
    for p in r['parts']:
        o.append(['part', E(p['id']), E(p['bone']), J(p['bones']), p['order'], B(p['active']), E(p['method'])])
        for v in p['variants']:
            w = v.get('swap', {}); q = ['variant', E(v['key']), E(v['image']), *map(F, v['box']), B(v.get('flip')), E(w.get('name')), E(w.get('when')), B('from' in w), F(w.get('from')), F(w.get('fade')), F(-1 if v['fit'] is None else v['fit'])]
            for k, x in v['at'].items(): q += [E(k), F(x)]
            for k, x in v['anchors'].items(): q += [E(k), *map(F, x)]
            o.append(q)
    for m in r['missing']: o.append(['missing', *[E(m[k]) for k in ('id', 'title', 'why', 'now', 'share', 'priority')], J(m['params'])])
    return [' '.join(map(str, q)) for q in o]


def many(rnd):
    """向き・姿勢別の絵がそろった時の、にせの rig(選び方の確かめ用。今の素材にはまだ無い軸)"""
    def v(key, at=None, **sw): return dict(key=key, image=f'parts/x/{key}.png', at=at or {}, box=[1, 2, 3, 4], anchors={}, source=dict(kind='added'), fit=None, **({'swap': sw} if sw else {}))
    P = lambda i, m, vs: dict(id=i, bone='Head', bones=['Head'], order=1, active=True, method=m, variants=vs)
    parts = [P('face_base', 'keyform', [v('front'), v('yaw=30', {'ParamAngleX': 30}), v('yaw=-30', {'ParamAngleX': -30}), v('yaw=60', {'ParamAngleX': 60}), v('pitch=15', {'ParamAngleY': 15}), v('yaw=30,pitch=15', {'ParamAngleX': 30, 'ParamAngleY': 15})]),
             P('arm_L', 'hinge', [v('front'), v('shoulderAbd=90', {'RightShoulderAbd': 90}), v('shoulderAbd=45', {'RightShoulderAbd': 45}), v('shoulderAbd=-30', {'RightShoulderAbd': -30})]),
             P('hand_L', 'swap', [v('front', name='original'), v('hand=rest', name='rest'), v('hand=thin', name='thin')]),
             P('arm_R', 'hinge', [v('shoulderAbd=90', {'LeftShoulderAbd': 90}), v('shoulderAbd=45', {'LeftShoulderAbd': 45})]), P('hat', 'keyform', [v('yaw=30', {'ParamAngleX': 30}), v('yaw=15', {'ParamAngleX': 15}), v('yaw=30,pitch=15', {'ParamAngleX': 30, 'ParamAngleY': 15})])]   # 下の2つは front が無い部品
    for p in parts: S._switch_points(p)
    r = dict(schema=1, name='見本\n"引用" \\ と改行', left='character', image=dict(w=10, h=20), measured=dict(body=None, fit=None, notes=['タブ\tと全角　']), bones=[], params=[], parts=parts, missing=[])
    q = []
    for _ in range(400): q.append(('face_base', {'ParamAngleX': round(rnd.uniform(-70, 70), 3), 'ParamAngleY': round(rnd.uniform(-20, 30), 3)}))
    for x in (-70, -30, -15, 0, 15, 30, 45, 60, 61): q.append(('face_base', {'ParamAngleX': x}))
    for _ in range(300): q.append(('arm_L', {'RightShoulderAbd': round(rnd.uniform(-40, 110), 3)}))
    for x in (-15, -14.99, 0, 22.5, 22.49, 67.5, 67.49, 90): q.append(('arm_L', {'RightShoulderAbd': x}))
    for x in (0, 10, 22.5, 50, 70, -20): q.append(('arm_R', {'LeftShoulderAbd': x})); q.append(('hat', {'ParamAngleX': x})); q.append(('hat', {'ParamAngleY': x}))
    for n in ('rest', 'thin', 'original', '無い名前'): q.append(('hand_L', {'hand': n}))
    return r, q


if sys.argv[1] == 'write':
    qf, pf, w, rigs = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]; Q = []; A = []; rnd = random.Random(1)
    def ask(path, r, picks):
        Q.append(f'rig\t{path}'); A.extend(dump(r))
        for pid, val in picks:
            Q.append(f'pick\t{pid}\t' + ','.join(f'{k}:{x}' if isinstance(x, str) else f'{k}={x!r}' for k, x in val.items())); p = next(p for p in r['parts'] if p['id'] == pid)
            A.append(' '.join(['pick'] + [f'{E(k)} {F(t)}' for k, t in S.pick(p, val)]))
        for p in r['params']:
            for x in (p['human'][0] - 5, 0.5, p['human'][1] + 5): Q.append(f'clamp\t{p["id"]}\t{x!r}'); A.append('clamp ' + F(min(max(x, p['min']), p['max'])))
    for f in rigs:
        r = S.jload(f); picks = []
        for p in r['parts']:
            picks.append((p['id'], {}))
            for a in sorted({a for v in p['variants'] for a in v['at']}): picks += [(p['id'], {a: round(rnd.uniform(-90, 90), 2)}) for _ in range(5)]
            for v in p['variants']:
                if v.get('swap', {}).get('name'): picks.append((p['id'], {'mouth' if p['id'] == 'mouth' else 'hand': v['swap']['name']}))
        ask(f, r, picks)
    r, q = many(rnd); S.jsave(r, os.path.join(w, 'many.json')); ask(os.path.join(w, 'many.json'), r, q)
    good = json.dumps(r, ensure_ascii=False)
    for i, s in enumerate((good[:-5], good.replace('"schema": 1', '"schema": 2'), good + ' x', '[]', '')):    # 壊れた rig.json は、黙って空にせず止まる
        f = os.path.join(w, f'bad{i}.json'); open(f, 'w', encoding='utf-8').write(s); Q.append(f'bad\t{f}'); A.append('bad ' + E('止まった'))
    open(qf, 'w', encoding='utf-8').write('\n'.join(Q) + '\n'); open(pf, 'w', encoding='utf-8').write('\n'.join(A) + '\n')
else:
    P, C = (open(f, encoding='utf-8').read().strip().split('\n') for f in sys.argv[3:5]); bad = []; n = 0; worst = 0; cnt = {}
    if len(P) != len(C): bad.append(f'行の数が違う: Python {len(P)}、C# {len(C)}')
    for p, c in zip(P, C):
        a, b = p.split(' '), c.split(' '); cnt[a[0]] = cnt.get(a[0], 0) + 1; ok = len(a) == len(b)
        for x, y in zip(a, b):
            n += 1
            if x == y: continue
            try: d = abs(float(x) - float(y))
            except ValueError: ok = False; continue
            worst = max(worst, d); ok &= d <= 1e-3
        if not ok: bad.append(f'{p[:200]}\n     C#: {c[:200]}')
    print('   比べた物: ' + '、'.join(f'{dict(rig="rig.json", bone="骨", param="パラメータ", part="部品", variant="絵", missing="足りない素材", pick="絵の選び方", clamp="範囲で止める", bad="壊れた rig.json").get(k, k)} {v}' for k, v in cnt.items()))
    print(f'   値 {n} 個、違い {len(bad)} 件、数の差の最大 {worst:.6f}'); print('\n'.join('   ' + x for x in bad[:10])); print('   合格' if not bad else '   不合格'); sys.exit(1 if bad else 0)
