// 調整パネル: シーンの中の布(OpenekoCloth)と髪(OpenekoHair)を1つの画面に並べて、部位ごとの硬さなどをまとめて調整する。
// 開き方: メニュー「Openeko > 揺れ > 調整パネル」。Play したまま触ると、その場で揺れ方が変わる。
// 「Play中の変更を、止めたあとも残す」がオンなら、Play を止めても調整した値が残る(Ctrl+Z で戻せる)。
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace Openeko.SwayEditor
{
    public class OpenekoSwayWindow : EditorWindow
    {
        [MenuItem("Openeko/揺れ/調整パネル (布と髪の一覧)", false, 200)]
        public static void Open()
        {
            var w = GetWindow<OpenekoSwayWindow>();
            w.titleContent = new GUIContent("揺れの調整");
            w.minSize = new Vector2(360f, 300f);
            w.Show();
        }

        readonly List<MonoBehaviour> items = new List<MonoBehaviour>();
        readonly Dictionary<int, SerializedObject> soCache = new Dictionary<int, SerializedObject>();
        Vector2 scroll;
        string filter = "";
        bool showMore;

        void OnEnable()
        {
            EditorApplication.hierarchyChanged += Refresh;
            Selection.selectionChanged += Repaint;
            Refresh();
        }

        void OnDisable()
        {
            EditorApplication.hierarchyChanged -= Refresh;
            Selection.selectionChanged -= Repaint;
        }

        void OnFocus() { Refresh(); }
        void OnInspectorUpdate() { if (Application.isPlaying) Repaint(); }

        void Refresh()
        {
            items.Clear();
            soCache.Clear();
            foreach (var c in FindObjectsOfType<OpenekoCloth>(true)) items.Add(c);
            foreach (var h in FindObjectsOfType<OpenekoHair>(true)) items.Add(h);
            items.Sort((a, b) =>
            {
                int ta = a is OpenekoHair ? 0 : 1, tb = b is OpenekoHair ? 0 : 1;
                if (ta != tb) return ta.CompareTo(tb);
                return string.Compare(a.name, b.name, System.StringComparison.Ordinal);
            });
            Repaint();
        }

        SerializedObject Owner(MonoBehaviour mb)
        {
            Object o = mb;
            var c = mb as OpenekoCloth; var h = mb as OpenekoHair;
            if (c != null && c.profile != null) o = c.profile;
            if (h != null && h.profile != null) o = h.profile;
            SerializedObject so;
            int id = o.GetInstanceID();
            if (!soCache.TryGetValue(id, out so) || so.targetObject == null) { so = new SerializedObject(o); soCache[id] = so; }
            return so;
        }

        void OnGUI()
        {
            EditorGUILayout.BeginHorizontal(EditorStyles.toolbar);
            if (GUILayout.Button("一覧を更新", EditorStyles.toolbarButton, GUILayout.Width(70f))) Refresh();
            filter = EditorGUILayout.TextField(filter, EditorStyles.toolbarSearchField);
            GUILayout.FlexibleSpace();
            showMore = GUILayout.Toggle(showMore, "項目を増やす", EditorStyles.toolbarButton, GUILayout.Width(80f));
            EditorGUILayout.EndHorizontal();

            SwayGUI.Banner("揺れの調整パネル", "部位ごとの硬さ・揺れ方を一度に並べて調整できます。名前を押すと、その部品の Inspector に移ります。", new Color(0.7f, 0.85f, 0.55f, 1f));

            EditorGUILayout.BeginHorizontal();
            bool keep = OpenekoSwayPlayKeep.Enabled;
            bool nk = EditorGUILayout.ToggleLeft(new GUIContent("Play中の変更を、止めたあとも残す", "オンにすると、Play 中に調整した値が、Play を止めたあとも残る(Ctrl+Z で戻せる)。プロフィールを使っている部品は、もともと残る。"), keep);
            if (nk != keep) OpenekoSwayPlayKeep.Enabled = nk;
            bool g = SwayGizmos.Visible;
            bool ng = EditorGUILayout.ToggleLeft("シーンに網を表示", g, GUILayout.Width(120f));
            if (ng != g) { SwayGizmos.Visible = ng; SceneView.RepaintAll(); }
            EditorGUILayout.EndHorizontal();

            if (Application.isPlaying)
            {
                EditorGUILayout.BeginHorizontal();
                if (GUILayout.Button("◀ 全部を左へはじく")) PokeAll(-1f);
                if (GUILayout.Button("全部を右へはじく ▶")) PokeAll(1f);
                if (GUILayout.Button("全部の形を戻す")) foreach (var mb in items) { var c = mb as OpenekoCloth; var h = mb as OpenekoHair; if (c != null) c.ResetShape(); if (h != null) h.ResetShape(); }
                EditorGUILayout.EndHorizontal();
            }

            items.RemoveAll(x => x == null);
            if (items.Count == 0)
            {
                EditorGUILayout.HelpBox("このシーンには、まだ布の揺れ・髪の揺れが付いていません。\n立ち絵の一番上(または髪・服の親)を選んで、下のボタンを押すと、名前から自動で付けます。", MessageType.Info);
                using (new EditorGUI.DisabledScope(EditorApplication.isPlayingOrWillChangePlaymode))
                    if (GUILayout.Button("選択中のキャラに揺れを設定する", GUILayout.Height(28f))) OpenekoSwaySetup.AutoSetup();
                return;
            }

            scroll = EditorGUILayout.BeginScrollView(scroll);
            string f = filter != null ? filter.Trim() : "";
            foreach (var mb in items)
            {
                if (f.Length > 0 && mb.name.IndexOf(f, System.StringComparison.OrdinalIgnoreCase) < 0) continue;
                DrawRow(mb);
            }
            EditorGUILayout.EndScrollView();
        }

        void PokeAll(float dir)
        {
            foreach (var mb in items)
            {
                var c = mb as OpenekoCloth; var h = mb as OpenekoHair;
                if (c != null) c.Poke(new Vector2(dir * c.LengthWorld * 6f, 0f));
                if (h != null) h.Poke(new Vector2(dir * h.LengthWorld * 6f, 0f));
            }
        }

        void DrawRow(MonoBehaviour mb)
        {
            bool hair = mb is OpenekoHair;
            var c = mb as OpenekoCloth; var h = mb as OpenekoHair;
            string preset = hair ? h.presetLabel : c.presetLabel;
            Object prof = hair ? (Object)h.profile : c.profile;
            Color accent = hair ? SwayGUI.HairAccent : SwayGUI.ClothAccent;
            bool selected = Selection.activeGameObject == mb.gameObject;

            EditorGUILayout.BeginVertical(EditorStyles.helpBox);
            Rect head = GUILayoutUtility.GetRect(0f, 22f, GUILayout.ExpandWidth(true));
            if (selected) EditorGUI.DrawRect(head, new Color(accent.r, accent.g, accent.b, 0.25f));
            SwayGUI.Badge(new Rect(head.x + 2f, head.y + 3f, 30f, 16f), hair ? "髪" : "布", accent);
            string label = mb.name + (string.IsNullOrEmpty(preset) ? "" : "   (" + preset + ")") + (prof != null ? "   [共有: " + prof.name + "]" : "");
            if (!mb.gameObject.activeInHierarchy || !mb.enabled) label += "   ※オフ";
            if (GUI.Button(new Rect(head.x + 38f, head.y + 2f, head.width - 40f, 18f), label, EditorStyles.boldLabel))
            {
                Selection.activeGameObject = mb.gameObject;
                EditorGUIUtility.PingObject(mb.gameObject);
            }

            if (hair && GUILayout.Button("ウェイトを塗る", EditorStyles.miniButton))
                HairWeightPainter.Open(h);

            var so = Owner(mb);
            so.Update();
            var root = so.FindProperty("settings");
            float old = EditorGUIUtility.labelWidth;
            EditorGUIUtility.labelWidth = 130f;
            SwayGUI.Slider(root.FindPropertyRelative("strength"), "揺れの倍率", "体の動き・風・つまみを合わせた振れ幅。1が標準。揺れの上限まで動きます。", 0f, 3f, "停止", "3倍");
            SwayGUI.Slider(root.FindPropertyRelative("stiffness"), "硬さ", "先の部分が元へ戻る速さ。", 0f, 1f, "やわらかい", "硬い");
            SwayGUI.Slider(root.FindPropertyRelative("motionGain"), "体の動きの伝わり方", "体や頭の動きがどれだけ伝わるか。", 0f, 5f, "伝えない", "大げさ");
            SwayGUI.Slider(root.FindPropertyRelative("damping"), "収まりやすさ", "揺れが止まるまでの早さ。", 0f, 1f, "揺れ続ける", "すぐ止まる");
            SwayGUI.Slider(root.FindPropertyRelative("droop"), "下へ垂れる", "傾いたとき、先が真下へ垂れる強さ。", 0f, 1f, "一緒に傾く", "真下へ");
            if (showMore)
            {
                SwayGUI.Slider(root.FindPropertyRelative("pinnedRange"), "根元の固定範囲", "根元からこの割合まで固定します。", 0f, .9f, "短い", "長い");
                SwayGUI.Slider(root.FindPropertyRelative("maxSwing"), "揺れの上限", "長さに対する最大の移動量です。", .02f, 1f, "小さい", "大きい");
                SwayGUI.Slider(root.FindPropertyRelative("rootHardness"), "根元の硬さ", "根元が先より何倍硬いか。", 1f, 8f, "同じ", "しっかり");
                SwayGUI.Slider(root.FindPropertyRelative("tipBounce"), "先のはずみ", "先ほど止まりにくく返る。", 0f, 1f, "はずまない", "はずむ");
                SwayGUI.Slider(root.FindPropertyRelative("airDrag"), "空気抵抗", "ふわっとゆっくり動く。", 0f, 1f, "すっと", "ふわっと");
                SwayGUI.Slider(root.FindPropertyRelative("breeze"), "そよ風", "何もしなくても揺れる量。", 0f, 0.2f, "なし", "強い");
                if (hair) SwayGUI.Slider(root.FindPropertyRelative("bend"), "しなり", "0=塊で回る / 1=毛先ほど曲がる。", 0f, 1f, "塊で回る", "曲がる");
                else SwayGUI.Slider(root.FindPropertyRelative("sideLink"), "横のつながり", "低いと、ひだが別々に揺れる。", 0f, 1f, "ひだが別々", "1枚");
            }
            var curve = root.FindPropertyRelative("softnessCurve");
            var pin = root.FindPropertyRelative("pinnedRange");
            if (curve != null) SwayGUI.SoftnessBar(curve.animationCurveValue, pin != null ? pin.floatValue : 0f, true);
            EditorGUIUtility.labelWidth = old;
            so.ApplyModifiedProperties();

            if (Application.isPlaying)
            {
                EditorGUILayout.BeginHorizontal();
                GUILayout.FlexibleSpace();
                if (GUILayout.Button("◀ はじく", EditorStyles.miniButtonLeft, GUILayout.Width(70f)))
                { if (c != null) c.Poke(new Vector2(-c.LengthWorld * 6f, 0f)); if (h != null) h.Poke(new Vector2(-h.LengthWorld * 6f, 0f)); }
                if (GUILayout.Button("はじく ▶", EditorStyles.miniButtonRight, GUILayout.Width(70f)))
                { if (c != null) c.Poke(new Vector2(c.LengthWorld * 6f, 0f)); if (h != null) h.Poke(new Vector2(h.LengthWorld * 6f, 0f)); }
                EditorGUILayout.EndHorizontal();
            }
            EditorGUILayout.EndVertical();
            GUILayout.Space(2f);
        }
    }
}
