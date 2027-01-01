// LD/23 会話とつなぐ: 今開いているキャラのアバターに LDTalk(会話の入口)を付ける。
//   scene_camera では、再生すると自動で付くので押さなくてよい。数字や「感情ごとの動き」を直して残したい時と、ほかの場面で使う時に押す。何度押してもよい(直した数字は残る)。どのキャラも同じ。
using Openeko;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class LDTalkSetup
{
    [MenuItem("LD/23 会話とつなぐ (Talk)", false, 23)]
    public static void Setup()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { EditorUtility.DisplayDialog("LD 会話", "シーンにアバターがありません。キャラのシーン(例: Assets/LD/OpenekoFull/scene_camera.unity)を開いてから押してください。", "OK"); return; }
        var t = avatar.GetComponent<LDTalk>(); if (t == null) t = Undo.AddComponent<LDTalk>(avatar);
        EditorUtility.SetDirty(t); EditorSceneManager.MarkSceneDirty(avatar.scene); Selection.activeGameObject = avatar;
        Debug.Log("[LD 会話] 付けました。再生すると、http://127.0.0.1:" + t.port + "/talk で声と感情を受けます。使い方は docs/使い方/10_会話とつなぐ.md。", t);
    }
}
