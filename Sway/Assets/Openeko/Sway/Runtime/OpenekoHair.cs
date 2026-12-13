// 髪の揺れ: 前髪・横髪・後ろ髪・ツインテール・アホ毛などを、根元は固く毛先ほど柔らかく揺らす。
// 付け方: 髪の絵(SpriteRenderer)が付いた GameObject にこのコンポーネントを付けて、Inspector でプリセットを選ぶ。
//   OpenekoMotion の「髪」の一覧にも同じ部品が入っていると二重に動くので、Inspector の警告ボタンで一覧から外す。
// しくみ(VRM のスプリングボーンを2Dにした形):
//   1) 絵の透明度から根元の線と毛先の線を見つけ、毛束ごとに「背骨」(節のつながった鎖)を通す。
//   2) VRM の SpringBone と同じく、各節は「1つ手前の節の向き」を基準に元の曲がり方へ戻ろうとし、
//      慣性は空気抵抗(Drag)で毎回少しずつ消える。根元ほど硬く、毛先ほど柔らかい(柔らかさのカーブで調整)。
//   3) 髪は伸びないので、節どうしの長さは必ず保つ。体や頭が動くと毛先ほど遅れてついてくる。
//   3b) 毛先が暴れないように: 1節で曲がれる角度に上限をつけ、節どうしの曲がりをならす(なめらかさ)。
//       毛先は曲がりが0へ向かう(本物の毛先と同じく、先端では折れない)。
//   4) 絵の網目は近くの背骨に沿って曲がる。「しなり」を0にすると、今までのように根元から1枚で回る(ウィッグ方式)。
//   5) 毛束を複数にすると、束ごとに少しずつ違う速さで揺れ、1枚の板に見えなくなる。
using System;
using UnityEngine;

namespace Openeko
{
    [Serializable]
    public class OpenekoHairSettings : SwayBaseSettings
    {
        [Range(0f, 1f)] public float bend = 0.35f;          // しなり。0=根元から1枚で回る(今までのウィッグ方式) / 1=毛先ほど弓なりに曲がる
        [Range(1, 12)] public int strands = 1;              // 毛束の数(横に並べる背骨の数)
        [Range(2, 12)] public int jointsPerStrand = 6;      // 1本の毛束の節の数(多いほどなめらかに曲がる)
        [Range(0f, 1f)] public float variation = 0.3f;      // 毛束ごとのばらつき(揺れの速さとタイミングを少しずつずらす)
        [Range(0f, 1f)] public float smoothness = 0.6f;     // なめらかさ。節どうしの曲がりをならし、毛先の暴れ・折れを抑える
        [Range(2f, 60f)] public float maxBend = 20f;        // 1節で曲がれる角度の上限(度)。小さいほど毛先がばたつかない
        [Range(2, 32)] public int gridColumns = 8;          // 網の横の分割数
        [Range(2, 40)] public int gridRows = 16;            // 網の縦の分割数
        public int seed = 1;                                // ばらつきの元になる数(変えると別の揃い方になる)

        public static readonly string[] PresetNames =
        {
            "前髪", "横髪・もみあげ", "後ろ髪(長い)", "ツインテール・ポニーテール", "アホ毛", "三つ編み(重い)", "ふわふわ(猫っ毛)",
        };

        public static readonly string[] PresetNotes =
        {
            "束ごとに少しずつ揺れ、顔にかかる所は控えめ。",
            "根元からしなって、毛先がふわっと遅れる。",
            "大きく重く、ゆっくり振れる。毛束3本で板っぽさを消す。",
            "よく揺れ、傾くと真下へ垂れる。振り子のように大きく、でも毛先は暴れない。",
            "下から生えて上へ伸びる。ぴょこっと弾む。",
            "重くてあまりはずまず、まっすぐ下がろうとする。",
            "空気をふくんで、ゆっくりふわふわ漂う。",
        };

