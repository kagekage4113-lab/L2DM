// 立体のスカート: 1枚のスカートの絵を、腰から下がる筒とみて立体の布で計算し、その動きだけを絵の網へ戻す。
//   前(LDSwayBend・OpenekoCloth・LDMeshCloth)は、絵を平らな板として画面の中だけで振っていた。布がふくらむ・前後へ揺れる・ひねりで広がる、は出なかった。
//   使い方: 何もしなくてよい。再生すると、名前が sway_skirt で始まる部品に自動で付く。数字を変えて残したい時は、スカートの部品に自分で付けて直す。
//   「使う」を切ると、今までの揺れに完全に戻る。
//   決まり(どのキャラも同じ。絵から測るので、キャラごとの設定は無い):
//     1. 絵の左右の縁と裾の線を測り、筒の太さ・長さ・見下ろす角度を決める(Measure)
//     2. 腰の動き(横・上下・傾き)を m と秒に直して、布の計算(LDSkirtCore)へ渡す
//     3. 止まった形からの動きの差だけを絵の網へ足す。止まっている時は、描いた絵のまま。絵が裏返ったり、つぶれたりしないように、となりの列との間隔を保つ(Even)
//     4. 影・裏地(LDSwayFollow)とつまむ道具(LDPoke)は、この布の動きに付いて行く
//   布の考え方の出どころ: 2枚重ね(表の布とチュール)・空気の抵抗・裾の重さ・腰の布が置いていかれない対策は、NeDO でドレスを作った人のメモから。空気の式は Physika。条文は LD_claude/Skirt3D/LICENSES.txt。
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(10000)]   // 体・腰が動いた後、影と裏地(LDSwayFollow 10100)の前
    [DisallowMultipleComponent, RequireComponent(typeof(SpriteRenderer))]
    public sealed class LDSkirt : MonoBehaviour
    {
        [LDLabel("使う(切ると、今までの揺れ)")] public bool use = true;

        [Header("布")]
        [Tooltip("選ぶと、下の「布の細かい数字」がその布の値に入れ替わります。その後、1つずつ直せます。再生中に選んでも効きます。")]
        [LDLabel("布の種類")] public LDCloth cloth = LDCloth.Light;
        [SerializeField, HideInInspector] LDCloth clothWas = LDCloth.Light;
        [LDLabel("布の細かい数字")]
        public LDSkirtFabric fabric = new LDSkirtFabric();

        [Header("動き")]
        [Tooltip("いつも吹いている風です。画面の右へ(横)、見ている人の側へ(前)。0 で無風。布の細かい数字の「そよ風」は、向きの決まらない弱い風です。")]
        [LDLabel("風 横(m/秒。右が正)", -8f, 8f)] public float windSide;
        [LDLabel("風 前後(m/秒。手前が正)", -8f, 8f)] public float windFront;
        [LDLabel("揺れの大きさ(1 = 計算どおり)", 0f, 3f)] public float amount = 1f;
        [Tooltip("体が横へ動く時は、人の腰も少し回ります。回る角度は、動く速さ(m/秒)にこの数を掛けた分です。0 で回しません。")]
        [LDLabel("横へ動く時に腰をひねる角度(速さ 1m/秒 につき度)", 0f, 180f)] public float twist = 45f;
        [LDLabel("腰をひねる角度の上限(度)", 0f, 80f)] public float twistMax = 22f;
        [Tooltip("裾がこれより高く上がらないように、なめらかに止めます。スカートの長さに対する割合です。")]
        [LDLabel("裾が上がってよい高さ(スカートの長さに対する割合)", 0f, .5f)] public float lift = .3f;
        [Tooltip("布は動いた後に、前と少し違うひだで止まります。止まっている間に、この時間をかけて描いた絵とぴったり同じに戻します。")]
        [LDLabel("止まった時に、描いた絵へ戻る時間(秒)", .2f, 5f)] public float calm = 1.2f;
        [Tooltip("布がひだになると、そこの絵は横に細くなります。小さくするほど大きく波打ちますが、柄(丸など)がゆがんで見えます。")]
        [LDLabel("ひだで絵が細くなってよい割合(1 = 変えない)", .3f, 1f)] public float narrow = .62f;
        [LDLabel("ひだの明るさの変わり方(0 = 変えない)", 0f, 1f)] public float shade = .15f;

        [Header("つまむ・持ち上げる")]
        [Tooltip("画面の左側の裾を、つまんで持ち上げます。1 で、絵のある所まで上がります。お辞儀や、裾を持って踊る動きから動かせます。")]
        [LDLabel("画面の左の裾を持ち上げる", 0f, 1f)] public float liftLeft;
        [LDLabel("画面の右の裾を持ち上げる", 0f, 1f)] public float liftRight;
        [Tooltip("つまむ手の場所です。入れると、裾がその場所へ付いて行きます。空なら、スカートの横の決まった場所へ上げます。")]
        [LDLabel("左の裾をつまむ手(無くてもよい)")] public Transform handLeft;
        [LDLabel("右の裾をつまむ手(無くてもよい)")] public Transform handRight;
        [Tooltip("つまんだ時に、裾をここまで上げてよいことにします。脚の絵がそれより下で切れている所では、その手前で止まります。しくみは LD_claude/Skirt3D/高さの上限のしくみ.md にあります。")]
        [LDLabel("つまんだ時に裾が上がってよい高さ(スカートの長さに対する割合)", 0f, .45f)] public float liftPinched = .45f;

        [Header("形(再生の前に決める)")]
        [Tooltip("重さと速さの計算のための、腰の幅です。小さくすると、ゆったり大きな布のように動きます。")]
        [LDLabel("腰の幅(m)", .1f, .6f)] public float waistMetres = .27f;
        [LDLabel("前後の厚み(横幅に対する割合)", .3f, 1f)] public float depth = .78f;
        [LDLabel("腰に付けておく高さ(スカートの長さに対する割合)", 0f, .4f)] public float band = .1f;
        [LDLabel("前の横の分け数", 8, 40)] public int across = 16;
        [LDLabel("縦の分け数", 6, 30)] public int down = 10;

        SpriteRenderer sr; GameObject go; Mesh mesh; MeshRenderer mr; Material mat; MaterialPropertyBlock block; LDSkirtCore core; bool running; string why = "";
        float metres, px; Vector2 origin; float sin; int ring;                                 // ローカル1あたりの m、腰の中心(ローカル)、見下ろす角度の sin
        float[] leftAt, rightAt; int texW, texH; float a0, a1, y0, y1;                         // 行ごとの左右の縁、腰と裾の弧の深さ・高さ(px、左上が原点)
        const int Wide = 28; Vector2[] home, node, move, rim; LDV3[] homeN; float[] nodeLight, light, half, line, inL, inR; Vector3[] rest, verts; Vector2[] uv, st; Color32[] cols; int[] tris, draw, order; float[] key;
        float turn, turnV, slow; Vector3 last; bool has; int frame = -1; readonly float[][] pinchW = new float[3][]; readonly float[] held = new float[2], heldV = new float[2];
        float quiet, open, legTop, legIn, legOut; LDSkirtBack back;                                   // open: つまんで持ち上げている度合い。legTop: 脚の絵がある一番上(腰からの割合)、legIn・legOut: その横の端(ローカル)
        readonly List<Behaviour> off = new List<Behaviour>(); readonly List<LDSwayFollow> made = new List<LDSwayFollow>(); bool on;

        public bool IsRunning { get { return running; } }
        public string Status { get { return why; } }
        public int Columns { get { return across; } }
        public int Rows { get { return down; } }
        public LDSkirtCore Core { get { return core; } }
        public float LengthWorld { get { return (y1 - y0) / Mathf.Max(1f, px) * Mathf.Abs(transform.lossyScale.y); } }

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LDFace のあるアバターの、スカートの部品(sway_skirt…)のうち、まだ付いていない物に付ける。つまめる布(LD > 13)にした部品はそのまま。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>())
                foreach (var r in f.transform.root.GetComponentsInChildren<SpriteRenderer>())
                {
                    if (!r.name.StartsWith("sway_skirt", StringComparison.Ordinal) || r.GetComponent<LDSkirt>() != null) continue;
                    var c = r.GetComponent<LDMeshCloth>(); if (c != null && c.enabled) continue;
                    r.gameObject.AddComponent<LDSkirt>();
                }
        }

        void OnValidate() { if (cloth != clothWas) { clothWas = cloth; fabric.Use(cloth); } }
        /// <summary>布の種類を替える(プログラムから)</summary>
        public void SetCloth(LDCloth kind) { cloth = clothWas = kind; fabric.Use(kind); }

        void Awake() { sr = GetComponent<SpriteRenderer>(); if (Application.isPlaying && use) Take(); }
        void OnEnable() { if (Application.isPlaying && use && !on) Take(); }
        void OnDisable() { Give(); }
        void OnDestroy() { Give(); }

        // 今までの揺れを止めて(消さない)、影・裏地をこの布に付いて行かせる
        void Take()
        {
            if (on) return; if (sr == null) sr = GetComponent<SpriteRenderer>(); if (sr == null || sr.sprite == null) return;
            if (!Build()) { Debug.LogWarning("LD 立体のスカート: " + name + " は今までの揺れのままにします(" + why + ")", this); return; }
            on = true; var old = GetComponent<LDSwayBend>();
            Stop(old); Stop(GetComponent<OpenekoCloth>()); Stop(GetComponent<LDMeshCloth>());
            foreach (var b in transform.root.GetComponentsInChildren<LDSwayBend>(true))
            {
                if (b == old || old == null || b.copyFrom != old) continue; var fo = b.GetComponent<LDSwayFollow>(); if (fo != null && fo.enabled) continue; Stop(b);
                fo = b.gameObject.AddComponent<LDSwayFollow>(); fo.source = sr; made.Add(fo);
            }
            Draw();
        }
        void Stop(Behaviour b)
        {
            if (b == null || !b.enabled) return; b.enabled = false; off.Add(b); var t = b is LDSwayBend ? b.transform.Find(b.name + "_sway") : null;
            if (t != null) { t.gameObject.SetActive(false); b.GetComponent<SpriteRenderer>().enabled = true; }      // 再生中に切り替えた時は、前の揺れがもう作った網を隠す
        }
        void Back(Behaviour b)
        {
            if (b == null) return; var t = b is LDSwayBend ? b.transform.Find(b.name + "_sway") : null; if (t != null) { t.gameObject.SetActive(true); b.GetComponent<SpriteRenderer>().enabled = false; } b.enabled = true;
        }

        // 今までの揺れに戻す
        void Give()
        {
            running = false; foreach (var q in shades) if (q.mesh != null && q.plain != null) q.mesh.vertices = q.plain; shades.Clear(); look = 0; if (back != null) back.Kill(); back = null; open = 0f; held[0] = held[1] = heldV[0] = heldV[1] = 0f; if (go != null) Destroy(go); if (mesh != null) Destroy(mesh); go = null; mesh = null; if (!on) return; on = false;
            foreach (var f in made) if (f != null) Destroy(f); made.Clear(); if (sr != null) sr.forceRenderingOff = false; foreach (var b in off) Back(b); off.Clear();
        }

        // ---------------------------------------------------------------- 絵を測る
        // 不透明な所を、上の行から。読めない絵は null
        static byte[] Alpha(Sprite s, out int w, out int h)
        {
            var c = LDArmMesh.ReadSprite(s, out w, out h); if (c == null) return null; var a = new byte[w * h]; for (int i = 0; i < a.Length; i++) a[i] = c[4 * i + 3]; return a;
        }
        static void Smooth(float[] a, int lo, int hi, int k)
        {
            var b = (float[])a.Clone(); for (int i = lo; i <= hi; i++) { float s = 0f; int n = 0; for (int j = Math.Max(lo, i - k); j <= Math.Min(hi, i + k); j++) { s += b[j]; n++; } a[i] = s / n; }
        }
        // 縁の点(u = 中心から -1〜1)に、弧 y = 端の高さ + 深さ × √(1-u²) を合わせる。外れた点(切れ込み・フリルのすき間)は、くり返して除く
        static void Arc(List<Vector2> p, bool low, out float side, out float deep)
        {
            var keep = new List<Vector2>(p); side = deep = 0f;
            for (int t = 0; t < 6; t++)
            {
                double n = 0, sx = 0, sy = 0, xx = 0, xy = 0; foreach (var q in keep) { double e = Math.Sqrt(Math.Max(0, 1 - q.x * q.x)); n++; sx += e; sy += q.y; xx += e * e; xy += e * q.y; }
                double d = n * xx - sx * sx; deep = d > 1e-9 ? (float)((n * xy - sx * sy) / d) : 0f; side = (float)((sy - deep * sx) / Math.Max(1, n)); double r = 0; foreach (var q in keep) { double e = q.y - side - deep * Math.Sqrt(Math.Max(0, 1 - q.x * q.x)); r += e * e; } float lim = Mathf.Max(2f, 1.3f * (float)Math.Sqrt(r / Math.Max(1, n)));
                var next = new List<Vector2>(); foreach (var q in p) { float e = q.y - side - deep * Mathf.Sqrt(Mathf.Max(0f, 1f - q.x * q.x)); if (low ? e > -lim : Mathf.Abs(e) < lim) next.Add(q); } if (next.Count < 8 || next.Count == keep.Count) break; keep = next;
            }
        }

        bool Measure()
        {
            var a = Alpha(sr.sprite, out int w, out int h); if (a == null) { why = "絵を読めません"; return false; }
            texW = w; texH = h; leftAt = new float[h]; rightAt = new float[h]; int top = -1, low = -1; var lo = new int[w]; var up = new int[w]; for (int x = 0; x < w; x++) { lo[x] = -1; up[x] = -1; }
            for (int y = 0; y < h; y++)
            {
                int l = -1, r = -1; for (int x = 0; x < w; x++) if (a[y * w + x] >= 64) { if (l < 0) l = x; r = x; lo[x] = y; if (up[x] < 0) up[x] = y; }
                if (l < 0 || r - l < w / 12) { leftAt[y] = float.NaN; continue; } if (top < 0) top = y; low = y; leftAt[y] = l; rightAt[y] = r + 1;
            }
            if (top < 0 || low - top < 24) { why = "絵が小さすぎます"; return false; }
            for (int y = top; y <= low; y++) if (float.IsNaN(leftAt[y])) { leftAt[y] = leftAt[y - 1]; rightAt[y] = rightAt[y - 1]; }
            // 裾の弧: 左右の端より下へふくらんだ分は、筒を少し上から見た時の弧
            var hem = new List<Vector2>(); var waist = new List<Vector2>(); float L = float.MaxValue, R = float.MinValue; for (int y = top; y <= low; y++) { L = Mathf.Min(L, leftAt[y]); R = Mathf.Max(R, rightAt[y]); }
            for (int x = 0; x < w; x++) { float u = (x + .5f - .5f * (L + R)) / (.5f * (R - L)); if (lo[x] >= 0 && Mathf.Abs(u) < .97f) hem.Add(new Vector2(u, lo[x] + 1)); }
            Arc(hem, true, out float hs, out float hd); float tl = leftAt[Math.Min(low, top + 6)], tr = rightAt[Math.Min(low, top + 6)];
            for (int x = (int)tl; x < tr && x < w; x++) { float u = (x + .5f - .5f * (tl + tr)) / (.5f * (tr - tl)); if (x >= 0 && up[x] >= 0 && Mathf.Abs(u) < .95f) waist.Add(new Vector2(u, up[x])); }
            float ws = top, wd = 0f; if (waist.Count > 8) Arc(waist, false, out ws, out wd); float tall = hs + hd - ws; if (!(tall > 24f)) { why = "スカートの形を測れません"; return false; }
            hd = Mathf.Clamp(hd, 0f, .35f * tall); wd = Mathf.Clamp(wd, 0f, .2f * tall); a0 = wd; a1 = hd; y0 = ws + band * tall; y1 = hs; if (y1 - y0 < .3f * tall) { why = "スカートの形を測れません"; return false; }
            int k = Mathf.Max(2, Mathf.RoundToInt(.02f * tall)); Smooth(leftAt, top, low, k); Smooth(rightAt, top, low, k);
            // 裾の角は丸く描いてあるので、その行の幅は本当の筒より細い。上の縁をそのまま裾まで伸ばした線を使う
            int e0 = (int)(y0 + .55f * (y1 - y0)), e1 = (int)(y0 + .82f * (y1 - y0)); float kl = (leftAt[e1] - leftAt[e0]) / Mathf.Max(1, e1 - e0), kr = (rightAt[e1] - rightAt[e0]) / Mathf.Max(1, e1 - e0); int e2 = Mathf.Clamp((int)y1, e1, h - 1);
            for (int y = e1; y <= low; y++) { int q = Math.Min(y, e2); leftAt[y] = Mathf.Min(leftAt[q], leftAt[e1] + kl * (q - e1)); rightAt[y] = Mathf.Max(rightAt[q], rightAt[e1] + kr * (q - e1)); }
            for (int y = 0; y < top; y++) { leftAt[y] = leftAt[top]; rightAt[y] = rightAt[top]; } for (int y = low + 1; y < h; y++) { leftAt[y] = leftAt[low]; rightAt[y] = rightAt[low]; } return true;
        }

        // 体(腰と脚)の左右の縁: 布の縁がこれより内側へ入ると、脚や腰がスカートの横から出て見える。段ごとに、内側へ動いてよい量を求めておく
        void Body()
        {
            inL = new float[down + 1]; inR = new float[down + 1]; for (int j = 0; j <= down; j++) inL[j] = inR[j] = float.NaN; SpriteRenderer b = null; foreach (var r in transform.root.GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "body" && r.sprite != null) b = r;
            byte[] a = null; int w = 0, h = 0; if (b != null) a = Alpha(b.sprite, out w, out h);
            if (a != null)
            {
                Func<float, float, bool> solid = (x, y) => { Vector2 l = b.transform.InverseTransformPoint(transform.TransformPoint(Un(x, y))); var s = b.sprite; int i = Mathf.FloorToInt((b.flipX ? -l.x : l.x) * s.pixelsPerUnit + s.pivot.x), k = Mathf.FloorToInt(s.rect.height - ((b.flipY ? -l.y : l.y) * s.pixelsPerUnit + s.pivot.y)); return i >= 0 && k >= 0 && i < w && k < h && a[k * w + i] >= 64; };
                Legs(solid);
                for (int j = 0; j <= down; j++)
                {
                    // 描いた絵で布の下に隠れている体は、動いても隠したままにする。布の縁をまたいで外へ続いている物(腕など)は、もともと見えているので数えない
                    float y = y0 + (y1 - y0) * j / down, c = Mid(y, out float half); for (int side = -1; side <= 1; side += 2)
                    {
                        float far = float.NaN, run = float.NaN; for (int q = 0; q <= half + 1f; q++) if (solid(c + side * q, y)) run = q; else if (!float.IsNaN(run)) { far = run; run = float.NaN; }
                        if (!float.IsNaN(far) && far < half) { if (side < 0) inL[j] = far; else inR[j] = far; }
                    }
                }
            }
            // 裾は上がる事もあるので、その段より少し上の体の幅まで見て、いちばん広い所に合わせる
            foreach (var e in new[] { inL, inR })
            {
                float last = float.NaN; for (int j = 0; j <= down; j++) if (float.IsNaN(e[j])) e[j] = last; else last = e[j]; last = float.NaN; for (int j = down; j >= 0; j--) if (float.IsNaN(e[j])) e[j] = last; else last = e[j];
                var t = (float[])e.Clone(); int up = Mathf.CeilToInt(.3f * down); for (int j = 0; j <= down; j++) { float far = float.NaN; for (int q = Math.Max(0, j - up); q <= Math.Min(down, j + 1); q++) if (!float.IsNaN(t[q])) far = float.IsNaN(far) ? t[q] : Mathf.Max(far, t[q]); e[j] = float.IsNaN(far) ? 1e6f : Mathf.Max(0f, half[j] - (far + 2f + .01f * texW) / px); }
            }
        }

        // 脚の絵がどこまであるか: 裾から上へ見て、脚が左右に分かれて描いてある一番上の行。そこより上へ裾が上がると、絵の切れ目が見える
        void Legs(Func<float, float, bool> solid)
        {
            legTop = 1f; float c, half; bool any = false; float from = Mathf.Min(texH - 1, y1 + a1);
            for (float y = from; y > y0; y--)
            {
                c = Mid(Mathf.Min(y, y1), out half); int gap = 0; float l = float.NaN, r = float.NaN, mid = float.NaN; bool was = solid(c - .9f * half, y);
                for (float x = -.9f * half; x <= .9f * half; x++) { bool on = solid(c + x, y); if (on && float.IsNaN(l)) l = x; if (on) r = x; }
                if (!float.IsNaN(l)) for (float x = l; x <= r; x++) if (!solid(c + x, y)) { gap++; if (Mathf.Abs(x) < .4f * half) mid = x; }
                bool legs = !float.IsNaN(mid) && mid - l > .08f * half && r - mid > .08f * half; if (!legs) { if (any || y < y1 - .1f * (y1 - y0)) break; continue; }
                any = true; legTop = (y - y0) / (y1 - y0); legIn = l / px; legOut = r / px;
            }
            if (!any) legTop = 1f;
        }

        float Mid(float y, out float half) { float f = Mathf.Clamp(y - .5f, 0f, texH - 1.001f); int i = (int)f; f -= i; int j = Math.Min(texH - 1, i + 1); float l = leftAt[i] + (leftAt[j] - leftAt[i]) * f, r = rightAt[i] + (rightAt[j] - rightAt[i]) * f; half = Mathf.Max(1f, .5f * (r - l)); return .5f * (l + r); }

        // 弧の高さ。本当の円は左右の端で真下へ落ち、横へ振れた時に縁の網が裏返るので、ゆるい弧にする
        static float Round(float u) { return 1f - u * u; }
        // 絵の画素 → 筒の上の場所(x = 左から右 0〜1。縁の外は少しはみ出す、y = 腰から裾 0〜1。腰より上は負)
        Vector2 OnCloth(float x, float y)
        {
            float t = Mathf.Clamp01((y - y0) / (y1 - y0)), u = 0f;
            for (int i = 0; i < 6; i++) { float side = y0 + (y1 - y0) * Mathf.Min(t, 1f), c = Mid(side, out float half); u = (x - c) / half; float v = Mathf.Clamp(u, -1f, 1f); t = Mathf.Clamp((y - Mathf.Lerp(a0, a1, Mathf.Clamp01(t)) * Round(v) - y0) / (y1 - y0), -.5f, 1.15f); }
            return new Vector2(.5f * (Mathf.Clamp(u, -1.3f, 1.3f) + 1f), t);
        }
        Vector2 Px(Vector3 p) { var s = sr.sprite; return new Vector2((sr.flipX ? -p.x : p.x) * s.pixelsPerUnit + s.pivot.x, s.rect.height - ((sr.flipY ? -p.y : p.y) * s.pixelsPerUnit + s.pivot.y)); }
        Vector3 Un(float x, float y) { var s = sr.sprite; float a = (x - s.pivot.x) / s.pixelsPerUnit, b = (s.rect.height - y - s.pivot.y) / s.pixelsPerUnit; return new Vector3(sr.flipX ? -a : a, sr.flipY ? -b : b, 0f); }

        // ---------------------------------------------------------------- 作る
        bool Build()
        {
            running = false; why = ""; if (!Measure()) return false; across = Mathf.Clamp(across, 8, 40); down = Mathf.Clamp(down, 6, 30); px = sr.sprite.pixelsPerUnit;
            float c0 = Mid(y0, out float half0), scale = Mathf.Max(.05f, waistMetres) / (2f * half0); metres = scale * px; origin = Un(c0, y0); int back = Mathf.Max(6, across * 2 / 3); ring = across + back; Mid(y1, out float half1); sin = Mathf.Clamp(a1 / (depth * half1), 0f, .35f);
            var r = new LDV3[ring * (down + 1)];
            for (int j = 0; j <= down; j++)
            {
                float y = y0 + (y1 - y0) * j / down, c = Mid(y, out float half);
                for (int i = 0; i < ring; i++) { float g = i <= across ? Mathf.PI * i / across : Mathf.PI + Mathf.PI * (i - across) / back; r[j * ring + i] = new LDV3((c - c0 - half * Mathf.Cos(g)) * scale, -(y - y0) * scale, depth * half * Mathf.Sin(g) * scale); }
            }
            core = new LDSkirtCore(r, across, ring, down, fabric); int n = (across + 1) * (down + 1); home = new Vector2[n]; node = new Vector2[n]; rim = new Vector2[down + 1]; homeN = new LDV3[n]; nodeLight = new float[n]; move = new Vector2[(Wide + 1) * (down + 1)]; light = new float[move.Length]; line = new float[Wide + 1]; half = new float[down + 1]; for (int j = 0; j <= down; j++) { Mid(y0 + (y1 - y0) * j / down, out half[j]); half[j] /= px; } legTop = 1f; Body();
            // 描いた形から始めて、重さで落ち着かせる。落ち着いた形を「描いた絵」として見せる
            core.Reset(new LDHip()); float br = fabric.breeze; fabric.breeze = 0f; for (int i = 0; i < 150; i++) core.Step(1f / 60f, new LDHip()); fabric.breeze = br;
            for (int j = 0; j <= down; j++) for (int i = 0; i <= across; i++) { home[j * (across + 1) + i] = Flat(core.Local(core.At(i, j))); homeN[j * (across + 1) + i] = Facing(i, j); } for (int j = 0; j <= down; j++) rim[j] = Rim(j);
            Grid(); core.Reset(Hip()); for (int i = 0; i < 30; i++) core.Step(1f / 60f, core.hip); has = false; running = true; return true;
        }
        // その段で筒のいちばん外が、前の布の両端からどれだけ外にあるか(左・右)
        Vector2 Rim(int j) { float lo = float.MaxValue, hi = float.MinValue; for (int i = 0; i < ring; i++) { float x = core.Local(j * ring + i).x; lo = Mathf.Min(lo, x); hi = Mathf.Max(hi, x); } return new Vector2(lo - core.Local(j * ring).x, hi - core.Local(j * ring + across).x); }
        Vector2 Flat(LDV3 p) { return new Vector2(p.x, p.y - p.z * sin); }
        LDV3 Facing(int i, int j)
        {
            var a = core.Local(core.At(i + 1, j)) - core.Local(core.At(i - 1, j)); var b = core.Local(core.At(i, Math.Min(down, j + 1))) - core.Local(core.At(i, Math.Max(0, j - 1))); var q = LDV3.Cross(b, a); float l = q.Length; return l > 1e-12f ? q * (1f / l) : new LDV3(0f, 0f, 1f);
        }
        LDHip Hip() { var p = transform.TransformPoint(origin); float k = metres / Mathf.Max(1e-5f, Mathf.Abs(transform.lossyScale.y)); var e = transform.TransformVector(Vector3.up); return new LDHip { at = new LDV3(p.x * k, p.y * k, 0f), tilt = Mathf.Atan2(-e.x, e.y), turn = turn }; }

        // 見せる網。絵の四角を細かく分け、透明なマスは使わない。計算の網とは別なので、どんな形の絵でもよい
        void Grid()
        {
            var a = Alpha(sr.sprite, out int w, out int h); int C = Mathf.Clamp(Mathf.CeilToInt(w / 14f), 16, 56), R = Mathf.Clamp(Mathf.CeilToInt(h / 14f), 16, 56); var id = new int[(C + 1) * (R + 1)]; for (int i = 0; i < id.Length; i++) id[i] = -1; var P = new List<Vector2>(); var T = new List<int>();
            Func<int, int, int> at = (i, j) => { int q = j * (C + 1) + i; if (id[q] < 0) { id[q] = P.Count; P.Add(new Vector2(w * i / (float)C, h * j / (float)R)); } return id[q]; };
            for (int j = 0; j < R; j++) for (int i = 0; i < C; i++)
                {
                    bool any = false; int x0 = Math.Max(0, w * i / C - 1), x1 = Math.Min(w, w * (i + 1) / C + 2), yy0 = Math.Max(0, h * j / R - 1), yy1 = Math.Min(h, h * (j + 1) / R + 2); for (int y = yy0; y < yy1 && !any; y++) for (int x = x0; x < x1; x++) if (a[y * w + x] != 0) { any = true; break; }
                    if (!any) continue; int p = at(i, j), q = at(i + 1, j), s = at(i, j + 1), t = at(i + 1, j + 1); T.Add(p); T.Add(q); T.Add(s); T.Add(q); T.Add(t); T.Add(s);
                }
            int n = P.Count; rest = new Vector3[n]; verts = new Vector3[n]; uv = new Vector2[n]; st = new Vector2[n]; cols = new Color32[n]; var sp = sr.sprite; var re = sp.textureRect; float tw = sp.texture.width, th = sp.texture.height;
            for (int i = 0; i < n; i++) { rest[i] = verts[i] = Un(P[i].x, P[i].y); st[i] = OnCloth(P[i].x, P[i].y); uv[i] = new Vector2((re.x + P[i].x * re.width / w) / tw, (re.y + re.height - P[i].y * re.height / h) / th); }
            tris = T.ToArray(); draw = T.ToArray(); order = new int[tris.Length / 3]; key = new float[order.Length]; for (int i = 0; i < order.Length; i++) order[i] = i;
        }

        void Draw()
        {
            go = new GameObject(name + " (立体のスカート)"); go.hideFlags = HideFlags.DontSave; go.layer = gameObject.layer; go.transform.SetParent(transform, false); mesh = new Mesh { name = name + "_Skirt", hideFlags = HideFlags.DontSave }; mesh.MarkDynamic(); mesh.vertices = verts; mesh.uv = uv; mesh.triangles = tris;
            go.AddComponent<MeshFilter>().sharedMesh = mesh; mr = go.AddComponent<MeshRenderer>(); block = new MaterialPropertyBlock(); Look(); sr.forceRenderingOff = true;
            back = new LDSkirtBack(transform, sr, ring - across + 1, down);
        }
        void Look()
        {
            block.SetTexture("_MainTex", sr.sprite.texture);
            mr.enabled = sr.enabled; mr.sharedMaterial = sr.sharedMaterial; mr.sortingLayerID = sr.sortingLayerID; mr.sortingOrder = sr.sortingOrder; mr.SetPropertyBlock(block);
        }

        // ---------------------------------------------------------------- 動かす
        void Update() { if (!Application.isPlaying) return; if (use && !on && isActiveAndEnabled) Take(); else if (!use && on) Give(); }
        void LateUpdate() { Advance(); }

        /// <summary>このコマの分を動かす(1コマ1回)</summary>
        public void Advance()
        {
            if (!running || !on || frame == Time.frameCount) return; frame = Time.frameCount; float dt = Mathf.Min(Time.deltaTime, .05f); if (dt <= 0f) return;
            var h = Hip(); var p = new Vector3(h.at.x, h.at.y, 0f); if (!has) { last = p; has = true; }
            if ((p - last).magnitude > 1.5f) { core.Reset(h); last = p; turn = turnV = slow = 0f; }                             // 瞬間移動
            // 横へ動く速さに合わせて、腰を少し回す。ばねで追うので、なめらかに始まって戻る
            float vx = (p.x - last.x) / dt, pace = (p - last).magnitude / dt; last = p; slow += (vx - slow) * (1f - Mathf.Exp(-dt / .05f)); float want = Mathf.Clamp(slow * twist, -twistMax, twistMax) * Mathf.Deg2Rad, om = 14f; turnV += (om * om * (want - turn) - 1.6f * om * turnV) * dt; turn += turnV * dt; h.turn = turn;
            core.wind = new LDV3(windSide, 0f, windFront); Hands(dt, h); core.Step(dt, h); Calm(dt, pace); Show(); Shades();
        }

        // 布は、動いた後に前と少し違うひだで落ち着く。止まっている間だけ、その形をゆっくり「描いた絵」とみなして、絵のずれを残さない。傾いている時・つままれている時は、垂れた形をそのまま見せる
        void Calm(float dt, float pace)
        {
            float still = Mathf.Clamp01(1.5f - pace / .1f) * Mathf.Clamp01(1.5f - Mathf.Abs(turnV) / .5f) * Mathf.Clamp01(1.5f - Mathf.Abs(core.hip.tilt) / .07f); quiet = core.AnyHeld || open > .01f ? 0f : still > .5f ? Mathf.Min(2f, quiet + dt) : 0f; core.hushed = Mathf.Clamp01(quiet - .7f); if (core.AnyHeld || open > .01f || still <= 0f) return; float k = still * (1f - Mathf.Exp(-dt / Mathf.Max(.1f, calm)));
            for (int j = 1; j <= down; j++) rim[j] += (Rim(j) - rim[j]) * k;
            for (int j = 1; j <= down; j++) for (int i = 0; i <= across; i++)
                {
                    int q = j * (across + 1) + i, p = core.At(i, j); home[q] += (Flat(core.Local(p)) - home[q]) * k; homeN[q] = homeN[q] + (Facing(i, j) - homeN[q]) * k;
                }
        }

        // 全身リグは、スカートの落ち影を脚に貼り付けて描く(LDRigPlayer)。その影も裾と一緒に上下させる。横へは動かさない(脚の形で切ってあるので、はみ出す)
        sealed class Shade { public Mesh mesh; public Transform at; public Vector2[] where; public Vector3[] plain, shown; }
        readonly List<Shade> shades = new List<Shade>(); int look;
        void Shades()
        {
            shades.RemoveAll(q => q.mesh == null || q.at == null); if (shades.Count == 0 && look++ % 30 == 0)
                foreach (var sh in GetComponentsInChildren<LDShadow>(true)) foreach (var f in transform.root.GetComponentsInChildren<MeshFilter>()) if (f.name == "全身リグ " + sh.name && f.sharedMesh != null) { var v0 = f.sharedMesh.vertices; var w = new Vector2[v0.Length]; for (int i = 0; i < w.Length; i++) w[i] = Where(transform.InverseTransformPoint(f.transform.TransformPoint(v0[i]))); shades.Add(new Shade { mesh = f.sharedMesh, at = f.transform, where = w }); }
            foreach (var q in shades)
            {
                // 全身リグが書き直していないコマでは、前に足した分を重ねない
                var v = q.mesh.vertices; if (v.Length != q.where.Length) { q.mesh = null; continue; } bool same = q.shown != null; for (int i = 0; same && i < v.Length; i++) same = v[i] == q.shown[i]; if (!same) q.plain = (Vector3[])v.Clone();
                for (int i = 0; i < v.Length; i++) { var m = MoveAt(q.where[i]); m.x = 0f; v[i] = q.plain[i] + q.at.InverseTransformVector(transform.TransformVector(m)); } q.mesh.vertices = v; q.shown = v;
            }
        }

        // 左右の手で裾をつまむ。急に 0 から 1 にしても、なめらかに上がる
        void Hands(float dt, LDHip h)
        {
            core.taut = Mathf.Max(held[0], held[1]); bool any = core.Held(0) >= 0; for (int k = 0; k < 2; k++)
            {
                float want = Mathf.Clamp01(k == 0 ? liftLeft : liftRight), o = 12f; heldV[k] += (o * o * (want - held[k]) - 2f * o * heldV[k]) * dt; held[k] += heldV[k] * dt; if (want <= 0f && held[k] < .02f) { held[k] = heldV[k] = 0f; core.Release(1 + k); continue; }
                any = true; int side = k == 0 ? -1 : 1, i = Mathf.RoundToInt(across * (k == 0 ? .2f : .8f)), q = down * (across + 1) + i, node = core.At(i, down); if (core.Held(1 + k) < 0) core.Hold(1 + k, node, pinchW[1 + k] = Patch(node, .1f));
                float tall = (y1 - y0) * metres / px, top = Room(1f, .36f); var a = home[q]; var to = a + new Vector2(side * .2f * half[down] * metres, top * tall); var hand = k == 0 ? handLeft : handRight; if (hand != null) { to = Into(transform.InverseTransformPoint(hand.position), i, down); }
                // 手は体の横を通って上がる: 先に外へ、後から上へ
                float e = held[k]; var p = new Vector2(Mathf.LerpUnclamped(a.x, to.x, Mathf.Sin(Mathf.Clamp01(e) * Mathf.PI * .5f)), Mathf.LerpUnclamped(a.y, to.y, e)); var z = core.Local(node).z; h.turn = 0f; core.HoldAt(1 + k, h.Out(new LDV3(p.x, p.y + z * sin, 0f)));
            }
// はなした布が折れ重なったまま残らないように、しばらく元の形へ引き戻す
            core.recall = any ? 0f : open > 0f ? 1f : core.recall * Mathf.Exp(-dt / 1.2f); if (core.recall < .01f) core.recall = 0f;
            open += ((any ? 1f : 0f) - open) * (1f - Mathf.Exp(-dt / (any ? .08f : .35f))); if (!any && open < .005f) open = 0f;
        }
        // つまむ点のまわりの付いて行く割合
        float[] Patch(int node, float size)
        {
            var w = new float[core.rest.Length]; float wide = size * (y1 - y0) * metres / px + .02f; for (int q = ring; q < w.Length; q++) { float d = (core.rest[q] - core.rest[node]).Length / wide; w[q] = q == node ? 1f : .5f * Mathf.Exp(-d * d); } return w;
        }
        // つまんだ時に、裾がどれだけ上がってよいか(長さに対する割合)。side: 0 = 脚の前、1 = 脚の外側(そこには切れ目が無いので、もう少し上がってよい)。front: 裾の弧の真ん中ほど 1(絵の中で下にある分、上がれる)
        const float Most = .45f;    // 裾が上がる高さの上限(腰から裾までの長さに対する割合)。どのキャラも、つまむ時も自然に揺れる時も、これより上へは行かない。理由としくみは LD_claude/Skirt3D/高さの上限のしくみ.md
        const float Least = .14f;   // 脚の絵の切れ目が測れない時でも、ここまでは上がってよい(描いた絵のすそ飾りで隠れる)
        float Room(float side, float front) { float low = Mathf.Min(lift, Least), room = Mathf.Max(low, 1f - legTop - .07f + front * a1 / (y1 - y0)); return Mathf.Min(Mathf.Min(Most, Mathf.Max(low, liftPinched)), room + .16f * side); }

        // 計算の座標の x にある、横 s・縦 t の点が、どれだけ上がってよいか(m)
        float Top(float x, float s, float t)
        {
            float at = x / metres, far = Mathf.Max(at - legOut, legIn - at) / Mathf.Max(1e-4f, .35f * half[down]), u = Mathf.Sin(Mathf.PI * s); return (y1 - y0) * metres / px * Mathf.Lerp(Mathf.Min(lift, Least), Room(Mathf.SmoothStep(0f, 1f, far), u * u), t);
        }

        void Show()
        {
            int C = across + 1; float k = 1f / metres, tall = (y1 - y0) * metres / px, most = lift * Mathf.Lerp(Least / .3f, 1f, fabric.light) * tall;
            for (int j = 0; j <= down; j++)
            {
                // 輪郭: 筒のいちばん外が、絵の縁になる(布が前後へ回り込んだ時に、縁が内側へ折れて見えないように)
                var e = Rim(j) - rim[j]; float dl = e.x, dr = e.y;
                for (int i = 0; i < C; i++)
                {
                    int q = j * C + i; float s = i / (float)across; var f = Flat(core.Local(j * ring + i)); var m = f - home[q]; m.x += dl * (1f - s) * (1f - s) * (1f - s) + dr * s * s * s; m *= amount; if (m.y > 0f)
                    {
                        // 動いて自然に上がる時も、つまむ時の上限より上へは行かない
                        float room = Top(home[q].x + m.x, s, j / (float)down), cap = Mathf.Max(1e-4f, Mathf.Min(most, room)), low = cap * (1f - Mathf.Exp(-m.y / cap)); if (open > 0f)
                        {
                            // つまんでいる間は、上限まで上げてよい。上限の近くでは、なめらかに止まる
                            float y = m.y, soft = .75f * room; if (y > soft) y = soft + (room - soft) * (1f - Mathf.Exp(-(y - soft) / (room - soft))); m.y = Mathf.Lerp(low, y, open);
                        }
                        else m.y = low;
                    }
                    node[q] = m * k;
                    var nrm = Facing(i, j); float d = (homeN[q].x - nrm.x) * -.45f + (homeN[q].y - nrm.y) * .5f + (homeN[q].z - nrm.z) * .74f; nodeLight[q] = Mathf.Clamp(d, -1f, 1f);
                }
            }
            // つまみ上げた時は、縮む分を裾だけに集めず、腰までの布に分ける(柄がつぶれて見えない)
            if (open > 0f) for (int i = 0; i < C; i++) { float up = node[down * C + i].y; if (up > 0f) for (int j = 1; j < down; j++) { int q = j * C + i; node[q].y = Mathf.Lerp(node[q].y, up * Mathf.Pow(j / (float)down, 1.25f), .8f * open); } }
            Even();
            var c = sr.color; float sx = sr.flipX ? -1f : 1f; bool bright = shade > 0f;
            for (int i = 0; i < verts.Length; i++)
            {
                Vector2 m = Read(st[i], out float g); verts[i] = rest[i] + new Vector3(m.x, m.y, 0f); float l = bright ? 1f - shade * (1f - .5f * open) * Mathf.Max(0f, g) : 1f; cols[i] = new Color(c.r * l, c.g * l, c.b * l, c.a);
            }
            if (back != null) back.Draw(sr, core, ring, across, down, open, Edge, metres, sin);
            Ease(); mesh.vertices = verts; mesh.colors32 = cols; mesh.RecalculateBounds(); Look();
        }

        // 見せている布の、段 j の左右の端(ローカル)。後ろの布は、いつもこの間に収める
        void Edge(int j, out Vector2 l, out Vector2 r)
        {
            float y = y0 + (y1 - y0) * j / down, c = Mid(y, out float h); int p = j * (Wide + 1); l = (Vector2)Un(c - h, y) + move[p]; r = (Vector2)Un(c + h, y) + move[p + Wide]; if (sr.flipX) { var t = l; l = r; r = t; }
        }

        // 筒の点の動きを、絵の横に等間隔な列へ移す。筒の端は絵の中で細く詰まっているので、そのまま移すと縁がちぎれて見える。となりの列との間隔が、描いた絵の「細くなってよい割合」より狭く、その反対より広くならないようにする
        void Even()
        {
            float squeeze = Mathf.Clamp(narrow, .3f, 1f), spread = 2.1f - squeeze; float slope = Mathf.Lerp(.8f, .55f, open); int C = across + 1, M = Wide + 1;
            for (int j = 1; j <= down; j++)
            {
                for (int i = 0; i < M; i++)
                {
                    float u = -1f + 2f * i / Wide, q = Mathf.Acos(-u) / Mathf.PI * across; int a = Math.Min(across - 1, (int)q); q -= a; int r = j * C, i0 = r + Math.Max(0, a - 1), i1 = r + a, i2 = r + a + 1, i3 = r + Math.Min(across, a + 2);
                    move[j * M + i] = new Vector2(Cubic(node[i0].x, node[i1].x, node[i2].x, node[i3].x, q), Cubic(node[i0].y, node[i1].y, node[i2].y, node[i3].y, q)); light[j * M + i] = nodeLight[i1] * (1f - q) + nodeLight[i2] * q;
                }
            }
            // 縦にもなめらかに(縁が段々に見えないように)。腰は動かさない
            for (int pass = 0; pass < 2; pass++) for (int i = 0; i < M; i++)
                {
                    var up = Vector2.zero; for (int j = 1; j <= down; j++) { var now = move[j * M + i]; var lowr = move[Math.Min(down, j + 1) * M + i]; if (j == down) lowr = now * 2f - up; move[j * M + i] = now * .5f + (up + lowr) * .25f; up = now; }
                }
            for (int j = 1; j <= down; j++)
            {
                float cell = 2f * half[j] / Wide; int c = Wide / 2; for (int pass = 0; pass < 2; pass++) { for (int i = 1; i < Wide; i++) line[i] = .25f * (move[j * M + i - 1].y + move[j * M + i + 1].y) + .5f * move[j * M + i].y; for (int i = 1; i < Wide; i++) if (i < 5 || i > Wide - 5) move[j * M + i].y = line[i]; }
                // 縁が体より内側へ入る分は、外へ戻す(縁ほど強く)
                float sx = sr.flipX ? -1f : 1f, el = Mathf.Max(0f, move[j * M].x * sx - inL[j]), er = Mathf.Max(0f, -move[j * M + Wide].x * sx - inR[j]);
                for (int i = 0; i < M; i++) { float u = -1f + 2f * i / Wide; move[j * M + i].x += sx * u * u * (u < 0f ? -el : er); }
                for (int side = -1; side <= 1; side += 2) for (int i = c + side; i >= 0 && i <= Wide; i += side)
                    {
                        int p = j * M + i; float e = side * (sr.flipX ? -1f : 1f), b = move[p - side].x, d = (move[p].x - b) * e; move[p].x = b + e * Mathf.Clamp(d, (squeeze - 1f) * cell, (spread - 1f) * cell);
                        b = move[p - side].y; move[p].y = b + Mathf.Clamp(move[p].y - b, -slope * cell, slope * cell);
                    }
                // 間隔をそろえた後でも縁が体より内側にある時は、反対の縁を止めたまま、段全体を引き伸ばして体を隠す
                el = Mathf.Max(0f, move[j * M].x * sx - inL[j]); er = Mathf.Max(0f, -move[j * M + Wide].x * sx - inR[j]); if (el > 0f || er > 0f) for (int i = 0; i < M; i++) { float w = i / (float)Wide; move[j * M + i].x += sx * (er * w - el * (1f - w)); }
            }
            // 段と段の間も、つぶれたり裏返ったりしないように
            float tall = (y1 - y0) / px / down; for (int i = 0; i < M; i++) for (int j = 1; j <= down; j++) { int p = j * M + i; float b = move[p - M].y; move[p].y = b + Mathf.Clamp(move[p].y - b, (1f - spread) * tall, Mathf.Lerp(1f - squeeze, .6f, open) * tall); }
        }

        // 最後の用心: 描いた絵の2割よりつぶれそうな三角は、3つの角の動きをそろえて元の形へ寄せる(裏返って見えるのを防ぐ)
        void Ease()
        {
            for (int pass = 0; pass < 40; pass++)
            {
                bool any = false;
                for (int t = 0; t < tris.Length; t += 3)
                {
                    int a = tris[t], b = tris[t + 1], c = tris[t + 2]; float was = Turn(rest[a], rest[b], rest[c]), now = Turn(verts[a], verts[b], verts[c]); if (now >= .2f * was == was > 0f) continue;
                    any = true; const float k = .5f; var m = ((verts[a] - rest[a]) + (verts[b] - rest[b]) + (verts[c] - rest[c])) * (k / 3f); verts[a] = Vector3.Lerp(verts[a], rest[a], k) + m; verts[b] = Vector3.Lerp(verts[b], rest[b], k) + m; verts[c] = Vector3.Lerp(verts[c], rest[c], k) + m;
                }
                if (!any) return;
            }
            // それでも残る時(数字をとても極端にした時)は、布全体の動きを少しずつ弱める。絵が裏返って見える事だけは無くす
            for (int pass = 0; pass < 24; pass++)
            {
                bool any = false; for (int t = 0; t < tris.Length && !any; t += 3) { int a = tris[t], b = tris[t + 1], c = tris[t + 2]; float was = Turn(rest[a], rest[b], rest[c]), now = Turn(verts[a], verts[b], verts[c]); any = now >= .02f * was != was > 0f; }
                if (!any) return; for (int i = 0; i < verts.Length; i++) verts[i] = Vector3.Lerp(verts[i], rest[i], .15f);
            }
        }
        static float Turn(Vector3 a, Vector3 b, Vector3 c) { return (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y); }

        static float Cubic(float a, float b, float c, float d, float t) { return b + .5f * t * (c - a + t * (2f * a - 5f * b + 4f * c - d + t * (3f * (b - c) + d - a))); }
        // 筒の上の場所の、今の動き(ローカル)と明るさの差。点の間は、なめらかな曲線でつなぐ
        Vector2 Read(Vector2 q, out float g)
        {
            g = 0f; if (q.y <= 0f) return Vector2.zero; float fx = Mathf.Clamp01(q.x) * Wide, past = q.x * Wide - fx, fy = Mathf.Min(q.y, 1f) * down; int i = Math.Min(Wide - 1, (int)fx), j = Math.Min(down - 1, (int)fy); fx -= i; fy -= j; int C = Wide + 1; var o = Vector2.zero; float a = 0, b = 0, c = 0, d = 0, e = 0, f = 0, x = 0, y = 0;
            for (int k = -1; k <= 2; k++)
            {
                int r = j + k; if (r < 0) { if (k == -1) { a = e = 0f; } continue; } r = Math.Min(down, r) * C; int i0 = r + Math.Max(0, i - 1), i1 = r + i, i2 = r + i + 1, i3 = r + Math.Min(Wide, i + 2); float vx = Cubic(move[i0].x, move[i1].x, move[i2].x, move[i3].x, fx), vy = Cubic(move[i0].y, move[i1].y, move[i2].y, move[i3].y, fx);
                if (k == -1) { a = vx; e = vy; } else if (k == 0) { b = vx; f = vy; } else if (k == 1) { c = vx; x = vy; } else { d = vx; y = vy; }
            }
            o.x = Cubic(a, b, c, d, fy); o.y = Cubic(e, f, x, y, fy);
            // 縁の外の点は、縁の所の伸び縮みをそのまま続ける(止めると、縁の線がぎざぎざに見える)
            if (past != 0f) { int w = past < 0f ? j * C : j * C + Wide, n = past < 0f ? w + 1 : w - 1; o += (Vector2.Lerp(move[w], move[w + C], fy) - Vector2.Lerp(move[n], move[n + C], fy)) * Mathf.Abs(past); }
             int p = j * C + i; g = (light[p] * (1f - fx) + light[p + 1] * fx) * (1f - fy) + (light[p + C] * (1f - fx) + light[p + C + 1] * fx) * fy; return o;
        }

        // ---------------------------------------------------------------- ほかの部品から
        /// <summary>部品のローカルの点が、筒の上のどこか。動かない絵の点は1度だけ求めて覚えておく</summary>
        public Vector2 Where(Vector3 local) { var q = Px(local); return OnCloth(q.x, q.y); }
        /// <summary>その場所が今どれだけ動いたか(ローカル)</summary>
        public Vector3 MoveAt(Vector2 where) { if (!running) return Vector3.zero; var m = Read(where, out _); return new Vector3(m.x, m.y, 0f); }
        public Vector3 DisplacementAt(Vector3 local) { return MoveAt(Where(local)); }

        Vector2 Node(int i, int j) { return Drawn(i, j) + node[j * (across + 1) + i]; }
        // 布の点が、描いた絵の中で見えている場所(ローカル)
        Vector2 Drawn(int i, int j) { float t = j / (float)down, y = y0 + (y1 - y0) * t, u = -Mathf.Cos(Mathf.PI * i / across), c = Mid(y, out float h); if (sr.flipX) u = -u; return Un(c + u * h, y + Mathf.Lerp(a0, a1, t) * Round(u)); }
        // 絵の中の場所 → 計算の場所(m)。布は重さで少し下がって止まるので、その分をずらす
        Vector2 Into(Vector2 local, int i, int j) { return home[j * (across + 1) + i] + (local - Drawn(i, j)) * metres; }
        /// <summary>世界の点から、つまめるいちばん近い点までの距離</summary>
        public float DistanceTo(Vector3 p) { return Near(p, out _, out _); }
        float Near(Vector3 p, out int bi, out int bj)
        {
            bi = bj = -1; float best = float.PositiveInfinity; if (!running) return best; Vector2 l = transform.InverseTransformPoint(p); for (int j = 2; j <= down; j++) for (int i = 0; i <= across; i++) { float d = (Node(i, j) - l).magnitude; if (d < best) { best = d; bi = i; bj = j; } }
            return best * Mathf.Abs(transform.lossyScale.y);
        }
        /// <summary>いちばん近い点をつまむ。reach より遠ければつままない</summary>
        public bool Grab(Vector3 p, float reach)
        {
            if (Near(p, out int i, out int j) > reach || i < 0) return false; int g = core.At(i, j); core.Hold(0, g, pinchW[0] = Patch(g, .12f)); MoveGrab(p); return true;
        }
        public void MoveGrab(Vector3 p)
        {
            if (!running || core.Held(0) < 0) return; Vector2 l = transform.InverseTransformPoint(p); var now = core.Local(core.Held(0));
            // 絵のある所より上へは、つまんだ点そのものを上げない(布だけを止めると、裾全体が平らに持ち上がって、ふくらんだズボンのように見える)
            int at = core.Held(0), j = at / ring, i = at % ring; if (i <= across) { l = Into(l, i, j); float top = home[j * (across + 1) + i].y + Top(l.x, i / (float)across, j / (float)down) * .97f; if (l.y > top) l.y = top; } else l = (l - origin) * metres; var h = core.hip; h.turn = 0f; core.HoldAt(0, h.Out(new LDV3(l.x, l.y + now.z * sin, 0f)));
        }
        public void Release() { if (core != null) core.Release(0); }
        /// <summary>左右の裾を持ち上げる(0〜1)。お辞儀・裾を持って踊る動きから呼ぶ。手の場所(Transform)を渡すと、裾がそこへ付いて行く</summary>
        public void Lift(float left, float right, Transform leftHand = null, Transform rightHand = null) { liftLeft = Mathf.Clamp01(left); liftRight = Mathf.Clamp01(right); if (leftHand != null) handLeft = leftHand; if (rightHand != null) handRight = rightHand; }
        /// <summary>裾をどこまで持ち上げられるか(スカートの長さに対する割合)。長さの45%か、脚の絵の切れ目の手前か、低い方</summary>
        public float LiftRoom { get { return Room(0f, 1f); } }
        /// <summary>腰を回す勢いを足す(度/秒)。「くるっと」などの動きから呼ぶ</summary>
        public void Spin(float degreesPerSecond) { turnV += degreesPerSecond * Mathf.Deg2Rad; }
    }
}
