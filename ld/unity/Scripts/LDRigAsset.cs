// LDRigAsset: rig.json(骨・パラメータ・部品と骨の結び付き・素材の一覧)を Unity に読み込んだ物。まだ動かさない(読むだけ)。
//   作る: python ld.py rig <キャラ> --unity <プロジェクト> → Unity で LD > 16 全身リグ > rig.json を読み込む(LDRigImport)
//   座標は元絵の画素(左上が原点、y は下向き)。角度は度。Unity の座標にする時は ToLocal を使う。
//   Left / Right は VRM と同じキャラ本人の左右(leftIs = character)。部品名の _L / _R は画面の左右。
//   絵の選び方(Pick)は ld/rig/store.py の pick と同じ決まり。片方を変えたら、もう片方も変えて LD_claude/Rig/store/tools/rig_check.sh で確かめる。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using UnityEngine;

namespace Openeko
{
    [Serializable] public class LDRigDataRange
    {
        [LDLabel("動き(rot=画面の中 yaw/pitch=向き flex=前後 lift=上げる)")] public string channel = "";
        [LDLabel("今の素材で動かせる 最小")] public float min;
        [LDLabel("今の素材で動かせる 最大")] public float max;
        [LDLabel("人の範囲 最小")] public float humanMin;
        [LDLabel("人の範囲 最大")] public float humanMax;
    }

    [Serializable] public class LDRigDataBone
    {
        [LDLabel("骨の名前")] public string name = "";
        [LDLabel("親の骨")] public string parent = "";
        [LDLabel("関節の点(元絵の画素)")] public Vector2 head;
        [LDLabel("先の点(元絵の画素)")] public Vector2 tail;
        [LDLabel("関節での太さ(画素)")] public float width;
        [LDLabel("推定で置いた点")] public bool estimated;
        [LDLabel("自信(0〜1)")] public float confidence;
        [LDLabel("絵の中にある")] public bool inside;
        [LDLabel("曲がる向きを逆にする")] public bool flip;
        [LDLabel("測り方")] public string how = "";
        [LDLabel("可動域")] public LDRigDataRange[] ranges = new LDRigDataRange[0];
        [LDLabel("動かすパラメータ")] public string[] parameters = new string[0];
    }

    [Serializable] public class LDRigDataParam
    {
        [LDLabel("パラメータ")] public string id = "";
        [LDLabel("骨")] public string bone = "";
        [LDLabel("種類(inplane=画面の中 keyform=向き別の絵)")] public string kind = "";
        [LDLabel("最小")] public float min;
        [LDLabel("最大")] public float max;
        [LDLabel("初めの値")] public float defaultValue;
        [LDLabel("人の範囲 最小")] public float humanMin;
        [LDLabel("人の範囲 最大")] public float humanMax;
        [LDLabel("注意")] public string note = "";
    }

    [Serializable] public class LDRigDataValue { [LDLabel("パラメータ")] public string param = ""; [LDLabel("値")] public float value; }
    [Serializable] public class LDRigDataAnchor { [LDLabel("骨")] public string bone = ""; [LDLabel("絵の中の関節(元絵の画素)")] public Vector2 point; }

    /// <summary>手の絵の指1本(ld/rig/hands.py が書く)。id は 0 親指・1 人差し指・2 中指・3 薬指・4 小指。</summary>
    [Serializable] public class LDRigDataFinger
    {
        [LDLabel("どの指(0 親指〜4 小指)", 0, 4)] public int id;
        [LDLabel("付け根・関節・先(元絵の画素)")] public Vector2[] points = new Vector2[0];
        [LDLabel("太さの半分(画素)")] public float radius;
    }

    [Serializable] public class LDRigDataVariant
    {
        [LDLabel("キー(向きや姿勢)")] public string key = "";
        [LDLabel("絵")] public Sprite sprite;
        [LDLabel("絵の場所(rig フォルダから)")] public string image = "";
        [LDLabel("描かれている姿勢")] public LDRigDataValue[] at = new LDRigDataValue[0];
        [LDLabel("左上の位置(元絵の画素)")] public Vector2 position;
        [LDLabel("大きさ(元絵の画素)")] public Vector2 size;
        [LDLabel("左右反転して使う")] public bool flip;
        [LDLabel("関節の位置")] public LDRigDataAnchor[] anchors = new LDRigDataAnchor[0];
        [LDLabel("指(手の絵だけ)")] public LDRigDataFinger[] fingers = new LDRigDataFinger[0];
        [LDLabel("差し替えの名前")] public string swapName = "";
        [LDLabel("差し替える場面")] public string swapWhen = "";
        [LDLabel("この値を越えたら切り替える")] public bool hasFrom;
        [LDLabel("切り替える値")] public float from;
        [LDLabel("切り替えにかける時間(秒)")] public float fade;
        [LDLabel("一致率(測っていなければ -1)")] public float fit = -1;
        [LDLabel("出どころ")] public string source = "";
    }

