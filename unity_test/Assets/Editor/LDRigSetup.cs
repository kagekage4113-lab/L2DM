// LD/16 全身リグ: 今開いているキャラのシーンの写し(scene_rig.unity)を作り、アバターに全身リグ(LDRigPlayer・LDRigSolver・LDPosePlayer)を付ける。
//   先に: LD のアバターを組み立てておく(LD > 1 組み立て)。シーンと同じフォルダの Rig/ に rig.json を入れておく(python ld.py rig <キャラ> --unity <プロジェクト>)。
//   元のシーンは変えない。もう一度押すと、写しのシーンでは部品だけを付け直す(手で直した数値は残る)。どのキャラも同じ。
using System.IO;
using Openeko;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDRigSetup
{
    const string Title = "LD 全身リグ", SceneName = "scene_rig.unity", PosesPath = "Assets/OpenekoLD/Poses/ld_poses.json";

    [MenuItem("LD/16 全身リグ/全身リグを付けたシーンを作る", false, 17)]
    public static void Build()
    {
        string scene = EditorSceneManager.GetActiveScene().path ?? "";
        if (scene == "") { Say("キャラのシーン(例: Assets/LD/Youmu04/scene.unity)を開いてから押してください。"); return; }
        string dir = Path.GetDirectoryName(scene).Replace('\\', '/'), rigPath = dir + "/Rig/rig.json";
        if (!File.Exists(rigPath)) { Say("骨と素材の一覧がありません: " + rigPath + "\n\npython ld.py rig <キャラ> --unity <プロジェクト> で入れてから押してください。"); return; }
        if (Avatar() == null) { Say("シーンにアバターがありません。先に「LD > 1 組み立て」を押してください。"); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        string copy = dir + "/" + SceneName;
        if (scene != copy)
        {
            if (File.Exists(copy) && !EditorUtility.DisplayDialog(Title, copy + " を、今のシーンから作り直します。\nこの写しで手で直した数値は消えます。", "作り直す", "やめる")) return;
            if (!AssetDatabase.CopyAsset(scene, copy)) { AssetDatabase.DeleteAsset(copy); if (!AssetDatabase.CopyAsset(scene, copy)) { Say("シーンの写しを作れませんでした: " + copy); return; } }
            EditorSceneManager.OpenScene(copy);
        }
        var avatar = Avatar(); if (avatar == null) return;
        var player = AttachFrom(avatar, dir);
        EditorSceneManager.MarkSceneDirty(avatar.scene); EditorSceneManager.SaveScene(avatar.scene); Selection.activeGameObject = avatar;
        Debug.Log("[LD 全身リグ] " + copy + " に付けました。再生して、頭・手・腰・足の丸をつかむか、左のボタンを押してください。", player);
    }

    /// <summary>キャラのフォルダの Rig/ にある物(rig.json・分けた脚の絵)で付ける</summary>
    public static LDRigPlayer AttachFrom(GameObject avatar, string dir)
    {
        var p = Attach(avatar, AssetDatabase.LoadAssetAtPath<TextAsset>(dir + "/Rig/rig.json"), FindAsset(dir + "/Rig"), AssetDatabase.LoadAssetAtPath<TextAsset>(PosesPath)); Legs(p, dir + "/Rig/legs"); return p;
    }

    /// <summary>アバターに3つの部品を付ける(もうあれば、つなぎ先だけを入れ直す)</summary>
    public static LDRigPlayer Attach(GameObject avatar, TextAsset rigJson, LDRigAsset rig, TextAsset posesJson)
    {
        // 解きと姿勢は、LDRigPlayer が骨を渡してから動かすので、止めておく
        var s = avatar.GetComponent<LDRigSolver>(); if (s == null) s = avatar.AddComponent<LDRigSolver>(); s.enabled = false;
        var q = avatar.GetComponent<LDPosePlayer>(); if (q == null) q = avatar.AddComponent<LDPosePlayer>(); q.enabled = false; q.solver = s; if (posesJson != null) q.posesJson = posesJson;
        var p = avatar.GetComponent<LDRigPlayer>(); if (p == null) { p = avatar.AddComponent<LDRigPlayer>(); p.showButtons = true; }
        p.solver = s; p.poses = q; p.rigJson = rigJson; p.rig = rig;
        EditorUtility.SetDirty(s); EditorUtility.SetDirty(q); EditorUtility.SetDirty(p); return p;
    }

    // 分けた脚の絵(python -m rig.legs <キャラ> --unity <プロジェクト>)があれば入れる
    static void Legs(LDRigPlayer p, string dir)
    {
        var j = AssetDatabase.LoadAssetAtPath<TextAsset>(dir + "/legs.json"); if (j == null) return;
        p.legsJson = j; p.legL = AssetDatabase.LoadAssetAtPath<Texture2D>(dir + "/Parts/leg_L.png"); p.legR = AssetDatabase.LoadAssetAtPath<Texture2D>(dir + "/Parts/leg_R.png"); p.bodyRest = AssetDatabase.LoadAssetAtPath<Texture2D>(dir + "/Parts/body_rest.png"); EditorUtility.SetDirty(p);
    }

    static GameObject Avatar() { return GameObject.Find(OpenekoRoot.AvatarName); }
    static LDRigAsset FindAsset(string dir)
    {
        foreach (var f in Directory.GetFiles(dir, "LDRig_*.asset")) { var a = AssetDatabase.LoadAssetAtPath<LDRigAsset>(f.Replace('\\', '/')); if (a != null) return a; }
        return null;
    }
    static void Say(string s) { EditorUtility.DisplayDialog(Title, s, "OK"); }
}
