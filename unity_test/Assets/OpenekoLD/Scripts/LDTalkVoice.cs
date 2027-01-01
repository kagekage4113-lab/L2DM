// 声(WAV)を読み、1音ごとに開いて閉じる口の形を作る(LDTalk 用。計算だけで、Unity の物には触らないので、別のスレッドから呼べる)。
//   前の口: 音の大きさだけで開くので、ふつうの大きさの声では、文の間ずっと開いたままになりやすい。
//   今の口: 10ミリ秒ごとの音の大きさを、その声自身の大きさで割り、前後の一番静かな所と一番大きい所の間のどこにいるかを掛ける。1音ごとに開き、次の音の前の谷で閉じる。伸ばす音は開いたまま。
//   考え方と数字(10ミリ秒ごと・20ミリ秒の幅・前後70ミリ秒・0.3)は AITuber OnAir(MIT、(c) 2025 Yuki Shindo)の packages/core/examples/node-newsdesk/src/avatars/mesh/mouth.ts から。条文は LD_claude/Rig/talk/LICENSES.txt。
using System;
using System.Collections.Generic;
using System.Text;

namespace Openeko
{
    public sealed class LDTalkVoice
    {
        /// <summary>1本にまとめた音(-1〜1)</summary>
        public float[] samples = new float[0]; public int rate = 44100;
        /// <summary>口の開き(0〜1)。Hop 秒ごと</summary>
        public float[] open = new float[0];
        public const float Hop = .01f; const float Window = .02f, Span = .07f, Held = .3f;
        public float Seconds { get { return rate > 0 ? samples.Length / (float)rate : 0f; } }

        // ---------------------------------------------------------------- WAV
        /// <summary>WAV(PCM 8・16・24・32ビット、または小数32ビット。何チャンネルでも)を読む。読めなければ null と、その理由。</summary>
        public static LDTalkVoice FromWav(byte[] w, out string why)
        {
            why = "WAV ではありません(mp3 などは、WAV に直してから送ってください)。"; if (w == null || w.Length < 44 || Tag(w, 0) != "RIFF" || Tag(w, 8) != "WAVE") return null;
            int kind = 0, ch = 0, rate = 0, bits = 0, at = -1, size = 0;
            for (long p = 12; p + 8 <= w.Length;)
            {
                int i = (int)p; string id = Tag(w, i); long len = BitConverter.ToUInt32(w, i + 4);
                if (id == "fmt " && i + 24 <= w.Length) { kind = BitConverter.ToUInt16(w, i + 8); ch = BitConverter.ToUInt16(w, i + 10); rate = BitConverter.ToInt32(w, i + 12); bits = BitConverter.ToUInt16(w, i + 22); if (kind == 0xFFFE && len >= 26 && i + 34 <= w.Length) kind = BitConverter.ToUInt16(w, i + 32); }
                else if (id == "data") { at = i + 8; size = (int)(len == 0 || at + len > w.Length ? w.Length - at : len); break; }      // 作りながら送る声は、長さが正しくないことがある
                p += 8 + len + (len & 1);
            }
            bool real = kind == 3 && bits == 32; if (at < 0 || ch < 1 || ch > 8 || rate < 4000 || rate > 384000 || !(real || kind == 1 && (bits == 8 || bits == 16 || bits == 24 || bits == 32))) { why = "使えない形の WAV です(形 " + kind + "、" + bits + "ビット、" + ch + "チャンネル、" + rate + "Hz)。"; return null; }
            int step = bits / 8, n = size / (step * ch); var v = new LDTalkVoice { samples = new float[n], rate = rate };
            for (int i = 0, q = at; i < n; i++)
            {
                double s = 0; for (int c = 0; c < ch; c++, q += step)
                    s += real ? BitConverter.ToSingle(w, q) : step == 1 ? (w[q] - 128) / 128.0 : step == 2 ? BitConverter.ToInt16(w, q) / 32768.0 : step == 3 ? ((w[q] | w[q + 1] << 8 | (sbyte)w[q + 2] << 16)) / 8388608.0 : BitConverter.ToInt32(w, q) / 2147483648.0;
                float x = (float)(s / ch); v.samples[i] = x > 1f ? 1f : x < -1f ? -1f : float.IsNaN(x) ? 0f : x;
            }
            if (n == 0) { why = "音が入っていません。"; return null; } why = ""; v.open = Mouth(v.samples, rate); return v;
        }
        static string Tag(byte[] b, int i) { return i + 4 <= b.Length ? Encoding.ASCII.GetString(b, i, 4) : ""; }

