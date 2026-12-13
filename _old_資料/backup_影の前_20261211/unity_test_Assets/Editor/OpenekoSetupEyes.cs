// メニュー「Openeko > Setup Eyes」: 目を3層(白目 / 黒目 / まつ毛)に分けて、視線を動かせるようにする。
//  - eye_L / eye_R の絵を「まつ毛」だけの絵に差し替える(位置・大きさは変わらない)
//  - 子に white(白目) / iris(黒目) / crease(二重まぶたの線) / lowerlash(下まつ毛) / mask(白目の形で黒目を切り抜く) を作る
//  - Avatar に OpenekoGaze を付けてつなぐ
// 何回押してもよい。
using UnityEditor;
using UnityEngine;
using Openeko;

public static class OpenekoSetupEyes
{
    static string PartsDir { get { return OpenekoRoot.Dir + "/Parts/"; } }

    static Transform FindDeep(Transform root, string name)
    {
        if (root.name == name) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            var r = FindDeep(root.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    // Unityでは GetComponent の結果に「??」は使えない(見つからない時に偽のnullが返るため)。必ずこちらを使う。
    static T GetOrAdd<T>(Transform t) where T : Component
    {
        var c = t.GetComponent<T>();
        if (c == null) c = t.gameObject.AddComponent<T>();
        return c;
    }

    static Sprite Load(string n) { return AssetDatabase.LoadAssetAtPath<Sprite>(PartsDir + n + ".png"); }

    static Transform Child(Transform parent, string name)
    {
        var t = parent.Find(name);
        if (t != null) return t;
        var g = new GameObject(name);
        Undo.RegisterCreatedObjectUndo(g, "Setup Eyes");
        g.transform.SetParent(parent, false);
        return g.transform;
    }

    static Transform Build(Transform eye, string set, int whiteOrder, int irisOrder, int lashOrder, int maskBack, int maskFront)
    {
        var sw = Load(set + "_white"); var si = Load(set + "_iris"); var sl = Load(set + "_lash"); var sc = Load(set + "_crease"); var sd = Load(set + "_lowerlash"); var so = Load(set + "_opening");
        if (sw == null || si == null || sl == null || sc == null || sd == null || so == null) { Debug.LogWarning("Openeko: 目の絵が読み込めません(取り込み中かも): " + set); return null; }
        var sr = eye.GetComponent<SpriteRenderer>();
        Undo.RecordObject(sr, "Setup Eyes");
        sr.sprite = sl; sr.sortingOrder = lashOrder;
        bool flip = sr.flipX;

        var w = Child(eye, "white");
        var wr = GetOrAdd<SpriteRenderer>(w);
        wr.sprite = sw; wr.sortingOrder = whiteOrder; wr.flipX = flip;
        wr.maskInteraction = SpriteMaskInteraction.VisibleInsideMask;   // 目の開き(opening)の外にはみ出した白目を隠す
        w.localPosition = Vector3.zero; w.localScale = Vector3.one;

        var iris = Child(eye, "iris");
        var ir = GetOrAdd<SpriteRenderer>(iris);
        ir.sprite = si; ir.sortingOrder = irisOrder; ir.flipX = flip;
        ir.maskInteraction = SpriteMaskInteraction.VisibleInsideMask;
        iris.localPosition = Vector3.zero; iris.localScale = Vector3.one;

        var cr = Child(eye, "crease");     // まぶたの肌と二重のライン(まつ毛の下、黒目の上)
        var cs = GetOrAdd<SpriteRenderer>(cr);
        cs.sprite = sc; cs.sortingOrder = lashOrder - 1; cs.flipX = flip;
        cs.maskInteraction = SpriteMaskInteraction.None;
        cr.localPosition = Vector3.zero; cr.localScale = Vector3.one;

        var lo = Child(eye, "lowerlash");   // 下まつ毛(下まぶたの線)
        var ls = GetOrAdd<SpriteRenderer>(lo);
        ls.sprite = sd; ls.sortingOrder = lashOrder - 1; ls.flipX = flip;
        ls.maskInteraction = SpriteMaskInteraction.None;
        lo.localPosition = Vector3.zero; lo.localScale = Vector3.one;

        var m = Child(eye, "mask");
        var sm = GetOrAdd<SpriteMask>(m);
        sm.sprite = so;   // 目の開きの形(まつ毛と下まつ毛の間)
        sm.isCustomRangeActive = true;
        sm.backSortingOrder = maskBack; sm.frontSortingOrder = maskFront;
        m.localPosition = Vector3.zero; m.localScale = new Vector3(flip ? -1f : 1f, 1f, 1f);
        EditorUtility.SetDirty(sr);
        return iris;
    }

    // まばたき用に、閉じていく途中の絵(f1〜f4)を OpenekoBlink につなぐ
    static Sprite[] Frames(string set, string kind)
    {
        var arr = new Sprite[5];
        arr[0] = Load(set + "_" + kind);
        for (int i = 1; i <= 4; i++) arr[i] = Load(set + "_" + kind + "_f" + i);
        foreach (var x in arr) if (x == null) return null;
        return arr;
    }

    static OpenekoBlink.EyeSet BuildBlink(Transform eye, string set)
    {
        var old = eye.Find("blink");
        if (old != null) Undo.DestroyObjectImmediate(old.gameObject);   // 前の方式の部品は消す
        var lf = Frames(set, "lash"); var cf = Frames(set, "crease"); var of = Frames(set, "opening");
        if (lf == null || cf == null || of == null) { Debug.LogWarning("Openeko: まばたきの絵が読み込めません(取り込み中かも): " + set); return null; }
        var crease = eye.Find("crease"); var mask = eye.Find("mask");
        // [0](開いた状態)は、いま設定されている絵をそのまま使う(手で直したものを変えない)
        var lashSr = eye.GetComponent<SpriteRenderer>();
        if (lashSr != null && lashSr.sprite != null) lf[0] = lashSr.sprite;
        if (crease != null) { var cr0 = crease.GetComponent<SpriteRenderer>(); if (cr0 != null && cr0.sprite != null) cf[0] = cr0.sprite; }
        if (mask != null) { var mk0 = mask.GetComponent<SpriteMask>(); if (mk0 != null && mk0.sprite != null) of[0] = mk0.sprite; }
        var hide = new System.Collections.Generic.List<SpriteRenderer>();
        foreach (var n in new[] { "white", "iris" })
        {
            var t = eye.Find(n);
            if (t != null) { var r = t.GetComponent<SpriteRenderer>(); if (r != null) hide.Add(r); }
        }
        return new OpenekoBlink.EyeSet
        {
            lash = eye.GetComponent<SpriteRenderer>(),
            crease = crease != null ? crease.GetComponent<SpriteRenderer>() : null,
            mask = mask != null ? mask.GetComponent<SpriteMask>() : null,
            hideWhenClosed = hide.ToArray(),
            lashFrames = lf, creaseFrames = cf, openingFrames = of
        };
    }

    [MenuItem("Openeko/旧ML2D/Setup Eyes")]
    public static void Setup()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var eL = FindDeep(avatar.transform, "eye_L");
        var eR = FindDeep(avatar.transform, "eye_R");
        if (eL == null || eR == null) { Debug.LogError("Openeko: eye_L / eye_R が見つかりません。"); return; }

        if (eL.Find("iris") != null || eR.Find("iris") != null)
        {
            if (!EditorUtility.DisplayDialog("Openeko",
                "目はすでに設定済みです。もう一度 Setup Eyes をすると、手で直した位置・大きさ・マスク・重なり順が初期値に戻ります。\n\nまばたきだけ入れたいときは、「Openeko > Setup Blink (調整を残す)」を使ってください。\n\n初期値に戻しますか？",
                "戻す", "やめる")) return;
        }
        // 左右の黒目の重なり順を分けて、切り抜き(マスク)が左右で干渉しないようにする
        var iL = Build(eL, "eye_open_a", 13, 14, 18, 12, 14);
        var iR = Build(eR, "eye_open_b", 15, 16, 18, 14, 16);
        if (iL == null || iR == null) return;

        var g = avatar.GetComponent<OpenekoGaze>();
        if (g == null) g = Undo.AddComponent<OpenekoGaze>(avatar);
        g.irisL = iL; g.irisR = iR;
        EditorUtility.SetDirty(g);

        var bl = avatar.GetComponent<OpenekoBlink>();
        if (bl == null) bl = Undo.AddComponent<OpenekoBlink>(avatar);
        var sL = BuildBlink(eL, "eye_open_a"); var sR = BuildBlink(eR, "eye_open_b");
        if (sL != null && sR != null) bl.eyes = new[] { sL, sR };
        EditorUtility.SetDirty(bl);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: 目とまばたきの準備ができました。Tキーで、声・視線・まばたきのテストが動きます。Playして、Avatar の Openeko Gaze の Gaze X / Y を動かすと視線が動きます。");
    }

    [MenuItem("Openeko/旧ML2D/Setup Blink (調整を残す)")]
    public static void SetupBlinkOnly()
    {
        var avatar = GameObject.Find(OpenekoRoot.AvatarName);
        if (avatar == null) { Debug.LogError("Openeko: シーンに Avatar が見つかりません。"); return; }
        var eL = FindDeep(avatar.transform, "eye_L");
        var eR = FindDeep(avatar.transform, "eye_R");
        if (eL == null || eR == null) { Debug.LogError("Openeko: eye_L / eye_R が見つかりません。"); return; }
        var bl = avatar.GetComponent<OpenekoBlink>();
        if (bl == null) bl = Undo.AddComponent<OpenekoBlink>(avatar);
        var sL = BuildBlink(eL, "eye_open_a"); var sR = BuildBlink(eR, "eye_open_b");
        if (sL != null && sR != null) bl.eyes = new[] { sL, sR };
        EditorUtility.SetDirty(bl);
        Selection.activeGameObject = avatar;
        Debug.Log("Openeko: まばたきをつなぎました(位置・大きさ・マスクなど、手で直した設定は変えていません)。");
    }
}
