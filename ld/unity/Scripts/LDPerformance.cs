// 録画した演技(顔と上半身の動き)の入れ物・録画・再生の計算。ファイルの読み書きと呼び出しは LDActor。
//   ファイル(JSON、version 1): 名前・くり返すか・長さ・切り取る範囲・速さと、動いた数字ごとの「時刻と値」の点。点の間はまっすぐつなぐ。
//   見た目ではなく LDFaceValues の数字を残すので、録画した時に踊っていても踊りは入らない。どのキャラでも再生できる。
//
// 30コマ/秒へのそろえ方・点の間引き・最長60秒・切り取りと速さ・なめらかさの考え方は、次のプログラムの web/recorder.js と tools/gen_motions.py・tools/recording_edits.py を参考に、C# で書き直した物です。
//   live2d-add-motion-sample-web-ui  Copyright (c) 2026 Yuki Shindo  MIT License
//   全文: unity_test/Assets/StreamingAssets/LDCamera/web/LICENSE
using System;
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    [Serializable] public class LDPerformanceLine { public string id = ""; public float[] t = new float[0], v = new float[0]; }

    [Serializable]
    public class LDPerformance
    {
        public int version = 1;
        public string name = "", recordedAt = "";
        public bool loop;
        public float duration, trimStart, trimEnd, speed = 1f;
        public float smooth;   // なめらかさ(0 = 録ったまま、1 = 前後5コマの平均)。録った点は変えず、再生する時に掛ける
        public LDPerformanceLine[] lines = new LDPerformanceLine[0];

        public const float MaxSeconds = 60f, Fps = 30f, Ease = .3f;
        int[] at; protected int At(int line) { return at[line]; }   // lines の並び → LDFaceValues の番号

        /// <summary>切り取りと速さを入れた長さ(秒)。</summary>
        public float Length { get { return Mathf.Max(1f / Fps, (End - Start) / Speed); } }
        float Speed { get { return Mathf.Clamp(speed, .25f, 4f); } }
        float Start { get { return Mathf.Clamp(trimStart, 0f, duration); } }
        float End { get { return trimEnd > Start ? Mathf.Min(trimEnd, duration) : duration; } }
        /// <summary>くり返しのつなぎ目に使う長さ(録画の秒)。最後の少しを、始めの少しに溶かす。</summary>
        float Seam { get { return Mathf.Min(.4f * Speed, .3f * (End - Start)); } }

        /// <summary>読んだ物が使えるか。使えなければ理由を返し、使えれば null。</summary>
        public virtual string Check()
        {
            if (version != 1) return "版が違います"; if (string.IsNullOrEmpty(name)) return "名前がありません";
            if (!(duration > 0f) || duration > MaxSeconds + 1f || lines == null || lines.Length == 0) return "動きが入っていません";
            at = new int[lines.Length];
            for (int i = 0; i < lines.Length; i++)
            {
                var l = lines[i]; at[i] = l == null ? -1 : Array.IndexOf(LDFaceValues.Names, l.id); if (at[i] < 0) continue;   // 知らない数字は飛ばす
                if (l.t == null || l.v == null || l.t.Length == 0 || l.t.Length != l.v.Length) return l.id + " の点の数が合いません";
                for (int k = 0; k < l.t.Length; k++) if (float.IsNaN(l.t[k]) || float.IsNaN(l.v[k]) || (k > 0 && l.t[k] < l.t[k - 1])) return l.id + " の点の並びが違います";
            }
            return null;
        }

        static float At(LDPerformanceLine l, float s)
        {
            int n = l.t.Length; if (s <= l.t[0]) return l.v[0]; if (s >= l.t[n - 1]) return l.v[n - 1];
            int a = 0, b = n - 1; while (b - a > 1) { int m = (a + b) / 2; if (l.t[m] <= s) a = m; else b = m; }
            float d = l.t[b] - l.t[a]; return d > 0f ? l.v[a] + (l.v[b] - l.v[a]) * (s - l.t[a]) / d : l.v[b];
        }

        // 30コマ/秒で前後5コマ(合わせて11コマ)の平均へ、smooth の分だけ寄せる。切り取った範囲の外は見ない
        float Read(LDPerformanceLine l, float s)
        {
            float x = At(l, s); if (!(smooth > 0f)) return x; float a = Start, b = End, sum = 0f; int n = 0; for (int k = -5; k <= 5; k++) { float q = s + k / Fps; if (q < a - 1e-4f || q > b + 1e-4f) continue; sum += At(l, q); n++; }
            return n > 0 ? x + (sum / n - x) * Mathf.Clamp01(smooth) : x;
        }

        /// <summary>始めてから time 秒の値を o に書き、強さ(0〜1)を返す。1回だけの動きは始めと終わりをなめらかに出入りさせ、終わったら done。</summary>
        public float Sample(float time, float[] o, out bool done)
        {
            LDFaceValues.Reset(o); done = false; if (at == null && Check() != null) { done = true; return 0f; }
            float a = Start, len = End - a, s = time * Speed, w = 1f, seam = 0f, mix = 1f;
            if (loop) { seam = Seam; float turn = len - seam; s = Mathf.Repeat(s, turn); if (s < seam) mix = Smooth(s / seam); len = turn; }
            else
            {
                if (s >= len) { done = true; return 0f; }
                float ease = Mathf.Min(Ease, .4f * Length); w = Smooth(Mathf.Min(time, Length - time) / ease);
            }
            for (int i = 0; i < lines.Length; i++)
            {
                if (at[i] < 0) continue; float x = Read(lines[i], a + s); if (mix < 1f) x = Mathf.Lerp(Read(lines[i], a + len + s), x, mix); o[at[i]] = LDFaceValues.Clean(at[i], x);
            }
            return w;
        }
        static float Smooth(float t) { t = Mathf.Clamp01(t); return t * t * (3f - 2f * t); }
    }

    /// <summary>毎コマの値をためて、LDPerformance にする。</summary>
    public class LDPerformanceRecorder
    {
        readonly List<float> times = new List<float>(); readonly List<float[]> frames = new List<float[]>();
        public bool Recording { get; private set; }
        public float Seconds { get { return times.Count > 0 ? times[times.Count - 1] : 0f; } }

        public void Begin() { times.Clear(); frames.Clear(); Recording = true; }
        public void Cancel() { times.Clear(); frames.Clear(); Recording = false; }
        /// <summary>1コマ足す。最長(60秒)に着いたら false。</summary>
        public bool Add(float dt, float[] v)
        {
            if (!Recording) return false; float t = times.Count == 0 ? 0f : Seconds + Mathf.Max(0f, dt); if (t > LDPerformance.MaxSeconds) return false;
            times.Add(t); frames.Add((float[])v.Clone()); return true;
        }

        /// <summary>止めて、30コマ/秒にそろえ、点を間引いて返す。1秒に足りなければ null。</summary>
        public LDPerformance End(string name, bool loop, string recordedAt)
        {
            Recording = false; if (frames.Count < 2 || Seconds < 1f) { Cancel(); return null; }
            int n = Mathf.FloorToInt(Seconds * LDPerformance.Fps + 1e-3f) + 1; var p = new LDPerformance { name = name, loop = loop, recordedAt = recordedAt, duration = (n - 1) / LDPerformance.Fps }; p.trimEnd = p.duration;
            var y = new float[LDFaceValues.Count][]; for (int c = 0; c < y.Length; c++) y[c] = new float[n];
            for (int f = 0, k = 0; f < n; f++)
            {
                float t = f / LDPerformance.Fps; while (k < times.Count - 2 && times[k + 1] < t) k++;
                float d = times[k + 1] - times[k], u = d > 0f ? Mathf.Clamp01((t - times[k]) / d) : 0f; for (int c = 0; c < y.Length; c++) y[c][f] = Mathf.Lerp(frames[k][c], frames[k + 1][c], u);
            }
            var lines = new List<LDPerformanceLine>();
            for (int c = 0; c < y.Length; c++)
            {
                float tol = c <= LDFaceValues.BodyZ ? .12f : .012f, most = 0f; foreach (var v in y[c]) most = Mathf.Max(most, Mathf.Abs(v - LDFaceValues.Neutral(c))); if (most <= tol) continue;   // ずっとふつうの数字は残さない
                var keep = new bool[n]; keep[0] = keep[n - 1] = true; Thin(y[c], keep, 0, n - 1, tol);
                var ts = new List<float>(); var vs = new List<float>(); for (int f = 0; f < n; f++) if (keep[f]) { ts.Add(Round(f / LDPerformance.Fps)); vs.Add(Round(y[c][f])); }
                lines.Add(new LDPerformanceLine { id = LDFaceValues.Names[c], t = ts.ToArray(), v = vs.ToArray() });
            }
            Cancel(); p.lines = lines.ToArray(); return p.lines.Length == 0 ? null : p;
        }
        static float Round(float x) { return (float)Math.Round(x, 3); }

        // まっすぐつないだ線からのずれが tol を超える点だけを残す
        static void Thin(float[] y, bool[] keep, int a, int b, float tol)
        {
            var todo = new Stack<Vector2Int>(); todo.Push(new Vector2Int(a, b));
            while (todo.Count > 0)
            {
                var q = todo.Pop(); int at = -1; float far = tol;
                for (int i = q.x + 1; i < q.y; i++) { float d = Mathf.Abs(y[i] - (y[q.x] + (y[q.y] - y[q.x]) * (i - q.x) / (q.y - q.x))); if (d > far) { far = d; at = i; } }
                if (at < 0) continue; keep[at] = true; todo.Push(new Vector2Int(q.x, at)); todo.Push(new Vector2Int(at, q.y));
            }
        }
    }
}
