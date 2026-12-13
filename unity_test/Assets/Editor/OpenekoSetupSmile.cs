// メニュー「Openeko > Setup Smile Eyes」: 笑い目(^ ^)用のまつ毛の絵を、まばたき(OpenekoBlink)につなぐ。
// 絵は Parts の eye_open_a_lash_smile.png / eye_open_b_lash_smile.png(元のまつ毛を、閉じ目の高さまで下げて両端を下げたもの)。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupSmile
{
    [MenuItem("Openeko/旧ML2D/Setup Smile Eyes")]
    public static void Setup()
    {
        var blink = Object.FindObjectOfType<OpenekoBlink>();
        if (blink == null || blink.eyes == null) { Debug.LogError("Openeko: OpenekoBlink が見つかりません。"); return; }
        Undo.RecordObject(blink, "Setup Smile Eyes");
        int n = 0;
        foreach (var e in blink.eyes)
        {
            if (e == null || e.lashFrames == null || e.lashFrames.Length < 2 || e.lashFrames[1] == null) continue;
            string name = e.lashFrames[1].name.Replace("_f1", "_smile");     // 例: eye_open_a_lash_f1 → eye_open_a_lash_smile
            var guids = AssetDatabase.FindAssets(name + " t:Sprite", new[] { OpenekoRoot.Dir + "/Parts" });
            foreach (var g in guids)
            {
                var path = AssetDatabase.GUIDToAssetPath(g);
                if (System.IO.Path.GetFileNameWithoutExtension(path) != name) continue;
                e.smileLash = AssetDatabase.LoadAssetAtPath<Sprite>(path);
                n++; break;
            }
        }
        EditorUtility.SetDirty(blink);
        Debug.Log("Openeko: 笑い目の絵を " + n + " 個つなぎました。");
    }
}
