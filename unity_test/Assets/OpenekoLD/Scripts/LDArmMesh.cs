// 腕を1枚の網目にして、肩・肘・手首の支点を軸に絵を伸び縮みさせる(関節の点そのものは動かない)。
//   上腕・前腕・手を重ねた腕の絵 1 枚(読み取りを許可した画像)から網目を作り、支点の回転に合わせて毎フレーム頂点を動かす。
//   手を別の絵にする時(LDHandSwitch)は、上腕と前腕だけの絵にして「手首で袖口も曲げる」をオフにする。
//   骨の真ん中あたりは骨と一緒に固く動き、支点のまわりだけが伸び縮みする(肘の外側は丸く伸び、内側は縮む)。
//   支点の回転は LDArmIK など何で回してもよい(このコンポーネントは支点の回転を読むだけ)。
//   再生していない時も網目を作るので、シーンを開いた時から腕が見える(支点を手で回すと絵も付いてくる)。
//   この物は腕の親(肩の支点の親)の子に置く。腕の親を左右反転(x の大きさ -1)すれば、反対側の腕にも同じ設定で使える。
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(200)]
[ExecuteAlways]
[RequireComponent(typeof(MeshFilter), typeof(MeshRenderer))]
public sealed class LDArmMesh : MonoBehaviour
{
    [Header("骨(支点)")]
    [LDLabel("肩の支点")] public Transform shoulder;
    [LDLabel("肘の支点")] public Transform elbow;
    [LDLabel("手首の支点")] public Transform wrist;
    [Tooltip("手の絵の真ん中あたり(手首の支点の子)。空なら前腕をまっすぐ伸ばした向きを手の向きにします。")]
    [LDLabel("手の中心")] public Transform handCenter;

    [Header("絵")]
    [Tooltip("上腕・前腕・手を基準姿勢で重ねた腕の絵 1 枚。読み取りを許可しておきます(Read/Write)。")]
    [LDLabel("腕の絵(読み取り可)")] public Texture2D texture;
    [Tooltip("腕の絵の左上の角の位置(この物の座標、ユニット)。")]
    [LDLabel("絵の左上の位置")] public Vector2 topLeft;
    [LDLabel("1ユニットのピクセル数")] public float pixelsPerUnit = 100f;
    [LDLabel("描く順(大きいほど手前)")] public int sortingOrder = 1;

    [Header("網目")]
    [Tooltip("網目の1マスの大きさ(絵の px)。小さいほどなめらかで重くなります。")]
    [LDLabel("網目の細かさ(px)", 2f, 32f)] public int step = 6;
    [Tooltip("これより薄い所(0〜1)は網目に入れません。")]
    [LDLabel("網目に入れる濃さ", 0f, .5f)] public float alphaThreshold = .02f;

    [Header("曲がり方")]
    [Tooltip("骨の向きからこの角度以内は骨と一緒に固く動きます。小さいほど支点のまわりが広く伸び縮みします。「肘と肩で突き合わせて曲げる」がオンの時は、手首だけに使います。")]
    [LDLabel("骨の向きを固く保つ角度(度)", 0f, 45f)] public float coneDegrees = 15f;
    [Tooltip("支点からこの距離(絵の px)までを伸び縮みさせます。遠い所は骨と一緒に動きます。「肘と肩で突き合わせて曲げる」がオンの時は、手首だけに使います。")]
    [LDLabel("支点から曲げる広さ(px)", 10f, 400f)] public float reachPx = 100f;
    [Tooltip("曲げる所から固い所へ移る幅(絵の px)。「肘と肩で突き合わせて曲げる」がオンの時は、手首だけに使います。")]
    [LDLabel("固い所へ移る幅(px)", 1f, 200f)] public float fadePx = 60f;
    [Tooltip("肩の支点から見て、体(胴)につながる向き。この物の座標で、右が 0 度・上が 90 度。画面左の腕なら右上(体の側)。")]
    [LDLabel("肩で体へつながる向き(度)", -180f, 180f)] public float shoulderBodyDegrees = 50f;
    [Tooltip("手を腕の絵に含めている時はオン(手首の支点で袖口と手を曲げる)。手を別の絵(LDHandSwitch)にした時はオフ(袖口は前腕と一緒に動き、手だけが手首で回る)。")]
    [LDLabel("手首で袖口も曲げる")] public bool wristBendsSleeve = true;

    [Header("突き合わせて曲げる(肘・肩)")]
    [Tooltip("オンなら、肘と肩で「固い2つの部分を突き合わせて」曲げます。上腕・前腕の線はまっすぐのまま、肘では外側に角が出て、深く曲げると前腕を上にしてV字にたたみます。肩の付け根は体にくっついたまま網目が伸びます。オフで前の曲げ方(下の「肘の補正」を使う)に戻ります。")]
    [LDLabel("肘と肩で突き合わせて曲げる")] public bool hinge = true;
    [Tooltip("曲げた時の肘の外側の角の丸み。0 で角が立ち、大きいほど丸くなります(長さは肘の太さに合わせて決まる)。")]
    [LDLabel("肘の角の丸み", 0f, 2f)] public float corner = .5f;
    [Tooltip("曲げた時、内側(向き合う側)をどこまで押しつぶして突き合わせるか。0 で内側は固いまま重なり、前腕が上に来ます。1 で縁の太さの分まで押しつぶします。")]
    [LDLabel("内側の押しつぶし", 0f, 2f)] public float squeeze = 1f;
    [Tooltip("肘のまわりで網目が伸び縮みする長さ(肘の太さの半分の何倍か)。これより肘から遠い所は元の絵のまま動きます。")]
    [LDLabel("肘で伸び縮みする長さ", 1f, 8f)] public float bendLength = 3f;
    [Tooltip("肩の付け根で網目が伸び縮みする長さ(肘の太さの半分の何倍か)。付け根は体にくっついたまま、この長さで腕へつながります。0 で付け根も腕と一緒に回ります(前の動き)。")]
    [LDLabel("肩で伸び縮みする長さ", 0f, 6f)] public float shoulderPin = 2f;

