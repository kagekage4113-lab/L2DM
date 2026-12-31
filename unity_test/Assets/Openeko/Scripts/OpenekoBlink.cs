// まばたき: 上まつ毛と二重の線を、少しずつ下へ下ろしながら、目の開き(マスク)を狭めて、目を閉じていく。
// 絵は「開き」と、閉じかけの4段階(f1〜f4)をあらかじめ作ってある(Parts の *_f1〜*_f4)。
// 外から: BlinkNow() すぐ1回 / SetHold(true) 閉じたままにする(寝る・笑顔の目など)
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoBlink : MonoBehaviour
    {
        [Serializable]
        public class EyeSet
        {
            public SpriteRenderer lash;          // 上まつ毛
            public SpriteRenderer crease;        // 二重の線
            public SpriteMask mask;              // 目の開き(白目と黒目の切り抜き)
            public SpriteRenderer[] hideWhenClosed;   // 完全に閉じたら隠す(白目・黒目)
            public Sprite[] lashFrames;          // [0]=開き, [1]〜[4]=閉じていく
            public Sprite[] creaseFrames;
            public Sprite[] openingFrames;
            public Sprite[] lashFine;            // 間のコマも入れた17枚(メニュー Openeko > Setup Smooth Lids で自動設定)。空でも動く(カクカクになる)
            public Sprite[] creaseFine;
            public Sprite[] openingFine;
            public TextAsset warpData;           // 連続して動かすための動きのデータ(メニュー Openeko > Setup Warp Lids で自動設定)
            public Sprite smileLash;             // 笑い目(^ ^)用のまつ毛の絵(メニュー Openeko > Setup Smile Eyes で自動設定)
        }

        public EyeSet[] eyes;

        [Header("自動まばたき")]
        public bool autoBlink = true;
        public Vector2 interval = new Vector2(2.5f, 6.0f);        // 次のまばたきまでの秒数
        [Range(0f, 1f)] public float doubleBlinkChance = 0.15f;   // 2回続けてまばたきする確率

        [Header("まばたきの速さ(秒)")]
        public float closeSeconds = 0.08f;    // 閉じるまで
        public float holdSeconds = 0f;        // 閉じたまま止まっている時間(0=止まらない。止まるとカクッと見えるので、基本は0)
        public float openSeconds = 0.12f;     // 開くまで

        [Header("まぶたの滑らかさ(「連続して動かす」は、メニュー Openeko > Setup Warp Lids で有効)")]
        public float lidGlideSeconds = 0.18f; // まぶたが「ジト目」や「閉じたまま」へ、ゆっくり動く秒数(あくび・うとうと・感情の切り替え)

        [Header("笑い目(^ ^)  開いた目の上まつ毛(アーチ形)を、目玉を隠して単独で出す")]
        public float smileShiftY = 0f;        // 笑い目の上下の微調整(プラス=上。0.01 = 元絵で1px)。基本は0でよい
        public float smileArch = 1f;          // 笑い目の縦の倍率(大きいほど太く・山なりが強くなる)
        public bool hideLowerLidInSmile = true; // 笑い目のあいだ、下まぶたの線(下まつ毛)を隠す
        public bool hideCreaseInSmile = true; // 笑い目のあいだ、二重の線を隠す

        // カメラや録画した演技の目(LDFaceDrive が毎コマ入れる。画面の左・右の開き、1=ふつう)。今のまぶたの上に重ねるので、ジト目のままでもまばたきする
        [NonSerialized] public float driveWeight, driveOpenL = 1f, driveOpenR = 1f;
        bool driven;

        bool hold;
        bool smile;
        readonly Dictionary<SpriteRenderer, Vector3[]> lashBase = new Dictionary<SpriteRenderer, Vector3[]>();
        bool busy, gliding;
        [System.NonSerialized] public System.Func<float> blinkWait;   // 次のまばたきまでの秒数を決める物(LDLively が入れる。無ければ上の範囲から)
        float nextAt;
        float restValue;                      // 開いているときの、まぶたの段階(0=ふつう 1=少し下がる 2=半分 3=ほとんど閉じる)。小数も使う
        float lidValue;                       // いま見えているまぶたの位置(0=開き 〜 4=閉じ)
        Coroutine glideCo;

        // ---- まつ毛・二重の線を「網」にして連続して動かす / 目の開きの切り抜きを、形の補間で連続して作る ----
        class Warp
        {
            public int gx, gy, K, W, H;
            public Vector2[][] lashP, creaseP;       // [コマ][頂点] 絵の中のピクセル座標
            public sbyte[] sdf;                      // 目の開きの形(符号つき距離 ×4)。内側がプラス
            public Mesh lashMesh, creaseMesh;
            public MeshRenderer lashR, creaseR;
            public Texture2D maskTex; public Sprite maskSprite; public Color32[] px;
            public Vector3[] verts; public Vector2[] uvs;
            public float lastV = -99f;
        }

        readonly Dictionary<EyeSet, Warp> warps = new Dictionary<EyeSet, Warp>();

        static Vector2[][] ReadP(BinaryReader r, int K, int N)
        {
            var a = new Vector2[K][];
            for (int k = 0; k < K; k++) { a[k] = new Vector2[N]; for (int i = 0; i < N; i++) { float x = r.ReadSingle(), y = r.ReadSingle(); a[k][i] = new Vector2(x, y); } }
            return a;
        }

        MeshRenderer MakeMesh(string name, SpriteRenderer host, int gx, int gy, out Mesh mesh)
        {
            var g = new GameObject(name);
            g.transform.SetParent(host.transform, false);
            g.transform.localPosition = Vector3.zero;
            mesh = new Mesh { name = name }; mesh.MarkDynamic();
            int n = gx * gy; var tris = new int[(gx - 1) * (gy - 1) * 6]; int t = 0;
            for (int y = 0; y < gy - 1; y++)
                for (int x = 0; x < gx - 1; x++)
                {
                    int i = y * gx + x;
                    tris[t++] = i; tris[t++] = i + gx; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + gx; tris[t++] = i + gx + 1;
                }
            mesh.vertices = new Vector3[n]; mesh.uv = new Vector2[n]; mesh.triangles = tris;
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default"));
            mr.sortingLayerID = host.sortingLayerID; mr.sortingOrder = host.sortingOrder;
            return mr;
        }

        void BuildWarp(EyeSet e)
        {
            if (e == null || e.warpData == null || e.lash == null || e.crease == null || e.mask == null) return;
            if (e.lashFine == null || e.lashFine.Length < 17 || e.creaseFine == null || e.creaseFine.Length < 17 || e.openingFrames == null || e.openingFrames.Length == 0 || e.openingFrames[0] == null) return;
            try
            {
                var w = new Warp();
                using (var ms = new MemoryStream(e.warpData.bytes))
                using (var r = new BinaryReader(ms))
                {
                    w.gx = r.ReadInt32(); w.gy = r.ReadInt32(); w.K = r.ReadInt32(); w.W = r.ReadInt32(); w.H = r.ReadInt32();
                    int N = w.gx * w.gy;
                    if (w.K != 17) { Debug.LogWarning("Openeko: まぶたの動きのデータが17コマではありません。"); return; }
                    w.lashP = ReadP(r, w.K, N); w.creaseP = ReadP(r, w.K, N);
                    var raw = r.ReadBytes(w.K * w.W * w.H); w.sdf = new sbyte[raw.Length]; Buffer.BlockCopy(raw, 0, w.sdf, 0, raw.Length);
                }
                int n = w.gx * w.gy; w.verts = new Vector3[n]; w.uvs = new Vector2[n];
                w.lashR = MakeMesh(e.lash.name + "_lash_warp", e.lash, w.gx, w.gy, out w.lashMesh);
                w.creaseR = MakeMesh(e.crease.name + "_crease_warp", e.crease, w.gx, w.gy, out w.creaseMesh);
                // 目の開きの切り抜きは、毎回つくる小さな絵にする
                var op = e.openingFrames[0];
                w.maskTex = new Texture2D(w.W, w.H, TextureFormat.RGBA32, false) { filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp };
                w.px = new Color32[w.W * w.H];
                w.maskSprite = Sprite.Create(w.maskTex, new Rect(0, 0, w.W, w.H), new Vector2(op.pivot.x / op.rect.width, op.pivot.y / op.rect.height), op.pixelsPerUnit);
                e.mask.sprite = w.maskSprite;
                warps[e] = w;
            }
            catch (Exception ex) { Debug.LogError("Openeko: まぶたの連続動作の準備に失敗: " + ex.Message); }
        }

        void UpdateWarp(EyeSet e, Warp w, float v)
        {
            if (Mathf.Abs(v - w.lastV) < 0.0005f) return;
            w.lastV = v;
            float pos = Mathf.Clamp(v, 0f, 4f) * (w.K - 1) / 4f;
            int k0 = Mathf.Clamp(Mathf.FloorToInt(pos), 0, w.K - 2); float t = pos - k0;
            int ku = t < 0.5f ? k0 : k0 + 1;                            // 絵は、近いほうのコマを使う
            DrawMesh(e.lash, w.lashR, w.lashMesh, w.lashP, e.lashFine[ku], e.lashFrames[0], k0, t, ku, w);
            DrawMesh(e.crease, w.creaseR, w.creaseMesh, w.creaseP, e.creaseFine[ku], e.creaseFrames[0], k0, t, ku, w);
            // 目の開きの形: 2コマの形(符号つき距離)を混ぜて、0.5のところを切り取る
            int a0 = k0 * w.W * w.H, a1 = (k0 + 1) * w.W * w.H;
            for (int y = 0; y < w.H; y++)
            {
                int row = (w.H - 1 - y) * w.W;                           // 絵は上が原点 / テクスチャは下が原点
                for (int x = 0; x < w.W; x++)
                {
                    int i = y * w.W + x;
                    float d = ((1f - t) * w.sdf[a0 + i] + t * w.sdf[a1 + i]) * 0.25f;
                    byte al = (byte)(Mathf.Clamp01(d + 0.5f) * 255f);
                    w.px[row + x] = new Color32(255, 255, 255, al);
                }
            }
            w.maskTex.SetPixels32(w.px); w.maskTex.Apply(false);
        }

        void DrawMesh(SpriteRenderer host, MeshRenderer mr, Mesh mesh, Vector2[][] P, Sprite texSprite, Sprite refSprite, int k0, float t, int ku, Warp w)
        {
            if (texSprite == null || refSprite == null) return;
            var tex = texSprite.texture; var rc = texSprite.textureRect;
            var pv = refSprite.pivot; float ppu = refSprite.pixelsPerUnit; float H = w.H;
            bool flip = host.flipX;
            int n = w.gx * w.gy;
            for (int i = 0; i < n; i++)
            {
                var a = P[k0][i]; var b = P[k0 + 1][i];
                float px = a.x + (b.x - a.x) * t, py = a.y + (b.y - a.y) * t;
                float lx = (px - pv.x) / ppu; if (flip) lx = -lx;
                w.verts[i] = new Vector3(lx, ((H - py) - pv.y) / ppu, 0f);
                var u = P[ku][i];
                w.uvs[i] = new Vector2((rc.x + u.x) / tex.width, (rc.y + (H - u.y)) / tex.height);
            }
            mesh.vertices = w.verts; mesh.uv = w.uvs; mesh.RecalculateBounds();
            mr.sharedMaterial.mainTexture = tex;
        }

        void OnDestroy()
        {
            foreach (var kv in warps) { if (kv.Value.maskTex != null) Destroy(kv.Value.maskTex); }
        }

        [SerializeField, HideInInspector] int 設定の版 = 0;
        void Awake()
        {
            // 前の版で保存された「閉じている時間 0.04秒」は、止まってカクッと見えるので、一度だけ0にする(あとで手で変えたものは触らない)
            if (設定の版 < 2) { holdSeconds = 0f; 設定の版 = 2; }
        }

        void Start()
        {
            if (eyes != null) foreach (var e in eyes) BuildWarp(e);
            lidValue = 0f; ShowValue(0f);
            nextAt = Time.time + (blinkWait != null ? blinkWait() : UnityEngine.Random.Range(interval.x, interval.y));
        }

        void Update()
        {
            if (!autoBlink || hold || busy || gliding || driveWeight > 0.5f) return;
            if (Time.time >= nextAt) StartCoroutine(BlinkRoutine());
        }

        void LateUpdate()
        {
            bool now = driveOpenL != 1f || driveOpenR != 1f;
            if (now || driven) ShowValue(lidValue);
            driven = now;
        }

        // 左右の目を別々に閉じる分。どちらの目かは、まつ毛の置いてある所で決める
        float Driven(EyeSet e, float v)
        {
            if (driveOpenL == 1f && driveOpenR == 1f || e.lash == null || eyes.Length < 2) return v;
            float x = e.lash.transform.position.x, mid = 0f; int n = 0;
            foreach (var q in eyes) if (q != null && q.lash != null) { mid += q.lash.transform.position.x; n++; }
            float open = Mathf.Clamp01(x < mid / Mathf.Max(1, n) ? driveOpenL : driveOpenR);
            return v + (1f - open) * (4f - v);
        }

        public void BlinkNow() { if (!busy && !hold && !gliding) StartCoroutine(BlinkRoutine()); }

        // 外から: まぶたの下がり具合(0〜3)。まばたきは、この状態から閉じて、この状態へ戻る(感情の「ジト目」「眠い目」用)。ゆっくり動く
        public void SetLid(int level, float seconds = -1f)      // seconds: 動く秒数(マイナス=「まぶたの滑らかさ」の秒数)
        {
            restValue = Mathf.Clamp(level, 0, 3);
            if (!hold && !busy) GlideTo(restValue, seconds < 0f ? lidGlideSeconds : seconds);
        }

        // true: 閉じたままにする(ゆっくり閉じる) / false: 開いて、自動まばたきに戻る(ゆっくり開く)
        public void SetHold(bool closedHold) { SetHold(closedHold, false); }

        // smileEyes=true なら、専用の絵で「^ ^」の笑い目にする(こちらは一瞬で切り替わる)
        public void SetHold(bool closedHold, bool smileEyes, float seconds = -1f)
        {
            hold = closedHold;
            smile = closedHold && smileEyes;
            ApplySmile();
            if (smile) { StopGlide(); lidValue = 4f; ShowValue(4f); }
            else { ShowValue(lidValue); GlideTo(hold ? 4f : restValue, seconds < 0f ? lidGlideSeconds : seconds); }
            nextAt = Time.time + (blinkWait != null ? blinkWait() : UnityEngine.Random.Range(interval.x, interval.y));
        }

        void StopGlide() { if (glideCo != null) { StopCoroutine(glideCo); glideCo = null; } gliding = false; }

        void GlideTo(float target, float seconds)
        {
            StopGlide();
            if (seconds <= 0.01f || !isActiveAndEnabled) { lidValue = target; ShowValue(target); return; }
            glideCo = StartCoroutine(Glide(target, seconds));
        }

        IEnumerator Glide(float target, float seconds)
        {
            gliding = true;
            float from = lidValue, t = 0f;
            while (t < seconds)
            {
                t += Time.deltaTime;
                float k = Mathf.Clamp01(t / seconds); k = k * k * (3f - 2f * k);     // 滑らかに始まって、滑らかに止まる
                lidValue = Mathf.Lerp(from, target, k); ShowValue(lidValue);
                yield return null;
            }
            lidValue = target; ShowValue(target);
            gliding = false; glideCo = null;
        }

        IEnumerator BlinkRoutine()
        {
            busy = true;
            yield return Once();
            if (UnityEngine.Random.value < doubleBlinkChance)
            {
                yield return new WaitForSeconds(0.08f);
                yield return Once();
            }
            busy = false;
            nextAt = Time.time + (blinkWait != null ? blinkWait() : UnityEngine.Random.Range(interval.x, interval.y));
        }

        IEnumerator Once()
        {
            float from = restValue, t = 0f;
            while (t < closeSeconds) { if (hold) yield break; t += Time.deltaTime; lidValue = Mathf.Lerp(from, 4f, Mathf.Clamp01(t / Mathf.Max(0.01f, closeSeconds))); ShowValue(lidValue); yield return null; }
            lidValue = 4f; ShowValue(4f);
            if (holdSeconds > 0f) yield return new WaitForSeconds(holdSeconds);   // 0なら止まらず、そのまま開き始める
            t = 0f;
            while (t < openSeconds) { if (hold) yield break; t += Time.deltaTime; lidValue = Mathf.Lerp(4f, restValue, Mathf.Clamp01(t / Mathf.Max(0.01f, openSeconds))); ShowValue(lidValue); yield return null; }
            lidValue = restValue; ShowValue(restValue);
        }

        void ApplySmile()
        {
            if (eyes == null) return;
            foreach (var e in eyes)
            {
                if (e == null || e.lash == null) continue;
                var t = e.lash.transform;
                if (!lashBase.ContainsKey(e.lash)) lashBase[e.lash] = new[] { t.localScale, t.localPosition };
                var b = lashBase[e.lash];
                if (smile)
                {
                    if (e.smileLash != null) e.lash.sprite = e.smileLash;                                    // 専用の笑い目の絵
                    else if (e.lashFrames != null && e.lashFrames.Length > 0) e.lash.sprite = e.lashFrames[0];  // 無ければ開いた目の上まつ毛
                    t.localScale = new Vector3(b[0].x, b[0].y * smileArch, b[0].z);
                    t.localPosition = b[1] + new Vector3(0f, smileShiftY, 0f);
                }
                else { t.localScale = b[0]; t.localPosition = b[1]; }
                if (e.crease != null && hideCreaseInSmile) e.crease.enabled = !smile;
                if (hideLowerLidInSmile)
                {
                    var low = t.Find("lowerlash");   // 下まつ毛は、目(まつ毛)の子
                    if (low != null) { var r = low.GetComponent<SpriteRenderer>(); if (r != null) r.enabled = !smile; }
                }
            }
        }

        static Sprite Pick(Sprite[] fine, Sprite[] coarse, float v)
        {
            if (fine != null && fine.Length >= 5)
            {
                int i = Mathf.Clamp(Mathf.RoundToInt(v * (fine.Length - 1) / 4f), 0, fine.Length - 1);   // 5/9/17枚のどれでも、均等に割り当てる
                if (fine[i] != null) return fine[i];
            }
            if (coarse == null || coarse.Length == 0) return null;
            return coarse[Mathf.Clamp(Mathf.RoundToInt(v), 0, coarse.Length - 1)];
        }

        // まぶたの位置 v(0=開き 〜 4=閉じ)に合わせて、まつ毛・二重・目の開きの絵を出す。間のコマがあれば、半分刻みで滑らかに
        void ShowValue(float all)
        {
            if (eyes == null) return;
            foreach (var e in eyes)
            {
                if (e == null) continue;
                float v = Driven(e, all);
                Warp w; bool hasWarp = warps.TryGetValue(e, out w);
                if (hasWarp)
                {
                    bool on = !smile;                                     // 笑い目のときは、専用の絵に切り替える(網は隠す)
                    w.lashR.gameObject.SetActive(on); w.creaseR.gameObject.SetActive(on);
                    if (e.lash != null) e.lash.enabled = !on;
                    if (e.crease != null) e.crease.enabled = false;
                    if (on)
                    {
                        if (e.mask != null && e.mask.sprite != w.maskSprite) { e.mask.sprite = w.maskSprite; w.lastV = -99f; }   // 笑い目から戻ったとき、切り抜きを作り直す
                        UpdateWarp(e, w, v);
                    }
                    else if (e.mask != null) { var sp = Pick(e.openingFine, e.openingFrames, 4f); if (sp != null) e.mask.sprite = sp; }
                    if (e.hideWhenClosed != null) foreach (var r in e.hideWhenClosed) if (r != null) r.enabled = (v < 3.75f);
                    continue;
                }
                if (!smile)
                {
                    if (e.lash != null) { var sp = Pick(e.lashFine, e.lashFrames, v); if (sp != null) e.lash.sprite = sp; }
                    if (e.crease != null) { var sp = Pick(e.creaseFine, e.creaseFrames, v); if (sp != null) e.crease.sprite = sp; }
                }
                if (e.mask != null) { var sp = Pick(e.openingFine, e.openingFrames, v); if (sp != null) e.mask.sprite = sp; }
                if (e.hideWhenClosed != null) foreach (var r in e.hideWhenClosed) if (r != null) r.enabled = (v < 3.75f);
            }
        }
    }
}
