#!/usr/bin/env python3
"""rig_player_check.sh 用: rig_player_run の dump 2つ(部品を付けていない場面・付けた場面)を比べる。
  python3 rig_player_compare.py <なし.txt> <付けた.txt> <exact|settle>
  exact: 書き出したすべてのコマで、1文字も違わないこと。  settle: 動かしてから切った後(最後のコマ)に、部品の並び・見え方・設定が同じで、数値の差が 0.001px 以下。"""
import re, sys
num = re.compile(r'-?\d+\.?\d*(?:E[-+]?\d+)?')


def read(f):
    d = {}
    for l in open(f, encoding='utf8'):
        if l.startswith('### '): k = int(l[4:]); d[k] = []
        else: d[k].append(l.rstrip('\n'))
    return d


a, b = read(sys.argv[1]), read(sys.argv[2]); bad = 0
if sys.argv[3] == 'exact':
    n = sum(x != y for k in a for x, y in zip(a[k], b[k])) + sum(len(a[k]) != len(b[k]) for k in a); lines = sum(len(v) for v in a.values())
    print(f'   切ったまま動かす: {len(a)} コマ・{lines} 行のうち、違う行 {n}  ' + ('合格(変化 0)' if n == 0 else '不合格')); bad = n
else:
    def drop(rows):
        """顔の向き(LDFaceTurn)が一度使った網目「○○ (向き)」は、隠したまま次の時のために残る。隠れている物だけを、部品の数から除く"""
        off = {l.split(' C MeshRenderer')[0] for l in rows if ' (向き) C MeshRenderer on=False' in l}; home = {q.rsplit('/', 1)[0] for q in off}; out = []
        for l in rows:
            if any(l.startswith(q + ' ') for q in off): continue
            q = l.split(' T ')[0]
            if ' T ' in l and q in home: l = re.sub(r'/(\d+)\s*$', lambda m: f'/{int(m.group(1)) - 1} ', l)
            out.append(l.rstrip())
        return out
    k = max(a); a[k], b[k] = drop(a[k]), drop(b[k]); shape = len(a[k]) != len(b[k]); m = 0.
    for x, y in zip(a[k], b[k]):
        if x == y: continue
        if num.sub('#', x) != num.sub('#', y): shape = True; print('   違う:', x[:160], '\n      ', y[:160]); continue
        m = max(m, max(abs(float(p) - float(q)) for p, q in zip(num.findall(x), num.findall(y))))
    ok = not shape and m * 100 <= .001
    print(f'   姿勢・つかむ・網目の作り直しの後で切る: 部品の並び・見え方・設定は{"違う" if shape else "同じ"}、位置と頂点の差 最大 {m * 100:.5f}px  ' + ('合格' if ok else '不合格')); bad = not ok
sys.exit(1 if bad else 0)
