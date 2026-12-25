#!/bin/sh
# 関節で曲げる共通の部品(LDRigHinge・LDRigSeam・LDRigBones・LDRigChain・LDRigPartMesh)を Unity の無い所で確かめる。
#   使い方: sh ld/tools/unity_check/rig_core_check.sh        (リポジトリのどこからでも。約1分)
#   要る物: mono の mcs、python3(numpy・Pillow。5)は opencv・scipy も)、git(載せ替える前の腕のコードを取り出す)
#   1) 骨の表が C# と Python で同じか
#   2) 腕(妖夢の左右・妹紅)が、共通の部品へ載せ替える前(BASE のコミット)と1ビットも違わないか。計算(LDArmHinge)と Unity の部品(LDArmMesh)の両方
#   3) 仮の脚・脚・首・頭・胴(妖夢の絵)を可動域の中で曲げて、C# と Python が同じか、裏返りが無いか、骨の先と付け根がずれないか、LDRigPartMesh が同じ答えになるか
#   4) 乱数で作ったいろいろな体つきで、裏返りが無いか、左右反転で同じ答えになるか
# 仮の Unity の型で動かした確認で、本物の Unity で動かした確認ではない。
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../../.." && pwd); U="$HERE/../../unity/Scripts"; W=$(mktemp -d); BASE=${BASE:-65f0c5f}; bad=0
export LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1; N="-nowarn:0169,0649,0414,0219,0109,0436"
mkdir -p "$W/old" "$W/comp" "$W/parts"
for f in rig_core_same rig_core_run; do cp "$HERE/$f.cs.txt" "$W/$f.cs"; done
cp "$HERE/rig_core_unity.cs.txt" "$W/comp/unity.cs"; cp "$HERE/rig_core_component.cs.txt" "$W/comp/component.cs"
sed 's/public static class Mathf/public static partial class Mathf/' "$HERE/elbow_math.cs.txt" > "$W/comp/math.cs"
RIG="$U/LDRigHinge.cs $U/LDRigSeam.cs"
echo "== 1) 骨の表"
mcs $N -out:"$W/run.exe" "$W/rig_core_run.cs" $RIG "$U/LDRigBones.cs" "$U/LDRigChain.cs" "$U/LDArmMeshMath.cs" || exit 1
mono "$W/run.exe" table > "$W/table.txt" && python3 "$HERE/rig_core_compare.py" table "$W/table.txt" || bad=1
echo "== 2) 腕が載せ替える前($BASE)と同じか"
git -C "$ROOT" cat-file -e "$BASE^{commit}" 2>/dev/null || git -C "$ROOT" fetch -q --depth 1 origin "$BASE" 2>/dev/null || BASE=d2e0526   # d2e0526: 設計.md だけを足した次のコミット(腕のコードは同じ)
if git -C "$ROOT" show "$BASE:ld/unity/Scripts/LDArmHinge.cs" > "$W/old/LDArmHinge.cs" 2>/dev/null && git -C "$ROOT" show "$BASE:ld/unity/Scripts/LDArmMesh.cs" > "$W/old/LDArmMesh.cs"; then
  sed 's/public static class LDArmHinge$/public static class LDArmHingeOld/' "$W/old/LDArmHinge.cs" > "$W/hinge_old.cs"
  C="$U/LDLabel.cs $U/LDArmMeshMath.cs $U/LDArmOverlapMath.cs $U/LDArmDetail.cs $U/LDElbowProfile.cs"
  mcs $N -out:"$W/same.exe" "$W/rig_core_same.cs" "$W/hinge_old.cs" "$U/LDArmHinge.cs" $RIG "$U/LDRigBones.cs" "$U/LDRigChain.cs" "$U/LDArmMeshMath.cs" || exit 1
  mcs $N -out:"$W/old.exe" "$W"/comp/*.cs $C "$W/old/LDArmMesh.cs" "$W/old/LDArmHinge.cs" || exit 1
  mcs $N -out:"$W/new.exe" "$W"/comp/*.cs $C "$U/LDArmMesh.cs" "$U/LDArmHinge.cs" $RIG "$U/LDRigMeshTools.cs" || exit 1
  arm() {
    d="$W/arm_$1"; mkdir -p "$d"; l="$ROOT/unity_test/Assets/$2"
    python3 "$HERE/elbow_prep.py" "$l/arm_layout.json" 3 1 "$d"
    python3 - "$l" "$d/hand.bin" <<'PY'
import json, os, sys
from PIL import Image
l = sys.argv[1]; h = json.load(open(l + '/arm_layout.json'))['hands'][0]; p = next(q for q in (f"{l}/{h['file']}", f"{l}/hands/{h['file']}") if os.path.exists(q)); im = Image.open(p).convert('RGBA')
open(sys.argv[2], 'wb').write(f"{im.width} {im.height} {h['x']} {h['y']}\n".encode() + im.tobytes())
PY
    { mono "$W/same.exe" "$d/rgba.bin" "$d/joints.txt"; r=$?; mono "$W/old.exe" "$d/rgba.bin" "$d/joints.txt" "$d/hand.bin" "$d/old.txt" & mono "$W/new.exe" "$d/rgba.bin" "$d/joints.txt" "$d/hand.bin" "$d/new.txt"; wait
      if [ -s "$d/old.txt" ] && cmp -s "$d/old.txt" "$d/new.txt"; then echo "   LDArmMesh $(cut -d' ' -f1 "$d/new.txt") 姿勢の頂点・色・三角形・線を引いた絵・手の絵: 載せ替える前と1ビットも違わない  合格"; else echo "   LDArmMesh: 載せ替える前と違う  不合格"; r=1; fi; echo $r > "$d/rc"; } > "$d/log" 2>&1
  }
  arm 妖夢左 LD/Youmu04/Arms/L & arm 妖夢右 LD/Youmu04/Arms/R & arm 妹紅 OpenekoLD/ArmIK/Mokou & wait
  for a in 妖夢左 妖夢右 妹紅; do echo "  $a"; cat "$W/arm_$a/log"; [ "$(cat "$W/arm_$a/rc")" = 0 ] || bad=1; done
else echo "   載せ替える前のコードを取り出せないので比べていない(git の履歴が要る)  不合格"; bad=1; fi
echo "== 3) 脚・首・頭・胴"
mcs $N -d:PART -out:"$W/part.exe" "$W"/comp/*.cs "$U/LDLabel.cs" "$U/LDArmMeshMath.cs" "$U/LDArmOverlapMath.cs" "$U/LDArmDetail.cs" "$U/LDElbowProfile.cs" "$U/LDArmMesh.cs" "$U/LDArmHinge.cs" $RIG "$U/LDRigMeshTools.cs" "$U/LDRigBones.cs" "$U/LDRigChain.cs" "$U/LDRigPartMesh.cs" || exit 1
P=$(python3 "$HERE/rig_core_prep.py" "$ROOT/unity_test/Assets" "$W/parts")
for p in $P; do ( d="$W/parts/$p"; mono "$W/run.exe" "$d/rgba.bin" "$d/spec.txt" "$d/out.bin" && python3 "$HERE/rig_core_compare.py" "$d/spec.txt" "$d/out.bin" && mono "$W/part.exe" "$d/rgba.bin" "$d/spec.txt" "$d/out.bin"; echo $? > "$d/rc" ) > "$W/parts/$p.log" 2>&1 & done; wait
for p in $P; do echo "  $p"; cat "$W/parts/$p.log"; [ "$(cat "$W/parts/$p/rc")" = 0 ] || bad=1; done
echo "== 4) いろいろな体つき"
for s in 1 2 3; do python3 "$HERE/rig_core_random.py" 80 $s > "$W/rand$s" 2>&1 || echo x >> "$W/randbad" & done; wait
for s in 1 2 3; do echo "  乱数の組$s"; cat "$W/rand$s"; done; [ -e "$W/randbad" ] && bad=1
echo "== 5) 本物の立ち絵の脚・首・背骨(legs_check.sh)"
bash "$HERE/legs_check.sh" || bad=1
rm -rf "$W"
[ $bad = 0 ] && echo "すべて合格" || { echo "不合格あり"; exit 1; }
