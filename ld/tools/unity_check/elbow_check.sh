#!/bin/sh
# 肘の補正(LDElbowProfile・LDArmDetail)を Unity の無い所で確かめる(mono の mcs と、Python の Pillow が要る)。
#   sh elbow_check.sh <arm_layout.json> [網目の間隔(3)] [手を別の絵にした腕なら 1(1)]
#   本物の足し算・三角関数(elbow_math.cs.txt)で LDArmMesh と同じ手順を動かす。本物の Unity で動かした確認ではない。
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
U="$HERE/../../unity"
W=$(mktemp -d)
python3 "$HERE/elbow_prep.py" "$1" "${2:-3}" "${3:-1}" "$W"
cp "$HERE/elbow_math.cs.txt" "$W/elbow_math.cs"; cp "$HERE/elbow_run.cs.txt" "$W/elbow_run.cs"
mcs -nowarn:0169,0649,0414,0219 -out:"$W/e.exe" "$W/elbow_run.cs" "$W/elbow_math.cs" "$U/Scripts/LDArmMeshMath.cs" "$U/Scripts/LDElbowProfile.cs" "$U/Scripts/LDArmDetail.cs" "$U/Scripts/LDArmHinge.cs" "$U/Scripts/LDRigHinge.cs" "$U/Scripts/LDRigSeam.cs"
echo "== 肘の補正: $1"
LANG=C.UTF-8 mono "$W/e.exe" "$W/rgba.bin" "$W/joints.txt"
