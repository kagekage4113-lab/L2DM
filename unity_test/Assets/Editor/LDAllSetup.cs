// LD > 全部まとめて作る: ld.py install(画面の「Unity に入れる」)で入れたキャラのフォルダを選んで、1回押す。
//   scene.unity を作って組み立て(LD > 0 と 1〜11)、その写し scene_camera.unity に、体の動き・立体の腕と手・顔の向き・カメラの部品を全部付ける(LD > 18)。
//   腕・脚・顔の向きは、素材(Rig/・Layout/)がある物だけ付ける。付かなかった物は、訳と一緒に最後に出す(Layout/ld_install.json)。どのキャラも同じ。
//   もう一度押すと、手で直した数値を残して、足りない部品だけを足す。組み立てから作り直すことも選べる。
using System.IO;
using Openeko;
using OpenekoLD;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDAllSetup
{
    [System.Serializable] class Item { public string name = "", note = ""; public int ok = 0; }
    [System.Serializable] class Doc { public Item[] items = null; }
    const string Title = "LD 全部まとめて作る";

    [MenuItem("LD/全部まとめて作る (フォルダを選んでから)", false, -20)]
    public static void Build()
    {
        string dir = Folder();
        if (dir == "") { Say("Project で Assets/LD/<キャラ名> のフォルダを選んでから押してください。\n(LD の画面の「Unity に入れる」、または python ld.py install で入れたフォルダ)"); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        AssetDatabase.Refresh();      // 入れたばかりの絵を取り込ませる
        string scene = dir + "/scene.unity", all = dir + "/scene_camera.unity"; bool again = false;
        if (File.Exists(all))
        {
            int q = EditorUtility.DisplayDialogComplex(Title, all + " がもうあります。\n\n「足りない物を足す」は、手で直した数値を残して、まだ付いていない部品だけを付けます。\n「作り直す」は、組み立てからやり直します。手で直した数値は消えます。", "足りない物を足す", "やめる", "作り直す");
            if (q == 1) return; again = q == 2;
        }
        if (File.Exists(all) && !again) EditorSceneManager.OpenScene(all);
        else
        {
            if (File.Exists(scene)) EditorSceneManager.OpenScene(scene);
            else EditorSceneManager.SaveScene(EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single), scene);
            if (again || Avatar() == null) { if (!LDMotionSetup.SetupNew()) { Say("組み立ての途中で止まりました。Console の赤い文字を見てください。"); return; } }
            EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene());
        }
        if (!LDCameraSetup.Make(false)) return;
        Say(Report(Avatar(), dir));
    }

    /// <summary>入った物と、入らなかった物の一覧</summary>
    public static string Report(GameObject avatar, string dir)
    {
        string on = "", off = ""; var j = AssetDatabase.LoadAssetAtPath<TextAsset>(dir + "/Layout/ld_install.json"); var doc = j != null ? JsonUtility.FromJson<Doc>(j.text) : null;
        System.Action<string, bool, string> line = (name, ok, key) =>
        {
            if (ok) { on += "\n  ○ " + name; return; }
            string why = ""; if (doc != null && doc.items != null) foreach (var i in doc.items) if (i.ok == 0 && i.name.StartsWith(key)) why = i.note;
            off += "\n  × " + name + (why != "" ? "\n      " + why : "");
        };
        var p = avatar.GetComponent<LDRigPlayer>();
        line("体の動き・姿勢・ダンス", p != null, "骨"); line("1本ずつ分けた脚", p != null && p.legsJson != null, "1本ずつ"); line("立体の腕と手", avatar.GetComponent<LDArm3D>() != null, "立体の腕"); line("顔の左右・上下の向き", avatar.GetComponent<LDFaceTurn>() != null, "顔の向き");
        line("目・口・表情・しぐさ・カメラ", avatar.GetComponent<LDFaceDrive>() != null, "");
        return dir + "/scene_camera.unity ができました。このまま再生してください。\n\n入った物:" + on + (off != "" ? "\n\n入らなかった物(無くても動きます):" + off : "");
    }

    // 選んでいる物(フォルダか、その中のファイル)から、キャラのフォルダを探す
    internal static string Folder()
    {
        string p = Selection.activeObject != null ? AssetDatabase.GetAssetPath(Selection.activeObject) : ""; if (string.IsNullOrEmpty(p) || !p.StartsWith("Assets/LD/")) return "";
        string[] s = p.Split('/'); string dir = "Assets/LD/" + s[2]; return File.Exists(dir + "/Layout/rough_layout.json") ? dir : "";
    }
    static GameObject Avatar() { return GameObject.Find("Avatar_LD"); }
    static void Say(string s) { EditorUtility.DisplayDialog(Title, s, "OK"); }
}