        public void ApplyPreset(int index)
        {
            rootSide = SwayRootSide.Top; autoDetectRoot = true; alphaThreshold = 0.1f; pinnedFade = 0.15f;
            softnessCurve = DefaultCurve(); rootHardness = 4f; breezeSpeed = 0.35f; seed = 1;
            switch (index)
            {
                case 0: // 前髪
                    pinnedRange = 0.12f; stiffness = 0.55f; damping = 0.55f; tipBounce = 0.15f; airDrag = 0.2f; motionGain = 1.6f; smoothness = 0.6f; maxBend = 15f;
                    droop = 0.35f; maxSwing = 0.18f; breeze = 0.01f; bend = 0.3f; strands = 4; jointsPerStrand = 5; variation = 0.35f;
                    gridColumns = 12; gridRows = 12; break;
                case 1: // 横髪
                    pinnedRange = 0.1f; stiffness = 0.4f; damping = 0.5f; tipBounce = 0.2f; airDrag = 0.22f; motionGain = 1.8f; smoothness = 0.6f; maxBend = 20f;
                    droop = 0.6f; maxSwing = 0.3f; breeze = 0.015f; bend = 0.4f; strands = 1; jointsPerStrand = 6; variation = 0.2f;
                    gridColumns = 6; gridRows = 16; break;
                case 2: // 後ろ髪
                    pinnedRange = 0.08f; stiffness = 0.35f; rootHardness = 5f; damping = 0.55f; tipBounce = 0.15f; airDrag = 0.3f;
                    motionGain = 1.7f; smoothness = 0.7f; maxBend = 18f; droop = 0.65f; maxSwing = 0.25f; breeze = 0.015f; breezeSpeed = 0.3f; bend = 0.45f;
                    strands = 3; jointsPerStrand = 7; variation = 0.3f; gridColumns = 12; gridRows = 18; break;
                case 3: // ツインテール
                    pinnedRange = 0.06f; stiffness = 0.3f; damping = 0.45f; tipBounce = 0.3f; airDrag = 0.2f; motionGain = 2f; smoothness = 0.55f; maxBend = 25f;
                    droop = 0.8f; maxSwing = 0.4f; breeze = 0.012f; bend = 0.55f; strands = 1; jointsPerStrand = 8; variation = 0.2f;
                    gridColumns = 6; gridRows = 20; break;
                case 4: // アホ毛
                    rootSide = SwayRootSide.Bottom; pinnedRange = 0.05f; stiffness = 0.5f; rootHardness = 3f; damping = 0.3f;
                    tipBounce = 0.5f; airDrag = 0.1f; motionGain = 2.5f; smoothness = 0.4f; maxBend = 30f; droop = 0.25f; maxSwing = 0.45f; breeze = 0.02f; breezeSpeed = 0.8f;
                    bend = 0.6f; strands = 1; jointsPerStrand = 4; variation = 0f; gridColumns = 4; gridRows = 10; break;
                case 5: // 三つ編み
                    pinnedRange = 0.06f; stiffness = 0.4f; damping = 0.65f; tipBounce = 0.05f; airDrag = 0.1f; motionGain = 1.4f; smoothness = 0.7f; maxBend = 15f;
                    droop = 0.9f; maxSwing = 0.25f; breeze = 0.005f; bend = 0.25f; strands = 1; jointsPerStrand = 6; variation = 0f;
                    gridColumns = 6; gridRows = 16; break;
                case 6: // ふわふわ
                    pinnedRange = 0.08f; stiffness = 0.25f; rootHardness = 3f; damping = 0.55f; tipBounce = 0.2f; airDrag = 0.6f;
                    motionGain = 1.8f; smoothness = 0.7f; maxBend = 20f; droop = 0.4f; maxSwing = 0.3f; breeze = 0.03f; breezeSpeed = 0.5f; bend = 0.6f;
                    strands = 3; jointsPerStrand = 6; variation = 0.5f; gridColumns = 10; gridRows = 16; break;
            }
        }

        public void CopyFrom(OpenekoHairSettings o)
        {
            CopyBaseFrom(o);
            bend = o.bend; strands = o.strands; jointsPerStrand = o.jointsPerStrand; variation = o.variation;
            smoothness = o.smoothness; maxBend = o.maxBend;
            gridColumns = o.gridColumns; gridRows = o.gridRows; seed = o.seed;
        }

        public int StructureKey()
        {
            unchecked
            {
                int h = 23;
                h = h * 31 + (int)rootSide; h = h * 31 + (autoDetectRoot ? 1 : 0);
                h = h * 31 + gridColumns; h = h * 31 + gridRows; h = h * 31 + Mathf.RoundToInt(alphaThreshold * 1000f);
                h = h * 31 + strands; h = h * 31 + jointsPerStrand; h = h * 31 + Mathf.RoundToInt(pinnedRange * 1000f);
                h = h * 31 + seed; h = h * 31 + Mathf.RoundToInt(variation * 1000f);
                return h;
            }
        }
    }