    [Header("脇の切り口(肩の付け根)")]
    [Tooltip("腕の絵の体の側の縁で、線(輪郭)の無い所 = 体とつながる切り口を自動で見つけます。腕を上げて切り口が体から離れる時は、切り口を体に留めたまま網目を伸ばします(切り口から肘の太さの半分のこの倍数まで)。体の上へ重なる向きでは留めません。0 で留めません。「肘と肩で突き合わせて曲げる」がオンの時に効きます。")]
    [LDLabel("脇の切り口を体に留める長さ", 0f, 6f)] public float seamPin = 3f;
    [Tooltip("見つけた切り口に線を引きます。線の太さと色は、同じ腕の絵の線のある縁から測ります(この値はその太さに掛ける倍率)。0 で引きません。元の画像は変えません。")]
    [LDLabel("脇の切り口に線を引く", 0f, 2f)] public float seamLine = 1f;

    [Header("手首(手を別の絵にした時)")]
    [Tooltip("手を別の絵にした時(「手首で袖口も曲げる」がオフ)、手首を返すと前腕の先も手と一緒に回し、手首で突き合わせて曲げます(手首から肘の側へ、肘の太さの半分のこの倍数の長さで伸び縮み)。0 で前のまま(前腕は回らず、手だけが回る)。「肘と肩で突き合わせて曲げる」がオンの時に効きます。")]
    [LDLabel("手首で前腕の先も曲げる長さ", 0f, 3f)] public float wristBend = 1f;
    [Tooltip("手を別の絵にした時、手首のつなぎ目を整えます。前腕の切り口の薄く消えていく所を不透明にし、再生中は手の絵の付け根のうち前腕に隠れている所と前腕の横へはみ出す所を消します(基準姿勢の見た目はほぼ変わりません)。手首を返した時に、つなぎ目が透けたり付け根がはみ出したりしなくなります。元の画像は変えません。")]
    [LDLabel("手首のつなぎ目を整える")] public bool wristTidy = true;

    [Header("肘の補正(肘の形と影)")]
    [Tooltip("0 で補正なし(元の輪郭に戻ります)。1 で肘の外側を丸く出し、内側を逃がし、内側に影を付けます。「肘と肩で突き合わせて曲げる」がオンの時、この欄の値は内側の影(色)にだけ効き、形は変えません。")]
    [LDLabel("肘の補正の強さ", 0f, 1f)] public float contour;
    [Tooltip("肘の外側の出っ張り・内側の逃がし・ふくらみの量。0 で形は変えず影だけにします。")]
    [LDLabel("外側の形", 0f, 1f)] public float outline = 1f;
    [Tooltip("力を入れた時のふくらみ(手で描く調整。筋肉の計算ではありません)。")]
    [LDLabel("張り", 0f, 1f)] public float tension = .35f;
    [Tooltip("前腕の輪郭をどちらへ寄せるか(手で描く調整。立体の回転ではありません)。")]
    [LDLabel("ひねり", -1f, 1f)] public float twist;
    [Tooltip("曲げた時の内側の影の濃さ。影の色は腕の絵の色から作ります。")]
    [LDLabel("内側の影", 0f, 1f)] public float shade = .8f;
    [Tooltip("ボタン・ベルト・袖口の縫い目のような細かい描き込みに、補正をどれだけ効かせるか。0 で描き込みは形も影も変えず、1 で他と同じに動かします。")]
    [LDLabel("飾り・布への効き", 0f, 1f)] public float ornament = .5f;
    [Tooltip("曲げた時、上腕の内側を肘に近いほど強く肘の方へ寄せて縮めます(肩に向かうほど弱く、肩の近くは動かしません)。袖は特に肘へ引っ張られて見えます。0 で今まで通り。袖か生腕かは自動で決めないので、ここで強さを変えてください。")]
    [LDLabel("肘側への引き込み", 0f, 1f)] public float pull = .5f;
    [Tooltip("曲げた時に肘のまわりの上腕・前腕が細くならないよう、元の太さへ戻します。内側(向き合う側)の縁は動かさず、外側へ広げます。角度と長さは変えません。0 で今まで通り。")]
    [LDLabel("太さを保つ", 0f, 1f)] public float thick = 1f;
    [Tooltip("オンなら、絵の中の線や色の切り替わりの多さから細かい描き込みを自動で見つけます(肌の色では決めません)。")]
    [LDLabel("描き込みを自動で見つける")] public bool autoDetail = true;
    [Tooltip("任意。腕の絵と同じ大きさで、白い所を布や飾りとして扱います(読み取り可にしておく)。自動で見つけた所と合わせて使います。")]
    [LDLabel("布・飾りの範囲(任意)")] public Texture2D fabricMask;
    LDElbowProfile profile;
    Vector4 lastSettings; Vector4 lastSettings2;
    float[] detailW;
    int[] drawTris, oldTris, hingeTris, pieces;
    float halfW, bodyX, bodyY;
    bool lastHinge; Vector4 lastSettings3; Vector2 lastSettings4; float upperScale = 1f;
    // 脇の切り口: 頂点ごとの留める強さと切り口の外向き、線を引いた絵
    float[] seamW, seamNx, seamNy; byte[] srcRgba; float[] srcGx, srcGy; int texW, texH; float lastSeamPin = float.NaN, lastSeamLine = float.NaN;
    Texture2D seamTex; MaterialPropertyBlock block;
    bool lastWristTidy; float hrx, hry;
    // 整えた手の絵(再生中だけ。止めると元の絵に戻す)
    struct Trimmed { public SpriteRenderer r; public Sprite orig, made; public Texture2D tex; }
    System.Collections.Generic.List<Trimmed> trimmed = new System.Collections.Generic.List<Trimmed>();
    bool handsTrimmed;
    // 確かめ用: 直前の姿勢で実際に使った肘の補正の割合(1 = そのまま。裏返りを避けるために弱めた時は 1 より小さい)
    public float CorrectionUsed { get; private set; } = 1f;

