// メニュー「Openeko > Add Idle Gestures」: 自然なしぐさ(あくび・ため息など)を付ける。Voice に OpenekoIdle を付けるだけ。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupIdle
{
    [MenuItem("Openeko/旧ML2D/Add Idle Gestures")]
    public static void Add()
    {
        var lip = Object.FindObjectOfType<OpenekoLipSync>();
        if (lip == null) { Debug.LogError("Openeko: OpenekoLipSync が付いたオブジェクト(Voice)が見つかりません。"); return; }
        var host = lip.gameObject;
        var c = host.GetComponent<OpenekoIdle>();
        if (c == null) c = Undo.AddComponent<OpenekoIdle>(host);
        c.emotion = Object.FindObjectOfType<OpenekoEmotion>();
        c.motion = Object.FindObjectOfType<OpenekoMotion>();
        c.ears = Object.FindObjectOfType<OpenekoEars>();
        c.gaze = Object.FindObjectOfType<OpenekoGaze>();
        c.blink = Object.FindObjectOfType<OpenekoBlink>();
        c.lipSync = lip;
        c.audioSource = host.GetComponent<AudioSource>();
        EditorUtility.SetDirty(c);
        Selection.activeGameObject = host;
        Debug.Log("Openeko: 自然なしぐさを付けました。F1〜F6 でテスト。間隔や種類は Voice の Openeko Idle で調整できます。");
    }
}