    [DisallowMultipleComponent]
    [DefaultExecutionOrder(10000)]   // OpenekoMotion が頭を動かしたあとに計算する
    [RequireComponent(typeof(SpriteRenderer))]
    [AddComponentMenu("Openeko/髪の揺れ (OpenekoHair)")]
    public class OpenekoHair : MonoBehaviour
    {
        [Tooltip("ここに入れると、同じプロフィールを使う部品(ツインテールの左右など)の設定がまとめて変わる。空なら下の個別設定を使う。")]
        public OpenekoHairProfile profile;
        public OpenekoHairSettings settings = new OpenekoHairSettings();
        [HideInInspector] public string presetLabel = "";

        public OpenekoHairSettings Active { get { return profile != null && profile.settings != null ? profile.settings : settings; } }

        SwaySpriteMesh sm;
        SpriteRenderer sr;
        int S, J;                       // 毛束の数・節の数
        float[] jointS;                 // 節の位置(根元0〜先1)
        Vector3[] restJ;                // 節の元の位置(ローカル)  [k*J + j]
        Vector2[] pos, vel, nxt;      // 節(ワールド): 位置・速さ・計算途中の位置
        float[] delta;                 // 節ごとの、頭に貼り付いた向きからの回転(度)  [毛束1本ぶん]
        Vector2[] curL, finL;           // 節(ローカル): 計算結果・しなりを反映した最終形
        float[] jointAngle, segAngle;
        float[] strandFreqMul, strandPhase, strandLenLocal;
        int[] vk0, vk1; float[] vw;     // 点ごとの、どの毛束に沿うか
        Matrix4x4 prevL2W;
        bool built, hasPrev;
        float restAngle;
        int builtKey;
        bool builtFlipX, builtFlipY;
        float lengthWorld = 1f;

        public bool IsRunning { get { return built; } }
        public SwaySpriteMesh MeshInfo { get { return sm; } }
        public int StrandCount { get { return S; } }
        public int JointCount { get { return J; } }
        public float LengthWorld { get { return lengthWorld; } }
        public Vector2 JointWorld(int k, int j) { return pos[k * J + j]; }

        void Reset()
        {
            settings = new OpenekoHairSettings();
            settings.ApplyPreset(1);
            presetLabel = OpenekoHairSettings.PresetNames[1];
        }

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
            built = false; hasPrev = false;
        }

        public void Rebuild() { Teardown(); Build(); }

        void Build()
        {
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            var s = Active;
            sm = new SwaySpriteMesh();
            if (sr == null || !sm.Analyze(sr.sprite, sr.flipX, sr.flipY, s.gridColumns, s.gridRows, s.rootSide, s.autoDetectRoot, s.alphaThreshold))
            {
                if (sm != null && !string.IsNullOrEmpty(sm.warning)) Debug.LogWarning("[OpenekoHair] " + name + ": " + sm.warning, this);
                built = false;
                return;
            }
            sm.CreateRenderer(sr);
            builtKey = s.StructureKey(); builtFlipX = sr.flipX; builtFlipY = sr.flipY;

            S = Mathf.Clamp(s.strands, 1, 12);
            J = Mathf.Clamp(s.jointsPerStrand, 2, 12);
            float p0 = Mathf.Clamp(s.pinnedRange, 0f, 0.9f);
            jointS = new float[J];
            for (int j = 0; j < J; j++) jointS[j] = p0 + (1f - p0) * j / (J - 1);

            int nj = S * J;
            restJ = new Vector3[nj];
            pos = new Vector2[nj]; vel = new Vector2[nj]; nxt = new Vector2[nj]; delta = new float[J];
            curL = new Vector2[nj]; finL = new Vector2[nj];
            jointAngle = new float[nj]; segAngle = new float[nj];
            strandFreqMul = new float[S]; strandPhase = new float[S]; strandLenLocal = new float[S];
            var rng = new System.Random(s.seed * 7919 + 13);
            Matrix4x4 m = transform.localToWorldMatrix;
            for (int k = 0; k < S; k++)
            {
                float acr = StrandAcross(k);
                float bPx = acr * sm.lenAcrossPx;
                float root = sm.RootAtAcrossPx(bPx), tip = sm.TipAtAcrossPx(bPx);
                float len = 0f;
                for (int j = 0; j < J; j++)
                {
                    float aPx = root + jointS[j] * (tip - root);
                    restJ[k * J + j] = sm.AxisToLocal(aPx, bPx);
                    if (j > 0) len += (restJ[k * J + j] - restJ[k * J + j - 1]).magnitude;
                }
                strandLenLocal[k] = Mathf.Max(0.0001f, len);
                strandFreqMul[k] = 1f + s.variation * 0.35f * ((float)rng.NextDouble() * 2f - 1f);
                strandPhase[k] = (float)rng.NextDouble() * 100f;
            }
            for (int i = 0; i < nj; i++)
            {
                Vector2 p = m.MultiplyPoint3x4(restJ[i]);
                pos[i] = p; nxt[i] = p; vel[i] = Vector2.zero;
            }

            // 網の点を、近い2本の毛束に結びつける
            int nv = sm.rest.Length;
            vk0 = new int[nv]; vk1 = new int[nv]; vw = new float[nv];
            float span = Mathf.Max(0.0001f, sm.acrossMax - sm.acrossMin);
            for (int v = 0; v < nv; v++)
            {
                if (S == 1) { vk0[v] = 0; vk1[v] = 0; vw[v] = 0f; continue; }
                float x = (sm.across[v] - sm.acrossMin) / span * S - 0.5f;
                int k0 = Mathf.Clamp(Mathf.FloorToInt(x), 0, S - 1);
                int k1 = Mathf.Min(S - 1, k0 + 1);
                float w = x < 0f ? 0f : Mathf.Clamp01(x - k0);
                vk0[v] = k0; vk1[v] = k1; vw[v] = Mathf.SmoothStep(0f, 1f, w);
            }

            restAngle = SwayMath.WorldAngle(transform);
            prevL2W = m; hasPrev = true;
            built = true;
        }

