#!/bin/sh
# 会話の入口(LDTalk・LDTalkVoice・LDTalkWire)を、Unity も会話のプログラムも無い所で確かめる(mono の mcs と python3・numpy・pillow・pyyaml が要る。6は node も)。
#   1) 仮の Unity で組み立てる(本物の Unity で組み立てた確認ではない)
#   2) WAV の読み方と、1音ごとの口
#   3) 付けただけ(何も届かない)なら、全部の部品の位置と網目が、付けない時と1つも違わない
#   4) 声・感情・考え中・字幕・視線・身ぶり・途中で止める・前の形・切ると戻る
#   5) メニュー(LD > 23)の部品の組み立て
#   6) 本物の通信で、Python の見本と ld_talk.js。ほかのサイト・ほかのパソコンは断る
#   使い方: sh talk_check.sh [<作業フォルダ>]    キャラを選ぶ: SCENES="名前 ..."
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../.."; S="$R/ld/unity/Scripts"; A="$R/unity_test/Assets"; W=${1:-$(mktemp -d)}; mkdir -p "$W"; export LANG=C.UTF-8; N="-nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717"; bad=0; export LD_ASSETS="$A/StreamingAssets"
SCENES=${SCENES-OpenekoFull Openeko Youmu04 Reimu Meiling Mokou Alice Sakuya Marisa Sanae Reisen}
echo "== 1) 組み立て(仮の Unity の型)"
python3 "$HERE/camera_prep.py" "$HERE/rig_player_unity.cs.txt" "$W/u.cs" || exit 1; cp "$HERE/camera_unity.cs.txt" "$W/more.cs"; cp "$HERE/talk_run.cs.txt" "$W/talk.cs"
F=""; for f in $(sed -n 's/^F=""; for f in \(.*\); do F=.*diff.*/\1/p' "$HERE/camera_check.sh"); do F="$F $S/$f.cs"; done; for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin OpenekoLipSync OpenekoEmotion OpenekoGaze OpenekoBlink OpenekoEars; do F="$F $A/Openeko/Scripts/$f.cs"; done
mcs $N -out:"$W/talk.exe" "$W/talk.cs" "$W/u.cs" "$W/more.cs" $F || exit 1
for f in LDTalk LDTalkVoice LDTalkWire; do diff -q "$S/$f.cs" "$A/OpenekoLD/Scripts/$f.cs" > /dev/null || { echo "unity_test の写しが違う: $f"; exit 1; }; done; diff -q "$R/ld/unity/Editor/LDTalkSetup.cs" "$A/Editor/LDTalkSetup.cs" > /dev/null || { echo "unity_test の写しが違う: LDTalkSetup"; exit 1; }; echo "   通った"; X="mono --debug $W/talk.exe"
echo "== 2) 声"; $X wav || bad=1
for c in $SCENES; do python3 "$HERE/rig_player_scene.py" scene "$A/LD/$c/scene_camera.unity" "$A/LD/$c/Rig/rig.json" "$W/$c" || exit 1; done
for c in $SCENES; do for m in rig norig; do echo "logic $c $m"; echo "still $c 0 $m"; echo "still $c 1 $m"; done; done > "$W/jobs"
cat > "$W/job.sh" <<'SH'
W=$1; k=$2; c=$3; X="mono --debug $W/talk.exe"; case $k in logic) $X logic "$W/$c" $4;; still) $X still "$W/$c" $4 $5 "$W/still.$c.$4$5.txt";; esac > "$W/$k.$c.$4$5.log" 2>&1; echo $? > "$W/$k.$c.$4$5.rc"
SH
xargs -P "$(nproc)" -L 1 sh "$W/job.sh" "$W" < "$W/jobs"
echo "== 3) 付けただけなら、何も変わらない"; for c in $SCENES; do for m in rig norig; do a="$W/still.$c.0$m.txt"; n=$(wc -l < "$a"); if [ "$n" -gt 100 ] && cmp -s "$a" "$W/still.$c.1$m.txt"; then echo "   $c($m): 同じ($n 行)  合格"; else echo "   $c($m): 違う  不合格"; bad=1; fi; done; done
echo "== 4) 会話"; for c in $SCENES; do for m in rig norig; do echo " [$c $m]"; cat "$W/logic.$c.$m.log"; [ "$(cat "$W/logic.$c.$m.rc")" = 0 ] || bad=1; done; done
echo "== 5) メニューの部品"; cp "$HERE/talk_editor.cs.txt" "$W/ed.cs"; if mcs -target:library $N -r:"$W/talk.exe" -out:"$W/ed.dll" "$W/ed.cs" "$R/ld/unity/Editor/LDTalkSetup.cs"; then echo "   通った"; else bad=1; fi
if command -v node > /dev/null; then
  echo "== 6) 本物の通信"; c=$(echo $SCENES | cut -d' ' -f1); $X voice "$W/voice.wav"; $X serve "$W/$c" 20 > "$W/serve.log" 2>&1 & p=$!
  node "$HERE/talk_http.mjs" "$W/serve.log" "$W/voice.wav" || bad=1; wait $p || { tail -5 "$W/serve.log"; bad=1; }
fi
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"
exit $bad
