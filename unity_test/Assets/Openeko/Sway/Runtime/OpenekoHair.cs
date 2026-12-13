// 髪の揺れ: 前髪・横髪・後ろ髪・ツインテール・アホ毛などを、根元は固く毛先ほど柔らかく揺らす。
// 付け方: 髪の絵(SpriteRenderer)が付いた GameObject にこのコンポーネントを付けて、Inspector でプリセットを選ぶ。
//   OpenekoMotion の「髪」の一覧にも同じ部品が入っていると二重に動くので、Inspector の警告ボタンで一覧から外す。
// しくみ(VRM のスプリングボーンを2Dにした形):
//   1) 絵の透明度から根元の線と毛先の線を見つけ、毛束ごとに「背骨」(節のつながった鎖)を通す。
//   2) 各節は元の向きへ戻ろうとするばねで動き、根元ほど硬く、毛先ほど柔らかい(柔らかさのカーブで調整)。
//   3) 髪は伸びないので、節どうしの長さは必ず保つ。体や頭が動くと毛先ほど遅れ、行き過ぎて戻る。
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
            "よくはずみ、傾くと真下へ垂れる。振り子のように大きく揺れる。",
            "下から生えて上へ伸びる。ぴょこぴょこ弾む。",
            "重くてあまりはずまず、まっすぐ下がろうとする。",
            "空気をふくんで、ゆっくりふわふわ漂う。",
        };

        public void ApplyPreset(int index)
        {
            strength = 1f; rootSide = SwayRootSide.Top; autoDetectRoot = true; alphaThreshold = 0.1f; pinnedFade = 0.15f;
            softnessCurve = DefaultCurve(); rootHardness = 4f; breezeSpeed = 0.35f; seed = 1;
            switch (index)
            {
                case 0: // 前髪
                    pinnedRange = 0.12f; stiffness = 0.6f; damping = 0.4f; tipBounce = 0.35f; airDrag = 0.2f; motionGain = 2f;
                    droop = 0.35f; maxSwing = 0.18f; breeze = 0.01f; bend = 0.3f; strands = 4; jointsPerStrand = 5; variation = 0.35f;
                    gridColumns = 12; gridRows = 12; break;
                case 1: // 横髪
                    pinnedRange = 0.1f; stiffness = 0.45f; damping = 0.32f; tipBounce = 0.45f; airDrag = 0.22f; motionGain = 2.4f;
                    droop = 0.6f; maxSwing = 0.3f; breeze = 0.015f; bend = 0.4f; strands = 1; jointsPerStrand = 6; variation = 0.2f;
                    gridColumns = 6; gridRows = 16; break;
                case 2: // 後ろ髪
                    pinnedRange = 0.08f; stiffness = 0.35f; rootHardness = 5f; damping = 0.3f; tipBounce = 0.35f; airDrag = 0.3f;
                    motionGain = 2.2f; droop = 0.65f; maxSwing = 0.25f; breeze = 0.015f; breezeSpeed = 0.3f; bend = 0.45f;
                    strands = 3; jointsPerStrand = 7; variation = 0.3f; gridColumns = 12; gridRows = 18; break;
                case 3: // ツインテール
                    pinnedRange = 0.06f; stiffness = 0.3f; damping = 0.22f; tipBounce = 0.55f; airDrag = 0.2f; motionGain = 2.8f;
                    droop = 0.8f; maxSwing = 0.4f; breeze = 0.012f; bend = 0.55f; strands = 1; jointsPerStrand = 8; variation = 0.2f;
                    gridColumns = 6; gridRows = 20; break;
                case 4: // アホ毛
                    rootSide = SwayRootSide.Bottom; pinnedRange = 0.05f; stiffness = 0.55f; rootHardness = 3f; damping = 0.15f;
                    tipBounce = 0.75f; airDrag = 0.1f; motionGain = 3.5f; droop = 0.25f; maxSwing = 0.45f; breeze = 0.02f; breezeSpeed = 0.8f;
                    bend = 0.6f; strands = 1; jointsPerStrand = 4; variation = 0f; gridColumns = 4; gridRows = 10; break;
                case 5: // 三つ編み
                    pinnedRange = 0.06f; stiffness = 0.4f; damping = 0.45f; tipBounce = 0.15f; airDrag = 0.1f; motionGain = 1.6f;
                    droop = 0.9f; maxSwing = 0.25f; breeze = 0.005f; bend = 0.25f; strands = 1; jointsPerStrand = 6; variation = 0f;
                    gridColumns = 6; gridRows = 16; break;
                case 6: // ふわふわ
                    pinnedRange = 0.08f; stiffness = 0.25f; rootHardness = 3f; damping = 0.3f; tipBounce = 0.5f; airDrag = 0.6f;
                    motionGain = 2.2f; droop = 0.4f; maxSwing = 0.3f; breeze = 0.03f; breezeSpeed = 0.5f; bend = 0.6f;
                    strands = 3; jointsPerStrand = 6; variation = 0.5f; gridColumns = 10; gridRows = 16; break;
            }
        }

        public void CopyFrom(OpenekoHairSettings o)
        {
            CopyBaseFrom(o);
            bend = o.bend; strands = o.strands; jointsPerStrand = o.jointsPerStrand; variation = o.variation;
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

        [HideInInspector] public HairWeights weights = new HairWeights();

        [Tooltip("Layout/ld_autorig.json から部品に対応した中心線・固定域・枝の重みを読みます。空・別の絵のデータ・壊れたデータなら、今まで通りの直線の背骨で動く。")]
        public TextAsset autoRig;
        [NonSerialized] string autoRigState = "";
        [NonSerialized] bool usingCurve;
        LDAutoRigData rigShape;
        float[] rigMobility, branchWeights;
        public int AutoBranchCount => branchWeights == null ? 0 : S;
        [NonSerialized] TextAsset builtAutoRig;
        Vector2[] curveL; float[] curveArc;   // 中心線(ローカル)と根元からの長さ

        /// <summary>自動リギングのデータを使って動いているか。</summary>
        public bool UsingAutoRig { get { return built && rigShape != null; } }
        /// <summary>自動リギングのデータの状態(使っている / 使わなかった理由)。</summary>
        public string AutoRigState { get { return autoRigState; } }

        public float VertexWeight(SwaySpriteMesh mesh, int index)
        {
            var settings = Active;
            float t = mesh.along[index];
            if (settings.Mobility(t) <= 0f) return 0f;
            return weights.AtVertex(mesh, index, settings.Softness(t));
        }

        SwaySpriteMesh sm;
        SpriteRenderer sr;
        int S, J;                       // 毛束の数・節の数
        Vector2[] offsets;
        Vector2[] jointUV;
        float[] jointSoftness, pinLimit;
        float acrossLimit, alongLimit;
        float[] jointS;                 // 節の位置(根元0〜先1)
        Vector3[] restJ;                // 節の元の位置(ローカル)  [k*J + j]
        Vector2[] pos, vel, pred, tgtPrev, tgtNow;  // 節(ワールド)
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
            sm.AlignHairWeights();
            float fixedFrac = SetupAutoRig();
            offsets = new Vector2[sm.rest.Length];
            pinLimit = new float[sm.rest.Length];
            // 隣の頂点との変位差を各軸で辺長の40%以内にする。
            // 三角形の面積比は最小でも (1-.4)^2 - .4^2 = .2 となり、反転しない。
            float dx = Mathf.Abs(sm.rest[1].x - sm.rest[0].x);
            float dy = Mathf.Abs(sm.rest[sm.cols + 1].y - sm.rest[0].y);
            acrossLimit = .4f * (sm.alongIsRows ? dx : dy);
            alongLimit = .4f * (sm.alongIsRows ? dy : dx);
            sm.CreateRenderer(sr);
            builtKey = s.StructureKey(); builtFlipX = sr.flipX; builtFlipY = sr.flipY;

            S = usingCurve ? 1 : Mathf.Clamp(s.strands, 1, 12);
            if (rigShape != null && rigShape.kind == "back")
            {
                S = rigShape.paths.Length;
                branchWeights = new float[sm.rest.Length * S];
                for (int v = 0; v < sm.rest.Length; v++)
                {
                    float u = (float)(v % (sm.cols + 1)) / sm.cols;
                    float y = 1f - (float)(v / (sm.cols + 1)) / sm.rows;
                    for (int k = 0; k < S; k++)
                        branchWeights[v * S + k] = rigShape.BranchWeight(k, u, y);
                }
            }
            J = Mathf.Clamp(s.jointsPerStrand, 2, 12);
            // 自動リギング: データの固定域(切り口から動かさない長さ)が「固定する範囲」より長ければ、そちらに合わせる
            float p0 = Mathf.Clamp(usingCurve ? Mathf.Max(s.pinnedRange, fixedFrac) : s.pinnedRange, 0f, 0.9f);
            jointS = new float[J];
            for (int j = 0; j < J; j++) jointS[j] = p0 + (1f - p0) * j / (J - 1);

            int nj = S * J;
            restJ = new Vector3[nj];
            jointUV = new Vector2[nj];
            jointSoftness = new float[nj];
            pos = new Vector2[nj]; vel = new Vector2[nj]; pred = new Vector2[nj]; tgtPrev = new Vector2[nj]; tgtNow = new Vector2[nj];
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
                    restJ[k * J + j] = usingCurve
                        ? (Vector3)LDAutoRigData.PointAtArc(curveL, curveArc, jointS[j] * curveArc[curveArc.Length - 1])
                        : sm.AxisToLocal(aPx, bPx);
                    if (branchWeights != null)
                        restJ[k * J + j] = rigShape.BranchPoint(sr, k, jointS[j]);
                    var point = restJ[k * J + j];
                    var uv = sr.sprite.pivot + new Vector2(sr.flipX ? -point.x : point.x, sr.flipY ? -point.y : point.y) * sr.sprite.pixelsPerUnit;
                    jointUV[k * J + j] = new Vector2(uv.x / sr.sprite.rect.width, uv.y / sr.sprite.rect.height);
                    if (j > 0) len += (restJ[k * J + j] - restJ[k * J + j - 1]).magnitude;
                }
                strandLenLocal[k] = Mathf.Max(0.0001f, len);
                strandFreqMul[k] = 1f + s.variation * 0.35f * ((float)rng.NextDouble() * 2f - 1f);
                strandPhase[k] = (float)rng.NextDouble() * 100f;
                if (rigShape != null && rigShape.kind == "front") strandPhase[k] += rigShape.phase;
            }
            for (int i = 0; i < nj; i++)
            {
                Vector2 p = m.MultiplyPoint3x4(restJ[i]);
                pos[i] = p; tgtPrev[i] = p; tgtNow[i] = p; vel[i] = Vector2.zero;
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

        /// <summary>
        /// 自動リギングのデータを読み、使えるなら中心線を用意して、網の点の「根元からの位置」(sm.along)を
        /// 中心線への射影で付け直す(柔らかさ・固定範囲・ウェイト塗りがその値を使う)。
        /// 戻り値は固定域の長さの割合(0〜1)。使わないときは 0 で、今まで通りの直線の背骨になる。
        /// </summary>
        float SetupAutoRig()
        {
            rigShape = null;
            branchWeights = null;
            rigMobility = null;
            usingCurve = false; curveL = null; curveArc = null; builtAutoRig = autoRig;
            if (autoRig == null || Active.rootSide != SwayRootSide.Top) { autoRigState = ""; return 0f; }
            string reason, note = null;
            var d = LDAutoRigData.Find(autoRig, name, out reason);
            if (d != null) reason = d.Check(sr.sprite, out note);
            if (reason != null)
            {
                autoRigState = "使っていません: " + reason + "(今まで通りの直線の背骨で動きます)";
                Debug.LogWarning("[OpenekoHair] " + name + ": 自動リギングのデータ " + autoRig.name + " を" + autoRigState, this);
                return 0f;
            }
            if (d.IsCloth) return 0f;
            rigShape = d;
            if (d.kind == "front" || d.kind == "back")
            {
                if (d.kind == "front") rigMobility = d.PinWeights(sm);
                autoRigState = (d.kind == "front" ? "前髪の接合域を固定" : "後ろ髪の枝 " + d.paths.Length + " 本") + note;
                return 0f;
            }
            d.CenterlineLocal(sr.sprite, sr.flipX, sr.flipY, out curveL, out curveArc);
            float len = curveArc[curveArc.Length - 1];
            float lenPx = 0f;
            for (int i = 1; i < d.CenterCount; i++) lenPx += (d.CenterPx(i) - d.CenterPx(i - 1)).magnitude;
            for (int v = 0; v < sm.rest.Length; v++)
                sm.along[v] = Mathf.Clamp01(LDAutoRigData.ProjectArc(curveL, curveArc, sm.rest[v]) / len);
            sm.lengthLocal = len;
            sm.rootCenterLocal = curveL[0];
            usingCurve = true;
            autoRigState = "使っています: 中心線 " + d.CenterCount + " 点・長さ " + lenPx.ToString("0") + " px・固定域 " + d.fixedLength.ToString("0.0") + " px"
                         + (string.IsNullOrEmpty(note) ? "" : "(" + note + ")");
            return lenPx > 0f ? Mathf.Clamp01(d.fixedLength / lenPx) : 0f;
        }

        /// <summary>動かしていないときのギズモ用: データの中心線と節(ローカル座標)。使えなければ false。</summary>
        public bool AutoRigPreview(out Vector2[] centerLocal, out Vector2[] jointsLocal, out string state)
        {
            centerLocal = null; jointsLocal = null; state = "";
            if (autoRig == null) return false;
            if (sr == null) sr = GetComponent<SpriteRenderer>();
            if (sr == null || sr.sprite == null) { state = "絵がありません"; return false; }
            string reason, note;
            var d = LDAutoRigData.Find(autoRig, name, out reason);
            if (d != null) reason = d.Check(sr.sprite, out note);
            if (reason != null) { state = reason; return false; }
            if (d.IsCloth || d.kind == "front" || d.kind == "back") { state = d.kind; return false; }
            float[] arc;
            d.CenterlineLocal(sr.sprite, sr.flipX, sr.flipY, out centerLocal, out arc);
            var s = Active;
            int j = Mathf.Clamp(s.jointsPerStrand, 2, 12);
            float lenPx = 0f;
            for (int i = 1; i < d.CenterCount; i++) lenPx += (d.CenterPx(i) - d.CenterPx(i - 1)).magnitude;
            float p0 = Mathf.Clamp(Mathf.Max(s.pinnedRange, lenPx > 0f ? d.fixedLength / lenPx : 0f), 0f, 0.9f);
            jointsLocal = new Vector2[j];
            for (int i = 0; i < j; i++) jointsLocal[i] = LDAutoRigData.PointAtArc(centerLocal, arc, (p0 + (1f - p0) * i / (j - 1)) * arc[arc.Length - 1]);
            state = "使えます";
            return true;
        }

        float JointWeight(OpenekoHairSettings s, int index)
        {
            var uv = jointUV[index];
            return weights.Evaluate(uv.x, uv.y, s.Softness(jointS[index % J]));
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
                for (int j = 1; j < J; j++) vel[k * J + j] += worldVelocity * JointWeight(s, k * J + j);
        }

        public void ResetShape()
        {
            if (!built) return;
            Matrix4x4 m = transform.localToWorldMatrix;
            for (int i = 0; i < pos.Length; i++) { pos[i] = m.MultiplyPoint3x4(restJ[i]); vel[i] = Vector2.zero; tgtPrev[i] = pos[i]; }
            prevL2W = m;
        }

        void LateUpdate()
        {
            if (!Application.isPlaying) return;
            if (sr == null) return;
            var s = Active;
            if (!built || sm == null || sm.BuiltSprite != sr.sprite || builtKey != s.StructureKey() || builtFlipX != sr.flipX || builtFlipY != sr.flipY || builtAutoRig != autoRig)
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
            if (dt > 0.1f) { ResetShape(); return; }
            Matrix4x4 now = transform.localToWorldMatrix;
            int nj = pos.Length;

            // 体や頭の動きを、どれだけ伝えるか(OpenekoCloth と同じ考え方)
            if (hasPrev)
            {
                Matrix4x4 delta = now * prevL2W.inverse;
                float g = s.motionGain;
                for (int i = 0; i < nj; i++)
                {
                    Vector2 pc = delta.MultiplyPoint3x4(pos[i]);
                    Vector2 vc = delta.MultiplyVector(vel[i]);
                    pos[i] = pc + (pos[i] - pc) * g;
                    vel[i] = vc + (vel[i] - vc) * g;
                    Vector2 tc = delta.MultiplyPoint3x4(tgtPrev[i]);
                    tgtPrev[i] = tc + (tgtPrev[i] - tc) * g;
                }
            }

            Vector2 alongW = now.MultiplyVector(sm.alongDirLocal);
            Vector2 acrossW = now.MultiplyVector(sm.acrossDirLocal);
            float scale = Mathf.Max(0.0001f, alongW.magnitude);
            alongW = alongW.sqrMagnitude > 0f ? alongW.normalized : Vector2.down;
            acrossW = acrossW.sqrMagnitude > 0f ? acrossW.normalized : Vector2.right;
            float tilt = Mathf.DeltaAngle(restAngle, SwayMath.WorldAngle(transform));
            float fTip = SwayMath.StiffnessToHz(s.stiffness);
            float fRoot = Mathf.Min(SwayMath.MaxHz, fTip * s.rootHardness);
            float z0 = SwayMath.DampingToZeta(s.damping);
            float drag = s.airDrag * 8f;
            float tm = Time.time * s.breezeSpeed;
            float maxOmega = 0f;
            lengthWorld = 0f;

            // 目標の形(元の形 + 傾いた分だけ真下へ垂れる + そよ風)
            for (int k = 0; k < S; k++)
            {
                float lenW = strandLenLocal[k] * scale;
                if (lenW > lengthWorld) lengthWorld = lenW;
                Vector2 rootW = now.MultiplyPoint3x4(restJ[k * J]);
                float amp = s.breeze * lenW;
                for (int j = 0; j < J; j++)
                {
                    int i = k * J + j;
                    float sf = jointSoftness[i] = JointWeight(s, i);
                    Vector2 p = now.MultiplyPoint3x4(restJ[i]);
                    if (j > 0 && s.droop > 0f && tilt != 0f) p = rootW + SwayMath.Rotate(p - rootW, -tilt * s.droop * sf);
                    if (j > 0 && amp > 0f)
                    {
                        float nx = SwayMath.Noise(tm + strandPhase[k], 3.1f + k * 1.7f);
                        float ny = SwayMath.Noise(tm * 1.3f + strandPhase[k], 9.7f + k * 1.3f);
                        p += (acrossW * nx + alongW * ny * 0.25f) * amp * sf;
                    }
                    tgtNow[i] = p;
                    float f = Mathf.Min(SwayMath.MaxHz, Mathf.Lerp(fRoot, fTip, sf) * strandFreqMul[k]);
                    if (f * Mathf.PI * 2f > maxOmega) maxOmega = f * Mathf.PI * 2f;
                }
            }

            int steps = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max(dt * 120f, dt * maxOmega / 1.2f)), 1, 12);
            float h = dt / steps;
            for (int st = 0; st < steps; st++)
            {
                float fr = (float)(st + 1) / steps;
                for (int k = 0; k < S; k++)
                {
                    float lenW = strandLenLocal[k] * scale;
                    float maxDev = s.maxSwing * lenW;
                    int i0 = k * J;
                    // 根元の節は動かない
                    pred[i0] = Vector2.Lerp(tgtPrev[i0], tgtNow[i0], fr);
                    for (int j = 1; j < J; j++)
                    {
                        int i = i0 + j;
                        float sf = jointSoftness[i];
                        float w = Mathf.Min(SwayMath.MaxHz, Mathf.Lerp(fRoot, fTip, sf) * strandFreqMul[k]) * Mathf.PI * 2f;
                        float ze = z0 * Mathf.Lerp(1f, 1f - 0.85f * s.tipBounce, sf);
                        Vector2 tg = Vector2.Lerp(tgtPrev[i], tgtNow[i], fr);
                        Vector2 vt = (tgtNow[i] - tgtPrev[i]) / dt;
                        Vector2 a = (tg - pos[i]) * (w * w) - (vel[i] - vt) * (2f * ze * w) - vel[i] * drag;
                        vel[i] += a * h;
                        Vector2 p = pos[i] + vel[i] * h;
                        Vector2 off = p - tg;
                        float lim = maxDev * (0.2f + 0.8f * sf);
                        if (off.sqrMagnitude > lim * lim) p = tg + off.normalized * lim;
                        pred[i] = p;
                    }
                    // 髪は伸びない: 根元から順に、節の長さを元に戻す
                    for (int j = 1; j < J; j++)
                    {
                        int i = i0 + j;
                        float rl = (tgtNow[i] - tgtNow[i - 1]).magnitude;
                        Vector2 d = pred[i] - pred[i - 1];
                        float len = d.magnitude;
                        pred[i] = len > 1e-7f ? pred[i - 1] + d * (rl / len) : pred[i - 1] + (tgtNow[i] - tgtNow[i - 1]);
                    }
                    for (int j = 0; j < J; j++)
                    {
                        int i = i0 + j;
                        vel[i] = (pred[i] - pos[i]) / h;
                        pos[i] = pred[i];
                    }
                }
            }
            for (int i = 0; i < nj; i++) tgtPrev[i] = tgtNow[i];
            prevL2W = now;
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
            bool paintedPin = false;
            for (int v = 0; v < nv; v++)
            {
                Vector2 rp = sm.rest[v];
                float u = (sm.along[v] - s0) * inv * (J - 1);
                Vector2 result;
                if (branchWeights != null)
                {
                    result = Vector2.zero;
                    for (int k = 0; k < S; k++)
                        result += branchWeights[v * S + k] * (DeformBy(k, u, rp) - rp);
                    result += rp;
                }
                else
                {
                    result = DeformBy(vk0[v], u, rp);
                    if (vk1[v] != vk0[v] && vw[v] > 0f)
                        result = Vector2.Lerp(result, DeformBy(vk1[v], u, rp), vw[v]);
                }
                // 節の回転で固定部分の端が動かないよう、頂点にも固定範囲を適用する。
                Vector2 displacement = (result - rp) * s.Mobility(sm.along[v]);
                if (weights.HasPaint)
                {
                    // 節の間や毛束の端にも筆の効果を反映する。自動値との差で補正し、未塗装なら等倍。
                    float automatic = s.Softness(sm.along[v]);
                    float weight = weights.AtVertex(sm, v, automatic);
                    bool pin = weight <= 0f && (automatic > 0f || weights.AtVertex(sm, v, 1f) <= 0f);
                    pinLimit[v] = pin ? 0f : float.PositiveInfinity;
                    paintedPin |= pin && s.Mobility(sm.along[v]) > 0f;
                    float gain = weight <= automatic && automatic > 0f
                        ? weight / automatic
                        : 1f + 2f * (weight - automatic);
                    displacement *= pin ? 0f : gain;
                }
                if (rigMobility != null)
                {
                    displacement *= rigMobility[v];
                    if (!weights.HasPaint) pinLimit[v] = float.PositiveInfinity;
                    if (rigMobility[v] <= 0f) { pinLimit[v] = 0f; paintedPin = true; }
                }
                displacement = Vector2.ClampMagnitude(displacement * s.strength, s.maxSwing * sm.lengthLocal);
                offsets[v] = displacement;
            }
            PreventFolds(s.rootSide, s.maxSwing * sm.lengthLocal);
            if (paintedPin) KeepPaintedPins();
            sm.ApplyDeformed();
        }

        // 幅方向を中央から左右へ整えてから、固定した根元から毛先へ進む。
        // 各成分を直前の列の範囲で挟むと、先に整えた幅方向の差も維持できる。
        void PreventFolds(SwayRootSide side, float maxOffset)
        {
            int width = sm.alongIsRows ? sm.cols : sm.rows;
            int length = sm.alongIsRows ? sm.rows : sm.cols;
            int across = sm.alongIsRows ? 1 : sm.cols + 1;
            int along = sm.alongIsRows ? sm.cols + 1 : 1;
            bool reverse = side == SwayRootSide.Top || side == SwayRootSide.Right;
            int start = reverse ? length * along : 0;
            if (reverse) along = -along;

            float largestSq = 0f;
            for (int row = 0; row <= length; row++, start += along)
            {
                int center = start + (width / 2) * across;
                int end = start + width * across;
                for (int v = center - across; v >= start; v -= across)
                    LimitDifference(v, v + across, acrossLimit);
                for (int v = center + across; v <= end; v += across)
                    LimitDifference(v, v - across, acrossLimit);
                for (int v = start; v <= end; v += across)
                {
                    if (row > 0) LimitDifference(v, v - along, alongLimit);
                    largestSq = Mathf.Max(largestSq, offsets[v].sqrMagnitude);
                }
            }
            // 個別に再クランプすると辺の制約を壊すため、上限超過分だけ一様に縮小。
            float scale = largestSq > maxOffset * maxOffset ? maxOffset / Mathf.Sqrt(largestSq) : 1f;
            for (int v = 0; v < offsets.Length; v++)
                sm.deformed[v] = sm.rest[v] + (Vector3)(offsets[v] * scale);
        }

        // 任意の場所を固定したときも、反転防止の辺ごとの制限を保つ。
        // 最寄りの固定点から許される変位を２方向の走査で求める。
        void KeepPaintedPins()
        {
            int stride = sm.cols + 1;
            float dx = sm.alongIsRows ? acrossLimit : alongLimit;
            float dy = sm.alongIsRows ? alongLimit : acrossLimit;
            for (int v = 0; v < pinLimit.Length; v++)
            {
                if (v % stride > 0) pinLimit[v] = Mathf.Min(pinLimit[v], pinLimit[v - 1] + dx);
                if (v >= stride) pinLimit[v] = Mathf.Min(pinLimit[v], pinLimit[v - stride] + dy);
            }
            for (int v = pinLimit.Length - 1; v >= 0; v--)
            {
                if (v % stride < sm.cols) pinLimit[v] = Mathf.Min(pinLimit[v], pinLimit[v + 1] + dx);
                if (v + stride < pinLimit.Length) pinLimit[v] = Mathf.Min(pinLimit[v], pinLimit[v + stride] + dy);
                float limit = pinLimit[v];
                Vector3 offset = sm.deformed[v] - sm.rest[v];
                offset.x = Mathf.Clamp(offset.x, -limit, limit);
                offset.y = Mathf.Clamp(offset.y, -limit, limit);
                sm.deformed[v] = sm.rest[v] + offset;
            }
        }

        void LimitDifference(int vertex, int neighbor, float limit)
        {
            Vector2 p = offsets[neighbor];
            offsets[vertex].x = Mathf.Clamp(offsets[vertex].x, p.x - limit, p.x + limit);
            offsets[vertex].y = Mathf.Clamp(offsets[vertex].y, p.y - limit, p.y + limit);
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
