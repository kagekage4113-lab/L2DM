#!/bin/sh
# 立体のスカート(LDSkirt・LDSkirtCore)を、Unity の無い所で確かめる(mono の mcs と python3・numpy・pillow・pyyaml が要る)。
#   1) 仮の Unity で組み立てる(本物の Unity で組み立てた確認ではない)
#   2) 横へ動いて止まる・跳ねる・ひねる・揺れる: 絵の網が裏返らないか、止まった後に描いた絵へ戻るか
#   2b) 左右の裾をつまんで持ち上げる・片方ずつ・マウスで真ん中を上へ: 裏返らないか、脚の絵の切れ目の手前で止まるか、戻るか
#   3) 自動で付く・付かない、立っている時は描いた絵のまま、つまむ、影と裏地、切った時
#   使い方: sh skirt_check.sh [<作業フォルダ>]    キャラを選ぶ: SCENES="名前 ..." PARTS="場面がまだ無いキャラの名前 ..."
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../.."; U="$R/ld/unity"; A="$R/unity_test/Assets"; W=${1:-$(mktemp -d)}; mkdir -p "$W"; export LANG=C.UTF-8; N="-nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717"
SCENES=${SCENES-OpenekoFull Youmu04 Reimu Meiling Alice Sakuya Marisa Sanae Reisen Mokou Openeko}; PARTS=${PARTS-Aya Cirno Kokoro Patchouli Remilia}
echo "== 1) 組み立て(仮の Unity の型)"
python3 "$HERE/camera_prep.py" "$HERE/rig_player_unity.cs.txt" "$W/u0.cs" && python3 "$HERE/skirt_prep.py" "$W/u0.cs" "$W/u.cs" || exit 1; cp "$HERE/camera_unity.cs.txt" "$W/more.cs"; cp "$HERE/skirt_unity.cs.txt" "$W/sway.cs"; cp "$HERE/skirt_run.cs.txt" "$W/run.cs"
F="$(ls "$U"/Scripts/*.cs | grep -v 'LDRigSolverView\|LDCameraZoom\|LDCombined\|LDPoke')"; for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin OpenekoLipSync OpenekoEmotion OpenekoGaze OpenekoBlink OpenekoEars; do F="$F $A/Openeko/Scripts/$f.cs"; done
mcs $N -out:"$W/run.exe" "$W/run.cs" "$W/sway.cs" "$W/u.cs" "$W/more.cs" $F "$U"/Sway/Runtime/*.cs || exit 1
for f in LDSkirt LDSkirtBack LDSwayFollow LDPoke; do diff -q --strip-trailing-cr "$U/Scripts/$f.cs" "$A/OpenekoLD/Scripts/$f.cs" > /dev/null || { echo "unity_test の写しが違う: $f"; exit 1; }; done; diff -q --strip-trailing-cr "$U/Sway/Runtime/LDSkirtCore.cs" "$A/Openeko/Sway/Runtime/LDSkirtCore.cs" > /dev/null || { echo "unity_test の写しが違う: LDSkirtCore"; exit 1; }
echo "   通った"
for c in $SCENES; do r="$R/chars/$c/rig/rig.json"; [ -f "$A/LD/$c/Rig/rig.json" ] && r="$A/LD/$c/Rig/rig.json"; s="$A/LD/$c/scene_camera.unity"; [ -f "$s" ] || s="$A/LD/$c/scene.unity"; python3 "$HERE/rig_player_scene.py" scene "$s" "$r" "$W/$c" || exit 1; done
for c in $PARTS; do python3 "$HERE/rig_player_scene.py" layout "$R/chars/$c/out/unity" "$R/chars/$c/rig/rig.json" "$W/$c" || exit 1; done
for c in $SCENES $PARTS; do echo "move $c"; echo "lift $c"; done > "$W/jobs"; for c in $SCENES; do echo "use $c"; done >> "$W/jobs"
xargs -P "$(nproc)" -L 1 sh -c 'mono --debug -O=all "$0/run.exe" "$1" "$0/$2" > "$0/$1.$2.log" 2>&1; echo $? > "$0/$1.$2.rc"' "$W" < "$W/jobs"
bad=0; show() { cat "$W/$1.log"; [ "$(cat "$W/$1.rc")" = 0 ] || bad=1; }
echo "== 2) 動かす"; for c in $SCENES $PARTS; do echo " [$c]"; show "move.$c"; done
echo "== 2b) 持ち上げる"; for c in $SCENES $PARTS; do echo " [$c]"; show "lift.$c"; done
echo "== 3) 付く・つまむ・切る"; for c in $SCENES; do echo " [$c]"; show "use.$c"; done
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"
exit $bad
