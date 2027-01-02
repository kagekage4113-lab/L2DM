// LD をほかの Unity プロジェクトで使う時の道具。持っていく方は python ld/carry.py(LD の画面の「ほかの Unity へ持っていく」)。
//   LD > 入っている物を調べる      … 仕組みのファイルと、キャラごとの素材・場面・付いている部品を見て、○ と × で出す。何も変えない
//   LD > 今の場面にキャラを置く    … 選んだキャラの scene_camera から、組み立て済みのアバターを丸ごと、今開いている場面へ移す。元の場面は変えない
using System.Collections.Generic;
using System.IO;
using Openeko;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

public static class LDCarrySetup
{
    const string State = "Assets/OpenekoLD/ld_system.json", Place = "LD 今の場面にキャラを置く";
    static readonly string[,] Parts = { { "部品の絵", "Layout/rough_layout.json" }, { "骨(体の動き・ダンス)", "Rig/rig.json" }, { "1本ずつ分けた脚", "Rig/legs/legs.json" }, { "立体の腕と手", "Rig/arm3d/arm3d.json" }, { "顔の向き", "Layout/ld_faceturn.json" }, { "組み立てた場面", "scene_camera.unity" } };

    [MenuItem("LD/入っている物を調べる", false, -19)]
    public static void Look() { string s = List(); Debug.Log("[LD] 入っている物\n" + s); EditorUtility.DisplayDialog("LD 入っている物", s, "OK"); }

    /// <summary>仕組みとキャラの、入っている物と足りない物の一覧</summary>
    public static string List()
    {
        string s = "";
        if (File.Exists(State))
        {
            s = "LD の仕組み"; string t = File.ReadAllText(State); int n = 0; var gone = new List<string>();
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(t, "^\\s+\"([^\"]+)\",?\\s*$", System.Text.RegularExpressions.RegexOptions.Multiline)) { n++; if (!File.Exists("Assets/" + m.Groups[1].Value)) gone.Add(m.Groups[1].Value); }
            s += gone.Count == 0 ? "\n  ○ " + n + "個 全部ある" : "\n  × " + n + "個のうち " + gone.Count + "個 無い(例: " + gone[0] + ")\n      LD の画面の「ほかの Unity へ持っていく」を、もう一度押すと入る";
        }
        foreach (var d in Directory.Exists("Assets/LD") ? Directory.GetDirectories("Assets/LD") : new string[0])
        {
            string dir = d.Replace('\\', '/'); if (!File.Exists(dir + "/Layout/rough_layout.json")) continue; s += (s != "" ? "\n" : "") + Path.GetFileName(dir); string on = "", off = "";
            for (int i = 0; i < Parts.GetLength(0); i++) { if (File.Exists(dir + "/" + Parts[i, 1])) on += (on != "" ? "・" : "") + Parts[i, 0]; else off += (off != "" ? "・" : "") + Parts[i, 0]; }
            s += (on != "" ? "\n  ○ " + on : "") + (off != "" ? "\n  × " + off : "");
        }
        return s != "" ? s : "LD のキャラがまだ入っていません(Assets/LD)。";
    }

    [MenuItem("LD/今の場面にキャラを置く (フォルダを選んでから)", false, -18)]
    public static void Put()
    {
        string dir = LDAllSetup.Folder(); if (dir == "") { Say("置きたい場面を開き、Project で Assets/LD/<キャラ名> のフォルダを選んでから押してください。"); return; }
        string from = dir + "/scene_camera.unity"; if (!File.Exists(from)) { Say(from + " がまだありません。先に「LD > 全部まとめて作る」を押してください。"); return; }
        var here = SceneManager.GetActiveScene(); if (here.path == from) { Say("キャラの元の場面が開いています。置きたい場面を開いてから押してください。"); return; }
        bool camera = Camera.main != null; var s = EditorSceneManager.OpenScene(from, OpenSceneMode.Additive); GameObject avatar = null, cam = null;
        foreach (var g in s.GetRootGameObjects()) { if (g.name == "Avatar_LD") avatar = g; else if (g.GetComponent<Camera>() != null) cam = g; }
        if (avatar != null)
        {
            SceneManager.MoveGameObjectToScene(avatar, here); avatar.name = "Avatar_LD_" + Path.GetFileName(dir); if (!camera && cam != null) SceneManager.MoveGameObjectToScene(cam, here);
            var link = avatar.GetComponent<LDCameraLink>(); if (link != null) { link.openBrowser = false; EditorUtility.SetDirty(link); }      // 自分の作品の中で、勝手にブラウザが開かないように
        }
        EditorSceneManager.CloseScene(s, true);      // 元の場面は保存しないで閉じる
        if (avatar == null) { Say(from + " にアバターがありません。「LD > 全部まとめて作る」で作り直してください。"); return; }
        SceneManager.SetActiveScene(here); EditorSceneManager.MarkSceneDirty(here); Selection.activeGameObject = avatar;
        Say(avatar.name + " を置きました。場面を保存してください。\n\n大きさと場所は、" + avatar.name + " の Transform で変えられます。" + (!camera && cam != null ? "\nカメラが無かったので、キャラの場面のカメラも入れました。" : "") + "\nカメラの画面(ブラウザ)は自分では開きません。使う時は LDCameraLink の「再生したら、カメラの画面をブラウザで開く」を入れます。");
    }
    static void Say(string s) { EditorUtility.DisplayDialog(Place, s, "OK"); }
}
