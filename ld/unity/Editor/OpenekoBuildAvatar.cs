// メニュー「Openeko > Build Rough Avatar」で、Assets/Openeko/Layout/rough_layout.json の通りに
// パーツを並べた仮の立ち絵を、シーンに作る。位置は粗いので、作ったあとでScene画面で動かして直す。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

public static class OpenekoBuildAvatar
{
    [System.Serializable] class Item { public string name; public string png; public float x; public float y; public float scale; public bool flip; public int order; public bool active; public string parent; }
    [System.Serializable] class Piv { public float[] body, neck, head, face; }
    [System.Serializable] class Layout { public float canvasW; public float canvasH; public Item[] items; public Piv pivots; }

    static string LayoutPath = "Assets/Openeko/Layout/rough_layout.json";
    static string PartsDir = "Assets/Openeko/Parts/";
    static string RootName = "Avatar";
    const float refAlpha = 0.45f;   // 見本の立ち絵の濃さ(0〜1)

    static Layout lay;

    // 元絵(バストアップ)のピクセル座標(左上原点・下向き) → Unityのワールド座標
    static Vector3 Px(float x, float y)
    {
        return new Vector3((x - lay.canvasW / 2f) / 100f, (lay.canvasH / 2f - y) / 100f, 0f);
    }

    static GameObject Pivot(string name, Transform parent, float px, float py)
    {
        var g = new GameObject(name);
        g.transform.SetParent(parent, false);
        g.transform.position = Px(px, py);
        return g;
    }

    [MenuItem("Openeko/旧ML2D/Build Rough Avatar")]
    public static void Build()
    {
        LayoutPath = "Assets/Openeko/Layout/rough_layout.json"; PartsDir = "Assets/Openeko/Parts/"; RootName = "Avatar";
        BuildCore();
    }

    // 霊夢(Assets/Reimu 以下のファイルで、同じ仮の立ち絵を作る)。Openeko とは別の場所なので混ざらない
    [MenuItem("Openeko/旧ML2D/Build Rough Avatar (Reimu)")]
    public static void BuildReimu()
    {
        LayoutPath = "Assets/Reimu/Layout/rough_layout.json"; PartsDir = "Assets/Reimu/Parts/"; RootName = "Avatar_Reimu";
        BuildCore();
    }

    // 新しい作り方(LD)のパーツで、同じ仮の立ち絵を作る。Assets/OpenekoLD 以下だけを使うので、Openeko・Reimuとは混ざらない
    [MenuItem("LD/1 組み立て (Build Rough Avatar)", false, 1)]
    public static void BuildLD()
    {
        if (!OpenekoRoot.IsLD) { EditorUtility.DisplayDialog("LD", "LD のシーン(Assets/LD/<名前>/ の下)を開いてから押してください。\nシーンが無ければ「LD > 0 シーンを作る」。", "OK"); return; }
        if (OpenekoRoot.Dir == "Assets/OpenekoLD" && !EditorUtility.DisplayDialog("LD", "いま開いているのは、最初の試作のシーン(Assets/OpenekoLD)です。\n一括処理(ld.py)で作ったキャラは Assets/LD/<名前>/ のシーンで組み立ててください(「LD > 0 シーンを作る」)。\n\nこのまま試作のパーツで組み立てますか?", "このまま組み立てる", "やめる")) return;
        BuildLDCore(false);
    }

    // 一括設定が既存アバターの置換を確認済みの場合のみ使う。
    internal static void BuildLDConfirmed() { BuildLDCore(true); }

    static void BuildLDCore(bool confirmed)
    {
        LayoutPath = OpenekoRoot.Dir + "/Layout/rough_layout.json"; PartsDir = OpenekoRoot.Dir + "/Parts/"; RootName = "Avatar_LD";
        BuildCore(confirmed);
    }

    // 見本の立ち絵の表示/非表示を切り替える(ずれを見るとき用)
    [MenuItem("Openeko/旧ML2D/Toggle Reference (見本の立ち絵)")]
    [MenuItem("LD/見本の立ち絵を出す・消す", false, 50)]
    public static void ToggleReference()
    {
        foreach (var r in Object.FindObjectsOfType<SpriteRenderer>(true))
            if (r.gameObject.name.StartsWith("参照_立ち絵")) r.gameObject.SetActive(!r.gameObject.activeSelf);
    }

