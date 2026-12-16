// 片腕を手で動かす試作(2本の骨の平面IK、人の腕に近い可動域つき)。
//   肩の支点 → 肘の支点 → 手首の支点 の順に親子にした Transform を入れる(絵は支点の子の絵か、LDArmMesh の網目)。
//   再生中に手をマウスでつかむと、つかんだ所と手首の差を保ったまま、手首がカーソルを追う。
//   離すとその場で止まる。R キー(または右クリックメニュー「基準姿勢に戻す」)で最初の姿勢に戻る。
// 計算はすべて「腕の親」(肩の支点の親)の座標で行う。親を左右反転(x の大きさ -1)すれば、同じリグで反対側の腕になる。
// 関節の点は動かさない(肩は固定、肘と手首は骨の長さのまま)。曲げられる範囲を人の腕に近く決める:
//   肘: 体の側へ曲げる向きだけ(0〜「肘を曲げる上限」)、逆へは元の絵の少しの反り(「肘の反りの上限」)まで。
//   肩: 上腕を外へ上げる向き・体の前へ寄せる向きに、それぞれの上限まで。届かない所では、範囲の中で一番近い姿勢で止まる。
//   つかんだだけでは動かない(手首の目標が今の手首と同じなら、肘も肩もそのまま)。
//   手首を元の位置の近くまで戻すと、肩も肘も基準姿勢そのものへ戻る(「基準姿勢へ戻る近さ」)。
//   手首の返しは LDHandSwitch が決める(腕を組んだ時に手先を反対の上腕へ向ける)。
// 同じ Transform に LDForearm(呼吸で肘から先を回す)が付いていれば、この試作が動いている間は止める(二重に回さない)。
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(190)]
public sealed class LDArmIK : MonoBehaviour
{
    [Header("骨(支点)")]
    [LDLabel("肩の支点(上腕の親)")] public Transform shoulder;
    [LDLabel("肘の支点(前腕の親)")] public Transform elbow;
    [LDLabel("手首の支点(手の親)")] public Transform wrist;
    [Tooltip("つかむ判定に使う手の絵。空なら手首の支点の子から探します。")]
    [LDLabel("手の絵")] public SpriteRenderer hand;
    [Tooltip("画面左の腕は 1。左右反転した親の下に置いた反対側の腕も 1 のまま。反転せずに作った画面右の腕だけ -1。")]
    [LDLabel("左右の向き", -1f, 1f)] public float side = 1f;

    [Header("可動域(人の腕に近い範囲)")]
    [Tooltip("肘を体の側へ曲げられる上限。0 でまっすぐ、180 で前腕が上腕に重なります。")]
    [LDLabel("肘を曲げる上限(度)", 0f, 170f)] public float flexMaxDegrees = 135f;
    [Tooltip("肘を逆へ反らせてよい上限。元の絵が少し反っていても、そこまでは戻れます。")]
    [LDLabel("肘の反りの上限(度)", 0f, 30f)] public float extensionMaxDegrees = 5f;
    [Tooltip("基準姿勢から、上腕を外(体から離れる側)へ上げてよい角度。")]
    [LDLabel("肩を外へ上げる上限(度)", 0f, 180f)] public float abductionMaxDegrees = 100f;
    [Tooltip("基準姿勢から、上腕を体の前(胴の側)へ寄せてよい角度。")]
    [LDLabel("肩を体の前へ寄せる上限(度)", 0f, 90f)] public float adductionMaxDegrees = 40f;
    [Tooltip("肘が体の側へ曲がる回り。画面左の腕(手が下がっている絵)は -1。逆に曲がって見える時だけ 1 にします。")]
    [LDLabel("肘を体の側へ曲げる回り", -1f, 1f)] public float flexSign = -1f;
    [Tooltip("上腕を外へ上げる回り。画面左の腕は 1。逆に動いて見える時だけ -1 にします。")]
    [LDLabel("肩を外へ上げる回り", -1f, 1f)] public float abductionSign = 1f;

    [Header("動き")]
    [Tooltip("手首の回転を、前腕の向きに足す角度(度)。")]
    [LDLabel("手首の回転(度)", -90f, 90f)] public float wristDegrees = 0f;
    [Tooltip("目標の姿勢へ追いつく時間。この秒数で残りの約 6 割を詰めます。0 ですぐに合わせます。")]
    [LDLabel("追いつく時間(秒)", 0f, .5f)] public float followSeconds = .06f;
    [Tooltip("手が肩のすぐ近くを通る時、腕が一瞬で回り込まないようにする上限。")]
    [LDLabel("肩と肘が回る速さの上限(度/秒)", 60f, 3000f)] public float maxDegreesPerSecond = 600f;
    [Tooltip("手首を元の位置のこの近さ(腕の長さに対する割合)まで戻すと、肩も肘も基準姿勢そのものへ戻します。0 で戻しません。")]
    [LDLabel("基準姿勢へ戻る近さ", 0f, .2f)] public float restSnapFraction = .03f;

