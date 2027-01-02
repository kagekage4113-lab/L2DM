#!/bin/sh
# カメラで動かす部品(LDFaceDrive・LDActor・LDCameraLink・LDHeadWiring)を、Unity もカメラも無い所で確かめる(mono の mcs と python3・numpy・pillow・pyyaml が要る)。
#   1) 仮の Unity で組み立てる(本物の Unity で組み立てた確認ではない)
#   2) 部品を付けただけ(カメラも演技も無し)で動かし、全部の部品の位置・網目が、付けない時と1つも違わないか
#   3) 値を1つずつ入れて、画面の正しい側へ、上限の中で動くか。見失ったら元へ戻るか。全身リグがある時と無い時
#   4) 演技の録画 → ファイル → 読み直し → 名前で再生。動きと表情を別々に選ぶ
#   4b) 生きて見える動き(LDLively): まばたきの間、くり返さない揺れ、目の後に頭、喜ぶと跳ねる(放物線・切れ目を見せない)、笑った口のちらつき止め。切れば2)と同じ
#   4c) 目の動き9つ(LDEyes): 固視微動・サッケード・追従・前庭動眼反射・輻輳・対光反射・ベル現象・キャッチライト・視線回避。動いていない時は元の絵のままか。切れば2)と同じ
#   4d) 口の形(LDMouth)と、足をつけた息・揺れ(LDLively): 二重に透けない、飛ばない、止まった形は元の絵のまま、切れば元の口。足元が動かない
#   4e) 光と気持ちの目の反応5つ(LDReact): 照れて目をそらす・まぶしがる・眠くなる・瞳に映る・涙。切れば、どれも何もしない
#   4f) まばたきの途中の形(LDFace): 閉じる間に、まつ毛がはね上がらない・薄くならない・飛ばない(ふつうの目と笑い目)
#   4f2) 言葉で足した動き(LDMotions・LDWordMotion): ファイルの点検(ld/motion.py)、全部を全キャラで呼んで、飛ばない・裏返らない・元へ戻る、使っていない所は止めない、Unity の側と点検の側で値が同じか
#   4g) ふだんのしぐさ(LDIdle)と、喋る時の口と頭(LDSpeak): 始めてよい時だけ、自分からしてよい動きを呼ぶ、途中でやめる、音の切れ目で閉じる口。切れば今までの口
#   4h) 手を上げた時に、体まで傾かないか(ld-arms.js)
#   5) うなずき・横向きの部品の一覧が、LD のメニューで作った物(場面に入っている物)と同じか
#   5b) 配信用の背景(LDStream): 押すまで変えない・1色・透明・元どおり。どの色を選ぶか
#   6) ブラウザ(node で代わりに送る)とつなぐ: 数字が届くか、ほかのサイト・ほかの PC からの呼び出しを断るか
#   使い方: sh camera_check.sh [<作業フォルダ>]    キャラを選ぶ: SCENES="名前 ..."
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../.."; S="$R/ld/unity/Scripts"; A="$R/unity_test/Assets"; O="$A/Openeko/Scripts"
W=${1:-$(mktemp -d)}; mkdir -p "$W"; export LANG=C.UTF-8; N="-nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717"
SCENES=${SCENES-OpenekoFull Openeko Youmu04 Reimu Meiling Mokou Alice Sakuya Marisa Sanae Reisen}
echo "== 1) 組み立て(仮の Unity の型)"
python3 "$HERE/camera_prep.py" "$HERE/rig_player_unity.cs.txt" "$W/u.cs" || exit 1; cp "$HERE/camera_unity.cs.txt" "$W/more.cs"; cp "$HERE/camera_run.cs.txt" "$W/run.cs"
F=""; for f in LDFace LDLabel LDArmIK LDArmMesh LDArmMeshMath LDElbowProfile LDArmDetail LDArmHinge LDHandMath LDHandSwitch LDArmOverlap LDArmOverlapMath LDShadow LDFaceTurn LDKeyformMesh LDRigHinge LDRigSeam LDRigMeshTools LDRigBones LDRigChain LDRigPartMesh LDRigAsset LDRigSolver LDRigSolverCore LDRigNeck LDPose LDGesture LDFingers LDPosePlayer LDRigFaceHook LDRigBodyShape LDRigCollar LDRigLegArt LDRigPlayer LDArm3DMath LDArm3DYoke LDArm3DWeb LDArm3DFingers LDArm3D LDFaceValues LDPerformance LDWordMotion LDHeadWiring LDFaceDrive LDActor LDLocalServer LDCameraLink LDLively LDIrisArt LDEyes LDReact LDMouth LDStream LDIdle LDSpeak LDTalk LDTalkVoice LDTalkWire; do F="$F $S/$f.cs"; diff -q --strip-trailing-cr "$S/$f.cs" "$A/OpenekoLD/Scripts/$f.cs" > /dev/null || { echo "unity_test の写しが違う: $f"; exit 1; }; done
for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin OpenekoLipSync OpenekoEmotion OpenekoGaze OpenekoBlink OpenekoEars; do F="$F $O/$f.cs"; done
mcs $N -out:"$W/run.exe" "$W/run.cs" "$W/u.cs" "$W/more.cs" $F || exit 1
sed 's/public static class OpenekoRoot {.*/public static class OpenekoRoot { public static string Dir = "", AvatarName = "Avatar_LD"; }/; s/public static bool IsValidFolder(string s){return true;}/public static bool IsValidFolder(string s){return true;} public static bool CopyAsset(string a,string b){return true;} public static bool DeleteAsset(string a){return true;} public static UnityEngine.Object[] LoadAllAssetsAtPath(string a){return null;} public static void SaveAssets(){}/; s/public static class EditorUtility {/public static class EditorUtility { public static void RevealInFinder(string p){}/; s/^namespace UnityEditor {/namespace UnityEditor { public static class Selection { public static UnityEngine.Object activeGameObject; }/; s/public static class EditorSceneManager {/public static class EditorSceneManager { public static bool SaveScene(UnityEngine.SceneManagement.Scene s){return true;}/' "$HERE/fake_unity_editor.cs.txt" > "$W/ed.cs"
mcs -target:library $N -r:"$W/run.exe" -out:"$W/ed.dll" "$W/ed.cs" "$HERE/camera_editor.cs.txt" "$R/ld/unity/Editor/LDRigSetup.cs" "$R/ld/unity/Editor/LDCameraSetup.cs" "$R/ld/unity/Editor/LDArm3DSetup.cs" "$A/Editor/LDFaceTurnSetup.cs" || exit 1
for f in LDRigSetup LDCameraSetup LDArm3DSetup LDFaceEditor; do diff -q --strip-trailing-cr "$R/ld/unity/Editor/$f.cs" "$A/Editor/$f.cs" > /dev/null || { echo "unity_test の写しが違う: $f"; exit 1; }; done
echo "   通った"
# 渡しているシーン(scene_camera.unity)も、そのまま読んで動かす
READY=""; for c in $SCENES; do if [ -f "$A/LD/$c/scene_camera.unity" ]; then READY="$READY 渡すシーン_$c"; python3 "$HERE/rig_player_scene.py" scene "$A/LD/$c/scene_camera.unity" "$A/LD/$c/Rig/rig.json" "$W/渡すシーン_$c" || exit 1; fi; done
for c in $SCENES; do r="$R/chars/$c/rig/rig.json"; [ -f "$A/LD/$c/Rig/rig.json" ] && r="$A/LD/$c/Rig/rig.json"; python3 "$HERE/rig_player_scene.py" scene "$A/LD/$c/scene.unity" "$r" "$W/$c" || exit 1; done
X="mono --debug $W/run.exe"
{ for c in $SCENES; do for m in rig norig; do echo "drive $c $m"; echo "still $c 0 $m"; echo "still $c 1 $m"; echo "still $c 2 $m"; echo "live $c $m"; echo "eyes $c $m"; echo "mouth $c $m"; echo "react $c $m"; echo "words $c $m"; echo "manner $c $m"; done; echo "blink $c"; echo "act $c"; echo "wire $c"; echo "stream $c"; done; for c in $READY; do echo "drive $c rig"; echo "act $c"; echo "words $c rig"; echo "live $c rig"; echo "eyes $c rig"; echo "mouth $c rig"; echo "react $c rig"; echo "manner $c rig"; done; } > "$W/jobs"
cat > "$W/job.sh" <<'SH'
W=$1; k=$2; c=$3; o="$W/$k.$c.$4$5"; X="mono --debug $W/run.exe"
case $k in drive) $X drive "$W/$c" $4;; still) $X still "$W/$c" $4 $5 "$o.txt";; act) $X act "$W/$c" "$W/act_$c";; live) $X live "$W/$c" $4;; eyes) $X eyes "$W/$c" $4;; mouth) $X mouth "$W/$c" $4;; react) $X react "$W/$c" $4;; blink) $X blink "$W/$c";; words) $X words "$W/$c" $4 "$LDA" "$o.txt";; manner) $X manner "$W/$c" $4 "$LDA";; wire) $X wire "$W/$c";; stream) $X stream "$W/$c";; esac > "$o.log" 2>&1; echo $? > "$o.rc"
SH
export LDA="$A/StreamingAssets"; xargs -P "$(nproc)" -L 1 sh "$W/job.sh" "$W" < "$W/jobs"
bad=0; show() { cat "$W/$1.log"; [ "$(cat "$W/$1.rc")" = 0 ] || bad=1; }
echo "== 2) 付けただけなら、何も変わらない"
# うなずきの一覧が場面に無いキャラは、顔の土台が同じ形の網目に替わる(OpenekoChin。美鈴などは初めから)。その所だけは、描いた絵が同じかで比べる
python3 - "$W" $SCENES <<'PY' || bad=1
import re, sys
import numpy as np
W, bad = sys.argv[1], 0; read = lambda f: np.frombuffer(open(f, 'rb').read()[8:], np.uint8).astype(int)
for c in sys.argv[2:]:
    for m in ('rig', 'norig'):
      for z, name in ('1', '付けただけ'), ('2', '「生きて見える動き」「目の動き」「目の反応」「口の形」「しぐさ」「喋る動き」を付けて切る'):
        a, b = (open(f'{W}/still.{c}.{k}{m}.txt').read().split('\n') for k in '0' + z); same = a == b; more = ''
        if not same:
            skip = re.compile(r'/face_base( R |/face_base_soft )'); same = len(a) > 100 and [l for l in a if not skip.search(l)] == [l for l in b if not skip.search(l)]; more = '、顔の土台は網目に替わる'
        d = np.abs(read(f'{W}/still.{c}.0{m}.txt.rgb') - read(f'{W}/still.{c}.{z}{m}.txt.rgb')).max(); ok = same and len(a) > 100 and d <= 3; bad |= not ok
        print(f'   {c}({m}、{name}): 位置と網目 {"同じ" if same else "違う"}({len(a)} 行{more})、絵の差 最大 {d}/255  {"合格" if ok else "不合格"}')
