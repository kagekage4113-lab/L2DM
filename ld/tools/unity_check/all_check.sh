#!/bin/sh
# 「1回で全部入る」を確かめる: まっさらな所へ ld.py install → メニュー「LD > 全部まとめて作る」→ 付いた物の一覧(mono の mcs と python3 が要る。本物の Unity は使わない)。
#   1) chars/<キャラ> の写しから、空のプロジェクトへ入れる。骨・脚・立体の腕・顔の向きまでそろうか
#   2) メニューを仮の UnityEditor で最後まで動かす。全部の部品が付くか、付かない物の訳が出るか、2回目に二重に付けないか
#   腕と手の動きそのものは arm3d_check.sh で見る
#   使い方: sh all_check.sh [<作業フォルダ>] [<キャラ> ...]     SKIP1=1 で、前に 1) をした作業フォルダの 2) だけをもう一度
HERE=$(cd "$(dirname "$0")" && pwd); R=$(cd "$HERE/../../.." && pwd); W=${1:-$(mktemp -d)}; [ $# -gt 0 ] && shift; mkdir -p "$W"; W=$(cd "$W" && pwd); export LANG=C.UTF-8; A="$R/unity_test/Assets"; S="$R/ld/unity/Scripts"; E="$R/ld/unity/Editor"; N="-nowarn:0169,0649,0414,0219,0109,0108,0660,0661,0067,1717"; bad=0
CHARS=${*:-OpenekoFull Meiling Sanae}; P="$W/project"; mkdir -p "$P/Assets/LD" "$P/Assets/StreamingAssets" "$W/chars"; cp -r "$A/StreamingAssets/LDCamera" "$P/Assets/StreamingAssets/"; cp -r "$A/OpenekoLD" "$P/Assets/"
if [ -z "$SKIP1" ]; then
echo "== 1) 空のプロジェクトへ、1回で入れる"
for c in $CHARS; do cp -r "$R/chars/$c" "$W/chars/"; done
echo $CHARS | tr ' ' '\n' | xargs -P "$(nproc)" -I{} sh -c 'cd "$0/ld" && python3 ld.py install "$1/chars/{}" "$1/project" > "$1/{}.in.log" 2>&1 || echo "止まった" >> "$1/{}.in.log"' "$R" "$W"
for c in $CHARS; do sed 's/^/   /' "$W/$c.in.log"; d="$P/Assets/LD/$c"; for f in Layout/ld_faceturn.json Layout/ld_install.json Rig/rig.json Rig/legs/legs.json; do [ -s "$d/$f" ] || { echo "   $c: $f が無い  不合格"; bad=1; }; done; [ -s "$A/LD/$c/Rig/arm3d/arm3d.json" ] && [ ! -s "$d/Rig/arm3d/arm3d.json" ] && { echo "   $c: 立体の腕が無い  不合格"; bad=1; }; done
python3 - "$A/LD" "$P/Assets/LD" $CHARS <<'PY' || bad=1
import json, os, sys
bad = 0
for c in sys.argv[3:]:      # 今ある場面の腕と、袖の長さ・太さが同じか(測り直しの小さな差だけを許す)
    f = [f'{r}/{c}/Rig/arm3d/arm3d.json' for r in sys.argv[1:3]]
    if not all(map(os.path.exists, f)): continue
    a, b = [json.load(open(x, encoding='utf-8'))['arms'] for x in f]; d = max(abs(p[k] / q[k] - 1) for p, q in zip(a, b) for k in ('sleeveEnd', 'sleeveHalf')); bad |= d > .03; print(f'   {c}: 今の腕との、袖の長さ・太さの差 {d:.1%}' + ('  不合格' if d > .03 else '  合格'))
sys.exit(bad)
PY
fi
echo "== 2) メニュー「全部まとめて作る」"
python3 "$HERE/camera_prep.py" "$HERE/rig_player_unity.cs.txt" "$W/u.cs" || exit 1; cp "$HERE/camera_unity.cs.txt" "$W/more.cs"; cp "$HERE/all_editor.cs.txt" "$W/all.cs"; sed -n '/^namespace UnityEditor/,$p' "$HERE/camera_editor.cs.txt" > "$W/app.cs"; sed -i '1i using UnityEngine;' "$W/app.cs"
F=""; for f in $(sed -n 's/^F=""; for f in \(.*\); do F=.*diff.*/\1/p' "$HERE/camera_check.sh"); do F="$F $S/$f.cs"; done; for f in OpenekoMotion OpenekoSoftBody OpenekoNeck OpenekoHeadTurn OpenekoChin OpenekoLipSync OpenekoEmotion OpenekoGaze OpenekoBlink OpenekoEars; do F="$F $A/Openeko/Scripts/$f.cs"; done
for f in LDAllSetup LDCameraSetup LDRigSetup LDArm3DSetup LDFaceTurnSetup OpenekoRoot; do F="$F $E/$f.cs"; done
for f in LDAllSetup LDCameraSetup LDMotionSetup OpenekoSpriteImport; do diff -q --strip-trailing-cr "$E/$f.cs" "$A/Editor/$f.cs" > /dev/null || { echo "unity_test の写しが違う: $f"; exit 1; }; done
mcs $N -out:"$W/all.exe" "$W/all.cs" "$W/app.cs" "$W/u.cs" "$W/more.cs" $F || exit 1
for c in $CHARS; do echo " [$c]"; grep -q "m_Name: Avatar" "$A/LD/$c/scene.unity" 2> /dev/null || { echo "   今の組み立て方の場面がまだ無いキャラなので、メニューの確かめは飛ばす"; continue; }; python3 "$HERE/rig_player_scene.py" scene "$A/LD/$c/scene.unity" "$P/Assets/LD/$c/Rig/rig.json" "$W/stage_$c" > /dev/null || exit 1; mono --debug "$W/all.exe" "$P" "$W/stage_$c" "$c" || bad=1; done
[ $bad = 0 ] && echo "すべて合格" || echo "不合格あり"; exit $bad
