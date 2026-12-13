#!/bin/sh
# LD > 11・13・13b を押す順番を変えても同じ形になるか(仮の Unity の型で、本物の LDFollowLink と LDMeshClothSetup の切り替えを動かす)
# 使い方: sh ld/tools/unity_check/order_check.sh   (mcs と mono が要る)
set -e
D=$(cd "$(dirname "$0")" && pwd)
U="$D/../../unity"
W=$(mktemp -d)
{
  echo 'using System.Collections.Generic; using UnityEditor; using UnityEngine; using Openeko;'
  echo 'public static class LDMeshClothSetup {'
  awk '/public static string Switch\(/{p=1} /Layout\/autocloth_<部品名>.json を集める/{p=0} p' "$U/Editor/LDMeshClothSetup.cs"
  echo '}'
} > "$W/setup_extract.cs"
cp "$D/order_stubs.cs.txt" "$W/stubs.cs"; cp "$D/order_test.cs.txt" "$W/test.cs"
mcs -out:"$W/t.exe" "$W/stubs.cs" "$U/Editor/LDFollowLink.cs" "$W/setup_extract.cs" "$W/test.cs" >/dev/null
LANG=C.UTF-8 mono "$W/t.exe"
