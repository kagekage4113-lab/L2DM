// 言葉で足した動き: AI(GPT・Gemini・Claude など)が書いた小さなファイルを、名前で呼べる動きにする。
//   置き場所: StreamingAssets/LDMotions/<名前>.json。1つ1ファイル。置けば LDRigPlayer.SetEmotion("うなずく") や LDActor.Play("うなずく") で呼べる。
//   中身は録画した演技(LDPerformance)と同じ「時刻と値」の点。数字は角度と 0〜1 だけなので、どのキャラでも同じファイルが使える。書き方: docs/使い方/9_言葉で動きを足す.md
//   録画と違う所:
//     1. 点の間を、止まらないなめらかな線でつなぐ(山と谷で一度止まり、途中の点では止まらない)。点を通り過ぎてふくらまない
//     2. 目 → 顔の向き → 首の傾き → 体 の順に、少しずつ遅らせる(stagger)。全部が同時に動く人形のようには見せない
//     3. 使っている数字だけを動かす。うなずいている間も、まばたき・声の口パク・マウスを追う目は、そのまま続く
//     4. 姿勢(腕)・表情・跳ねる・ほおの赤み を、名前と強さだけ一緒に呼べる。腕の曲げ方はここでは決めない
//   点検: python ld/motion.py(ここにある読み込みの点検とは別に書いてあり、もっと細かい)
//
// 点の間のつなぎ方(単調な3次の線、くり返しは始めと終わりの速さもそろえる)と、「動きの定義 → 点検 → 再生」の分け方は、次のプログラムの tools/gen_motions.py・tools/validate_motions.py を参考に、C# で書き直した物です。
//   live2d-add-motion-sample-web-ui  Copyright (c) 2026 Yuki Shindo  MIT License
//   全文: unity_test/Assets/StreamingAssets/LDCamera/web/LICENSE
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace Openeko
{
    [Serializable]
    public class LDWordMotion : LDPerformance
    {
        public string[] keys = new string[0];   // 別の呼び名
        public string about = "";               // どんな動きか
        public float fadeIn = .12f, fadeOut = .3f;
        public float stagger = 1f;              // 目・頭・体のずれ(1 が標準、0 で同時)
        public string pose = "";                // 一緒に呼ぶ姿勢(腕)
        public string expression = ""; public float expressionStrength = 1f, expressionFrom, expressionTo;   // 一緒に出す表情と、その時間(終わりが 0 なら最後まで)
        public bool idle;                       // 何もしていない時に、自分から時々してよい動き(LDIdle が選ぶ)
        public float blush;                     // ほおを染める濃さ(0〜1)
        public int hops; public float hopHeight = 1f, hopAt;   // 跳ねる回数・高さ・始める時刻

        /// <summary>どの数字を動かすか。ほかの動きは止めない。</summary>
        public const int Head = 1, Eyes = 2, Gaze = 4, Mouth = 8, Lids = 16, All = 31;   // Lids: 目を閉じる動き。自動のまばたきを止める
        public int Uses { get; private set; }

        // 目が先、体が後。LDFaceValues の並びの、遅れる時間(秒)
        static readonly float[] Late = { .07f, .07f, .11f, .2f, .14f, .2f, .03f, .03f, 0f, 0f, .04f, .04f, .02f, .03f };
        /// <summary>数字ごとの遅れ(秒)。</summary>
        public static float Lag(int i) { return Late[i]; }
        float[][] slope; float tail;
        /// <summary>一番遅れる所まで入れた長さ(秒)。くり返す動きでは、1周の長さ。</summary>
        public float Total(float more) { return duration + (loop ? 0f : tail * stagger * more); }

        public override string Check()
        {
            string bad = base.Check(); if (bad != null) return bad; slope = new float[lines.Length][]; tail = 0f; Uses = 0; bool any = false;
            for (int i = 0; i < lines.Length; i++)
            {
                int c = At(i); if (c < 0) return "「" + (lines[i] != null ? lines[i].id : "") + "」という数字はありません"; var l = lines[i]; any = true;
                for (int k = 1; k < l.t.Length; k++) if (l.t[k] <= l.t[k - 1]) return l.id + " の時刻が、前から後ろへ並んでいません";
                if (loop && Mathf.Abs(l.v[0] - l.v[l.v.Length - 1]) > 1e-3f) return l.id + " は、くり返すのに始めと終わりの値が違います";
                if (c == LDFaceValues.EyeL || c == LDFaceValues.EyeR) foreach (var x in l.v) if (x <= .3f) Uses |= Lids;
                slope[i] = Slopes(l.t, l.v, loop); tail = Mathf.Max(tail, Late[c]);
                Uses |= c <= LDFaceValues.BodyZ ? Head : c <= LDFaceValues.EyeR || c >= LDFaceValues.BrowY ? Eyes : c <= LDFaceValues.GazeY ? Gaze : Mouth;
            }
            return any ? null : "動きが入っていません";
        }

        /// <summary>点ごとの傾き。山・谷・止まっている所では 0、途中の点では両どなりの間の速さ(点の間の値をはみ出さない)。くり返しは、始めと終わりをそろえる。</summary>
        public static float[] Slopes(float[] t, float[] v, bool loop)
        {
            int n = t.Length; var m = new float[n]; if (n < 2) return m; var h = new float[n - 1]; var d = new float[n - 1];
            for (int i = 0; i < n - 1; i++) { h[i] = Mathf.Max(1e-5f, t[i + 1] - t[i]); d[i] = (v[i + 1] - v[i]) / h[i]; }
            for (int i = 1; i < n - 1; i++) m[i] = Between(h[i - 1], d[i - 1], h[i], d[i]); if (loop) m[0] = m[n - 1] = Between(h[n - 2], d[n - 2], h[0], d[0]); return m;
        }
        static float Between(float ha, float da, float hb, float db) { if (da * db <= 0f) return 0f; float a = 2f * hb + ha, b = hb + 2f * ha; return (a + b) / (a / da + b / db); }

        float Read(int i, float s)
        {
            var l = lines[i]; var m = slope[i]; int n = l.t.Length; if (s <= l.t[0]) return l.v[0]; if (s >= l.t[n - 1]) return l.v[n - 1];
            int a = 0, b = n - 1; while (b - a > 1) { int q = (a + b) / 2; if (l.t[q] <= s) a = q; else b = q; }
            float h = l.t[b] - l.t[a], u = (s - l.t[a]) / h, w = 1f - u; return l.v[a] * (1f + 2f * u) * w * w + l.v[b] * u * u * (3f - 2f * u) + h * u * w * (m[a] * w - m[b] * u);
        }

        /// <summary>始めてから time 秒の値。more: ずれの大きさ(Inspector)。</summary>
        public float Sample(float time, float more, float[] o, out bool done)
        {
            LDFaceValues.Reset(o); done = false; if (slope == null && Check() != null) { done = true; return 0f; }
            float late = stagger * more, total = duration + tail * late; if (!loop && time >= total) { done = true; return 0f; }
            for (int i = 0; i < lines.Length; i++) { int c = At(i); float s = time - Late[c] * late; if (loop) s = Mathf.Repeat(s, duration); o[c] = LDFaceValues.Clean(c, Read(i, s)); }
            float w = fadeIn > 0f ? Mathf.Clamp01(time / fadeIn) : 1f; if (!loop && fadeOut > 0f) w = Mathf.Min(w, Mathf.Clamp01((total - time) / fadeOut)); return w * w * (3f - 2f * w);
        }

        /// <summary>この時刻に、一緒に呼ぶ表情を出しているか。</summary>
        public bool Shows(float time) { float s = loop ? 0f : time; return expression != "" && (loop || s >= expressionFrom && s < (expressionTo > expressionFrom ? expressionTo : duration)); }

        public bool Matches(string key)
        {
            key = (key ?? "").Trim(); if (key == "") return false; if (string.Equals(name.Trim(), key, StringComparison.OrdinalIgnoreCase)) return true;
            if (keys != null) foreach (var k in keys) if (string.Equals((k ?? "").Trim(), key, StringComparison.OrdinalIgnoreCase)) return true; return false;
        }
    }

    /// <summary>フォルダの中の動きの一覧。ファイルが足されたり直されたりしたら、読み直す。</summary>
    public sealed class LDWordMotionList
    {
        public readonly List<LDWordMotion> Items = new List<LDWordMotion>();
        /// <summary>使えなかったファイルと、その理由。</summary>
        public readonly List<string> Bad = new List<string>();
        string stamp = null;

        static string Stamp(string dir)
        {
            if (!Directory.Exists(dir)) return ""; var b = new System.Text.StringBuilder(); var f = Directory.GetFiles(dir, "*.json"); Array.Sort(f, StringComparer.Ordinal); foreach (var p in f) b.Append(p).Append(File.GetLastWriteTimeUtc(p).Ticks).Append('|'); return b.ToString();
        }
        /// <summary>前に読んだ時から変わっていれば、読み直して true。</summary>
        public bool Refresh(string dir)
        {
            string now; try { now = Stamp(dir); } catch (IOException) { return false; } if (now == stamp) return false; stamp = now; Items.Clear(); Bad.Clear(); if (now == "") return true;
            var files = Directory.GetFiles(dir, "*.json"); Array.Sort(files, StringComparer.Ordinal);
            foreach (var f in files)
            {
                LDWordMotion m = null; string why; try { m = JsonUtility.FromJson<LDWordMotion>(File.ReadAllText(f)); why = m == null ? "読めません" : m.Check(); } catch (Exception e) { why = "JSON の形が違います(" + e.Message + ")"; }
                if (why == null) { var same = Find(m.name); if (same == null && m.keys != null) foreach (var k in m.keys) if (same == null) same = Find(k); if (same != null) why = "「" + same.name + "」と名前か呼び名が同じです"; }
                if (why == null) Items.Add(m); else Bad.Add(Path.GetFileName(f) + ": " + why);
            }
            return true;
        }
        public LDWordMotion Find(string key) { foreach (var m in Items) if (m.Matches(key)) return m; return null; }
    }
}