    [Serializable] public class LDRigDataPart
    {
        [LDLabel("部品")] public string id = "";
        [LDLabel("結び付く骨")] public string bone = "";
        [LDLabel("絵の中にある骨")] public string[] bones = new string[0];
        [LDLabel("描く順")] public int order;
        [LDLabel("初めから出す")] public bool active = true;
        [LDLabel("動かし方(hinge/keyform/swap/static)")] public string method = "";
        [LDLabel("向き・姿勢別の絵")] public LDRigDataVariant[] variants = new LDRigDataVariant[0];
        public LDRigDataVariant Find(string key) { foreach (var v in variants) if (v.key == key) return v; return null; }
    }

    [Serializable] public class LDRigDataMissing
    {
        [LDLabel("番号")] public string id = "";
        [LDLabel("足りない素材")] public string title = "";
        [LDLabel("何のため")] public string why = "";
        [LDLabel("今はどうなるか")] public string now = "";
        [LDLabel("使い回し")] public string share = "";
        [LDLabel("急ぎ")] public string priority = "";
        [LDLabel("止まっているパラメータ")] public string[] parameters = new string[0];
    }

    /// <summary>Pick の答え: 使う絵と、その重み(合計1)</summary>
    public struct LDRigDataPick { public LDRigDataVariant variant; public float weight; }

    public class LDRigAsset : ScriptableObject
    {
        public const int Schema = 1;
        [LDLabel("キャラの名前")] public string characterName = "";
        [LDLabel("骨の Left(character=本人の左 screen=画面の左)")] public string leftIs = "character";
        [LDLabel("元絵の幅")] public int width;
        [LDLabel("元絵の高さ")] public int height;
        [LDLabel("1ユニットの画素数")] public float pixelsPerUnit = 100f;
        [LDLabel("腕の長さ(画素)")] public float armLength;
        [LDLabel("測った時の注意")] public string[] notes = new string[0];
        [LDLabel("骨")] public LDRigDataBone[] bones = new LDRigDataBone[0];
        [LDLabel("パラメータ")] public LDRigDataParam[] parameters = new LDRigDataParam[0];
        [LDLabel("部品")] public LDRigDataPart[] parts = new LDRigDataPart[0];
        [LDLabel("足りない素材")] public LDRigDataMissing[] missing = new LDRigDataMissing[0];

        public LDRigDataBone Bone(string n) { foreach (var b in bones) if (b.name == n) return b; return null; }
        public LDRigDataParam Param(string n) { foreach (var p in parameters) if (p.id == n) return p; return null; }
        public LDRigDataPart Part(string n) { foreach (var p in parts) if (p.id == n) return p; return null; }
        /// <summary>今の素材で動かせる範囲に止める。知らないパラメータは 0</summary>
        public float Clamp(string param, float v) { var p = Param(param); return p == null ? 0f : v < p.min ? p.min : v > p.max ? p.max : v; }
        /// <summary>元絵の画素 → 絵の中心を原点にした Unity の座標(y 上向き)</summary>
        public Vector2 ToLocal(Vector2 p) { return new Vector2((p.x - width * .5f) / pixelsPerUnit, (height * .5f - p.y) / pixelsPerUnit); }

