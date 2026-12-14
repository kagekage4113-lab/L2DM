// LD のメニュー 0・4〜7(オペねこ ML2D の動きの仕組みを流用)。
//  0 シーンを作る: Project で Assets/LD/<名前> フォルダを選んで押す → そのフォルダに scene.unity を作って開く
//  4 体と髪の動き: OpenekoMotion を付け、Layout/ld_rig.json に書いてある支点で髪を揺らす
//  5 頷き・横向きを再設定 / 6 耳(ケモミミ): オペねこのメニューを呼ぶ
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

    const string AllMenu = "LD/1〜11 一括セットアップ";

    [MenuItem(AllMenu, true)]
    static bool CanSetupAll() { return !EditorApplication.isPlayingOrWillChangePlaymode; }

    [MenuItem(AllMenu, false, 0)]
    public static void SetupAll()
    {
        var scene = EditorSceneManager.GetActiveScene();
        if (!scene.path.StartsWith("Assets/LD/"))
        {
            EditorUtility.DisplayDialog("LD", "対象のキャラの scene.unity を開いてください。新規作成は「LD > 0 シーンを作る」です。", "OK");
            return;
        }
        // 各メニューは名前で Avatar_LD を探す。別シーンの同名オブジェクトを操作しない。
        if (EditorSceneManager.sceneCount != 1)
        {
            EditorUtility.DisplayDialog("LD", "一括設定するキャラのシーンだけを開いてください。", "OK");
            return;
        }
        var rig = LoadRig();
        if (rig == null) return;
        if (rig.canvas == null || rig.canvas.Length < 2 || rig.hair == null ||
            !AssetDatabase.LoadAssetAtPath<TextAsset>(OpenekoRoot.Dir + "/Layout/ld_face.json") ||
            !Shader.Find("LD/FaceLayer"))
        {
            Debug.LogError("LD: Layout の顔・動きのデータまたは FaceLayer が不足しています。");
            return;
        }
        var old = GameObject.Find("Avatar_LD");
        bool reuse = false;
        if (old != null)
        {
            int choice = EditorUtility.DisplayDialogComplex("LD 一括セットアップ",
                "「配置を維持」は現在のアバターに 2〜11 を再設定します。髪・布の調整値を維持します。\n" +
                "「組み直す」は 1 から実行します。同名の髪・布の調整値を引き継ぎ、手で調整した位置や後付けの設定は初期化します。",
                "配置を維持", "キャンセル", "組み直す");
            if (choice == 1) return;
            reuse = choice == 0;
        }
        RunSetup(rig, reuse);
    }

    static void RunSetup(Rig rig, bool reuse)
    {
        Undo.IncrementCurrentGroup();
        int group = Undo.GetCurrentGroup();
        Undo.SetCurrentGroupName("LD 一括セットアップ");
        var skipped = new List<string>();
        string step = "1 組み立て";
        bool failed = false;
        void OnLog(string text, string trace, LogType type)
        {
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert) failed = true;
        }
        void Apply(string label, System.Action setup, bool available = true)
        {
            if (!available) { skipped.Add(label); return; }
            step = label;
            setup();
            if (failed) throw new System.InvalidOperationException("Console のエラーを確認してください。");
        }
        Application.logMessageReceived += OnLog;
        try
        {
            var previous = reuse ? null : GameObject.Find("Avatar_LD");
            var saved = new Dictionary<string, string>();
            if (previous)
            {
                foreach (var hair in previous.GetComponentsInChildren<OpenekoHair>(true))
                    saved["hair/" + hair.name] = EditorJsonUtility.ToJson(hair);
                foreach (var cloth in previous.GetComponentsInChildren<OpenekoCloth>(true))
                    saved["cloth/" + cloth.name] = EditorJsonUtility.ToJson(cloth);
                foreach (var iw in previous.GetComponentsInChildren<LDInnerWear>(true))
                    saved["innerwear/" + iw.garmentId] = EditorJsonUtility.ToJson(iw);   // 組み直しても衣装の色を残す(同じ衣装の時だけ)
            }
            if (!reuse) Apply(step, OpenekoBuildAvatar.BuildLDConfirmed);
            var avatar = GameObject.Find("Avatar_LD");
            if (!avatar) throw new System.InvalidOperationException("Avatar_LD がありません。");
            Apply("2 目・眉", LDFaceSetup.Setup);
            Apply("3 口パク", OpenekoSetupLipSync.Setup, HasPart(avatar, "mouth"));
            Apply("4 体と髪・5 うなずき", SetupMotion); // SetupMotion は ConfigureHead も実行する
            Apply("6 ケモミミ", SetupEars, HasEars(avatar, rig));
            Apply("7 胸", SetupChest, HasChest(rig) && HasPart(avatar, "body"));
            Apply("8 揺れもの", SetupSway);
            if (saved.Count > 0)
            {
                foreach (var hair in avatar.GetComponentsInChildren<OpenekoHair>(true))
                    if (saved.TryGetValue("hair/" + hair.name, out var json))
                        EditorJsonUtility.FromJsonOverwrite(json, hair);
                foreach (var cloth in avatar.GetComponentsInChildren<OpenekoCloth>(true))
                    if (saved.TryGetValue("cloth/" + cloth.name, out var json))
                        EditorJsonUtility.FromJsonOverwrite(json, cloth);
            }
            if (saved.Count > 0) LDAutoRigSetup.Bind(avatar, LDAutoRigSetup.Load());
            Apply("9 つまむ", SetupPoke);
            Apply("10 ズーム", SetupZoom, Camera.main != null);
            Apply("11 影", SetupShadow, rig.shadows != null && rig.shadows.Length > 0);
            Apply("12 衣装の色", LDInnerWearSetup.Setup, LDInnerWearSetup.Needed(avatar));
            foreach (var iw in avatar.GetComponentsInChildren<LDInnerWear>(true))
                if (saved.TryGetValue("innerwear/" + iw.garmentId, out var json))
                {
                    var keep = new LDInnerWear.Measured(iw);   // 数値は今の ld.py の値を使い、色だけ前のものにする
                    EditorJsonUtility.FromJsonOverwrite(json, iw); keep.Restore(iw); iw.Apply();
                }
            Selection.activeGameObject = avatar;
            EditorSceneManager.MarkSceneDirty(avatar.scene);
            Undo.CollapseUndoOperations(group);
            Debug.Log("LD: 一括セットアップ完了 " + OpenekoRoot.Dir +
                (skipped.Count == 0 ? "" : "（対象なしで省略 " + string.Join("、", skipped) + "）"));
        }
        catch (System.Exception ex)
        {
            Undo.RevertAllDownToGroup(group);
            Debug.LogError("LD: " + step + " で一括セットアップを中止しました。\n" + ex);
        }
        finally { Application.logMessageReceived -= OnLog; }
    }

    static bool HasPart(GameObject avatar, string name)
    {
        var part = OpenekoSetupEars.FindDeep(avatar.transform, name);
        var sr = part != null ? part.GetComponent<SpriteRenderer>() : null;
        return sr != null && sr.sprite != null;
    }

    static bool HasEars(GameObject avatar, Rig rig)
    {
        return rig.ears != null && rig.ears.Length > 0 && (HasPart(avatar, "ear_L") || HasPart(avatar, "ear_R"));
    }

    static bool HasChest(Rig rig)
    {
        return rig.chest != null && rig.chest.L != null && rig.chest.L.Length >= 2
            && rig.chest.R != null && rig.chest.R.Length >= 2;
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
        ConfigureHead(m);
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
    public static void SetupNod()
    {
        var avatar = Avatar();
        if (avatar == null) return;
        var m = avatar.GetComponent<OpenekoMotion>();
        if (m == null || m.headPivot == null) { Debug.LogWarning("LD: 先に「4 体と髪の動き」を実行してください。"); return; }
        ConfigureHead(m);
    }

    // LDでは目が白目・虹彩・まぶた等に分かれる。髪の固定部分と可動部分は同じだけ移動する。
    static void ConfigureHead(OpenekoMotion m)
    {
        var face = OpenekoSetupEars.FindDeep(m.headPivot, "face_base");
        var sr = face != null ? face.GetComponent<SpriteRenderer>() : null;
        if (sr == null || sr.sprite == null) { Debug.LogWarning("LD: face_base が無いため頷きは未設定です。"); return; }
        Undo.RecordObject(m, "LD Nod");
        var size = sr.sprite.bounds.size;
        var chin = face.GetComponent<OpenekoChin>() ?? Undo.AddComponent<OpenekoChin>(face.gameObject);
        Undo.RecordObject(chin, "LD Chin");
        chin.sprite = sr;
        if (chin.weightGrid < 2 || chin.weights == null || chin.weights.Length != (chin.weightGrid+1)*(chin.weightGrid+1))
        {
            // スプライト下端が顎。額は固定、頬から下を滑らかに変形する。鼻は土台に描かれている。
            const int grid = 32;
            chin.weightGrid = grid;
            chin.weights = new float[(grid+1)*(grid+1)];
            for (int y = 0; y <= grid; y++)
            for (int x = 0; x <= grid; x++)
            {
                float v = y / (float)grid, u = Mathf.Abs(2f*x/grid - 1f);
                float jaw = 1f - Mathf.SmoothStep(0f, 1f, v / .54f);
                float nose = (1f - Mathf.SmoothStep(0f, 1f, u / .55f))
                           * (1f - Mathf.SmoothStep(0f, 1f, Mathf.Abs(v-.24f) / .24f));
                // 頭頂部の肌が髪からはみ出さないよう、額より上は髪と同じ距離だけ下げる。
                float scalp = (.4f / .64f) * Mathf.SmoothStep(0f, 1f, (v - .55f) / .25f);
                chin.weights[y*(grid+1)+x] = Mathf.Max(scalp, Mathf.Lerp(jaw, 1f, nose));
            }
        }
        if (m.chin == null && (m.nodParts == null || m.nodParts.Length == 0))
        {
            float depth = Mathf.Min(size.y * .042f, size.x * .065f);
            m.nodFaceDrop = depth;
            m.nodChinDrop = depth * .64f;
            m.nodHeadDrop = depth * .14f;
        }
        m.chin = chin;
        m.smoothNod = true;
        EditorUtility.SetDirty(chin);

        var turn = m.GetComponent<OpenekoHeadTurn>() ?? Undo.AddComponent<OpenekoHeadTurn>(m.gameObject);
        Undo.RecordObject(turn, "LD Head Turn");
        turn.顔の土台 = face;
        var nods = new List<OpenekoMotion.NodPart>();
        var turns = new List<OpenekoHeadTurn.Part>();
        var seen = new HashSet<Transform>();
        float shift = size.x * .029f;
        foreach (var t in m.headPivot.GetComponentsInChildren<Transform>(true))
        {
            if (t.GetComponent<SpriteRenderer>() == null) continue;
            string n = t.name;
            bool eye = n.StartsWith("eye_") || n.StartsWith("brow_");
            bool feature = eye || n == "mouth" || n.StartsWith("cheek_") || n == "nose";
            bool hair = n.StartsWith("hair_") || n.StartsWith("ear_") || n.StartsWith("acc")
                     || n.StartsWith("hat") || n == "headset" || n.StartsWith("ribbon");
            if (!feature && !hair && n != "shadow_chin" && t != face) continue;
            // 動く支点単位で登録。口の拡大率と髪の揺れに移動量を左右させない。
            var part = t.parent != null && (t.parent.name == n + "_Pivot" || t.parent.name == "mouth_size") ? t.parent : t;
            if (!seen.Add(part)) continue;
            if (t != face)
            {
                float follow = hair ? .4f : n == "shadow_chin" ? .64f : n.StartsWith("brow_") ? 1.1f : 1f;
                var prev = m.nodParts == null ? null : System.Array.Find(m.nodParts, p => p != null && p.part == part);
                nods.Add(prev ?? new OpenekoMotion.NodPart { part = part, follow = follow });
            }
            if (n == "shadow_chin") continue; // 影は face_base の子なので横移動を重ねない
            float dx = feature ? shift : t == face ? shift * .82f :
                       n.StartsWith("hair_back") ? -shift * .36f : shift * .48f;
            var old = turn.部品 == null ? null : System.Array.Find(turn.部品, p => p != null && p.part == part);
            turns.Add(old ?? new OpenekoHeadTurn.Part { part = part, 横ずれ = dx, 円柱 = eye });
        }
        m.nodParts = nods.ToArray();
        turn.部品 = turns.ToArray();
        EditorUtility.SetDirty(m);
        EditorUtility.SetDirty(turn);
        EditorSceneManager.MarkSceneDirty(m.gameObject.scene);
        Debug.Log("LD: 頷き " + nods.Count + " 件（N・M）、横向き " + turns.Count + " 件（, . /）。");
    }

    [MenuItem("LD/6 耳 ケモミミのとき (Ears)", false, 6)]
    public static void SetupEars()
    {
        var rig = LoadRig();
        var avatar = GameObject.Find("Avatar_LD");
        if (rig == null || !avatar || !HasEars(avatar, rig)) return;
        OpenekoSetupEars.Setup();
        // 耳の支点が新しくできたときは、頷き・横向きの登録先を耳の絵から支点へ移す。
        var motion = avatar.GetComponent<OpenekoMotion>();
        if (motion && motion.headPivot) ConfigureHead(motion);
    }

    [MenuItem("LD/7 胸の弾力 オプション (Chest)", false, 7)]
    public static void SetupChest()
    {
        var avatar = Avatar(); if (avatar == null) return; var rig = LoadRig(); if (rig == null) return;
        if (!HasChest(rig)) { EditorUtility.DisplayDialog("LD", "胸の目印の推定がありません。", "OK"); return; }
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

    // 影・裏地を本体(髪・布・網目の布)の揺れについて行かせる。古い揺れは止める(LD > 13 と同じ。LDFollowLink)
    static void LinkSway(Transform part, Transform source)
    {
        LDFollowLink.Link(part, source, "LD 揺れの追従");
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
        // 網目の布(LD > 13)が止めた古い揺れは、LD > 13b で戻すので消さない(強さはその値を使う)
        var mesh = part.GetComponent<LDMeshCloth>();
        bool keep = old && mesh && mesh.setupDisabled.Contains(old);
        if (old) strength = old.enabled || keep ? Mathf.Clamp(old.strength, 0f, 3f) : 0f;
        if (!keep) RemoveOldBend(part);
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

        var autoRig = LDAutoRigSetup.Load();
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
                var fit = LDAutoRigSetup.Match(autoRig, sr, false);
                if (fit != null && fit.kind == "front" && fit.frequency > 0f)
                {
                    hair.settings.stiffness = Mathf.Clamp01(Mathf.Log(fit.frequency / .6f, 12f));
                    hair.settings.damping = Mathf.InverseLerp(.04f, .9f, fit.damping);
                    hair.settings.motionGain *= Mathf.Clamp(fit.gain, .4f, 1.5f);
                }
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
                var fit = LDAutoRigSetup.Match(autoRig, sr, true);
                if (fit != null && preset < 0)
                    preset = fit.kind == "hanging" ? 2 : fit.kind == "shoulder_cloth" ? 5 : 1;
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
                if (fit != null)
                {
                    cloth.settings.autoDetectRoot = false;
                    cloth.settings.pinnedRange = 0f;  // 固定線は絵から測った値。手動で追加固定できる。
                }
                // 網目の布(LD > 13)が動いている部品では、二重に動かないよう止めておく(LD > 13b で動く)
                var mesh = sr.GetComponent<LDMeshCloth>();
                if (mesh && mesh.enabled)
                {
                    cloth.enabled = false;
                    LDFollowLink.Remember(mesh, cloth, false, "LD 揺れもの");
                }
                EditorUtility.SetDirty(cloth);
            }
            if (s.kind == "skirt")
            {
                LinkSway(OpenekoSetupEars.FindDeep(avatar.transform, "skirt_inside"), sr.transform);
                LinkSway(OpenekoSetupEars.FindDeep(avatar.transform, "skirt_back"), sr.transform);   // 後ろの布(LD > 13 で網目の布になるまでは、スカートについて行く)
            }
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
        LDAutoRigSetup.Bind(avatar, autoRig);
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
            // 影を落とす物の子にして揺れについて行かせ、受ける物の形の中だけに出す(LD > 13 の前でも後でも同じ形になる)
            LDFollowLink.AttachShadow(t, caster, recv.GetComponent<SpriteRenderer>(), "LD Shadow");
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
