// 揺れの Inspector と調整パネルで使う、見やすい部品(見出し・両はしに言葉が付いたスライダー・柔らかさの色の帯 など)。
using UnityEditor;
using UnityEngine;

namespace Openeko.SwayEditor
{
    public static class SwayGUI
    {
        public static readonly Color ClothAccent = new Color(0.95f, 0.55f, 0.75f, 1f);
        public static readonly Color HairAccent = new Color(0.55f, 0.75f, 1f, 1f);

        static GUIStyle title, sub, section, note, endL, endR, badge;

        static void Init()
        {
            if (title != null) return;
            title = new GUIStyle(EditorStyles.boldLabel) { fontSize = 15 };
            sub = new GUIStyle(EditorStyles.miniLabel) { wordWrap = true };
            section = new GUIStyle(EditorStyles.boldLabel) { fontSize = 12 };
            note = new GUIStyle(EditorStyles.wordWrappedMiniLabel);
            note.normal.textColor = EditorGUIUtility.isProSkin ? new Color(0.72f, 0.72f, 0.72f) : new Color(0.32f, 0.32f, 0.32f);
            endL = new GUIStyle(EditorStyles.miniLabel) { alignment = TextAnchor.UpperLeft };
            endR = new GUIStyle(EditorStyles.miniLabel) { alignment = TextAnchor.UpperRight };
            endL.normal.textColor = note.normal.textColor; endR.normal.textColor = note.normal.textColor;
            badge = new GUIStyle(EditorStyles.miniBoldLabel) { alignment = TextAnchor.MiddleCenter };
            badge.normal.textColor = Color.black;
        }

        static Color Bg(float a) { return EditorGUIUtility.isProSkin ? new Color(1f, 1f, 1f, a) : new Color(0f, 0f, 0f, a); }

        /// <summary>いちばん上の大きな見出し。</summary>
        public static void Banner(string text, string subText, Color accent)
        {
            Init();
            Rect r = GUILayoutUtility.GetRect(0f, 44f, GUILayout.ExpandWidth(true));
            EditorGUI.DrawRect(r, Bg(0.06f));
            EditorGUI.DrawRect(new Rect(r.x, r.y, 5f, r.height), accent);
            GUI.Label(new Rect(r.x + 12f, r.y + 3f, r.width - 16f, 20f), text, title);
            GUI.Label(new Rect(r.x + 12f, r.y + 23f, r.width - 16f, 20f), subText, sub);
            GUILayout.Space(4f);
        }

        /// <summary>開け閉めできる見出し。開いていれば true。開け閉めは覚えておく。</summary>
        public static bool Section(string id, string text, string subText, Color accent, bool defaultOpen)
        {
            Init();
            bool open = SessionState.GetBool("Openeko.Sway.Section." + id, defaultOpen);
            GUILayout.Space(6f);
            Rect r = GUILayoutUtility.GetRect(0f, 24f, GUILayout.ExpandWidth(true));
            EditorGUI.DrawRect(r, Bg(open ? 0.09f : 0.05f));
            EditorGUI.DrawRect(new Rect(r.x, r.y, 3f, r.height), accent);
            GUI.Label(new Rect(r.x + 10f, r.y + 4f, r.width - 12f, 18f), (open ? "▼  " : "▶  ") + text, section);
            Event e = Event.current;
            if (e.type == EventType.MouseDown && e.button == 0 && r.Contains(e.mousePosition))
            {
                open = !open;
                SessionState.SetBool("Openeko.Sway.Section." + id, open);
                e.Use();
            }
            if (open && !string.IsNullOrEmpty(subText)) Note(subText);
            if (open) GUILayout.Space(2f);
            return open;
        }

        public static void Note(string text)
        {
            Init();
            EditorGUILayout.LabelField(text, note);
        }

        /// <summary>スライダーの下に「左の意味」「右の意味」を小さく出す。</summary>
        public static void Slider(SerializedProperty p, string label, string tip, float min, float max, string left, string right)
        {
            if (p == null) return;
            EditorGUILayout.Slider(p, min, max, new GUIContent(label, tip));
            Ends(left, right);
        }

        public static void IntSlider(SerializedProperty p, string label, string tip, int min, int max, string left, string right)
        {
            if (p == null) return;
            EditorGUILayout.IntSlider(p, min, max, new GUIContent(label, tip));
            Ends(left, right);
        }

        static void Ends(string left, string right)
        {
            if (string.IsNullOrEmpty(left) && string.IsNullOrEmpty(right)) { GUILayout.Space(2f); return; }
            Init();
            Rect r = GUILayoutUtility.GetRect(0f, 12f, GUILayout.ExpandWidth(true));
            r.xMin += EditorGUIUtility.labelWidth + 2f;
            r.xMax -= EditorGUIUtility.fieldWidth + 6f;
            r.y -= 2f;
            GUI.Label(r, left, endL);
            GUI.Label(r, right, endR);
            GUILayout.Space(3f);
        }