        float StrandAcross(int k)
        {
            float t = S == 1 ? 0.5f : (k + 0.5f) / S;
            return Mathf.Lerp(sm.acrossMin, sm.acrossMax, t);
        }

        /// <summary>外から呼べる: 髪をはじく(ワールド座標の速さ。毛先ほど強く効く)。</summary>
        public void Poke(Vector2 worldVelocity)
        {
            if (!built) return;
            var s = Active;
            for (int k = 0; k < S; k++)
                for (int j = 1; j < J; j++) vel[k * J + j] += worldVelocity * s.Softness(jointS[j]);
        }

        public void ResetShape()
        {
            if (!built) return;
            Matrix4x4 m = transform.localToWorldMatrix;
            for (int i = 0; i < pos.Length; i++) { pos[i] = m.MultiplyPoint3x4(restJ[i]); vel[i] = Vector2.zero; }
            prevL2W = m;
        }

        void LateUpdate()
        {
            if (!Application.isPlaying) return;
            if (sr == null) return;
            var s = Active;
            if (!built || sm == null || sm.BuiltSprite != sr.sprite || builtKey != s.StructureKey() || builtFlipX != sr.flipX || builtFlipY != sr.flipY)
            {
                Teardown(); Build();
                if (!built) return;
            }
            sm.SyncRenderer();
            Step(Time.deltaTime, s);
            Deform(s);
        }