        // ---------------------------------------------------------------- 口の開き
        /// <summary>10ミリ秒ごとの、音の大きさ(RMS)</summary>
        public static float[] Loud(float[] s, int rate)
        {
            int hop = Math.Max(1, (int)Math.Round(rate * Hop)), half = (int)Math.Round(rate * Window / 2), n = (s.Length + hop - 1) / hop; var e = new float[n];
            for (int i = 0; i < n; i++) { int c = i * hop + hop / 2, a = Math.Max(0, c - half), b = Math.Min(s.Length, c + half); double q = 0; for (int k = a; k < b; k++) q += s[k] * s[k]; e[i] = (float)Math.Sqrt(q / Math.Max(1, b - a)); }
            return e;
        }
        /// <summary>10ミリ秒ごとの、口の開き(0〜1)。もとの計算は「その時の大きさ」を2回掛けるので開きが小さくなりやすく、1回は近くの一番大きい所に替えた</summary>
        public static float[] Mouth(float[] s, int rate)
        {
            var e = Loud(s, rate); var open = new float[e.Length]; float peak = 0f; foreach (var x in e) peak = Math.Max(peak, x); if (peak <= 1e-5f) return open;
            var voiced = new List<float>(); foreach (var x in e) if (x > peak * .08f) voiced.Add(x); voiced.Sort();
            float ceil = Math.Max(voiced[(int)(.9f * (voiced.Count - 1))], peak * .2f), floor = ceil * .08f; int span = (int)Math.Round(Span / Hop);
            for (int i = 0; i < e.Length; i++)
            {
                float lo = float.MaxValue, hi = 0f; for (int k = Math.Max(0, i - span); k <= Math.Min(e.Length - 1, i + span); k++) { lo = Math.Min(lo, e[k]); hi = Math.Max(hi, e[k]); }
                float level = Math.Min(1f, Math.Max(0f, (hi - floor) / (ceil - floor))), range = hi - lo;
                float shape = range <= 1e-9f || range < hi * Held ? 1f : Math.Max(0f, (e[i] - lo) / range); open[i] = level * (float)Math.Sqrt(shape);
            }
            return open;
        }
        /// <summary>every 秒ごとに並んだ値の、seconds の所(間はつなぐ。外は 0)</summary>
        public static float At(float[] v, float every, float seconds)
        {
            if (v == null || v.Length == 0 || every <= 0f) return 0f; float x = seconds / every - .5f; if (x <= -1f || x >= v.Length) return 0f;
            int i = (int)Math.Floor(x); float f = x - i, a = i < 0 ? 0f : v[i], b = i + 1 >= v.Length ? 0f : v[i + 1]; return a + (b - a) * f;
        }

        // ---------------------------------------------------------------- かなから母音
        const string Rows = "AIUEO", Kana = "あいうえおかきくけこがぎぐげごさしすせそざじずぜぞたちつてとだぢづでどなにぬねのはひふへほばびぶべぼぱぴぷぺぽまみむめもらりるれろ";
        /// <summary>文の中のかなを、母音の並び(A・I・U・E・O)にする。漢字は読めないので飛ばす。</summary>
        public static string Vowels(string text)
        {
            var b = new StringBuilder(); if (text == null) return "";
            foreach (char c0 in text)
            {
                char c = c0 >= 'ァ' && c0 <= 'ヶ' ? (char)(c0 - 0x60) : c0; int k = Kana.IndexOf(c);
                if (k >= 0) b.Append(Rows[k % 5]); else switch (c)
                {
                    case 'や': case 'わ': b.Append('A'); break; case 'ゆ': case 'ゔ': b.Append('U'); break; case 'よ': case 'を': b.Append('O'); break;
                    case 'ゃ': case 'ぁ': Last(b, 'A'); break; case 'ゅ': case 'ぅ': Last(b, 'U'); break; case 'ょ': case 'ぉ': Last(b, 'O'); break; case 'ぃ': Last(b, 'I'); break; case 'ぇ': Last(b, 'E'); break;
                }
            }
            return b.ToString();
        }
        static void Last(StringBuilder b, char v) { if (b.Length > 0) b[b.Length - 1] = v; else b.Append(v); }

        /// <summary>母音が届かない時に、口が開き直すたびに、文のかなを1つずつ進める(時刻は合わない。「あ」だけで動くよりは自然に見せるための物)。</summary>
        public sealed class Steps
        {
            string list = ""; int at = -1; float low = 0f; bool up;
            public void Start(string text) { list = Vowels(text); at = -1; low = 0f; up = false; }
            public string Next(float open)
            {
                if (!up) { low = Math.Min(low, open); if (open > low + .15f) { up = true; at++; low = open; } } else { low = Math.Max(low, open); if (open < low - .15f || open <= .02f) { up = false; low = open; } }
                return list.Length == 0 || at < 0 ? "A" : list[at % list.Length].ToString();
            }
        }
    }
}
