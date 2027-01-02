#!/bin/sh
# 立体の手を、お手本の手の絵に合わせる。どのキャラにも同じ値を使う(結果は ld/rig/arm3d/ld_arm3d_hands.json の shape・palmShape・palmAt・seam・spots)。
#   sh ld/rig/arm3d_match/run.sh <作業フォルダ> <お手本の絵のフォルダ>     はじめから合わせ直す(4コアで10分ほど)
#   sh ld/rig/arm3d_match/run.sh <作業フォルダ>                          今の形の一致率を測るだけ
# 要る物: python3(numpy・scipy・opencv-python・pillow・pyyaml)、mono。お手本の絵の決まりは ld/rig/arm3d_hands.py の説明。
set -e; H=$(cd "$(dirname "$0")" && pwd); R="$H/../../.."; export LD_MATCH=$(mkdir -p "$1" && cd "$1" && pwd) OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
J="$R/unity_test/Assets/OpenekoLD/Arm3D/ld_arm3d_hands.json"; K="$R/ld/rig/arm3d/ld_arm3d_hands.json"; W="$LD_MATCH"
unity() { NOCHECK=1 sh "$R/ld/tools/unity_check/arm3d_check.sh" "$W/r" OpenekoFull; }                                             # 今の一覧で、仮の Unity を組み立てる
dump() { mkdir -p "$W/$1"; for n in wave peace good heart point ok cheer think; do echo $n; done | xargs -P4 -I{} mono "$W/r/run.exe" dump "$W/r/OpenekoFull" "$W/$1" {}; }   # サインごとの網目
use() { cp "$W/$1" "$J"; unity; dump "$2"; }
[ -f "$W/cells.pkl" ] || [ -n "$2" ] || { echo "はじめての時は、お手本の絵のフォルダも要る"; exit 1; }
[ -z "$2" ] || python3 "$H/cells.py" "$2"
if [ -n "$2" ]; then
  python3 - "$K" "$W/hands0.json" <<'PY'
import json, sys
J = json.load(open(sys.argv[1], encoding='utf-8')); J.pop('palmAt', None); J['palmAt'] = []
for h in J['hands']:
    for k in ('shape', 'palmShape', 'seam', 'spots'): h.pop(k, None)
json.dump(J, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
PY
  use hands0.json dn; cp -r "$W/dn/." "$W/dd" 2>/dev/null || { mkdir -p "$W/dd"; cp "$W"/dn/*.bin "$W/dd/"; }
  python3 "$H/solve.py" 0; use hands.json dd                                    # 1. 円をつないだ影絵で、指の真ん中の線と太さを合わせる
  for i in 1 2 3 4; do python3 "$H/refine.py"; use hands.json dd; done          # 2. 本物の網目の輪郭を、絵の線に近づける。前後は、絵の重なりの順で決める
  python3 "$H/lines.py"; python3 "$H/lines2.py" hands.json hands_out.json       # 3. 指の間の線
  use hands_out.json dd; cp "$W/hands_out.json" "$K"
else unity; dump dd; fi
python3 "$H/pic.py" r dd "" match.png; echo "図: $W/match.png(左から、お手本・今の部位・今の絵)"