        void Step(float dt, OpenekoHairSettings s)
        {
            if (dt <= 0f) return;
            if (dt > 0.1f) ResetShape();
            Matrix4x4 now = transform.localToWorldMatrix;
            int nj = pos.Length;

            // 体や頭の動きを、どれだけ伝えるか(OpenekoCloth と同じ考え方。1で物理どおり、大きいほど遅れが大げさになる)
            if (hasPrev)
            {
                Matrix4x4 dm = now * prevL2W.inverse;
                float g = s.motionGain;
                for (int i = 0; i < nj; i++)
                {
                    Vector2 pc = dm.MultiplyPoint3x4(pos[i]);
                    Vector2 vc = dm.MultiplyVector(vel[i]);
                    pos[i] = pc + (pos[i] - pc) * g;
                    vel[i] = vc + (vel[i] - vc) * g;
                }
            }

            float nowAngle = SwayMath.WorldAngle(transform);
            float tilt = Mathf.DeltaAngle(restAngle, nowAngle);
            float scale = Mathf.Max(0.0001f, now.MultiplyVector(sm.alongDirLocal).magnitude);
            // 硬さ: 元の曲がり方へ戻ろうとする強さ(1秒あたり、長さに対する割合)
            float kTip = 2f * Mathf.Pow(12f, Mathf.Clamp01(s.stiffness));
            // 空気抵抗(VRM の Drag): 1/60秒ごとに速さが何割消えるか。根元ほど大きく、「先のはずみ」で毛先だけ小さくできる
            float dRoot = 0.15f + 0.7f * Mathf.Clamp01(s.damping);
            float dTip = dRoot * (1f - 0.6f * Mathf.Clamp01(s.tipBounce));
            float air = 0.5f * Mathf.Clamp01(s.airDrag);
            float maxBendDeg = Mathf.Max(1f, s.maxBend);
            float maxSwingDeg = Mathf.Max(1f, s.maxSwing * 150f);
            float tm = Time.time * s.breezeSpeed;
            lengthWorld = 0f;
            for (int k = 0; k < S; k++) lengthWorld = Mathf.Max(lengthWorld, strandLenLocal[k] * scale);

            int steps = Mathf.Clamp(Mathf.CeilToInt(dt * 120f), 1, 12);
            float h = dt / steps;
            float keepExp = 60f * h;
            float smoothStep = 1f - Mathf.Pow(1f - Mathf.Clamp01(s.smoothness), h * 120f);

            for (int st = 0; st < steps; st++)
            {
                float fr = (float)(st + 1) / steps;
                Matrix4x4 mi = LerpMatrix(prevL2W, now, fr);
                for (int k = 0; k < S; k++)
                {
                    int i0 = k * J;
                    float kStrand = kTip * strandFreqMul[k] * strandFreqMul[k];
                    float breezeDeg = s.breeze > 0f ? SwayMath.Noise(tm + strandPhase[k], 3.1f + k * 1.7f) * s.breeze * Mathf.Rad2Deg : 0f;
                    // 根元の節は頭に貼り付いて動く
                    nxt[i0] = mi.MultiplyPoint3x4(restJ[i0]);
                    float parentDelta = 0f;
                    float sPrev = s.Softness(jointS[0]);
                    for (int j = 0; j < J - 1; j++)
                    {
                        int i = i0 + j + 1;
                        Vector2 seg = mi.MultiplyVector(restJ[i] - restJ[i - 1]);
                        float L = Mathf.Max(1e-6f, seg.magnitude);
                        float baseAng = SwayMath.AngleOf(seg);
                        float sf = s.Softness(jointS[j + 1]);
                        float inc = sf - sPrev; sPrev = sf;
                        // 向かいたい向き: 1つ手前の節の回転 + 傾いた分だけ真下へ + そよ風
                        float want = baseAng + parentDelta - tilt * s.droop * inc + breezeDeg * inc;
                        float kj = kStrand * Mathf.Lerp(Mathf.Max(1f, s.rootHardness), 1f, sf);
                        float d = Mathf.Clamp(Mathf.Lerp(dRoot, dTip, sf), 0.01f, 0.99f);
                        d = 1f - (1f - d) * (1f - air);
                        float keep = Mathf.Pow(1f - d, keepExp);
                        Vector2 v = vel[i] * keep + Dir(want) * (L * kj * (1f - keep) / d);
                        Vector2 xn = pos[i] + v * h;
                        Vector2 dv = xn - nxt[i - 1];
                        float a = dv.sqrMagnitude > 1e-14f ? SwayMath.AngleOf(dv) : want;
                        // 1節で曲がれる角度の上限(毛先のばたつき・折れ防止)
                        float lim = maxBendDeg * (0.3f + 0.7f * sf);
                        float e = Mathf.DeltaAngle(want, a);
                        if (Mathf.Abs(e) > lim) a = want + Mathf.Sign(e) * lim;
                        // 揺れの上限(元の形からの離れすぎ防止)
                        float lim2 = maxSwingDeg * (0.3f + 0.7f * sf);
                        float e2 = Mathf.DeltaAngle(baseAng, a);
                        if (Mathf.Abs(e2) > lim2) a = baseAng + Mathf.Sign(e2) * lim2;
                        nxt[i] = nxt[i - 1] + Dir(a) * L;     // 髪は伸びない
                        delta[j] = Mathf.DeltaAngle(baseAng, a);
                        parentDelta = delta[j];
                    }
                    // なめらかさ: 節どうしの曲がりをならす。毛先は曲がりが0へ向かう
                    if (smoothStep > 0f && J > 2)
                    {
                        for (int it = 0; it < 2; it++)
                        {
                            float left = delta[0];
                            for (int j = 1; j < J - 1; j++)
                            {
                                float right = j < J - 2 ? delta[j + 1] : delta[j];
                                float cur = delta[j];
                                delta[j] = cur + ((left + right) * 0.5f - cur) * smoothStep;
                                left = cur;
                            }
                        }
                        for (int j = 0; j < J - 1; j++)
                        {
                            int i = i0 + j + 1;
                            Vector2 seg = mi.MultiplyVector(restJ[i] - restJ[i - 1]);
                            nxt[i] = nxt[i - 1] + Dir(SwayMath.AngleOf(seg) + delta[j]) * seg.magnitude;
                        }
                    }
                    for (int j = 0; j < J; j++)
                    {
                        int i = i0 + j;
                        vel[i] = (nxt[i] - pos[i]) / h;
                        pos[i] = nxt[i];
                    }
                }
            }
            prevL2W = now;
        }

