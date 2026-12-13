// メニュー「Openeko > Add Chin」: 顔の輪郭(face_base)に、あごの重みをつける。
//  - 重みの画像 Assets/Openeko/Weights/face_base_weight.png を作る(すでにあれば触らない)。黒=動かない / 白=よく下がる。
//    初期値は「顔の真ん中より上=0(青) → あごの先=1(赤)」。 塗ったら「Openeko > Bake Chin Weights」で反映。
//  - 頷くときに下がる量は、OpenekoMotion の「あごが下がる量」。
//  - 外したいとき: Openeko Chin のチェックを外す。
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupChin
{
    const string WeightDir = "Assets/Openeko/Weights";
    const int Grid = 40;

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
                float fromTop = (maxY - y) / (float)(maxY - minY);                 // 上=0 → 下(あご)=1
                float v = Mathf.Pow(Mathf.Clamp01((fromTop - 0.40f) / 0.60f), 1.3f);
                byte b = (byte)Mathf.RoundToInt(Mathf.Clamp01(v) * 255f);
                o[y * w + x] = new Color32(b, b, b, 255);
            }
        var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
        t.SetPixels32(o); t.Apply();
        File.WriteAllBytes(OpenekoSetupEars.FullPath(path), t.EncodeToPNG());
        Object.DestroyImmediate(t);
    }

    static void Bake(OpenekoChin comp)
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

    [MenuItem("Openeko/旧ML2D/Add Chin")]
    public static void Add() { Setup(false); }

    [MenuItem("Openeko/旧ML2D/Reset Chin Weights (初期値に戻す)")]
    public static void Reset()
    {
        if (!EditorUtility.DisplayDialog("あごの重みを初期値に戻す", "face_base の重み画像を初期値で上書きします。\n自分で塗った分は消えます。よいですか?", "戻す", "やめる")) return;
        Setup(true);
    }

    static void Setup(bool reset)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var face = OpenekoSetupEars.FindDeep(avatar.transform, "face_base");
        var sr = face != null ? face.GetComponent<SpriteRenderer>() : null;
        if (sr == null || sr.sprite == null) { Debug.LogError("Openeko: face_base(絵つき)が見つかりません。"); return; }
        if (!Directory.Exists(OpenekoSetupEars.FullPath(WeightDir))) { Directory.CreateDirectory(OpenekoSetupEars.FullPath(WeightDir)); AssetDatabase.Refresh(); }

        string wPath = WeightDir + "/" + OpenekoSetupEars.TexName(sr.sprite) + "_weight.png";
        if (reset || !File.Exists(OpenekoSetupEars.FullPath(wPath)))
        {
            var tex = OpenekoSetupEars.LoadReadable(AssetDatabase.GetAssetPath(sr.sprite.texture));
            WriteDefault(tex, wPath);
            Object.DestroyImmediate(tex);
            AssetDatabase.Refresh();
        }

        var comp = face.GetComponent<OpenekoChin>();
        if (comp == null) comp = Undo.AddComponent<OpenekoChin>(face.gameObject);
        else Undo.RecordObject(comp, "Add Chin");
        comp.sprite = sr;
        Bake(comp);

        var motion = avatar.GetComponent<OpenekoMotion>();
        if (motion != null) { Undo.RecordObject(motion, "Add Chin"); motion.chin = comp; EditorUtility.SetDirty(motion); }
        else Debug.LogWarning("Openeko: OpenekoMotion がありません。先に Openeko > Setup Motion を実行してください。");

        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = face.gameObject;
        Debug.Log("Openeko: あごの重みを付けました。Playして N キーで確認。量は Avatar の Openeko Motion「あごが下がる量」。重みは Weights/face_base_weight.png を塗って、Openeko > Bake Chin Weights で反映。");
    }

    [MenuItem("Openeko/旧ML2D/Bake Chin Weights")]
    public static void BakeMenu()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        var face = avatar != null ? OpenekoSetupEars.FindDeep(avatar.transform, "face_base") : null;
        var comp = face != null ? face.GetComponent<OpenekoChin>() : null;
        if (comp == null) { Debug.LogError("Openeko: 先に Openeko > Add Chin を実行してください。"); return; }
        Undo.RecordObject(comp, "Bake Chin Weights");
        Bake(comp);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: あごの重みを反映しました。");
    }
}

[CustomEditor(typeof(OpenekoChin))]
public class OpenekoChinEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour((OpenekoChin)target), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("頷くとき、あごほど下がります。下がる量は Avatar の Openeko Motion「あごが下がる量」で決めます。ここでは「あごの先だけ動かす度合い」だけ触れます。", MessageType.Info);
        OpenekoUI.F(so, "sprite", "顔の輪郭の絵");
        OpenekoUI.F(so, "weightPower", "あごの先だけ動かす度合い", "大きいほど、あごの先だけが下がる。小さいと顔の下半分がまとめて下がる");
        var w = so.FindProperty("weights");
        EditorGUILayout.LabelField("重み", (w != null && w.arraySize > 0) ? "設定ずみ" : "未設定(Openeko > Add Chin を押す)");
        if (GUILayout.Button("重みの画像を反映する (Bake Chin Weights)")) EditorApplication.ExecuteMenuItem("Openeko/旧ML2D/Bake Chin Weights");
        so.ApplyModifiedProperties();
    }
}
