// メニュー「Openeko > Add Hair Sway」: 前髪と横髪を、毛先ほど揺れる髪にする。
//  - 重みの画像 Assets/Openeko/Weights/<絵の名前>_weight.png を作る(すでにあれば触らない)。黒=固定 / 白=よく動く。
//    初期値は「絵の上=0(根元) → 下=1(毛先)」。 塗ったら「Openeko > Bake Hair Weights」で反映。
//  - 外したいとき: Openeko Hair Sway のチェックを外す。
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupHair
{
    const string WeightDir = "Assets/Openeko/Weights";
    const int Grid = 32;
    static readonly string[][] Targets = {
        new[] { "hair_front_new", "hair_front" },
        new[] { "hair_side_L" }, new[] { "hair_side_R" },
    };

    static void WriteDefault(Texture2D tex, string path)
    {
        int w = tex.width, h = tex.height;
        var px = tex.GetPixels32();
        int minY = h, maxY = -1;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                if (px[y * w + x].a > 40) { if (y < minY) minY = y; if (y > maxY) maxY = y; }
        if (maxY <= minY) { minY = 0; maxY = h - 1; }
        var o = new Color32[w * h];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float fromTop = (maxY - y) / (float)(maxY - minY);                 // 上=0 → 下=1
                float v = Mathf.Pow(Mathf.Clamp01((fromTop - 0.05f) / 0.95f), 1.2f);
                byte b = (byte)Mathf.RoundToInt(v * 255f);
                o[y * w + x] = new Color32(b, b, b, 255);
            }
        var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
        t.SetPixels32(o); t.Apply();
        File.WriteAllBytes(OpenekoSetupEars.FullPath(path), t.EncodeToPNG());
        Object.DestroyImmediate(t);
    }

    static void Bake(OpenekoHairSway comp)
    {
        if (comp.sprite == null || comp.sprite.sprite == null) return;
        var sp = comp.sprite.sprite; string name = OpenekoSetupEars.TexName(sp);
        string wPath = WeightDir + "/" + name + "_weight.png";
        if (!File.Exists(OpenekoSetupEars.FullPath(wPath))) { Debug.LogWarning("Openeko: 重みの画像がありません: " + wPath); return; }
        var wt = OpenekoSetupEars.LoadReadable(wPath);
        int n = Grid + 1; var arr = new float[n * n];
        for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
                arr[y * n + x] = wt.GetPixelBilinear(x / (float)Grid, y / (float)Grid).r;
        comp.weightGrid = Grid; comp.weights = arr;
        var tex = OpenekoSetupEars.LoadReadable(AssetDatabase.GetAssetPath(sp.texture));
        OpenekoSetupEars.WritePreview(tex, wt, WeightDir + "/" + name + "_weight_preview.png");
        Object.DestroyImmediate(tex); Object.DestroyImmediate(wt);
        EditorUtility.SetDirty(comp);
        AssetDatabase.Refresh();
    }

    [MenuItem("Openeko/旧ML2D/Add Hair Sway")]
    public static void Add() { Setup(false); }

    [MenuItem("Openeko/旧ML2D/Reset Hair Weights (初期値に戻す)")]
    public static void Reset()
    {
        if (!EditorUtility.DisplayDialog("髪の重みを初期値に戻す", "前髪・横髪の重み画像を初期値で上書きします。\n自分で塗った分は消えます。よいですか?", "戻す", "やめる")) return;
        Setup(true);
    }

    static void Setup(bool reset)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        if (!Directory.Exists(OpenekoSetupEars.FullPath(WeightDir))) { Directory.CreateDirectory(OpenekoSetupEars.FullPath(WeightDir)); AssetDatabase.Refresh(); }
        int done = 0;
        foreach (var names in Targets)
        {
            Transform t = null;
            foreach (var nm in names) { t = OpenekoSetupEars.FindDeep(avatar.transform, nm); if (t != null) break; }
            var sr = t != null ? t.GetComponent<SpriteRenderer>() : null;
            if (sr == null || sr.sprite == null) { Debug.LogWarning("Openeko: 髪が見つかりません(飛ばします): " + names[0]); continue; }
            string wPath = WeightDir + "/" + OpenekoSetupEars.TexName(sr.sprite) + "_weight.png";
            if (reset || !File.Exists(OpenekoSetupEars.FullPath(wPath)))
            {
                var tex = OpenekoSetupEars.LoadReadable(AssetDatabase.GetAssetPath(sr.sprite.texture));
                WriteDefault(tex, wPath); Object.DestroyImmediate(tex);
                AssetDatabase.ImportAsset(wPath);
            }
            var comp = t.GetComponent<OpenekoHairSway>();
            if (comp == null) comp = Undo.AddComponent<OpenekoHairSway>(t.gameObject);
            comp.sprite = sr;
            if (comp.headPivot == null) { var m = Object.FindObjectOfType<OpenekoMotion>(); if (m != null) comp.headPivot = m.headPivot; }
            Bake(comp);
            comp.enabled = false; comp.enabled = true;        // 網を作り直す
            done++;
        }
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: 髪のゆれを " + done + " 個につけました。強さは各髪の Openeko Hair Sway で調整できます。");
    }

    [MenuItem("Openeko/旧ML2D/Bake Hair Weights")]
    public static void BakeAll()
    {
        foreach (var c in Object.FindObjectsOfType<OpenekoHairSway>())
        {
            Bake(c); c.enabled = false; c.enabled = true;
        }
        Debug.Log("Openeko: 髪の重みを反映しました。");
    }
}