        static Vector2 Dir(float deg)
        {
            float r = deg * Mathf.Deg2Rad;
            return new Vector2(Mathf.Cos(r), Mathf.Sin(r));
        }

        static Matrix4x4 LerpMatrix(Matrix4x4 a, Matrix4x4 b, float t)
        {
            Matrix4x4 m = new Matrix4x4();
            for (int i = 0; i < 16; i++) m[i] = a[i] + (b[i] - a[i]) * t;
            return m;
        }

        void Deform(OpenekoHairSettings s)
        {
            Matrix4x4 w2l = transform.worldToLocalMatrix;
            float bend = Mathf.Clamp01(s.bend);
            for (int k = 0; k < S; k++)
            {
                int i0 = k * J;
                for (int j = 0; j < J; j++) curL[i0 + j] = w2l.MultiplyPoint3x4(pos[i0 + j]);
                // しなり0のときの形: 根元を軸に、元の形のまま回す
                Vector2 r0 = restJ[i0], rl = restJ[i0 + J - 1];
                Vector2 c0 = curL[i0], cl = curL[i0 + J - 1];
                float phi = Mathf.DeltaAngle(SwayMath.AngleOf(rl - r0), SwayMath.AngleOf(cl - c0));
                for (int j = 0; j < J; j++)
                {
                    Vector2 rigid = c0 + SwayMath.Rotate((Vector2)restJ[i0 + j] - r0, phi);
                    finL[i0 + j] = Vector2.Lerp(rigid, curL[i0 + j], bend);
                }
                // 節ごとの回転(元の向きからどれだけ回ったか)
                for (int j = 0; j < J - 1; j++)
                {
                    Vector2 rd = (Vector2)(restJ[i0 + j + 1] - restJ[i0 + j]);
                    Vector2 cd = finL[i0 + j + 1] - finL[i0 + j];
                    segAngle[i0 + j] = Mathf.DeltaAngle(SwayMath.AngleOf(rd), SwayMath.AngleOf(cd));
                }
                jointAngle[i0] = segAngle[i0] * (1f - bend);   // しなり0なら根元から全体が回る / 1なら根元は回らない
                for (int j = 1; j < J - 1; j++) jointAngle[i0 + j] = (segAngle[i0 + j - 1] + segAngle[i0 + j]) * 0.5f;
                jointAngle[i0 + J - 1] = segAngle[i0 + J - 2];
            }

            float s0 = jointS[0];
            float inv = 1f / Mathf.Max(0.0001f, 1f - s0);
            int nv = sm.rest.Length;
            for (int v = 0; v < nv; v++)
            {
                Vector2 rp = sm.rest[v];
                float u = (sm.along[v] - s0) * inv * (J - 1);
                Vector2 a = DeformBy(vk0[v], u, rp);
                Vector2 result = a;
                if (vk1[v] != vk0[v] && vw[v] > 0f) result = Vector2.Lerp(a, DeformBy(vk1[v], u, rp), vw[v]);
                sm.deformed[v] = new Vector3(result.x, result.y, sm.rest[v].z);
            }
            sm.ApplyDeformed();
        }

        Vector2 DeformBy(int k, float u, Vector2 rp)
        {
            int i0 = k * J;
            int a; float f;
            if (u <= 0f) { a = 0; f = 0f; }
            else
            {
                a = Mathf.Min(Mathf.FloorToInt(u), J - 2);
                f = Mathf.Clamp01(u - a);
            }
            Vector2 pr = Vector2.Lerp(restJ[i0 + a], restJ[i0 + a + 1], f);
            Vector2 pc = Vector2.Lerp(finL[i0 + a], finL[i0 + a + 1], f);
            float th = Mathf.Lerp(jointAngle[i0 + a], jointAngle[i0 + a + 1], f);
            if (u <= 0f) { pr = restJ[i0]; pc = finL[i0]; th = jointAngle[i0]; }
            return pc + SwayMath.Rotate(rp - pr, th);
        }

#if UNITY_EDITOR
        void OnDrawGizmosSelected() { SwayGizmos.DrawHair(this); }
#endif
    }
}
