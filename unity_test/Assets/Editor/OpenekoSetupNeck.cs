// メニュー「Openeko > Add Neck Link」: 首かしげの連動をつける。
//  - 首の絵(neck)を重みつきの網にする。 根本(体側)=青(動かない) → 頭との境目=赤(頭と一緒に動く)。
//    重みの画像: Assets/Openeko/Weights/neck_weight.png (すでにあれば触らない)。 塗ったら「Openeko > Bake Neck Weights」で反映。
//  - 首の根本の目印 Neck_Base を NeckPivot の下に作る(Sceneで動かして、首が曲がり始める位置に合わせる)。
//  - 肩の目印 shoulder_L / shoulder_R を body の下に作る(傾けた側の肩が少し上がる)。 Sceneで肩に合わせる。
//  - OpenekoMotion につなぐ。 数値は Avatar の Openeko Motion「首かしげの連動」。
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupNeck
{
    const string WeightDir = "Assets/Openeko/Weights";
    const int Grid = 32;

    static void WriteDefault(Texture2D tex, float yB, float yT, string path)
    {
        int w = tex.width, h = tex.height;
        if (yT <= yB + 2f) yT = h - 1;
        var o = new Color32[w * h];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float u = (y - yB) / (yT - yB);                                   // 根本=0 → 頭との境目=1
                float v = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((u - 0.30f) / 0.70f));   // 根本側の30%は青。そこから頭との境目へ、なだらかに青→赤
                byte b = (byte)Mathf.RoundToInt(Mathf.Clamp01(v) * 255f);
                o[y * w + x] = new Color32(b, b, b, 255);
            }
        var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
        t.SetPixels32(o); t.Apply();
        File.WriteAllBytes(OpenekoSetupEars.FullPath(path), t.EncodeToPNG());
        Object.DestroyImmediate(t);
    }

    static void Bake(OpenekoNeck comp)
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

    [MenuItem("Openeko/旧ML2D/Add Neck Link")]
    public static void Add() { Setup(false); }

    [MenuItem("Openeko/旧ML2D/Reset Neck Weights (初期値に戻す)")]
    public static void Reset()
    {
        if (!EditorUtility.DisplayDialog("首の重みを初期値に戻す", "neck の重み画像を初期値で上書きします。\n自分で塗った分は消えます。よいですか?", "戻す", "やめる")) return;
        Setup(true);
    }

    static void Setup(bool reset)
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var neckTf = OpenekoSetupEars.FindDeep(avatar.transform, "neck");
        var neckPivot = OpenekoSetupEars.FindDeep(avatar.transform, "NeckPivot");
        var headPivot = OpenekoSetupEars.FindDeep(avatar.transform, "HeadPivot");
        var sr = neckTf != null ? neckTf.GetComponent<SpriteRenderer>() : null;
        if (sr == null || sr.sprite == null || neckPivot == null || headPivot == null) { Debug.LogError("Openeko: neck / NeckPivot / HeadPivot が見つかりません。"); return; }
        var sp = sr.sprite;
        if (!Directory.Exists(OpenekoSetupEars.FullPath(WeightDir))) { Directory.CreateDirectory(OpenekoSetupEars.FullPath(WeightDir)); AssetDatabase.Refresh(); }
        var tex = OpenekoSetupEars.LoadReadable(AssetDatabase.GetAssetPath(sp.texture));

        // 首の根本の目印(なければ、絵の上から62%あたりの真ん中に作る。そこから下は肩)
        var marker = OpenekoSetupEars.FindDeep(avatar.transform, "Neck_Base");
        if (marker == null)
        {
            var g = new GameObject("Neck_Base");
            Undo.RegisterCreatedObjectUndo(g, "Add Neck Link");
            g.transform.SetParent(neckPivot, false);
            var loc = new Vector3((0.5f * tex.width - sp.pivot.x) / sp.pixelsPerUnit, (0.38f * tex.height - sp.pivot.y) / sp.pixelsPerUnit, 0f);
            var wp = neckTf.TransformPoint(loc);
            g.transform.position = new Vector3(wp.x, wp.y, neckTf.position.z);
            marker = g.transform;
        }

        string wPath = WeightDir + "/" + OpenekoSetupEars.TexName(sp) + "_weight.png";
        if (reset || !File.Exists(OpenekoSetupEars.FullPath(wPath)))
        {
            var bl = neckTf.InverseTransformPoint(marker.position);
            var tl = neckTf.InverseTransformPoint(headPivot.position);
            WriteDefault(tex, bl.y * sp.pixelsPerUnit + sp.pivot.y, tl.y * sp.pixelsPerUnit + sp.pivot.y, wPath);
            AssetDatabase.Refresh();
        }
        Object.DestroyImmediate(tex);

        var comp = neckTf.GetComponent<OpenekoNeck>();
        if (comp == null) comp = Undo.AddComponent<OpenekoNeck>(neckTf.gameObject);
        else Undo.RecordObject(comp, "Add Neck Link");
        comp.sprite = sr; comp.basePoint = marker;
        if (reset) comp.weightPower = 1f;      // 初期値に戻すときは、曲げる度合いも 1(ふつう)に戻す
        Bake(comp);

        // 肩の目印(体の網につける)
        var body = OpenekoSetupEars.FindDeep(avatar.transform, "body");
        var bsr = body != null ? body.GetComponent<SpriteRenderer>() : null;
        var sb = body != null ? body.GetComponent<OpenekoSoftBody>() : null;
        if (sb != null && bsr != null && bsr.sprite != null)
        {
            var bs = bsr.sprite;
            Transform Mark(string name, float px, float py)
            {
                var t = body.Find(name);
                if (t != null) return t;
                var g = new GameObject(name);
                Undo.RegisterCreatedObjectUndo(g, "Add Neck Link");
                g.transform.SetParent(body, false);
                var r = bs.textureRect; var pv = bs.pivot;
                g.transform.localPosition = new Vector3((px - pv.x) / bs.pixelsPerUnit, ((r.height - py) - pv.y) / bs.pixelsPerUnit, 0f);
                return g.transform;
            }
            Undo.RecordObject(sb, "Add Neck Link");
            if (sb.shoulderL == null) sb.shoulderL = Mark("shoulder_L", 80f, 85f);
            if (sb.shoulderR == null) sb.shoulderR = Mark("shoulder_R", 296f, 85f);
            EditorUtility.SetDirty(sb);
        }
        else Debug.LogWarning("Openeko: 体の網(OpenekoSoftBody)がないので、肩の持ち上げは飛ばしました。先に Openeko > Add Chest Physics を実行してください。");

        var motion = avatar.GetComponent<OpenekoMotion>();
        if (motion != null)
        {
            Undo.RecordObject(motion, "Add Neck Link");
            motion.neck = comp; motion.softBody = sb;
            EditorUtility.SetDirty(motion);
        }
        else Debug.LogWarning("Openeko: OpenekoMotion がありません。先に Openeko > Setup Motion を実行してください。");

        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 首かしげの連動をつけました。Playして Z / X キーでかしげてください。数値は Openeko Motion「首かしげの連動」。Scene で Neck_Base(首の根本)と shoulder_L/R(肩)を合わせてください。");
    }

    [MenuItem("Openeko/旧ML2D/Bake Neck Weights")]
    public static void BakeMenu()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        var neckTf = avatar != null ? OpenekoSetupEars.FindDeep(avatar.transform, "neck") : null;
        var comp = neckTf != null ? neckTf.GetComponent<OpenekoNeck>() : null;
        if (comp == null) { Debug.LogError("Openeko: 先に Openeko > Add Neck Link を実行してください。"); return; }
        Undo.RecordObject(comp, "Bake Neck Weights");
        Bake(comp);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: 首の重みを反映しました。");
    }
}

