// 布の揺れ(OpenekoCloth)と髪の揺れ(OpenekoHair)が共通で使う部品。
// ・絵(Sprite)の上に網目のメッシュを張り、SpriteRenderer の代わりに描く
// ・絵の透明度を見て「根元の線」と「先の線」を自動で見つける(VRMのウェイトのグラデーションに近い考え方)
// ・設定の共通部分(硬さ・揺れの大きさ・垂れやすさ・そよ風 など)
// このファイル自体を GameObject に付ける必要はない。
using System;
using UnityEngine;

namespace Openeko
{
    /// <summary>部品の「根元」が絵のどちら側にあるか。</summary>
    public enum SwayRootSide
    {
        [InspectorName("上 (スカート・ネクタイ・髪など、上から下がる)")] Top = 0,
        [InspectorName("下 (アホ毛など、下から上へ伸びる)")] Bottom = 1,
        [InspectorName("左 (左側が付け根)")] Left = 2,
        [InspectorName("右 (右側が付け根)")] Right = 3,
    }

    /// <summary>布と髪で共通の設定。数値の意味は Inspector のラベルとツールチップに日本語で出る。</summary>
    [Serializable]
    public class SwayBaseSettings
    {
        // ── 根元と柔らかさの分布 ──
        public SwayRootSide rootSide = SwayRootSide.Top;
        public bool autoDetectRoot = true;              // 絵の透明度から根元の線・先の線を自動で見つける
        [Range(0f, 0.9f)] public float pinnedRange = 0.08f;     // 根元から、まったく動かない範囲(0〜1 = 長さの割合)
        [Range(0.01f, 0.5f)] public float pinnedFade = 0.15f;   // 動かない所から動く所へ、なめらかに変わる幅
        public AnimationCurve softnessCurve = DefaultCurve();   // 柔らかさの分布(横=根元0〜先1、縦=柔らかさ0〜1)
        [Range(1f, 8f)] public float rootHardness = 4f;         // 根元が先より何倍硬いか

        // ── 基本 ──
        [Range(0f, 3f)] public float strength = 1f;    // 風・慣性・つまみを含む最終変位の倍率
        [Range(0f, 1f)] public float stiffness = 0.45f;         // 硬さ(先の部分の戻る速さ)。0=とても柔らかい / 1=とても硬い
        [Range(0f, 5f)] public float motionGain = 2f;           // 揺れの大きさ(体や頭の動きがどれだけ伝わるか)。1=物理どおり
        [Range(0f, 1f)] public float damping = 0.3f;            // 揺れの収まりやすさ。0=いつまでも揺れる / 1=すぐ止まる
        [Range(0f, 1f)] public float droop = 0.5f;              // 傾いたとき下へ垂れる強さ。0=一緒に傾く / 1=真下へ垂れる
        [Range(0f, 0.2f)] public float breeze = 0.02f;          // そよ風(何もしなくても揺れる量、長さの割合)

        // ── 性質 ──
        [Range(0f, 1f)] public float tipBounce = 0.3f;          // 先のはずみ(先ほど止まりにくく、ぴょこっと返る)
        [Range(0f, 1f)] public float airDrag = 0.2f;            // 空気抵抗(大きいほど、ふわっとゆっくり)
        [Range(0.02f, 1f)] public float maxSwing = 0.3f;        // 揺れの上限(長さの割合)。これ以上は離れない
        [Range(0.05f, 3f)] public float breezeSpeed = 0.4f;     // そよ風の速さ

        // ── 網 ──
        [Range(0.01f, 0.9f)] public float alphaThreshold = 0.1f;   // これより不透明な所を「絵がある所」とみなす

        public static AnimationCurve DefaultCurve()
        {
            // 根元はほとんど動かず、先へ行くほど柔らかくなる(2乗に近い形)
            return new AnimationCurve(new Keyframe(0f, 0f, 0f, 0f), new Keyframe(1f, 1f, 2f, 0f));
        }

        public static AnimationCurve LinearCurve()
        {
            return new AnimationCurve(new Keyframe(0f, 0f, 1f, 1f), new Keyframe(1f, 1f, 1f, 1f));
        }

