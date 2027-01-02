#!/bin/sh
# 出来ばえの自動の点検。キャラを決まった33の姿勢に順番にして、絵の一覧と、網目の数字(裏返り・伸び・毛先の開き・ぴくつき)を出す。本物の Unity は使わない。
#   使い方: sh ld/tools/review/review.sh <出力フォルダ> [キャラ ...]     名前を書かなければ、カメラで動かす場面があるキャラ全部
#   出る物: <出力>/<キャラ>.jpg(絵の一覧)・<キャラ>.json(全部の数字)・まとめ.md(気になる所の多い順)
#   要る物: mono(mcs)、python3(numpy・Pillow)
#   立体の腕(LDArm3D)は切って見る。腕と手は ld/tools/unity_check/arm3d_check.sh で確かめる
#   数字は「見る所」を教えるだけで、絵の良し悪しは決めない。最後は絵の一覧を目で見る。
HERE=$(cd "$(dirname "$0")" && pwd); R=$(cd "$HERE/../../.." && pwd); A="$R/unity_test/Assets"; S="$R/ld/unity/Scripts"; O="$A/Openeko/Scripts"; K="$R/ld/tools/unity_check"; export LANG=C.UTF-8
[ -n "$1" ] || { sed -n '2,7p' "$0"; exit 2; }; OUT=$1; shift; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); W=$(mktemp -d); trap 'rm -r "$W"' EXIT
[ $# -gt 0 ] || set -- $(cd "$A/LD" && for c in */; do [ -f "${c}scene_camera.unity" ] && echo "${c%/}"; done)
python3 "$K/camera_prep.py" "$K/rig_player_unity.cs.txt" "$W/u.cs" || exit 1; cp "$K/camera_unity.cs.txt" "$W/more.cs"; cp "$HERE/review_run.cs.txt" "$W/run.cs"; python3 "$HERE/review_curve.py" "$W/u.cs" "$W/curve.cs" || exit 1
F=""; for f in "$S"/*.cs; do case $f in *LDRigSolverView*|*LDCameraZoom*|*LDCombined*|*LDPoke*) ;; *) F="$F $f";; esac; done
for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin OpenekoLipSync OpenekoEmotion OpenekoGaze OpenekoBlink OpenekoEars; do F="$F $O/$f.cs"; done; for f in "$R"/ld/unity/Sway/Runtime/*.cs; do F="$F $f"; done
mcs -nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717 -out:"$W/run.exe" "$W/run.cs" "$W/u.cs" "$W/more.cs" "$W/curve.cs" $F || exit 1
cat > "$W/one.sh" <<'SH'
W=$1; K=$2; A=$3; c=$4; python3 "$K/rig_player_scene.py" scene "$A/LD/$c/scene_camera.unity" "$A/LD/$c/Rig/rig.json" "$W/s_$c" > "$W/$c.log" 2>&1 && LDA="$A/StreamingAssets" mono "$W/run.exe" "$W/s_$c" "$W/o_$c" >> "$W/$c.log" 2>&1 || { echo "$c: 止まった"; tail -5 "$W/$c.log"; }
SH
printf '%s\n' "$@" | xargs -P "$(nproc)" -n 1 sh "$W/one.sh" "$W" "$K" "$A"
python3 "$HERE/review_sheet.py" "$W" "$OUT" "$@"
