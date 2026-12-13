// OpenekoCloth(布)と OpenekoHair(髪)の Inspector。
// 上から「プリセット → 基本(まずここだけ) → 根元と柔らかさ → 性質 → 網(くわしい設定) → Play中のテスト」の順に並ぶ。
// すべての項目に、日本語のラベルと、スライダーの両はしに「どちらへ動かすとどうなるか」が出る。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace Openeko.SwayEditor
{
    static class SwayInspectorCommon
    {
        /// <summary>設定の実体(プロフィールがあればプロフィール側)を編集する SerializedObject を返す。</summary>
        public static SerializedObject SettingsOwner(SerializedObject self, Object profile, ref SerializedObject cache)
        {
            if (profile == null) return self;
            if (cache == null || cache.targetObject != profile) cache = new SerializedObject(profile);
            return cache;
        }

        public static void Basic(SerializedProperty root, Color accent, bool hair)
        {
            if (!SwayGUI.Section(hair ? "hair.basic" : "cloth.basic", "基本  (まずはここだけ触れば十分)", null, accent, true)) return;
            SwayGUI.Slider(root.FindPropertyRelative("strength"), "揺れの倍率", "体の動き・風・つまみを合わせた振れ幅。1が標準。揺れの上限まで動きます。", 0f, 3f, "停止", "3倍");
            SwayGUI.Slider(root.FindPropertyRelative("stiffness"), "硬さ",
                "先の部分が元の形へ戻る速さ。小さいほど、ゆっくり大きく揺れる。", 0f, 1f, "やわらかい", "硬い");
            SwayGUI.Slider(root.FindPropertyRelative("motionGain"), "体の動きの伝わり方",
                "体や頭の動き(呼吸・ゆれ・首かしげ・頷き)が、どれだけ伝わるか。1で物理どおり。立ち絵は動きが小さいので2前後がちょうどよい。", 0f, 5f, "伝えない", "大げさ");
            SwayGUI.Slider(root.FindPropertyRelative("damping"), "揺れの収まりやすさ",
                "一度揺れたあと、どれくらいで止まるか。", 0f, 1f, "いつまでも揺れる", "すぐ止まる");
            SwayGUI.Slider(root.FindPropertyRelative("droop"), "傾いたとき下へ垂れる",
                "首をかしげたり体が傾いたとき、先ほど真下へ垂れようとする強さ。重い布・長い髪ほど大きく。", 0f, 1f, "一緒に傾く", "真下へ垂れる");
            SwayGUI.Slider(root.FindPropertyRelative("breeze"), "そよ風",
                "何もしていないときも、ゆらゆら揺れる量(長さに対する割合)。", 0f, 0.2f, "なし", "強い");
        }

        public static void Distribution(SerializedProperty root, Color accent, bool hair, SpriteRenderer sr)
        {
            if (!SwayGUI.Section(hair ? "hair.dist" : "cloth.dist", "根元と柔らかさの分布",
                "根元(腰・結び目・髪の付け根)は硬く、先へ行くほど柔らかくする。シーンビューで部品を選ぶと、同じ色で網が表示される。", accent, true)) return;
            SwayGUI.Field(root.FindPropertyRelative("rootSide"), "根元の側", "部品が絵のどちら側で付いているか。");
            SwayGUI.Slider(root.FindPropertyRelative("pinnedRange"), hair ? "曲がり始める位置" : "動かない範囲",
                hair ? "根元からここまでは曲がらない(頭に貼り付いている所)。" : "根元からここまでは、まったく動かない(腰・結び目・縫い目など)。", 0f, 0.9f, "根元から", "半分より先");
            SwayGUI.Slider(root.FindPropertyRelative("pinnedFade"), "動き出しのなめらかさ",
                    "動かない所から動く所へ切り替わる幅。小さいと境目で折れて見える。", 0.01f, 0.5f, "くっきり", "なめらか");
            SwayGUI.SoftnessCurve(root.FindPropertyRelative("softnessCurve"), root.FindPropertyRelative("pinnedRange"), "柔らかさのカーブ");
            SwayGUI.Slider(root.FindPropertyRelative("rootHardness"), "根元の硬さ (先の何倍)",
                "根元が先より何倍きびきび戻るか。大きいほど、根元はしっかり・先だけ揺れる。", 1f, 8f, "全体が同じ", "根元しっかり");
            var auto = root.FindPropertyRelative("autoDetectRoot");
            SwayGUI.Field(auto, "根元の線を絵から自動で見つける", "絵の透明度を見て、腰のカーブや髪の付け根の形に合わせて根元の線を引く。オフのときは絵のふちを直線で使う。");
            if (auto != null && auto.boolValue) ReadableHelp(sr);
        }

        public static void ReadableHelp(SpriteRenderer sr)
        {
            if (sr == null || sr.sprite == null || sr.sprite.texture == null) return;
            Texture2D tex = sr.sprite.texture;
            if (tex.isReadable) return;
            EditorGUILayout.HelpBox("この絵は透明度を読めない設定なので、根元の線は絵のふちの直線になります。下のボタンで画像の Read/Write をオンにすると、形に合わせて自動で見つけます(画像の見た目は変わりません)。", MessageType.Info);
            if (GUILayout.Button("画像を読み取れるようにする (Read/Write をオン)"))
            {
                string path = AssetDatabase.GetAssetPath(tex);
                var ti = AssetImporter.GetAtPath(path) as TextureImporter;
                if (ti != null) { ti.isReadable = true; ti.SaveAndReimport(); SwayGizmos.ClearCache(); }
                else EditorUtility.DisplayDialog("Openeko", "この画像の設定を変えられませんでした: " + path, "OK");
            }
        }

        public static void Grid(SerializedProperty root, Color accent, bool hair)
        {
            if (!SwayGUI.Section(hair ? "hair.grid" : "cloth.grid", "網 (くわしい設定)",
                "網目が細かいほどなめらかに曲がるが、計算が増える。ふつうは触らなくてよい。", accent, false)) return;
            SwayGUI.IntSlider(root.FindPropertyRelative("gridColumns"), "横の分割数", "網の横方向のマスの数。", 2, 32, "粗い", "細かい");
            SwayGUI.IntSlider(root.FindPropertyRelative("gridRows"), "縦の分割数", "網の縦方向のマスの数。", 2, hair ? 40 : 32, "粗い", "細かい");
            if (!hair) SwayGUI.IntSlider(root.FindPropertyRelative("iterations"), "計算のくり返し回数", "大きいほど布が伸びにくくなるが、重くなる。", 1, 10, "軽い", "正確");
            SwayGUI.Slider(root.FindPropertyRelative("alphaThreshold"), "不透明とみなす境目", "これより濃い所を「絵がある所」とみなす。ふちのぼかしが広い絵は上げる。", 0.01f, 0.9f, "うすい所も絵", "濃い所だけ");
        }

        public static void TestButtons(System.Action<Vector2> poke, System.Action reset, System.Action rebuild, float len, Color accent)
        {
            if (!SwayGUI.Section("test", "Play中のテスト", "ボタンを押すと、その向きにはじいて揺れ方を確かめられる。", accent, true)) return;
            if (!Application.isPlaying)
            {
                SwayGUI.Note("Play すると使えます。Play 中に数値を変えると、その場で揺れ方が変わります。");
                return;
            }
            float v = len * 6f;
            EditorGUILayout.BeginHorizontal();
            if (GUILayout.Button("◀ 左へはじく", GUILayout.Height(26f))) poke(new Vector2(-v, 0f));
            if (GUILayout.Button("右へはじく ▶", GUILayout.Height(26f))) poke(new Vector2(v, 0f));
            if (GUILayout.Button("▲ 上へはじく", GUILayout.Height(26f))) poke(new Vector2(0f, v));
            EditorGUILayout.EndHorizontal();
            EditorGUILayout.BeginHorizontal();
            if (GUILayout.Button("形を戻して止める")) reset();
            if (GUILayout.Button("網を作り直す")) rebuild();
            EditorGUILayout.EndHorizontal();
        }

        public static void GizmoToggle()
        {
            bool v = SwayGizmos.Visible;
            bool nv = EditorGUILayout.ToggleLeft("シーンビューに網と柔らかさの色を表示する", v);
            if (nv != v) { SwayGizmos.Visible = nv; SceneView.RepaintAll(); }
        }

        public static void KeepNote()
        {
            SwayGUI.Note(OpenekoSwayPlayKeep.Enabled
                ? "Play 中に変えた値は、止めたあとも残ります(調整パネルで切り替え。Ctrl+Z で戻せます)。"
                : "Play 中に変えた値は、止めると元に戻ります(調整パネルで「残す」に切り替えられます)。");
        }

        /// <summary>OpenekoMotion の「髪」の一覧に、この部品(またはその親)が入っていないか調べる。</summary>
        public static void MotionConflict(Transform t)
        {
            var hits = new List<KeyValuePair<MonoBehaviour, int>>();
            foreach (var mb in Object.FindObjectsOfType<MonoBehaviour>())
            {
                if (mb == null || mb.GetType().Name != "OpenekoMotion") continue;
                var so = new SerializedObject(mb);
                var arr = so.FindProperty("hair");
                if (arr == null || !arr.isArray) continue;
                for (int i = 0; i < arr.arraySize; i++)
                {
                    var pv = arr.GetArrayElementAtIndex(i).FindPropertyRelative("pivot");
                    var piv = pv != null ? pv.objectReferenceValue as Transform : null;
                    if (piv != null && (t == piv || t.IsChildOf(piv))) hits.Add(new KeyValuePair<MonoBehaviour, int>(mb, i));
                }
            }
            if (hits.Count == 0) return;
            EditorGUILayout.HelpBox("OpenekoMotion の「髪」の一覧にも、この部品(または親)が入っています。このままだと二重に揺れるので、一覧から外してください。", MessageType.Warning);
            if (GUILayout.Button("OpenekoMotion の一覧から外す"))
            {
                for (int h = hits.Count - 1; h >= 0; h--)
                {
                    var so = new SerializedObject(hits[h].Key);
                    var arr = so.FindProperty("hair");
                    arr.DeleteArrayElementAtIndex(hits[h].Value);
                    so.ApplyModifiedProperties();
                }
            }
        }

        public static T SaveProfile<T>(string defaultName) where T : ScriptableObject
        {
            string path = EditorUtility.SaveFilePanelInProject("プロフィールを保存", defaultName, "asset", "保存する場所と名前を選んでください。");
            if (string.IsNullOrEmpty(path)) return null;
            var asset = ScriptableObject.CreateInstance<T>();
            AssetDatabase.CreateAsset(asset, path);
            return asset;
        }
    }

    [CustomEditor(typeof(OpenekoCloth))]
    public class OpenekoClothEditor : UnityEditor.Editor
    {
        SerializedObject profileSO;

        public override void OnInspectorGUI()
        {
            var c = (OpenekoCloth)target;
            serializedObject.Update();
            Color ac = SwayGUI.ClothAccent;
            SwayGUI.Banner("布の揺れ", c.IsRunning
                ? "動作中  ・  網の点 " + c.PointCount + " 個  ・  " + (string.IsNullOrEmpty(c.presetLabel) ? "個別設定" : c.presetLabel)
                : "Play すると揺れます。部品を選ぶと、シーンビューに硬さの色が出ます。", ac);

            // プロフィール
            var profProp = serializedObject.FindProperty("profile");
            EditorGUILayout.PropertyField(profProp, new GUIContent("プロフィール (共有する設定)", "左右のリボンなど、同じ設定を使う部品で共有できる。空なら、この部品だけの設定を使う。"));
            EditorGUILayout.BeginHorizontal();
            if (c.profile == null)
            {
                if (GUILayout.Button("今の設定をプロフィールに保存"))
                {
                    var asset = SwayInspectorCommon.SaveProfile<OpenekoClothProfile>(c.name + "_布");
                    if (asset != null)
                    {
                        asset.settings.CopyFrom(c.settings);
                        EditorUtility.SetDirty(asset); AssetDatabase.SaveAssets();
                        Undo.RecordObject(c, "プロフィールを使う"); c.profile = asset; EditorUtility.SetDirty(c);
                        serializedObject.Update();
                    }
                }
            }
            else
            {
                if (GUILayout.Button("プロフィールから外して、この部品だけの設定にする"))
                {
                    Undo.RecordObject(c, "プロフィールから外す");
                    c.settings.CopyFrom(c.profile.settings); c.profile = null; EditorUtility.SetDirty(c);
                    serializedObject.Update();
                }
            }
            EditorGUILayout.EndHorizontal();
            if (c.profile != null) SwayGUI.Note("この設定はプロフィール「" + c.profile.name + "」に保存され、同じプロフィールを使う部品すべてに効きます。");

            var owner = SwayInspectorCommon.SettingsOwner(serializedObject, c.profile, ref profileSO);
            owner.Update();
            var root = owner.FindProperty("settings");

            // プリセット
            if (SwayGUI.Section("cloth.preset", "布の種類 (プリセット)", "押すと、その布らしい値がまとめて入る。そのあと下で細かく調整する。", ac, true))
            {
                int picked = SwayGUI.PresetGrid(OpenekoClothSettings.PresetNames, c.presetLabel, 3);
                if (picked >= 0)
                {
                    Object rec = c.profile != null ? (Object)c.profile : c;
                    Undo.RecordObject(rec, "布のプリセット");
                    Undo.RecordObject(c, "布のプリセット");
                    c.Active.ApplyPreset(picked);
                    c.presetLabel = OpenekoClothSettings.PresetNames[picked];
                    EditorUtility.SetDirty(rec); EditorUtility.SetDirty(c);
                    owner.Update(); serializedObject.Update();
                    SwayGizmos.ClearCache();
                }
                int cur = System.Array.IndexOf(OpenekoClothSettings.PresetNames, c.presetLabel);
                if (cur >= 0) SwayGUI.Note("「" + c.presetLabel + "」: " + OpenekoClothSettings.PresetNotes[cur]);
            }

            EditorGUILayout.PropertyField(serializedObject.FindProperty("autoRig"), new GUIContent("自動リギングのデータ"));
            SwayInspectorCommon.Basic(root, ac, false);
            SwayInspectorCommon.Distribution(root, ac, false, c.GetComponent<SpriteRenderer>());

            if (SwayGUI.Section("cloth.nature", "布の性質", "布の厚み・ひだの分かれ方・空気の受け方。", ac, true))
            {
                SwayGUI.Slider(root.FindPropertyRelative("stretchResist"), "伸びにくさ", "根元から先の向きに、どれだけ伸びないか。ふつうの布は高め。", 0f, 1f, "伸びる(ゴム)", "伸びない");
                SwayGUI.Slider(root.FindPropertyRelative("sideLink"), "横のつながり", "となりどうしが一緒に動く強さ。低いとプリーツやフリルのひだが1本ずつ別々に揺れる。", 0f, 1f, "ひだが別々", "1枚にまとまる");
                SwayGUI.Slider(root.FindPropertyRelative("bendResist"), "折れにくさ (厚み)", "布の厚み。低いと細かくくしゃっと曲がり、高いと大きくなめらかに曲がる。", 0f, 1f, "薄い", "厚い");
                SwayGUI.Slider(root.FindPropertyRelative("tipBounce"), "先のはずみ", "先ほど止まりにくく、行き過ぎてぴょこっと返る。", 0f, 1f, "はずまない", "よくはずむ");
                SwayGUI.Slider(root.FindPropertyRelative("airDrag"), "空気抵抗", "大きいほど、空気を受けてふわっとゆっくり動く。", 0f, 1f, "すっと動く", "ふわっと");
                SwayGUI.Slider(root.FindPropertyRelative("maxSwing"), "揺れの上限", "元の形からこれ以上は離れない(長さに対する割合)。めくれすぎ防止。", 0.02f, 1f, "少しだけ", "大きく");
                SwayGUI.Slider(root.FindPropertyRelative("breezeSpeed"), "そよ風の速さ", "そよ風の揺れのテンポ。", 0.05f, 3f, "ゆっくり", "せわしない");
                SwayGUI.Slider(root.FindPropertyRelative("breezeWave"), "そよ風の波の細かさ", "裾が横方向にどれだけ細かく波打つか。", 0f, 6f, "全体が一緒", "細かく波打つ");
            }

            SwayInspectorCommon.Grid(root, ac, false);
            owner.ApplyModifiedProperties();
            serializedObject.ApplyModifiedProperties();

            SwayInspectorCommon.MotionConflict(c.transform);
            SwayInspectorCommon.TestButtons(c.Poke, c.ResetShape, c.Rebuild, Mathf.Max(0.01f, c.LengthWorld), ac);
            GUILayout.Space(6f);
            SwayInspectorCommon.GizmoToggle();
            SwayInspectorCommon.KeepNote();
            if (GUILayout.Button("調整パネルを開く (布と髪をまとめて調整)")) OpenekoSwayWindow.Open();
        }
    }

    [CustomEditor(typeof(OpenekoHair))]
    public class OpenekoHairEditor : UnityEditor.Editor
    {
        SerializedObject profileSO;

        public override void OnInspectorGUI()
        {
            var h = (OpenekoHair)target;
            serializedObject.Update();
            Color ac = SwayGUI.HairAccent;
            SwayGUI.Banner("髪の揺れ", h.IsRunning
                ? "動作中  ・  毛束 " + h.StrandCount + " 本 × 節 " + h.JointCount + " 個  ・  " + (string.IsNullOrEmpty(h.presetLabel) ? "個別設定" : h.presetLabel)
                : "Play すると揺れます。部品を選ぶと、シーンビューに毛束の背骨(黄色)と硬さの色が出ます。", ac);

            if (GUILayout.Button("Scene でウェイトを塗る", GUILayout.Height(26f)))
                HairWeightPainter.Open(h);

            var profProp = serializedObject.FindProperty("profile");
            EditorGUILayout.PropertyField(profProp, new GUIContent("プロフィール (共有する設定)", "ツインテールの左右など、同じ設定を使う部品で共有できる。空なら、この部品だけの設定を使う。"));
            EditorGUILayout.BeginHorizontal();
            if (h.profile == null)
            {
                if (GUILayout.Button("今の設定をプロフィールに保存"))
                {
                    var asset = SwayInspectorCommon.SaveProfile<OpenekoHairProfile>(h.name + "_髪");
                    if (asset != null)
                    {
                        asset.settings.CopyFrom(h.settings);
                        EditorUtility.SetDirty(asset); AssetDatabase.SaveAssets();
                        Undo.RecordObject(h, "プロフィールを使う"); h.profile = asset; EditorUtility.SetDirty(h);
                        serializedObject.Update();
                    }
                }
            }
            else
            {
                if (GUILayout.Button("プロフィールから外して、この部品だけの設定にする"))
                {
                    Undo.RecordObject(h, "プロフィールから外す");
                    h.settings.CopyFrom(h.profile.settings); h.profile = null; EditorUtility.SetDirty(h);
                    serializedObject.Update();
                }
            }
            EditorGUILayout.EndHorizontal();
            if (h.profile != null) SwayGUI.Note("この設定はプロフィール「" + h.profile.name + "」に保存され、同じプロフィールを使う部品すべてに効きます。");

            var owner = SwayInspectorCommon.SettingsOwner(serializedObject, h.profile, ref profileSO);
            owner.Update();
            var root = owner.FindProperty("settings");

            if (SwayGUI.Section("hair.preset", "髪の種類 (プリセット)", "押すと、その髪らしい値がまとめて入る。そのあと下で細かく調整する。", ac, true))
            {
                int picked = SwayGUI.PresetGrid(OpenekoHairSettings.PresetNames, h.presetLabel, 3);
                if (picked >= 0)
                {
                    Object rec = h.profile != null ? (Object)h.profile : h;
                    Undo.RecordObject(rec, "髪のプリセット");
                    Undo.RecordObject(h, "髪のプリセット");
                    h.Active.ApplyPreset(picked);
                    h.presetLabel = OpenekoHairSettings.PresetNames[picked];
                    EditorUtility.SetDirty(rec); EditorUtility.SetDirty(h);
                    owner.Update(); serializedObject.Update();
                    SwayGizmos.ClearCache();
                }
                int cur = System.Array.IndexOf(OpenekoHairSettings.PresetNames, h.presetLabel);
                if (cur >= 0) SwayGUI.Note("「" + h.presetLabel + "」: " + OpenekoHairSettings.PresetNotes[cur]);
            }

            if (SwayGUI.Section("hair.autorig", "自動リギング (絵の中心線)", "絵から解析した髪の中心線・接合域・枝の重みを使います。", ac, true))
            {
                EditorGUILayout.PropertyField(serializedObject.FindProperty("autoRig"), new GUIContent("自動リギングのデータ",
                    "Layout フォルダの ld_autorig.json。空なら今まで通り、絵の外接枠の縦の直線に背骨を通す。"));
                if (h.autoRig != null)
                {
                    string state = h.IsRunning ? h.AutoRigState : null;
                    if (string.IsNullOrEmpty(state))
                    {
                        var rig = LDAutoRigData.Find(h.autoRig, h.name, out string reason);
                        if (rig != null) reason = rig.Check(h.GetComponent<SpriteRenderer>().sprite, out _);
                        state = reason ?? (rig.kind == "back" ? "後ろ髪の枝 " + rig.paths.Length + " 本" :
                            rig.kind == "front" ? "前髪の接合域を固定" : "横髪の中心線を使用");
                    }
                    SwayGUI.Note(state);
                }
            }

            SwayInspectorCommon.Basic(root, ac, true);
            SwayInspectorCommon.Distribution(root, ac, true, h.GetComponent<SpriteRenderer>());

            if (SwayGUI.Section("hair.nature", "髪の性質", "しなり方・毛束の分かれ方・はずみ方。", ac, true))
            {
                SwayGUI.Slider(root.FindPropertyRelative("bend"), "しなり",
                    "0 = 今までと同じく、根元から1枚の塊で回る(ウィッグ方式)。上げるほど、毛先が遅れて弓なりに曲がる。曲がりすぎて不自然なら下げる。", 0f, 1f, "塊で回る", "毛先ほど曲がる");
                SwayGUI.IntSlider(root.FindPropertyRelative("strands"), "毛束の数", "横に並べる背骨の数。前髪・後ろ髪は3〜5本にすると、束ごとに揺れて板っぽさが消える。", 1, 12, "1本の塊", "細かい束");
                SwayGUI.Slider(root.FindPropertyRelative("variation"), "毛束ごとのばらつき", "束ごとに揺れの速さとタイミングを少しずつずらす。", 0f, 1f, "そろって揺れる", "ばらばら");
                SwayGUI.Slider(root.FindPropertyRelative("tipBounce"), "毛先のはずみ", "毛先ほど止まりにくく、行き過ぎてぴょこっと返る。", 0f, 1f, "はずまない", "よくはずむ");
                SwayGUI.Slider(root.FindPropertyRelative("airDrag"), "空気抵抗 (ふんわり感)", "大きいほど、空気をふくんでふわっとゆっくり動く。", 0f, 1f, "さらさら", "ふわふわ");
                SwayGUI.Slider(root.FindPropertyRelative("maxSwing"), "揺れの上限", "元の形からこれ以上は離れない(長さに対する割合)。顔に刺さる・めくれる防止。", 0.02f, 1f, "少しだけ", "大きく");
                SwayGUI.Slider(root.FindPropertyRelative("breezeSpeed"), "そよ風の速さ", "そよ風の揺れのテンポ。", 0.05f, 3f, "ゆっくり", "せわしない");
                SwayGUI.IntSlider(root.FindPropertyRelative("jointsPerStrand"), "節の数", "1本の毛束を何個の節に分けるか。多いほどなめらかに曲がる。", 2, 12, "少ない", "多い");
                SwayGUI.Field(root.FindPropertyRelative("seed"), "ばらつきの元の数", "数を変えると、毛束のずれ方が別の組み合わせになる。");
            }

            SwayInspectorCommon.Grid(root, ac, true);
            owner.ApplyModifiedProperties();
            serializedObject.ApplyModifiedProperties();

            SwayInspectorCommon.MotionConflict(h.transform);
            SwayInspectorCommon.TestButtons(h.Poke, h.ResetShape, h.Rebuild, Mathf.Max(0.01f, h.LengthWorld), ac);
            GUILayout.Space(6f);
            SwayInspectorCommon.GizmoToggle();
            SwayInspectorCommon.KeepNote();
            if (GUILayout.Button("調整パネルを開く (布と髪をまとめて調整)")) OpenekoSwayWindow.Open();
        }
    }
}
