// 片腕を手で動かす試作(2本の骨の平面IK)。
//   肩の支点 → 肘の支点 → 手首の支点 の順に親子にした Transform を入れる(上腕・前腕・手の絵はそれぞれの子)。
//   再生中に手をマウスでつかむと、つかんだ所と手首の差を保ったまま、手首がカーソルを追う。
//   離すとその場で止まる。R キー(または右クリックメニュー「基準姿勢に戻す」)で最初の姿勢に戻る。
// 計算はすべて「腕の親」(肩の支点の親)の座標で行う。親を左右反転(x の大きさ -1)すれば、同じリグで反対側の腕になる。
// 肘の向き: 手首の目標が肩より下なら肘を外へ出し(前腕が体の側へ折れる)、上なら前腕を上へ折る。
//   向きを替えるのは腕がほぼ伸びている時だけ。替える時も短い時間をかけてなめらかに移る(突然の反転をしない)。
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

    [Header("動き")]
    [Tooltip("手首の回転を、前腕の向きに足す角度(度)。")]
    [LDLabel("手首の回転(度)", -90f, 90f)] public float wristDegrees = 0f;
    [Tooltip("肘の向き(外へ出す/上へ折る)を替えてよい、肘の内側の角度。腕がこれ以上伸びている時だけ替えます。")]
    [LDLabel("肘の向きを替えてよい伸び(度)", 120f, 180f)] public float switchDegrees = 160f;
    [LDLabel("肘の向きを替える時間(秒)", 0f, 1f)] public float switchSeconds = .15f;
    [Tooltip("腕の長さに対する割合。伸び切る手前のこの幅で、手首をやわらかく止めます。0 で伸び切りまでそのまま追います。")]
    [LDLabel("伸び切り手前のやわらかさ", 0f, .2f)] public float softFraction = .04f;
    [Tooltip("腕の長さに対する割合。手首が肩にこれより近づくと、そこで止めます。")]
    [LDLabel("肩に近づける下限", 0f, .6f)] public float minFraction = .15f;
    [Tooltip("手が肩のすぐ近くを通る時、腕が一瞬で回り込まないようにする上限。")]
    [LDLabel("肩と肘が回る速さの上限(度/秒)", 60f, 3000f)] public float maxDegreesPerSecond = 600f;
    [Tooltip("肩の高さから、目標がこれだけ上に来たら「上へ折る」向きを選びます(腕の長さに対する割合)。")]
    [LDLabel("上へ折る向きに替える高さ", -.5f, .5f)] public float raiseMargin = 0f;

    [Header("操作")]
    [LDLabel("マウスで操作する")] public bool mouse = true;
    [Tooltip("手の絵の外でもつかめる余白(腕の長さに対する割合)。")]
    [LDLabel("つかめる余白", 0f, .3f)] public float grabMargin = .05f;
    [LDLabel("リセットのキー")] public KeyCode resetKey = KeyCode.R;
    [LDLabel("カメラ(空ならメインカメラ)")] public Camera cam;
    [LDLabel("画面に操作の説明を出す")] public bool showHelp;

    // 最初の姿勢(基準姿勢)
    Quaternion restS, restE, restW;
    Vector2 s0, e0, w0;          // 支点の位置(腕の親の座標を、画面左・下向き y の向きにそろえた座標)
    float l1, l2, aU0, aF0, bend0;
    float tu, tf, cur, prev, blend = 1f;   // 上腕・前腕の回転(ラジアン、そろえた座標)、肘の向き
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
        var u = e0 - s0; var f = w0 - e0; float cr = u.x * f.y - u.y * f.x;
        bend0 = cr < 0f ? -1f : 1f;
        ready = l1 > 1e-6f && l2 > 1e-6f;
        ResetPose();
    }

    [ContextMenu("基準姿勢に戻す")]
    public void ResetPose()
    {
        tu = tf = 0f; cur = prev = bend0; blend = 1f; dragging = false;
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

    float Pref(Vector2 t) => t.y < s0.y - raiseMargin * (l1 + l2) ? 1f : -1f;

    void Angles(Vector2 t, float b, out float u, out float f, out bool reach)
    {
        var v = t - s0; float d = v.magnitude, L = l1 + l2;
        float dmin = Mathf.Max(Mathf.Abs(l1 - l2), L * minFraction), dmax = L - 1e-4f * L;
        reach = d >= dmin && d <= dmax;
        float soft = softFraction * L;
        if (soft > 0f && d > dmax - soft) { float ds = dmax - soft; d = ds + soft * (1f - Mathf.Exp(-(d - ds) / soft)); }
        d = Mathf.Clamp(d, dmin, dmax);
        float c = Mathf.Clamp((l1 * l1 + d * d - l2 * l2) / (2f * l1 * d), -1f, 1f);
        float a1 = Mathf.Atan2(v.y, v.x) - b * Mathf.Acos(c);
        var e = s0 + l1 * new Vector2(Mathf.Cos(a1), Mathf.Sin(a1));
        var w = s0 + v / v.magnitude * d;
        float a2 = Mathf.Atan2(w.y - e.y, w.x - e.x);
        u = Wrap(a1 - aU0); f = Wrap((a2 - a1) - (aF0 - aU0));
    }

    // 手首の目標(そろえた座標)へ1ステップ近づける。テストからも呼ぶ。
    public bool SolveCanon(Vector2 t, float dt)
    {
        if (!ready || (t - s0).sqrMagnitude < 1e-12f) return false;
        float p = Pref(t);
        if (p != cur && blend >= 1f && ElbowInnerDegrees() >= switchDegrees) { prev = cur; cur = p; blend = 0f; }
        if (blend < 1f) blend = Mathf.Min(1f, blend + dt / Mathf.Max(1e-6f, switchSeconds));
        Angles(t, cur, out float u1, out float f1, out bool reach);
        if (blend < 1f)
        {
            Angles(t, prev, out float u0, out float f0, out _);
            float k = blend * blend * (3f - 2f * blend);
            u1 = u0 + Wrap(u1 - u0) * k; f1 = f0 + Wrap(f1 - f0) * k;
        }
        float lim = maxDegreesPerSecond > 0f ? maxDegreesPerSecond * Mathf.Deg2Rad * dt : 1e9f;
        tu += Mathf.Clamp(Wrap(u1 - tu), -lim, lim);
        tf += Mathf.Clamp(Wrap(f1 - tf), -lim, lim);
        Reached = reach;
        Apply();
        return reach;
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
        wrist.localRotation = restW * Quaternion.AngleAxis(wristDegrees, Vector3.forward);
    }

    public Vector3 WristWorld() { Joints(out _, out var w); return FromCanon(w); }
    public void CanonJoints(out Vector2 e, out Vector2 w) => Joints(out e, out w);
    public float BendSign => cur;

    Vector3 MouseWorld()
    {
        var c = cam ? cam : Camera.main;
        if (c == null) return Vector3.zero;
        var m = Input.mousePosition; m.z = Mathf.Abs(c.transform.position.z - wrist.position.z);
        var p = c.ScreenToWorldPoint(m); p.z = wrist.position.z; return p;
    }

    bool OverHand(Vector3 p)
    {
        if (hand == null) return (p - wrist.position).magnitude < (l1 + l2) * .1f;
        var b = hand.bounds; b.Expand(grabMargin * (l1 + l2) * 2f * Mathf.Abs(Root ? Root.lossyScale.x : 1f));
        p.z = b.center.z; return b.Contains(p);
    }

    void Update()
    {
        if (!ready) return;
        if (Input.GetKeyDown(resetKey)) { ResetPose(); return; }
        if (!mouse) { if (wristDegrees != 0f) Apply(); return; }
        var p = MouseWorld();
        if (Input.GetMouseButtonDown(0) && OverHand(p))
        {
            dragging = true;
            Joints(out _, out var w);
            grabOffset = ToCanon(p) - w;
        }
        if (Input.GetMouseButtonUp(0)) dragging = false;   // 離すとその場で止まる
        if (dragging) SolveCanon(ToCanon(p) - grabOffset, Time.deltaTime);
        else if (wristDegrees != 0f) Apply();
    }

    void OnGUI()
    {
        if (!showHelp) return;
        GUI.Label(new Rect(10f, 10f, 520f, 60f), "手をドラッグして動かす / 離すとその場で止まる / " + resetKey + " キーで基準姿勢に戻す");
    }
}
