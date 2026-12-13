// メニュー「Openeko > Add Play React (プレイ中の反応)」: ゲームの出来事に合わせて、体と視線が反応する部品を入れる。
//  - Avatar に Openeko Play React を付け、動き・視線・表情・受信の部品をつなぐ。何回押してもよい。
//  - テスト: Play して、キー 1=前のめり 2=びくっ 3=喜ぶ 4=しょんぼり 5=考える 6=プレイ中の視線
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupPlayReact
{
    [MenuItem("Openeko/旧ML2D/Add Play React (プレイ中の反応)")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var pr = avatar.GetComponent<OpenekoPlayReact>();
        if (pr == null) pr = Undo.AddComponent<OpenekoPlayReact>(avatar);
        Undo.RecordObject(pr, "Add Play React");
        pr.motion = Object.FindObjectOfType<OpenekoMotion>();
        pr.gaze = Object.FindObjectOfType<OpenekoGaze>();
        pr.emotion = Object.FindObjectOfType<OpenekoEmotion>();
        pr.receiver = Object.FindObjectOfType<OpenekoVoiceReceiver>();
        // 受信側(あれば)にもつなぐ。受信側は、Python からの反応の名前をこの部品へ渡す
        if (pr.receiver != null) { Undo.RecordObject(pr.receiver, "Add Play React"); pr.receiver.playReact = pr; EditorUtility.SetDirty(pr.receiver); }
        EditorUtility.SetDirty(pr);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: プレイ中の反応を入れました。Play して 1〜6 キーで試せます。" +
                  (pr.motion == null ? " (Setup Motion がまだです)" : "") + (pr.receiver == null ? " (受信側は、Add Voice Receiver のあとにもう一度このメニューを押すとつながります)" : ""));
    }
}
