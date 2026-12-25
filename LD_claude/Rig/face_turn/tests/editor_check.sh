#!/bin/sh
# メニュー(LDFaceTurnSetup)を、仮の Unity の型で組み立てる(型・名前の誤りが無いか)。本物の Unity で組み立てた確認ではない。
set -e
H=$(cd "$(dirname "$0")" && pwd); U="$H/../../../../ld/unity"; W=$(mktemp -d)
cp "$H/fake_unity.cs.txt" "$W/u.cs"
cat > "$W/e.cs" <<'C'
using UnityEngine;
namespace UnityEditor { public class MenuItem : System.Attribute { public MenuItem(string s,bool b,int i){} } public static class EditorUtility { public static bool DisplayDialog(string a,string b,string c){return true;} public static void SetDirty(Object o){} } public static class AssetDatabase { public static T LoadAssetAtPath<T>(string p) where T:Object {return null;} } public static class Undo { public static T AddComponent<T>(GameObject g) where T:Component,new() {return g.AddComponent<T>();} public static void RecordObject(Object o,string s){} } public static class Selection { public static GameObject activeGameObject; } }
namespace UnityEditor.SceneManagement { public static class EditorSceneManager { public static void MarkSceneDirty(object s){} } }
namespace Openeko { public class OpenekoHeadTurn : MonoBehaviour {} }
public static class OpenekoRoot { public static string AvatarName="", Dir=""; }
C
sed -i 's/public class GameObject : Object {/public class GameObject : Object { public object scene; public static GameObject Find(string s){return null;}/' "$W/u.cs"
mcs -target:library -warn:0 -out:"$W/x.dll" "$W/u.cs" "$W/e.cs" "$U/Scripts/LDLabel.cs" "$U/Scripts/LDKeyformMesh.cs" "$U/Scripts/LDFaceTurn.cs" "$U/Editor/LDFaceTurnSetup.cs"
echo "メニューの組み立て(仮の型): 通った"
