#!/bin/bash
# LDRigLegs(脚)・LDRigNeckSpine(首・背骨)・LDRigCollar(襟)を、Unity 無しで確かめる。
#   使い方: bash ld/tools/unity_check/legs_check.sh [キャラ…]     要る物: mono の mcs、python3(numpy・Pillow・opencv・scipy)
#   本物の立ち絵から脚を分け(ld/rig/legs.py)、仮の Unity でアバターを組み立てて、部品を本当に動かす。
#   確かめる事: 頂点が Python(ld/rig)の答えと同じか、裏返りが 0 か、範囲で止まるか、ほかの部品の動きの上に足せるか、角度 0・切った時に元の絵のままか
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"; U="$ROOT/ld/unity/Scripts"; W="$(mktemp -d)"; bad=0
export LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
cp "$HERE/legs_run.cs.txt" "$W/run.cs"; cp "$HERE/rig_core_unity.cs.txt" "$W/unity.cs"; sed 's/public static class Mathf/public static partial class Mathf/' "$HERE/elbow_math.cs.txt" > "$W/math.cs"
S=""; for f in LDLabel LDArmMeshMath LDArmOverlapMath LDArmDetail LDElbowProfile LDArmMesh LDArmHinge LDRigHinge LDRigSeam LDRigMeshTools LDRigBones LDRigChain LDRigPartMesh LDRigAsset LDRigCollar LDRigNeck LDRigLegs LDRigNeckSpine; do S="$S $U/$f.cs"; case $f in LDRig*) cmp -s "$U/$f.cs" "$ROOT/unity_test/Assets/OpenekoLD/Scripts/$f.cs" || { echo "   unity_test の写しが違う: $f.cs"; bad=1; };; esac; done
mcs -nowarn:0169,0649,0414,0219,0109,0436,0108,0067 -out:"$W/run.exe" "$W"/*.cs $S || exit 1
C="${*:-Youmu04 Cirno Kokoro Flandre Reimu}"
for c in $C; do ( if [ "$c" = Youmu04 ]; then p="$ROOT/unity_test/Assets/LD/Youmu04"; r="$ROOT/LD_claude/Rig/store/samples/Youmu04/rig"; else p="$ROOT/chars/$c/out/unity"; r="$ROOT/chars/$c/rig"; fi
  python3 "$HERE/legs_prep.py" "$p" "$r" "$W/$c" && mono "$W/run.exe" "$W/$c" "$W/$c/out.bin" && python3 "$HERE/legs_compare.py" "$W/$c" "$W/$c/out.bin"; echo $? > "$W/$c.rc" ) > "$W/$c.log" 2>&1 & done; wait
for c in $C; do echo "  $c"; cat "$W/$c.log"; [ "$(cat "$W/$c.rc")" = 0 ] || bad=1; done
rm -rf "$W"
[ $bad = 0 ] && echo "  脚・首・背骨: 合格" || { echo "  脚・首・背骨: 不合格あり"; exit 1; }
