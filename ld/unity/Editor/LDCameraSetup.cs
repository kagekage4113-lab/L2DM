// LD/18 カメラで動かす: 今開いているキャラのシーンの写し(scene_camera.unity)を作り、カメラ・録画・表情の部品(LDCameraLink・LDActor・LDFaceDrive)を付ける。
//   先に: LD のアバターを組み立てておく(LD > 1 組み立て)。Rig/rig.json があれば全身リグも、Layout/ld_faceturn.json があれば顔の向きも一緒に付ける。
//   元のシーンは変えない。もう一度押すと、写しのシーンでは足りない部品だけを付け足す(手で直した数値は残る)。どのキャラも同じ。
using System.IO;
using Openeko;
using OpenekoLD;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDCameraSetup
{
    const string Title = "LD カメラ", SceneName = "scene_camera.unity";

    [MenuItem("LD/18 カメラで動かす (Camera)", false, 18)]
    public static void Build()
    {
        string scene = EditorSceneManager.GetActiveScene().path ?? "";
        if (scene == "") { Say("キャラのシーン(例: Assets/LD/OpenekoFull/scene.unity)を開いてから押してください。"); return; }
        if (Avatar() == null) { Say("シーンにアバターがありません。先に「LD > 1 組み立て」を押してください。"); return; }
        if (!File.Exists(Path.Combine(Application.streamingAssetsPath, "LDCamera/index.html"))) { Say("カメラの画面がありません。リポジトリの unity_test/Assets/StreamingAssets/LDCamera を、このプロジェクトの同じ場所へ写してください。"); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        string dir = Path.GetDirectoryName(scene).Replace('\\', '/'), copy = dir + "/" + SceneName;
        if (scene != copy)
        {
            if (File.Exists(copy) && !EditorUtility.DisplayDialog(Title, copy + " を、今のシーンから作り直します。\nこの写しで手で直した数値は消えます。", "作り直す", "やめる")) return;
            if (!AssetDatabase.CopyAsset(scene, copy)) { AssetDatabase.DeleteAsset(copy); if (!AssetDatabase.CopyAsset(scene, copy)) { Say("シーンの写しを作れませんでした: " + copy); return; } }
            EditorSceneManager.OpenScene(copy);
        }
        var avatar = Avatar(); if (avatar == null) return;
        if (avatar.GetComponent<LDRigPlayer>() == null && File.Exists(dir + "/Rig/rig.json")) LDRigSetup.AttachFrom(avatar, dir).showButtons = false;   // 動きは、ブラウザの画面から選ぶ
        if (avatar.GetComponent<LDFaceTurn>() == null && File.Exists(dir + "/Layout/ld_faceturn.json")) LDFaceTurnSetup.Setup();
        var link = Attach(avatar); EditorSceneManager.MarkSceneDirty(avatar.scene); EditorSceneManager.SaveScene(avatar.scene); Selection.activeGameObject = avatar;
        Debug.Log("[LD カメラ] " + copy + " に付けました。再生すると、ブラウザにカメラの画面が開きます。", link);
    }

    /// <summary>アバターに部品を付ける(もうあれば、つなぎ先だけを入れ直す)</summary>
    public static LDCameraLink Attach(GameObject avatar)
    {
        var d = Get<LDFaceDrive>(avatar); var a = Get<LDActor>(avatar); var l = Get<LDCameraLink>(avatar); a.drive = d; l.drive = d; l.actor = a; Get<LDLively>(avatar); Get<LDEyes>(avatar);
        EditorUtility.SetDirty(d); EditorUtility.SetDirty(a); EditorUtility.SetDirty(l); return l;
    }
    static T Get<T>(GameObject g) where T : MonoBehaviour, new() { var c = g.GetComponent<T>(); return c != null ? c : g.AddComponent<T>(); }
    static GameObject Avatar() { return GameObject.Find(OpenekoRoot.AvatarName); }
    static void Say(string s) { EditorUtility.DisplayDialog(Title, s, "OK"); }
}