        /// <summary>rig.json の中身を入れる。絵(sprite)は入れない(Editor の LDRigImport が結び付ける)。形が違えば例外</summary>
        public void Read(string json)
        {
            var r = LDRigJson.Parse(json) as Dictionary<string, object>;
            if (r == null) throw new FormatException("rig.json の形が違います");
            int sc = (int)Num(r, "schema");
            if (sc != Schema) throw new FormatException("rig.json の版が違います(schema " + sc + "、読めるのは " + Schema + ")");
            characterName = Str(r, "name"); leftIs = Str(r, "left");
            var im = Obj(r, "image"); width = (int)Num(im, "w"); height = (int)Num(im, "h");
            var me = Obj(r, "measured"); armLength = Num(me, "armLength"); notes = Strs(me, "notes");
            bones = Map(r, "bones", o => new LDRigDataBone
            {
                name = Str(o, "name"), parent = Str(o, "parent"), head = Pt(o, "head"), tail = Pt(o, "tail"), width = Num(o, "width"), estimated = Flag(o, "estimated"),
                confidence = Num(o, "confidence"), inside = Flag(o, "inside"), flip = Flag(o, "flip"), how = Str(o, "how"), ranges = Ranges(o), parameters = Strs(o, "params")
            });
            parameters = Map(r, "params", o =>
            {
                var h = Pt(o, "human");
                return new LDRigDataParam { id = Str(o, "id"), bone = Str(o, "bone"), kind = Str(o, "kind"), min = Num(o, "min"), max = Num(o, "max"), defaultValue = Num(o, "default"), humanMin = h.x, humanMax = h.y, note = Str(o, "note") };
            });
            parts = Map(r, "parts", o => new LDRigDataPart
            {
                id = Str(o, "id"), bone = Str(o, "bone"), bones = Strs(o, "bones"), order = (int)Num(o, "order"), active = Flag(o, "active"), method = Str(o, "method"), variants = Map(o, "variants", Variant)
            });
            missing = Map(r, "missing", o => new LDRigDataMissing { id = Str(o, "id"), title = Str(o, "title"), why = Str(o, "why"), now = Str(o, "now"), share = Str(o, "share"), priority = Str(o, "priority"), parameters = Strs(o, "params") });
        }

        static LDRigDataVariant Variant(Dictionary<string, object> o)
        {
            var v = new LDRigDataVariant { key = Str(o, "key"), image = Str(o, "image"), flip = Flag(o, "flip") };
            var at = Obj(o, "at"); var la = new List<LDRigDataValue>();
            foreach (var k in at) la.Add(new LDRigDataValue { param = k.Key, value = (float)(double)k.Value });
            v.at = la.ToArray();
            var b = List(o, "box"); v.position = new Vector2(N(b[0]), N(b[1])); v.size = new Vector2(N(b[2]), N(b[3]));
            var an = Obj(o, "anchors"); var ln = new List<LDRigDataAnchor>();
            foreach (var k in an) { var p = (List<object>)k.Value; ln.Add(new LDRigDataAnchor { bone = k.Key, point = new Vector2(N(p[0]), N(p[1])) }); }
            v.anchors = ln.ToArray();
            var s = Obj(o, "swap"); v.swapName = Str(s, "name"); v.swapWhen = Str(s, "when"); v.hasFrom = s.ContainsKey("from"); v.from = Num(s, "from"); v.fade = Num(s, "fade");
            if (o.ContainsKey("fingers")) v.fingers = Map(o, "fingers", q => { var l = List(q, "points"); var p = new Vector2[l.Count / 2]; for (int i = 0; i < p.Length; i++) p[i] = new Vector2(N(l[2 * i]), N(l[2 * i + 1])); return new LDRigDataFinger { id = (int)Num(q, "id"), points = p, radius = Num(q, "radius") }; });
            object f; v.fit = o.TryGetValue("fit", out f) && f is double ? (float)(double)f : -1f;
            var so = Obj(o, "source"); v.source = Str(so, "kind") + (Str(so, "file") == "" ? "" : " " + Str(so, "file")) + (Str(so, "request") == "" ? "" : " " + Str(so, "request"));
            return v;
        }

        static LDRigDataRange[] Ranges(Dictionary<string, object> o)
        {
            var l = Obj(o, "limits"); var h = Obj(o, "human"); var r = new List<LDRigDataRange>();
            foreach (var k in h)
            {
                var q = (List<object>)k.Value; var x = new LDRigDataRange { channel = k.Key, humanMin = N(q[0]), humanMax = N(q[1]) };
                object lo; if (l.TryGetValue(k.Key, out lo)) { var t = (List<object>)lo; x.min = N(t[0]); x.max = N(t[1]); }
                r.Add(x);
            }
            return r.ToArray();
        }

