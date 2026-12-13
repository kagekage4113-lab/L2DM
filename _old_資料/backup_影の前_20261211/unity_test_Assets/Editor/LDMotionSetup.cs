// LD のメニュー 0・4〜7(オペねこ ML2D の動きの仕組みを流用)。
//  0 シーンを作る: Project で Assets/LD/<名前> フォルダを選んで押す → そのフォルダに scene.unity を作って開く
//  4 体と髪の動き: OpenekoMotion を付け、Layout/ld_rig.json に書いてある支点で髪を揺らす
//  5 うなずき / 6 耳(ケモミミ): オペねこのメニューを呼ぶ
//  7 胸の弾力: OpenekoSoftBody。目印の位置は ld_rig.json(C2 の胸の目印があればそれ、無ければ推定)
//  8 揺れもの: スカート・ネクタイなどに LDSwayBend(根元を固定して、先を曲げて揺らす)
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class LDMotionSetup
{
    [System.Serializable] class HairSpec { public string name; public float[] pivot; public float amb, grav, inertia, phase; }
    [System.Serializable] class Chest { public float[] L, R, armL, armR; }
    [System.Serializable] class SwaySpec { public string name; public float[] anchor; public float length; public string kind; public float amp; }
    [System.Serializable] class Rig { public HairSpec[] hair; public string[] ears; public Chest chest; public float[] canvas; public SwaySpec[] sway; }

    static GameObject Avatar()
    {
        var a = GameObject.Find("Avatar_LD");
        if (a == null) EditorUtility.DisplayDialog("LD", "シーンに Avatar_LD がありません。先に「LD > 1 組み立て」を押してください。", "OK");
        return a;
    }
    static Rig LoadRig()
    {
        var ta = AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/ld_rig.json");
        if (ta == null)
        {
            EditorUtility.DisplayDialog("LD", "動きの設定(ld_rig.json)が見つかりません: " + OpenekoRoot.Dir + "/Layout/\n\n" +
                "一括処理(ld.py)で作ったキャラは、Assets/LD/<名前>/ の下のシーンで押してください。\n" +
                "Project で Assets/LD/<名前> フォルダを選び、「LD > 0 シーンを作る」で新しいシーンを作れます。", "OK");
            return null;
        }
        return JsonUtility.FromJson<Rig>(ta.text);
    }
    // 元絵の画素座標 → ワールド座標(組み立てと同じ式)
    static Vector3 Px(Transform root, Rig r, float x, float y)
    { float W = r.canvas[0], H = r.canvas[1]; return root.TransformPoint(new Vector3((x - W / 2f) / 100f, (H / 2f - y) / 100f, 0f)); }

    [MenuItem("LD/0 シーンを作る (フォルダを選んでから)", false, 0)]
    public static void NewScene()
    {
        string dir = Selection.activeObject != null ? AssetDatabase.GetAssetPath(Selection.activeObject) : "";
        if (!AssetDatabase.IsValidFolder(dir) || !dir.StartsWith("Assets/LD/"))
        { EditorUtility.DisplayDialog("LD", "Project で Assets/LD/<キャラ名> のフォルダを選んでから押してください。\n(ld.py install でコピーしたフォルダ)", "OK"); return; }
        string path = dir + "/scene.unity";
        if (File.Exists(path)) { if (!EditorUtility.DisplayDialog("LD", path + " があります。開きますか?", "開く", "やめる")) return; EditorSceneManager.OpenScene(path); return; }
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        var sc = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        EditorSceneManager.SaveScene(sc, path);
        Debug.Log("LD: シーンを作りました: " + path + "  次は「LD > 1 組み立て」。");
    }

    [MenuItem("LD/4 体と髪の動き (Motion)", false, 4)]
    public static void SetupMotion()
    {
        var avatar = Avatar(); if (avatar == null) return; var rig = LoadRig(); if (rig == null) return;
        var head = OpenekoSetupEars.FindDeep(avatar.transform, "HeadPivot");
        var body = OpenekoSetupEars.FindDeep(avatar.transform, "BodyPivot");
        if (head == null || body == null) { Debug.LogError("LD: HeadPivot / BodyPivot が見つかりません。"); return; }
        var items = new List<OpenekoMotion.HairItem>();
        foreach (var h in rig.hair)
        {
            if (h.name == "hair_front_base") continue;              // 前髪の土台(地肌の髪)は動かさない。0 でも動くので、一覧に入れない
            var t = OpenekoSetupEars.FindDeep(avatar.transform, h.name);
            if (t == null) { Debug.LogWarning("LD: 見つかりません(飛ばします): " + h.name); continue; }
            Transform piv;
            if (t.parent != null && t.parent.name == h.name + "_Pivot") piv = t.parent;
            else
            {
                var sr = t.GetComponent<SpriteRenderer>(); if (sr == null) continue;
                var g = new GameObject(h.name + "_Pivot");
                Undo.RegisterCreatedObjectUndo(g, "LD Motion");
                g.transform.SetParent(head, false);
                bool hasPivot = h.pivot != null && h.pivot.Length == 2;
                g.transform.position = hasPivot ? Px(avatar.transform, rig, h.pivot[0], h.pivot[1]) : new Vector3(sr.bounds.center.x, sr.bounds.max.y, t.position.z);
                Undo.SetTransformParent(t, g.transform, "LD Motion");   // 見た目の位置は変えない
                piv = g.transform;
            }
            items.Add(new OpenekoMotion.HairItem { pivot = piv, ambientDeg = h.amb, gravityFollow = h.grav, inertiaGain = h.inertia, smoothTime = 0.13f, phase = h.phase });
        }
        var m = avatar.GetComponent<OpenekoMotion>() ?? Undo.AddComponent<OpenekoMotion>(avatar);
        Undo.RecordObject(m, "LD Motion");
        m.bodyPivot = body; m.headPivot = head; m.hair = items.ToArray();
        EditorUtility.SetDirty(m);
        Selection.activeGameObject = avatar;
        Debug.Log("LD: 体と髪の動きを付けました(髪 " + items.Count + " 本)。揺れの強さは Avatar_LD の OpenekoMotion の「髪」で調整できます。");
    }

    [MenuItem("LD/5 うなずき (Nod)", false, 5)]
    public static void SetupNod() { EditorApplication.ExecuteMenuItem("Openeko/旧ML2D/Setup Nod"); }

    [MenuItem("LD/6 耳 ケモミミのとき (Ears)", false, 6)]
    public static void SetupEars()
    {
        var rig = LoadRig();
        if (rig != null && (rig.ears == null || rig.ears.Length == 0)) { EditorUtility.DisplayDialog("LD", "このキャラには動物の耳がありません(ld_rig.json)。", "OK"); return; }
        EditorApplication.ExecuteMenuItem("Openeko/旧ML2D/Add Ears");
    }

    [MenuItem("LD/7 胸の弾力 オプション (Chest)", false, 7)]
    public static void SetupChest()
    {
        var avatar = Avatar(); if (avatar == null) return; var rig = LoadRig(); if (rig == null) return;
        if (rig.chest == null || rig.chest.L == null || rig.chest.L.Length < 2) { EditorUtility.DisplayDialog("LD", "胸の目印の推定がありません。", "OK"); return; }
        var body = OpenekoSetupEars.FindDeep(avatar.transform, "body");
        if (body == null || body.GetComponent<SpriteRenderer>() == null) { Debug.LogError("LD: body が見つかりません。"); return; }
        var sb = body.GetComponent<OpenekoSoftBody>() ?? Undo.AddComponent<OpenekoSoftBody>(body.gameObject);
        Transform Mark(string name, float[] p)
        {
            var t = body.Find(name);
            if (t == null) { var g = new GameObject(name); Undo.RegisterCreatedObjectUndo(g, "LD Chest"); g.transform.SetParent(body, false); t = g.transform; }
            t.position = Px(avatar.transform, rig, p[0], p[1]); return t;
        }
        Undo.RecordObject(sb, "LD Chest");
        sb.chestL = Mark("chest_L", rig.chest.L); sb.chestR = Mark("chest_R", rig.chest.R);
        bool arms = rig.chest.armL != null && rig.chest.armL.Length == 2 && rig.chest.armR != null && rig.chest.armR.Length == 2;
        sb.armL = arms ? Mark("arm_L", rig.chest.armL) : null; sb.armR = arms ? Mark("arm_R", rig.chest.armR) : null;   // 腕の目印が無いキャラは、腕を揺らさない
        EditorUtility.SetDirty(sb);
        Selection.activeGameObject = body.gameObject;
        Debug.Log("LD: 胸の弾力を付けました(目印は推定)。Scene で chest_L / chest_R を胸の中心に、arm_L / arm_R を腕のまん中に動かし、Play して B キーで確認してください。");
    }

    [MenuItem("LD/8 揺れもの スカート・ネクタイ・髪の毛先 (Sway)", false, 8)]
    public static void SetupSway()
    {
        var avatar = Avatar(); if (avatar == null) return; var rig = LoadRig(); if (rig == null) return;
        int n = 0;
        LDSwayBend Add(Transform t, Vector3? anchorWorld)
        {
            var sw = t.GetComponent<LDSwayBend>() ?? Undo.AddComponent<LDSwayBend>(t.gameObject);
            Undo.RecordObject(sw, "LD Sway");
            if (anchorWorld.HasValue)
            {
                var a = t.Find("Anchor");
                if (a == null) { var g = new GameObject("Anchor"); Undo.RegisterCreatedObjectUndo(g, "LD Sway"); g.transform.SetParent(t, false); a = g.transform; }
                a.position = anchorWorld.Value; sw.anchor = a;
            }
            sw.length = 0f; sw.strength = 1f; sw.speed = 1f; sw.phase = n * 0.7f; n++;
            EditorUtility.SetDirty(sw); return sw;
        }
        // スカート・ネクタイ
        LDSwayBend skirt = null; Vector3 skirtAnchor = Vector3.zero;
        if (rig.sway != null)
            foreach (var s in rig.sway)
            {
                var t = OpenekoSetupEars.FindDeep(avatar.transform, s.name);
                if (t == null || t.GetComponent<SpriteRenderer>() == null) { Debug.LogWarning("LD: 見つかりません(飛ばします): " + s.name); continue; }
                bool sk = s.kind == "skirt"; var pos = Px(avatar.transform, rig, s.anchor[0], s.anchor[1]);
                var sw = Add(t, pos);
                // スカートの標準(=1)は、前の「大きさ0.5・速さ0.5・やわらかさ0.3」を、そのまま中の値にしたもの
                sw.idleDeg = sk ? 1.3f : 2.0f; sw.idleSeconds = sk ? 5.6f : 3.2f; sw.maxDeg = sk ? 7f : 14f; sw.curve = sk ? 1.6f : 1.2f;
                sw.flare = sk ? 0.28f : 0f; sw.gravityFollow = sk ? 0.6f : 0.9f; sw.stiffness = sk ? 6f : 40f; sw.damping = sk ? 2f : 6f;
                sw.inertia = sk ? 35f : 40f; sw.softness = 1f; sw.segments = 4; sw.twist = 0.3f;
                if (sk) { skirt = sw; skirtAnchor = pos; }
            }
        // スカートの内側の影: スカートと同じ揺れをまねする(はみ出して黒く見えないように)
        var inside = OpenekoSetupEars.FindDeep(avatar.transform, "skirt_inside");
        if (skirt != null && inside != null && inside.GetComponent<SpriteRenderer>() != null)
        { var sw = Add(inside, skirtAnchor); sw.copyFrom = skirt; sw.segments = skirt.segments; sw.curve = skirt.curve; sw.flare = skirt.flare; }
        // 髪の毛先: 根元(支点)は動かさず、先へ行くほどしなる(地面に生えた花のように、根元はほぼ動かない)。
        // しならせる髪は、「4 体と髪の動き」の、髪ごとの回転を止める(回すと根元ごと左右に動き、前髪と横髪の間が離れて見える)
        int hairN = 0; var bent = new HashSet<string>();
        if (rig.hair != null)
            foreach (var h in rig.hair)
            {
                if (h.name == "hair_front_base") continue;            // 額をおおう土台は曲げない
                var t = OpenekoSetupEars.FindDeep(avatar.transform, h.name);
                if (t == null || t.GetComponent<SpriteRenderer>() == null) continue;
                bool back = h.name == "hair_back"; bool hasPivot = h.pivot != null && h.pivot.Length == 2;
                var sw = Add(t, hasPivot ? (Vector3?)Px(avatar.transform, rig, h.pivot[0], h.pivot[1]) : null);
                sw.idleDeg = back ? 0.8f : 1.6f; sw.idleSeconds = 3.6f; sw.maxDeg = back ? 6f : 12f; sw.curve = back ? 2.4f : 2.2f;
                sw.flare = 0f; sw.gravityFollow = 0.45f; sw.stiffness = 30f; sw.damping = 5f; sw.inertia = back ? 30f : 50f;
                sw.softness = 2.3f; sw.segments = 4; sw.twist = 0f; hairN++; bent.Add(h.name);
            }
        var mo = avatar.GetComponent<OpenekoMotion>();
        int stopped = 0;
        if (mo != null && mo.hair != null)
        {
            Undo.RecordObject(mo, "LD Sway");
            foreach (var it in mo.hair)
            {
                if (it == null || it.pivot == null) continue;
                string nm = it.pivot.name.EndsWith("_Pivot") ? it.pivot.name.Substring(0, it.pivot.name.Length - 6) : it.pivot.name;
                if (bent.Contains(nm) || nm == "hair_front_base")
                {
                    it.ambientDeg = 0f; it.gravityFollow = 0f; it.inertiaGain = 0f; stopped++;
                    it.pivot.localRotation = Quaternion.identity;
                }
            }
            EditorUtility.SetDirty(mo);
        }
        Selection.activeGameObject = avatar;
        Debug.Log("LD: 揺れものを付けました(スカート・ネクタイ・髪の毛先など " + n + " 個、うち髪 " + hairN + "。髪の回転を止めたもの " + stopped + ")。強さは各パーツの LDSwayBend の「揺れの大きさ」「やわらかさ」で調整できます。先に「4 体と髪の動き」を押してから押してください。");
    }

    [MenuItem("LD/9 つまんで揺らす テスト (Poke)", false, 9)]
    public static void SetupPoke()
    {
        var avatar = Avatar(); if (avatar == null) return;
        var pk = avatar.GetComponent<LDPoke>() ?? Undo.AddComponent<LDPoke>(avatar);
        EditorUtility.SetDirty(pk); Selection.activeGameObject = avatar;
        Debug.Log("LD: つまんで揺らすテストを付けました。Play 中に、髪・スカート・ネクタイ・胸をマウスの左ボタンでつまんでドラッグしてください。強さは Avatar_LD の LDPoke で調整。オフにするには「つまむ」のチェックを外す。");
    }

    [MenuItem("LD/10 カメラ ズーム (Zoom)", false, 10)]
    public static void SetupZoom()
    {
        var avatar = Avatar(); if (avatar == null) return;
        var cam = Camera.main; if (cam == null) { EditorUtility.DisplayDialog("LD", "シーンにカメラ(Main Camera)がありません。", "OK"); return; }
        var z = cam.GetComponent<LDCameraZoom>() ?? Undo.AddComponent<LDCameraZoom>(cam.gameObject);
        Undo.RecordObject(z, "LD Zoom"); z.avatar = avatar.transform; EditorUtility.SetDirty(z);
        Selection.activeGameObject = cam.gameObject;
        Debug.Log("LD: カメラのズームを付けました。Play 中: ホイール=ズーム(マウスの所へ) / 右ドラッグ=移動 / F7=全身 F8=上半身 F9=顔。");
    }
}