    // 重なった所の線と影(LDArmOverlap が使う。LDArmOverlap が無い・止めている時は何も変えない)
    LDArmOverlapMath.Arm ovlArm; bool ovlOn, ovlTried, ovlWhite, lastOvlWhite, ovlUvWhite; int whiteX = -1, whiteY = -1;   // whiteX: -1 まだ探していない、-2 置ける所が無い
    Vector2[] baseUv; float[] baseR, baseG, baseB; float halfPxMeasured;
    Vector3[] ovlVerts; Vector2[] ovlUv; Color32[] ovlCols;
    internal LDArmOverlap overlapOwner;
    // 網目の形か色が変わるたびに増える(LDArmOverlap が描き直す時を決める)
    internal int PoseVersion { get; private set; }

    Mesh mesh;
    float[] x0, y0, ws, we, ww, px, py;   // 頂点(y 下向きの座標)と重み
    Vector3[] verts;
    Quaternion restS, restE, restW;
    float restElbowLen;   // 肘の支点の元の位置の、肩の支点からの距離(LDArmIK が奥行きで縮めた割合を測る)
    float sx, sy, ex, ey, wx, wy;
    float lastU = float.NaN, lastF, lastH;
    bool built;

    public bool Built => built;
    public int VertexCount => x0 == null ? 0 : x0.Length;

    void OnEnable() { if (!built) Build(); LDArmOverlap.Ensure(this); }

    [ContextMenu("網目を作り直す")]
    public void Build()
    {
        built = false;
        if (shoulder == null || elbow == null || wrist == null || texture == null)
        {
            if (Application.isPlaying) Debug.LogWarning("LD 腕の網目: 肩・肘・手首の支点と腕の絵を入れてください。", this);
            return;
        }
        Color32[] pix;
        try { pix = texture.GetPixels32(); } catch (UnityException) { pix = null; }
        if (pix == null || pix.Length != texture.width * texture.height) { Debug.LogWarning("LD 腕の網目: 腕の絵を読めません。画像の設定で読み取り(Read/Write)を許可してください。", this); return; }
        int w = texture.width, h = texture.height;
        var alpha = new byte[w * h];   // Unity の画素は下の行から。上の行からに並べ直す
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) alpha[y * w + x] = pix[(h - 1 - y) * w + x].a;
        LDArmMeshMath.BuildGrid(alpha, w, h, step, alphaThreshold, out var gx, out var gy, out var tris);

        float ppu = pixelsPerUnit > 0f ? pixelsPerUnit : 100f;
        int n = gx.Length;
        x0 = new float[n]; y0 = new float[n]; px = new float[n]; py = new float[n]; verts = new Vector3[n];
        var uv = new Vector2[n];
        for (int i = 0; i < n; i++)
        {
            x0[i] = topLeft.x + gx[i] / ppu; y0[i] = -(topLeft.y - gy[i] / ppu);     // y 下向きにそろえる
            uv[i] = new Vector2(gx[i] / w, 1f - gy[i] / h);
        }
        baseUv = uv;
        restS = shoulder.localRotation; restE = elbow.localRotation; restW = wrist.localRotation; restElbowLen = elbow.localPosition.magnitude;
        Local(shoulder.position, out sx, out sy); Local(elbow.position, out ex, out ey); Local(wrist.position, out wx, out wy);
        float hx = wx + (wx - ex), hy = wy + (wy - ey);
        if (handCenter != null) Local(handCenter.position, out hx, out hy);
        hrx = hx; hry = hy;

        float cone = coneDegrees * Mathf.Deg2Rad, reach = reachPx / ppu, fade = fadePx / ppu, a = -shoulderBodyDegrees * Mathf.Deg2Rad;
        ws = LDArmMeshMath.Weights(x0, y0, sx, sy, Mathf.Cos(a), Mathf.Sin(a), ex - sx, ey - sy, cone, reach, fade);
        we = LDArmMeshMath.Weights(x0, y0, ex, ey, sx - ex, sy - ey, wx - ex, wy - ey, cone, reach, fade);
        ww = wristBendsSleeve ? LDArmMeshMath.Weights(x0, y0, wx, wy, ex - wx, ey - wy, hx - wx, hy - wy, cone, reach, fade) : new float[n];
        bodyX = Mathf.Cos(a); bodyY = Mathf.Sin(a);
        hingeTris = LDArmHinge.SortForDraw(tris, x0, y0, sx, sy, ex, ey, wx, wy, bodyX, bodyY);
        pieces = LDArmHinge.Pieces(x0, y0, sx, sy, ex, ey, wx, wy, bodyX, bodyY);
        tris = LDArmMeshMath.SortForDraw(tris, we, ww); oldTris = tris; drawTris = tris;