    static void BuildCore(bool confirmed = false)
    {
        var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(LayoutPath);
        if (ta == null) { Debug.LogError("配置ファイルが見つかりません: " + LayoutPath); return; }
        lay = JsonUtility.FromJson<Layout>(ta.text);

        var old = GameObject.Find(RootName);
        if (old != null)
        {
            if (!confirmed && !EditorUtility.DisplayDialog("Openeko", "シーンに " + RootName + " があります。消して作り直しますか？\n(手で直した位置は失われます)", "作り直す", "やめる")) return;
            Undo.DestroyObjectImmediate(old);
        }

        var root = new GameObject(RootName);
        Undo.RegisterCreatedObjectUndo(root, "Build Rough Avatar");

        // 動きの支点(画像を持たない空の入れ物)。親を動かすと子もついてくる。
        // 回転の中心: ld.py が、あごの位置から決めた値(pivots)。無い時は、オペねこ(胸から上)の値
        var pv = lay.pivots != null && lay.pivots.head != null && lay.pivots.head.Length == 2 ? lay.pivots : null;
        var bodyP = pv != null ? Pivot("BodyPivot", root.transform, pv.body[0], pv.body[1]) : Pivot("BodyPivot", root.transform, 685, 620);
        var neckP = pv != null ? Pivot("NeckPivot", bodyP.transform, pv.neck[0], pv.neck[1]) : Pivot("NeckPivot", bodyP.transform, 688, 490);
        var headP = pv != null ? Pivot("HeadPivot", neckP.transform, pv.head[0], pv.head[1]) : Pivot("HeadPivot", neckP.transform, 688, 470);
        var faceP = pv != null ? Pivot("Face", headP.transform, pv.face[0], pv.face[1]) : Pivot("Face", headP.transform, 685, 350);

        var parentOf = new Dictionary<string, Transform>
        {
            { "body", bodyP.transform }, { "neck", neckP.transform },
            { "hair_back", headP.transform }, { "hair_front", headP.transform },
            { "ear_L", headP.transform }, { "ear_R", headP.transform }, { "headset", headP.transform },
            { "face_base", faceP.transform }, { "eye_L", faceP.transform }, { "eye_R", faceP.transform },
            { "brow_L", faceP.transform }, { "brow_R", faceP.transform }, { "mouth", faceP.transform },
            // 霊夢など(頭の飾り・髪の房は頭について動く。袖・えりは体について動く)
            { "ribbon", headP.transform }, { "hair_side_L", headP.transform }, { "hair_side_R", headP.transform },
            { "hair_tube_L", headP.transform }, { "hair_tube_R", headP.transform },
            { "collar_back", bodyP.transform }, { "ascot", bodyP.transform },
            { "sleeve_L", bodyP.transform }, { "sleeve_R", bodyP.transform },
            { "arm_L", bodyP.transform }, { "arm_R", bodyP.transform },
            // LD: 前髪は根元(頭)について動く。塊(L/C/R)と土台(base)
            { "hair_front_base", headP.transform }, { "hair_front_L", headP.transform }, { "hair_front_C", headP.transform }, { "hair_front_R", headP.transform },
        };

        foreach (var it in lay.items)
        {
            var sp = AssetDatabase.LoadAssetAtPath<Sprite>(PartsDir + it.png + ".png");
            if (sp == null && OpenekoRoot.IsLD && (it.name == "ear_L" || it.name == "ear_R")) continue;
            if (sp == null) { Debug.LogWarning("Spriteが読めません(まだ取り込み中かも): " + it.png); continue; }
            var go = new GameObject(it.name);
            var sr = go.AddComponent<SpriteRenderer>();
            sr.sprite = sp;
            sr.sortingOrder = it.order;
            sr.flipX = it.flip;
            go.transform.localScale = new Vector3(it.scale, it.scale, 1f);
            float w = sp.rect.width * it.scale, h = sp.rect.height * it.scale;
            go.transform.position = Px(it.x + w / 2f, it.y + h / 2f);
            Transform parent = null;
            // LD: 配置ファイルに書いてある支点(body / neck / head / face)を使う
            if (!string.IsNullOrEmpty(it.parent))
            {
                string pb = it.parent, grp = null; int sl = pb.IndexOf('/');
                if (sl >= 0) { grp = pb.Substring(sl + 1); pb = pb.Substring(0, sl); }   // "head/帽子" = 頭の下の「帽子」というまとまり(帽子の手前と奥を一緒に出し入れできる)
                parent = pb == "body" ? bodyP.transform : pb == "neck" ? neckP.transform : pb == "face" ? faceP.transform : headP.transform;
                if (!string.IsNullOrEmpty(grp))
                {
                    var g = parent.Find(grp);
                    if (g == null) { var go2 = new GameObject(grp); go2.transform.SetParent(parent, false); g = go2.transform; }
                    parent = g;
                }
            }
            if (parent == null && !parentOf.TryGetValue(it.name, out parent))
            {
                // 差分パーツ(brow_sad_L, mouth_a など)は、名前の前置きで親を決める
                if (it.name.StartsWith("brow_") || it.name.StartsWith("mouth_") || it.name.StartsWith("eye_")) parent = faceP.transform;   // eye_ = LD の目の層
                else parent = root.transform;
            }
            go.transform.SetParent(parent, true);   // true = 見た目の位置は変えずに親につなぐ
            go.SetActive(it.active);
        }

        // 見本の立ち絵(あれば)。うすく重ねて、ずれを見るため。メニュー「Openeko > Toggle Reference」で出し入れ、数字は下の refAlpha
        var rsp = AssetDatabase.LoadAssetAtPath<Sprite>(PartsDir + "reference_standing.png");
        if (rsp != null)
        {
            var rg = new GameObject("参照_立ち絵(見本)");
            var rr = rg.AddComponent<SpriteRenderer>();
            rr.sprite = rsp; rr.sortingOrder = 1000; rr.color = new Color(1f, 1f, 1f, refAlpha);
            rg.transform.SetParent(root.transform, false);
            rg.transform.position = Px(lay.canvasW / 2f, lay.canvasH / 2f);
        }

        // カメラ: 正射影にして、立ち絵が縦いっぱいに入る大きさにする
        var cam = Camera.main;
        if (cam != null)
        {
            Undo.RecordObject(cam, "LD Camera");
            Undo.RecordObject(cam.transform, "LD Camera");
            cam.orthographic = true;
            cam.orthographicSize = lay.canvasH / 200f;
            cam.transform.position = new Vector3(0f, 0f, -10f);
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.2f, 0.2f, 0.2f, 1f);
        }

        Selection.activeGameObject = root;
        Debug.Log("Openeko: 仮の立ち絵を作りました。Scene画面で、パーツの位置と大きさを直してください。");
    }
}
