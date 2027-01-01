// LD/20 立体の腕: 今開いているシーンのアバターに、立体の腕(LDArm3D)を付ける。元の絵や部品は変えない(再生中だけ働く)。
//   先に: python ld/rig/arm3d.py build <プロジェクト>/Assets/LD/<キャラ> で Rig/arm3d を作っておく(リポジトリの7キャラは作ってある)。どのキャラも同じ。
using System.IO;
using Openeko;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDArm3DSetup
{
    const string Title = "LD 立体の腕", Shared = "Assets/OpenekoLD/Arm3D";

    [MenuItem("LD/20 立体の腕を付ける (Arm 3D)", false, 20)]
    public static void Build()
    {
        string scene = EditorSceneManager.GetActiveScene().path ?? ""; var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (scene == "" || avatar == null) { Say("キャラのシーン(例: Assets/LD/Youmu04/scene_camera.unity)を開いてから押してください。"); return; }
        string dir = Path.GetDirectoryName(scene).Replace('\\', '/');
        if (avatar.GetComponent<LDRigPlayer>() == null) { if (!File.Exists(dir + "/Rig/rig.json")) { Say("先に「LD > 16 全身リグ」を付けてください。"); return; } LDRigSetup.AttachFrom(avatar, dir); }
        if (Attach(avatar, dir) == null) { Say("立体の腕の素材がありません: " + dir + "/Rig/arm3d\n\npython ld/rig/arm3d.py build <プロジェクト>/" + dir + " で作ってから押してください。"); return; }
        EditorSceneManager.MarkSceneDirty(avatar.scene); Selection.activeGameObject = avatar; Debug.Log("[LD 立体の腕] 付けました。再生して、手を振る・前ならえ などを試してください。シーンの保存もしてください。", avatar);
    }

    /// <summary>Rig/arm3d があれば付ける(もうあれば、つなぎ先だけを入れ直す)。無ければ null</summary>
    public static LDArm3D Attach(GameObject avatar, string dir)
    {
        string d = dir + "/Rig/arm3d"; var j = AssetDatabase.LoadAssetAtPath<TextAsset>(d + "/arm3d.json"); if (j == null) return null; var a = avatar.GetComponent<LDArm3D>(); if (a == null) a = avatar.AddComponent<LDArm3D>();
        a.armJson = j; a.meshJson = AssetDatabase.LoadAssetAtPath<TextAsset>(Shared + "/ld_arm3d.json"); a.posesJson = AssetDatabase.LoadAssetAtPath<TextAsset>(Shared + "/ld_arm3d_poses.json"); a.rigJson = AssetDatabase.LoadAssetAtPath<TextAsset>(d + "/rig.json");
        a.sleeveL = Tex(d, "arm_L"); a.sleeveR = Tex(d, "arm_R"); a.shoulderL = Tex(d, "shoulder_L"); a.shoulderR = Tex(d, "shoulder_R"); a.depth = Tex(d, "depth"); a.body = Tex(d, "body_rest"); a.bodyLegs = Tex(d, "body_rest_legs"); a.handsArt = AssetDatabase.LoadAssetAtPath<Texture2D>(Shared + "/ld_arm3d_hands.png"); a.handsJson = AssetDatabase.LoadAssetAtPath<TextAsset>(Shared + "/ld_arm3d_hands.json"); a.handShader = Shader.Find("LD/Arm3DHand"); a.shoulderShader = Shader.Find("LD/Arm3DShoulder"); a.creaseShader = Shader.Find("LD/Arm3DCrease"); a.shader = Shader.Find("LD/Arm3D"); a.lineShader = Shader.Find("LD/Arm3DLine"); EditorUtility.SetDirty(a); return a;
    }
    static Texture2D Tex(string d, string n) { return AssetDatabase.LoadAssetAtPath<Texture2D>(d + "/" + n + ".png"); }
    static void Say(string s) { EditorUtility.DisplayDialog(Title, s, "OK"); }
}
