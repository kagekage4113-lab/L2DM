// 黒目の1枚絵を、再生した時に「光を消した黒目」と「光」に分け、瞳孔の場所を測る(対光反射・キャッチライト用。LDEyes が使う)。
//   元の絵のファイルは書き換えない。どのキャラも同じ決まりで、絵の明るさと形だけから決める:
//     光   … 黒目の中の、明るくて色の薄いかたまり。いちばん大きい物と、その近く・同じ高さの物を「光」とし、反対側の小さな照り返しは黒目の絵に残す
//     埋め … 光を消した所は、左右と上下のまわりの色で埋める(目を作る画面 ld/ui/eyemaker/core.js の eraseHighlights と同じ考え)
//     瞳孔 … 黒目の中ほどで、ふちの内側が外側より暗い楕円のうち、いちばんはっきりした物
//   分けた2枚を重ねると、元の絵に戻る(差は 1/255 くらい)。見つからない絵では、その動きだけをしない(Note に出す)。
using System;
using System.Collections.Generic;
using UnityEngine;

namespace OpenekoLD
{
    public sealed class LDIrisArt
    {
        public int w, h; public Color32[] iris, light;          // 絵の並びは Texture2D と同じ(下の行から)。light の色は、濃さを掛けてある
        public bool hasLight, hasPupil;
        public float width, height;                              // 黒目の大きさ(px)
        public Vector2 center;                                   // 黒目の真ん中(px、左上が原点、下が +)
        public Vector2 pupil, pupilSize; public float outer;     // 瞳孔の真ん中と半径(px)。outer: 瞳孔の半径を1とした時、絵を伸び縮みさせる外側の端
        public Vector2 lightAt;                                  // 光の真ん中(px)
        public readonly float[] reach = new float[Dirs];         // 光が黒目の外へ切れずに動ける長さ(px)。向きは 0 = 右、下まわり
        public const int Dirs = 16;
        string empty = "";
        /// <summary>この絵でできない動き(無ければ空)。</summary>
        public string Note { get { return empty != "" ? empty : (hasLight ? "" : "黒目の光が見つかりません。") + (hasPupil ? "" : "瞳孔が見つかりません。"); } }

        // ---------------------------------------------------------------- 色(OKLab。core.js の lab と同じ)
        static double Lin(double c) { return c <= .04045 ? c / 12.92 : Math.Pow((c + .055) / 1.055, 2.4); }
        static double Enc(double c) { return c <= .0031308 ? c * 12.92 : 1.055 * Math.Pow(c, 1 / 2.4) - .055; }
        static void Lab(float[] p, int i, out float L, out float C)
        {
            double r = Lin(p[i]), g = Lin(p[i + 1]), b = Lin(p[i + 2]); double l = Cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b), s = Cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
            L = (float)(.2104542553 * l + .793617785 * m - .0040720468 * s); double A = 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, B = .0259040371 * l + .7827717662 * m - .808675766 * s; C = (float)Math.Sqrt(A * A + B * B);
        }
        static double Cbrt(double x) { return x <= 0 ? 0 : Math.Pow(x, 1.0 / 3); }

