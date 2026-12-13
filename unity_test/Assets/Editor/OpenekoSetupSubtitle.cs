// メニュー「Openeko > Add Subtitle」: 字幕を使えるようにする(Voice に OpenekoSubtitle を付けるだけ)。
// すでに付いていれば何もしない。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupSubtitle
{
    [MenuItem("Openeko/旧ML2D/Add Subtitle")]
    public static void Add()
    {
        var lip = Object.FindObjectOfType<OpenekoLipSync>();
        var host = lip != null ? lip.gameObject : null;
        if (host == null) { Debug.LogError("Openeko: OpenekoLipSync が付いたオブジェクト(Voice)が見つかりません。"); return; }
        if (host.GetComponent<OpenekoSubtitle>() != null) { Debug.Log("Openeko: 字幕はすでに付いています。"); return; }
        Undo.AddComponent<OpenekoSubtitle>(host);
        Selection.activeGameObject = host;
        Debug.Log("Openeko: 字幕を付けました。Tキーで声と一緒に出ます。台詞は Voice の Openeko Subtitle > Lines で直せます。");
    }
}
