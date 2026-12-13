// メニュー「Openeko > Add Transparent Window」: 配信用の透過ウィンドウの部品を付ける(ビルドしたときだけ働く)。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupTransparent
{
    [MenuItem("Openeko/旧ML2D/Add Transparent Window")]
    public static void Add()
    {
        var cam = Camera.main;
        if (cam == null) { Debug.LogError("Openeko: Main Camera が見つかりません。"); return; }
        var c = cam.GetComponent<OpenekoTransparentWindow>();
        if (c == null) c = Undo.AddComponent<OpenekoTransparentWindow>(cam.gameObject);
        c.targetCamera = cam;
        EditorUtility.SetDirty(c);
        Selection.activeGameObject = cam.gameObject;
        Debug.Log("Openeko: 透過ウィンドウを付けました(ビルドで有効)。Player設定で「Use DXGI Flip Model Swapchain for D3D11」をオフ、Fullscreen Modeを Windowed にしてください。");
    }
}