        // ================================================================ 選ぶ(store.py の pick と同じ)
        /// <summary>
        /// パラメータの値から、使う絵と重みを決める。swaps は差し替えの名前(例 "hand" → "rest")。無ければ null でよい。
        /// swap.from がある絵(方法C)は、その値を越えたら切り替える。ほかの絵(方法B)は、値をはさむ2枚を直線で混ぜる。
        /// 軸が複数ある時は、一番大きく動いている軸だけを使う。
        /// </summary>
        public static List<LDRigDataPick> Pick(LDRigDataPart part, IDictionary<string, float> values, IDictionary<string, string> swaps = null)
        {
            var res = new List<LDRigDataPick>(2); var V = part.variants; if (V.Length == 0) return res;
            var front = part.Find("front");        // 無い部品は、当てはまる絵が無ければ何も出さない(答えは空)
            if (swaps != null)
                foreach (var k in SwapKeys)
                {
                    string n; if (!swaps.TryGetValue(k, out n)) continue;
                    foreach (var v in V) if (v.swapName != "" && v.swapName == n) return One(res, v);
                }
            var axes = new List<string>();
            foreach (var v in V) foreach (var a in v.at) if (!axes.Contains(a.param)) axes.Add(a.param);
            axes.Sort(string.CompareOrdinal);
            string ax = null; double x = 0;
            foreach (var a in axes) { float q; double t = values != null && values.TryGetValue(a, out q) ? q : 0; if (ax == null || Math.Abs(t) > Math.Abs(x) + 1e-9) { ax = a; x = t; } }
            if (ax == null || Math.Abs(x) < 1e-9) return One(res, front);
            bool sw = false; LDRigDataVariant on = null;
            foreach (var v in V)
            {
                if (v.at.Length != 1 || v.at[0].param != ax || !v.hasFrom) continue;
                sw = true;
                if (v.from * x > 0 && Math.Abs(x) >= Math.Abs(v.from) && (on == null || Math.Abs(v.from) > Math.Abs(on.from))) on = v;
            }
            if (sw) return One(res, on ?? front);
            var pts = new List<KeyValuePair<double, LDRigDataVariant>>(); if (front != null) pts.Add(new KeyValuePair<double, LDRigDataVariant>(0, front));
            foreach (var v in V) if (v.at.Length == 1 && v.at[0].param == ax) pts.Add(new KeyValuePair<double, LDRigDataVariant>(v.at[0].value, v));
            pts.Sort((p, q) => { int c = p.Key.CompareTo(q.Key); return c != 0 ? c : string.CompareOrdinal(p.Value.key, q.Value.key); });
            if (pts.Count == 0) return One(res, front);
            if (x <= pts[0].Key) return One(res, pts[0].Value);
            if (x >= pts[pts.Count - 1].Key) return One(res, pts[pts.Count - 1].Value);
            for (int i = 0; i + 1 < pts.Count; i++)
            {
                double a = pts[i].Key, b = pts[i + 1].Key; if (x < a || x > b) continue;
                double t = b > a ? (x - a) / (b - a) : 0;
                if (1 - t > 1e-9) res.Add(new LDRigDataPick { variant = pts[i].Value, weight = (float)(1 - t) });
                if (t > 1e-9) res.Add(new LDRigDataPick { variant = pts[i + 1].Value, weight = (float)t });
                return res;
            }
            return One(res, front);
        }
        public static readonly string[] SwapKeys = { "hand", "mouth" };
        static List<LDRigDataPick> One(List<LDRigDataPick> r, LDRigDataVariant v) { if (v != null) r.Add(new LDRigDataPick { variant = v, weight = 1f }); return r; }

