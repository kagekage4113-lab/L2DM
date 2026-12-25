#!/bin/sh
# rig.json を C#(LDRigAsset)と Python(store.py)で読み、同じ値・同じ絵の選び方になるかを確かめる(mono の mcs が要る)。
#   sh rig_check.sh [rig.json ...]   何も書かなければ chars の全員と samples
#   仮の Unity の型で組み立てるので、本物の Unity で動かした確認ではない。
set -e
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../../../.."; U="$R/ld/unity"; W=$(mktemp -d); trap 'rm -r "$W"' EXIT
[ $# -gt 0 ] || set -- "$R"/chars/*/rig/rig.json "$HERE"/../samples/*/rig/rig.json
echo "== 1) 組み立て(仮の Unity の型)"
cp "$HERE/fake_unity.cs.txt" "$W/f.cs"; cp "$HERE/rig_run.cs.txt" "$W/r.cs"
mcs -langversion:7.2 -target:library -nowarn:0649 -out:"$W/u.dll" "$W/f.cs"
mcs -langversion:7.2 -target:library -r:"$W/u.dll" -out:"$W/rt.dll" "$U/Scripts/LDLabel.cs" "$U/Scripts/LDRigAsset.cs"
mcs -langversion:7.2 -target:library -r:"$W/u.dll" -r:"$W/rt.dll" -out:"$W/e.dll" "$U/Editor/LDRigImport.cs"
mcs -langversion:7.2 -r:"$W/u.dll" -r:"$W/rt.dll" -out:"$W/r.exe" "$W/r.cs"; echo "   通った"
echo "== 2) 読んだ値と、絵の選び方"
python3 -B "$HERE/rig_compare.py" write "$W/q.txt" "$W/py.txt" "$W" "$@"
LANG=C.UTF-8 mono "$W/r.exe" "$W/q.txt" "$W/cs.txt"
python3 -B "$HERE/rig_compare.py" compare "$W/q.txt" "$W/py.txt" "$W/cs.txt"