        // ---------------------------------------------------------------- 分ける
        /// <summary>px: GetPixels32 の並び。linear: プロジェクトの色の計算がリニアか(重ねる計算を、画面で重なる時と合わせる)。</summary>
        public static LDIrisArt Split(Color32[] px, int w, int h, bool linear)
        {
            var o = new LDIrisArt { w = w, h = h, iris = (Color32[])px.Clone(), light = new Color32[w * h] };
            var c = new float[w * h * 4];                        // 左上が原点の並びに直す
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var q = px[(h - 1 - y) * w + x]; int i = (y * w + x) * 4; c[i] = q.r / 255f; c[i + 1] = q.g / 255f; c[i + 2] = q.b / 255f; c[i + 3] = q.a / 255f; }
            int x0 = w, x1 = -1, y0 = h, y1 = -1, count = 0; for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) if (c[(y * w + x) * 4 + 3] > .5f) { x0 = Math.Min(x0, x); x1 = Math.Max(x1, x); y0 = Math.Min(y0, y); y1 = Math.Max(y1, y); count++; }
            if (count < 40) { o.empty = "黒目の絵が空です。"; return o; }
            o.width = x1 - x0 + 1; o.height = y1 - y0 + 1; o.center = new Vector2((x0 + x1 + 1) * .5f, (y0 + y1 + 1) * .5f);
            var L = new float[w * h]; var C = new float[w * h]; for (int i = 0; i < w * h; i++) if (c[i * 4 + 3] > .5f) Lab(c, i * 4, out L[i], out C[i]);
            o.FindLight(c, L, C, count, linear); o.Measure();
            return o;
        }

        bool Inside(float x, float y, float k) { float u = (x - center.x) / (width * .5f), v = (y - center.y) / (height * .5f); return u * u + v * v <= k * k; }

        void FindLight(float[] c, float[] L, float[] C, int count, bool linear)
        {
            int n = w * h; var mark = new int[n]; var blobs = new List<List<int>>(); var todo = new Stack<int>();
            for (int i = 0; i < n; i++) if (c[i * 4 + 3] > .5f && L[i] > .8f && C[i] < .075f && Inside(i % w + .5f, i / w + .5f, 1.02f)) mark[i] = -1;
            for (int i = 0; i < n; i++)
            {
                if (mark[i] != -1) continue; var b = new List<int>(); todo.Push(i); mark[i] = blobs.Count + 1;
                while (todo.Count > 0) { int p = todo.Pop(); b.Add(p); int X = p % w, Y = p / w; for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) { int a = X + dx, e = Y + dy; if (a < 0 || e < 0 || a >= w || e >= h) continue; int q = e * w + a; if (mark[q] == -1) { mark[q] = blobs.Count + 1; todo.Push(q); } } }
                blobs.Add(b);
            }
            Func<List<int>, Vector2> mid = b => { float X = 0, Y = 0; foreach (int p in b) { X += p % w + .5f; Y += p / w + .5f; } return new Vector2(X / b.Count, Y / b.Count); };
            List<int> main = null; foreach (var b in blobs) { var m = mid(b); if (b.Count > count * .22f || m.y > center.y + height * .12f) continue; if (main == null || b.Count > main.Count) main = b; }   // 上半分にある、大きすぎないかたまり
            if (main == null || main.Count < Math.Max(2, count * .004f)) return;
            var at = mid(main); var keep = new bool[n];
            foreach (var b in blobs) { var m = mid(b); if (b == main || b.Count <= count * .22f && m.y < center.y + height * .12f && ((m - at).magnitude < width * .34f || b.Count > main.Count * .25f)) foreach (int p in b) keep[p] = true; }
            // ふちの半透明の所まで広げて消す
            var wide = (bool[])keep.Clone(); for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) if (Near(keep, x, y)) wide[y * w + x] = true;
            var b0 = Fill(c, wide); var ring = (bool[])wide.Clone(); bool more = false;
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { int p = y * w + x; if (wide[p] || !Near(wide, x, y) || c[p * 4 + 3] <= .5f) continue; float l, k; Lab(b0, p * 4, out l, out k); int side = Darkest(L, c, wide, x, y); if (side >= 0 && L[p] > L[side] + .07f) { ring[p] = true; more = true; } }
            if (more) { wide = ring; b0 = Fill(c, wide); }
            float gain = 0, peak = 0; foreach (int p in main) { float l, k; Lab(b0, p * 4, out l, out k); gain += L[p] - l; peak = Math.Max(peak, L[p]); } if (gain < main.Count * .25f || peak < .9f) return;   // もともと白っぽい黒目の模様は、光と見なさない
            // 光 = 元の絵 - 埋めた黒目。重ねると元の絵に戻る濃さと色を解く
            float hr = 0, hg = 0, hb = 0; foreach (int p in main) { hr = Math.Max(hr, c[p * 4]); hg = Math.Max(hg, c[p * 4 + 1]); hb = Math.Max(hb, c[p * 4 + 2]); } var white = new[] { D(hr, linear), D(hg, linear), D(hb, linear) };
            float sum = 0; var lit = new float[n];
            for (int p = 0; p < n; p++)
            {
                if (!wide[p] || c[p * 4 + 3] < .02f) continue; int row = (h - 1 - p / w) * w + p % w; var of = new double[3]; var bf = new double[3]; double up = 0, dn = 1e-9, a = 0;
                for (int k = 0; k < 3; k++) { of[k] = D(c[p * 4 + k], linear); bf[k] = D(Math.Round(b0[p * 4 + k] * 255) / 255, linear); up += (of[k] - bf[k]) * (white[k] - bf[k]); dn += (white[k] - bf[k]) * (white[k] - bf[k]); }
                a = Math.Max(0, Math.Min(1, up / dn)); for (int k = 0; k < 3; k++) { double d = of[k] - bf[k]; a = Math.Max(a, d > 0 ? d / Math.Max(1e-6, 1 - bf[k]) : -d / Math.Max(1e-6, bf[k])); }
                a = Math.Min(1, Math.Ceiling(a * 255 - 1e-4) / 255); iris[row] = new Color32(B(b0[p * 4]), B(b0[p * 4 + 1]), B(b0[p * 4 + 2]), iris[row].a); if (a <= 0) continue;
                var q = new byte[3]; for (int k = 0; k < 3; k++) q[k] = B((float)E(Math.Max(0, Math.Min(1, of[k] - bf[k] * (1 - a))), linear)); light[row] = new Color32(q[0], q[1], q[2], (byte)Math.Round(a * 255)); lit[p] = (float)a * c[p * 4 + 3]; sum += lit[p];
            }
            float mx = 0, my = 0; for (int p = 0; p < n; p++) { mx += lit[p] * (p % w + .5f); my += lit[p] * (p / w + .5f); } if (sum < 1f) return; lightAt = new Vector2(mx / sum, my / sum); hasLight = true;
            // どこまで動かすと、光が黒目の外へ切れるか
            for (int d = 0; d < Dirs; d++)
            {
                float ux = Mathf.Cos(d * Mathf.PI * 2f / Dirs), uy = Mathf.Sin(d * Mathf.PI * 2f / Dirs), first = Kept(c, lit, 0, 0), far = 0f;
                for (float r = .5f; r <= width; r += .5f) { if (Kept(c, lit, ux * r, uy * r) < first * .8f) break; far = r; } reach[d] = far;
            }
        }
        static byte B(float v) { return (byte)Math.Max(0, Math.Min(255, Math.Round(v * 255))); }
        static double D(double v, bool linear) { return linear ? Lin(v) : v; }
        static double E(double v, bool linear) { return linear ? Enc(v) : v; }
        bool Near(bool[] m, int x, int y) { for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) { int a = x + dx, b = y + dy; if (a >= 0 && b >= 0 && a < w && b < h && m[b * w + a]) return true; } return false; }
        int Darkest(float[] L, float[] c, bool[] m, int x, int y) { int best = -1; for (int dy = -2; dy <= 2; dy++) for (int dx = -2; dx <= 2; dx++) { int a = x + dx, b = y + dy; if (a < 0 || b < 0 || a >= w || b >= h) continue; int q = b * w + a; if (m[q] || c[q * 4 + 3] < .9f || Near(m, a, b)) continue; if (best < 0 || L[q] > L[best]) best = q; } return best; }   // 光からひとつ離れた所の、いちばん明るい色(ふつうの黒目の色)
        float Kept(float[] c, float[] lit, float dx, float dy) { float s = 0; for (int p = 0; p < w * h; p++) if (lit[p] > 0) { float x = p % w + .5f + dx, y = p / w + .5f + dy; int X = (int)x, Y = (int)y; if (X >= 0 && Y >= 0 && X < w && Y < h && c[(Y * w + X) * 4 + 3] > .5f && Inside(x, y, .98f)) s += lit[p]; } return s; }

        float[] Fill(float[] c, bool[] m)
        {
            var o = (float[])c.Clone(); int[] X = { 1, -1, 0, 0 }, Y = { 0, 0, 1, -1 }; float[] K = { 1f, 1f, .5f, .5f };
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
            {
                int p = y * w + x; if (!m[p]) continue; float r = 0, g = 0, b = 0, s = 0;
                for (int k = 0; k < 4; k++) for (int t = 1; t < 60; t++) { int a = x + X[k] * t, e = y + Y[k] * t; if (a < 0 || e < 0 || a >= w || e >= h) break; int q = e * w + a; if (c[q * 4 + 3] < .9f) break; if (m[q]) continue; float z = K[k] / t; r += c[q * 4] * z; g += c[q * 4 + 1] * z; b += c[q * 4 + 2] * z; s += z; break; }
                if (s > 0) { o[p * 4] = r / s; o[p * 4 + 1] = g / s; o[p * 4 + 2] = b / s; }
            }
            return o;
        }

        // ---------------------------------------------------------------- 瞳孔
        void Measure()
        {
            // 光を消した黒目の明るさ(少しぼかす)
            var l = new float[w * h]; for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var q = iris[(h - 1 - y) * w + x]; l[y * w + x] = (.3f * q.r + .59f * q.g + .11f * q.b) / 255f; }
            var s = (float[])l.Clone(); for (int y = 1; y < h - 1; y++) for (int x = 1; x < w - 1; x++) { float a = 0; for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) a += l[(y + dy) * w + x + dx] * (dx == 0 ? 2 : 1) * (dy == 0 ? 2 : 1); s[y * w + x] = a / 16; }
            Func<float, float, float> at = (x, y) => { x -= .5f; y -= .5f; int X = Mathf.Clamp(Mathf.FloorToInt(x), 0, w - 2), Y = Mathf.Clamp(Mathf.FloorToInt(y), 0, h - 2); float u = Mathf.Clamp01(x - X), v = Mathf.Clamp01(y - Y); return Mathf.Lerp(Mathf.Lerp(s[Y * w + X], s[Y * w + X + 1], u), Mathf.Lerp(s[(Y + 1) * w + X], s[(Y + 1) * w + X + 1], u), v); };
            float gap = Math.Max(1f, width * .05f); score = new float[NS * NA * NV * NU];
            for (int a = 0; a < NS; a++) for (int b = 0; b < NA; b++) { float Ry = RY(a) * height, Rx = Ry * Asp(b); if (Rx < width * .09f || Rx > width * .34f) continue;
                for (int e = 0; e < NV; e++) for (int f = 0; f < NU; f++)
                {
                    float u = U(f), v = V(e), X = center.x + u * width, Y = center.y + v * height, sum = 0; int plus = 0;
                    for (int i = 0; i < A; i++) { float d = at(X + Cs[i] * (Rx + gap), Y + Sn[i] * (Ry + gap)) - at(X + Cs[i] * (Rx - gap), Y + Sn[i] * (Ry - gap)); if (d > .01f) plus++; sum += Math.Min(d, .3f); }
                    if (plus >= A * .6f) score[((a * NA + b) * NV + e) * NU + f] = sum / A * (plus / (float)A) * (1f - .6f * (Math.Abs(u) + Math.Abs(v))) * (.55f + RY(a));
                } }
        }
        const int A = 24, NS = 11, NA = 6, NV = 17, NU = 17; static readonly float[] Cs = Ring(0), Sn = Ring(1); float[] score;
        static float[] Ring(int k) { var o = new float[A]; for (int i = 0; i < A; i++) o[i] = (float)(k == 0 ? Math.Cos(i * Math.PI * 2 / A) : Math.Sin(i * Math.PI * 2 / A)); return o; }
        static float RY(int i) { return .13f + .02f * i; } static float Asp(int i) { return .55f + .1f * i; } static float V(int i) { return -.2f + .02f * i; } static float U(int i) { return -.16f + .02f * i; }

        /// <summary>左右の目で同じ大きさの瞳孔を選ぶ(片方だけで測ると、上のまぶたの影などで、片目だけ違う大きさになることがある)。</summary>
        public static void Pair(LDIrisArt a, LDIrisArt b)
        {
            if (a == null || b == null || a.score == null || b.score == null) { Alone(a); Alone(b); return; }
            float best = 0f; int s0 = 0, pa = 0, pb = 0;
            for (int s = 0; s < NS * NA; s++) for (int e = 0; e < NV; e++) for (int f = 0; f < NU; f++)
            {
                int i = (s * NV + e) * NU + f; float x = a.score[i]; if (x <= 0) continue;
                for (int de = -1; de <= 1; de++) for (int df = -3; df <= 3; df++) { int e2 = e + de, f2 = NU - 1 - f + df; if (e2 < 0 || f2 < 0 || e2 >= NV || f2 >= NU) continue; int k = (s * NV + e2) * NU + f2; float y = b.score[k]; if (y <= 0) continue; float q = Math.Min(x, y) + .5f * (x + y); if (q > best) { best = q; s0 = s; pa = i; pb = k; } }
            }
            if (best < 2f * Least) return; a.Take(s0, pa); b.Take(s0, pb);
        }
        const float Least = .012f;
        static void Alone(LDIrisArt o) { if (o == null || o.score == null) return; int k = 0; for (int i = 1; i < o.score.Length; i++) if (o.score[i] > o.score[k]) k = i; if (o.score[k] >= Least) o.Take(k / (NV * NU), k); }
        void Take(int s, int i)
        {
            hasPupil = true; float ry = RY(s / NA) * height; pupilSize = new Vector2(ry * Asp(s % NA), ry); pupil = new Vector2(center.x + U(i % NU) * width, center.y + V(i / NU % NV) * height);
            outer = 99f; for (int k = 0; k < A; k++) for (float r = 1f; r < outer; r += .05f) if (!Inside(pupil.x + Cs[k] * pupilSize.x * r, pupil.y + Sn[k] * pupilSize.y * r, .86f)) { outer = r; break; } outer = Math.Max(1.3f, outer);
        }

        /// <summary>光がその向き(px、下が +)へ、黒目の外へ切れずに動ける長さ(px)。</summary>
        public float Reach(Vector2 to) { if (!hasLight) return 0f; float a = Mathf.Atan2(to.y, to.x) / (Mathf.PI * 2f) * Dirs; if (a < 0) a += Dirs; int i = Mathf.FloorToInt(a) % Dirs; return Mathf.Lerp(reach[i], reach[(i + 1) % Dirs], a - Mathf.Floor(a)); }
        /// <summary>want だけ動かしたい光を、reach の手前から少しずつ効きを弱めて止める。</summary>
        public static Vector2 Hold(Vector2 want, float reach) { float m = want.magnitude; return m < 1e-4f || reach <= .01f ? Vector2.zero : want / m * (reach * (float)Math.Tanh(m / reach)); }

        // ---------------------------------------------------------------- 絵を読む
        static readonly Dictionary<Texture2D, LDIrisArt> known = new Dictionary<Texture2D, LDIrisArt>();
        public static LDIrisArt Of(Texture2D src)
        {
            if (src == null) return null; LDIrisArt o; if (known.TryGetValue(src, out o)) return o; var px = Read(src); o = px == null || px.Length != src.width * src.height ? null : Split(px, src.width, src.height, QualitySettings.activeColorSpace == ColorSpace.Linear); known[src] = o; return o;
        }
        // 読み書きを許していない絵も、そのまま読めるように、一度描き写してから読む(取り込みの設定は変えない)
        /// <summary>絵の画素(下の行から)。読み書きを許していない絵でもよい。</summary>
        public static Color32[] Pixels(Texture2D src) { var p = src != null ? Read(src) : null; return p != null && p.Length == src.width * src.height ? p : null; }
        static Color32[] Read(Texture2D src)
        {
            if (src.isReadable) return src.GetPixels32();
            var rt = RenderTexture.GetTemporary(src.width, src.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Default); var was = RenderTexture.active; Graphics.Blit(src, rt); RenderTexture.active = rt;
            var t = new Texture2D(src.width, src.height, TextureFormat.RGBA32, false); t.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0); t.Apply(); RenderTexture.active = was; RenderTexture.ReleaseTemporary(rt); var px = t.GetPixels32(); if (Application.isPlaying) UnityEngine.Object.Destroy(t); else UnityEngine.Object.DestroyImmediate(t); return px;
        }
        /// <summary>分けた絵を、シェーダーで読める形にする。</summary>
        public static Texture2D Make(Color32[] px, int w, int h) { var t = new Texture2D(w, h, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, hideFlags = HideFlags.DontSave }; t.SetPixels32(px); t.Apply(false); return t; }
    }
}
