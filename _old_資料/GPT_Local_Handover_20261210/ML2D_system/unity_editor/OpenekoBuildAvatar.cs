// メニュー「Openeko > Build Rough Avatar」で、Assets/Openeko/Layout/rough_layout.json の通りに
// パーツを並べた仮の立ち絵を、シーンに作る。位置は粗いので、作ったあとでScene画面で動かして直す。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

public static class OpenekoBuildAvatar
{
    [System.Serializable] class Item { public string name; public string png; public float x; public float y; public float scale; public bool flip; public int order; public bool active; }
    [System.Serializable] class Layout { public float canvasW; public float canvasH; public Item[] items; }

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

    [MenuItem("Openeko/Build Rough Avatar")]
    public static void Build()
    {
        LayoutPath = "Assets/Openeko/Layout/rough_layout.json"; PartsDir = "Assets/Openeko/Parts/"; RootName = "Avatar";
        BuildCore();
    }

    // 霊夢(Assets/Reimu 以下のファイルで、同じ仮の立ち絵を作る)。Openeko とは別の場所なので混ざらない
    [MenuItem("Openeko/Build Rough Avatar (Reimu)")]
    public static void BuildReimu()
    {
        LayoutPath = "Assets/Reimu/Layout/rough_layout.json"; PartsDir = "Assets/Reimu/Parts/"; RootName = "Avatar_Reimu";
        BuildCore();
    }

    // 見本の立ち絵の表示/非表示を切り替える(ずれを見るとき用)
    [MenuItem("Openeko/Toggle Reference (見本の立ち絵)")]
    public static void ToggleReference()
    {
        foreach (var r in Object.FindObjectsOfType<SpriteRenderer>(true))
            if (r.gameObject.name.StartsWith("参照_立ち絵")) r.gameObject.SetActive(!r.gameObject.activeSelf);
    }

    static void BuildCore()
    {
        var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(LayoutPath);
        if (ta == null) { Debug.LogError("配置ファイルが見つかりません: " + LayoutPath); return; }
        lay = JsonUtility.FromJson<Layout>(ta.text);

        var old = GameObject.Find(RootName);
        if (old != null)
        {
            if (!EditorUtility.DisplayDialog("Openeko", "シーンに " + RootName + " があります。消して作り直しますか？\n(手で直した位置は失われます)", "作り直す", "やめる")) return;
            Undo.DestroyObjectImmediate(old);
        }

        var root = new GameObject(RootName);
        Undo.RegisterCreatedObjectUndo(root, "Build Rough Avatar");

        // 動きの支点(画像を持たない空の入れ物)。親を動かすと子もついてくる。
        var bodyP = Pivot("BodyPivot", root.transform, 685, 620);
        var neckP = Pivot("NeckPivot", bodyP.transform, 688, 490);
        var headP = Pivot("HeadPivot", neckP.transform, 688, 470);
        var faceP = Pivot("Face", headP.transform, 685, 350);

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
        };

        foreach (var it in lay.items)
        {
            var sp = AssetDatabase.LoadAssetAtPath<Sprite>(PartsDir + it.png + ".png");
            if (sp == null) { Debug.LogWarning("Spriteが読めません(まだ取り込み中かも): " + it.png); continue; }
            var go = new GameObject(it.name);
            var sr = go.AddComponent<SpriteRenderer>();
            sr.sprite = sp;
            sr.sortingOrder = it.order;
            sr.flipX = it.flip;
            go.transform.localScale = new Vector3(it.scale, it.scale, 1f);
            float w = sp.rect.width * it.scale, h = sp.rect.height * it.scale;
            go.transform.position = Px(it.x + w / 2f, it.y + h / 2f);
            Transform parent;
            if (!parentOf.TryGetValue(it.name, out parent))
            {
                // 差分パーツ(brow_sad_L, mouth_a など)は、名前の前置きで親を決める
                if (it.name.StartsWith("brow_") || it.name.StartsWith("mouth_")) parent = faceP.transform;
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
