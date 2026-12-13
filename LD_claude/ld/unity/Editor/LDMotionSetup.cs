// LD のメニュー 0・4〜7(オペねこ ML2D の動きの仕組みを流用)。
//  0 シーンを作る: Project で Assets/LD/<名前> フォルダを選んで押す → そのフォルダに scene.unity を作って開く
//  4 体と髪の動き: OpenekoMotion を付け、Layout/ld_rig.json に書いてある支点で髪を揺らす
//  5 うなずき / 6 耳(ケモミミ): オペねこのメニューを呼ぶ
//  7 胸の弾力: OpenekoSoftBody。目印の位置は ld_rig.json(C2 の胸の目印があればそれ、無ければ推定)
//  8 揺れもの: 髪と布のメッシュを設定し、影を追従させる
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Openeko;

public static class LDMotionSetup
{
    [System.Serializable] class HairSpec { public string name; public float[] pivot; public float amb, grav, inertia, phase, swayScale; }
    [System.Serializable] class Chest { public float[] L, R, armL, armR; }
    [System.Serializable] class SwaySpec { public string name; public float[] anchor; public float length; public string kind; public float amp; }
    [System.Serializable] class ShadowSpec { public string name; public string caster; public string receiver; public string kind; }
    [System.Serializable] class ElbowSpec { public string name; public float[] pivot; public float side; }
    [System.Serializable] class Rig { public ElbowSpec[] elbows; public HairSpec[] hair; public string[] ears; public Chest chest; public float[] canvas; public SwaySpec[] sway; public ShadowSpec[] shadows; }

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
            if (t.GetComponent<OpenekoHair>()) continue;
            items.Add(new OpenekoMotion.HairItem { pivot = piv, ambientDeg = h.amb, gravityFollow = h.grav, inertiaGain = h.inertia, smoothTime = 0.13f, phase = h.phase });
        }
        var m = avatar.GetComponent<OpenekoMotion>() ?? Undo.AddComponent<OpenekoMotion>(avatar);
        Undo.RecordObject(m, "LD Motion");
        m.bodyPivot = body; m.headPivot = head; m.hair = items.ToArray();
        SetupElbows(avatar, rig);
        EditorUtility.SetDirty(m);
        Selection.activeGameObject = avatar;
        Debug.Log("LD: 体と髪の動きを付けました(髪 " + items.Count + " 本)。手順8の後は LD → 揺れの調整パネル（髪・布）から調整できます。");
    }

    static void SetupElbows(GameObject avatar, Rig rig)
    {
        if (rig.elbows == null || rig.elbows.Length == 0) return;
        foreach (var e in rig.elbows)
        {
            if (e.pivot == null || e.pivot.Length != 2) continue;
            var arm = OpenekoSetupEars.FindDeep(avatar.transform, e.name);
            if (arm == null || arm.GetComponent<SpriteRenderer>() == null) continue;
            var pivot = arm.parent != null && arm.parent.name == e.name + "_Elbow" ? arm.parent : null;
            if (pivot == null)
            {
                var g = new GameObject(e.name + "_Elbow");
                Undo.RegisterCreatedObjectUndo(g, "LD Elbow");
                g.transform.SetParent(arm.parent, false);
                g.transform.position = Px(avatar.transform, rig, e.pivot[0], e.pivot[1]);
                Undo.SetTransformParent(arm, g.transform, "LD Elbow");
                pivot = g.transform;
            }
            var motion = pivot.GetComponent<LDForearm>() ?? Undo.AddComponent<LDForearm>(pivot.gameObject);
            Undo.RecordObject(motion, "LD Elbow");
            motion.side = e.side;
            EditorUtility.SetDirty(motion);
        }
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

    [MenuItem("LD/揺れの調整パネル（髪・布）", false, 30)]
    public static void ShowSwayPanel()
    {
        Openeko.SwayEditor.OpenekoSwayWindow.Open();
    }

    // 旧シーンの部品を切り替える。絵を非表示にする旧メッシュとの併用を避ける。
    static void RemoveOldBend(Transform part)
    {
        var old = part.GetComponent<LDSwayBend>();
        if (old) Undo.DestroyObjectImmediate(old);
    }

    static void LinkSway(Transform part, Transform source)
    {
        if (!part || !source || !part.GetComponent<SpriteRenderer>()) return;
        if (!source.GetComponent<OpenekoHair>() && !source.GetComponent<OpenekoCloth>()) return;
        RemoveOldBend(part);
        var follow = part.GetComponent<LDSwayFollow>() ?? Undo.AddComponent<LDSwayFollow>(part.gameObject);
        Undo.RecordObject(follow, "LD 揺れの追従");
        follow.source = source.GetComponent<SpriteRenderer>();
        EditorUtility.SetDirty(follow);
    }

    static SpriteRenderer SwayPart(GameObject avatar, string partName, out float strength)
    {
        strength = 1f;
        if (string.IsNullOrEmpty(partName) || partName.EndsWith("_root") ||
            partName.EndsWith("_base") || partName.StartsWith("shadow_")) return null;
        var part = OpenekoSetupEars.FindDeep(avatar.transform, partName);
        var sr = part ? part.GetComponent<SpriteRenderer>() : null;
        if (!sr || !sr.sprite) return null;
        if (!sr.sprite.texture.isReadable)
        {
            string path = AssetDatabase.GetAssetPath(sr.sprite);
            var importer = AssetImporter.GetAtPath(path) as TextureImporter;
            if (importer && path.StartsWith("Assets/LD/"))
            {
                importer.isReadable = true;
                importer.SaveAndReimport();
            }
        }
        var old = part.GetComponent<LDSwayBend>();
        if (old) strength = old.enabled ? Mathf.Clamp(old.strength, 0f, 3f) : 0f;
        RemoveOldBend(part);
        return sr;
    }

    [MenuItem("LD/8 揺れもの スカート・ネクタイ・髪の毛先 (Sway)", false, 8)]
    public static void SetupSway()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode)
        {
            Debug.LogWarning("LD: Playを止めてから揺れを設定してください。");
            return;
        }
        var avatar = Avatar();
        if (!avatar) return;
        var rig = LoadRig();
        if (rig == null) return;

        var pivots = new HashSet<Transform>();
        int hairCount = 0, clothCount = 0;
        foreach (var h in rig.hair ?? System.Array.Empty<HairSpec>())
        {
            var sr = SwayPart(avatar, h.name, out float strength);
            if (!sr) continue;
            var part = sr.transform;
            pivots.Add(part);
            if (part.parent && part.parent.name == h.name + "_Pivot") pivots.Add(part.parent);
            if (part.GetComponent<OpenekoCloth>()) continue;
            if (!part.GetComponent<OpenekoHair>())
            {
                var hair = Undo.AddComponent<OpenekoHair>(part.gameObject);
                int preset = Mathf.Max(0, Openeko.SwayEditor.OpenekoSwaySetup.GuessHair(h.name));
                hair.settings.ApplyPreset(preset);
                hair.presetLabel = OpenekoHairSettings.PresetNames[preset];
                hair.settings.strength = strength;
                hair.settings.seed = 1 + hairCount;
                float scale = h.swayScale > 0f ? h.swayScale : 1f;
                hair.settings.motionGain = Mathf.Min(5f, hair.settings.motionGain * scale);
                hair.settings.breeze *= scale;
                hair.settings.droop *= scale;
                hair.settings.maxSwing *= scale;
                EditorUtility.SetDirty(hair);
            }
            hairCount++;
        }

        var motion = avatar.GetComponent<OpenekoMotion>();
        if (motion && motion.hair != null)
        {
            Undo.RecordObject(motion, "LD 髪の回転を整理");
            motion.hair = System.Array.FindAll(motion.hair, item =>
                item != null && item.pivot && !pivots.Contains(item.pivot));
            EditorUtility.SetDirty(motion);
        }

        foreach (var s in rig.sway ?? System.Array.Empty<SwaySpec>())
        {
            var sr = SwayPart(avatar, s.name, out float strength);
            if (!sr || sr.GetComponent<OpenekoHair>()) continue;
            if (!sr.GetComponent<OpenekoCloth>())
            {
                var cloth = Undo.AddComponent<OpenekoCloth>(sr.gameObject);
                int preset = Openeko.SwayEditor.OpenekoSwaySetup.GuessCloth(s.kind ?? "");
                if (preset < 0) preset = Openeko.SwayEditor.OpenekoSwaySetup.GuessCloth(s.name);
                if (preset < 0) preset = 1;
                cloth.settings.ApplyPreset(preset);
                cloth.settings.strength = strength;
                cloth.presetLabel = OpenekoClothSettings.PresetNames[preset];
                // 一枚絵から抜いたケープの下には、元の服が描かれていない箇所がある。
                if (s.kind == "cape")
                {
                    cloth.settings.pinnedRange = .42f;
                    cloth.settings.maxSwing = .05f;
                    cloth.settings.breeze = .01f;
                    cloth.settings.droop = .22f;
                }
                EditorUtility.SetDirty(cloth);
            }
            if (s.kind == "skirt")
                LinkSway(OpenekoSetupEars.FindDeep(avatar.transform, "skirt_inside"), sr.transform);
            clothCount++;
        }
        // 手順8だけを再実行した場合も設定済みの影を切り替える。
        foreach (var shadow in rig.shadows ?? System.Array.Empty<ShadowSpec>())
        {
            var t = OpenekoSetupEars.FindDeep(avatar.transform, shadow.name);
            if (t && t.GetComponent<LDShadow>())
                LinkSway(t, OpenekoSetupEars.FindDeep(avatar.transform, shadow.caster));
        }
        Selection.activeGameObject = avatar;
        Debug.Log($"LD: 髪 {hairCount} 個、布 {clothCount} 個を設定しました。LD → 揺れの調整パネル（髪・布）で調整できます。");
    }


    [MenuItem("LD/11 影 スカート・前髪・あごの落ち影 (Shadow)", false, 11)]
    public static void SetupShadow()
    {
        var avatar = Avatar(); if (avatar == null) return; var rig = LoadRig(); if (rig == null) return;
        if (rig.shadows == null || rig.shadows.Length == 0) { EditorUtility.DisplayDialog("LD", "このキャラには影の層がありません(ld_rig.json の shadows)。", "OK"); return; }
        int n = 0;
        foreach (var s in rig.shadows)
        {
            var t = OpenekoSetupEars.FindDeep(avatar.transform, s.name);
            var caster = OpenekoSetupEars.FindDeep(avatar.transform, s.caster);
            var recv = OpenekoSetupEars.FindDeep(avatar.transform, s.receiver);
            if (t == null || caster == null || recv == null) { Debug.LogWarning("LD: 影の層・落とす物・受ける物が見つかりません(飛ばします): " + s.name); continue; }
            // 影を落とす物の子にする(一緒に動く)。見た目の位置は変えない
            if (t.parent != caster) Undo.SetTransformParent(t, caster, "LD Shadow");
            LinkSway(t, caster);
            var sh = t.GetComponent<LDShadow>() ?? Undo.AddComponent<LDShadow>(t.gameObject);
            Undo.RecordObject(sh, "LD Shadow");
            sh.receiver = recv.GetComponent<SpriteRenderer>();
            EditorUtility.SetDirty(sh);
            if (!t.gameObject.activeSelf) { Undo.RecordObject(t.gameObject, "LD Shadow"); t.gameObject.SetActive(true); }   // 組み立ての時は隠してある
            n++;
        }
        Selection.activeGameObject = avatar;
        Debug.Log("LD: 落ち影を付けました(" + n + " 個)。濃さは各影(shadow_…)の LDShadow の「影の濃さ」で調整できます。先に「8 揺れもの」を押してから押してください。");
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