        public static AnimationCurve LateCurve()
        {
            // 半分くらいまで硬く、そこから急に柔らかくなる(ネクタイの結び目の下・フリルなど)
            return new AnimationCurve(new Keyframe(0f, 0f, 0f, 0f), new Keyframe(0.45f, 0.15f, 0.8f, 0.8f), new Keyframe(1f, 1f, 1.8f, 0f));
        }

        /// <summary>柔らかさ(0〜1)。カーブが空なら2乗で代用。</summary>
        public float Softness(float t)
        {
            t = Mathf.Clamp01(t);
            if (softnessCurve == null || softnessCurve.length == 0) return t * t;
            return Mathf.Clamp01(softnessCurve.Evaluate(t));
        }

        /// <summary>0=固定、1=自由に動く。</summary>
        public float Mobility(float t)
        {
            if (t <= pinnedRange) return 0f;
            return Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((t - pinnedRange) / Mathf.Max(0.0001f, pinnedFade)));
        }

        public void CopyBaseFrom(SwayBaseSettings o)
        {
            rootSide = o.rootSide; autoDetectRoot = o.autoDetectRoot; pinnedRange = o.pinnedRange; pinnedFade = o.pinnedFade;
            softnessCurve = o.softnessCurve != null ? new AnimationCurve(o.softnessCurve.keys) : DefaultCurve();
            rootHardness = o.rootHardness; strength = o.strength; stiffness = o.stiffness; motionGain = o.motionGain; damping = o.damping; droop = o.droop;
            breeze = o.breeze; tipBounce = o.tipBounce; airDrag = o.airDrag; maxSwing = o.maxSwing; breezeSpeed = o.breezeSpeed;
            alphaThreshold = o.alphaThreshold;
        }
    }

    /// <summary>計算に使う小さな関数。</summary>
    public static class SwayMath
    {
        public const float MaxHz = 15f;

        /// <summary>硬さ(0〜1)→ 揺れの速さ(Hz)。0=0.6Hz(ゆっくり) / 0.5=約2Hz / 1=約7Hz(きびきび)。</summary>
        public static float StiffnessToHz(float stiffness)
        {
            return 0.6f * Mathf.Pow(12f, Mathf.Clamp01(stiffness));
        }

        /// <summary>収まりやすさ(0〜1)→ 減衰比。</summary>
        public static float DampingToZeta(float damping)
        {
            return Mathf.Lerp(0.04f, 0.9f, Mathf.Clamp01(damping));
        }

        public static Vector2 Rotate(Vector2 v, float deg)
        {
            float r = deg * Mathf.Deg2Rad;
            float c = Mathf.Cos(r), s = Mathf.Sin(r);
            return new Vector2(v.x * c - v.y * s, v.x * s + v.y * c);
        }

        public static float AngleOf(Vector2 v)
        {
            return Mathf.Atan2(v.y, v.x) * Mathf.Rad2Deg;
        }

        /// <summary>なめらかな -1〜1 のゆらぎ。</summary>
        public static float Noise(float x, float y)
        {
            return Mathf.PerlinNoise(x, y) * 2f - 1f;
        }

        /// <summary>何回もくり返す拘束で、1回あたりの強さに直す。</summary>
        public static float PerIteration(float k, int iterations)
        {
            k = Mathf.Clamp01(k);
            if (k >= 0.9999f) return 1f;
            return 1f - Mathf.Pow(1f - k, 1f / Mathf.Max(1, iterations));
        }

        public static float WorldAngle(Transform t)
        {
            return AngleOf(t.right);
        }
    }

    /// <summary>
    /// 絵(Sprite)を網目に分け、根元からの距離(0〜1)を点ごとに求め、
    /// SpriteRenderer の代わりに描くメッシュを用意する。
    /// </summary>
    public class SwaySpriteMesh
    {
        // ── 解析結果 ──
        public int cols, rows;              // マスの数(点の数は (cols+1)*(rows+1))
        public Vector3[] rest;              // 元の形の点の位置(部品のローカル座標)
        public Vector3[] deformed;          // 揺れたあとの点の位置
        public float[] along;               // 根元0〜先1(その列の根元の線・先の線で正規化)
        public float[] across;              // 横方向0〜1
        public float[] lineRootPx, lineTipPx;   // 線ごとの根元・先の位置(ピクセル、根元側から測る)
        public int lineCount;
        public float lenAlongPx, lenAcrossPx;
        public float acrossMin = 0f, acrossMax = 1f;   // 絵がある横の範囲(0〜1)
        public float lengthLocal = 1f;      // 根元から先までの長さ(ローカル)
        public float widthLocal = 1f;
        public bool usedAlpha;              // 透明度を読めたか
        public bool alongIsRows;            // 根元→先が「行」の向きか(上下が根元のとき true)
        public Vector2 alongDirLocal, acrossDirLocal;
        public Vector2 rootCenterLocal;     // 根元の線の真ん中
        public string warning;              // 解析で気づいたこと(Inspectorに出す)

        Sprite sprite;
        float ppu;
        Vector2 pivotPx;
        Rect rectPx;
        bool flipX, flipY;
        SwayRootSide side;

        // ── 描画 ──
        public Mesh mesh;
        GameObject meshObject;
        MeshRenderer mr;
        MeshFilter mf;
        SpriteRenderer sr;
        MaterialPropertyBlock mpb;
        Color lastColor = new Color(-1f, 0f, 0f, 0f);
        Color32[] colorBuf;

        public Sprite BuiltSprite { get { return sprite; } }
        public bool HasRenderer { get { return meshObject != null; } }

        public int Index(int i, int j) { return j * (cols + 1) + i; }

        /// <summary>絵を解析する(描画は作らない)。失敗したら false。</summary>
        public bool Analyze(Sprite sp, bool fx, bool fy, int gridCols, int gridRows, SwayRootSide rootSide, bool autoRoot, float alphaThr)
        {
            warning = null;
            sprite = sp;
            if (sp == null) { warning = "絵(Sprite)が入っていません。"; return false; }
            flipX = fx; flipY = fy; side = rootSide;
            cols = Mathf.Clamp(gridCols, 1, 64);
            rows = Mathf.Clamp(gridRows, 1, 64);
            ppu = sp.pixelsPerUnit > 0f ? sp.pixelsPerUnit : 100f;
            rectPx = sp.rect;
            pivotPx = sp.pivot;
            alongIsRows = side == SwayRootSide.Top || side == SwayRootSide.Bottom;
            lenAlongPx = alongIsRows ? rectPx.height : rectPx.width;
            lenAcrossPx = alongIsRows ? rectPx.width : rectPx.height;
            lineCount = (alongIsRows ? cols : rows) + 1;

            // 透明度を読む
            Color32[] pix = null;
            int texW = 0;
            usedAlpha = false;
            if (autoRoot)
            {
                Texture2D tex = sp.texture;
                if (tex != null && tex.isReadable)
                {
                    try { pix = tex.GetPixels32(); texW = tex.width; usedAlpha = pix != null && pix.Length == tex.width * tex.height; }
                    catch (Exception) { pix = null; usedAlpha = false; }
                }
                if (!usedAlpha) warning = "絵の透明度を読めないため、根元は絵のふちの直線として扱っています(画像の Read/Write を有効にすると自動で見つけます)。";
                else if (sp.packed && sp.packingMode == SpritePackingMode.Tight) warning = "アトラスに詰めた(Tight)絵は形がずれることがあります。";
            }
            byte thr = (byte)Mathf.Clamp(Mathf.RoundToInt(alphaThr * 255f), 1, 254);

            // 線ごとに、根元(最初に絵がある所)と先(最後に絵がある所)を探す
            lineRootPx = new float[lineCount];
            lineTipPx = new float[lineCount];
            bool[] valid = new bool[lineCount];
            float bandHalf = lenAcrossPx / Mathf.Max(1, lineCount - 1) * 0.5f;
            int firstValid = -1, lastValid = -1;
            for (int k = 0; k < lineCount; k++)
            {
                lineRootPx[k] = 0f; lineTipPx[k] = lenAlongPx;
                if (!usedAlpha) { valid[k] = true; continue; }
                float b = lenAcrossPx * k / Mathf.Max(1, lineCount - 1);
                float step = Mathf.Max(1f, lenAlongPx / 512f);
                float first = -1f, last = -1f;
                for (float a = 0f; a <= lenAlongPx; a += step)
                {
                    bool hit = false;
                    for (int s = -1; s <= 1 && !hit; s++)
                    {
                        float bb = Mathf.Clamp(b + s * bandHalf * 0.8f, 0f, lenAcrossPx - 0.5f);
                        if (AlphaAtAxis(pix, texW, a, bb) >= thr) hit = true;
                    }
                    if (hit) { if (first < 0f) first = a; last = a; }
                }
                if (first >= 0f && last - first >= 1f)
                {
                    valid[k] = true; lineRootPx[k] = first; lineTipPx[k] = last;
                    if (firstValid < 0) firstValid = k;
                    lastValid = k;
                }
            }
            if (usedAlpha)
            {
                if (firstValid < 0)
                {
                    warning = "絵が透明すぎて形を見つけられませんでした(「不透明とみなす境目」を下げてください)。";
                    for (int k = 0; k < lineCount; k++) { valid[k] = true; lineRootPx[k] = 0f; lineTipPx[k] = lenAlongPx; }
                    firstValid = 0; lastValid = lineCount - 1;
                }
                else
                {
                    // 絵がない線は、近い線の値で埋める
                    for (int k = 0; k < lineCount; k++)
                    {
                        if (valid[k]) continue;
                        int l = k - 1; while (l >= 0 && !valid[l]) l--;
                        int r = k + 1; while (r < lineCount && !valid[r]) r++;
                        if (l >= 0 && r < lineCount)
                        {
                            float f = (float)(k - l) / (r - l);
                            lineRootPx[k] = Mathf.Lerp(lineRootPx[l], lineRootPx[r], f);
                            lineTipPx[k] = Mathf.Lerp(lineTipPx[l], lineTipPx[r], f);
                        }
                        else if (l >= 0) { lineRootPx[k] = lineRootPx[l]; lineTipPx[k] = lineTipPx[l]; }
                        else { lineRootPx[k] = lineRootPx[r]; lineTipPx[k] = lineTipPx[r]; }
                    }
                    // 少しなめらかにする(ギザギザ防止)
                    float[] r0 = (float[])lineRootPx.Clone(), t0 = (float[])lineTipPx.Clone();
                    for (int k = 0; k < lineCount; k++)
                    {
                        int a0 = Mathf.Max(0, k - 1), a1 = Mathf.Min(lineCount - 1, k + 1);
                        lineRootPx[k] = (r0[a0] + r0[k] * 2f + r0[a1]) * 0.25f;
                        lineTipPx[k] = (t0[a0] + t0[k] * 2f + t0[a1]) * 0.25f;
                    }
                }
                acrossMin = (float)firstValid / Mathf.Max(1, lineCount - 1);
                acrossMax = (float)lastValid / Mathf.Max(1, lineCount - 1);
            }
            else { acrossMin = 0f; acrossMax = 1f; }

            // 点を並べる
            int n = (cols + 1) * (rows + 1);
            rest = new Vector3[n];
            deformed = new Vector3[n];
            along = new float[n];
            across = new float[n];
            float maxLen = 0f;
            for (int j = 0; j <= rows; j++)
            {
                for (int i = 0; i <= cols; i++)
                {
                    int v = Index(i, j);
                    float px = rectPx.width * i / cols;
                    float py = rectPx.height * j / rows;
                    rest[v] = PxToLocal(px, py);
                    deformed[v] = rest[v];
                    float a, b;
                    PxToAxis(px, py, out a, out b);
                    int k = alongIsRows ? i : j;
                    float len = Mathf.Max(1f, lineTipPx[k] - lineRootPx[k]);
                    along[v] = Mathf.Clamp01((a - lineRootPx[k]) / len);
                    across[v] = lenAcrossPx > 0f ? b / lenAcrossPx : 0f;
                    if (len > maxLen) maxLen = len;
                }
            }
            lengthLocal = Mathf.Max(0.0001f, maxLen / ppu);
            widthLocal = Mathf.Max(0.0001f, lenAcrossPx * Mathf.Max(0.05f, acrossMax - acrossMin) / ppu);

            alongDirLocal = AxisDirToLocal(1f, 0f);
            acrossDirLocal = AxisDirToLocal(0f, 1f);
            float midB = lenAcrossPx * (acrossMin + acrossMax) * 0.5f;
            rootCenterLocal = AxisToLocal(RootAtAcrossPx(midB), midB);

            // 三角形(絵がまったくないマスは描かない)
            int[] tris = BuildTriangles(pix, texW, thr);
            pendingTris = tris;
            return true;
        }

        // 髪は一枚の絵の中で束が斜めに走る。列ごとの最初の不透明画素は
        // 根元とは限らないため、同じ高さの頂点には共通の根元と毛先を使う。
        public void AlignHairWeights()
        {
            float root = Mathf.Min(lineRootPx);
            float tip = Mathf.Max(lineTipPx);
            float length = Mathf.Max(1f, tip - root);
            for (int k = 0; k < lineCount; k++)
            {
                lineRootPx[k] = root;
                lineTipPx[k] = tip;
            }
            for (int j = 0; j <= rows; j++)
            {
                for (int i = 0; i <= cols; i++)
                {
                    PxToAxis(rectPx.width * i / cols, rectPx.height * j / rows, out float a, out _);
                    along[Index(i, j)] = Mathf.Clamp01((a - root) / length);
                }
            }
            rootCenterLocal = AxisToLocal(root, lenAcrossPx * (acrossMin + acrossMax) * .5f);
            lengthLocal = length / ppu;
        }

        int[] pendingTris;
#if UNITY_EDITOR
        public int[] Triangles => pendingTris;
#endif

        int[] BuildTriangles(Color32[] pix, int texW, byte thr)
        {
            var list = new System.Collections.Generic.List<int>(cols * rows * 6);
            for (int j = 0; j < rows; j++)
            {
                for (int i = 0; i < cols; i++)
                {
                    if (usedAlpha && !CellHasPixels(pix, texW, i, j)) continue;
                    int a = Index(i, j), b = Index(i + 1, j), c = Index(i, j + 1), d = Index(i + 1, j + 1);
                    list.Add(a); list.Add(c); list.Add(b);
                    list.Add(b); list.Add(c); list.Add(d);
                }
            }
            return list.ToArray();
        }

        bool CellHasPixels(Color32[] pix, int texW, int i, int j)
        {
            // 1px 外側まで見て、少しでも絵があるマスは残す(ふちが欠けないように)
            float x0 = rectPx.width * i / cols - 1f, x1 = rectPx.width * (i + 1) / cols + 1f;
            float y0 = rectPx.height * j / rows - 1f, y1 = rectPx.height * (j + 1) / rows + 1f;
            int sx = Mathf.Clamp(Mathf.CeilToInt((x1 - x0) / 2f), 3, 24);
            int sy = Mathf.Clamp(Mathf.CeilToInt((y1 - y0) / 2f), 3, 24);
            for (int yy = 0; yy <= sy; yy++)
                for (int xx = 0; xx <= sx; xx++)
                    if (AlphaAtPx(pix, texW, Mathf.Lerp(x0, x1, (float)xx / sx), Mathf.Lerp(y0, y1, (float)yy / sy)) > 2) return true;
            return false;
        }

        byte AlphaAtPx(Color32[] pix, int texW, float px, float py)
        {
            int x = Mathf.Clamp(Mathf.FloorToInt(rectPx.x + px), (int)rectPx.x, (int)(rectPx.x + rectPx.width) - 1);
            int y = Mathf.Clamp(Mathf.FloorToInt(rectPx.y + py), (int)rectPx.y, (int)(rectPx.y + rectPx.height) - 1);
            int idx = y * texW + x;
            if (idx < 0 || idx >= pix.Length) return 0;
            return pix[idx].a;
        }

        byte AlphaAtAxis(Color32[] pix, int texW, float a, float b)
        {
            float px, py;
            AxisToPx(a, b, out px, out py);
            return AlphaAtPx(pix, texW, px, py);
        }

        // ピクセル(絵の左下が0)⇔ 根元からの距離 a・横の位置 b
        void PxToAxis(float px, float py, out float a, out float b)
        {
            float W = rectPx.width, H = rectPx.height;
            switch (side)
            {
                case SwayRootSide.Bottom: a = py; b = px; break;
                case SwayRootSide.Left: a = px; b = py; break;
                case SwayRootSide.Right: a = W - px; b = py; break;
                default: a = H - py; b = px; break;
            }
        }

        void AxisToPx(float a, float b, out float px, out float py)
        {
            float W = rectPx.width, H = rectPx.height;
            switch (side)
            {
                case SwayRootSide.Bottom: px = b; py = a; break;
                case SwayRootSide.Left: px = a; py = b; break;
                case SwayRootSide.Right: px = W - a; py = b; break;
                default: px = b; py = H - a; break;
            }
        }

        public Vector3 PxToLocal(float px, float py)
        {
            float x = (px - pivotPx.x) / ppu;
            float y = (py - pivotPx.y) / ppu;
            if (flipX) x = -x;
            if (flipY) y = -y;
            return new Vector3(x, y, 0f);
        }

        public Vector3 AxisToLocal(float aPx, float bPx)
        {
            float px, py;
            AxisToPx(aPx, bPx, out px, out py);
            return PxToLocal(px, py);
        }

        Vector2 AxisDirToLocal(float da, float db)
        {
            Vector3 p0 = AxisToLocal(0f, 0f);
            Vector3 p1 = AxisToLocal(da * 10f, db * 10f);
            Vector2 d = p1 - p0;
            return d.sqrMagnitude > 0f ? d.normalized : Vector2.down;
        }

        /// <summary>横の位置(ピクセル)での根元の位置(ピクセル)。</summary>
        public float RootAtAcrossPx(float bPx)
        {
            float f = Mathf.Clamp01(lenAcrossPx > 0f ? bPx / lenAcrossPx : 0f) * (lineCount - 1);
            int k0 = Mathf.Clamp(Mathf.FloorToInt(f), 0, lineCount - 1), k1 = Mathf.Min(lineCount - 1, k0 + 1);
            return Mathf.Lerp(lineRootPx[k0], lineRootPx[k1], f - k0);
        }

        public float TipAtAcrossPx(float bPx)
        {
            float f = Mathf.Clamp01(lenAcrossPx > 0f ? bPx / lenAcrossPx : 0f) * (lineCount - 1);
            int k0 = Mathf.Clamp(Mathf.FloorToInt(f), 0, lineCount - 1), k1 = Mathf.Min(lineCount - 1, k0 + 1);
            return Mathf.Lerp(lineTipPx[k0], lineTipPx[k1], f - k0);
        }

        // ── 描画まわり ──

        /// <summary>SpriteRenderer の代わりに描く、子の GameObject とメッシュを作る。</summary>
        public void CreateRenderer(SpriteRenderer target)
        {
            DestroyRenderer();
            sr = target;
            meshObject = new GameObject(target.gameObject.name + " (揺れの網)");
            meshObject.hideFlags = HideFlags.DontSave | HideFlags.NotEditable;
            meshObject.layer = target.gameObject.layer;
            meshObject.transform.SetParent(target.transform, false);
            meshObject.transform.localPosition = Vector3.zero;
            meshObject.transform.localRotation = Quaternion.identity;
            meshObject.transform.localScale = Vector3.one;
            mf = meshObject.AddComponent<MeshFilter>();
            mr = meshObject.AddComponent<MeshRenderer>();
            mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            mr.receiveShadows = false;
            mr.lightProbeUsage = UnityEngine.Rendering.LightProbeUsage.Off;
            mr.reflectionProbeUsage = UnityEngine.Rendering.ReflectionProbeUsage.Off;

            mesh = new Mesh();
            mesh.name = target.gameObject.name + "_Sway";
            mesh.hideFlags = HideFlags.DontSave;
            mesh.MarkDynamic();
            mesh.vertices = deformed;
            var uv = new Vector2[rest.Length];
            Texture2D tex = sprite.texture;
            float tw = tex != null ? tex.width : 1f, th = tex != null ? tex.height : 1f;
            for (int j = 0; j <= rows; j++)
                for (int i = 0; i <= cols; i++)
                {
                    float px = rectPx.width * i / cols, py = rectPx.height * j / rows;
                    uv[Index(i, j)] = new Vector2((rectPx.x + px) / tw, (rectPx.y + py) / th);
                }
            mesh.uv = uv;
            colorBuf = new Color32[rest.Length];
            mesh.colors32 = colorBuf;
            mesh.triangles = pendingTris != null ? pendingTris : new int[0];
            mesh.RecalculateBounds();
            mf.sharedMesh = mesh;

            mpb = new MaterialPropertyBlock();
            lastColor = new Color(-1f, 0f, 0f, 0f);
            SyncRenderer();
            sr.forceRenderingOff = true;     // 元の絵は描かない(enabled は他のスクリプトのために触らない)
        }

        /// <summary>毎フレーム、元の SpriteRenderer の状態(表示・色・順番・素材)を写す。</summary>
        public void SyncRenderer()
        {
            if (mr == null || sr == null) return;
            mr.enabled = sr.enabled;
            mr.sortingLayerID = sr.sortingLayerID;
            mr.sortingOrder = sr.sortingOrder;
            if (mr.sharedMaterial != sr.sharedMaterial) mr.sharedMaterial = sr.sharedMaterial;
            if (meshObject.layer != sr.gameObject.layer) meshObject.layer = sr.gameObject.layer;
            Color c = sr.color;
            if (c != lastColor)
            {
                Color32 c32 = c;
                for (int i = 0; i < colorBuf.Length; i++) colorBuf[i] = c32;
                mesh.colors32 = colorBuf;
                lastColor = c;
            }
            mr.GetPropertyBlock(mpb);
            if (sprite != null && sprite.texture != null) mpb.SetTexture("_MainTex", sprite.texture);
            if (sprite != null && sprite.associatedAlphaSplitTexture != null) mpb.SetTexture("_AlphaTex", sprite.associatedAlphaSplitTexture);
            mr.SetPropertyBlock(mpb);
            sr.forceRenderingOff = true;
        }

        // 影の各頂点を本体の三角形へ写し、外側では最寄りの縁の動きに合わせる。
        public Vector3 DisplacementAt(Vector3 local)
        {
            float px = (flipX ? -local.x : local.x) * ppu + pivotPx.x;
            float py = (flipY ? -local.y : local.y) * ppu + pivotPx.y;
            float x = Mathf.Clamp01(px / rectPx.width) * cols;
            float y = Mathf.Clamp01(py / rectPx.height) * rows;
            int i = Mathf.Min((int)x, cols - 1);
            int j = Mathf.Min((int)y, rows - 1);
            float u = x - i, v = y - j;
            int a = Index(i, j), b = Index(i + 1, j);
            int c = Index(i, j + 1), d = Index(i + 1, j + 1);
            if (u + v <= 1f)
                return Offset(a) * (1f - u - v) + Offset(b) * u + Offset(c) * v;
            return Offset(d) * (u + v - 1f) + Offset(c) * (1f - u) + Offset(b) * (1f - v);
        }

        Vector3 Offset(int index) => deformed[index] - rest[index];

        public void ApplyDeformed()
        {
            if (mesh == null) return;
            mesh.vertices = deformed;
            mesh.RecalculateBounds();
        }

        public void DestroyRenderer()
        {
            if (sr != null) sr.forceRenderingOff = false;
            if (meshObject != null) { meshObject.SetActive(false); DestroySafe(meshObject); }
            if (mesh != null) DestroySafe(mesh);
            meshObject = null; mesh = null; mr = null; mf = null;
        }

        static void DestroySafe(UnityEngine.Object o)
        {
            if (Application.isPlaying) UnityEngine.Object.Destroy(o);
            else UnityEngine.Object.DestroyImmediate(o);
        }
    }
}
