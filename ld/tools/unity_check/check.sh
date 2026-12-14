#!/bin/sh
# Unity が無い所で、LD の C# を確かめる(mono の mcs が要る: apt install mono-mcs)。
#   1) 仮の Unity の型で組み立てる(型・名前の誤りが無いか)。本物の Unity で組み立てた確認ではない。
#   2) LDMeshCloth の計算を、仮の Unity(足し算などは本物)で実際に動かし、Python の ld/autorig/meshcloth.py と比べる。
# 使い方: sh ld/tools/unity_check/check.sh <キャラ> <部品名> [キャラ素材のルート] [後ろの布 前の布]   例: sh ... Reimu sway_skirt
#   後ろの布も比べる例: sh ... Sanae sway_skirt /root/b2root skirt_back sway_skirt
# このフォルダの .cs.txt は Unity に読み込ませないため .txt にしてある(Assets に入っても組み立てに混ざらない)。
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
U="$HERE/../../unity"
W=$(mktemp -d)
for f in fake_unity_types fake_openeko_types fake_unity_editor fake_unity_run meshcloth_harness; do cp "$HERE/$f.cs.txt" "$W/$f.cs"; done
echo "== 1) 組み立て(仮の Unity の型)"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -out:"$W/u.dll" "$W/fake_unity_types.cs"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -r:"$W/u.dll" -out:"$W/rt.dll" "$W/fake_openeko_types.cs" \
  "$U"/Sway/Runtime/*.cs "$U/Scripts/LDLabel.cs" "$U/Scripts/LDSwayFollow.cs" "$U/Scripts/LDPoke.cs" "$U/Scripts/LDSwayBend.cs" "$U/Scripts/LDShadow.cs"
mcs -target:library -nowarn:0169,0649,0414,0219,0109 -r:"$W/u.dll" -r:"$W/rt.dll" -out:"$W/e.dll" "$W/fake_unity_editor.cs" \
  "$U/Editor/LDMeshClothSetup.cs" "$U/Editor/LDAutoRigSetup.cs" "$U/Editor/LDFollowLink.cs"
echo "   通った"
if [ -n "$1" ]; then
  echo "== 2) 計算を動かして Python と比べる($1 / $2)"
  python3 "$HERE/meshcloth_dump_ref.py" "$1" "$2" "$W/run" $3
  mcs -nowarn:0169,0649,0414,0219 -out:"$W/h.exe" "$W/fake_unity_run.cs" "$W/meshcloth_harness.cs" \
    "$U/Scripts/LDLabel.cs" "$U/Sway/Runtime/LDAutoRigData.cs" "$U/Sway/Runtime/LDMeshCloth.cs"
  LANG=C.UTF-8 mono "$W/h.exe" "$W/run"
  python3 - "$W/run" <<'PY'
import json, sys, numpy as np
d = sys.argv[1]; py = json.load(open(d + '/py.json')); cs = json.load(open(d + '/cs.json'))
rest = np.array(cs['home']); bad = 0
print(f"   つなぎ {py['links']} / {cs['links']}、引きひも {py['tethers']} / {cs['tethers']}、つまんだ点 {py['grab']} / {cs['grab']}")
bad += (py['links'] != cs['links']) + (py['tethers'] != cs['tethers']) + (py['grab'] != cs['grab'])
for k, name in [('held', 'つまんで持ち上げた所'), ('released', '離して 1 秒'), ('wind', 'そのあと風で 2 秒')]:
    a, b = np.array(py[k]), np.array(cs[k]); e = np.abs(a - b).max() * 100
    print(f"   {name}: Python と C# の差 最大 {e:.3f} px(描いた形からの動き 最大 {np.abs(a - rest).max() * 100:.1f} px)")
    bad += e > 2.0
a, b = np.array(py['follow']), np.array(cs['follow']); e = np.abs(a - b).max() * 100
print(f"   落ち影・裏地が聞く動き({len(a)} 点、布の外・裾の下も含む): Python と C# の差 最大 {e:.3f} px(動き 最大 {np.abs(a).max() * 100:.1f} px)")
a2 = np.array(cs['follow_same']); e2 = np.abs(a - a2).max() * 100
print(f"   同じ布の形を入れた時の、落ち影・裏地の動きの差: 最大 {e2:.3f} px(揺れの計算の差を混ぜない比べ方)")
bad += e2 > 0.05
print('   合格(差 2 px 以内。C# は float、Python は double なので、重さで落ち着く形がわずかに違う)' if bad == 0 else '   不合格')
sys.exit(1 if bad else 0)
PY
fi
# 後ろの布(体を囲むスカートの脚の奥の側): 4 番目に後ろの布の部品名、5 番目に前の布の部品名を渡したとき
if [ -n "$4" ]; then
  echo "== 3) 後ろの布($4)を前の布($5)の横の端につないで動かし、Python と比べる"
  python3 "$HERE/meshcloth_tie_ref.py" "$1" "$4" "$5" "$W/tie" $3
  cp "$HERE/meshcloth_tie_harness.cs.txt" "$W/meshcloth_tie_harness.cs"
  mcs -nowarn:0169,0649,0414,0219 -out:"$W/t.exe" "$W/fake_unity_run.cs" "$W/meshcloth_tie_harness.cs" \
    "$U/Scripts/LDLabel.cs" "$U/Sway/Runtime/LDAutoRigData.cs" "$U/Sway/Runtime/LDMeshCloth.cs"
  LANG=C.UTF-8 mono "$W/t.exe" "$W/tie"
  python3 - "$W/tie" <<'PY'
import json, sys, numpy as np
d = sys.argv[1]; py = json.load(open(d + '/py.json')); cs = json.load(open(d + '/cs.json'))
rest = np.array(cs['home']); bad = 0
ew = np.abs(np.array(py['weights']) - np.array(cs['weights'])).max()
print(f"   つなぐ点 {py['tied']} / {cs['tied']}、つなぐ強さの差 最大 {ew:.5f}")
bad += (py['tied'] != cs['tied']) + (ew > 1e-4)
for k, name in [('front_held', '前の布をつまんで持ち上げた所(前の布)'), ('held', '同じ時の後ろの布'), ('released', '離して 1 秒(後ろの布)')]:
    a, b = np.array(py[k]), np.array(cs[k]); e = np.abs(a - b).max() * 100
    base = np.array(cs['home']) if k != 'front_held' else a
    print(f"   {name}: Python と C# の差 最大 {e:.3f} px" + ('' if k == 'front_held' else f"(描いた形からの動き 最大 {np.abs(a - rest).max() * 100:.1f} px)"))
    bad += e > 2.0
print('   合格(差 2 px 以内)' if bad == 0 else '   不合格')
sys.exit(1 if bad else 0)
PY
fi
