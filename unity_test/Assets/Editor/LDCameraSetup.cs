// LD/18 カメラで動かす: 今開いているキャラのシーンの写し(scene_camera.unity)を作り、カメラ・録画・表情の部品(LDCameraLink・LDActor・LDFaceDrive)を付ける。
// LD/19 配信用のアプリにする: 今のシーンを Windows のアプリにする(OBS で背景を透明にして映す時だけ要る)。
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
    public static void Build() { Make(true); }

    /// <summary>今開いているキャラのシーンから scene_camera を作り、素材のある部品を全部付ける。ask: もうある写しを作り直す前に聞く</summary>
    internal static bool Make(bool ask)
    {
        string scene = EditorSceneManager.GetActiveScene().path ?? "";
        if (scene == "") { Say("キャラのシーン(例: Assets/LD/OpenekoFull/scene.unity)を開いてから押してください。"); return false; }
        if (Avatar() == null) { Say("シーンにアバターがありません。先に「LD > 1 組み立て」を押してください。"); return false; }
        if (!File.Exists(Path.Combine(Application.streamingAssetsPath, "LDCamera/index.html"))) { Say("カメラの画面がありません。リポジトリの unity_test/Assets/StreamingAssets/LDCamera を、このプロジェクトの同じ場所へ写してください。"); return false; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return false;
        string dir = Path.GetDirectoryName(scene).Replace('\\', '/'), copy = dir + "/" + SceneName;
        if (scene != copy)
        {
            if (ask && File.Exists(copy) && !EditorUtility.DisplayDialog(Title, copy + " を、今のシーンから作り直します。\nこの写しで手で直した数値は消えます。", "作り直す", "やめる")) return false;
            if (!AssetDatabase.CopyAsset(scene, copy)) { AssetDatabase.DeleteAsset(copy); if (!AssetDatabase.CopyAsset(scene, copy)) { Say("シーンの写しを作れませんでした: " + copy); return false; } }
            EditorSceneManager.OpenScene(copy);
        }
        var avatar = Avatar(); if (avatar == null) return false;
        if (avatar.GetComponent<LDRigPlayer>() == null && File.Exists(dir + "/Rig/rig.json")) LDRigSetup.AttachFrom(avatar, dir).showButtons = false;   // 動きは、ブラウザの画面から選ぶ
        if (avatar.GetComponent<LDArm3D>() == null && avatar.GetComponent<LDRigPlayer>() != null) LDArm3DSetup.Attach(avatar, dir);   // Rig/arm3d があれば立体の腕
        if (avatar.GetComponent<LDFaceTurn>() == null && File.Exists(dir + "/Layout/ld_faceturn.json")) LDFaceTurnSetup.Setup();
        var link = Attach(avatar); EditorSceneManager.MarkSceneDirty(avatar.scene); EditorSceneManager.SaveScene(avatar.scene); Selection.activeGameObject = avatar;
        Debug.Log("[LD カメラ] " + copy + " に付けました。再生すると、ブラウザにカメラの画面が開きます。", link);
        return true;
    }

    /// <summary>アバターに部品を付ける(もうあれば、つなぎ先だけを入れ直す)</summary>
    public static LDCameraLink Attach(GameObject avatar)
    {
        var d = Get<LDFaceDrive>(avatar); var a = Get<LDActor>(avatar); var l = Get<LDCameraLink>(avatar); a.drive = d; l.drive = d; l.actor = a; Get<LDLively>(avatar); Get<LDEyes>(avatar); Get<LDReact>(avatar); Get<LDMouth>(avatar); Get<LDStream>(avatar); Get<LDIdle>(avatar); Get<LDSpeak>(avatar);
        EditorUtility.SetDirty(d); EditorUtility.SetDirty(a); EditorUtility.SetDirty(l); return l;
    }
    static T Get<T>(GameObject g) where T : MonoBehaviour, new() { var c = g.GetComponent<T>(); return c != null ? c : g.AddComponent<T>(); }
    
    // ---------------------------------------------------------------- 配信用のアプリ
    /// <summary>今開いているシーンを、Windows のアプリ(LD.exe)にする。背景を透明にして OBS へ映すために使う。</summary>
    [MenuItem("LD/19 配信用のアプリにする (Build)", false, 19)]
    public static void BuildApp()
    {
        string scene = EditorSceneManager.GetActiveScene().path ?? ""; if (scene == "" || Avatar() == null) { Say("キャラのシーン(例: Assets/LD/OpenekoFull/scene_camera.unity)を開いてから押してください。"); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        string name = Path.GetFileName(Path.GetDirectoryName(scene)), root = Path.GetFullPath(Path.Combine(Application.dataPath, "../../LD_Stream")), exe = Path.Combine(Path.Combine(root, name), "LD_" + name + ".exe");
        if (Avatar().GetComponent<LDStream>() == null) { Get<LDStream>(Avatar()); EditorSceneManager.MarkSceneDirty(Avatar().scene); EditorSceneManager.SaveScene(Avatar().scene); }
        foreach (var s in new[] { "LD/Shadow", "LD/ShadowTurn", "LD/FaceLayer", "LD/Arm3D", "LD/Arm3DLine", "LD/Arm3DHand", "LD/Arm3DCrease" }) Include(s);
        var mode = PlayerSettings.fullScreenMode; int w = PlayerSettings.defaultScreenWidth, h = PlayerSettings.defaultScreenHeight; bool back = PlayerSettings.runInBackground, size = PlayerSettings.resizableWindow, flip = PlayerSettings.useFlipModelSwapchain; string product = PlayerSettings.productName; bool ok = false;
        try
        {
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed; PlayerSettings.defaultScreenWidth = 1280; PlayerSettings.defaultScreenHeight = 720; PlayerSettings.runInBackground = true; PlayerSettings.resizableWindow = true; PlayerSettings.useFlipModelSwapchain = false; PlayerSettings.productName = "LD " + name;   // flip だと、背景の透明が残らないことがある
            Directory.CreateDirectory(Path.GetDirectoryName(exe)); var r = BuildPipeline.BuildPlayer(new[] { scene }, exe, BuildTarget.StandaloneWindows64, BuildOptions.None); ok = r.summary.result == UnityEditor.Build.Reporting.BuildResult.Succeeded;
        }
        finally { PlayerSettings.fullScreenMode = mode; PlayerSettings.defaultScreenWidth = w; PlayerSettings.defaultScreenHeight = h; PlayerSettings.runInBackground = back; PlayerSettings.resizableWindow = size; PlayerSettings.useFlipModelSwapchain = flip; PlayerSettings.productName = product; }
        if (!ok) { Say("アプリを作れませんでした。Console の赤い文字を見てください。"); return; }
        Debug.Log("[LD 配信用] " + exe); EditorUtility.RevealInFinder(exe); Say("できました: " + exe + "\n\n開いて F11 を2回押すと、背景が透明になります。OBS では「ゲームキャプチャ」で選び、「透過を許可」を入れてください。");
    }
    // 名前で探すシェーダーは、いつも入れる物の一覧に足しておかないと、アプリに入らない
    static void Include(string shader)
    {
        var s = Shader.Find(shader); if (s == null) return; var g = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/GraphicsSettings.asset")[0]); var a = g.FindProperty("m_AlwaysIncludedShaders");
        for (int i = 0; i < a.arraySize; i++) if (a.GetArrayElementAtIndex(i).objectReferenceValue == s) return;
        a.InsertArrayElementAtIndex(a.arraySize); a.GetArrayElementAtIndex(a.arraySize - 1).objectReferenceValue = s; g.ApplyModifiedProperties(); AssetDatabase.SaveAssets();
    }
    static GameObject Avatar() { return GameObject.Find(OpenekoRoot.AvatarName); }
    static void Say(string s) { EditorUtility.DisplayDialog(Title, s, "OK"); }
}