        // ================================================================ JSON の読み取り
        static readonly Dictionary<string, object> Empty = new Dictionary<string, object>();
        static float N(object o) { return (float)(double)o; }
        static object Get(Dictionary<string, object> o, string k) { object v; return o.TryGetValue(k, out v) ? v : null; }
        static Dictionary<string, object> Obj(Dictionary<string, object> o, string k) { return Get(o, k) as Dictionary<string, object> ?? Empty; }
        static List<object> List(Dictionary<string, object> o, string k) { return Get(o, k) as List<object> ?? new List<object>(); }
        static string Str(Dictionary<string, object> o, string k) { return Get(o, k) as string ?? ""; }
        static float Num(Dictionary<string, object> o, string k) { var v = Get(o, k); return v is double ? (float)(double)v : 0f; }
        static bool Flag(Dictionary<string, object> o, string k) { var v = Get(o, k); return v is bool && (bool)v; }
        static Vector2 Pt(Dictionary<string, object> o, string k) { var l = List(o, k); return l.Count == 2 ? new Vector2(N(l[0]), N(l[1])) : new Vector2(0, 0); }
        static string[] Strs(Dictionary<string, object> o, string k) { var l = List(o, k); var r = new string[l.Count]; for (int i = 0; i < r.Length; i++) r[i] = l[i] as string ?? ""; return r; }
        static T[] Map<T>(Dictionary<string, object> o, string k, Func<Dictionary<string, object>, T> f)
        {
            var l = List(o, k); var r = new T[l.Count];
            for (int i = 0; i < r.Length; i++) r[i] = f((Dictionary<string, object>)l[i]);
            return r;
        }
    }

    /// <summary>小さな JSON の読み取り(Unity の JsonUtility は名前の決まっていない項目を読めないため)。数は double、項目の順は書いてある順</summary>
    public static class LDRigJson
    {
        public static object Parse(string s)
        {
            int i = 0; if (s.Length > 0 && s[0] == '\uFEFF') i = 1;
            var v = Value(s, ref i); Space(s, ref i);
            if (i != s.Length) throw Bad(i); return v;
        }
        static FormatException Bad(int i) { return new FormatException("JSON の " + i + " 文字目が読めません"); }
        static void Space(string s, ref int i) { while (i < s.Length && (s[i] == ' ' || s[i] == '\n' || s[i] == '\r' || s[i] == '\t')) i++; }
        static object Value(string s, ref int i)
        {
            Space(s, ref i); if (i >= s.Length) throw Bad(i);
            char c = s[i];
            if (c == '{')
            {
                var d = new Dictionary<string, object>(); i++; Space(s, ref i);
                if (i < s.Length && s[i] == '}') { i++; return d; }
                while (true)
                {
                    Space(s, ref i); string k = Text(s, ref i); Space(s, ref i);
                    if (i >= s.Length || s[i] != ':') throw Bad(i);
                    i++; d[k] = Value(s, ref i); Space(s, ref i);
                    if (i >= s.Length) throw Bad(i);
                    if (s[i] == ',') { i++; continue; }
                    if (s[i] == '}') { i++; return d; }
                    throw Bad(i);
                }
            }
            if (c == '[')
            {
                var l = new List<object>(); i++; Space(s, ref i);
                if (i < s.Length && s[i] == ']') { i++; return l; }
                while (true)
                {
                    l.Add(Value(s, ref i)); Space(s, ref i);
                    if (i >= s.Length) throw Bad(i);
                    if (s[i] == ',') { i++; continue; }
                    if (s[i] == ']') { i++; return l; }
                    throw Bad(i);
                }
            }
            if (c == '"') return Text(s, ref i);
            if (Word(s, ref i, "true")) return true;
            if (Word(s, ref i, "false")) return false;
            if (Word(s, ref i, "null")) return null;
            int j = i; while (j < s.Length && "+-0123456789.eE".IndexOf(s[j]) >= 0) j++;
            double n; if (j == i || !double.TryParse(s.Substring(i, j - i), NumberStyles.Float, CultureInfo.InvariantCulture, out n)) throw Bad(i);
            i = j; return n;
        }
        static bool Word(string s, ref int i, string w) { if (string.CompareOrdinal(s, i, w, 0, w.Length) != 0) return false; i += w.Length; return true; }
        static string Text(string s, ref int i)
        {
            if (i >= s.Length || s[i] != '"') throw Bad(i);
            var b = new StringBuilder(); i++;
            while (i < s.Length && s[i] != '"')
            {
                char c = s[i++]; if (c != '\\') { b.Append(c); continue; }
                if (i >= s.Length) throw Bad(i);
                c = s[i++];
                if (c == 'u')
                {
                    int h; if (i + 4 > s.Length || !int.TryParse(s.Substring(i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out h)) throw Bad(i);
                    b.Append((char)h); i += 4;
                }
                else b.Append(c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c == 'b' ? '\b' : c == 'f' ? '\f' : c);
            }
            if (i >= s.Length) throw Bad(i);
            i++; return b.ToString();
        }
    }
}
