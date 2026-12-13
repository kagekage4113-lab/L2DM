// 布の揺れ: スカート・ネクタイ・リボン・フリル・マントなどを、本物の布のように揺らす。
// 付け方: 布の絵(SpriteRenderer)が付いた GameObject にこのコンポーネントを付けて、Inspector でプリセットを選ぶ。
//   メニュー「Openeko > 揺れ > 名前から布と髪を自動で付ける」でまとめて付けることもできる。
// しくみ:
//   1) 絵の上に網目(点の格子)を張り、絵の透明度から「根元の線(腰・結び目)」と「先の線(すそ)」を自動で見つける。
//   2) 点ごとに、根元からの距離(0〜1)で柔らかさを決める(VRMのウェイトのグラデーションと同じ考え方)。
//   3) 各点は「元の形に戻ろうとするばね」で動き、体や頭が動くと慣性で遅れ、行き過ぎて戻る。
//   4) 点どうしは「伸びない・横とつながる・折れにくい」の3種類の拘束でつながり、1枚の布としてまとまって動く。
//   5) 傾いたときは先ほど真下へ垂れ、何もしなくても、そよ風で裾が波打つ。
// Play 中に数値を変えると、その場で動きが変わる。止めたあとも値を残すかどうかは「Openeko > 揺れ > 調整パネル」で選べる。
using System;
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    [Serializable]
    public class OpenekoClothSettings : SwayBaseSettings
    {
        [Range(0f, 1f)] public float stretchResist = 0.9f;  // 伸びにくさ(根元→先の向き)
        [Range(0f, 1f)] public float sideLink = 0.6f;       // 横のつながり。0=プリーツが1本ずつ別々に動く / 1=1枚の板のようにまとまる
        [Range(0f, 1f)] public float bendResist = 0.3f;     // 折れにくさ(布の厚み)。0=薄くてくしゃっと曲がる / 1=厚くてなめらか
        [Range(0f, 6f)] public float breezeWave = 1.5f;     // そよ風の波の細かさ(横方向)。大きいほど裾が細かく波打つ
        [Range(2, 32)] public int gridColumns = 12;         // 網の横の分割数
        [Range(2, 32)] public int gridRows = 12;            // 網の縦の分割数
        [Range(1, 10)] public int iterations = 4;           // 拘束のくり返し回数(大きいほど伸びにくいが重い)

        public static readonly string[] PresetNames =
        {
            "プリーツスカート", "フレアスカート(やわらかい)", "ネクタイ", "リボンのしっぽ", "フリル・レース",
            "マント・ケープ", "袖口・すそ", "襟・固い布", "薄い布(シフォン・ベール)",
        };

        public static readonly string[] PresetNotes =
        {
            "ひだごとに少しずつ別々に揺れ、裾が細かく波打つ。",
            "全体がふわっと大きく広がって揺れる。",
            "結び目の下から振り子のように揺れ、傾くと真下へ垂れる。幅は崩れない。",
            "軽くてよくはずむ。左右のしっぽは同じプロフィールにすると揃う。",
            "根元はしっかり、ふちだけ細かくひらひらする。",
            "大きくて重く、ゆっくり遅れてついてくる。",
            "根元の半分は動かず、先だけ少し揺れる。",
            "ほとんど動かず、強い動きのときだけ少ししなる。",
            "とても軽く、空気でふわふわ漂う。",
        };

        public void ApplyPreset(int index)
        {
            strength = 1f; rootSide = SwayRootSide.Top; autoDetectRoot = true; alphaThreshold = 0.1f; iterations = 4; rootHardness = 4f;
            pinnedFade = 0.15f; softnessCurve = DefaultCurve(); breezeSpeed = 0.4f;
            switch (index)
            {
                case 0: // プリーツスカート
                    pinnedRange = 0.06f; stiffness = 0.5f; damping = 0.3f; tipBounce = 0.3f; airDrag = 0.2f; motionGain = 2f;
                    droop = 0.45f; maxSwing = 0.25f; breeze = 0.015f; breezeWave = 2.5f;
                    stretchResist = 0.95f; sideLink = 0.35f; bendResist = 0.4f; gridColumns = 14; gridRows = 10; break;
                case 1: // フレアスカート
                    pinnedRange = 0.06f; stiffness = 0.35f; damping = 0.25f; tipBounce = 0.4f; airDrag = 0.3f; motionGain = 2.2f;
                    droop = 0.55f; maxSwing = 0.3f; breeze = 0.025f; breezeWave = 1.2f;
                    stretchResist = 0.9f; sideLink = 0.75f; bendResist = 0.2f; gridColumns = 14; gridRows = 12; break;
                case 2: // ネクタイ
                    pinnedRange = 0.18f; pinnedFade = 0.1f; stiffness = 0.45f; rootHardness = 3f; damping = 0.35f; tipBounce = 0.25f;
                    airDrag = 0.15f; motionGain = 2.5f; droop = 0.8f; maxSwing = 0.4f; breeze = 0.01f; breezeWave = 0.5f;
                    stretchResist = 1f; sideLink = 1f; bendResist = 0.55f; gridColumns = 3; gridRows = 12; softnessCurve = LinearCurve(); break;
                case 3: // リボンのしっぽ
                    pinnedRange = 0.1f; stiffness = 0.3f; rootHardness = 3f; damping = 0.2f; tipBounce = 0.55f; airDrag = 0.35f;
                    motionGain = 2.8f; droop = 0.7f; maxSwing = 0.45f; breeze = 0.03f; breezeSpeed = 0.6f; breezeWave = 1.5f;
                    stretchResist = 0.95f; sideLink = 0.8f; bendResist = 0.15f; gridColumns = 4; gridRows = 10; break;
                case 4: // フリル・レース
                    pinnedRange = 0.25f; stiffness = 0.6f; damping = 0.4f; tipBounce = 0.3f; airDrag = 0.3f; motionGain = 1.6f;
                    droop = 0.3f; maxSwing = 0.15f; breeze = 0.02f; breezeWave = 4f;
                    stretchResist = 0.85f; sideLink = 0.25f; bendResist = 0.1f; gridColumns = 16; gridRows = 6; softnessCurve = LateCurve(); break;
                case 5: // マント・ケープ
                    pinnedRange = 0.1f; stiffness = 0.3f; rootHardness = 5f; damping = 0.3f; tipBounce = 0.2f; airDrag = 0.45f;
                    motionGain = 2f; droop = 0.7f; maxSwing = 0.3f; breeze = 0.03f; breezeSpeed = 0.3f; breezeWave = 1f;
                    stretchResist = 0.95f; sideLink = 0.85f; bendResist = 0.35f; gridColumns = 12; gridRows = 14; break;
                case 6: // 袖口・すそ
                    pinnedRange = 0.4f; stiffness = 0.55f; damping = 0.4f; tipBounce = 0.2f; airDrag = 0.2f; motionGain = 1.5f;
                    droop = 0.4f; maxSwing = 0.15f; breeze = 0.01f; breezeWave = 1.5f;
                    stretchResist = 0.95f; sideLink = 0.7f; bendResist = 0.3f; gridColumns = 8; gridRows = 8; break;
                case 7: // 襟・固い布
                    pinnedRange = 0.4f; stiffness = 0.85f; damping = 0.6f; tipBounce = 0.1f; airDrag = 0.1f; motionGain = 1f;
                    droop = 0.15f; maxSwing = 0.06f; breeze = 0.003f; breezeWave = 1f;
                    stretchResist = 1f; sideLink = 1f; bendResist = 0.8f; gridColumns = 8; gridRows = 6; break;
                case 8: // 薄い布
                    pinnedRange = 0.05f; stiffness = 0.2f; rootHardness = 3f; damping = 0.15f; tipBounce = 0.6f; airDrag = 0.55f;
                    motionGain = 2.5f; droop = 0.6f; maxSwing = 0.45f; breeze = 0.045f; breezeSpeed = 0.7f; breezeWave = 2f;
                    stretchResist = 0.8f; sideLink = 0.5f; bendResist = 0.05f; gridColumns = 14; gridRows = 14; break;
            }
        }

        public void CopyFrom(OpenekoClothSettings o)
        {
            CopyBaseFrom(o);
            stretchResist = o.stretchResist; sideLink = o.sideLink; bendResist = o.bendResist; breezeWave = o.breezeWave;
            gridColumns = o.gridColumns; gridRows = o.gridRows; iterations = o.iterations;
        }

        /// <summary>網を作り直す必要がある項目だけをまとめた値。</summary>
        public int StructureKey()
        {
            unchecked
            {
                int h = 17;
                h = h * 31 + (int)rootSide; h = h * 31 + (autoDetectRoot ? 1 : 0);
                h = h * 31 + gridColumns; h = h * 31 + gridRows; h = h * 31 + Mathf.RoundToInt(alphaThreshold * 1000f);
                return h;
            }
        }
    }

    [DisallowMultipleComponent]
    [DefaultExecutionOrder(10000)]   // OpenekoMotion・体の網が動かしたあとに計算する
    [RequireComponent(typeof(SpriteRenderer))]
    [AddComponentMenu("Openeko/布の揺れ (OpenekoCloth)")]
    public class OpenekoCloth : MonoBehaviour
    {
        [Tooltip("ここに入れると、同じプロフィールを使う部品(左右のリボンなど)の設定がまとめて変わる。空なら下の個別設定を使う。")]
        public OpenekoClothProfile profile;
        public OpenekoClothSettings settings = new OpenekoClothSettings();
        [HideInInspector] public string presetLabel = "";

        public OpenekoClothSettings Active { get { return profile != null && profile.settings != null ? profile.settings : settings; } }

        struct Link { public int a, b; public byte kind; }   // kind: 0=縦 1=横 2=斜め 3=縦の折れ 4=横の折れ

        SwaySpriteMesh sm;
        SpriteRenderer sr;
        Vector2[] pos, vel, pred, tgtPrev, tgtNow;
        float[] soft, mob, omega, zeta, restLen;
        Link[] links;
        Matrix4x4 prevL2W;
        bool built, hasPrev;
        float restAngle;
        public TextAsset autoRig;
        TextAsset builtRig;
        float[] rigMobility;
        public bool UsingAutoRig => built && rigMobility != null;
        int builtKey;
        bool builtFlipX, builtFlipY;
        float noiseSeed;
        float lengthWorld = 1f;

        public bool IsRunning { get { return built; } }
        public SwaySpriteMesh MeshInfo { get { return sm; } }
        public int PointCount { get { return pos != null ? pos.Length : 0; } }
        public float LengthWorld { get { return lengthWorld; } }

        void Reset()
        {
            settings = new OpenekoClothSettings();
            settings.ApplyPreset(0);
            presetLabel = OpenekoClothSettings.PresetNames[0];
        }

        void OnEnable()
        {
            sr = GetComponent<SpriteRenderer>();
            noiseSeed = UnityEngine.Random.Range(0f, 100f);
            if (Application.isPlaying) Build();
        }

        void OnDisable() { Teardown(); }
        void OnDestroy() { Teardown(); }

        void Teardown()
        {
            if (sm != null) sm.DestroyRenderer();
            built = false; hasPrev = false;
        }

        /// <summary>網を作り直す(絵を差し替えたときなど)。</summary>
        public void Rebuild() { Teardown(); Build(); }

        void Build()
        {
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            var s = Active;
            sm = new SwaySpriteMesh();
            if (sr == null || !sm.Analyze(sr.sprite, sr.flipX, sr.flipY, s.gridColumns, s.gridRows, s.rootSide, s.autoDetectRoot, s.alphaThreshold))
            {
                if (sm != null && !string.IsNullOrEmpty(sm.warning)) Debug.LogWarning("[OpenekoCloth] " + name + ": " + sm.warning, this);
                built = false;
                return;
            }
            builtRig = autoRig;
            rigMobility = null;
            if (autoRig && s.rootSide == SwayRootSide.Top)
            {
                var rig = LDAutoRigData.Find(autoRig, name, out _);
                if (rig != null && rig.IsCloth && rig.Check(sr.sprite, out _) == null)
                    rigMobility = rig.PinWeights(sm);
            }
            sm.CreateRenderer(sr);
            builtKey = s.StructureKey(); builtFlipX = sr.flipX; builtFlipY = sr.flipY;

            int n = sm.rest.Length;
            pos = new Vector2[n]; vel = new Vector2[n]; pred = new Vector2[n]; tgtPrev = new Vector2[n]; tgtNow = new Vector2[n];
            soft = new float[n]; mob = new float[n]; omega = new float[n]; zeta = new float[n];
            Matrix4x4 m = transform.localToWorldMatrix;
            for (int i = 0; i < n; i++)
            {
                Vector2 p = m.MultiplyPoint3x4(sm.rest[i]);
                pos[i] = p; tgtPrev[i] = p; tgtNow[i] = p; vel[i] = Vector2.zero;
            }
            BuildLinks();
            restAngle = SwayMath.WorldAngle(transform);
            prevL2W = m; hasPrev = true;
            built = true;
        }

        void BuildLinks()
        {
            var list = new List<Link>();
            int C = sm.cols, R = sm.rows;
            bool alongRows = sm.alongIsRows;
            for (int j = 0; j <= R; j++)
            {
                for (int i = 0; i <= C; i++)
                {
                    int v = sm.Index(i, j);
                    // i方向(横)・j方向(縦)の隣。根元→先の向きが縦か横かで種類を入れ替える
                    if (i + 1 <= C) list.Add(new Link { a = v, b = sm.Index(i + 1, j), kind = (byte)(alongRows ? 1 : 0) });
                    if (j + 1 <= R) list.Add(new Link { a = v, b = sm.Index(i, j + 1), kind = (byte)(alongRows ? 0 : 1) });
                    if (i + 1 <= C && j + 1 <= R)
                    {
                        list.Add(new Link { a = v, b = sm.Index(i + 1, j + 1), kind = 2 });
                        list.Add(new Link { a = sm.Index(i + 1, j), b = sm.Index(i, j + 1), kind = 2 });
                    }
                    if (i + 2 <= C) list.Add(new Link { a = v, b = sm.Index(i + 2, j), kind = (byte)(alongRows ? 4 : 3) });
                    if (j + 2 <= R) list.Add(new Link { a = v, b = sm.Index(i, j + 2), kind = (byte)(alongRows ? 3 : 4) });
                }
            }
            links = list.ToArray();
            restLen = new float[links.Length];
        }

        /// <summary>外から呼べる: 布をはじく(ワールド座標の速さ。先ほど強く効く)。</summary>
        public void Poke(Vector2 worldVelocity)
        {
            if (!built) return;
            for (int i = 0; i < vel.Length; i++) vel[i] += worldVelocity * soft[i] * mob[i];
        }

        /// <summary>外から呼べる: 元の形に戻して止める。</summary>
        public void ResetShape()
        {
            if (!built) return;
            Matrix4x4 m = transform.localToWorldMatrix;
            for (int i = 0; i < pos.Length; i++) { pos[i] = m.MultiplyPoint3x4(sm.rest[i]); vel[i] = Vector2.zero; tgtPrev[i] = pos[i]; }
            prevL2W = m;
        }

        void LateUpdate()
        {
            if (!Application.isPlaying) return;
            if (sr == null) return;
            var s = Active;
            if (!built || sm == null || sm.BuiltSprite != sr.sprite || builtKey != s.StructureKey() || builtFlipX != sr.flipX || builtFlipY != sr.flipY || builtRig != autoRig)
            {
                Teardown(); Build();
                if (!built) return;
            }
            sm.SyncRenderer();
            Step(Time.deltaTime, s);
        }

        void Step(float dt, OpenekoClothSettings s)
        {
            if (dt <= 0f) return;
            Matrix4x4 now = transform.localToWorldMatrix;
            Matrix4x4 w2l = transform.worldToLocalMatrix;
            int n = pos.Length;

            // 大きく時間が飛んだ(読み込み・一時停止明け)ときは、元の形に戻してやり直す
            if (dt > 0.1f) { ResetShape(); dt = 1f / 60f; }

            // 体や頭の動きを「どれだけ伝えるか」: 1=物理どおり、0=一緒に動く(揺れない)、1より大=大げさに遅れる
            if (hasPrev)
            {
                Matrix4x4 delta = now * prevL2W.inverse;
                float g = s.motionGain;
                for (int i = 0; i < n; i++)
                {
                    Vector2 pc = delta.MultiplyPoint3x4(pos[i]);
                    Vector2 vc = delta.MultiplyVector(vel[i]);
                    pos[i] = pc + (pos[i] - pc) * g;
                    vel[i] = vc + (vel[i] - vc) * g;
                    Vector2 tc = delta.MultiplyPoint3x4(tgtPrev[i]);
                    tgtPrev[i] = tc + (tgtPrev[i] - tc) * g;   // 目標の動きも同じ割合だけ「感じる」ようにする
                }
            }

            // 点ごとの柔らかさ・ばねの強さ(毎フレーム計算するので、Play中に数値を変えてもすぐ効く)
            float fTip = SwayMath.StiffnessToHz(s.stiffness);
            float fRoot = Mathf.Min(SwayMath.MaxHz, fTip * s.rootHardness);
            float z0 = SwayMath.DampingToZeta(s.damping);
            float maxOmega = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = sm.along[i];
                mob[i] = s.Mobility(t) * (rigMobility == null ? 1f : rigMobility[i]);
                soft[i] = s.Softness(t) * mob[i];
                float f = Mathf.Min(SwayMath.MaxHz, Mathf.Lerp(fRoot, fTip, soft[i]));
                omega[i] = f * Mathf.PI * 2f;
                zeta[i] = z0 * Mathf.Lerp(1f, 1f - 0.85f * s.tipBounce, soft[i]);
                if (omega[i] > maxOmega) maxOmega = omega[i];
            }

            // 目標の形: 元の形 + 傾いた分だけ真下へ垂れる + そよ風
            Vector2 alongW = now.MultiplyVector(sm.alongDirLocal);
            Vector2 acrossW = now.MultiplyVector(sm.acrossDirLocal);
            float scaleAlong = alongW.magnitude;
            lengthWorld = sm.lengthLocal * Mathf.Max(0.0001f, scaleAlong);
            alongW = alongW.sqrMagnitude > 0f ? alongW.normalized : Vector2.down;
            acrossW = acrossW.sqrMagnitude > 0f ? acrossW.normalized : Vector2.right;
            Vector2 rootW = now.MultiplyPoint3x4(sm.rootCenterLocal);
            float tilt = Mathf.DeltaAngle(restAngle, SwayMath.WorldAngle(transform));
            float tm = Time.time * s.breezeSpeed;
            float amp = s.breeze * lengthWorld;
            for (int i = 0; i < n; i++)
            {
                Vector2 p = now.MultiplyPoint3x4(sm.rest[i]);
                if (s.droop > 0f && tilt != 0f) p = rootW + SwayMath.Rotate(p - rootW, -tilt * s.droop * soft[i]);
                if (amp > 0f)
                {
                    float x = sm.across[i] * s.breezeWave;
                    float nx = SwayMath.Noise(tm + x, noiseSeed);
                    float ny = SwayMath.Noise(tm * 1.3f + x, noiseSeed + 17.3f);
                    p += (acrossW * nx + alongW * ny * 0.3f) * amp * soft[i];
                }
                tgtNow[i] = p;
            }
            for (int c = 0; c < links.Length; c++) restLen[c] = (tgtNow[links[c].b] - tgtNow[links[c].a]).magnitude;

            // 細かく刻んで計算する(ばねが強くても暴れないように)
            int steps = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max(dt * 120f, dt * maxOmega / 1.2f)), 1, 12);
            float h = dt / steps;
            float drag = s.airDrag * 8f;
            float kAlong = SwayMath.PerIteration(s.stretchResist, s.iterations);
            float kSide = SwayMath.PerIteration(s.sideLink, s.iterations);
            float kShear = SwayMath.PerIteration(s.sideLink * 0.7f, s.iterations);
            float kBendA = SwayMath.PerIteration(s.bendResist, s.iterations);
            float kBendS = SwayMath.PerIteration(s.bendResist * s.sideLink, s.iterations);
            float maxDev = s.maxSwing * lengthWorld;

            for (int st = 0; st < steps; st++)
            {
                float fr = (float)(st + 1) / steps;
                for (int i = 0; i < n; i++)
                {
                    Vector2 tg = Vector2.Lerp(tgtPrev[i], tgtNow[i], fr);
                    Vector2 vt = (tgtNow[i] - tgtPrev[i]) / dt;
                    if (mob[i] <= 0f) { pred[i] = tg; vel[i] = vt; continue; }
                    float w = omega[i];
                    Vector2 a = (tg - pos[i]) * (w * w) - (vel[i] - vt) * (2f * zeta[i] * w) - vel[i] * drag;
                    vel[i] += a * h;
                    pred[i] = pos[i] + vel[i] * h;
                }
                for (int it = 0; it < s.iterations; it++)
                {
                    for (int c = 0; c < links.Length; c++)
                    {
                        Link L = links[c];
                        float k;
                        switch (L.kind)
                        {
                            case 0: k = kAlong; break;
                            case 1: k = kSide; break;
                            case 2: k = kShear; break;
                            case 3: k = kBendA; break;
                            default: k = kBendS; break;
                        }
                        if (k <= 0f) continue;
                        float wa = mob[L.a], wb = mob[L.b];
                        float ws = wa + wb;
                        if (ws <= 0f) continue;
                        Vector2 d = pred[L.b] - pred[L.a];
                        float len = d.magnitude;
                        if (len < 1e-7f) continue;
                        Vector2 corr = d * ((len - restLen[c]) / len * k / ws);
                        pred[L.a] += corr * wa;
                        pred[L.b] -= corr * wb;
                    }
                }
                for (int i = 0; i < n; i++)
                {
                    Vector2 tg = Vector2.Lerp(tgtPrev[i], tgtNow[i], fr);
                    Vector2 p = Vector2.Lerp(tg, pred[i], mob[i]);
                    Vector2 off = p - tg;
                    float lim = maxDev * (0.2f + 0.8f * soft[i]);
                    if (off.sqrMagnitude > lim * lim) p = tg + off.normalized * lim;
                    vel[i] = (p - pos[i]) / h;
                    pos[i] = p;
                }
            }
            for (int i = 0; i < n; i++) tgtPrev[i] = tgtNow[i];
            prevL2W = now;

            // メッシュへ書き戻す
            for (int i = 0; i < n; i++)
            {
                Vector3 lp = w2l.MultiplyPoint3x4(new Vector3(pos[i].x, pos[i].y, transform.position.z));
                lp.z = sm.rest[i].z;
                Vector3 offset = Vector3.ClampMagnitude((lp - sm.rest[i]) * s.strength, s.maxSwing * sm.lengthLocal);
                sm.deformed[i] = mob[i] == 0f ? sm.rest[i] : sm.rest[i] + offset;
            }
            sm.ApplyDeformed();
        }

        /// <summary>シーンビュー表示用: 今の点の位置(ワールド)。</summary>
        public Vector2 PointWorld(int i) { return pos[i]; }
        public float PointSoftness(int i) { return soft != null ? soft[i] : 0f; }
        public float PointMobility(int i) { return mob != null ? mob[i] : 0f; }

#if UNITY_EDITOR
        void OnDrawGizmosSelected() { SwayGizmos.DrawCloth(this); }
#endif
    }
}
