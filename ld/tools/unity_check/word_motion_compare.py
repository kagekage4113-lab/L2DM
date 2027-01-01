#!/usr/bin/env python3
"""camera_check.sh 用: 言葉で足した動きの値が、Unity の側(LDWordMotion.cs)と点検の側(ld/motion.py)で同じか。
  python3 word_motion_compare.py <camera_run の words が書いた値の一覧>"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..')); import motion
NAMES = ['angleX', 'angleY', 'angleZ', 'bodyX', 'bodyY', 'bodyZ', 'eyeL', 'eyeR', 'gazeX', 'gazeY', 'mouthOpen', 'mouthForm', 'browY', 'eyeSmile']
top, n, data = (0, ''), 0, {}
for row in open(sys.argv[1], encoding='utf8'):
    name, t, v = row.rstrip('\n').split('\t'); d = data.setdefault(name, None) or data.update({name: motion.load(f'{motion.DIR}/{name}.json')}) or data[name]; want = motion.sample(d, float(t))
    for k, x in zip(NAMES, map(float, v.split())):
        if k in want: n += 1; top = max(top, (abs(x - want[k]), f'{name} {k} {t}秒'))
ok = n > 100 and top[0] < 2e-3; print(f'   Unity の側と点検の側の値: {len(data)} 個の動き、{n} 点、差 最大 {top[0]:.5f}({top[1]})  {"合格" if ok else "不合格"}'); sys.exit(not ok)
