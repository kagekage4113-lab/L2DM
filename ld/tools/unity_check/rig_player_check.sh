#!/bin/sh
# 全身を1つにつなぐ部品(LDRigPlayer)を Unity の無い所で確かめる(mono の mcs と python3・numpy・pillow・pyyaml が要る)。
#   1) 仮の Unity(足し算・回転・親子・実行順は本物と同じ計算)で組み立てる。本物の Unity で組み立てた確認ではない。
#   2) unity_test の場面をそのまま読んで動かし、LDRigPlayer を通した網目・腕を、解き(LDRigSolver)と列(LDRigChain)・腕(LDArmIK)を別々に呼んだ答えと比べる。
#   3) 入れただけの見た目、感情の名前、顔の向き、つかむ操作。
#   4) 切ったままの時に変化が 0 か、動かしてから切った時に元へ戻るか。
#   5) 分けた脚の絵(rig.legs)を入れた時: 立ち姿は元の絵のまま、脚・体の網目が別々に曲げた答えと同じ、裏返り。襟の高さが Python(ld/rig/neckspine.py)と同じか
#   使い方: sh rig_player_check.sh [<作業フォルダ>]     絵も出す時: DRAW=1 sh rig_player_check.sh <作業フォルダ>
#   キャラの追加: SCENES="名前 ..." (unity_test/Assets/LD/<名前>/scene.unity と chars/<名前>/rig/rig.json を使う)
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../.."; S="$R/ld/unity/Scripts"; O="$R/unity_test/Assets/Openeko/Scripts"; A="$R/unity_test/Assets"
W=${1:-$(mktemp -d)}; mkdir -p "$W"; export LANG=C.UTF-8; N="-nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717"
SCENES=${SCENES-Meiling Reimu Mokou Alice Sakuya Marisa Sanae Reisen OpenekoFull Openeko}
echo "== 1) 組み立て(仮の Unity の型)"
cp "$HERE/rig_player_unity.cs.txt" "$W/u.cs"; cp "$HERE/rig_player_run.cs.txt" "$W/run.cs"
# 目・眉は動かさないので、LDFace は表情の一覧(本物から写す)だけの物にする
python3 - "$S/LDFace.cs" "$W/face.cs" <<'PY' || exit 1
import re, sys
e = re.search(r'public enum Expression\s*\{.*?\n        \}', open(sys.argv[1], encoding='utf8').read(), re.S).group(0)
open(sys.argv[2], 'w', encoding='utf8').write('using UnityEngine; namespace OpenekoLD { public class LDFace : MonoBehaviour { ' + e + ' public Expression expression; public float gazeLimit = 7f, lidAddL, lidAddR, smileAdd, browHeightAdd, browInnerAdd; public Vector2 gaze; } }')
PY
F=""; for f in LDLabel LDArmIK LDArmMesh LDArmMeshMath LDElbowProfile LDArmDetail LDArmHinge LDHandMath LDHandSwitch LDArmOverlap LDArmOverlapMath LDShadow LDFaceTurn LDKeyformMesh LDRigHinge LDRigSeam LDRigMeshTools LDRigBones LDRigChain LDRigPartMesh LDRigAsset LDRigSolver LDRigSolverCore LDRigNeck LDPose LDGesture LDFingers LDPosePlayer LDRigFaceHook LDRigBodyShape LDRigCollar LDRigLegArt LDRigPlayer; do F="$F $S/$f.cs"; done
for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin; do F="$F $O/$f.cs"; done
mcs $N -out:"$W/run.exe" "$W/run.cs" "$W/u.cs" "$W/face.cs" $F || exit 1
sed 's/public static class OpenekoRoot {.*/public static class OpenekoRoot { public static string Dir = "", AvatarName = "Avatar_LD"; }/; s/public static bool IsValidFolder(string s){return true;}/public static bool IsValidFolder(string s){return true;} public static bool CopyAsset(string a,string b){return true;} public static bool DeleteAsset(string a){return true;}/; s/^namespace UnityEditor {/namespace UnityEditor { public static class Selection { public static UnityEngine.Object activeGameObject; }/; s/public static class EditorSceneManager {/public static class EditorSceneManager { public static bool SaveScene(UnityEngine.SceneManagement.Scene s){return true;}/' "$HERE/fake_unity_editor.cs.txt" > "$W/ed.cs"
mcs -target:library $N -r:"$W/run.exe" -out:"$W/ed.dll" "$W/ed.cs" "$R/ld/unity/Editor/LDRigSetup.cs" || exit 1
for f in LDRigNeck LDRigPlayer LDRigFaceHook LDRigBodyShape LDRigCollar LDRigLegArt; do cmp -s "$S/$f.cs" "$A/OpenekoLD/Scripts/$f.cs" || { echo "unity_test の写しが違う: $f"; exit 1; }; done
echo "   通った"
P() { python3 "$HERE/rig_player_scene.py" "$@"; }
P scene "$A/LD/Youmu04/scene.unity" "$A/LD/Youmu04/Rig/rig.json" "$W/Youmu04" && P scene "$A/LD/Youmu04/scene_rig.unity" "$A/LD/Youmu04/Rig/rig.json" "$W/見本の場面" && P arm "$A/OpenekoLD/ArmIK/Mokou" "$R/LD_claude/Rig/store/samples/Mokou_Arm/rig/rig.json" "$W/Mokou_Arm" || exit 1
for c in $SCENES; do P scene "$A/LD/$c/scene.unity" "$R/chars/$c/rig/rig.json" "$W/$c" || exit 1; done
LEGS="Flandre Chen Cirno"; COLLAR="$LEGS Alice Marisa Sakuya Mokou Kokoro Remilia"   # 襟は、Python と同じ部品の並びで測って比べる(場面では首の置き場所が数 px 違うことがある)
for c in $COLLAR; do P layout "$R/chars/$c/out/unity" "$R/chars/$c/rig/rig.json" "$W/脚_$c" || exit 1; done
# 互いに関係の無い確かめを、並べて動かす
{ for c in Youmu04 Mokou_Arm $SCENES; do echo "same $c"; echo "dance $c"; done; for c in Youmu04 見本の場面 Mokou_Arm Meiling Reimu; do [ -d "$W/$c" ] && echo "use $c"; done
  for c in Youmu04 Mokou_Arm Meiling; do [ -d "$W/$c" ] && for m in none off onoff; do echo "dump $c $m"; done; done
  echo "legs Youmu04"; for c in $LEGS; do echo "legs 脚_$c"; done; for c in $COLLAR; do echo "collar 脚_$c"; done; } > "$W/jobs"
