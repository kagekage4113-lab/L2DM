#!/bin/sh
# 立体の腕(LDArm3D)を Unity の無い所で確かめる(mono の mcs と python3・numpy・pillow・pyyaml が要る)。絵は、シェーダーと同じ式をソフトで描いた物で、本物の Unity の画面ではない。
#   sh arm3d_check.sh <作業フォルダ> [<キャラ> ...]
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../.."; S="$R/ld/unity/Scripts"; O="$R/unity_test/Assets/Openeko/Scripts"; A="$R/unity_test/Assets"; W=${1:-$(mktemp -d)}; [ $# -gt 0 ] && shift; mkdir -p "$W"; export LANG=C.UTF-8
CHARS=${*:-Youmu04 OpenekoFull Marisa Sakuya Meiling Reisen Mokou}
cp "$HERE/rig_player_unity.cs.txt" "$W/u.cs"; cp "$HERE/arm3d_run.cs.txt" "$W/run.cs"
python3 - "$S/LDFace.cs" "$W/face.cs" <<'PY' || exit 1
import re, sys
e = re.search(r'public enum Expression\s*\{.*?\n        \}', open(sys.argv[1], encoding='utf8').read(), re.S).group(0)
open(sys.argv[2], 'w', encoding='utf8').write('using UnityEngine; namespace OpenekoLD { public class LDFace : MonoBehaviour { ' + e + ' public Expression expression; public float gazeLimit = 7f, lidAddL, lidAddR, smileAdd, browHeightAdd, browInnerAdd; public Vector2 gaze; } }')
PY
F=""; for f in LDLabel LDArmIK LDArmMesh LDArmMeshMath LDElbowProfile LDArmDetail LDArmHinge LDHandMath LDHandSwitch LDArmOverlap LDArmOverlapMath LDShadow LDFaceTurn LDKeyformMesh LDRigHinge LDRigSeam LDRigMeshTools LDRigBones LDRigChain LDRigPartMesh LDRigAsset LDRigSolver LDRigSolverCore LDRigNeck LDPose LDGesture LDFingers LDPosePlayer LDRigFaceHook LDRigBodyShape LDRigCollar LDRigLegArt LDRigPlayer LDArm3DMath LDArm3DYoke LDArm3DWeb LDArm3DFingers LDArm3D; do F="$F $S/$f.cs"; done
for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin; do F="$F $O/$f.cs"; done
mcs -optimize+ -nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717 -out:"$W/run.exe" "$W/run.cs" "$W/u.cs" "$W/face.cs" $F || exit 1
for f in LDArm3D LDArm3DMath LDArm3DFingers LDArm3DYoke LDArm3DWeb LDRigPlayer; do cmp -s "$S/$f.cs" "$A/OpenekoLD/Scripts/$f.cs" || echo "unity_test の写しが違う: $f"; done
for c in $CHARS; do r="$R/chars/$c/rig/rig.json"; [ -f "$r" ] && [ ! -d "$A/LD/$c/Arms" ] || r="$A/LD/$c/Rig/rig.json"; ARM3D=1 python3 "$HERE/rig_player_scene.py" scene "$A/LD/$c/scene.unity" "$r" "$W/$c" & done; wait
[ -n "$NOCHECK" ] && exit 0
bad=0; for c in $CHARS; do (mono "$W/run.exe" check "$W/$c" > "$W/$c.log" 2>&1; echo $? > "$W/$c.rc") & done; wait
for c in $CHARS; do echo " [$c]"; cat "$W/$c.log"; [ "$(cat "$W/$c.rc")" = 0 ] || bad=1; done
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"; exit $bad
