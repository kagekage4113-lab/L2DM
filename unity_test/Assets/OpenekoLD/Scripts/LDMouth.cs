// 口の動き: 口の絵(閉じ・あいうえお・表情の口)を重ねて切り替えるのをやめ、どの絵も「いまの口の形」に合わせて伸び縮みさせる。
//   前: 閉じた口の線と開いた口の絵が、切り替わる間だけ二重に透けて見えた。開き始めもパッと出た。
//   今: 閉じた線がそのまま上下に開いて「あ」になり、「あ」の形が縮んで「い」になる。あごも少し下がる。
//   使い方: 何もしなくてよい。再生すると、LDFace のあるアバターに自動で付く。数字を変えて残したい時は、アバターに自分で付けて直す。
//   「使う」を切ると、今までの切り替え方に完全に戻る。
//   決まり(どのキャラも同じ。絵から測るので、キャラごとの設定は無い):
//     1. 口の絵ごとに、上の縁と下の縁を横に16等分した所で測る(Measure)
//     2. 閉じた口の線から、選ばれた絵の縁まで、声の大きさの分だけ開く(Aim)。横幅は、高さより先に届く
//     3. 絵を、縁の線の太さを変えずに、その形へはめる(Fit)。絵が替わる時は、同じ形にはめた2枚の下を濃いまま、上だけを溶かすので、二重に見えない
//   縁を列ごとに測り、閉じた線から開く考え方は Anime2.5DRig(MIT、(c) 2026 hakoniwa)の lib/shapes.js・lib/deformer.js、
//   開きに合わせてあごが下がる割合は iki(MIT、(c) 2026 Zeikar)の packages/editor/src/auto-rig/mouth.ts から。条文は LD_claude/Rig/best_parts/LICENSES.txt。
// 実行順 40: OpenekoLipSync・LDFace(Update)と OpenekoMotion(LateUpdate 0)の後、OpenekoChin(50)の前。
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(40)]
    [DisallowMultipleComponent]
    public sealed class LDMouth : MonoBehaviour
    {
        [LDLabel("使う(切ると、今までの口)")] public bool use = true;

        [Header("形")]
        [Tooltip("口の形が、次の形へ移る時間です。小さいほどきびきび、大きいほどゆっくりします。")]
        [LDLabel("喋る時に形が移る時間(秒)", 0f, .3f)] public float talkSeconds = .035f;
        [LDLabel("表情で形が移る時間(秒)", 0f, .6f)] public float restSeconds = .09f;
        [LDLabel("絵の中身(歯・舌)が入れ替わる時間(秒)", 0f, .3f)] public float swapSeconds = .07f;
        [Tooltip("1 で、声がいちばん大きい時に、描いた絵のとおりに開きます。")]
        [LDLabel("開きの大きさ", .2f, 1.6f)] public float openSize = 1f;
        [Tooltip("小さいほど、少し開いただけで、絵の横幅になります。")]
        [LDLabel("横幅が届く開き具合", .05f, 1f)] public float widthAt = .4f;

        [LDLabel("ぼけた「え」を「い」の絵から作る(再生の前に決める)")] public bool borrow = true;

        [Header("あご")]
        [Tooltip("口が開いた高さに、この割合を掛けた分だけ、あごが下がります。0 で動きません。")]
        [LDLabel("あごが下がる割合", 0f, .6f)] public float jaw = .2f;

        public const int N = 16;

        /// <summary>口の絵1枚の形。単位は px、原点は絵の支点、y は上向き。</summary>
        public sealed class Art
        {
            public Sprite sprite; public bool line; public float x0, x1, thick, high;       // 左右の端、縁どうしの平均の幅、いちばん高い所
            public readonly float[] top = new float[N + 1], low = new float[N + 1];
            public Rect at; public Vector2 pivot; public float w, h; public int first; public bool drawn; public float sharp; public Art skin;      // まとめた絵の中の場所(px)、支点(px)、大きさ、網の中の最初の点。sharp: 縁のくっきりさ、skin: 中身を借りる絵
        }

        /// <summary>いまの口の形</summary>
        public sealed class Shape
        {
            public float x0, x1; public readonly float[] top = new float[N + 1], low = new float[N + 1];
            public float Gap { get { float s = 0f; for (int i = 0; i <= N; i++) s += top[i] - low[i]; return s / (N + 1); } }
            /// <summary>いちばん離れている点の差(px)</summary>
            public float Far(Shape b) { float d = Mathf.Max(Mathf.Abs(x0 - b.x0), Mathf.Abs(x1 - b.x1)); for (int i = 0; i <= N; i++) d = Mathf.Max(d, Mathf.Max(Mathf.Abs(top[i] - b.top[i]), Mathf.Abs(low[i] - b.low[i]))); return d; }
            public void Follow(Shape b, float k)
            {
                x0 += (b.x0 - x0) * k; x1 += (b.x1 - x1) * k; for (int i = 0; i <= N; i++) { top[i] += (b.top[i] - top[i]) * k; low[i] += (b.low[i] - low[i]) * k; }
            }
        }

        /// <summary>いま何枚の絵をどの濃さで描いているか(検査用)</summary>
        public int Layers { get; private set; }
        /// <summary>いま口が開いている高さ(px。検査用)</summary>
        public float Gap { get { return now.Gap; } }
        /// <summary>いまの口の形・その絵を測った形(無ければ null。検査用)</summary>
        public Shape Now { get { return now; } }
        public Art ArtOf(Sprite s) { Art a; return s != null && arts.TryGetValue(s, out a) ? a : null; }

        LDFace face; OpenekoLipSync lip; OpenekoMotion motion; SpriteRenderer mouth; OpenekoChin chin; bool madeChin;
        readonly Dictionary<Sprite, Art> arts = new Dictionary<Sprite, Art>(); Texture2D sheet; float stroke = 2f; Art shut;
        GameObject go; Mesh mesh; Material mat; MeshRenderer mr; Vector3[] vs; Color32[] cs; readonly List<Art> order = new List<Art>();
        readonly Shape now = new Shape(), goal = new Shape(); bool started, on, settled; Art open, openWas, line, lineWas; float openMix = 1f, lineMix = 1f;

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LDFace のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>()) if (f.GetComponentInParent<LDMouth>() == null && f.GetComponentInChildren<LDMouth>(true) == null) f.gameObject.AddComponent<LDMouth>();
        }

        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Awake() { face = Find<LDFace>(); lip = Find<OpenekoLipSync>(); motion = Find<OpenekoMotion>(); mouth = face != null && face.mouthRenderer != null ? face.mouthRenderer : lip != null ? lip.mouth : null; }
        void OnDisable() { Show(false); }
        void OnDestroy() { if (go != null) Destroy(go); if (mesh != null) Destroy(mesh); if (mat != null) Destroy(mat); if (sheet != null) Destroy(sheet); }

        // ---------------------------------------------------------------- 1. 絵の形を測る
        void Prepare()
        {
            started = true; var all = new List<Sprite>(); var px = new List<Color32[]>();
            System.Action<Sprite> add = s => { if (s != null && !all.Contains(s)) all.Add(s); };
            if (face != null && face.mouthSprites != null) foreach (var s in face.mouthSprites) add(s);
            if (lip != null) { add(lip.closed); add(lip.a); add(lip.i); add(lip.u); add(lip.e); add(lip.o); }
            int W = 0, H = 2; foreach (var s in all) { W = Mathf.Max(W, (int)s.rect.width + 4); H += (int)s.rect.height + 4; } if (all.Count == 0) return;
            var c = new Color32[W * H]; int y0 = 2;
            foreach (var s in all)
            {
                var r = s.rect; int w = (int)r.width, h = (int)r.height; var src = LDIrisArt.Pixels(s.texture); if (src == null) continue; var part = new Color32[w * h];
                for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var q = src[((int)r.y + y) * s.texture.width + (int)r.x + x]; part[y * w + x] = q; c[(y0 + y) * W + 2 + x] = q; }
                var a = Measure(part, w, h, s.pivot); if (a != null) { a.sprite = s; a.at = new Rect(2, y0, w, h); arts[s] = a; }
                y0 += h + 4;
            }
            Sprite cl = lip != null && lip.closed != null ? lip.closed : face != null && face.mouthSprites != null && face.mouthSprites.Length > (int)LDFace.Mouth.Closed ? face.mouthSprites[(int)LDFace.Mouth.Closed] : null;
            if (cl == null || !arts.TryGetValue(cl, out shut)) { arts.Clear(); return; }
            stroke = Mathf.Max(1f, shut.thick); foreach (var a in arts.Values) a.line = a == shut || a.thick < stroke * 1.9f;      // 閉じた口と同じくらい細ければ、線の口
            // 「え」が「い」を縦に引き伸ばしただけのぼけた絵なら、「い」の絵を「え」の形へはめる(縁の線の太さが保たれるので、くっきりする)
            Art e, i; if (borrow && lip != null && lip.e != null && lip.i != null && arts.TryGetValue(lip.e, out e) && arts.TryGetValue(lip.i, out i) && !e.line && !i.line && e.sharp < i.sharp * .7f) e.skin = i;
            sheet = LDIrisArt.Make(c, W, H);
            go = new GameObject("mouth_shape") { hideFlags = HideFlags.DontSave, layer = mouth.gameObject.layer }; go.transform.SetParent(mouth.transform, false);
            mesh = new Mesh { name = "mouth_shape", hideFlags = HideFlags.DontSave }; mesh.MarkDynamic(); go.AddComponent<MeshFilter>().sharedMesh = mesh;
            mat = new Material(Shader.Find("Sprites/Default")) { mainTexture = sheet, hideFlags = HideFlags.DontSave }; mr = go.AddComponent<MeshRenderer>(); mr.sharedMaterial = mat; mr.sortingLayerID = mouth.sortingLayerID; mr.sortingOrder = mouth.sortingOrder;
            Build(); FindChin();
        }

        /// <summary>絵(下の行から)の、いちばん大きいかたまりの、列ごとの上の縁と下の縁を測る。空なら null。</summary>
        public static Art Measure(Color32[] p, int w, int h, Vector2 pivot)
        {
            // 濃い所のかたまりのうち、いちばん大きい物だけ(下くちびるの影などの、離れた薄い物は入れない)
            var seen = new int[w * h]; int best = 0, bestN = 0, id = 0; var todo = new Stack<int>();
            for (int i = 0; i < p.Length; i++)
            {
                if (seen[i] != 0 || p[i].a < 96) continue; id++; int n = 0; todo.Push(i); seen[i] = id;
                while (todo.Count > 0) { int q = todo.Pop(), X = q % w, Y = q / w; n++; for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) { int a = X + dx, b = Y + dy; if (a < 0 || b < 0 || a >= w || b >= h) continue; int k = b * w + a; if (seen[k] == 0 && p[k].a >= 96) { seen[k] = id; todo.Push(k); } } }
                if (n > bestN) { bestN = n; best = id; }
            }
            if (bestN < 6) return null;
            var up = new float[w]; var dn = new float[w]; int l = w, r = -1;
            for (int x = 0; x < w; x++)
            {
                int a = -1, b = -1; for (int y = 0; y < h; y++) if (seen[y * w + x] == best) { if (a < 0) a = y; b = y; }
                if (a < 0) continue; l = Mathf.Min(l, x); r = x;
                dn[x] = a - (a > 0 ? p[(a - 1) * w + x].a / 255f : 0f); up[x] = b + 1 + (b < h - 1 ? p[(b + 1) * w + x].a / 255f : 0f);   // ふちの半透明の分
            }
            var o = new Art { x0 = l - pivot.x, x1 = r + 1 - pivot.x, pivot = pivot, w = w, h = h }; float sum = 0f;
            for (int i = 0; i <= N; i++)
            {
                float fx = Mathf.Lerp(l, r, i / (float)N); int a = Mathf.Min((int)fx, r), b = Mathf.Min(a + 1, r); float t = fx - a;
                o.top[i] = Mathf.Lerp(up[a], up[b], t) - pivot.y; o.low[i] = Mathf.Lerp(dn[a], dn[b], t) - pivot.y; sum += o.top[i] - o.low[i]; o.high = Mathf.Max(o.high, o.top[i] - o.low[i]);
            }
            o.thick = sum / (N + 1); o.sharp = Sharp(p, w, h); return o;
        }

        /// <summary>絵のくっきりさ: 上下に隣り合う画素の色の差の、大きいほうから1割の平均。</summary>
        static float Sharp(Color32[] p, int w, int h)
        {
            var d = new List<float>(); for (int y = 1; y < h; y++) for (int x = 0; x < w; x++) { var a = p[y * w + x]; var b = p[(y - 1) * w + x]; if (a.a < 8 && b.a < 8) continue; float q = 0f; q += Mathf.Abs(a.r * a.a - b.r * b.a); q += Mathf.Abs(a.g * a.a - b.g * b.a); q += Mathf.Abs(a.b * a.a - b.b * b.a); q += Mathf.Abs(a.a - b.a) * 255f; d.Add(q / (4f * 65025f)); }
            d.Sort(); int n = Mathf.Max(1, d.Count / 10); float s = 0f; for (int k = 0; k < n && k < d.Count; k++) s += d[d.Count - 1 - k]; return s / n;
        }

        // ---------------------------------------------------------------- 2. なりたい形
        static float At(float[] v, float u) { u = Mathf.Clamp01(u) * N; int i = Mathf.Min((int)u, N - 1); return Mathf.Lerp(v[i], v[i + 1], u - i); }

        /// <summary>rest(線の口)から a(選ばれた絵)へ、open(0〜1)だけ開いた形。線の口は、太さの真ん中の線で表す(高さ 0)。</summary>
        public static void Aim(Shape o, Art a, Art rest, float open, Vector2 scale, float widthAt)
        {
            if (a.line) { o.x0 = a.x0; o.x1 = a.x1; for (int i = 0; i <= N; i++) o.top[i] = o.low[i] = (a.top[i] + a.low[i]) * .5f; return; }
            float mid = (a.x0 + a.x1) * .5f, x0 = mid + (a.x0 - mid) * scale.x, x1 = mid + (a.x1 - mid) * scale.x, k = LDKeyformMath.Smooth(open / Mathf.Max(.01f, widthAt)), h = open * scale.y;
            o.x0 = rest != null ? Mathf.Lerp(rest.x0, x0, k) : x0; o.x1 = rest != null ? Mathf.Lerp(rest.x1, x1, k) : x1;
            for (int i = 0; i <= N; i++) { float c = rest != null ? (rest.top[i] + rest.low[i]) * .5f : (a.top[i] + a.low[i]) * .5f; o.top[i] = Mathf.LerpUnclamped(c, a.top[i], h); o.low[i] = Mathf.LerpUnclamped(c, a.low[i], h); }
        }

        // ---------------------------------------------------------------- 毎コマ
        static float Blend(float dt, float seconds) { return seconds <= .0001f ? 1f : 1f - Mathf.Exp(-dt / seconds); }
        bool Lip { get { return lip != null && lip.isActiveAndEnabled && lip.mouth == mouth; } }

        void LateUpdate()
        {
            if (mouth == null) return; if (!use) { Show(false); return; }
            if (!started) Prepare(); if (arts.Count == 0) return;
            bool byLip = Lip; var sp = byLip ? lip.Next : mouth.sprite; Art a; if (sp == null || !arts.TryGetValue(sp, out a)) { Show(false); return; }      // 知らない絵は、今までどおりに出す
            Art rest = byLip && lip.Rest != null && arts.ContainsKey(lip.Rest) ? arts[lip.Rest] : null; bool talk = byLip && lip.Open > 0f && a != rest;
            if (rest == null || !rest.line) rest = shut; float dt = Time.deltaTime;
            Aim(goal, a, talk ? rest : null, talk ? lip.Open * openSize : 1f, talk ? lip.Size : Vector2.one, widthAt);
            bool first = !on; if (first) { now.Follow(goal, 1f); open = a.line ? null : a; line = a.line ? a : rest; openWas = lineWas = null; openMix = lineMix = 1f; }
            else now.Follow(goal, Blend(dt, talk || a == rest && open != null ? talkSeconds : restSeconds));
            if (a.line) Swap(a, ref line, ref lineWas, ref lineMix); else Swap(a, ref open, ref openWas, ref openMix);
            openMix = Mathf.Min(1f, openMix + dt / Mathf.Max(.0001f, swapSeconds)); lineMix = Mathf.Min(1f, lineMix + dt / Mathf.Max(.0001f, swapSeconds));
            // 止まっている間は、網を描き直さない(軽くするため)
            bool still = !first && settled && now.Far(goal) < .002f && openMix >= 1f && lineMix >= 1f && mr.sortingOrder == mouth.sortingOrder; if (!still) { settled = openMix >= 1f && lineMix >= 1f && now.Far(goal) < .002f; if (settled) now.Follow(goal, 1f); }
            Show(true); if (!still) Draw(); Jaw();
        }

        static void Swap(Art a, ref Art cur, ref Art was, ref float mix) { if (a == cur) return; if (cur != null) { if (a == was) mix = 1f - mix; else { if (mix > .5f || was == null) was = cur; mix = 0f; } } cur = a; if (was == null) mix = 1f; }

        void Show(bool v)
        {
            if (lip != null) lip.shaped = v && Lip; if (v == on) return; on = v;
            if (go != null) go.SetActive(v); if (mouth != null) mouth.enabled = !v; if (!v && madeChin && chin != null) chin.drop = 0f;
        }

        // ---------------------------------------------------------------- 3. 絵を形へはめる
        void Draw()
        {
            Layers = 0; float gap = now.Gap, see = Mathf.Clamp01(gap / (stroke * 1.2f)), thin = 1f - Mathf.Clamp01((gap - stroke * .4f) / (stroke * 1.2f));
            foreach (var a in order) { float k = a == open ? See(open, openWas, openMix) * see : a == openWas ? See(openWas, open, 1f - openMix) * see : a == line ? lineMix * thin : a == lineWas ? (1f - lineMix) * thin : 0f; Fit(a, k); }
            if (mr.sortingOrder != mouth.sortingOrder) mr.sortingOrder = mouth.sortingOrder;
            mesh.vertices = vs; mesh.colors32 = cs; mesh.RecalculateBounds();
        }
        // 2枚の開いた口: 下の絵は濃いまま、上の絵だけを溶かす(下の肌が透けない)
        float See(Art a, Art other, float mix) { return other == null || mix <= 0f || mix >= 1f ? Mathf.Clamp01(mix) : a.first > other.first ? mix : 1f; }

        // 網は、全部の口の絵の分を最初に作る(絵の場所は変わらないので、顔の向き LDFaceTurn がそのまま曲げられる)。使わない絵は1点に縮めておく
        const int Rows = 8, Cols = N + 3; const float Pad = 1.5f; static readonly float[] sv = new float[Rows], dv = new float[Rows];
        void Build()
        {
            foreach (var a in arts.Values) if (!a.line) order.Add(a); foreach (var a in arts.Values) if (a.line) order.Add(a);      // 線の口は上に重ねる
            int n = order.Count * Rows * Cols, t = 0; vs = new Vector3[n]; cs = new Color32[n]; var uv = new Vector2[n]; var ts = new int[order.Count * (Cols - 1) * (Rows - 1) * 6];
            for (int o = 0; o < order.Count; o++)
            {
                var a = order[o]; a.first = o * Rows * Cols; var f = a.skin ?? a;
                for (int i = 0; i < Cols; i++)
                {
                    float x = Across(f.x0, f.x1, i); Down(f, i, sv); for (int j = 0; j < Rows; j++) uv[a.first + i * Rows + j] = new Vector2((f.at.x + Mathf.Clamp(x + f.pivot.x, -1f, f.w + 1f)) / sheet.width, (f.at.y + Mathf.Clamp(sv[j] + f.pivot.y, -1f, f.h + 1f)) / sheet.height);
                    if (i > 0) for (int j = 0; j < Rows - 1; j++) { int q = a.first + (i - 1) * Rows + j; ts[t++] = q; ts[t++] = q + Rows; ts[t++] = q + 1; ts[t++] = q + Rows + 1; ts[t++] = q + 1; ts[t++] = q + Rows; }
                }
            }
            mesh.vertices = vs; mesh.uv = uv; mesh.triangles = ts;
        }
        // 横は N 等分と、両端の外の1.5px。縦は、外の1.5px・縁の線(太さはそのまま)・中身
        static float Across(float x0, float x1, int i) { int k = Mathf.Clamp(i - 1, 0, N); return Mathf.Lerp(x0, x1, k / (float)N) + (i == 0 ? -Pad : i == Cols - 1 ? Pad : 0f); }
        void Down(Art a, int i, float[] v) { int k = Mathf.Clamp(i - 1, 0, N); Rule(v, a.top[k], a.low[k], Edge(a, k)); }
        float Edge(Art a, int k) { return Mathf.Min(stroke, (a.top[k] - a.low[k]) * .35f); }
        static void Rule(float[] v, float top, float low, float e)
        {
            float a = top - e, b = low + e; v[0] = top + Pad; v[1] = top; v[2] = a; v[3] = Mathf.Lerp(a, b, 1f / 3f); v[4] = Mathf.Lerp(a, b, 2f / 3f); v[5] = b; v[6] = low; v[7] = low - Pad;
        }

        void Fit(Art a, float alpha)
        {
            int n = Rows * Cols; if (alpha <= .003f) { if (!a.drawn) return; a.drawn = false; for (int i = 0; i < n; i++) { vs[a.first + i] = Vector3.zero; cs[a.first + i] = new Color32(255, 255, 255, 0); } return; }
            a.drawn = true; Layers++; float ppu = a.sprite.pixelsPerUnit, fx = mouth.flipX ? -1f : 1f; var col = new Color32(255, 255, 255, (byte)(alpha * 255f + .5f));
            for (int i = 0; i < Cols; i++)
            {
                int k = Mathf.Clamp(i - 1, 0, N), q = a.first + i * Rows; float x = Across(now.x0, now.x1, i) / ppu * fx, t = now.top[k], l = now.low[k];
                if (a.line) { float h = (a.top[k] - a.low[k]) * .5f, m = (t + l) * .5f; t = m + h; l = m - h; }
                Rule(dv, t, l, Mathf.Min(Edge(a.skin ?? a, k), (t - l) * .35f)); for (int j = 0; j < Rows; j++) { vs[q + j] = new Vector3(x, dv[j] / ppu, 0f); cs[q + j] = col; }
            }
        }

        // ---------------------------------------------------------------- あご
        // 頷き用のあご(OpenekoChin)があれば、そこへ足す。無いキャラには、口より下ほど大きく下がる物を、顔の輪郭から作る
        void FindChin()
        {
            chin = motion != null && motion.chin != null ? motion.chin : Find<OpenekoChin>(); if (chin != null || jaw <= 0f) return;
            SpriteRenderer head = null; foreach (var r in transform.root.GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "face_base" && r.sprite != null && r.enabled && Same(r)) head = r; if (head == null) return;
            const int g = 24; var w = new float[(g + 1) * (g + 1)]; var b = head.sprite.bounds; float m = head.transform.InverseTransformPoint(mouth.transform.position).y, top = Mathf.InverseLerp(b.min.y, b.max.y, m);
            for (int y = 0; y <= g; y++) for (int x = 0; x <= g; x++) w[y * (g + 1) + x] = top <= .02f ? 0f : LDKeyformMath.Smooth(1f - y / (float)g / top);
            head.gameObject.SetActive(false); chin = head.gameObject.AddComponent<OpenekoChin>(); chin.sprite = head; chin.weights = w; chin.weightGrid = g; head.gameObject.SetActive(true); madeChin = true;
        }
        bool Same(SpriteRenderer r) { return motion == null || r.transform.IsChildOf(motion.transform) || r.transform.IsChildOf(transform); }

        void Jaw()
        {
            if (chin == null || !chin.isActiveAndEnabled) return; float low = 0f; for (int i = 0; i <= N; i++) low = Mathf.Max(low, now.top[i] - now.low[i]);
            float d = low / mouth.sprite.pixelsPerUnit * jaw * Mathf.Abs(mouth.transform.lossyScale.y) / Mathf.Max(.0001f, Mathf.Abs(chin.transform.lossyScale.y)); if (madeChin || motion == null || motion.chin != chin) chin.drop = d; else chin.drop += d;
        }
    }
}
