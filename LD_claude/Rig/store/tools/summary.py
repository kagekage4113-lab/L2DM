# -*- coding: utf-8 -*-
"""chars の全員の rig.json から、足りない素材_全キャラ.md と 測定の答え合わせ.md を作る。  python LD_claude/Rig/store/tools/summary.py
先に全員へ python ld.py rig を通しておく。"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.dirname(HERE); R = os.path.abspath(os.path.join(D, '..', '..', '..')); sys.path.insert(0, os.path.join(R, 'ld'))
from rig import store as S
J = {}
for c in sorted(os.listdir(os.path.join(R, 'chars'))):
    p = os.path.join(R, 'chars', c, 'rig', 'rig.json')
    if os.path.exists(p): J[c] = S.jload(p)
T = S.jload(os.path.join(D, '目視の目安.json'))
w = lambda n, L: open(os.path.join(D, n), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')

# ---- 足りない素材
by = {}
for c, r in J.items():
    for m in r['missing']: by.setdefault(m['id'], []).append((c, m))
one = [i for i in by if i.startswith('L1')]; order = {'高': 0, '中': 1, '低': 2}
def line(i):
    v = by[i]; m = v[0][1]; hi = min((x[1]['priority'] for x in v), key=order.get); return hi, f'| {i} | {m["title"]} | {m["why"].split("。")[0]} | {hi} | {len(v)}体 | {m["share"]} |'
head = ['| 番号 | 素材 | 何のため | 急ぎ | 足りないキャラ | 使い回し |', '|---|---|---|---|---:|---|']
L = ['# 足りない素材（全キャラ）', '', '`tools/summary.py` が各キャラの rig.json から作る。番号は 設計.md 7章。キャラごとの一覧は `chars/<名前>/rig/report.md`。', '',
     '**頼む範囲（設計 7章）: 腰・股・お尻・胸など、服の下になる体は描かせない。** 脚は太ももの付け根のすぐ下から、腕は袖の付け根から。付け根は丸い端にして服の下へ差し込む。添付する絵も、その範囲だけを残して他を緑にする。脚の依頼文は `LD_claude/Rig/依頼/脚_L11_L12.md`。', '',
     '## 1. 1組そろえば全キャラで使える物（先に集めると一番効く）', '', *head, *[line(i)[1] for i in sorted(one, key=lambda i: order[line(i)[0]])], '',
     '## 2. キャラごとに要る物', '', '全員分を一度に集める必要は無い。動かしたいキャラの分だけでよい。左右がほぼ同じキャラは片側だけ頼み、反対は反転で足りる。', '', *head,
     *[line(i)[1] for i in sorted((i for i in by if i not in one), key=lambda i: (order[line(i)[0]], i))], '', '## 3. キャラ別', '', '| キャラ | 足りない素材 | 注意 |', '|---|---|---|']
L += [f'| {c} | {"、".join(m["id"] for m in r["missing"]) or "なし"} | {"<br>".join(r["measured"]["notes"])} |' for c, r in J.items()]
w('足りない素材_全キャラ.md', L)

# ---- 目視の目安との差(腕の長さの%)
K = dict(S=('UpperArm', '肩'), E=('LowerArm', '肘'), W=('Hand', '手首'), H=('UpperLeg', '股関節'), K=('LowerLeg', '膝'), A=('Foot', '足首')); al = {}; rows = []
for c, r in J.items():
    if c not in T or not r['bones']: continue
    B = {b['name']: b for b in r['bones']}; A = r['measured']['armLength']; row = []
    for k, (n, _) in K.items():
        q = []
        for s in 'LR':
            g = T[c]['scr_' + s].get(k)
            if g: q.append(float(np.hypot(*(np.array(B[S.SIDE[s] + n]['head']) - g))) / A * 100)
        al.setdefault(k, []).extend(q); row.append(' / '.join(f'{x:.0f}' + ('!' if x > 10 else '') for x in q) or '絵の外')
    rows.append(f'| {c} | {A:.0f} | ' + ' | '.join(row) + ' |')
w('測定の答え合わせ.md', ['# 自動で測った関節と、目で置いた目安の差', '', '`tools/summary.py` が作る。数字は差の距離が腕の長さ（肩→肘→手首）の何%か（画面の左 / 右）。`!` は10%を超えた所。',
  '目安（`目視の目安.json`）は Claude が立ち絵を見て置いた点で、正解ではない。スカートの中の股関節は、目安の方も当て推量。', '', '| キャラ | 腕の長さ px | ' + ' | '.join(v[1] for v in K.values()) + ' |', '|---|---:|' + '---|' * len(K), *rows,
  '| **まん中の値** | | ' + ' | '.join(f'**{np.median(al[k]):.1f}**' for k in K) + ' |', '| **最大** | | ' + ' | '.join(f'**{max(al[k]):.1f}**' for k in K) + ' |'])
print('書いた:', len(J), '体')