cat > "$W/job.sh" <<'SH'
W=$1; if [ "$2" = dump ]; then mono --debug "$W/run.exe" dump "$W/$3" "$4" "$W/$3.$4.txt" > "$W/dump.$3.$4.log" 2>&1; else mono --debug "$W/run.exe" "$2" "$W/$3" > "$W/$2.$3.log" 2>&1; fi; echo $? > "$W/$2.$3$4.rc"
SH
xargs -P "$(nproc)" -L 1 sh "$W/job.sh" "$W" < "$W/jobs"
bad=0
echo "== 2) 別々に呼んだ答えとの差"; for c in Youmu04 Mokou_Arm $SCENES; do echo " [$c]"; cat "$W/same.$c.log"; [ "$(cat "$W/same.$c.rc")" = 0 ] || bad=1; done
echo "== 3) 入れただけの見た目・感情・顔の向き・つかむ"; for c in Youmu04 見本の場面 Mokou_Arm Meiling Reimu; do [ -d "$W/$c" ] || continue; echo " [$c]"; cat "$W/use.$c.log"; [ "$(cat "$W/use.$c.rc")" = 0 ] || bad=1; done
echo "== 3b) ダンス(名前で呼ぶくり返しの動き)"; for c in Youmu04 Mokou_Arm $SCENES; do echo " [$c]"; cat "$W/dance.$c.log"; [ "$(cat "$W/dance.$c.rc")" = 0 ] || bad=1; done
echo "== 4) 切った時"; for c in Youmu04 Mokou_Arm Meiling; do [ -d "$W/$c" ] || continue; echo " [$c]"; python3 "$HERE/rig_player_compare.py" "$W/$c.none.txt" "$W/$c.off.txt" exact || bad=1; python3 "$HERE/rig_player_compare.py" "$W/$c.none.txt" "$W/$c.onoff.txt" settle || bad=1; done
echo "== 5) 分けた脚の絵・襟"; for c in Youmu04 脚_Flandre 脚_Chen 脚_Cirno; do echo " [$c]"; cat "$W/legs.$c.log"; [ "$(cat "$W/legs.$c.rc")" = 0 ] || bad=1; done
python3 - "$W" "$R" <<'PY' || bad=1
import glob, json, os, sys
W, R = sys.argv[1:]; n = d = 0
for f in sorted(glob.glob(W + '/collar.*.log')):
    c = os.path.basename(f)[7:-4].split('_', 1)[1]; j = json.load(open(f'{R}/chars/{c}/rig/generated/legs/legs.json'))['neck']; v = open(f).read().split()
    if j is None or v == ['-']: d = max(d, 0 if j is None and v == ['-'] else 99); n += 1; continue
    d = max([d] + [abs(float(a) - b) for a, b in zip(v, [j['cx'], j['half']] + j['top'] + j['edge'])]); n += 1
print(f'   襟の高さと首の縁: {n} 体で Python との差 最大 {d:.2f}px  ' + ('合格' if n and d <= 1 else '不合格')); sys.exit(0 if n and d <= 1 else 1)
PY
if [ -n "$DRAW" ]; then
  for c in ${DRAWS:-Youmu04 Mokou_Arm Meiling Reimu}; do (mono "$W/run.exe" draw "$W/$c" "$W/draw_$c" 28 腰を落とす,頭を引く,手を伸ばす,振り向く,悩む && python3 "$HERE/rig_player_draw.py" "$W/draw_$c" "$W/$c.jpg" 腰を落とす,頭を引く,手を伸ばす,振り向く,悩む) & done; wait
fi
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"
exit $bad