    [Header("操作")]
    [LDLabel("マウスで操作する")] public bool mouse = true;
    [Tooltip("手の絵の外でもつかめる余白(腕の長さに対する割合)。")]
    [LDLabel("つかめる余白", 0f, .3f)] public float grabMargin = .05f;
    [Tooltip("手の絵(SpriteRenderer)が無い時につかむ所(網目の腕では手の中心)。空なら手首の支点。")]
    [LDLabel("つかむ所")] public Transform grabPoint;
    [Tooltip("つかむ所からこの距離(腕の長さに対する割合)以内を押すとつかめます。")]
    [LDLabel("つかめる半径", 0f, .5f)] public float grabRadius = .12f;
    [LDLabel("リセットのキー")] public KeyCode resetKey = KeyCode.R;
    [LDLabel("カメラ(空ならメインカメラ)")] public Camera cam;
    [LDLabel("画面に操作の説明を出す")] public bool showHelp;

    // 最初の姿勢(基準姿勢)
    Quaternion restS, restE, restW;
    Vector2 s0, e0, w0;          // 支点の位置(腕の親の座標を、画面左・下向き y の向きにそろえた座標)
    float l1, l2, aU0, aF0, f0;
    float tu, tf;                // 上腕・前腕の回転(ラジアン、そろえた座標、基準姿勢から)
    float handTurn;              // 手首の返し(ラジアン、そろえた座標。LDHandSwitch が決める)
    bool ready, dragging;
    Vector2 grabOffset;          // つかんだ所 - 手首(そろえた座標)
    LDForearm[] paused;

    public bool Dragging => dragging;
    public bool Reached { get; private set; } = true;

    void OnEnable()
    {
        if (shoulder == null || elbow == null || wrist == null) { Debug.LogWarning("LD 腕IK: 肩・肘・手首の支点を入れてください。", this); enabled = false; return; }
        if (hand == null) hand = wrist.GetComponentInChildren<SpriteRenderer>();
        restS = shoulder.localRotation; restE = elbow.localRotation; restW = wrist.localRotation;
        Capture();
        // 同じ腕の LDForearm(呼吸の揺れ)は止める
        paused = shoulder.GetComponentsInChildren<LDForearm>();
        foreach (var f in paused) if (f) f.enabled = false;
    }

    void OnDisable()
    {
        if (ready) { shoulder.localRotation = restS; elbow.localRotation = restE; wrist.localRotation = restW; }
        if (paused != null) foreach (var f in paused) if (f) f.enabled = true;
        dragging = false;
    }

    Transform Root => shoulder.parent;
    Vector2 ToCanon(Vector3 world)
    {
        Vector3 p = Root ? Root.InverseTransformPoint(world) : world;
        return new Vector2(side * p.x, -p.y);
    }
    Vector3 FromCanon(Vector2 c)
    {
        var p = new Vector3(c.x / (side == 0f ? 1f : side), -c.y, 0f);
        return Root ? Root.TransformPoint(p) : p;
    }

    void Capture() { SetupCanon(ToCanon(shoulder.position), ToCanon(elbow.position), ToCanon(wrist.position)); }

    // 肩・肘・手首の支点(そろえた座標: 画面左の腕の向き、y は下向き)から骨を作る。テストからも呼ぶ。
    public void SetupCanon(Vector2 s, Vector2 e, Vector2 w)
    {
        s0 = s; e0 = e; w0 = w;
        l1 = (e0 - s0).magnitude; l2 = (w0 - e0).magnitude;
        aU0 = Mathf.Atan2(e0.y - s0.y, e0.x - s0.x); aF0 = Mathf.Atan2(w0.y - e0.y, w0.x - e0.x);
        f0 = Wrap(aF0 - aU0) * FS;   // 元の絵の肘の曲げ(体の側が正)。少し反った絵なら負
        ready = l1 > 1e-6f && l2 > 1e-6f;
        ResetPose();
    }

    [ContextMenu("基準姿勢に戻す")]
    public void ResetPose()
    {
        tu = tf = 0f; handTurn = 0f; dragging = false; Reached = true;
        if (shoulder != null) shoulder.localRotation = restS;
        if (elbow != null) elbow.localRotation = restE;
        if (wrist != null) wrist.localRotation = restW;
    }

    static float Wrap(float a) { a = (a + Mathf.PI) % (2f * Mathf.PI); if (a < 0f) a += 2f * Mathf.PI; return a - Mathf.PI; }

