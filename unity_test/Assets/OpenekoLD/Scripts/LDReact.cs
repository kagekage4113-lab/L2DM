// 光と気持ちの目の反応5つ。白目と黒目が別の絵になっている LD のキャラなら、どのキャラにも同じ決まりで効く。
//   使い方: 何もしなくてよい。再生すると、LDFace のあるアバターに自動で付く。数字を変えて残したい時・止めたい時は、アバターに自分で付けて直す(メニュー LD > 18 でも付く)。
//     1 視線回避       … 目が合い続けると、ほおを染めて、先に目をそらす。くり返すと、少しずつ慣れる
//     2 眼輪筋         … 急に明るくなると、下まぶたから目を細めて、顔も少しそむける。目が慣れると戻る
//     3 眠気(PERCLOS) … 放っておくと、まぶたが8割より閉じている時間がだんだん増え、落ちたらハッと開く。触る・話す・表情を変えると起きる
//     4 角膜反射       … 見ている物(LDEyes の「目で追う物」か、マウスの下の物)が、黒目に小さく映る
//     5 涙液メニスカス … 悲しい間、目の端に涙がたまり、いっぱいになるとほおを伝って落ちる。下まぶたのふちには、ごく薄くたまる
//   右上のメニューの「(試し)」で、1つずつその場で見られる。
//   カメラで動かしている間は、本人の目の動きが入っているので、1〜3 は止める(二重にしない)。4・5 はそのまま効く。
// 実行順 -52: LDLively(-55)の後、LDFaceDrive(-50)・LDEyes(-45)・LDFace(0)の前。
using System;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-52)]
    [DisallowMultipleComponent]
    public sealed class LDReact : MonoBehaviour
    {
        [LDLabel("使う(切ると、全部今までの目)")] public bool use = true;

        [Header("1 視線回避(見つめ合うと、照れて先にそらす)")]
        [LDLabel("使う")] public bool shy = true;
        [LDLabel("目が合ってから、そらすまで(秒)", .5f, 15f)] public float shySeconds = 3.3f;
        [Tooltip("マウスなどが目のこの近さにある時、またはまっすぐ前を見ている時を「目が合っている」とします。1 で、視線の端まで。")]
        [LDLabel("目が合っていると見なす範囲", .05f, 1f)] public float shyRange = .35f;
        [LDLabel("そらしている時間(秒)最短・最長")] public Vector2 shyAway = new Vector2(1.5f, 2.6f);
        [LDLabel("そらす大きさ(1 で、視線の端まで)", 0f, 1f)] public float shySize = .85f;
        [Tooltip("1 で、何度でも同じ秒数でそらします。大きくすると、くり返すたびに長く見つめ返せるようになります(4倍まで)。しばらく目が合わないと、元に戻ります。")]
        [LDLabel("くり返すと慣れる割合(1 で慣れない)", 1f, 3f)] public float shyUsed = 1.5f;
        [LDLabel("ほおを染める濃さ", 0f, 1f)] public float blush = .5f;
        [LDLabel("ほおの色")] public Color blushColor = new Color(1f, .42f, .42f, 1f);

        [Header("2 眼輪筋(急に明るいと、目を細める)")]
        [Tooltip("明るさは LDEyes の「6 対光反射」と同じ物(背景の色か、SetLight)を見ます。")]
        [LDLabel("使う")] public bool dazzle = true;
        [LDLabel("下まぶたを上げる量", 0f, 1f)] public float dazzleLower = 1f;
        [LDLabel("上まぶたを下ろす量", 0f, 1f)] public float dazzleUpper = .42f;
        [LDLabel("顔をそむける角度(度)", 0f, 25f)] public float dazzleTurn = 11f;
        [LDLabel("明るさに慣れる時間(秒)", .2f, 6f)] public float dazzleUsed = 1.2f;
        [LDLabel("目を開け直す時間(秒)", .1f, 4f)] public float dazzleBack = .8f;

        [Header("3 眠気(放っておくと眠くなり、落ちたらハッと開く)")]
        [LDLabel("使う")] public bool sleepy = true;
        [Tooltip("マウス・キー・声・表情・姿勢のどれも変わらない時間です。")]
        [LDLabel("眠くなり始めるまで(秒)", 3f, 600f)] public float sleepAfter = 45f;
        [LDLabel("眠くなり始めてから、落ちるまで(秒)", 5f, 600f)] public float sleepRamp = 60f;
        [LDLabel("いちばん眠い時の、まぶたの重さ", 0f, .7f)] public float sleepLid = .42f;
        [LDLabel("いちばん眠い時に、1回閉じている時間(秒)", .2f, 5f)] public float sleepShut = 1.7f;
        [LDLabel("落ちてから、ハッとするまで(秒)", .3f, 10f)] public float sleepFall = 2.4f;
        [LDLabel("頭が沈む角度(度)", 0f, 20f)] public float sleepNod = 15f;

        [Header("4 角膜反射(見ている物が、黒目に映る)")]
        [LDLabel("使う")] public bool mirror = true;
        [LDLabel("映る濃さ", 0f, 1f)] public float mirrorStrength = .18f;
        [LDLabel("映る大きさ(黒目の幅が 1)", .2f, 1f)] public float mirrorSize = .62f;
        [Tooltip("入れると、見ている物の代わりに、いつもこの絵が映ります(窓や画面の絵など)。空なら、見ている物だけが映り、何も無い所を見ている時は映りません。")]
        [LDLabel("いつも映す絵(空なら、見ている物)")] public Texture mirrorPicture;
        [LDLabel("1秒に描き直す回数", 1f, 60f)] public float mirrorRate = 12f;

        [Header("5 涙液メニスカス(悲しいと、目の端にたまって、ほおを伝って落ちる)")]
        [LDLabel("使う")] public bool tears = true;
        [LDLabel("目の端にたまる厚さ(目の高さが 1)", 0f, .6f)] public float tearCorner = .3f;
        [LDLabel("下のふちにたまる厚さ(目の高さが 1)", 0f, .6f)] public float tearLine = .045f;
        [LDLabel("ほおを伝って落とす")] public bool tearRun = true;
        [Tooltip("目の端のたまり方(0〜1)が、ここまで来るとこぼれます。大きくすると、しょんぼりの時だけ落ちるようになります(困り顔だけの時は、下の「困り顔だけの時のたまり方」までしかたまりません)。")]
        [LDLabel("こぼれ始めるたまり方", .1f, 1f)] public float tearSpill = .65f;
        [LDLabel("こぼれてから、次がこぼれるまで(秒)", .5f, 30f)] public float tearAgain = 5f;
        [LDLabel("しずくの大きさ(目の高さが 1)", .05f, .4f)] public float tearDrop = .18f;
        [LDLabel("ほおを伝う時間(秒)", .3f, 6f)] public float tearSlide = 1.5f;
        [LDLabel("伝った跡が乾くまで(秒)", .1f, 10f)] public float tearTrail = 2.2f;
        [Tooltip("表情「困り」だけの時の量です。姿勢「しょんぼり」の間は 1 までたまります(poses.json の tears)。「悩む」の間はたまりません。")]
        [LDLabel("困り顔だけの時のたまり方", 0f, 1f)] public float tearSad = .7f;
        [LDLabel("ふだんのたまり方", 0f, 1f)] public float tearBase = 0f;
        [LDLabel("たまるのにかかる時間(秒)", .2f, 20f)] public float tearFill = 4f;
        [LDLabel("引くのにかかる時間(秒)", .2f, 20f)] public float tearDry = 3f;
        [LDLabel("涙の色と濃さ")] public Color tearColor = new Color(.72f, .88f, 1f, .6f);

        /// <summary>直近30秒のうち、まぶたが8割より閉じていた割合(0〜1)。眠いほど増える。</summary>
        public float Perclos { get; private set; }
        /// <summary>いまの眠さ(0〜1)・まぶしさ(0〜1)・涙のたまり方(0〜1)・ほおの赤み(0〜1)・映り込みの濃さ(0〜1)。</summary>
        public float Drowsy { get; private set; }
        public float Dazzled { get { return glare; } }
        public float Wet { get; private set; }
        public float Blush { get { return red; } }
        public float Mirrored { get { return shown; } }
        /// <summary>照れて目をそらしているか。</summary>
        public bool Shying { get { return shyStep == 1; } }
        /// <summary>悲しさを外から決める(0〜1)。マイナスで、表情と姿勢から決めるのに戻す。</summary>
        public void SetSad(float level) { sad = level < 0f ? -1f : Mathf.Clamp01(level); }
        /// <summary>ほおを染める濃さを、外から足す(0〜1。LDActor が、言葉で足した動きの blush を毎コマ入れる)。</summary>
        [NonSerialized] public float moreBlush;
        /// <summary>照れて目をそらすのを休む(言葉で足した動きの間。身ぶりの途中で、別の照れが始まらないように)。</summary>
        [NonSerialized] public bool calm;
        /// <summary>自分から始めたしぐさ(LDIdle)の間。頭や目が動いていても、だれかに動かされたのではないので、眠くなるまでの時間を数え続ける。</summary>
        [NonSerialized] public bool idling;
        /// <summary>眠気を覚ます(話しかけられた時など)。</summary>
        public void Wake() { woken = true; }
        /// <summary>見る方向をほかが決めている間は true(LDTalk の視線)。照れて目をそらさない</summary>
        [NonSerialized] public bool led;

        LDFace face; LDEyes eyes; LDFaceDrive drive; LDPosePlayer poses; OpenekoLipSync lip; bool given;

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }

        /// <summary>場面の LDFace のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>()) if (f.GetComponentInParent<LDReact>() == null && f.GetComponentInChildren<LDReact>(true) == null) f.gameObject.AddComponent<LDReact>();
        }

        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Awake() { face = Find<LDFace>(); poses = Find<LDPosePlayer>(); lip = Find<OpenekoLipSync>(); }
        void OnDisable() { Free(); }
        void OnDestroy() { Wipe(); if (cheek != null) { Destroy(cheek.sprite.texture); Destroy(cheek.sprite); Destroy(cheek.gameObject); } if (eyeCam != null) Destroy(eyeCam.gameObject); if (view != null) { view.Release(); Destroy(view); } if (sample != null) Destroy(sample); }

        void Free()
        {
            if (!given) return; given = false; shyStep = 0; met = red = redTo = glare = glareLid = shyLid = lid = still = sink = shown = Wet = idle = Drowsy = Perclos = 0f; lidVel = sinkVel = glareVel = shyVel = 0f; asleep = shut = knows = false; gasp = -1f; tryShy = tryNap = false; Array.Clear(shutLog, 0, shutLog.Length); Array.Clear(timeLog, 0, timeLog.Length);
            if (face != null) { face.feelLid = face.feelRaise = face.feelStill = face.feelBrow = face.feelBrowIn = face.tearPx = face.reflectOn = 0f; face.tearPool = Vector2.zero; face.reflectTex = null; } if (eyes != null) eyes.shy = false; if (drive != null) drive.feelYaw = drive.feelPitch = drive.feelRoll = 0f; if (cheek != null) cheek.enabled = false; Dry();
        }

        // ---------------------------------------------------------------- 毎コマ
        static float Blend(float dt, float seconds) { return 1f - Mathf.Exp(-dt / Mathf.Max(.001f, seconds)); }
        static float Pick(float a, float b) { return UnityEngine.Random.Range(Mathf.Min(a, b), Mathf.Max(a, b)); }
        bool Acting { get { return poses != null && poses.Current != null; } }

        void Update()
        {
            if (face == null || !face.HasEyes || !face.isActiveAndEnabled) return; if (!use) { Free(); return; }
            float dt = Time.deltaTime; if (dt <= 0f) return; if (eyes == null) eyes = Find<LDEyes>(); if (drive == null) drive = Find<LDFaceDrive>();
            given = true; float self = 1f - Mathf.Clamp01(face.driveWeight);
            Dazzle(dt, self); Nap(dt, self); Shy(dt, self); Mirror(dt); Weep(dt); Cheeks(dt);
            // 重ねる: まぶたは掛け合わせ(足しすぎて閉じきらないように)、ハッとした時は見開く
            float wide = Gasp(dt), down = 1f - (1f - glareLid * dazzleUpper) * (1f - lid) * (1f - shyLid * .13f);
            face.feelLid = (down * (1f - wide) - .13f * wide) * self; face.feelRaise = (glare * dazzleLower + shyLid * .25f) * (1f - wide) * self;
            face.feelStill = still; face.feelBrow = (-3f * glare + 5f * wide - 1.5f * lid) * self; face.feelBrowIn = (-3.5f * glare + 3f * shyLid) * self;
            if (drive != null) { drive.feelYaw = side * glareLid * dazzleTurn * self; drive.feelPitch = (-.45f * glareLid * dazzleTurn - sink * sleepNod + 3f * wide) * self; drive.feelRoll = (side * glareLid * dazzleTurn * .25f + nodSide * sink * sleepNod * .35f) * self; }
        }

        // ---------------------------------------------------------------- 1 視線回避
        int shyStep; float met, limit, apart, patience = 1f, shyFor, shyLid, shyVel; bool peeked, tryShy; float shySide = 1f;
        void Shy(float dt, float self)
        {
            bool can = shy && !calm && !led && self > .5f && eyes != null && eyes.use && eyes.isActiveAndEnabled && !eyes.InThought && Drowsy < .2f && glare < .2f; if (!can && shyStep != 0) { shyStep = 0; met = 0f; }
            bool meet = can && face.Look.magnitude < shyRange; if (limit <= 0f) limit = Limit();
            if (shyStep == 0)
            {
                if (meet) { met += dt; apart = 0f; } else { met = Mathf.Max(0f, met - dt * 2f); apart += dt; if (apart > 8f && patience > 1f) { patience = 1f; limit = Limit(); } }
                redTo = can && met > limit - .5f ? .45f : 0f;      // そらす少し前から、ほおが染まり始める
                if (can && (met >= limit || tryShy)) { if (UnityEngine.Random.value < .7f) shySide = -shySide; peeked = UnityEngine.Random.value < .45f; Away(1f); }
            }
            else
            {
                redTo = 1f; shyFor -= dt; if (shyFor <= 0f) { if (shyStep == 1 && !peeked) { peeked = true; shyStep = 2; shyFor = Pick(.45f, .7f); } else if (shyStep == 2) Away(.6f); else { shyStep = 0; met = 0f; patience = Mathf.Min(4f, patience * Mathf.Max(1f, shyUsed)); limit = Limit(); } }      // ときどき、ちらっと見てから、もう一度そらす
            }
            shyLid = Mathf.SmoothDamp(shyLid, shyStep != 0 ? 1f : 0f, ref shyVel, .18f); if (shyStep == 0 && shyLid < .001f) shyLid = 0f; if (eyes != null) eyes.shy = shyStep == 1;
        }
        float Limit() { return shySeconds * patience * (patience > 1f ? Pick(.85f, 1.15f) : 1f); }
        void Away(float k) { tryShy = false; shyStep = 1; shyFor = Pick(shyAway.x, shyAway.y) * k; eyes.shyTo = new Vector2(shySide * Pick(.72f, .9f), -Pick(.3f, .5f)).normalized * shySize; }

        // ---------------------------------------------------------------- ほおの赤み(顔の輪郭の絵から、はみ出さない形で作る)
        SpriteRenderer cheek; Transform cheekOn; Vector2 cheekRest; float red, redTo; bool cheekTried;
        void Cheeks(float dt)
        {
            float redTo = Mathf.Max(this.redTo, moreBlush); red += (redTo - red) * Blend(dt, redTo > red ? .35f : 1.8f); if (redTo == 0f && red < .004f) red = 0f; float a = red * blush; if (a <= 0f) { if (cheek != null) cheek.enabled = false; return; }
            if (!cheekTried) { cheekTried = true; MakeCheeks(); } if (cheek == null) return;
            Vector2 d = (Vector2)cheekOn.InverseTransformPoint(face.EyeMiddle) - cheekRest; cheek.transform.localPosition = new Vector3(d.x, d.y, -.001f); cheek.color = new Color(blushColor.r, blushColor.g, blushColor.b, blushColor.a * a); cheek.enabled = true;      // うなずきや横向きで目がずれた分だけ、一緒にずらす
        }
        void MakeCheeks()
        {
            SpriteRenderer head = null; foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "face_base" && r.sprite != null) head = r; if (head == null) return;
            var sp = head.sprite; var px = LDIrisArt.Pixels(sp.texture); Vector2 size = (face.EyeSize(0) + face.EyeSize(1)) * .5f; if (px == null || size.x <= 0f) return; int w = (int)sp.rect.width, h = (int)sp.rect.height, x0 = (int)sp.rect.x, y0 = (int)sp.rect.y; float ppu = sp.pixelsPerUnit; cheekOn = head.transform; cheekRest = cheekOn.InverseTransformPoint(face.EyeMiddle);
            var at = new Vector2[2]; for (int s = 0; s < 2; s++) { var r = (s == 0 ? face.eyeL : face.eyeR)[0]; Vector2 p = cheekOn.InverseTransformPoint(r.transform.TransformPoint(r.sprite.bounds.center)); float away = Mathf.Sign(p.x - cheekRest.x); var c = face.IrisArt(s); if (c != null && c.width > 0f) p.x = cheekOn.InverseTransformPoint(r.transform.TransformPoint(new Vector3((c.center.x - r.sprite.pivot.x) / r.sprite.pixelsPerUnit, 0f, 0f))).x; at[s] = new Vector2(p.x * ppu + sp.pivot.x + away * size.x * .1f, p.y * ppu + sp.pivot.y - size.y * .5f - size.x * .28f); }
            float rx = size.x * .56f, ry = size.x * .33f; var o = new Color32[w * h];
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float k = 0f; for (int s = 0; s < 2; s++) { float u = (x + .5f - at[s].x) / rx, v = (y + .5f - at[s].y) / ry, q = 1f - (u * u + v * v); if (q > 0f) k = Mathf.Max(k, q * q); } o[y * w + x] = new Color32(255, 255, 255, (byte)(k * Inside(px, sp.texture.width, x0 + x, y0 + y, x0, y0, w, h) + .5f)); }
            var g = new GameObject(LDFaceTurn.Blush) { hideFlags = HideFlags.DontSave, layer = head.gameObject.layer }; g.transform.SetParent(cheekOn, false); cheek = g.AddComponent<SpriteRenderer>(); cheek.sprite = Sprite.Create(LDIrisArt.Make(o, w, h), new Rect(0, 0, w, h), new Vector2(sp.pivot.x / w, sp.pivot.y / h), ppu); cheek.sortingLayerID = head.sortingLayerID; cheek.sortingOrder = head.sortingOrder; cheek.flipX = head.flipX; cheek.enabled = false;
        }
        // 輪郭の線と、その外には塗らない(少し内側まで顔の色の所だけ)
        static float Inside(Color32[] p, int tw, int x, int y, int x0, int y0, int w, int h) { int a = 255; for (int d = 0; d < 4; d++) { int X = x + (d == 0 ? 3 : d == 1 ? -3 : 0), Y = y + (d == 2 ? 3 : d == 3 ? -3 : 0); if (X < x0 || Y < y0 || X >= x0 + w || Y >= y0 + h) return 0f; a = Mathf.Min(a, p[Y * tw + X].a); } return a; }

        // ---------------------------------------------------------------- 2 眼輪筋
        float used, glare, glareTo, glareLid, glareVel, side = 1f; bool knows;
        void Dazzle(float dt, float self)
        {
            float level = eyes != null ? eyes.LightLevel() : .5f; if (!knows) { knows = true; used = level; } float gap = level - used; used += gap * Blend(dt, gap > 0f ? dazzleUsed : 3f);
            float want = dazzle && self > .5f ? Mathf.Clamp01((gap - .07f) / .25f) : 0f; if (want > .35f && glare < .08f && glareTo <= .35f) { float x = face.Look.x; side = Mathf.Abs(x) > .25f ? -Mathf.Sign(x) : UnityEngine.Random.value < .5f ? -1f : 1f; if (face.autoBlink) face.BlinkNow(); woken = true; } glareTo = want;
            glare += (want - glare) * Blend(dt, want > glare ? .06f : dazzleBack * .5f); if (want == 0f && glare < .002f) glare = 0f;      // 下まぶたが先、上まぶたと顔は少し遅れる
            glareLid = Mathf.SmoothDamp(glareLid, glare, ref glareVel, .11f); if (glare == 0f && glareLid < .001f) glareLid = 0f;
        }

        // ---------------------------------------------------------------- 3 眠気
        float idle, clock, hold, closed, lid, still, lidVel, sink, sinkVel, gasp = -1f, nodSide = 1f; bool shut, asleep, woken, tryNap; Vector3 lastMouse; LDFace.Expression lastFace; int lastPose; Vector3 lastTarget;
        readonly float[] shutLog = new float[30], timeLog = new float[30]; int logAt;
        void Nap(float dt, float self)
        {
            bool moved = Moved(); bool can = sleepy && (idling || self > .5f && !Acting) && (eyes == null || !eyes.InThought);
            if (!can || moved && !tryNap) { if (Drowsy > .3f && (shut || lid > .5f)) Startle(); idle = 0f; shut = asleep = tryNap = false; clock = 0f; } else idle += tryNap ? dt * Mathf.Max(1f, sleepRamp / 20f) : dt;
            float d = can ? Mathf.Clamp01((idle - sleepAfter) / Mathf.Max(1f, sleepRamp)) : 0f; Drowsy = d; float want = 0f, slow = .12f;
            if (d > 0f)
            {
                clock -= dt; if (!shut && clock <= 0f && lid < sleepLid + .15f) { shut = true; asleep = d >= 1f; closed = 0f; hold = asleep ? sleepFall : Mathf.Lerp(.25f, sleepShut, d) * Pick(.8f, 1.2f); nodSide = asleep && UnityEngine.Random.value < .5f ? -nodSide : nodSide; }
                else if (shut) { if (lid >= .8f) closed += dt; if (closed >= hold) { shut = false; clock = Mathf.Lerp(6f, 1.5f, d) * Pick(.7f, 1.3f); if (asleep) { asleep = tryNap = false; idle = sleepAfter + sleepRamp * .45f; clock = 3f; Startle(); } } }
                want = shut ? 1f : sleepLid * d; slow = want > lid ? Mathf.Lerp(.1f, .26f, d) : Mathf.Lerp(.12f, .32f, d);
            }
            if (gasp >= 0f) { want = 0f; slow = .03f; }
            lid = Mathf.SmoothDamp(lid, want, ref lidVel, slow); if (want == 0f && lid < .001f) lid = 0f;
            float low = d <= 0f || gasp >= 0f ? 0f : shut ? asleep ? 1f : .4f * d : .18f * d; sink = Mathf.SmoothDamp(sink, low, ref sinkVel, gasp >= 0f ? .07f : asleep ? .7f : .45f); if (low == 0f && Mathf.Abs(sink) < .001f) sink = 0f;
            still = asleep || gasp >= 0f ? Mathf.MoveTowards(still, 1f, dt / (gasp >= 0f ? .04f : .8f)) : Mathf.MoveTowards(still, 0f, dt / .3f);      // 寝ている間に黒目を真ん中へ戻しておく
            // 30秒の窓を1秒ずつの箱に分けて、8割より閉じていた時間を数える
            timeLog[logAt] += dt; if (lid >= .8f) shutLog[logAt] += dt; if (timeLog[logAt] >= 1f) { logAt = (logAt + 1) % timeLog.Length; timeLog[logAt] = shutLog[logAt] = 0f; } float a = 0f, b = 0f; for (int i = 0; i < timeLog.Length; i++) { a += shutLog[i]; b += timeLog[i]; } Perclos = b > 0f ? a / b : 0f;
        }
        bool Moved()
        {
            bool m = woken || Input.anyKey || (Input.mousePosition - lastMouse).sqrMagnitude > 4f; woken = false; lastMouse = Input.mousePosition; if (face.expression != lastFace) { m = true; lastFace = face.expression; } if (poses != null && poses.Started != lastPose) { m = true; lastPose = poses.Started; }
            if (lip != null && lip.isActiveAndEnabled && lip.Open > .05f) m = true; if (eyes != null && eyes.target != null) { var p = eyes.target.position; if ((p - lastTarget).sqrMagnitude > 1e-6f) m = true; lastTarget = p; } return m;
        }
        void Startle() { gasp = 0f; blinks = 0; }
        int blinks;
        // ハッと開く: すぐ見開いて、少し止まり、まばたきをして落ち着く。返り値は見開きの強さ
        float Gasp(float dt)
        {
            if (gasp < 0f) return 0f; gasp += dt; if (blinks == 0 && gasp > .62f) { blinks = 1; face.BlinkNow(); } if (blinks == 1 && gasp > .95f) { blinks = 2; face.BlinkNow(); }
            float k = gasp < .07f ? gasp / .07f : gasp < .5f ? 1f : 1f - (gasp - .5f) / .6f; if (k <= 0f) { gasp = -1f; return 0f; } return k * k * (3f - 2f * k);
        }

        // ---------------------------------------------------------------- 4 角膜反射
        Camera eyeCam; RenderTexture view; Texture2D sample; float shown, drawIn, lookIn, sampleFor; bool others; Renderer[] mine = new Renderer[0]; bool[] was = new bool[0];
        void Mirror(float dt)
        {
            Texture tex = null; bool see = false; sampleFor -= dt;
            if (mirror && sampleFor > 0f) { tex = sample; see = true; }
            else if (mirror && mirrorPicture != null) { tex = mirrorPicture; see = true; }
            else if (mirror) { see = Look(dt); tex = view; }
            shown = Mathf.MoveTowards(shown, see ? 1f : 0f, dt / .25f); if (see) face.reflectTex = tex; face.reflectOn = shown * mirrorStrength; face.reflectSize = mirrorSize; if (shown <= 0f) face.reflectTex = null;
        }
        // 見ている所を、アバターを抜いて、小さなカメラで描く
        bool Look(float dt)
        {
            var main = Camera.main; var aim = eyes != null ? eyes.target : null; if (main == null || aim == null && !face.followMouse || eyes != null && (eyes.Averting || eyes.shy)) return false;
            if ((lookIn -= dt) <= 0f) { lookIn = 1f; others = false; foreach (var r in FindObjectsOfType<Renderer>()) if (r.enabled && !r.transform.IsChildOf(transform)) { others = true; break; } } if (!others) return false;
            Vector3 eye = face.EyeMiddle, at; float half, high = FaceHigh();
            if (aim != null) { bool any = false; var b = new Bounds(aim.position, Vector3.zero); foreach (var r in aim.GetComponentsInChildren<Renderer>()) if (r.enabled) { if (any) b.Encapsulate(r.bounds); else b = r.bounds; any = true; } if (!any) return false; at = b.center; half = Mathf.Max(b.extents.x, b.extents.y, .01f) * 1.5f; }
            else { var m = Input.mousePosition; m.z = Mathf.Abs(Vector3.Dot(eye - main.transform.position, main.transform.forward)); at = main.ScreenToWorldPoint(m); half = high * .45f; if (((Vector2)(at - eye)).magnitude < high * .8f) return false; }      // 顔の近くを見ている時(目が合っている時)は、映さない
            if ((drawIn -= dt) > 0f && view != null && shown > 0f) return true; drawIn = 1f / Mathf.Max(1f, mirrorRate);
            if (view == null) view = new RenderTexture(64, 64, 16, RenderTextureFormat.ARGB32) { name = "eye_reflect", hideFlags = HideFlags.DontSave, wrapMode = TextureWrapMode.Clamp };
            if (eyeCam == null) { eyeCam = new GameObject("LD_目に映る物のカメラ") { hideFlags = HideFlags.HideAndDontSave }.AddComponent<Camera>(); eyeCam.enabled = false; }
            eyeCam.CopyFrom(main); eyeCam.enabled = false; eyeCam.targetTexture = view; eyeCam.rect = new Rect(0, 0, 1, 1); eyeCam.orthographic = true; eyeCam.orthographicSize = half; eyeCam.aspect = 1f; eyeCam.clearFlags = CameraClearFlags.SolidColor; eyeCam.backgroundColor = new Color(0, 0, 0, 0); eyeCam.allowHDR = eyeCam.allowMSAA = false;
            var f = main.transform.forward; eyeCam.transform.rotation = main.transform.rotation; eyeCam.transform.position = at - f * Mathf.Max(1f, Vector3.Dot(at - main.transform.position, f));
            mine = GetComponentsInChildren<Renderer>(); if (was.Length < mine.Length) was = new bool[mine.Length]; for (int i = 0; i < mine.Length; i++) { was[i] = mine[i].forceRenderingOff; mine[i].forceRenderingOff = true; } try { eyeCam.Render(); } finally { for (int i = 0; i < mine.Length; i++) mine[i].forceRenderingOff = was[i]; }
            return true;
        }
        float faceHigh; float FaceHigh() { if (faceHigh > 0f) return faceHigh; foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "face_base" && r.sprite != null) faceHigh = r.sprite.bounds.size.y * Mathf.Abs(r.transform.lossyScale.y); if (faceHigh <= 0f) faceHigh = (face.eyeR[0].transform.position - face.eyeL[0].transform.position).magnitude * 3f + .01f; return faceHigh; }

        // ---------------------------------------------------------------- 5 涙液メニスカス
        float sad = -1f, blinkWas, trySad; bool wiped;
        void Weep(float dt)
        {
            float want = 0f; trySad -= dt; var p = poses != null ? poses.Current : null;
            if (tears) { want = tearBase; if (sad >= 0f) want = Mathf.Max(want, sad); else { if (p != null) want = Mathf.Max(want, p.tears); if (face.expression == LDFace.Expression.Sad && (p == null || !p.avert) && (eyes == null || !eyes.InThought)) want = Mathf.Max(want, tearSad * Mathf.Clamp01(face.expressionStrength)); } if (trySad > 0f) want = 1f; }
            Wet = Mathf.MoveTowards(Wet, want, dt / Mathf.Max(.05f, want > Wet ? tearFill : tearDry)); float b = face.BlinkDepth; if (b > .9f) { if (!wiped) { wiped = true; Wet = Mathf.Max(Mathf.Min(Wet, want * .55f), Wet * .8f); } } else if (b < .1f) wiped = false;      // まばたきで、少し減る
            float tall = (face.EyeSize(0).y + face.EyeSize(1).y) * .5f; face.tearPx = Ease(Wet) * tearLine * tall; face.tearTime = Time.time; face.tearColor = tearColor;
            // 目の端: 左右別々にたまり、いっぱいになると1しずくこぼれて減る。次は、またたまってから
            for (int s = 0; s < 2; s++)
            {
                if (spill[s] > 0f) { spill[s] -= dt; pool[s] += (.12f - pool[s]) * Blend(dt, .22f); if (spill[s] <= 0f) fresh[s] = false; }
                else if (want > pool[s]) { float fill = (fresh[s] ? 1f / Mathf.Max(.05f, tearFill) : Mathf.Max(.05f, tearSpill - .12f) / Mathf.Max(.1f, tearAgain)) * (s == lead ? 1f : .8f); pool[s] = Mathf.Min(want, pool[s] + dt * fill); if (tearRun && pool[s] >= Mathf.Min(1f, tearSpill) && Start(s, tall)) spill[s] = .6f; }
                else pool[s] = Mathf.MoveTowards(pool[s], want, dt / Mathf.Max(.05f, tearDry));
                if (want <= 0f && pool[s] <= 0f && !fresh[s]) { fresh[s] = true; lead = UnityEngine.Random.value < .5f ? 0 : 1; }
            }
            face.tearPool = new Vector2(Ease(pool[0]), Ease(pool[1])) * tearCorner * tall; Run(dt);
        }

        static float Ease(float k) { return k * k * (3f - 2f * k); }

        // ほおを伝う涙: face_base と同じ大きさの透明な絵を下に1枚置き、しずくと、ぬれた跡だけを描く(顔を向けると一緒に曲がる)。あごの端まで来たら離れて、まっすぐ落ちる
        readonly float[] pool = new float[2], spill = new float[2]; readonly bool[] fresh = { true, true }; int lead;
        const int Fine = 2; SpriteRenderer stream; Transform streamOn; Vector2 streamRest; bool streamTried; readonly Path[] path = new Path[2]; readonly SpriteRenderer[] fall = new SpriteRenderer[2]; readonly float[] fallV = new float[2], fallT = new float[2]; Sprite bead;
        sealed class Path { public float[] x, wet; public bool on, dirty; public float y, swell, hold, r; public int top, n, x0, w, h; public Color32[] buf; }      // x・wet: 出発点から下へ1画素ごとの、道の真ん中と、ぬれ具合
        /// <summary>いま、ほおを伝っている涙があるか(0 = 画面の左の目)。</summary>
        public bool Running(int s) { return path[s] != null && path[s].on; }
        /// <summary>目の端のたまり方(0〜1)。</summary>
        public float Pool(int s) { return pool[s]; }

        bool Start(int s, float tall)
        {
            if (!streamTried) { streamTried = true; MakeStream(tall); } var p = path[s]; if (p == null || p.on) return false; p.on = true; p.y = p.swell = p.hold = 0f; p.r = Mathf.Max(1f, tearDrop * tall * .5f * Fine); return true;
        }
        void MakeStream(float tall)
        {
            SpriteRenderer head = null; foreach (var r in GetComponentsInChildren<SpriteRenderer>(true)) if (r.name == "face_base" && r.sprite != null) head = r; if (head == null) return; var sp = head.sprite; var px = LDIrisArt.Pixels(sp.texture); if (px == null) return;
            int w = (int)sp.rect.width, h = (int)sp.rect.height, ox = (int)sp.rect.x, oy = (int)sp.rect.y, tw = sp.texture.width; float ppu = sp.pixelsPerUnit; streamOn = head.transform; streamRest = streamOn.InverseTransformPoint(face.EyeMiddle);
            Func<int, int, bool> skin = (x, y) => x >= 0 && y >= 0 && x < w && y < h && px[(oy + y) * tw + ox + x].a > 128;
            for (int s = 0; s < 2; s++)
            {
                Vector2 from = streamOn.InverseTransformPoint(face.TearSpot(s)); from = new Vector2(from.x * ppu + sp.pivot.x, from.y * ppu + sp.pivot.y); int y = Mathf.Clamp((int)from.y, 0, h - 1); var xs = new System.Collections.Generic.List<float>(); float share = 0f, mid = 0f, half = 0f;
                // 道: まっすぐ下りる線と、ほおの丸みに沿う線の間。輪郭の端まで
                for (int i = 0; y - i >= 0; i++)
                {
                    int l = (int)from.x, r = l; if (i > 0) { l = r = (int)xs[xs.Count - 1]; } if (!skin(l, y - i)) break; while (skin(l - 1, y - i)) l--; while (skin(r + 1, y - i)) r++; float c = (l + r) * .5f, a = Mathf.Max(1f, (r - l) * .5f); if (i == 0) { mid = c; half = a; share = (from.x - c) / a; } else { mid += (c - mid) * .15f; half += (Mathf.Min(a, half) - half) * .15f; }
                    float x = Mathf.Lerp(from.x, mid + share * half, .6f); if (!skin((int)x + (s == 0 ? -2 : 2), y - i)) break; xs.Add(x);
                }
                if (xs.Count < 8) continue; var p = new Path { n = xs.Count * Fine, top = (int)((from.y + .5f) * Fine) }; p.x = new float[p.n]; p.wet = new float[p.n]; float lo = float.MaxValue, hi = 0f; for (int i = 0; i < p.n; i++) { float f = i / (float)Fine; int k = Mathf.Min(xs.Count - 1, (int)f), q = Mathf.Min(xs.Count - 1, k + 1); p.x[i] = (Mathf.Lerp(xs[k], xs[q], f - k) + Mathf.Sin(f * .11f + s * 2f) * .35f) * Fine; lo = Mathf.Min(lo, p.x[i]); hi = Mathf.Max(hi, p.x[i]); }
                int edge = Mathf.CeilToInt(.4f * tall * .5f * Fine) + 3; p.x0 = Mathf.Max(0, (int)lo - edge); p.w = Mathf.Min(w * Fine, (int)hi + edge) - p.x0; p.top = Mathf.Min(p.top, h * Fine - 1); p.h = Mathf.Min(p.top + 1, p.n + edge); p.buf = new Color32[p.w * p.h]; path[s] = p;
            }
            var g = new GameObject(LDFaceTurn.Tear) { hideFlags = HideFlags.DontSave, layer = head.gameObject.layer }; g.transform.SetParent(streamOn, false); stream = g.AddComponent<SpriteRenderer>(); stream.sprite = Sprite.Create(LDIrisArt.Make(new Color32[w * h * Fine * Fine], w * Fine, h * Fine), new Rect(0, 0, w * Fine, h * Fine), new Vector2(sp.pivot.x / w, sp.pivot.y / h), ppu * Fine); stream.sortingLayerID = head.sortingLayerID; stream.sortingOrder = head.sortingOrder; stream.flipX = head.flipX; stream.enabled = false;
            // 落ちるしずく
            int R = 12; var b = new Color32[(R * 2 + 4) * (R * 4 + 4)]; for (int j = 0; j < R * 4 + 4; j++) for (int i = 0; i < R * 2 + 4; i++) b[j * (R * 2 + 4) + i] = Ink(i + .5f - R - 2f, R + 2f - j - .5f, R, 0f, 0f, 1f); var t = LDIrisArt.Make(b, R * 2 + 4, R * 4 + 4); bead = Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(.5f, (R + 2f) / t.height), R);      // 半径が 1
            for (int s = 0; s < 2; s++) { var o = new GameObject("tear_drop") { hideFlags = HideFlags.DontSave, layer = head.gameObject.layer }; fall[s] = o.AddComponent<SpriteRenderer>(); fall[s].sprite = bead; fall[s].enabled = false; fall[s].sortingLayerID = head.sortingLayerID; }
        }
        // 1画素の色。dx・dy: しずくの真ん中から(下が +)。r: しずくの半径(0 なら跡だけ)。trail: 跡の半分の幅、wet: 跡のぬれ具合
        Color32 Ink(float dx, float dy, float r, float trail, float wet, float soft)
        {
            float half = 0f; if (r > 0f) half = dy >= 0f ? dy < r ? Mathf.Sqrt(r * r - dy * dy) : 0f : dy > -2.7f * r ? r * Mathf.Pow(1f + dy / (2.7f * r), .8f) : 0f; bool drop = half > trail; float wide = Mathf.Max(half, trail); if (wide <= .05f) return new Color32(0, 0, 0, 0);
            float cover = Mathf.Clamp01((wide + .5f - Mathf.Abs(dx)) / soft) * Mathf.Clamp01(wide), n = Mathf.Abs(dx) / wide, k = drop ? 1f : wet; var c = new Color(tearColor.r, tearColor.g, tearColor.b); float a = (drop ? .5f : .26f * k) * Mathf.Clamp01(tearColor.a / .6f);
            float rim = Mathf.Clamp01((n - .5f) * 2f); if (drop && dy > 0f) rim = Mathf.Max(rim, Mathf.Clamp01((Mathf.Sqrt(dx * dx + dy * dy) / r - .6f) * 2.5f)); c = Color.Lerp(c, new Color(c.r * .62f, c.g * .74f, c.b * .88f), rim); a = Mathf.Min(1f, a + rim * (drop ? .25f : .16f * k));
            float shine = drop && r > 0f ? Mathf.Clamp01((1f - (dx / r + .32f) * (dx / r + .32f) / .07f - (dy / r + .1f) * (dy / r + .1f) / .2f) * 2f) : Mathf.Clamp01(1.3f - Mathf.Abs(dx / wide + .15f) * 3f) * .55f * k; c = Color.Lerp(c, Color.white, shine); a = Mathf.Max(a, shine * .95f) * cover; c.a = a; return c;
        }
        void Run(float dt)
        {
            if (stream == null) return; bool any = false;
            for (int s = 0; s < 2; s++)
            {
                var p = path[s]; if (p == null) continue; bool wet = false; float keep = dt / Mathf.Max(.05f, tearTrail); for (int i = 0; i < p.n; i++) { if (p.wet[i] > 0f) p.wet[i] = Mathf.Max(0f, p.wet[i] - keep); wet |= p.wet[i] > 0f; }
                float r = 0f;
                if (p.on)
                {
                    // ふちでふくらんでから、つーっと伝う。途中で少しためらい、下ほど速い。端で少し止まって、離れる
                    p.swell = Mathf.Min(1f, p.swell + dt / .4f); r = p.r * Mathf.Sqrt(p.swell); float was = p.y, u = p.y / p.n; if (p.swell >= 1f) p.y = Mathf.Min(p.n - 1f, p.y + dt * p.n / Mathf.Max(.1f, tearSlide) * (.45f + .95f * Mathf.Clamp01(u * 1.6f)) * (1f - .55f * Mathf.Exp(-(u - .38f) * (u - .38f) / .004f)) * 1.25f);
                    for (int i = (int)was; i <= (int)p.y; i++) p.wet[i] = 1f; wet = true;
                    if (p.y >= p.n - 1f) { p.hold += dt; if (p.hold > .14f) { p.on = false; r = 0f; Drop(s, p); } }
                }
                if (wet || p.dirty) { Draw(p, r); p.dirty = wet; } any |= wet;
                // 落ちるしずく
                var f = fall[s]; if (f != null && f.enabled) { fallT[s] += dt; float high = FaceHigh(); fallV[s] += 5.5f * high * dt; f.transform.position += Vector3.down * (fallV[s] * dt); float a = 1f - Mathf.Clamp01((fallT[s] - .35f) / .3f); f.color = new Color(1f, 1f, 1f, a); if (a <= 0f) f.enabled = false; }
            }
            if (any) { Vector2 d = (Vector2)streamOn.InverseTransformPoint(face.EyeMiddle) - streamRest; stream.transform.localPosition = new Vector3(d.x, d.y, -.002f); } stream.enabled = any;
        }
        void Draw(Path p, float r)
        {
            Array.Clear(p.buf, 0, p.buf.Length); int y0 = p.top - p.h + 1; float trail = p.r * .36f;
            for (int j = 0; j < p.h; j++)
            {
                float down = p.h - 1 - j; int i = Mathf.Min(p.n - 1, (int)down); float w = (int)down < p.n ? p.wet[i] : 0f, dy = down - p.y; bool near = r > 0f && dy < r + 1f && dy > -2.8f * r; if (w <= 0f && !near) continue; float half = w > 0f ? trail * (.45f + .55f * w) : 0f, reach = Mathf.Max(half, near ? r : 0f) + 1.5f; if (r > 0f && dy > 0f) half = 0f;
                for (int x = Mathf.Max(p.x0, (int)(p.x[i] - reach)); x <= p.x[i] + reach && x < p.x0 + p.w; x++) p.buf[j * p.w + x - p.x0] = Ink(x + .5f - p.x[i], dy, near ? r : 0f, half, w, 1f);
            }
            stream.sprite.texture.SetPixels32(p.x0, y0, p.w, p.h, p.buf); stream.sprite.texture.Apply(false);
        }
        // 涙の絵の中の点(px、左下から)が、いま画面のどこに見えているか。顔を横へ向けて網目で曲げている間は、その網目から読む
        Vector3 Bent(float x, float y)
        {
            var sp = stream.sprite; float u = x / sp.texture.width, v = y / sp.texture.height; var flat = stream.transform.TransformPoint(new Vector3((x - sp.pivot.x) / sp.pixelsPerUnit, (y - sp.pivot.y) / sp.pixelsPerUnit, 0f));
            foreach (var mf in GetComponentsInChildren<MeshFilter>())
            {
                if (!mf.name.StartsWith(LDFaceTurn.Tear + " ", StringComparison.Ordinal) || mf.sharedMesh == null) continue; var mr = mf.GetComponent<MeshRenderer>(); if (mr == null || !mr.enabled) continue; var uv = mf.sharedMesh.uv; var at = mf.sharedMesh.vertices; var t = mf.sharedMesh.triangles;
                for (int i = 0; i + 2 < t.Length; i += 3)
                {
                    Vector2 a = uv[t[i]], b = uv[t[i + 1]] - a, c = uv[t[i + 2]] - a; float d = b.x * c.y - b.y * c.x; if (Mathf.Abs(d) < 1e-12f) continue; float k = ((u - a.x) * c.y - (v - a.y) * c.x) / d, q = (b.x * (v - a.y) - b.y * (u - a.x)) / d; if (k < -1e-3f || q < -1e-3f || k + q > 1.001f) continue;
                    return mf.transform.TransformPoint(at[t[i]] * (1f - k - q) + at[t[i + 1]] * k + at[t[i + 2]] * q);
                }
            }
            return flat;
        }
        void Drop(int s, Path p)
        {
            var f = fall[s]; if (f == null) return; var sp = stream.sprite; float ppu = sp.pixelsPerUnit; f.transform.position = Bent(p.x[p.n - 1], p.top - (p.n - 1)); float k = p.r / ppu * Mathf.Abs(stream.transform.lossyScale.y); f.transform.localScale = new Vector3(k, k, 1f); int order = stream.sortingOrder; foreach (var q in GetComponentsInChildren<Renderer>()) order = Mathf.Max(order, q.sortingOrder); f.sortingOrder = order + 1; fallV[s] = fallT[s] = 0f; f.color = Color.white; f.enabled = true;
        }
        // 涙を全部消す
        void Dry()
        {
            for (int s = 0; s < 2; s++) { pool[s] = spill[s] = 0f; fresh[s] = true; var p = path[s]; if (p != null) { p.on = false; Array.Clear(p.wet, 0, p.n); if (p.dirty && stream != null) { Draw(p, 0f); p.dirty = false; } } if (fall[s] != null) fall[s].enabled = false; } if (stream != null) stream.enabled = false;
        }
        void Wipe() { if (stream != null) { Destroy(stream.sprite.texture); Destroy(stream.sprite); Destroy(stream.gameObject); } if (bead != null) { Destroy(bead.texture); Destroy(bead); } foreach (var f in fall) if (f != null) Destroy(f.gameObject); }

        // ---------------------------------------------------------------- 試し
        [ContextMenu("1 照れて目をそらす(試し)")] void TryShy() { tryShy = true; }
        [ContextMenu("2 まぶしくする・3秒(試し)")] void TryBright() { if (eyes == null) return; CancelInvoke("Back"); eyes.SetLight(1f); Invoke("Back", 3f); }
        void Back() { if (eyes != null) eyes.SetLight(-1f); }
        [ContextMenu("3 眠くする(試し)")] void TryNap() { tryNap = true; idle = sleepAfter; }
        [ContextMenu("4 夕焼けの街を瞳に映す・8秒(試し)")] void TryMirror() { if (sample == null) sample = Sunset(64); sampleFor = 8f; }
        [ContextMenu("5 涙をためて流す・12秒(試し)")] void TryTears() { trySad = 12f; }

        /// <summary>映り込みを試すための絵(夕焼けの街)。</summary>
        public static Texture2D Sunset(int n)
        {
            var c = new Color32[n * n]; int[] roof = { 22, 34, 27, 42, 30, 20, 38, 46, 26, 33 };
            for (int y = 0; y < n; y++) for (int x = 0; x < n; x++)
            {
                float u = (x + .5f) / n, v = (y + .5f) / n; int k = Mathf.Min(9, (int)(u * 10f)); var q = Color.Lerp(new Color(1f, .62f, .3f), new Color(.38f, .3f, .62f), Mathf.Clamp01((v - .3f) / .7f)); float sun = (new Vector2(u - .62f, v - .66f)).magnitude; if (sun < .13f) q = new Color(1f, .93f, .66f);
                if (v < roof[k] / 100f + .06f) { q = new Color(.17f, .13f, .26f); float wx = u * 30f - Mathf.Floor(u * 30f), wy = v * 16f - Mathf.Floor(v * 16f); if (wx > .3f && wx < .75f && wy > .3f && wy < .75f && (k * 7 + (int)(v * 16f) * 3) % 4 == 0) q = new Color(1f, .8f, .4f); } c[y * n + x] = q;
            }
            return LDIrisArt.Make(c, n, n);
        }
    }
}
