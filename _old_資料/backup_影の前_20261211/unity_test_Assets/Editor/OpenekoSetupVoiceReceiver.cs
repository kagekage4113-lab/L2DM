// メニュー「Openeko > Add Voice Receiver」: Pythonから声・感情・視線・字幕を受け取る部品を Voice に付ける。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupVoiceReceiver
{
    [MenuItem("Openeko/旧ML2D/Add Voice Receiver")]
    public static void Add()
    {
        var lip = Object.FindObjectOfType<OpenekoLipSync>();
        if (lip == null) { Debug.LogError("Openeko: OpenekoLipSync が付いたオブジェクト(Voice)が見つかりません。"); return; }
        var host = lip.gameObject;
        if (host.GetComponent<AudioSource>() == null) Undo.AddComponent<AudioSource>(host);
        var r = host.GetComponent<OpenekoVoiceReceiver>();
        if (r == null) r = Undo.AddComponent<OpenekoVoiceReceiver>(host);
        r.audioSource = host.GetComponent<AudioSource>();
        r.emotion = Object.FindObjectOfType<OpenekoEmotion>();
        r.gaze = Object.FindObjectOfType<OpenekoGaze>();
        r.motion = Object.FindObjectOfType<OpenekoMotion>();
        r.subtitle = Object.FindObjectOfType<OpenekoSubtitle>();
        EditorUtility.SetDirty(r);
        Selection.activeGameObject = host;
        Debug.Log("Openeko: 声の受信を付けました。再生するとポート " + r.port + " で待ちます(3D版と同時には使えません)。");
    }
}
