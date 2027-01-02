#!/bin/sh
# 全身の解き(LDRigSolver・LDPose)を Unity の無い所で確かめる(mono の mcs と python3 が要る)。
#   1) 仮の Unity の型で組み立てる(型・名前の誤りが無いか)。本物の Unity で組み立てた確認ではない。
#   2) でたらめな目標と姿勢の呼び出しを Python で解き、可動域・1コマの変化・足のずれを数える。
#   3) 同じ目標を C# で解き、Python と比べる(角度の差 0.01 度以内)。
#   4) 腕だけの目標で、今の LDArmIK と同じ角度になるか。
#   5) 目標の Transform を置いて LDRigSolver を動かす。
#   使い方: sh solver_check.sh [<作業フォルダ>]   (フォルダを渡すと、途中のファイルをそこに残す)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
S="$HERE/../../unity/Scripts"; POSES="$HERE/../../rig/poses.json"
W=${1:-$(mktemp -d)}; mkdir -p "$W"
N="-nowarn:0169,0649,0414,0219,0109"
echo "== 1) 組み立て(仮の Unity の型)"
cp "$HERE/fake_unity_types.cs.txt" "$W/fake.cs"
sed -i 's/public enum KeyCode { None, /public enum KeyCode { None, Alpha1, /; s/GetKeyDown(KeyCode k){return false;} public static float GetAxis/GetKeyDown(KeyCode k){return false;} public static float GetAxis/' "$W/fake.cs"
cat > "$W/extra.cs" <<'CS'
namespace UnityEngine { public static class GUI { public static void Label(Rect r, string s){} public static bool Button(Rect r, string s){return false;} } }
namespace Openeko { public class OpenekoEmotion : UnityEngine.MonoBehaviour { [System.NonSerialized] public string current = ""; } }
CS
mcs -target:library $N -out:"$W/types.dll" "$W/fake.cs" "$W/extra.cs"
mcs -target:library $N -r:"$W/types.dll" -out:"$W/rt.dll" "$S/LDLabel.cs" "$S/LDRigSolverCore.cs" "$S/LDRigNeck.cs" "$S/LDRigSolver.cs" "$S/LDRigSolverView.cs" "$S/LDPose.cs" "$S/LDGesture.cs" "$S/LDPosePlayer.cs"
echo "   通った"
cp "$HERE/solver_run.cs.txt" "$W/run.cs"
mcs $N -out:"$W/run.exe" "$W/run.cs" "$S/LDLabel.cs" "$S/LDRigSolverCore.cs" "$S/LDRigNeck.cs" "$S/LDRigSolver.cs" "$S/LDPose.cs" "$S/LDGesture.cs" "$S/LDArmIK.cs"
export LANG=C.UTF-8
bad=0
echo "== 2) 可動域・飛び・足のずれ(Python)"
python3 "$HERE/solver_ref.py" make "$W" || bad=1
echo "== 3) C# と Python を比べる"
mono "$W/run.exe" solve "$W" "$POSES" && python3 "$HERE/solver_ref.py" compare "$W" || bad=1
echo "== 4) 腕だけの目標で、今の腕(LDArmIK)と比べる"
mono "$W/run.exe" arm "$W" || bad=1
echo "== 5) Unity の部品として動かす"
mono "$W/run.exe" unity "$W" "$POSES" || bad=1
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"
exit $bad