sys.exit(bad)
PY
echo "== 3) カメラの値で動く"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "drive.$c.rig"; echo " [$c 全身リグなし]"; show "drive.$c.norig"; done
for c in $READY; do echo " [$c]"; show "drive.$c.rig"; done
echo "== 4) 録画・動きと表情"; for c in $SCENES $READY; do echo " [$c]"; show "act.$c."; done
echo "== 4b) 生きて見える動き(まばたきの間・くり返さない揺れ・目の後に頭・跳ねる・笑った口)"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "live.$c.rig"; echo " [$c 全身リグなし]"; show "live.$c.norig"; done; for c in $READY; do echo " [$c]"; show "live.$c.rig"; done
echo "== 4c) 目の動き9つ(LDEyes)"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "eyes.$c.rig"; echo " [$c 全身リグなし]"; show "eyes.$c.norig"; done; for c in $READY; do echo " [$c]"; show "eyes.$c.rig"; done
echo "== 4d) 口の形(LDMouth)と、足をつけた息・揺れ(LDLively)"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "mouth.$c.rig"; echo " [$c 全身リグなし]"; show "mouth.$c.norig"; done; for c in $READY; do echo " [$c]"; show "mouth.$c.rig"; done
echo "== 4e) 光と気持ちの目の反応5つ(LDReact)"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "react.$c.rig"; echo " [$c 全身リグなし]"; show "react.$c.norig"; done; for c in $READY; do echo " [$c]"; show "react.$c.rig"; done
echo "== 4f) まばたきの途中の形"; for c in $SCENES; do echo " [$c]"; show "blink.$c."; done
echo "== 4f2) 言葉で足した動き"; python3 "$R/ld/motion.py" | tail -1; python3 "$R/ld/motion.py" > /dev/null || bad=1
for c in $SCENES; do echo " [$c 全身リグあり]"; show "words.$c.rig"; echo " [$c 全身リグなし]"; show "words.$c.norig"; done; for c in $READY; do echo " [$c]"; show "words.$c.rig"; done
python3 "$HERE/word_motion_compare.py" "$W/words.$(echo $SCENES | cut -d' ' -f1).rig.txt" || bad=1
echo "== 4g) ふだんのしぐさ(LDIdle)と、喋る時の口と頭(LDSpeak)"; for c in $SCENES; do echo " [$c 全身リグあり]"; show "manner.$c.rig"; echo " [$c 全身リグなし]"; show "manner.$c.norig"; done; for c in $READY; do echo " [$c]"; show "manner.$c.rig"; done
if command -v node > /dev/null; then echo "== 4h) 手を上げた時の体(ld-arms.js)"; node "$HERE/arms_check.mjs" || bad=1; fi
echo "== 5) 部品の一覧"; for c in $SCENES; do echo " [$c]"; show "wire.$c."; done
echo "== 5b) 配信用の背景(LDStream)"; for c in $SCENES; do echo " [$c]"; show "stream.$c."; done
if command -v node > /dev/null; then
  echo "== 6) ブラウザとつなぐ"; c=$(echo $READY $SCENES | cut -d' ' -f1); rm -rf "$W/serve"; mkdir -p "$W/serve"
  $X serve "$W/$c" "$W/serve" 14 "$A/StreamingAssets" > "$W/serve.log" 2>&1 & p=$!
  node "$HERE/camera_talk.mjs" "$W/serve.log" || bad=1; wait $p || { tail -5 "$W/serve.log"; bad=1; }
fi
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"
exit $bad