    // そろえた座標での手首(肩の回転 tu、肘の回転 tf から)
    void Joints(out Vector2 e, out Vector2 w)
    {
        float a1 = aU0 + tu, a2 = aF0 + tu + tf;
        e = s0 + l1 * new Vector2(Mathf.Cos(a1), Mathf.Sin(a1));
        w = e + l2 * new Vector2(Mathf.Cos(a2), Mathf.Sin(a2));
    }

    public float ElbowInnerDegrees()
    {
        Joints(out var e, out var w); var u = e - s0; var f = w - e;
        float c = Vector2.Dot(-u, f) / (u.magnitude * f.magnitude);
        return Mathf.Acos(Mathf.Clamp(c, -1f, 1f)) * Mathf.Rad2Deg;
    }

    float FS => flexSign < 0f ? -1f : 1f;
    float AS => abductionSign < 0f ? -1f : 1f;

    /// <summary>今の肘の曲げ(度)。体の側へ曲げると正、反ると負。</summary>
    public float FlexDegrees => (f0 + tf * FS) * Mathf.Rad2Deg;

    // 手首の目標 t(そろえた座標)に対する、可動域の中の上腕と前腕の回転
    void Angles(Vector2 t, out float u, out float f)
    {
        // 元の手首の近くまで戻したら、基準姿勢そのものへ(行き来で肘の向きや肩の角度が残らないように)
        if (restSnapFraction > 0f && (t - w0).magnitude <= restSnapFraction * (l1 + l2)) { u = 0f; f = 0f; return; }
        var v = t - s0; float d = v.magnitude;
        float flo = -extensionMaxDegrees * Mathf.Deg2Rad, fhi = flexMaxDegrees * Mathf.Deg2Rad;
        // 肩から目標までの距離で、肘の曲げの大きさが決まる
        float c = Mathf.Clamp((l1 * l1 + l2 * l2 - d * d) / (2f * l1 * l2), -1f, 1f);
        float mag = Mathf.PI - Mathf.Acos(c);
        float cur = f0 + tf * FS;
        float fl = (mag <= -flo && cur < 0f) ? -mag : mag;   // 反りの範囲の中では今の側を保つ(つかんだだけで変わらない)
        fl = Mathf.Clamp(fl, flo, fhi);
        // その曲げで手首が目標の向きに来るよう上腕を回す
        float rel = fl * FS;
        float ox = l1 + l2 * Mathf.Cos(rel), oy = l2 * Mathf.Sin(rel);
        float au = Mathf.Atan2(v.y, v.x) - Mathf.Atan2(oy, ox);
        float uu = Wrap(au - aU0);
        float lo, hi;
        if (AS > 0f) { lo = -adductionMaxDegrees * Mathf.Deg2Rad; hi = abductionMaxDegrees * Mathf.Deg2Rad; }
        else { lo = -abductionMaxDegrees * Mathf.Deg2Rad; hi = adductionMaxDegrees * Mathf.Deg2Rad; }
        if (!(lo <= uu && uu <= hi))
        {
            // 肩が可動域の外: 胴を突き抜けて反対の端へ飛ばないよう、今いる側の端で止める
            bool nearLo = Mathf.Abs(Wrap(uu - lo)) <= Mathf.Abs(Wrap(uu - hi));
            float one = Mathf.Deg2Rad;
            if (Mathf.Abs(tu - lo) < one) uu = lo;
            else if (Mathf.Abs(tu - hi) < one) uu = hi;
            else uu = nearLo ? lo : hi;
            // 肘の位置が決まったので、前腕を目標へ向ける(届く範囲で一番近い姿勢)
            float a1 = aU0 + uu;
            var e = s0 + l1 * new Vector2(Mathf.Cos(a1), Mathf.Sin(a1));
            rel = Wrap(Mathf.Atan2(t.y - e.y, t.x - e.x) - a1);
            fl = Mathf.Clamp(rel * FS, flo, fhi);
        }
        u = uu; f = (fl - f0) * FS;
    }

    // 手首の目標(そろえた座標)へ1ステップ近づける。テストからも呼ぶ。届いていれば true。
    public bool SolveCanon(Vector2 t, float dt)
    {
        if (!ready || (t - s0).sqrMagnitude < 1e-12f) return false;
        Angles(t, out float u1, out float f1);
        float lim = maxDegreesPerSecond > 0f ? maxDegreesPerSecond * Mathf.Deg2Rad * dt : 1e9f;
        float k = followSeconds > 0f ? 1f - Mathf.Exp(-dt / followSeconds) : 1f;
        tu += Mathf.Clamp(k * Wrap(u1 - tu), -lim, lim);
        tf += Mathf.Clamp(k * Wrap(f1 - tf), -lim, lim);
        Joints(out _, out var w);
        Reached = (w - t).magnitude <= .01f * (l1 + l2);
        Apply();
        return Reached;
    }

