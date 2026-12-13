// メニュー「Openeko > Add Ribbon Sway (リボンを左右に分けて揺らす)」
// 大きなリボンを、左の羽根・右の羽根・真ん中(結び目)の3つに分けて、羽根を根元(結び目のそば)から少しだけ回して揺らす。
//  - 土台(ribbon_base)は、リボンの真ん中の帯だけ(結び目と、羽根の境目の下)。その上に、ribbon_L / ribbon_R(羽根。リボンと同じ大きさ。真ん中側の境目だけぼかしてある)を重ねて回す。ない(オペねこ)ときは何もしない。
//  - 揺れの強さは OpenekoMotion の「髪」の一覧(ribbon_L / ribbon_R)で調整する。小さいほど、ゆっくり・小さく揺れる。
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class OpenekoSetupRibbon
{
    // 軸の位置(リボンの絵の幅・高さに対する割合。左上が原点)
    static readonly float 軸の高さ = 0.12f, 軸の左右 = 0.40f;
    static readonly float ゆらゆら角度 = 1.5f, 頭への反応 = 0.04f;

    static Sprite Load(string n) { return AssetDatabase.LoadAssetAtPath<Sprite>(OpenekoRoot.Dir + "/Parts/" + n + ".png"); }

    [MenuItem("Openeko/旧ML2D/Add Ribbon Sway (リボンを左右に分けて揺らす)")]
    public static void Add()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var rib = OpenekoSetupEars.FindDeep(avatar.transform, "ribbon");
        var sr = rib != null ? rib.GetComponent<SpriteRenderer>() : null;
        if (sr == null) { Debug.Log("Openeko: ribbon がないので、リボンの揺れは飛ばします。"); return; }
        var sBase = Load("ribbon_base"); var sL = Load("ribbon_L"); var sR = Load("ribbon_R");
        if (sBase == null || sL == null || sR == null) { Debug.Log("Openeko: ribbon_base / ribbon_L / ribbon_R の絵がないので、リボンの揺れは飛ばします。"); return; }
        var motion = Object.FindObjectOfType<OpenekoMotion>();
        if (motion == null) { Debug.LogError("Openeko: OpenekoMotion が見つかりません。"); return; }
        // すでに分けてあれば、古いものを消して作り直す(前の版は土台が真ん中だけで、境目が透けた)
        var items = new List<OpenekoMotion.HairItem>(motion.hair ?? new OpenekoMotion.HairItem[0]);
        foreach (var nm in new[] { "ribbon_L_Pivot", "ribbon_R_Pivot" })
        {
            var old = rib.Find(nm);
            if (old != null) { items.RemoveAll(it => it == null || it.pivot == old); Undo.DestroyObjectImmediate(old.gameObject); }
        }
        items.RemoveAll(it => it == null || it.pivot == null);

        Undo.RecordObject(sr, "Add Ribbon Sway");
        sr.sprite = sBase;                                                 // 土台は、羽根の境目(ぼかした所)の下だけに敷く絵。羽根の外側は下に何も敷かないので、二重に見えない
        float ppu = sBase.pixelsPerUnit, W = sBase.rect.width, H = sBase.rect.height; var pv = sBase.pivot;
        var defs = new[] { new { key = "L", sp = sL, x = W * 軸の左右, phase = 0.9f }, new { key = "R", sp = sR, x = W * (1f - 軸の左右), phase = 3.4f } };
        foreach (var d in defs)
        {
            var local = new Vector3((d.x - pv.x) / ppu, ((H - H * 軸の高さ) - pv.y) / ppu, 0f);
            var piv = new GameObject("ribbon_" + d.key + "_Pivot");
            Undo.RegisterCreatedObjectUndo(piv, "Add Ribbon Sway");
            piv.transform.SetParent(rib, false); piv.transform.localPosition = local;
            var g = new GameObject("ribbon_" + d.key);
            Undo.RegisterCreatedObjectUndo(g, "Add Ribbon Sway");
            g.transform.SetParent(piv.transform, false); g.transform.localPosition = new Vector3(-local.x, -local.y, -0.001f);   // 土台より手前
            var r = g.AddComponent<SpriteRenderer>();
            r.sprite = d.sp; r.sortingLayerID = sr.sortingLayerID; r.sortingOrder = sr.sortingOrder;
            r.maskInteraction = sr.maskInteraction; r.flipX = sr.flipX; r.color = sr.color;
            items.Add(new OpenekoMotion.HairItem { pivot = piv.transform, ambientDeg = ゆらゆら角度, gravityFollow = 0.05f, inertiaGain = 頭への反応, smoothTime = 0.18f, phase = d.phase });
        }
        Undo.RecordObject(motion, "Add Ribbon Sway");
        motion.hair = items.ToArray();
        EditorUtility.SetDirty(motion); EditorUtility.SetDirty(sr);
        EditorSceneManager.MarkSceneDirty(avatar.scene);
        Debug.Log("Openeko: リボンを左右に分けました。揺れの強さは OpenekoMotion の「髪」の ribbon_L / ribbon_R で調整できます。");
    }
}
