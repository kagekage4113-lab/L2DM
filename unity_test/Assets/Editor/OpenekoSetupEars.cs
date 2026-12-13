// メニュー「Openeko > Add Ears」: 耳(ear_L / ear_R)を、重みつきで動くようにする。
//  - 耳の付け根の支点(ear_L_Pivot / ear_R_Pivot)を作る。位置は「耳の根本」。ずれていたら Scene で動かす。
//  - 重みの画像 Assets/Openeko/Weights/ear_L_weight.png を作る(すでにあれば触らない = 自分で塗った分は消えない)。
//      黒=動かない(Blenderの青) / 白=よく動く(赤)。 初期値は「根本から先端へ、なだらかに白くなる」。
//  - 塗った結果を見るプレビュー画像 ear_L_weight_preview.png(青→赤)も作る。
//  - 画像を塗ったら、メニュー「Openeko > Bake Ear Weights」で反映する。
//  - 何回押してもよい。外したいとき: Avatar の Openeko Ears のチェックを外す(元に戻る)。
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupEars
{
    // LD は耳の形や大きさがキャラごとに異なるため、別キャラの重みを流用しない。
    static string WeightDir => OpenekoRoot.IsLD ? OpenekoRoot.Dir + "/Weights" : "Assets/Openeko/Weights";
    const int Grid = 32;

    internal static Transform FindDeep(Transform root, string name)
    {
        if (root.name == name) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            var r = FindDeep(root.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    internal static string FullPath(string assetPath) { return Path.Combine(Path.GetDirectoryName(Application.dataPath), assetPath); }

    internal static Texture2D LoadReadable(string assetPath)
    {
        var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
        tex.LoadImage(File.ReadAllBytes(FullPath(assetPath)));
        return tex;
    }

    internal static string TexName(Sprite sp) { return Path.GetFileNameWithoutExtension(AssetDatabase.GetAssetPath(sp.texture)); }

    // 耳の向き(根本 → 先端)を決める: 頭の中心から、耳の中心へ向かう向き。
    // 戻り値は絵の座標系(右=+x, 上=+y)の単位ベクトル。
    static Vector2 EarAxis(Transform avatar, Transform ear)
    {
        var face = FindDeep(avatar, "face_base");
        Vector3 headCenter;
        var fsr = face != null ? face.GetComponent<SpriteRenderer>() : null;
        if (fsr != null) headCenter = fsr.bounds.center;
        else { var hp = FindDeep(avatar, "HeadPivot"); headCenter = hp != null ? hp.position : ear.position + Vector3.down; }
        var esr = ear.GetComponent<SpriteRenderer>();
        Vector3 earCenter = esr != null ? esr.bounds.center : ear.position;
        var d = new Vector2(earCenter.x - headCenter.x, earCenter.y - headCenter.y);
        return d.sqrMagnitude < 1e-6f ? Vector2.up : d.normalized;
    }

    // 耳の絵の、axis 方向の「いちばん根本側」と「いちばん先端側」(絵のピクセル座標での射影)
    static void ProjRange(Color32[] px, int w, int h, Vector2 axis, out float pmin, out float pmax)
    {
        pmin = float.MaxValue; pmax = float.MinValue;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                if (px[y * w + x].a > 40)
                {
                    float p = x * axis.x + y * axis.y;
                    if (p < pmin) pmin = p; if (p > pmax) pmax = p;
                }
        if (pmax <= pmin) { pmin = 0f; pmax = 1f; }
    }

    // 耳の「根本」: 底辺(axis 方向でいちばん根本側 10%)にある、透明でない部分の重心。 Sprite の局所座標(ワールド単位)
    static Vector3 DetectRootLocal(Sprite sp, Texture2D tex, Vector2 axis)
    {
        var px = tex.GetPixels32(); int w = tex.width, h = tex.height;
        ProjRange(px, w, h, axis, out float pmin, out float pmax);
        float lim = pmin + (pmax - pmin) * 0.10f;
        double sx = 0, sy = 0; int cnt = 0;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                if (px[y * w + x].a > 40 && x * axis.x + y * axis.y <= lim) { sx += x; sy += y; cnt++; }
        float cx = cnt > 0 ? (float)(sx / cnt) : w * 0.5f, cy = cnt > 0 ? (float)(sy / cnt) : 0f;
        return new Vector3((cx - sp.pivot.x) / sp.pixelsPerUnit, (cy - sp.pivot.y) / sp.pixelsPerUnit, 0f);
    }

    // 初期の重み画像: 底辺(頭にくっつく側)=0(真っ青) → 頂点(先端)=1(赤)。 底辺と平行な線ごとに同じ色。
    static void WriteDefaultWeight(Texture2D ear, Vector2 axis, string path)
    {
        int w = ear.width, h = ear.height;
        var px = ear.GetPixels32();
        ProjRange(px, w, h, axis, out float pmin, out float pmax);
        var outTex = new Texture2D(w, h, TextureFormat.RGBA32, false);
        var o = new Color32[w * h];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float d = (x * axis.x + y * axis.y - pmin) / (pmax - pmin);      // 底辺=0 → 頂点=1
                float v = Mathf.Pow(Mathf.Clamp01((d - 0.04f) / 0.96f), 1.2f);
                byte b = (byte)Mathf.RoundToInt(Mathf.Clamp01(v) * 255f);
                o[y * w + x] = new Color32(b, b, b, 255);
            }
        outTex.SetPixels32(o); outTex.Apply();
        File.WriteAllBytes(FullPath(path), outTex.EncodeToPNG());
        Object.DestroyImmediate(outTex);
    }

    static Color Heat(float v)   // 0=青 → 水色 → 緑 → 黄 → 1=赤
    {
        v = Mathf.Clamp01(v);
        if (v < 0.25f) return Color.Lerp(new Color(0, 0, 1), new Color(0, 1, 1), v / 0.25f);
        if (v < 0.5f) return Color.Lerp(new Color(0, 1, 1), new Color(0, 1, 0), (v - 0.25f) / 0.25f);
        if (v < 0.75f) return Color.Lerp(new Color(0, 1, 0), new Color(1, 1, 0), (v - 0.5f) / 0.25f);
        return Color.Lerp(new Color(1, 1, 0), new Color(1, 0, 0), (v - 0.75f) / 0.25f);
    }

    internal static void WritePreview(Texture2D ear, Texture2D weight, string path)
    {
        int w = ear.width, h = ear.height;
        var e = ear.GetPixels32();
        var o = new Color32[w * h];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                var c = e[y * w + x];
                float wt = weight.GetPixelBilinear((x + 0.5f) / w, (y + 0.5f) / h).r;
                var heat = Heat(wt);
                float gray = (c.r + c.g + c.b) / (3f * 255f);
                var mix = Color.Lerp(new Color(gray, gray, gray), heat, 0.72f);
                o[y * w + x] = new Color32((byte)(mix.r * 255f), (byte)(mix.g * 255f), (byte)(mix.b * 255f), c.a);
            }
        var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
        t.SetPixels32(o); t.Apply();
        File.WriteAllBytes(FullPath(path), t.EncodeToPNG());
        Object.DestroyImmediate(t);
    }

    // 重み画像 → 頂点ごとの重み(コンポーネントへ保存) + プレビュー更新
    static void Bake(OpenekoEars comp)
    {
        foreach (var e in comp.ears)
        {
            if (e == null || e.sprite == null || e.sprite.sprite == null) continue;
            var sp = e.sprite.sprite; string name = TexName(sp);
            string wPath = WeightDir + "/" + name + "_weight.png";
            if (!File.Exists(FullPath(wPath))) { Debug.LogWarning("Openeko: 重みの画像がありません: " + wPath); continue; }
            var wt = LoadReadable(wPath);
            int n = Grid + 1;
            var arr = new float[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                    arr[y * n + x] = wt.GetPixelBilinear(x / (float)Grid, y / (float)Grid).r;
            e.weightGrid = Grid; e.weights = arr;

            var ear = LoadReadable(AssetDatabase.GetAssetPath(sp.texture));
            WritePreview(ear, wt, WeightDir + "/" + name + "_weight_preview.png");
            Object.DestroyImmediate(ear); Object.DestroyImmediate(wt);
        }
        EditorUtility.SetDirty(comp);
        AssetDatabase.Refresh();
    }

    [MenuItem("Openeko/旧ML2D/Add Ears")]
    public static void Setup() { Setup(false); }

    // 重みの画像を、初期値(下=青 → 上=赤)に作り直す。 自分で塗った分は消える。
    [MenuItem("Openeko/旧ML2D/Reset Ear Weights (初期値に戻す)")]
    public static void ResetWeights()
    {
        if (!EditorUtility.DisplayDialog("耳の重みを初期値に戻す",
            "ear_L / ear_R の重み画像を、初期値(下=青 → 上=赤)で上書きします。\n自分で塗った分は消えます。よいですか?", "戻す", "やめる")) return;
        Setup(true);
    }

    static void Setup(bool resetWeights)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var head = FindDeep(avatar.transform, "HeadPivot");
        if (!Directory.Exists(FullPath(WeightDir))) { Directory.CreateDirectory(FullPath(WeightDir)); AssetDatabase.Refresh(); }

        var items = new List<OpenekoEars.EarItem>();
        foreach (var name in new[] { "ear_L", "ear_R" })
        {
            var t = FindDeep(avatar.transform, name);
            if (t == null) { if (!OpenekoRoot.IsLD) Debug.LogWarning("Openeko: 見つかりません(飛ばします): " + name); continue; }
            var sr = t.GetComponent<SpriteRenderer>();
            if (sr == null || sr.sprite == null) { if (!OpenekoRoot.IsLD) Debug.LogWarning("Openeko: 耳の絵がありません: " + name); continue; }
            var sp = sr.sprite;
            var earTex = LoadReadable(AssetDatabase.GetAssetPath(sp.texture));
            var axis = EarAxis(avatar.transform, t);
            var rootWorld = t.TransformPoint(DetectRootLocal(sp, earTex, axis));

            Transform piv;
            if (t.parent != null && t.parent.name == name + "_Pivot")
            {
                piv = t.parent;
                // 前回の自動位置(絵の下の真ん中)のままなら、根本の推定位置へ移す。自分で動かしていたら触らない。
                var b = sr.bounds;
                var oldDefault = new Vector3(b.center.x, b.min.y, piv.position.z);
                if (resetWeights || (piv.position - oldDefault).sqrMagnitude < 0.0004f)
                {
                    Undo.RecordObject(piv, "Add Ears"); Undo.RecordObject(t, "Add Ears");
                    var keep = t.position;
                    piv.position = new Vector3(rootWorld.x, rootWorld.y, piv.position.z);
                    t.position = keep;
                }
            }
            else
            {
                var g = new GameObject(name + "_Pivot");
                Undo.RegisterCreatedObjectUndo(g, "Add Ears");
                g.transform.SetParent(t.parent, false);
                g.transform.position = new Vector3(rootWorld.x, rootWorld.y, t.position.z);
                Undo.SetTransformParent(t, g.transform, "Add Ears");   // 見た目の位置は変えない
                piv = g.transform;
            }

            // 重みの画像(なければ初期値を作る。あれば触らない)
            string wPath = WeightDir + "/" + TexName(sp) + "_weight.png";
            if (resetWeights || !File.Exists(FullPath(wPath)))
            {
                WriteDefaultWeight(earTex, axis, wPath);
            }
            Object.DestroyImmediate(earTex);

            // 頭の中心より左にある耳は、外側へ倒れる回転が +(反時計回り)
            float sign = (head != null && piv.position.x > head.position.x) ? -1f : 1f;
            items.Add(new OpenekoEars.EarItem { pivot = piv, sprite = sr, outwardSign = sign, phase = items.Count * 2.1f });
        }
        if (items.Count == 0) { Debug.LogError("Openeko: 耳が1つも見つかりませんでした。"); return; }

        var comp = avatar.GetComponent<OpenekoEars>();
        // 古い版(重みなし)で作ったものは、新しい初期値にするため一度だけ作り直す
        if (comp != null && (comp.ears == null || comp.ears.Length == 0 || comp.ears[0].weights == null || comp.ears[0].weights.Length == 0))
        {
            Undo.DestroyObjectImmediate(comp); comp = null;
        }
        if (comp == null) comp = Undo.AddComponent<OpenekoEars>(avatar);
        else Undo.RecordObject(comp, "Add Ears");
        comp.ears = items.ToArray();
        comp.headPivot = head;
        AssetDatabase.Refresh();
        Bake(comp);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 耳の準備ができました。Playして E=ぴくぴく / R=ふにゅん / Y=ぴん。重みは " + WeightDir + "/ear_L_weight.png (黒=動かない/白=動く)を塗って、Openeko > Bake Ear Weights で反映。色の確認は *_weight_preview.png。");
    }

    [MenuItem("Openeko/旧ML2D/Bake Ear Weights")]
    public static void BakeMenu()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        var comp = avatar != null ? avatar.GetComponent<OpenekoEars>() : null;
        if (comp == null || comp.ears == null) { Debug.LogError("Openeko: 先に Openeko > Add Ears を実行してください。"); return; }
        Undo.RecordObject(comp, "Bake Ear Weights");
        Bake(comp);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: 耳の重みを反映しました。Playして確認してください。");
    }
}
