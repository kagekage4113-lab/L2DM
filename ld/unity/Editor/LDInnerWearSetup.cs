// LD メニュー「12 衣装の色 (InnerWear)」。ld.py が衣装(インナー)を置いたキャラに、色を変える LDInnerWear を付ける。
//  - 配置(Layout/rough_layout.json)に innerwear があれば: innerwear の絵に LDInnerWear を付け(既にあれば付け足さない)、
//    Layout/innerwear_color.json の数値を入れ、材質を LD/InnerWear にする。色を変えてあれば、その色は残す(衣装が変わった時だけ元の絵の色に戻す)。
//  - 配置に innerwear が無ければ: 前のセットアップで残った innerwear の層を外す(古い層を残さない)。
//  材質(Assets/LD/LD_InnerWear.mat)はキャラ共通。色は材質に入れず、絵ごとに渡す(LDInnerWear)ので、別のアバターへ色が移らない。
using System.IO;
using UnityEditor;
using UnityEngine;
using Openeko;

public static class LDInnerWearSetup
{
    [System.Serializable] class Info { public string id; public float baseLum, lineLo, lineHi, depth, minShade, floor; public string originalColor, color; }
    [System.Serializable] class Item { public string name; }
    [System.Serializable] class Layout { public Item[] items; }

    const string MatPath = "Assets/LD/LD_InnerWear.mat";

    static Transform FindDeep(Transform root, string name)
    {
        if (root.name == name) return root;
        foreach (Transform c in root) { var r = FindDeep(c, name); if (r != null) return r; }
        return null;
    }

    public static bool InLayout()
    {
        var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/rough_layout.json");
        if (ta == null) return false;
        var lay = JsonUtility.FromJson<Layout>(ta.text);
        if (lay == null || lay.items == null) return false;
        foreach (var it in lay.items) if (it != null && it.name == "innerwear") return true;
        return false;
    }

    // 一括セットアップで呼ぶか: 配置に衣装がある、または前の衣装の層が残っている
    public static bool Needed(GameObject avatar)
    {
        return InLayout() || (avatar != null && FindDeep(avatar.transform, "innerwear") != null);
    }

    [MenuItem("LD/12 衣装の色 (InnerWear)", false, 12)]
    public static void Setup()
    {
        var avatar = GameObject.Find("Avatar_LD");
        if (avatar == null) { EditorUtility.DisplayDialog("LD", "シーンに Avatar_LD がありません。先に「LD > 1 組み立て」を押してください。", "OK"); return; }
        var t = FindDeep(avatar.transform, "innerwear");
        if (!InLayout())
        {
            if (t != null) { Undo.DestroyObjectImmediate(t.gameObject); Debug.Log("LD: 配置に衣装(innerwear)が無いので、前の衣装の層を外しました。"); }
            else Debug.Log("LD: このキャラには衣装(innerwear)がありません(ld.py の spec で innerWear を auto にして、合格した時だけ付きます)。");
            return;
        }
        if (t == null) { Debug.LogError("LD: 配置に innerwear がありますが、アバターに絵がありません。「LD > 1 組み立て」からやり直してください。"); return; }
        var sr = t.GetComponent<SpriteRenderer>();
        if (sr == null || sr.sprite == null) { Debug.LogError("LD: innerwear の絵(SpriteRenderer)がありません。"); return; }
        var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/innerwear_color.json");
        if (ta == null) { Debug.LogError("LD: 色の数値(Layout/innerwear_color.json)がありません。ld.py で作り直して install してください。"); return; }
        var info = JsonUtility.FromJson<Info>(ta.text);

        var sh = Shader.Find("LD/InnerWear");
        if (sh == null) { Debug.LogError("LD: シェーダー LD/InnerWear が見つかりません(OpenekoLD/Shaders/LDInnerWear.shader)。"); return; }
        var mat = AssetDatabase.LoadAssetAtPath<Material>(MatPath);
        if (mat == null)
        {
            if (!AssetDatabase.IsValidFolder("Assets/LD")) AssetDatabase.CreateFolder("Assets", "LD");
            mat = new Material(sh); AssetDatabase.CreateAsset(mat, MatPath); AssetDatabase.SaveAssets();
        }
        else if (mat.shader != sh) { mat.shader = sh; EditorUtility.SetDirty(mat); }

        Undo.RecordObject(sr, "LD 衣装の色");
        sr.sharedMaterial = mat;
        var iw = t.GetComponent<LDInnerWear>();
        bool fresh = iw == null;
        if (fresh) iw = Undo.AddComponent<LDInnerWear>(t.gameObject); else Undo.RecordObject(iw, "LD 衣装の色");
        bool changedGarment = !fresh && iw.garmentId != info.id;
        Color orig; if (!ColorUtility.TryParseHtmlString(info.originalColor, out orig)) orig = Color.white;
        iw.garmentId = info.id; iw.originalColor = orig;
        iw.baseLum = info.baseLum; iw.lineLo = info.lineLo; iw.lineHi = info.lineHi; iw.depth = info.depth; iw.minShade = info.minShade; iw.floorLum = info.floor;
        if (fresh || changedGarment)
        {
            // 初めて付けた時・衣装が変わった時: 元の絵の色。spec に色が書いてあり、元の色と目で分かるほど違えば、その色にする
            Color c;
            if (!string.IsNullOrEmpty(info.color) && ColorUtility.TryParseHtmlString(info.color, out c) && Diff(c, orig) > 16f / 255f) { iw.color = c; iw.recolor = true; }
            else { iw.color = orig; iw.recolor = false; }
        }
        iw.Apply();
        EditorUtility.SetDirty(iw);
        Selection.activeGameObject = t.gameObject;
        Debug.Log("LD: 衣装 " + info.id + " に色の設定を付けました。Inspector の LDInnerWear で「色」「色を変える」「元の色に戻す」を使えます。" +
                  (fresh ? "" : (changedGarment ? "(衣装が変わったので元の色に戻しました)" : "(色はそのまま残しました)")));
    }

    static float Diff(Color a, Color b) { return Mathf.Max(Mathf.Abs(a.r - b.r), Mathf.Max(Mathf.Abs(a.g - b.g), Mathf.Abs(a.b - b.b))); }
}