    // 世界座標の手首の目標へ
    public bool Solve(Vector3 worldTarget, float dt) => SolveCanon(ToCanon(worldTarget), dt);

    // そろえた座標(y 下向き)の回転を、Unity の z 回転(反時計回りが正)へ。左右を反転した向きでは回る向きも反転する。
    float ToUnityDeg(float rad) => -Mathf.Sign(side == 0f ? 1f : side) * rad * Mathf.Rad2Deg;

    void Apply()
    {
        if (shoulder == null || elbow == null || wrist == null) return;
        shoulder.localRotation = restS * Quaternion.AngleAxis(ToUnityDeg(tu), Vector3.forward);
        elbow.localRotation = restE * Quaternion.AngleAxis(ToUnityDeg(tf), Vector3.forward);
        wrist.localRotation = restW * Quaternion.AngleAxis(wristDegrees + ToUnityDeg(handTurn), Vector3.forward);
    }

    /// <summary>手首の返し(ラジアン、そろえた座標で正が小指側)を決めて、すぐに支点へ反映する。</summary>
    public void SetHandTurn(float rad) { if (!ready) return; handTurn = rad; Apply(); }
    public float UpperRadians => tu;
    public float ForeRadians => tf;
    public float HandTurnRadians => handTurn;
    /// <summary>世界の点 → そろえた座標(画面左の腕の向き、y 下向き)。</summary>
    public Vector2 CanonOf(Vector3 world) => ToCanon(world);
    public void CanonRestJoints(out Vector2 s, out Vector2 e, out Vector2 w) { s = s0; e = e0; w = w0; }
    public void CanonJointsNow(out Vector2 s, out Vector2 e, out Vector2 w) { s = s0; Joints(out e, out w); }

    public Vector3 WristWorld() { Joints(out _, out var w); return FromCanon(w); }
    public void CanonJoints(out Vector2 e, out Vector2 w) => Joints(out e, out w);
    public float BendSign => FlexDegrees >= 0f ? 1f : -1f;

    Vector3 MouseWorld()
    {
        var c = cam ? cam : Camera.main;
        if (c == null) return Vector3.zero;
        var m = Input.mousePosition; m.z = Mathf.Abs(c.transform.position.z - wrist.position.z);
        var p = c.ScreenToWorldPoint(m); p.z = wrist.position.z; return p;
    }

    bool OverHand(Vector3 p)
    {
        float sc = Mathf.Abs(Root ? Root.lossyScale.x : 1f);
        if (hand == null)
        {
            var g = grabPoint ? grabPoint.position : wrist.position; g.z = p.z;
            return (p - g).magnitude < (l1 + l2) * grabRadius * sc;
        }
        var b = hand.bounds; b.Expand(grabMargin * (l1 + l2) * 2f * sc);
        p.z = b.center.z; return b.Contains(p);
    }

    void Update()
    {
        if (!ready) return;
        if (Input.GetKeyDown(resetKey)) { ResetPose(); return; }
        if (!mouse) { if (wristDegrees != 0f || handTurn != 0f) Apply(); return; }
        var p = MouseWorld();
        // 押した所に手が重なっている腕が2本あれば、つかむ所が一番近い腕だけをつかむ(決めるのは LateUpdate)
        if (Input.GetMouseButtonDown(0) && OverHand(p))
        {
            float d = GrabDistance(p);
            if (pickFrame != Time.frameCount || pick == null || d < pickDist) { pick = this; pickDist = d; pickFrame = Time.frameCount; }
            pickAt = p;
        }
        if (Input.GetMouseButtonUp(0)) dragging = false;   // 離すとその場で止まる
        if (dragging) SolveCanon(ToCanon(p) - grabOffset, Time.deltaTime);
        else if (wristDegrees != 0f || handTurn != 0f) Apply();
    }

    static LDArmIK pick; static float pickDist; static int pickFrame = -1;
    Vector3 pickAt;

    void LateUpdate()
    {
        if (pick != this || pickFrame != Time.frameCount) return;
        pick = null;
        dragging = true;
        Joints(out _, out var w);
        grabOffset = ToCanon(pickAt) - w;
    }

    float GrabDistance(Vector3 p)
    {
        Vector3 g = hand != null ? hand.bounds.center : (grabPoint ? grabPoint.position : wrist.position);
        g.z = p.z; return (p - g).magnitude;
    }

    void OnGUI()
    {
        if (!showHelp) return;
        GUI.Label(new Rect(10f, 10f, 520f, 60f), "手をドラッグして動かす / 離すとその場で止まる / " + resetKey + " キーで基準姿勢に戻す");
    }
}
