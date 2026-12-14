// つまめる網目の布(スカート・ケープ)。Python の ld/autorig/meshcloth.py と同じ計算。
//
// 今の OpenekoCloth は、網の点がそれぞれ「元の形へ戻るばね(行き過ぎて戻る)」で引かれ、つまむと全体に速さを足すだけなので、
// 触るとプリンのようにぷるんと揺れる。こちらは次のようにする:
//   1) 絵の上の四角い網(透明なマスは使わない)の点どうしを、縦横・ななめ・1 つとばしでつなぐ。
//      つなぎは「元の長さより伸びない」だけを守る(縮むのは自由 = 布はたるむ・寄る)。
//   2) 点を動かすのは、重さ・風・体の動きの反動・指 と、元の形へ戻る「行き過ぎないばね」。
//   3) 腰(肩)の固定線より上は体と一緒に動く。固定線の下は少しの幅でなじませる。
//      固定線は Python が絵の形から作った Layout/autocloth_<部品名>.json から読む(無ければ根元から 6% を固定)。
//   4) 固定点からの「引きひも」: 自由な点は、同じ絵のかたまりの固定点から、元の距離より遠くへは垂れない。
//   5) つまむ(LDPoke から): いちばん近い点を指に合わせ、まわり(指の腹の広さ)も距離に応じてついて来る。
//      裾をつまんで上げると、裾が弧を描いて持ち上がり、上の布は寄ってたるむ。離すと行き過ぎずに戻る。
//   6) 透明なすき間をはさんだ別の絵のかたまり(左右に分かれたケープなど)どうしはつながない。
//   7) 元より上へ持ち上がった三角形ほど手前に描く(めくれた裾が上に来る)。
//   8) 落ち影・裏地(LDSwayFollow)は DisplacementAt で「その場所が今どれだけ動いたか」を聞く。
//   9) 体を囲むスカートの後ろの布(脚の奥の側、ld.py が前のスカートの絵から作る skirt_back)は、「前の布」に
//      前のスカートの LDMeshCloth を入れる。毎フレーム、前の布を先に動かし、後ろの布の左右の端(行ごとに、端ほど強く)を
//      前の布の動き(DisplacementAt)に合わせてから、後ろの布を動かす。真ん中は前とは別に揺れる。
//      裾より下の点は真上の裾の動き、絵の左右の外はいちばん近い絵のある列の裾の動きにする(止まっていれば 0)。
// キャラ名や部品名では分けない。動きは絵の大きさ・形と、ここの値だけで決まる。
//
// 座標は部品のローカル(上が +Y)。すべてのつなぎを同時に直して平均する(Jacobi)ので、左右の順番で結果が変わらない。
// 絵の透明度を読むには、テクスチャの Read/Write を有効にしておく(無いときは、かたまりの切り分けをしない)。
using System;
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    // Layout/autocloth_<部品名>.json(Python の ld/autorig/export.py cloth_to_dict)
    [Serializable]
    public class LDMeshClothData
    {
        public const int SupportedVersion = 1;

        public int schemaVersion;
        public string part;
        public string kind;
        public LDAutoRigImage image;
        public string coordinate;
        public string status;
        public string[] warnings;
        public float centerX;
        public int[] fixedCounts;
        public float[] fixedPoints;
        public string tieTo;       // 後ろの布のとき: 横の端をつなぐ前の布の部品名(無ければ空)
        public float tieShare;     // 横の端を前の布に合わせる幅(その行の布の幅に対する割合)
        public string legSource;   // 脚との接触(試作): 脚の形をどこから取ったか(無ければ空)
        public int[] legCounts;    // 脚ごとの行の数(画面左の脚から 2 本)
        public float[] legPoints;  // 行ごとに y, 左の縁, 右の縁(画像 px、左上原点・下が +Y。y は小さい順)

        /// <summary>脚の縁のデータが使えるか(使えなければ null。脚との接触はできない)。</summary>
        public string CheckLegs()
        {
            if (legCounts == null || legPoints == null || legCounts.Length == 0) return "脚の縁のデータがありません";
            if (legCounts.Length != 2) return "脚の縁が 2 本ではありません";
            int total = 0;
            foreach (int c in legCounts) { if (c < 2) return "脚の縁の点が足りません"; total += c; }
            if (total * 3 != legPoints.Length) return "脚の縁の点の数が合いません";
            foreach (float f in legPoints) if (float.IsNaN(f) || float.IsInfinity(f)) return "脚の縁に数でない値があります";
            return null;
        }

        public static LDMeshClothData Parse(TextAsset asset, out string reason)
        {
            reason = null;
            if (asset == null) { reason = "データが入っていません"; return null; }
            LDMeshClothData d;
            try { d = JsonUtility.FromJson<LDMeshClothData>(asset.text); }
            catch (Exception e) { reason = "JSON を読めません: " + e.Message; return null; }
            if (d == null) { reason = "JSON が空です"; return null; }
            return d;
        }

        /// <summary>この絵に使ってよいか。使えないときは理由(null なら使える)。note には注意。</summary>
        public string Check(Sprite sprite, out string note)
        {
            note = null;
            if (schemaVersion != SupportedVersion) return "知らない版のデータです(schemaVersion " + schemaVersion + "、読めるのは " + SupportedVersion + ")";
            if (status == "fallback") return "解析が「このデータは使わない」と判定しています";
            if (sprite == null) return "絵(Sprite)がありません";
            if (image == null) return "データに絵の大きさがありません";
            int w = Mathf.RoundToInt(sprite.rect.width), h = Mathf.RoundToInt(sprite.rect.height);
            if (image.width != w || image.height != h)
                return "絵の大きさが違います(データ " + image.width + "×" + image.height + " / 絵 " + w + "×" + h + ")。絵を描き直したら、データも作り直してください";
            if (fixedCounts == null || fixedPoints == null) return "固定線がありません";
            int total = 0;
            foreach (int c in fixedCounts) { if (c < 2) return "固定線の点が足りません"; total += c; }
            if (total * 2 != fixedPoints.Length) return "固定線の点の数が合いません";
            foreach (float f in fixedPoints) if (float.IsNaN(f) || float.IsInfinity(f)) return "固定線に数でない値があります";
            uint hash;
            if (LDAutoRigData.TryAlphaHash(sprite, out hash))
            {
                if ((long)hash != image.alphaHash) return "絵が書き換わっています(透明度のハッシュが違う)。データを作り直してください";
            }
            else note = "絵の透明度を読めないので、絵が同じかどうかは大きさだけで確かめました";
            if (status == "review") note = (note == null ? "" : note + " / ") + "解析が「人が見て確かめる」と判定しています";
            return null;
        }

        /// <summary>固定線(画像 px、左上原点・下が +Y)。x の小さい順に並べ直して返す。</summary>
        public List<Vector2[]> FixedLines()
        {
            var res = new List<Vector2[]>();
            int k = 0;
            foreach (int c in fixedCounts)
            {
                var L = new Vector2[c];
                for (int i = 0; i < c; i++, k++) L[i] = new Vector2(fixedPoints[k * 2], fixedPoints[k * 2 + 1]);
                // 安定な並べ替え(同じ x は元の順)
                var idx = new int[c];
                for (int i = 0; i < c; i++) idx[i] = i;
                Array.Sort(idx, (a, b) => L[a].x != L[b].x ? L[a].x.CompareTo(L[b].x) : a.CompareTo(b));
                var S = new Vector2[c];
                for (int i = 0; i < c; i++) S[i] = L[idx[i]];
                res.Add(S);
            }
            return res;
        }
    }

    [DefaultExecutionOrder(10000)]
    [DisallowMultipleComponent, RequireComponent(typeof(SpriteRenderer))]
    public sealed class LDMeshCloth : MonoBehaviour
    {
        [LDLabel("固定線のデータ(Layout/autocloth_部品名.json)")] public TextAsset data;

        [Header("網")]
        [LDLabel("網の横の分け数")] public int gridColumns = 16;
        [LDLabel("網の縦の分け数")] public int gridRows = 14;
        [LDLabel("不透明とみなす境目", 0f, 1f)] public float alphaThreshold = 0.1f;
        [LDLabel("小さい絵のかたまりとみなす割合(これより小さいかたまりは、かたまりとして数えない)", 0f, 0.2f)] public float minPartShare = 0.02f;

        [Header("重さ・風・体の動き")]
        [LDLabel("重さ(下へ引く強さ。100px = 1 の単位/秒²)")] public float gravity = 25f;
        [LDLabel("風の強さ(横へ押す強さ。0 = 風なし)")] public float wind = 2f;
        [LDLabel("風の移り変わりの速さ(1 = ふつう)")] public float windSpeed = 1f;
        [LDLabel("風の波の細かさ(絵の幅にいくつ波があるか)")] public float windWave = 1.5f;
        [LDLabel("体の動きの伝わり方(1 = 物理どおり / 0 = 体にぴったりついて行く)", 0f, 1f)] public float motionGain = 1f;
        [LDLabel("空気の抵抗(大きいほど、ふわっと・すぐ止まる)")] public float airDrag = 2.5f;

        [Header("布の硬さ")]
        [LDLabel("縦横の伸びにくさ(1 = 伸びない)", 0f, 1f)] public float stretch = 1f;
        [LDLabel("ななめの伸びにくさ", 0f, 1f)] public float shear = 0.5f;
        [LDLabel("1 つとばしの伸びにくさ(折れ目の付きにくさ)", 0f, 1f)] public float bend = 0.08f;
        [LDLabel("固定点からの引きひも(1 = 元の距離より遠くへ垂れない / 0 = 使わない)", 0f, 1f)] public float tether = 1f;

        [Header("戻り方")]
        [LDLabel("元の形へ戻る速さ(秒。0 = 戻さない)")] public float restoreSeconds = 1f;
        [LDLabel("戻るときの止まり方(1 以上 = 行き過ぎない。プリンのように揺れない)")] public float restoreDamping = 1.2f;
        [LDLabel("止まったとみなす速さ")] public float quietSpeed = 0.05f;
        [LDLabel("止まったとみなすまでの時間(秒)")] public float quietSeconds = 0.3f;
        [LDLabel("止まった後、描いた形へすべって戻る速さ(秒)")] public float snapSeconds = 0.4f;

        [Header("つまむ・固定")]
        [LDLabel("つまんだ時に一緒に上がる横の広さ(絵の幅に対する割合。上の布へは、なだらかに縮めて配る)", 0f, 1f)] public float grabRadius = 0.4f;
        [LDLabel("つまんだ時の形へ寄せる強さ(大きいほど形が固い / 小さいほど布まかせ)", 0f, 1f)] public float liftFollow = 0.1f;
        [LDLabel("固定線の下で、固定から自由へなじませる幅(絵の高さに対する割合)", 0f, 0.5f)] public float pinFade = 0.06f;
        [LDLabel("作った直後に重さで落ち着かせる時間(秒)")] public float settleSeconds = 2f;
        [LDLabel("落ち着かせる時間の上限(秒。上の時間の後も、まだ動いていれば止まるまで続ける)")] public float settleMaxSeconds = 10f;
        [LDLabel("落ち着いたとみなす速さ(止まり切らないまま描いた形にすると、動かし始めに垂れて戻る)")] public float settleSpeed = 0.005f;

        [Header("後ろの布(体を囲むスカートの、脚の奥の側)")]
        [LDLabel("前の布(この布が脚の奥の後ろの布のとき。横の端をこの布の動きに合わせる。空 = ふつうの布)")] public LDMeshCloth frontCloth;
        [LDLabel("横の端を前の布に合わせる幅(その行の布の幅に対する割合。変えたら Play し直す)", 0f, 0.5f)] public float tieShare = 0.18f;

        [Header("脚との接触(試作。スカートの横の端が、脚の外側の縁より内へ入らないようにする)")]
        [LDLabel("脚との接触(オフ = 今まで通りの計算)")] public bool legContact = false;
        [LDLabel("強さ(入り込んだ分のどれだけを押し戻すか)", 0f, 1f)] public float contactStrength = 0.7f;
        [LDLabel("余白(脚の縁から布までのすき間。100px = 1。描いた形がこれより近い所は、描いた形のすき間まで)", 0f, 0.3f)] public float contactMargin = 0.03f;
        [LDLabel("摩擦(脚に触れている点の、縦の速さを減らす割合)", 0f, 1f)] public float contactFriction = 0.15f;
        [LDLabel("押し戻す速さの上限(100px = 1 の単位/秒。fps によらない。強い動きのときは一時的に入り込んでよい)")] public float contactMaxSpeed = 6f;
        [LDLabel("伸びでゆるめる境目(布の縦横のつなぎがこの割合まで伸びた所は、接触で押さない)", 0.01f, 0.3f)] public float contactGiveStretch = 0.05f;
        [LDLabel("つまみ中の緩和(つまんだ所の近くで、接触を弱める割合)", 0f, 1f)] public float pinchRelax = 0.9f;
        [LDLabel("離した後、接触を元の強さへ戻す時間(秒)")] public float pinchRelaxSeconds = 0.3f;
        [LDLabel("判定を表示(シーンビューに脚の外側の縁と、接触する点を描く。赤 = 入り込んでいる)")] public bool showContact = false;

        [Header("計算")]
        [LDLabel("1 フレームを何回に分けて計算するか")] public int substeps = 10;
        [LDLabel("つなぎを直すくり返し回数")] public int iterations = 6;
        [LDLabel("直しの強め(1〜1.9)", 1f, 1.9f)] public float relax = 1.5f;
        [LDLabel("点の速さの上限(暴れ防止)")] public float maxSpeed = 40f;
        [LDLabel("網をシーンビューに出す")] public bool showMesh = false;

        [NonSerialized] public string status = "";

        // LD > 13 が、この布に替えた時に止めた物・足した物(LD > 13b で元に戻す。シーンに保存される)
        [SerializeField, HideInInspector] public List<Behaviour> setupDisabled = new List<Behaviour>();
        [SerializeField, HideInInspector] public List<Behaviour> setupAdded = new List<Behaviour>();

        SpriteRenderer sr;
        SwaySpriteMesh sm;
        bool built, settling;
        Sprite builtSprite; bool builtFlipX, builtFlipY;
        int n;
        Vector2[] rest, home, p, q, img;
        float[] pin, inv, xn;
        bool[] active;
        int[] vlab;
        float[] hemPy; int[] hemCol; int[] proxy;   // 列(画素)ごとの裾(下から px)・絵の無い列が使う列・描かない点の代わりの点
        int[] la, lb, lkind; float[] restLen;
        int[] tv, tt; float[] tlen;
        int[] baseTris, drawTris; float[] triKey; int[] triOrder; int[] lastOrder;
        Vector2[] acc; float[] cnt; Vector2[] gAcc;
        float quietTime, time, lengthWorld, lastSpeed;
        bool posed;
        int grab = -1; Vector2 grabXY, grabStart; Vector2[] grabBase; float[] grabW;
        int[] tieIdx; float[] tieW; int steppedFrame = -1;
        int[] cv = new int[0], cLeg; float[] cSide, cGap, cGive, relaxW; float relaxState;   // 脚との接触(試作)
        float[][] legY, legX;
        Matrix4x4 prevL2W;

        public bool IsRunning { get { return built; } }
        public SwaySpriteMesh MeshInfo { get { return sm; } }
        public float LengthWorld { get { return lengthWorld; } }
        public bool IsGrabbing { get { return grab >= 0; } }

        void OnEnable()
        {
            sr = GetComponent<SpriteRenderer>();
            if (Application.isPlaying) Build();
        }

        void OnDisable() { Teardown(); }
        void OnDestroy() { Teardown(); }

        void Teardown()
        {
            if (sm != null) sm.DestroyRenderer();
            sm = null; built = false; grab = -1;
        }

        public void Rebuild() { Teardown(); Build(); }

        // ------------------------------------------------------------ 作る
        void Build()
        {
            built = false;
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            if (sr == null || sr.sprite == null) { status = "絵(Sprite)がありません"; return; }
            sm = new SwaySpriteMesh();
            if (!sm.Analyze(sr.sprite, sr.flipX, sr.flipY, Mathf.Clamp(gridColumns, 2, 64), Mathf.Clamp(gridRows, 2, 64), SwayRootSide.Top, true, alphaThreshold))
            {
                status = "網を作れませんでした" + (string.IsNullOrEmpty(sm.warning) ? "" : "(" + sm.warning + ")");
                sm = null; return;
            }
            sm.CreateRenderer(sr);
            builtSprite = sr.sprite; builtFlipX = sr.flipX; builtFlipY = sr.flipY;
            Sprite sp = sr.sprite;
            float W = sp.rect.width, H = sp.rect.height;
            int C = sm.cols, R = sm.rows;
            n = sm.rest.Length;
            rest = new Vector2[n]; img = new Vector2[n]; xn = new float[n];
            for (int j = 0; j <= R; j++)
                for (int i = 0; i <= C; i++)
                {
                    int v = sm.Index(i, j);
                    rest[v] = sm.rest[v];
                    img[v] = new Vector2(W * i / C, H - H * j / R);
                    xn[v] = img[v].x / Mathf.Max(1f, W);
                }
            baseTris = sm.mesh.triangles;
            active = new bool[n];
            foreach (int t in baseTris) active[t] = true;

            // 固定の重み
            string note = null;
            List<Vector2[]> lines = null;
            LDMeshClothData legData = null;
            if (data != null)
            {
                string reason;
                var d = LDMeshClothData.Parse(data, out reason);
                if (d != null) reason = d.Check(sp, out note);
                if (reason == null) { lines = d.FixedLines(); legData = d; }
                else note = "固定線のデータを使いませんでした(" + reason + ")。根元から 6% を固定にしました";
            }
            else note = "固定線のデータが無いので、根元から 6% を固定にしました";
            pin = new float[n];
            float fade = Mathf.Max(1e-6f, pinFade * H);
            for (int v = 0; v < n; v++)
            {
                if (lines != null)
                {
                    bool any = false; float best = 0f;
                    foreach (var L in lines)
                    {
                        float x = img[v].x;
                        if (x < L[0].x - 1e-6f || x > L[L.Length - 1].x + 1e-6f) continue;
                        float dd = img[v].y - Interp(x, L);
                        best = any ? Mathf.Min(best, dd) : dd; any = true;
                    }
                    if (any) pin[v] = best <= 0f ? 1f : 1f - Smooth(0f, fade, best);
                }
                else
                {
                    float t = sm.along[v];
                    pin[v] = t <= 0.06f ? 1f : 1f - Smooth(0.06f, 0.21f, t);
                }
                if (!active[v]) pin[v] = 1f;
            }
            inv = new float[n];
            for (int v = 0; v < n; v++) inv[v] = 1f - pin[v];

            // 絵のかたまり
            vlab = new int[n];
            for (int v = 0; v < n; v++) vlab[v] = -1;
            int mw, mh;
            bool[] mask = ReadMask(sp, alphaThreshold, out mw, out mh);
            int[] lab = mask == null ? null : LabelParts(mask, mw, mh, minPartShare);
            BuildFollow(mask, mw, mh, C, R);
            if (lab != null)
            {
                int Wi = Mathf.RoundToInt(W), Hi = Mathf.RoundToInt(H);
                float rx = W / C, ry = H / R;
                for (int v = 0; v < n; v++)
                {
                    if (!active[v]) continue;
                    float x = img[v].x, y = img[v].y;
                    int xa = Mathf.Max(0, (int)(x - rx)), xb = Mathf.Min(Wi, (int)(x + rx) + 1);
                    int ya = Mathf.Max(0, (int)(y - ry)), yb = Mathf.Min(Hi, (int)(y + ry) + 1);
                    float bestD = float.PositiveInfinity;
                    for (int yy = ya; yy < yb; yy++)
                        for (int xx = xa; xx < xb; xx++)
                        {
                            int l = lab[yy * Wi + xx];
                            if (l < 0) continue;
                            float dx = xx + 0.5f - x, dy = yy + 0.5f - y, dd = dx * dx + dy * dy;
                            if (dd < bestD) { bestD = dd; vlab[v] = l; }
                        }
                }
            }
            else note = (note == null ? "" : note + " / ") + "絵の透明度を読めないので、離れた絵のかたまりも1枚としてつなぎました(テクスチャの Read/Write を有効にしてください)";

            BuildLinks(C, R);
            BuildTethers(C);
            BuildTie(C, R);
            string legNote = BuildContact(legData);
            Bounds b = sr.sprite.bounds;
            lengthWorld = Mathf.Max(1e-4f, b.size.y * Mathf.Abs(transform.lossyScale.y));

            int tn = baseTris.Length / 3;
            drawTris = (int[])baseTris.Clone(); triKey = new float[tn]; triOrder = new int[tn]; lastOrder = new int[tn];
            for (int k = 0; k < tn; k++) lastOrder[k] = k;
            acc = new Vector2[n]; cnt = new float[n]; gAcc = new Vector2[n];
            grabBase = new Vector2[n]; grabW = new float[n]; relaxW = new float[n]; relaxState = 0f;

            // 重さで落ち着かせる(戻すばね・風は止める)。落ち着いた形を「描いた形」として見せる
            home = (Vector2[])rest.Clone(); p = (Vector2[])rest.Clone(); q = (Vector2[])rest.Clone();
            grab = -1; quietTime = 0f; time = 0f;
            settling = true;
            int frames = Mathf.RoundToInt(Mathf.Max(0f, settleSeconds) * 60f);
            int framesMax = Mathf.Max(frames, Mathf.RoundToInt(Mathf.Max(0f, settleMaxSeconds) * 60f));
            for (int f = 0; f < framesMax; f++)
            {
                Step(1f / 60f, false, Matrix4x4.identity, new Vector2(0f, -1f));
                if (f + 1 >= frames && lastSpeed < settleSpeed) break;   // 止まるまで落ち着かせる(Python の meshcloth と同じ)
            }
            settling = false;
            home = (Vector2[])p.Clone();
            ResetShape();
            prevL2W = transform.localToWorldMatrix;
            posed = false;   // 最初のフレームで、体の姿勢(呼吸・ゆれ・別のシーンからの続きの時刻)を受け取る。その差は「動き」にしない
            built = true;
            status = "動いています(点 " + CountActive() + "、固定 " + CountPinned() + ")" + (note == null ? "" : " / " + note) + " / 脚との接触: " + legNote;
            Apply();
        }

        int CountActive() { int c = 0; for (int v = 0; v < n; v++) if (active[v]) c++; return c; }
        int CountPinned() { int c = 0; for (int v = 0; v < n; v++) if (active[v] && pin[v] >= 1f) c++; return c; }

        static float Smooth(float e0, float e1, float x)
        {
            float t = Mathf.Clamp01((x - e0) / Mathf.Max(1e-9f, e1 - e0));
            return t * t * (3f - 2f * t);
        }

        static float Interp(float x, Vector2[] L)
        {
            if (x <= L[0].x) return L[0].y;
            int last = L.Length - 1;
            if (x >= L[last].x) return L[last].y;
            int lo = 0, hi = last;
            while (hi - lo > 1) { int mid = (lo + hi) / 2; if (L[mid].x <= x) lo = mid; else hi = mid; }
            float dx = L[hi].x - L[lo].x;
            return dx <= 0f ? L[hi].y : Mathf.Lerp(L[lo].y, L[hi].y, (x - L[lo].x) / dx);
        }

        /// <summary>不透明な画素(上の行から)。読めなければ null。</summary>
        static bool[] ReadMask(Sprite sp, float alphaThr, out int w, out int h)
        {
            w = h = 0;
            if (sp == null || sp.texture == null || !sp.texture.isReadable) return null;
            Color32[] pix;
            try { pix = sp.texture.GetPixels32(); } catch { return null; }
            int texW = sp.texture.width;
            Rect r = sp.rect;
            int x0 = Mathf.RoundToInt(r.x), y0 = Mathf.RoundToInt(r.y);
            w = Mathf.RoundToInt(r.width); h = Mathf.RoundToInt(r.height);
            if (pix == null || pix.Length < texW * (y0 + h)) return null;
            byte thr = (byte)Mathf.Clamp(Mathf.RoundToInt(alphaThr * 255f), 1, 254);
            var mask = new bool[w * h];
            for (int row = 0; row < h; row++)
            {
                int b = (y0 + h - 1 - row) * texW + x0;          // 上の行から
                for (int col = 0; col < w; col++) mask[row * w + col] = pix[b + col].a >= thr;
            }
            return mask;
        }

        /// <summary>絵のかたまり(上下左右でつながった不透明な画素)の番号。上の行から、左から順。小さいかたまりは -1。</summary>
        static int[] LabelParts(bool[] mask, int w, int h, float minShare)
        {
            var lab = new int[w * h];
            for (int i = 0; i < lab.Length; i++) lab[i] = -1;
            var sizes = new List<int>();
            var stack = new Stack<int>();
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    int s = y * w + x;
                    if (!mask[s] || lab[s] >= 0) continue;
                    int k = sizes.Count, cntPx = 0;
                    lab[s] = k; stack.Push(s);
                    while (stack.Count > 0)
                    {
                        int c = stack.Pop(); cntPx++;
                        int cy = c / w, cx = c % w;
                        if (cy > 0 && mask[c - w] && lab[c - w] < 0) { lab[c - w] = k; stack.Push(c - w); }
                        if (cy < h - 1 && mask[c + w] && lab[c + w] < 0) { lab[c + w] = k; stack.Push(c + w); }
                        if (cx > 0 && mask[c - 1] && lab[c - 1] < 0) { lab[c - 1] = k; stack.Push(c - 1); }
                        if (cx < w - 1 && mask[c + 1] && lab[c + 1] < 0) { lab[c + 1] = k; stack.Push(c + 1); }
                    }
                    sizes.Add(cntPx);
                }
            int total = 0; foreach (int z in sizes) total += z;
            total = Mathf.Max(1, total);
            for (int i = 0; i < lab.Length; i++)
                if (lab[i] >= 0 && sizes[lab[i]] < minShare * total) lab[i] = -1;
            return lab;
        }

        // ------------------------------------------------------------ ほかの絵(落ち影・裏地)を合わせる
        void BuildFollow(bool[] mask, int w, int h, int C, int R)
        {
            hemPy = null; hemCol = null;
            if (mask != null && w > 0)
            {
                hemPy = new float[w]; hemCol = new int[w];
                for (int c = 0; c < w; c++)
                {
                    hemPy[c] = -1f;
                    for (int row = h - 1; row >= 0; row--)
                        if (mask[row * w + c]) { hemPy[c] = (h - 1 - row) + 0.5f; break; }   // いちばん下の不透明な画素(下から)
                }
                int prev = -1;
                for (int c = 0; c < w; c++) { if (hemPy[c] >= 0f) prev = c; hemCol[c] = prev; }
                int next = -1;
                for (int c = w - 1; c >= 0; c--)
                {
                    if (hemPy[c] >= 0f) next = c;
                    int l = hemCol[c];
                    if (l < 0 || (next >= 0 && next - c < c - l)) hemCol[c] = next;   // 近い方(同じなら左)
                }
                if (hemCol[0] < 0) { hemPy = null; hemCol = null; }   // 絵がまったく無い
            }
            proxy = new int[n];
            for (int v = 0; v < n; v++)
            {
                proxy[v] = v;
                if (active[v]) continue;
                int i = v % (C + 1), j = v / (C + 1), best = -1, bd = int.MaxValue;
                for (int jj = 0; jj <= R; jj++)
                {
                    int u = sm.Index(i, jj);
                    if (!active[u]) continue;
                    int d = Mathf.Abs(jj - j);
                    if (d < bd) { bd = d; best = u; }                 // 近い順、同じなら下(裾の側)
                }
                if (best < 0)
                {
                    float bdist = float.PositiveInfinity;
                    for (int u = 0; u < n; u++)
                    {
                        if (!active[u]) continue;
                        float d = (rest[u] - rest[v]).sqrMagnitude;
                        if (d < bdist) { bdist = d; best = u; }
                    }
                }
                if (best >= 0) proxy[v] = best;
            }
        }

        /// <summary>部品のローカル座標の点が、今どれだけ動いたか(ローカル)。落ち影・裏地(LDSwayFollow)が使う。
        /// 裾より下の点は真上の裾の点の動き、絵の左右の外はいちばん近い絵のある列の裾の動き。止まっていれば 0。</summary>
        public Vector3 DisplacementAt(Vector3 local)
        {
            if (!built || sm == null || proxy == null) return Vector3.zero;
            int C = sm.cols, R = sm.rows;
            Vector2 r0 = rest[sm.Index(0, 0)], r1 = rest[sm.Index(C, R)];
            float fx = Mathf.Abs(r1.x - r0.x) > 1e-9f ? (local.x - r0.x) / (r1.x - r0.x) : 0f;
            float fy = Mathf.Abs(r1.y - r0.y) > 1e-9f ? (local.y - r0.y) / (r1.y - r0.y) : 0f;
            fx = Mathf.Clamp01(fx);
            if (hemPy != null)
            {
                int w = hemPy.Length;
                int c = Mathf.Clamp((int)(fx * w), 0, w - 1), k = hemCol[c];
                if (k >= 0)
                {
                    if (k != c) fx = (k + 0.5f) / w;
                    float h = builtSprite.rect.height;
                    if (h > 0f) fy = Mathf.Max(fy, hemPy[k] / h);
                }
            }
            fy = Mathf.Clamp01(fy);
            float x = fx * C, y = fy * R;
            int i = Mathf.Min((int)x, C - 1), j = Mathf.Min((int)y, R - 1);
            float uu = x - i, vv = y - j;
            Vector2 a = Off(sm.Index(i, j)), b = Off(sm.Index(i + 1, j)), c2 = Off(sm.Index(i, j + 1)), d = Off(sm.Index(i + 1, j + 1));
            Vector2 o = uu + vv <= 1f ? a * (1f - uu - vv) + b * uu + c2 * vv : d * (uu + vv - 1f) + c2 * (1f - uu) + b * (1f - vv);
            return new Vector3(o.x, o.y, 0f);
        }

        Vector2 Off(int v) { int u = proxy[v]; return p[u] - home[u]; }

        void BuildLinks(int C, int R)
        {
            var cells = new List<Vector2Int>();
            var cellset = new HashSet<long>();
            for (int t = 0; t + 5 < baseTris.Length; t += 6)
            {
                int a = baseTris[t];
                var c = new Vector2Int(a % (C + 1), a / (C + 1));
                cells.Add(c); cellset.Add(CellKey(c.x, c.y));
            }
            var keys = new HashSet<long>();
            foreach (var c in cells)
            {
                int i = c.x, j = c.y;
                int a = sm.Index(i, j), b = sm.Index(i + 1, j), cc = sm.Index(i, j + 1), d = sm.Index(i + 1, j + 1);
                AddLink(keys, a, b, 0); AddLink(keys, cc, d, 0); AddLink(keys, a, cc, 0); AddLink(keys, b, d, 0);
                AddLink(keys, a, d, 1); AddLink(keys, b, cc, 1);
            }
            foreach (var c in cells)
            {
                int i = c.x, j = c.y;
                if (cellset.Contains(CellKey(i + 1, j)))
                {
                    AddLink(keys, sm.Index(i, j), sm.Index(i + 2, j), 2);
                    AddLink(keys, sm.Index(i, j + 1), sm.Index(i + 2, j + 1), 2);
                }
                if (cellset.Contains(CellKey(i, j + 1)))
                {
                    AddLink(keys, sm.Index(i, j), sm.Index(i, j + 2), 2);
                    AddLink(keys, sm.Index(i + 1, j), sm.Index(i + 1, j + 2), 2);
                }
            }
            var sorted = new List<long>(keys);
            sorted.Sort();
            int m = sorted.Count;
            la = new int[m]; lb = new int[m]; lkind = new int[m]; restLen = new float[m];
            for (int k = 0; k < m; k++)
            {
                long key = sorted[k];
                lkind[k] = (int)(key % 3); long ab = key / 3;
                la[k] = (int)(ab / n); lb[k] = (int)(ab % n);
                restLen[k] = (rest[lb[k]] - rest[la[k]]).magnitude;
            }
        }

        static long CellKey(int i, int j) { return ((long)j << 32) | (uint)i; }

        void AddLink(HashSet<long> keys, int a, int b, int kind)
        {
            if (vlab[a] >= 0 && vlab[b] >= 0 && vlab[a] != vlab[b]) return;   // 別の絵のかたまりどうしはつながない
            int lo = Mathf.Min(a, b), hi = Mathf.Max(a, b);
            keys.Add(((long)lo * n + hi) * 3 + kind);
        }

        void BuildTethers(int C)
        {
            var fixedIdx = new List<int>();
            for (int v = 0; v < n; v++) if (active[v] && pin[v] >= 1f) fixedIdx.Add(v);
            var V = new List<int>(); var T = new List<int>(); var Ls = new List<float>();
            var pool = new List<int>(); var cand = new List<int>();
            for (int v = 0; v < n; v++)
            {
                if (!active[v] || pin[v] >= 1f || fixedIdx.Count == 0) continue;
                pool.Clear();
                if (vlab[v] >= 0) foreach (int f in fixedIdx) if (vlab[f] == vlab[v]) pool.Add(f);
                if (pool.Count == 0) pool.AddRange(fixedIdx);
                cand.Clear();
                foreach (int f in pool) if (f % (C + 1) == v % (C + 1)) cand.Add(f);
                if (cand.Count == 0) cand.AddRange(pool);
                float dmin = float.PositiveInfinity;
                foreach (int f in cand) dmin = Mathf.Min(dmin, (rest[f] - rest[v]).magnitude);
                foreach (int f in cand)
                {
                    float d = (rest[f] - rest[v]).magnitude;
                    if (d <= dmin + 1e-6f) { V.Add(v); T.Add(f); Ls.Add(d); }
                }
            }
            tv = V.ToArray(); tt = T.ToArray(); tlen = Ls.ToArray();
        }

        // ------------------------------------------------------------ 後ろの布: 横の端を前の布につなぐ
        /// <summary>点ごとの、前の布に合わせる強さ。行ごとに、その行の絵の左右の端ほど強い(1)、内側は 0。固定点は 0。</summary>
        void BuildTie(int C, int R)
        {
            tieW = new float[n];
            var idx = new List<int>();
            float share = Mathf.Max(1e-6f, tieShare);
            for (int j = 0; j <= R; j++)
            {
                float lo = float.PositiveInfinity, hi = float.NegativeInfinity;
                for (int i = 0; i <= C; i++)
                {
                    int v = sm.Index(i, j);
                    if (!active[v]) continue;
                    lo = Mathf.Min(lo, rest[v].x); hi = Mathf.Max(hi, rest[v].x);
                }
                if (lo > hi) continue;
                float span = Mathf.Max(1e-6f, hi - lo);
                for (int i = 0; i <= C; i++)
                {
                    int v = sm.Index(i, j);
                    if (!active[v] || !(inv[v] > 0f)) continue;
                    float t = Mathf.Min(1f, Mathf.Min(rest[v].x - lo, hi - rest[v].x) / Mathf.Max(1e-9f, share * span));
                    tieW[v] = 1f - t * t * (3f - 2f * t);
                    if (tieW[v] > 0f) idx.Add(v);
                }
            }
            tieIdx = idx.ToArray();
        }

        bool Tied { get { return frontCloth != null && frontCloth != this && frontCloth.isActiveAndEnabled && frontCloth.built && tieIdx != null && tieIdx.Length > 0; } }

        /// <summary>横の端を、前の布が今その場所でどれだけ動いたかに合わせる(速さも合わせる)。前の布が動いている間は「止まった」としない。</summary>
        void Tie()
        {
            if (!Tied) return;
            Transform ft = frontCloth.transform;
            for (int k = 0; k < tieIdx.Length; k++)
            {
                int v = tieIdx[k];
                Vector3 fl = ft.InverseTransformPoint(transform.TransformPoint(rest[v]));
                Vector3 d = frontCloth.DisplacementAt(fl);
                Vector2 dl = transform.InverseTransformVector(ft.TransformVector(d));
                Vector2 tgt = home[v] + dl;
                float w = tieW[v];
                p[v] += (tgt - p[v]) * w;
                q[v] += (tgt - q[v]) * w;
            }
            quietTime = Mathf.Min(quietTime, frontCloth.quietTime);
        }

        // ------------------------------------------------------------ 脚との接触(試作。Python の meshcloth.py set_legs / _contact と同じ)
        /// <summary>描いた形で、脚の外側の縁(画面左の脚は左の縁、右の脚は右の縁)より外にある自由な点を、接触する点にする。
        /// 脚の上・脚の間の布は押さない。データが無い・使えないときは接触する点 0(オンにしても今まで通り)。</summary>
        string BuildContact(LDMeshClothData d)
        {
            cv = new int[0]; legY = null; legX = null;
            if (d == null) return "データ無し(今まで通り)";
            string why = d.CheckLegs();
            if (why != null) return why + "(今まで通り)";
            int a = sm.Index(0, 0), b = sm.Index(sm.cols, sm.rows);
            float fx = (rest[b].x - rest[a].x) / (img[b].x - img[a].x), fy = (rest[b].y - rest[a].y) / (img[b].y - img[a].y);
            var V = new List<int>(); var side = new List<float>(); var leg = new List<int>(); var gap = new List<float>();
            legY = new float[2][]; legX = new float[2][];
            int k0 = 0;
            for (int k = 0; k < 2; k++)
            {
                int c = d.legCounts[k];
                float[] yi = new float[c], outer = new float[c];
                for (int i = 0; i < c; i++)
                {
                    int o = (k0 + i) * 3;
                    yi[i] = d.legPoints[o]; outer[i] = k == 0 ? d.legPoints[o + 1] : d.legPoints[o + 2];
                }
                k0 += c;
                // ローカル(上が +)へ。小さい順に並べる(画像は下が + なので逆になる)
                float[] ly = new float[c], lx = new float[c];
                for (int i = 0; i < c; i++)
                {
                    float yy = rest[a].y + (yi[i] - img[a].y) * fy, xx = rest[a].x + (outer[i] - img[a].x) * fx;
                    int j = fy < 0f ? c - 1 - i : i;
                    ly[j] = yy; lx[j] = xx;
                }
                legY[k] = ly; legX[k] = lx;
                float sd = k == 0 ? -1f : 1f;
                for (int v = 0; v < n; v++)
                {
                    if (!active[v] || !(inv[v] > 0f)) continue;
                    float x = img[v].x, y = img[v].y;
                    if (y < yi[0] || y > yi[c - 1]) continue;
                    float e = Interp1(y, yi, outer);
                    float dd = (x - e) * sd;
                    if (dd > 0f) { V.Add(v); side.Add(sd); leg.Add(k); gap.Add(dd * Mathf.Abs(fx)); }
                }
            }
            cv = V.ToArray(); cSide = side.ToArray(); cLeg = leg.ToArray(); cGap = gap.ToArray();
            cGive = new float[cv.Length];
            for (int i = 0; i < cGive.Length; i++) cGive[i] = 1f;
            return "データあり(接触する点 " + cv.Length + (string.IsNullOrEmpty(d.legSource) ? "" : "、脚の形: " + d.legSource) + ")" + (legContact ? "" : "。今はオフ");
        }

        /// <summary>xs は小さい順。範囲の外は端の値(numpy の interp と同じ)。</summary>
        static float Interp1(float x, float[] xs, float[] ys)
        {
            int c = xs.Length;
            if (x <= xs[0]) return ys[0];
            if (x >= xs[c - 1]) return ys[c - 1];
            int lo = 0, hi = c - 1;
            while (hi - lo > 1) { int m = (lo + hi) >> 1; if (xs[m] <= x) lo = m; else hi = m; }
            float t = (x - xs[lo]) / (xs[hi] - xs[lo]);
            return ys[lo] + (ys[hi] - ys[lo]) * t;
        }

        bool ContactOn { get { return legContact && !settling && cv != null && cv.Length > 0; } }

        /// <summary>接触する点 i の、脚の外側の縁(+ 余白)より内へ入り込んだ長さ(ローカル。入っていなければ負)。</summary>
        float ContactOver(int i)
        {
            int v = cv[i];
            Vector2 s = rest[v] + (p[v] - home[v]);
            float e = Interp1(s.y, legY[cLeg[i]], legX[cLeg[i]]);
            float g = Mathf.Min(contactMargin, cGap[i]);
            return g - cSide[i] * (s.x - e);
        }

        /// <summary>入り込んだ点を外へ押し戻す(強さの割合。1 回の上限 = 押し戻す速さの上限 × h)。つまんだ所の近く・布が伸びている所は弱める。</summary>
        void Contact(float h)
        {
            for (int i = 0; i < cv.Length; i++)
            {
                float over = ContactOver(i);
                if (!(over > 0f)) continue;
                int v = cv[i];
                float k = Mathf.Clamp01(contactStrength * (1f - pinchRelax * relaxW[v] * relaxState) * cGive[i]);
                float push = Mathf.Min(over * k, contactMaxSpeed * h);
                p[v].x += cSide[i] * push;
            }
        }

        void ContactFriction()
        {
            if (contactFriction <= 0f) return;
            float f = Mathf.Min(1f, contactFriction);
            for (int i = 0; i < cv.Length; i++)
            {
                if (!(ContactOver(i) > -1e-6f)) continue;
                int v = cv[i];
                q[v].y += (p[v].y - q[v].y) * f;
            }
        }

        /// <summary>縦横のつなぎが伸びている所の点は、次の計算で接触をゆるめる(つなぎ・固定が先)。伸びが境目の 4 割までは 1、境目で 0。</summary>
        void ContactGive()
        {
            for (int i = 0; i < n; i++) acc[i] = Vector2.zero;   // acc[i].x を点ごとのいちばんの伸びに使う
            for (int k = 0; k < la.Length; k++)
            {
                if (lkind[k] != 0) continue;
                int a = la[k], b = lb[k];
                float st = (p[b] - p[a]).magnitude / Mathf.Max(1e-9f, restLen[k]) - 1f;
                if (st > acc[a].x) acc[a].x = st;
                if (st > acc[b].x) acc[b].x = st;
            }
            float lim = Mathf.Max(1e-6f, contactGiveStretch);
            for (int i = 0; i < cv.Length; i++)
            {
                float t = Mathf.Clamp01((acc[cv[i]].x - 0.4f * lim) / (0.6f * lim));
                cGive[i] = 1f - t * t * (3f - 2f * t);
            }
        }

        // ------------------------------------------------------------ 形を戻す・つまむ
        public void ResetShape()
        {
            if (home == null) return;
            p = (Vector2[])home.Clone(); q = (Vector2[])home.Clone();
            grab = -1; quietTime = 0f;
            relaxState = 0f;
            if (cGive != null) for (int i = 0; i < cGive.Length; i++) cGive[i] = 1f;
            prevL2W = transform.localToWorldMatrix;
        }

        Vector2 Shown(int v) { return rest[v] + (p[v] - home[v]); }

        /// <summary>世界の点から、つまめるいちばん近い点までの距離(世界の単位)。つまめる点が無ければ +∞。</summary>
        public float DistanceTo(Vector3 worldPoint)
        {
            int v; return Nearest(worldPoint, out v);
        }

        float Nearest(Vector3 worldPoint, out int best)
        {
            best = -1;
            if (!built) return float.PositiveInfinity;
            Vector2 lp = transform.InverseTransformPoint(worldPoint);
            float bd = float.PositiveInfinity;
            for (int v = 0; v < n; v++)
            {
                if (inv[v] <= 1e-6f) continue;
                float d = (Shown(v) - lp).magnitude;
                if (d < bd) { bd = d; best = v; }
            }
            return best < 0 ? float.PositiveInfinity : bd * LocalToWorldScale();
        }

        float LocalToWorldScale()
        {
            Vector3 s = transform.lossyScale;
            return Mathf.Max(1e-6f, (Mathf.Abs(s.x) + Mathf.Abs(s.y)) * 0.5f);
        }

        /// <summary>いちばん近い点をつまむ。reachWorld より遠ければつままない。</summary>
        public bool Grab(Vector3 worldPoint, float reachWorld)
        {
            int v;
            float d = Nearest(worldPoint, out v);
            if (v < 0 || d > reachWorld) return false;
            grab = v;
            Sprite sp = sr.sprite;
            // 持ち上げる形: 横は指から離れるほどなだらかに減り、縦は固定点(腰)からの近さに比べて減る。
            // 裾を上げた分を上の布へ少しずつ縮めて配るので、網が押しつぶされて裏返らない
            float[] dfix = new float[n];
            for (int i = 0; i < n; i++) dfix[i] = float.PositiveInfinity;
            for (int k = 0; k < tv.Length; k++) if (tlen[k] < dfix[tv[k]]) dfix[tv[k]] = tlen[k];
            for (int i = 0; i < n; i++) if (float.IsInfinity(dfix[i])) dfix[i] = 0f;
            float rx = Mathf.Max(1e-6f, grabRadius * sp.rect.width / sp.pixelsPerUnit);
            for (int i = 0; i < n; i++)
            {
                float ramp = dfix[v] > 1e-9f ? Mathf.Clamp01(dfix[i] / dfix[v]) : 1f;
                float t = Mathf.Clamp01(Mathf.Abs(rest[i].x - rest[v].x) / rx);
                grabW[i] = inv[i] > 0f ? ramp * (1f - t * t * (3f - 2f * t)) : 0f;
                grabBase[i] = p[i];
            }
            grabW[v] = 1f;
            if (cv.Length > 0) { Array.Copy(grabW, relaxW, n); relaxState = 1f; }
            grabStart = p[v];
            MoveGrabLocal(Shown(v));
            return true;
        }

        /// <summary>指の位置(世界)。</summary>
        public void MoveGrab(Vector3 worldPoint)
        {
            if (grab < 0) return;
            MoveGrabLocal(transform.InverseTransformPoint(worldPoint));
        }

        void MoveGrabLocal(Vector2 shownLocal)
        {
            if (grab < 0) return;
            grabXY = shownLocal - (rest[grab] - home[grab]);
            quietTime = 0f;
        }

        public void Release() { grab = -1; }

        /// <summary>持ち上げる形へ少し寄せる(1 回の計算ごとに 1 度)。つまんだ点は指の位置。</summary>
        void Hold()
        {
            if (grab < 0) return;
            Vector2 move = grabXY - grabStart;
            for (int i = 0; i < n; i++)
            {
                float w = grabW[i];
                if (w <= 0f) continue;
                float k = Mathf.Clamp01(w * liftFollow) * inv[i];
                p[i] += (grabBase[i] + move * w - p[i]) * k;
            }
            p[grab] = grabXY;
        }

        /// <summary>つなぎを直すたびに、つまんだ点だけ指の位置へ戻す。</summary>
        void HoldPoint()
        {
            if (grab >= 0) p[grab] = grabXY;
        }

        // ------------------------------------------------------------ 計算
        void Project()
        {
            for (int i = 0; i < n; i++) { acc[i] = Vector2.zero; cnt[i] = 0f; }
            for (int k = 0; k < la.Length; k++)
            {
                int a = la[k], b = lb[k];
                float wa = inv[a], wb = inv[b], ws = wa + wb;
                float kk = lkind[k] == 0 ? stretch : (lkind[k] == 1 ? shear : bend);
                Vector2 d = p[b] - p[a];
                float L = d.magnitude;
                if (!(L > 1e-9f) || !(ws > 0f) || !(kk > 0f)) continue;   // 使わないつなぎ
                if (wa > 0f) cnt[a] += 1f;
                if (wb > 0f) cnt[b] += 1f;
                if (L <= restLen[k]) continue;                           // 縮むのは自由
                Vector2 corr = d * ((L - restLen[k]) / L * kk / ws);
                acc[a] += corr * wa; acc[b] -= corr * wb;
            }
            for (int i = 0; i < n; i++) if (cnt[i] > 0f) p[i] += acc[i] / cnt[i] * relax;
            if (tether > 0f && tv.Length > 0)
            {
                for (int i = 0; i < n; i++) { acc[i] = Vector2.zero; cnt[i] = 0f; }
                for (int k = 0; k < tv.Length; k++)
                {
                    int v = tv[k], t = tt[k];
                    Vector2 d = p[v] - p[t];
                    float L = d.magnitude;
                    float lim = tether < 1f ? tlen[k] * (2f - tether) : tlen[k];
                    if (L > lim) acc[v] -= d * ((L - lim) / L);
                    cnt[v] += 1f;
                }
                for (int i = 0; i < n; i++) if (cnt[i] > 0f) p[i] += acc[i] / cnt[i];
            }
            HoldPoint();
        }

        /// <summary>dt 秒すすめる。moved: 体が動いた(delta = 前のローカル → 今のローカル)。gdir: 世界の下向きを今のローカルで。</summary>
        void Step(float dt, bool moved, Matrix4x4 delta, Vector2 gdir)
        {
            if (dt <= 0f) return;
            if (dt > 0.1f) dt = 0.1f;
            // 離した後、つまみ中に弱めた接触を、なめらかに元の強さへ戻す
            if (cv.Length > 0 && grab < 0 && relaxState > 0f) relaxState *= Mathf.Exp(-dt / Mathf.Max(1e-6f, pinchRelaxSeconds));
            if (moved)
            {
                for (int i = 0; i < n; i++)
                {
                    float g = motionGain * inv[i];
                    if (g == 0f) continue;
                    p[i] += ((Vector2)delta.MultiplyPoint3x4(p[i]) - p[i]) * g;
                    q[i] += ((Vector2)delta.MultiplyPoint3x4(q[i]) - q[i]) * g;
                }
            }
            bool windy = wind > 0f && !settling;
            if (windy) time += dt;
            if (!windy && !settling && !moved && grab < 0 && quietTime >= quietSeconds && snapSeconds > 0f)
            {
                // 止まっている: 落ち着いた形へ、揺らさずにすべらせる
                float k = 1f - Mathf.Exp(-dt / snapSeconds);
                for (int i = 0; i < n; i++) { p[i] += (home[i] - p[i]) * k; q[i] = p[i]; }
                return;
            }
            int S = Mathf.Max(1, substeps);
            float h = dt / S;
            Vector2 g0 = gdir * gravity;
            if (windy)
            {
                float t = time * windSpeed;
                float baseW = 0.6f * Mathf.Sin(2f * Mathf.PI * 0.21f * t) + 0.4f * Mathf.Sin(2f * Mathf.PI * 0.53f * t + 1.1f);
                Vector2 side = new Vector2(-gdir.y, gdir.x);
                for (int i = 0; i < n; i++)
                {
                    float wave = 0.5f * Mathf.Sin(2f * Mathf.PI * (1.3f * t - windWave * xn[i]));
                    gAcc[i] = g0 + side * (wind * (baseW + wave));
                }
            }
            else for (int i = 0; i < n; i++) gAcc[i] = g0;
            float keep = Mathf.Exp(-airDrag * h);
            float om = (restoreSeconds > 0f && !settling) ? 1f / restoreSeconds : 0f;
            float vk = 1f / (1f + 2f * restoreDamping * om * h);
            float vmax = maxSpeed * h;
            int iters = Mathf.Max(1, iterations);
            for (int s = 0; s < S; s++)
            {
                for (int i = 0; i < n; i++)
                {
                    Vector2 v = (p[i] - q[i]) * keep;
                    if (om > 0f) v = v * vk - (p[i] - home[i]) * (om * om * h * h);
                    float sp = v.magnitude;
                    if (sp > vmax) v *= vmax / sp;
                    q[i] = p[i];
                    p[i] = p[i] + (v + gAcc[i] * (h * h)) * inv[i];
                }
                Hold();
                bool contact = ContactOn;
                for (int it = 0; it < iters; it++) { if (contact) Contact(h); Project(); }
                if (contact) { ContactFriction(); ContactGive(); }
                for (int i = 0; i < n; i++)
                {
                    float w = pin[i];
                    if (w <= 0f) continue;
                    p[i] += (rest[i] - p[i]) * w;
                    q[i] += (rest[i] - q[i]) * w;
                }
            }
            float speed = 0f;
            for (int i = 0; i < n; i++)
                speed = Mathf.Max(speed, Mathf.Max(Mathf.Abs(p[i].x - q[i].x), Mathf.Abs(p[i].y - q[i].y)));
            speed /= h;
            lastSpeed = speed;
            bool moving = windy || moved || grab >= 0 || speed > quietSpeed;
            quietTime = moving ? 0f : quietTime + dt;
        }

        void LateUpdate() { Advance(); }

        /// <summary>このフレームの分を動かす(1 フレーム 1 回)。後ろの布は、先に前の布を動かしてから横の端を合わせる。</summary>
        public void Advance()
        {
            if (!Application.isPlaying) return;
            if (steppedFrame == Time.frameCount) return;
            steppedFrame = Time.frameCount;
            if (frontCloth != null && frontCloth != this && frontCloth.isActiveAndEnabled) frontCloth.Advance();
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            if (built && (sr.sprite != builtSprite || sr.flipX != builtFlipX || sr.flipY != builtFlipY)) { Teardown(); Build(); }
            if (!built) return;
            Matrix4x4 now = transform.localToWorldMatrix;
            Matrix4x4 w2l = now.inverse;
            if (!posed) { prevL2W = now; posed = true; }   // 作った時(OnEnable)から最初のフレームまでの姿勢の変化は、布をはね上げる動きにしない
            Matrix4x4 delta = w2l * prevL2W;
            bool moved = !NearlyIdentity(delta);
            // 大きく飛んだ(瞬間移動など)ときは、形を戻す
            Vector2 jump = delta.MultiplyPoint3x4(Vector3.zero);
            if (jump.magnitude > 20f * Mathf.Max(0.01f, sm.lengthLocal)) { ResetShape(); moved = false; now = transform.localToWorldMatrix; }
            Vector2 gdir = w2l.MultiplyVector(Vector3.down);
            gdir = gdir.sqrMagnitude > 1e-12f ? gdir.normalized : new Vector2(0f, -1f);
            float dt = Time.deltaTime;
            if (dt > 0f) { Tie(); Step(dt, moved, delta, gdir); }
            prevL2W = now;
            Apply();
        }

        static bool NearlyIdentity(Matrix4x4 m)
        {
            const float e = 1e-6f;
            return Mathf.Abs(m.m00 - 1f) < e && Mathf.Abs(m.m11 - 1f) < e && Mathf.Abs(m.m01) < e && Mathf.Abs(m.m10) < e &&
                   Mathf.Abs(m.m03) < e && Mathf.Abs(m.m13) < e;
        }

        /// <summary>見せる位置 = 描いた形 + (今 − 落ち着いた形)。持ち上がった三角形ほど手前に描く。</summary>
        void Apply()
        {
            if (sm == null) return;
            sm.SyncRenderer();
            for (int i = 0; i < n; i++)
            {
                Vector2 s = Shown(i);
                sm.deformed[i] = new Vector3(s.x, s.y, sm.rest[i].z);
            }
            sm.ApplyDeformed();
            // 描く順番
            int tn = triKey.Length;
            bool anyUp = false;
            for (int k = 0; k < tn; k++)
            {
                float up = 0f;
                for (int c = 0; c < 3; c++)
                {
                    int v = baseTris[k * 3 + c];
                    up += Mathf.Max(0f, Shown(v).y - rest[v].y);
                }
                triKey[k] = up / 3f;
                if (triKey[k] > 0f) anyUp = true;
                triOrder[k] = k;
            }
            if (anyUp) Array.Sort(triOrder, (a, b) => triKey[a] != triKey[b] ? triKey[a].CompareTo(triKey[b]) : a.CompareTo(b));
            bool same = true;
            for (int k = 0; k < tn; k++) if (triOrder[k] != lastOrder[k]) { same = false; break; }
            if (same) return;
            for (int k = 0; k < tn; k++)
            {
                int t = triOrder[k];
                drawTris[k * 3] = baseTris[t * 3]; drawTris[k * 3 + 1] = baseTris[t * 3 + 1]; drawTris[k * 3 + 2] = baseTris[t * 3 + 2];
                lastOrder[k] = t;
            }
            sm.mesh.triangles = drawTris;
        }

        void OnDrawGizmosSelected()
        {
            if (!built) return;
            Matrix4x4 m = transform.localToWorldMatrix;
            if (showContact && legY != null)
            {
                Gizmos.color = new Color(1f, 0.1f, 0.1f, 1f);
                for (int k = 0; k < 2; k++)
                    for (int i = 0; i + 1 < legY[k].Length; i++)
                        Gizmos.DrawLine(m.MultiplyPoint3x4(new Vector3(legX[k][i], legY[k][i], 0f)), m.MultiplyPoint3x4(new Vector3(legX[k][i + 1], legY[k][i + 1], 0f)));
                float rc = 0.012f * LocalToWorldScale();
                for (int i = 0; i < cv.Length; i++)
                {
                    Gizmos.color = ContactOver(i) > 0.01f ? new Color(1f, 0.1f, 0.1f, 1f) : new Color(0f, 0.55f, 1f, 1f);
                    Gizmos.DrawSphere(m.MultiplyPoint3x4(Shown(cv[i])), rc);
                }
            }
            if (!showMesh) return;
            Gizmos.color = new Color(0.3f, 0.8f, 1f, 0.6f);
            for (int k = 0; k < la.Length; k++)
                if (lkind[k] == 0) Gizmos.DrawLine(m.MultiplyPoint3x4(Shown(la[k])), m.MultiplyPoint3x4(Shown(lb[k])));
            Gizmos.color = new Color(1f, 0.82f, 0f, 1f);
            float r = 0.01f * LocalToWorldScale();
            for (int v = 0; v < n; v++) if (active[v] && pin[v] >= 1f) Gizmos.DrawSphere(m.MultiplyPoint3x4(Shown(v)), r);
        }
    }
}