        // 肘の補正: 肘の高さの行で絵の幅を測り、肘の太さにする
        int row = Mathf.Clamp(Mathf.RoundToInt((ey + topLeft.y) * ppu), 0, h - 1);
        int col = Mathf.Clamp(Mathf.RoundToInt((ex - topLeft.x) * ppu), 0, w - 1);
        int left = col, right = col;
        while (left > 0 && alpha[row * w + left - 1] >= 128) left--;
        while (right < w - 1 && alpha[row * w + right + 1] >= 128) right++;
        float halfPx = (right - left + 1) * .5f; halfW = halfPx / ppu;
        var rgba = new byte[w * h * 4];
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var c = pix[(h - 1 - y) * w + x]; int k = 4 * (y * w + x); rgba[k] = c.r; rgba[k + 1] = c.g; rgba[k + 2] = c.b; rgba[k + 3] = c.a; }
        LDArmDetail.Measure(rgba, w, h, halfPx, gx, gy, out var det, out var cr, out var cg, out var cb);
        if (!autoDetail) det = new float[n];
        AddMask(det, gx, gy, w, h);
        detailW = det;
        profile = new LDElbowProfile(x0, y0, we, new Vector2(sx, sy), new Vector2(ex, ey), new Vector2(wx, wy), halfPx / ppu, det, cr, cg, cb, ws);
        srcRgba = rgba; srcGx = gx; srcGy = gy; texW = w; texH = h; lastSeamPin = float.NaN; lastSeamLine = float.NaN; lastWristTidy = !wristTidy;
        baseR = cr; baseG = cg; baseB = cb; halfPxMeasured = halfPx;
        ovlArm = null; ovlTried = false; ovlOn = false; ovlWhite = false; lastOvlWhite = false; whiteX = -1; whiteY = -1;

        if (mesh == null) { mesh = new Mesh(); mesh.name = "LD 腕の網目"; mesh.hideFlags = HideFlags.DontSave; mesh.MarkDynamic(); }
        mesh.Clear();
        for (int i = 0; i < n; i++) verts[i] = new Vector3(x0[i], -y0[i], 0f);
        drawTris = hinge ? hingeTris : oldTris; lastHinge = hinge;
        mesh.vertices = verts; mesh.uv = uv; mesh.triangles = drawTris; mesh.RecalculateBounds();
        GetComponent<MeshFilter>().sharedMesh = mesh;
        var r = GetComponent<MeshRenderer>();
        if (r.sharedMaterial == null)
        {
            var sh = Shader.Find("Sprites/Default");
            if (sh != null) r.sharedMaterial = new Material(sh) { mainTexture = texture };
        }
        r.sortingOrder = sortingOrder;
        lastU = float.NaN; built = true; safeSum = float.NaN;
        UpdateSeam();
        RestoreHands();
        if (Application.isPlaying && wristTidy && !wristBendsSleeve) TrimHands();
        LateUpdate();
    }

    // 布・飾りの範囲の画像(白=布・飾り)を、自動で見つけた描き込みに合わせる(大きい方を使う)
    void AddMask(float[] det, float[] gx, float[] gy, int w, int h)
    {
        if (fabricMask == null) return;
        Color32[] m;
        try { m = fabricMask.GetPixels32(); } catch (UnityException) { Debug.LogWarning("LD 腕の網目: 布・飾りの範囲の画像を読めません。読み取り(Read/Write)を許可してください。", this); return; }
        int mw = fabricMask.width, mh = fabricMask.height;
        for (int i = 0; i < det.Length; i++)
        {
            int x = Mathf.Clamp(Mathf.RoundToInt(gx[i] * mw / (float)w), 0, mw - 1), y = Mathf.Clamp(Mathf.RoundToInt(gy[i] * mh / (float)h), 0, mh - 1);
            var c = m[(mh - 1 - y) * mw + x];
            float v = (c.r + c.g + c.b) / (3f * 255f) * (c.a / 255f);
            if (v > det[i]) det[i] = v;
        }
    }

    // 脇の切り口: 留める強さと線を、値が変わった時だけ作り直す
    void UpdateSeam()
    {
        if (srcRgba == null) return;
        float ppu = pixelsPerUnit > 0f ? pixelsPerUnit : 100f;
        // 絵の上の位置(px、y 下向き)
        float spx = (sx - topLeft.x) * ppu, spy = (sy + topLeft.y) * ppu, epx = (ex - topLeft.x) * ppu, epy = (ey + topLeft.y) * ppu;
        if (seamPin != lastSeamPin)
        {
            seamW = seamPin > 0f ? LDArmHinge.SeamWeights(srcRgba, texW, texH, srcGx, srcGy, spx, spy, epx, epy, seamPin * halfW * ppu, out seamNx, out seamNy) : null;
            lastSeamPin = seamPin; lastU = float.NaN; safeSum = float.NaN;
        }
        bool tidy = wristTidy && !wristBendsSleeve;
        if (seamLine != lastSeamLine || tidy != lastWristTidy || ovlWhite != lastOvlWhite)
        {
            lastSeamLine = seamLine; lastWristTidy = tidy; lastOvlWhite = ovlWhite;
            var r = GetComponent<MeshRenderer>();
            if (block == null) block = new MaterialPropertyBlock();
            r.GetPropertyBlock(block);
            if (seamLine > 0f || tidy || ovlWhite)
            {
                var o = srcRgba;
                // 手首: 前腕の切り口の薄い所を不透明に(手首を返した時に透けないように)
                if (tidy) o = LDArmHinge.FillWristEnd(o, texW, texH, (wx - topLeft.x) * ppu, (wy + topLeft.y) * ppu, epx, epy, WristFillReach * halfW * ppu);
                if (seamLine > 0f) o = LDArmHinge.DrawSeamLine(o, texW, texH, spx, spy, epx, epy, seamLine);
                // 重なった所の線: 絵の透明な所に白い小さな四角を置き、線の帯はそこを塗る(色は頂点の色)
                if (ovlWhite && whiteX >= 0)
                {
                    if (o == srcRgba) o = (byte[])srcRgba.Clone();
                    for (int y = whiteY; y < whiteY + WhiteSize; y++) for (int x = whiteX; x < whiteX + WhiteSize; x++) { int k = 4 * (y * texW + x); o[k] = o[k + 1] = o[k + 2] = o[k + 3] = 255; }
                }
                if (seamTex == null || seamTex.width != texW || seamTex.height != texH)
                {
                    if (seamTex != null) { if (Application.isPlaying) Destroy(seamTex); else DestroyImmediate(seamTex); }
                    seamTex = new Texture2D(texW, texH, TextureFormat.RGBA32, false) { hideFlags = HideFlags.DontSave, name = "LD 腕の絵(切り口の線)" };
                }
                seamTex.filterMode = texture.filterMode; seamTex.wrapMode = TextureWrapMode.Clamp;
                var c = new Color32[texW * texH];   // Unity の画素は下の行から
                for (int y = 0; y < texH; y++) for (int x = 0; x < texW; x++) { int k = 4 * (y * texW + x); c[(texH - 1 - y) * texW + x] = new Color32(o[k], o[k + 1], o[k + 2], o[k + 3]); }
                seamTex.SetPixels32(c); seamTex.Apply(false);
                block.SetTexture("_MainTex", seamTex);
            }
            else block.SetTexture("_MainTex", texture);
            r.SetPropertyBlock(block);
        }
    }

    // 世界の点 → この物の座標(y を下向きにそろえる)
    void Local(Vector3 world, out float x, out float y) { var p = transform.InverseTransformPoint(world); x = p.x; y = -p.y; }

    // 基準姿勢からの z の回転(ラジアン、Unity の向き: 反時計回りが正)
    static float DeltaZ(Quaternion rest, Quaternion now)
    {
        var q = Quaternion.Inverse(rest) * now;
        float a = 2f * Mathf.Atan2(q.z, q.w);
        if (a > Mathf.PI) a -= 2f * Mathf.PI; else if (a < -Mathf.PI) a += 2f * Mathf.PI;
        return a;
    }

    void LateUpdate()
    {
        if (!built) return;
        // y を下向きにそろえた座標では回る向きが逆になる
        float u = -DeltaZ(restS, shoulder.localRotation), f = -DeltaZ(restE, elbow.localRotation), h = -DeltaZ(restW, wrist.localRotation);
        var settings = new Vector4(contour, tension, twist, shade); var settings2 = new Vector4(outline, ornament, pull, thick);
        var settings3 = new Vector4(corner, squeeze, bendLength, shoulderPin);
        // 上腕の見かけの長さの割合(LDArmIK が肘の支点を肩へ寄せた割合。奥行き)
        float k = restElbowLen > 1e-6f ? Mathf.Clamp(elbow.localPosition.magnitude / restElbowLen, .05f, 1f) : 1f;
        var settings4 = new Vector2(wristBend, k);
        if (ovlOn && (overlapOwner == null || !overlapOwner.isActiveAndEnabled || !hinge)) ClearOverlap();
        if (hinge != lastHinge) { drawTris = hinge ? hingeTris : oldTris; mesh.triangles = drawTris; lastHinge = hinge; lastU = float.NaN; }
        if (seamPin != lastSeamPin || seamLine != lastSeamLine || (wristTidy && !wristBendsSleeve) != lastWristTidy || ovlWhite != lastOvlWhite) UpdateSeam();
        if (Application.isPlaying && (wristTidy && !wristBendsSleeve) != handsTrimmed) { RestoreHands(); if (wristTidy && !wristBendsSleeve) TrimHands(); }
        if (u == lastU && f == lastF && h == lastH && settings.Equals(lastSettings) && settings2.Equals(lastSettings2) && settings3.Equals(lastSettings3) && settings4.Equals(lastSettings4)) return;
        lastSettings = settings; lastSettings2 = settings2; lastSettings3 = settings3; lastSettings4 = settings4; upperScale = k;
        lastU = u; lastF = f; lastH = h;
        EvaluatePose(u, f, h);
        PoseVersion++;
        for (int i = 0; i < px.Length; i++) verts[i] = new Vector3(px[i], -py[i], 0f);
        if (ovlOn) return;   // 網目へは LDArmOverlap が線と影を足して入れる
        mesh.colors32 = profile.Colors;
        mesh.vertices = verts; mesh.RecalculateBounds();
    }

    // ---------- 重なった所の線と影(LDArmOverlap から呼ぶ) ----------
    internal LDArmOverlapMath.Arm OverlapArm
    {
        get
        {
            if (!built || !hinge || srcRgba == null || pieces == null || hingeTris == null) return null;
            if (ovlArm == null && !ovlTried)
            {
                ovlTried = true;
                float ppu = PixelsPerUnit;
                ovlArm = LDArmOverlapMath.Build(srcRgba, texW, texH, srcGx, srcGy, hingeTris, pieces,
                    (ex - topLeft.x) * ppu, (ey + topLeft.y) * ppu, (wx - topLeft.x) * ppu, (wy + topLeft.y) * ppu, halfPxMeasured, baseR, baseG, baseB);
                ovlArm.StepPx = Mathf.Max(1, step);
            }
            return ovlArm;
        }
    }
    internal float PixelsPerUnit => pixelsPerUnit > 0f ? pixelsPerUnit : 100f;
    // 今の姿勢の頂点(この物の座標、y 下向き)
    internal float[] PosedX => px;
    internal float[] PosedY => py;

    // 影の強さ(頂点ごと 0〜1)で色を暗くし、線の帯(この物の座標、y 上向き)を「前腕より先に描く所 → 帯 → 前腕」の間に入れる
    internal void ApplyOverlap(float[] shade, LDArmOverlapMath.Ribbon rb, Vector2[] ribbonLocal)
    {
        var A = OverlapArm; if (A == null || mesh == null) return;
        int n = px.Length, cap = 3 * A.m + 4 * A.cutPoints;
        bool wantLine = rb != null && (rb.tris.Count > 0 || rb.topTris.Count > 0);
        if (wantLine && !ovlWhite)
        {
            if (whiteX == -1 && !FindWhite()) whiteX = -2;
            if (whiteX >= 0) { ovlWhite = true; UpdateSeam(); }
        }
        if (!ovlOn)
        {
            ovlVerts = new Vector3[n + cap]; ovlUv = new Vector2[n + cap]; ovlCols = new Color32[n + cap];
            System.Array.Copy(baseUv, ovlUv, n);
            mesh.Clear(); mesh.vertices = ovlVerts; mesh.uv = ovlUv; ovlOn = true; ovlUvWhite = false;
        }
        if (ovlWhite && !ovlUvWhite)
        {
            var wuv = new Vector2((whiteX + WhiteSize * .5f) / texW, 1f - (whiteY + WhiteSize * .5f) / texH);
            for (int i = n; i < n + cap; i++) ovlUv[i] = wuv;
            mesh.uv = ovlUv; ovlUvWhite = true;
        }
        var col = profile.Colors;
        for (int i = 0; i < n; i++)
        {
            ovlVerts[i] = new Vector3(px[i], -py[i], 0f);
            var c = col[i]; float s = shade != null ? shade[i] : 0f;
            if (s > 0f)
            {
                c.r = (byte)Mathf.RoundToInt(c.r * LDArmOverlapMath.DarkMul(s, A.darkR[i]));
                c.g = (byte)Mathf.RoundToInt(c.g * LDArmOverlapMath.DarkMul(s, A.darkG[i]));
                c.b = (byte)Mathf.RoundToInt(c.b * LDArmOverlapMath.DarkMul(s, A.darkB[i]));
            }
            ovlCols[i] = c;
        }
        int rc = wantLine && ovlWhite ? Mathf.Min(cap, rb.x.Count) : 0;
        for (int j = 0; j < cap; j++)
        {
            if (j < rc) { ovlVerts[n + j] = new Vector3(ribbonLocal[j].x, ribbonLocal[j].y, 0f); ovlCols[n + j] = new Color32(rb.r, rb.g, rb.b, rb.a[j]); }
            else { ovlVerts[n + j] = n > 0 ? ovlVerts[0] : Vector3.zero; ovlCols[n + j] = new Color32(0, 0, 0, 0); }
        }
        int nr = rc > 0 ? rb.tris.Count : 0, nt = rc > 0 ? rb.topTris.Count : 0;
        for (int t = 0; t < nr; t++) if (rb.tris[t] >= rc) { nr = 0; break; }
        for (int t = 0; t < nt; t++) if (rb.topTris[t] >= rc) { nt = 0; break; }
        // 描く順: 前腕より先に描く所 → 前腕の縁の線 → 前腕 → 前腕の切り口の線
        var tri = new int[A.lowerTris.Length + nr + A.foreTris.Length + nt];
        System.Array.Copy(A.lowerTris, tri, A.lowerTris.Length);
        for (int t = 0; t < nr; t++) tri[A.lowerTris.Length + t] = n + rb.tris[t];
        System.Array.Copy(A.foreTris, 0, tri, A.lowerTris.Length + nr, A.foreTris.Length);
        for (int t = 0; t < nt; t++) tri[A.lowerTris.Length + nr + A.foreTris.Length + t] = n + rb.topTris[t];
        mesh.vertices = ovlVerts; mesh.colors32 = ovlCols; mesh.triangles = tri; mesh.RecalculateBounds();
    }

    // 線と影を外し、元の網目に戻す(線と影の無い時と同じ)
    internal void ClearOverlap()
    {
        bool was = ovlOn; ovlOn = false;
        if (ovlWhite) { ovlWhite = false; UpdateSeam(); }
        if (!was || mesh == null || !built) return;
        mesh.Clear(); mesh.vertices = verts; mesh.uv = baseUv; mesh.triangles = drawTris; mesh.colors32 = profile.Colors; mesh.RecalculateBounds();
        lastU = float.NaN;
    }

    // 線の帯が塗る白い四角を置ける所(網目が絵を拾う所から十分離れた透明な所)を探す
    bool FindWhite()
    {
        if (srcRgba == null) return false;
        int w = texW, h = texH, R = 2 * Mathf.Max(1, step) + 4, S = WhiteSize;
        var sum = new int[(w + 1) * (h + 1)];   // 不透明な画素の数の累積
        for (int y = 0; y < h; y++) { int row = 0; for (int x = 0; x < w; x++) { row += srcRgba[4 * (y * w + x) + 3] > 0 ? 1 : 0; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; } }
        for (int y = R; y + S + R <= h; y += 2) for (int x = R; x + S + R <= w; x += 2)
        {
            int x0 = x - R, y0 = y - R, x1 = x + S + R, y1 = y + S + R;
            if (sum[y1 * (w + 1) + x1] - sum[y0 * (w + 1) + x1] - sum[y1 * (w + 1) + x0] + sum[y0 * (w + 1) + x0] == 0) { whiteX = x; whiteY = y; return true; }
        }
        Debug.LogWarning("LD 腕の網目: 腕の絵に透明な余白が無いので、重なった所の線を引けません(影は付きます)。", this);
        return false;
    }
    const int WhiteSize = 4;

    void EvaluatePose(float u, float f, float h)
    {
        if (hinge)
        {
            // 色(内側の影)だけ肘の補正から取り、形は突き合わせで決める
            profile.Evaluate(x0, y0, we, f, contour, outline, tension, twist, shade, ornament, pull, thick);
            LDArmHinge.Pose(x0, y0, wristBendsSleeve ? ww : null, sx, sy, ex, ey, wx, wy, bodyX, bodyY, halfW, u, f, h,
                corner, squeeze, bendLength, shoulderPin, px, py, seamW, seamNx, seamNy, hingeTris, pieces,
                wristBendsSleeve ? 0f : wristBend, hrx, hry, upperScale);
            CorrectionUsed = 1f;
            return;
        }
        // 補正で三角形が裏返る姿勢では、補正を自動で弱める(使った割合は CorrectionUsed)
        CorrectionUsed = profile.Pose(x0, y0, we, ws, ww, drawTris, new Vector2(sx, sy), new Vector2(ex, ey), new Vector2(wx, wy), u, f, h,
            contour, outline, tension, twist, shade, ornament, pull, thick, px, py);
    }

    // 奥行き: 肩 us・肘 fs(ラジアン、この腕で読む回りと同じ)のどの組み合わせでも網目が裏返らない、一番短い上腕の割合(kMin まで)。
    //   LDArmIK が腕を体の前へ出す時に使う。突き合わせて曲げない時は奥行きを使わないので 1
    public float SafeUpperScale(float[] us, float[] fs, float kMin)
    {
        if (!built || !hinge || us == null || fs == null) return 1f;
        float sum = kMin * 7f; foreach (var v in us) sum += v * 3f; foreach (var v in fs) sum += v;
        var key = new Vector4(corner, squeeze, bendLength, shoulderPin);
        if (safeKey.Equals(key) && safeSum == sum && wristBendsSleeve == safeSleeve) return safeScale;
        safeKey = key; safeSum = sum; safeSleeve = wristBendsSleeve;
        safeScale = LDArmHinge.SafeUpperScale(x0, y0, wristBendsSleeve ? ww : null, sx, sy, ex, ey, wx, wy, bodyX, bodyY, halfW, us, fs,
            corner, squeeze, bendLength, shoulderPin, seamW, seamNx, seamNy, hingeTris, pieces, kMin);
        lastU = float.NaN;
        return safeScale;
    }
    Vector4 safeKey = new Vector4(float.NaN, 0f, 0f, 0f); float safeSum = float.NaN, safeScale = 1f; bool safeSleeve;

    // 確かめ用: 肩 u・肘 f(ラジアン、y 下向きの回り)の姿勢で、裏返った三角形の数と、元に比べた面積の比の最小を返す
    //   突き合わせて曲げる時は、部分の境目をまたぐ三角形(重なる所で上の部分に隠れる)は数えない
    public int CheckTriangles(int[] triangles, float u, float f, out float min)
    {
        EvaluatePose(u, f, 0f);
        int bad = 0; min = float.PositiveInfinity;
        for (int i = 0; i < triangles.Length; i += 3)
        {
            int a = triangles[i], b = triangles[i + 1], c = triangles[i + 2];
            if (hinge && LDArmHinge.Straddles(pieces, a, b, c)) continue;
            float area = (px[b] - px[a]) * (py[c] - py[a]) - (px[c] - px[a]) * (py[b] - py[a]);
            float orig = (x0[b] - x0[a]) * (y0[c] - y0[a]) - (x0[c] - x0[a]) * (y0[b] - y0[a]);
            float ratio = area / orig;
            if (!(ratio > 0)) bad++;
            if (ratio < min) min = ratio;
        }
        return bad;
    }

    // 確かめ用: 基準姿勢での肘の曲がり(度、y 下向きの座標。LDElbowProfile の角度 = これ - 肘の回転)
    public float RestBendDegrees => -Vector2.SignedAngle(new Vector2(ex - sx, ey - sy), new Vector2(wx - ex, wy - ey));

    // 手首の支点の下にある手の絵(SpriteRenderer)を、前腕に隠れている付け根を消した絵に替える(再生中だけ)
    void TrimHands()
    {
        handsTrimmed = true;
        if (wrist == null || srcRgba == null) return;
        float ppu = pixelsPerUnit > 0f ? pixelsPerUnit : 100f;
        float wpx = (wx - topLeft.x) * ppu, wpy = (wy + topLeft.y) * ppu, epx = (ex - topLeft.x) * ppu, epy = (ey + topLeft.y) * ppu;
        foreach (var r in wrist.GetComponentsInChildren<SpriteRenderer>(true))
        {
            var sp = r.sprite; if (sp == null) continue;
            var pix = ReadSprite(sp, out int hw, out int hh); if (pix == null) continue;
            // 手の絵の画素(上の行から)→ 腕の絵の上の位置(px、上の行から)
            Vector2 o0 = HandToArm(r, sp, hh, 0f, 0f, ppu), ox = HandToArm(r, sp, hh, 1f, 0f, ppu) - o0, oy = HandToArm(r, sp, hh, 0f, 1f, ppu) - o0;
            var outPix = LDArmHinge.TrimHand(pix, hw, hh, ox.x, oy.x, ox.y, oy.y, o0.x, o0.y, srcRgba, texW, texH, wpx, wpy, epx, epy, HandTrimReach * halfW * ppu);
            var tex = new Texture2D(hw, hh, TextureFormat.RGBA32, false) { hideFlags = HideFlags.DontSave, name = sp.name + "(手首を整えた)" };
            tex.filterMode = sp.texture.filterMode; tex.wrapMode = TextureWrapMode.Clamp;
            var c = new Color32[hw * hh];
            for (int y = 0; y < hh; y++) for (int x = 0; x < hw; x++) { int k = 4 * (y * hw + x); c[(hh - 1 - y) * hw + x] = new Color32(outPix[k], outPix[k + 1], outPix[k + 2], outPix[k + 3]); }
            tex.SetPixels32(c); tex.Apply(false);
            var made = Sprite.Create(tex, new Rect(0f, 0f, hw, hh), new Vector2(sp.pivot.x / hw, sp.pivot.y / hh), sp.pixelsPerUnit, 0, SpriteMeshType.FullRect);
            made.name = tex.name; made.hideFlags = HideFlags.DontSave;
            trimmed.Add(new Trimmed { r = r, orig = sp, made = made, tex = tex });
            r.sprite = made;
        }
    }

    Vector2 HandToArm(SpriteRenderer r, Sprite sp, int hh, float X, float Y, float ppu)
    {
        float lx = (X - sp.pivot.x) / sp.pixelsPerUnit, ly = (hh - Y - sp.pivot.y) / sp.pixelsPerUnit;
        if (r.flipX) lx = -lx;
        if (r.flipY) ly = -ly;
        var p = transform.InverseTransformPoint(r.transform.TransformPoint(new Vector3(lx, ly, 0f)));
        return new Vector2((p.x - topLeft.x) * ppu, (topLeft.y - p.y) * ppu);
    }

    // 整えた手の絵を元の絵に戻す
    void RestoreHands()
    {
        foreach (var t in trimmed)
        {
            if (t.r != null && t.r.sprite == t.made) t.r.sprite = t.orig;
            if (t.made != null) { if (Application.isPlaying) Destroy(t.made); else DestroyImmediate(t.made); }
            if (t.tex != null) { if (Application.isPlaying) Destroy(t.tex); else DestroyImmediate(t.tex); }
        }
        trimmed.Clear(); handsTrimmed = false;
    }

    // 手の絵の画素を読む(上の行から RGBA)。読み取りを許可していない絵は、一度描き写して読む
    internal static byte[] ReadSprite(Sprite sp, out int w, out int h)
    {
        var tr = sp.textureRect; w = Mathf.RoundToInt(tr.width); h = Mathf.RoundToInt(tr.height);
        int x0 = Mathf.RoundToInt(tr.x), y0 = Mathf.RoundToInt(tr.y);
        var src = sp.texture; if (src == null || w <= 0 || h <= 0) return null;
        Color32[] c = null;
        if (src.isReadable) { try { var all = src.GetPixels32(); c = new Color32[w * h]; for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) c[y * w + x] = all[(y0 + y) * src.width + x0 + x]; } catch (UnityException) { c = null; } }
        if (c == null)
        {
            var rt = RenderTexture.GetTemporary(src.width, src.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Default);
            var prev = RenderTexture.active;
            Texture2D t = null;
            try
            {
                Graphics.Blit(src, rt);
                RenderTexture.active = rt;
                t = new Texture2D(w, h, TextureFormat.RGBA32, false);
                t.ReadPixels(new Rect(x0, y0, w, h), 0, 0); t.Apply(false);
                c = t.GetPixels32();
            }
            finally
            {
                RenderTexture.active = prev;
                RenderTexture.ReleaseTemporary(rt);
                if (t != null) { if (Application.isPlaying) Destroy(t); else DestroyImmediate(t); }
            }
        }
        var o = new byte[w * h * 4];   // Unity の画素は下の行から。上の行からに並べ直す
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { var p = c[(h - 1 - y) * w + x]; int k = 4 * (y * w + x); o[k] = p.r; o[k + 1] = p.g; o[k + 2] = p.b; o[k + 3] = p.a; }
        return o;
    }

    // 前腕の切り口を不透明にする所(手首からの距離、肘の太さの半分の倍)と、手の付け根を整える所
    const float WristFillReach = .25f, HandTrimReach = .5f;

    void OnDisable() { RestoreHands(); ClearOverlap(); }

    void OnDestroy()
    {
        RestoreHands();
        if (mesh != null) { if (Application.isPlaying) Destroy(mesh); else DestroyImmediate(mesh); }
        if (seamTex != null) { if (Application.isPlaying) Destroy(seamTex); else DestroyImmediate(seamTex); }
    }
}
