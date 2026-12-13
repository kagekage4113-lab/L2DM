// メニュー「Openeko > Add Hair Chunks」: 前髪を、ウィッグのような「3つの塊(左・中・右)」に分けて、根元から回して揺らす。
//  - 髪がたわむ(曲がる)ことはなく、塊ごとにゆっくり回るだけ。止まっているときは、元の絵とほぼ同じ。
//  - 土台(base)の上に、左・右・中の塊を重ねる(境目はぼかしてあるので、動いてもすき間が見えにくい)。
//  - 揺れの強さは OpenekoMotion の「髪」の一覧(hair_front_new_L / _C / _R)で調整する。
//  - 外したいとき: メニュー「Openeko > Remove Hair Chunks」(絵も元に戻る)。
// 絵は Parts の hair_front2_base / _L / _C / _R(元の hair_front2 と同じ大きさ)。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupHairChunks
{
    static string Dir { get { return OpenekoRoot.Dir + "/Parts/"; } }
    // 塊ごとの回転の軸(元絵のピクセル座標。左上が原点)。 名前, x, y, ゆらゆら角度, 頭への反応, 位相, 手前への順番
    static readonly (string key, float px, float py, float amb, float inertia, float phase, int order)[] Chunks = {
        ("L",  95f, 112f, 2.6f, 0.075f, 0.4f, 1),
        ("R", 455f, 112f, 2.6f, 0.075f, 2.9f, 1),
        ("C", 270f, 112f, 2.0f, 0.060f, 1.6f, 2),
    };

    // 霊夢: 前髪の絵の大きさに合わせた軸の位置(幅・高さに対する割合)。左・右・中の塊を、絵の根元の高さで回す
    static readonly float ReimuRootY = 0.12f, ReimuSideX = 0.18f;
    static (string key, float px, float py, float amb, float inertia, float phase, int order)[] ReimuChunks(Sprite b)
    {
        float W = b.rect.width, H = b.rect.height;
        return new[] {
            ("L", W * ReimuSideX,        H * ReimuRootY, 2.6f, 0.075f, 0.4f, 1),
            ("R", W * (1f - ReimuSideX), H * ReimuRootY, 2.6f, 0.075f, 2.9f, 1),
            ("C", W * 0.5f,              H * ReimuRootY, 2.0f, 0.060f, 1.6f, 2),
        };
    }

    static Sprite Load(string name) { return AssetDatabase.LoadAssetAtPath<Sprite>(Dir + name + ".png"); }

    [MenuItem("Openeko/旧ML2D/Add Hair Chunks")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var hair = OpenekoSetupEars.FindDeep(avatar.transform, "hair_front_new");
        if (hair == null && OpenekoRoot.IsReimu) hair = OpenekoSetupEars.FindDeep(avatar.transform, "hair_front");   // 霊夢の前髪の名前
        var sr = hair != null ? hair.GetComponent<SpriteRenderer>() : null;
        var motion = Object.FindObjectOfType<OpenekoMotion>();
        if (sr == null || motion == null) { Debug.LogError("Openeko: hair_front_new か OpenekoMotion が見つかりません。"); return; }
        var sBase = Load("hair_front2_base");
        if (sBase == null) { Debug.LogError("Openeko: Parts の hair_front2_base が読み込めません(取り込み中かも)。少し待ってからもう一度。"); return; }
        if (hair.Find("hair_front_new_C_Pivot") != null) { Debug.Log("Openeko: 前髪の塊は、すでに作ってあります。"); return; }

        // 髪の揺れ(網)が付いていたら止める
        foreach (var sway in Object.FindObjectsOfType<OpenekoHairSway>()) { Undo.RecordObject(sway, "Add Hair Chunks"); sway.enabled = false; }   // たわむ揺れは、すべて止める

        Undo.RecordObject(sr, "Add Hair Chunks");
        sr.sprite = sBase;                                             // 土台(根元〜真ん中まで)
        sr.enabled = true;

        var items = new List<OpenekoMotion.HairItem>(motion.hair ?? new OpenekoMotion.HairItem[0]);
        var pv = sBase.pivot; float ppu = sBase.pixelsPerUnit; float H = sBase.rect.height;
        var chunks = OpenekoRoot.IsReimu ? ReimuChunks(sBase) : Chunks;
        foreach (var c in chunks)
        {
            var sp = Load("hair_front2_" + c.key);
            if (sp == null) { Debug.LogWarning("Openeko: 絵が読み込めません: hair_front2_" + c.key); continue; }
            // 軸の位置(絵の中のローカル座標)
            var local = new Vector3((c.px - pv.x) / ppu, ((H - c.py) - pv.y) / ppu, 0f);
            var piv = new GameObject("hair_front_new_" + c.key + "_Pivot");
            Undo.RegisterCreatedObjectUndo(piv, "Add Hair Chunks");
            piv.transform.SetParent(hair, false);
            piv.transform.localPosition = local;
            var g = new GameObject("hair_front_new_" + c.key);
            Undo.RegisterCreatedObjectUndo(g, "Add Hair Chunks");
            g.transform.SetParent(piv.transform, false);
            g.transform.localPosition = -local;
            var r = g.AddComponent<SpriteRenderer>();
            r.sprite = sp; r.sortingLayerID = sr.sortingLayerID; r.sortingOrder = sr.sortingOrder;
            r.maskInteraction = sr.maskInteraction; r.flipX = sr.flipX; r.color = sr.color;
            g.transform.localPosition = new Vector3(-local.x, -local.y, -0.001f * c.order);   // 同じ順番のとき、手前に出す
            items.Add(new OpenekoMotion.HairItem { pivot = piv.transform, ambientDeg = c.amb, gravityFollow = 0.1f, inertiaGain = c.inertia, smoothTime = 0.13f, phase = c.phase });
        }

        // 前髪全体の、固いまま回る動きは弱める(塊の動きに任せる)
        foreach (var it in items)
            if (it != null && it.pivot != null && it.pivot.name == "hair_front_new_Pivot") { it.ambientDeg *= 0.4f; it.inertiaGain *= 0.5f; }

        Undo.RecordObject(motion, "Add Hair Chunks");
        motion.hair = items.ToArray();
        EditorUtility.SetDirty(motion); EditorUtility.SetDirty(sr);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: 前髪を3つの塊にしました。揺れの強さは OpenekoMotion の「髪」で調整できます(各塊の「ゆらゆらの角度」「頭の動きに遅れて振れる強さ」)。");
    }

    [MenuItem("Openeko/旧ML2D/Remove Hair Chunks")]
    public static void Remove()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) return;
        var hair = OpenekoSetupEars.FindDeep(avatar.transform, "hair_front_new");
        if (hair == null && OpenekoRoot.IsReimu) hair = OpenekoSetupEars.FindDeep(avatar.transform, "hair_front");   // 霊夢の前髪の名前
        var motion = Object.FindObjectOfType<OpenekoMotion>();
        if (hair == null || motion == null) return;
        var sr = hair.GetComponent<SpriteRenderer>();
        var orig = AssetDatabase.LoadAssetAtPath<Sprite>(Dir + "hair_front2.png");
        if (sr != null && orig != null) { Undo.RecordObject(sr, "Remove Hair Chunks"); sr.sprite = orig; }
        var items = new List<OpenekoMotion.HairItem>();
        foreach (var it in motion.hair ?? new OpenekoMotion.HairItem[0])
            if (it != null && !(it.pivot != null && it.pivot.name.StartsWith("hair_front_new_") && it.pivot.name.EndsWith("_Pivot") && it.pivot.name != "hair_front_new_Pivot")) items.Add(it);
        foreach (var it in items)
            if (it.pivot != null && it.pivot.name == "hair_front_new_Pivot") { it.ambientDeg = 1.0f; it.inertiaGain = 0.03f; }   // 初期値に戻す
        foreach (var k in new[] { "L", "C", "R" })
        {
            var p = hair.Find("hair_front_new_" + k + "_Pivot");
            if (p != null) Undo.DestroyObjectImmediate(p.gameObject);
        }
        Undo.RecordObject(motion, "Remove Hair Chunks");
        motion.hair = items.ToArray();
        EditorUtility.SetDirty(motion);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: 前髪の塊をなくして、元の1枚に戻しました。");
    }
}
