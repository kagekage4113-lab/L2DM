#!/bin/sh
# 脚との接触(試作)を、C# の LDMeshCloth と Python の meshcloth.py で同じ操作をして比べる(mono の mcs が要る)。
# 本物の Unity で動かした確認ではない(仮の Unity の型。足し算などは本物)。
# 使い方(リポジトリの上から): sh ld/tools/unity_check/contact_check.sh <キャラのフォルダ(ld.py build の結果がある所)> [off]
#   off: 接触を切って同じ操作をする(Python と C# の差のうち、接触と関係ない float と double の差の大きさを見る)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
U="$HERE/../../unity"
W=$(mktemp -d)
for f in fake_unity_run meshcloth_contact_harness; do cp "$HERE/$f.cs.txt" "$W/$f.cs"; done
python3 "$HERE/meshcloth_contact_ref.py" "$1" "$W/run" $2
mcs -nowarn:0169,0649,0414,0219 -out:"$W/h.exe" "$W/fake_unity_run.cs" "$W/meshcloth_contact_harness.cs" \
  "$U/Scripts/LDLabel.cs" "$U/Sway/Runtime/LDAutoRigData.cs" "$U/Sway/Runtime/LDMeshCloth.cs"
LANG=C.UTF-8 mono "$W/h.exe" "$W/run"
python3 - "$W/run" <<'PY'
import json, sys, numpy as np
d = sys.argv[1]; py = json.load(open(d + '/py.json')); cs = json.load(open(d + '/cs.json'))
rest = np.array(cs['home']); bad = 0
same = py['contact'] == cs['contact']
print(f"   接触する点 {len(py['contact'])} / {len(cs['contact'])}({'同じ点' if same else '違う点'})")
bad += not same
a, b = np.array(py['probe_over']), np.array(cs['probe_over'])
print(f"   入り込んだ形(体を大きく動かした時。入り込み最大 {a.max()*100:.1f} px)を同じに入れて: 入り込みの長さの差 最大 {np.abs(a-b).max()*100:.4f} px")
bad += np.abs(a - b).max() * 100 > 0.01
for k, name in [('probe_after', '1 回の押し戻しの後の点'), ('probe_q_after', '摩擦の後の 1 つ前の点')]:
    e = np.abs(np.array(py[k]) - np.array(cs[k])).max() * 100
    print(f"   {name}: 差 最大 {e:.4f} px"); bad += e > 0.01
e = np.abs(np.array(py['probe_give']) - np.array(cs['probe_give'])).max()
print(f"   伸びでゆるめる強さ: 差 最大 {e:.5f}(0〜1)"); bad += e > 1e-3
for k, name in [('held', '体を動かさずに横の裾をつまんでななめに引いた所'), ('released', '離して 1 秒')]:
    a, b = np.array(py[k]), np.array(cs[k]); e = np.abs(a - b).max() * 100
    se = np.abs(a - np.array(py[k + '_eps'])).max() * 100
    print(f"   {name}: Python と C# の差 最大 {e:.3f} px(Python 自身を 100 万分の 1 ずらした差 {se:.3f} px、描いた形からの動き 最大 {np.abs(a - rest).max() * 100:.1f} px)")
    bad += e > max(2.0, 1.5 * se)
print('   合格(関数は 0.01 px 以内、つまむ動きは 2 px か、Python 自身をずらした差の 1.5 倍の、大きい方以内)' if bad == 0 else '   不合格')
sys.exit(1 if bad else 0)
PY