[CustomEditor(typeof(OpenekoNeck))]
public class OpenekoNeckEditor : Editor
{
    public override void OnInspectorGUI()
    {
        var so = serializedObject; so.Update();
        using (new EditorGUI.DisabledScope(true)) EditorGUILayout.ObjectField("スクリプト", MonoScript.FromMonoBehaviour((OpenekoNeck)target), typeof(MonoScript), false);
        EditorGUILayout.HelpBox("曲がる量は Avatar の Openeko Motion「首かしげの連動」で決めます。ここでは、首の根本の位置と、曲がり方の重みだけ触れます。", MessageType.Info);
        OpenekoUI.F(so, "sprite", "首の絵");
        OpenekoUI.F(so, "basePoint", "首の根本の位置", "ここを中心に曲がる。Sceneで動かして、首が曲がり始める高さに合わせる");
        OpenekoUI.F(so, "weightPower", "頭に近い側だけ曲げる度合い", "大きいほど、頭との境目の近くだけが曲がる。小さいと首全体がしなる");
        OpenekoUI.F(so, "followRange", "頭にくっつく範囲(上端から下へ)", "首の上端から、どこまでを頭の傾きに合わせて伸ばすか。0.01 = 元絵で1px。小さいと狭い範囲で急に伸び、大きいとゆるやかに伸びる。0に近いとくっつかない");
        OpenekoUI.F(so, "topExtend", "首の上端を上へ伸ばす量", "基本は0。切れ目が見えるときだけ少し上げる(上げすぎると、顔の横から首がはみ出す)");
        OpenekoUI.F(so, "topCutPx", "上端のふち(暗い線)を隠す幅(px)", "首の絵の一番上にある暗い線が、切れ目として見えるときに上げる");
        var w = so.FindProperty("weights");
        EditorGUILayout.LabelField("重み", (w != null && w.arraySize > 0) ? "設定ずみ" : "未設定(Openeko > Add Neck Link を押す)");
        if (GUILayout.Button("重みの画像を反映する (Bake Neck Weights)")) EditorApplication.ExecuteMenuItem("Openeko/旧ML2D/Bake Neck Weights");
        so.ApplyModifiedProperties();
    }
}
