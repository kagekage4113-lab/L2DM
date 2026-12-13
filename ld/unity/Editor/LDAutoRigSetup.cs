using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

// LD 8 から呼ぶ。解析データがない従来のキャラも同じメニューで組み立てる。
public static class LDAutoRigSetup
{
    public static TextAsset Load()
    {
        return AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/ld_autorig.json");
    }

    public static LDAutoRigData Match(TextAsset asset, SpriteRenderer sr, bool cloth)
    {
        if (!asset || !sr) return null;
        var data = LDAutoRigData.Find(asset, sr.name, out _);
        if (data == null || data.IsCloth != cloth) return null;
        string reason = data.Check(sr.sprite, out _);
        if (reason == null) return data;
        Debug.LogWarning("LD: " + sr.name + " の自動リギングを省略しました。" + reason, sr);
        return null;
    }

    public static void Bind(GameObject avatar, TextAsset asset)
    {
        if (!asset) return;
        int count = 0;
        foreach (var hair in avatar.GetComponentsInChildren<OpenekoHair>(true))
        {
            bool valid = Match(asset, hair.GetComponent<SpriteRenderer>(), false) != null;
            if (valid) count++;
            if (!valid && hair.autoRig != asset) continue;
            Undo.RecordObject(hair, "LD 髪の自動リギング");
            hair.autoRig = valid ? asset : null;
            EditorUtility.SetDirty(hair);
        }
        foreach (var cloth in avatar.GetComponentsInChildren<OpenekoCloth>(true))
        {
            bool valid = Match(asset, cloth.GetComponent<SpriteRenderer>(), true) != null;
            if (valid) count++;
            if (!valid && cloth.autoRig != asset) continue;
            Undo.RecordObject(cloth, "LD 布の自動リギング");
            cloth.autoRig = valid ? asset : null;
            EditorUtility.SetDirty(cloth);
        }
        Debug.Log("LD: 自動リギング " + count + " 個を接続しました。");
    }

    [MenuItem("LD/自動リギングを外す", false, 24)]
    public static void Remove()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) return;
        var avatar = GameObject.Find("Avatar_LD");
        if (!avatar) return;
        foreach (var h in avatar.GetComponentsInChildren<OpenekoHair>(true))
        {
            Undo.RecordObject(h, "LD 自動リギングを外す");
            h.autoRig = null;
        }
        foreach (var c in avatar.GetComponentsInChildren<OpenekoCloth>(true))
        {
            Undo.RecordObject(c, "LD 自動リギングを外す");
            c.autoRig = null;
        }
        EditorSceneManager.MarkSceneDirty(avatar.scene);
    }
}