        public static void Field(SerializedProperty p, string label, string tip)
        {
            if (p == null) return;
            EditorGUILayout.PropertyField(p, new GUIContent(label, tip), true);
        }

        /// <summary>柔らかさのカーブと、それを色で表した帯(青=硬い → 赤=柔らかい)。</summary>
        public static void SoftnessCurve(SerializedProperty curve, SerializedProperty pinned, string label)
        {
            if (curve == null) return;
            Init();
            EditorGUI.BeginChangeCheck();
            AnimationCurve c = EditorGUILayout.CurveField(new GUIContent(label, "横 = 根元(左)から先(右)まで。縦 = 柔らかさ(下0=硬い、上1=柔らかい)。点をドラッグして形を変える。"),
                curve.animationCurveValue, SwayGizmos.Soft, new Rect(0f, 0f, 1f, 1f), GUILayout.Height(60f));
            if (EditorGUI.EndChangeCheck()) curve.animationCurveValue = c;
            SoftnessBar(curve.animationCurveValue, pinned != null ? pinned.floatValue : 0f, true);
            Rect br = GUILayoutUtility.GetRect(0f, 18f, GUILayout.ExpandWidth(true));
            br.xMin += EditorGUIUtility.labelWidth + 2f;
            float w = br.width / 3f;
            if (GUI.Button(new Rect(br.x, br.y, w - 2f, br.height), new GUIContent("なだらか", "根元は硬く、先へ行くほど柔らかい(いちばん普通)"), EditorStyles.miniButtonLeft))
                curve.animationCurveValue = SwayBaseSettings.DefaultCurve();
            if (GUI.Button(new Rect(br.x + w, br.y, w - 2f, br.height), new GUIContent("まっすぐ", "根元から先まで同じ割合で柔らかくなる"), EditorStyles.miniButtonMid))
                curve.animationCurveValue = SwayBaseSettings.LinearCurve();
            if (GUI.Button(new Rect(br.x + w * 2f, br.y, w - 2f, br.height), new GUIContent("途中から", "半分くらいまで硬く、そこから急に柔らかい(結び目の下・フリルなど)"), EditorStyles.miniButtonRight))
                curve.animationCurveValue = SwayBaseSettings.LateCurve();
            GUILayout.Space(2f);
        }

        /// <summary>色の帯だけ(調整パネル用にも使う)。</summary>
        public static void SoftnessBar(AnimationCurve c, float pinned, bool indent)
        {
            Init();
            Rect r = GUILayoutUtility.GetRect(0f, 16f, GUILayout.ExpandWidth(true));
            if (indent) r.xMin += EditorGUIUtility.labelWidth + 2f;
            int n = 48;
            float w = r.width / n;
            for (int i = 0; i < n; i++)
            {
                float t = (i + 0.5f) / n;
                Color col = t <= pinned ? new Color(0.85f, 0.85f, 0.85f, 1f) : SwayGizmos.SoftColor(c != null && c.length > 0 ? Mathf.Clamp01(c.Evaluate(t)) : t * t);
                EditorGUI.DrawRect(new Rect(r.x + i * w, r.y, w + 0.5f, r.height), col);
            }
            GUI.Label(new Rect(r.x + 3f, r.y + 1f, 120f, 14f), "根元", badge);
            GUI.Label(new Rect(r.xMax - 40f, r.y + 1f, 38f, 14f), "先", badge);
            Rect lr = GUILayoutUtility.GetRect(0f, 12f, GUILayout.ExpandWidth(true));
            if (indent) lr.xMin += EditorGUIUtility.labelWidth + 2f;
            GUI.Label(lr, "白 = 動かない   青 = 硬い   赤 = 柔らかい", endL);
        }

        /// <summary>プリセットのボタンを並べる。押された番号を返す(押されなければ -1)。</summary>
        public static int PresetGrid(string[] names, string current, int perRow)
        {
            int picked = -1;
            for (int i = 0; i < names.Length; i += perRow)
            {
                EditorGUILayout.BeginHorizontal();
                for (int k = i; k < Mathf.Min(names.Length, i + perRow); k++)
                {
                    bool on = names[k] == current;
                    Color old = GUI.backgroundColor;
                    if (on) GUI.backgroundColor = new Color(0.6f, 0.9f, 0.6f, 1f);
                    if (GUILayout.Button(names[k], GUILayout.Height(24f), GUILayout.MinWidth(60f))) picked = k;
                    GUI.backgroundColor = old;
                }
                EditorGUILayout.EndHorizontal();
            }
            return picked;
        }

        public static void Badge(Rect r, string text, Color col)
        {
            Init();
            EditorGUI.DrawRect(r, col);
            GUI.Label(r, text, badge);
        }
    }
}
