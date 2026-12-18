// 手の絵を入れ替え、手首を人の範囲で返す(手は腕の網目とは別の絵で、手首の支点の子に置く)。
//   ふだん: 「ふだんの手」。手首が体の中心線を越えたら「腕組みの手」(例: 腕に添える手。手の甲が見える)に替える。
//   さらに反対の上腕の近くにある時(腕を組んだ時)は、手先が反対の上腕のいちばん近い所へ向くよう手首を返す。
//   手の甲がこちらを向いた絵では、画面の中で手首が回るのは横への曲げだけなので、親指側・小指側の上限で止める。
//   入れ替えは少しの間だけ2枚を重ねてなめらかにする(新しい手ははじめから濃く、古い手を薄くしていく)。古い手は新しい手の奥に描き、
//   体の中心線の前後に「余裕」を持たせて、境目で手が行ったり来たりしないようにする。キャラ専用の処理は無い(手の絵と腕の支点だけで決める)。
//   LDArmIK の後、LDArmMesh の前に動く。反対の腕の LDArmIK を入れない時は、入れ替えも返しもしない。
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(195)]
public sealed class LDHandSwitch : MonoBehaviour
{
    [System.Serializable]
    public class Hand
    {
        [LDLabel("名前")] public string name;
        [LDLabel("手の絵")] public SpriteRenderer renderer;
    }

    [Header("腕")]
    [LDLabel("この腕の IK")] public LDArmIK arm;
    [Tooltip("反対の腕の IK。腕を組んだかどうかを、反対の上腕との近さで決めます。")]
    [LDLabel("反対の腕の IK")] public LDArmIK otherArm;
    [Tooltip("手の絵の真ん中あたり(手首の支点の子)。基準姿勢での手の向きを決めます。")]
    [LDLabel("手の中心")] public Transform handCenter;

    [Header("手の絵")]
    [LDLabel("手の絵の一覧")] public Hand[] hands = new Hand[0];
    [LDLabel("ふだんの手(名前)")] public string normalHand = "original";
    [LDLabel("腕組みの手(名前)")] public string crossedHand = "rest";
    [Tooltip("ここに名前を入れると、その手にしたままにします(空なら自動で入れ替え)。")]
    [LDLabel("手の形を固定(名前)")] public string fixedHand = "";

    [Header("腕組みの判定と手首")]
    [Tooltip("反対の上腕までの距離が、上腕の長さのこの割合より近く、手首が体の中心線を越えていれば「腕を組んでいる」。")]
    [LDLabel("反対の上腕に近い割合", 0f, 2f)] public float nearFraction = .8f;
    [Tooltip("手首を親指側へ曲げてよい上限。人は約 20 度。")]
    [LDLabel("手首を親指側へ曲げる上限(度)", 0f, 90f)] public float radialMaxDegrees = 20f;
    [Tooltip("手首を小指側へ曲げてよい上限。人は約 35 度。")]
    [LDLabel("手首を小指側へ曲げる上限(度)", 0f, 90f)] public float ulnarMaxDegrees = 35f;
    [Tooltip("手首の返しが追いつく時間。")]
    [LDLabel("手首が追いつく時間(秒)", 0f, .5f)] public float followSeconds = .08f;
    [Tooltip("手の絵を入れ替える時、2枚を重ねてなめらかにする時間。0 ですぐに替えます。")]
    [LDLabel("手を入れ替える時間(秒)", 0f, .5f)] public float fadeSeconds = .12f;
    [Tooltip("オン: 入れ替えの間、新しい手ははじめから濃く出し、古い手だけを薄くする(2枚とも半分透けて重なって見えるのを防ぐ)。オフ: 2枚を半々に重ねる(前の動き)。")]
    [LDLabel("入れ替えで新しい手をすぐ濃く出す")] public bool solidSwap = true;
    [Tooltip("「新しい手をすぐ濃く出す」がオンの時、古い手を消すまでの時間。古い手は新しい手からはみ出す所だけが見えるので、短いほど前の指が残って見えない。0 ですぐ消します。")]
    [LDLabel("古い手を消す時間(秒)", 0f, .5f)] public float oldFadeSeconds = .04f;
    [Tooltip("オン: 入れ替えの間、古い手を新しい手の奥に描く(同じ描く順の2枚は、どちらが手前になるか決まらないため)。")]
    [LDLabel("入れ替えの間、古い手を奥に描く")] public bool oldBehind = true;
    [Tooltip("手首が体の中心線をこの長さ(肩どうしの間の長さに対する割合)越えてから手を替え、同じだけ戻ってから元の手に戻す。境目で手が行ったり来たりしないようにします。0 で前の動き(中心線ちょうどで替える)。")]
    [LDLabel("手を替える境目の余裕", 0f, .3f)] public float switchMargin = .05f;

    float handDir0, turn, mix = 1f;
    int cur = -1, prev = -1;
    bool ready, across;
    float[] baseZ = new float[0];

    public string Current => cur >= 0 && cur < hands.Length ? hands[cur].name : "";
    public float TurnDegrees => turn * Mathf.Rad2Deg;
    public bool Crossed { get; private set; }

    void OnEnable() { ready = false; }

    void Setup()
    {
        if (arm == null || !arm.isActiveAndEnabled) return;
        arm.CanonRestJoints(out _, out _, out var w0);
        var h = handCenter ? arm.CanonOf(handCenter.position) : w0 + Vector2.up;
        // 手首の返しを 0 にした基準姿勢で測る(始まった時は基準姿勢)
        handDir0 = Mathf.Atan2(h.y - w0.y, h.x - w0.x);
        cur = Index(normalHand); prev = -1; mix = 1f; turn = 0f; across = false;
        baseZ = new float[hands.Length];
        for (int i = 0; i < hands.Length; i++) { var r = hands[i] != null ? hands[i].renderer : null; baseZ[i] = r != null ? r.transform.localPosition.z : 0f; }
        ready = true; Show();
    }

    int Index(string n)
    {
        if (!string.IsNullOrEmpty(n)) for (int i = 0; i < hands.Length; i++) if (hands[i] != null && hands[i].name == n) return i;
        return hands.Length > 0 ? 0 : -1;
    }

    void Update()
    {
        if (!ready) { Setup(); if (!ready) return; }
        float dt = Time.deltaTime;
        string want = normalHand; float target = 0f; Crossed = false;
        if (otherArm != null && otherArm.isActiveAndEnabled)
        {
            arm.CanonJointsNow(out var s, out _, out var w);
            var os = arm.CanonOf(otherArm.shoulder.position); var oe = arm.CanonOf(otherArm.elbow.position);
            across = LDHandMath.AcrossKeep(s.x, w.x, os.x, switchMargin, across);
            if (across) want = crossedHand;   // 体の前を横切ったら手の甲を見せる手に(境目に余裕を持たせる)
            // 手首が反対の肩より上(顔の高さ。頬やあごへ手を当てた時)は腕組みと見ない(手先を下の上腕へ向けない)
            if (w.y >= os.y && LDHandMath.Crossed(s.x, w.x, w.y, os.x, os.y, oe.x, oe.y, nearFraction, out float qx, out float qy))
            {
                Crossed = true;
                target = LDHandMath.Turn(handDir0, arm.UpperRadians, arm.ForeRadians, w.x, w.y, qx, qy, radialMaxDegrees * Mathf.Deg2Rad, ulnarMaxDegrees * Mathf.Deg2Rad);
            }
        }
        if (!string.IsNullOrEmpty(fixedHand)) want = fixedHand;
        int wi = Index(want);
        float fs = solidSwap ? oldFadeSeconds : fadeSeconds;
        if (wi != cur) { prev = cur; cur = wi; mix = fs > 0f ? 0f : 1f; }
        mix = fs > 0f ? Mathf.Min(1f, mix + dt / fs) : 1f;
        turn = LDHandMath.Follow(turn, target, dt, followSeconds);
        arm.SetHandTurn(turn);
        Show();
    }

    void Show()
    {
        for (int i = 0; i < hands.Length; i++)
        {
            var r = hands[i] != null ? hands[i].renderer : null; if (r == null) continue;
            float a = i == cur ? (solidSwap ? 1f : mix) : (i == prev ? 1f - mix : 0f);
            var c = r.color; c.a = a; r.color = c; r.enabled = a > 0f;
            // 同じ描く順の2枚は手前・奥が決まらない。古い手をカメラから少し遠ざけて、新しい手の奥に描く
            if (i < baseZ.Length)
            {
                var t = r.transform; var lp = t.localPosition;
                float z = baseZ[i];
                if (oldBehind && i == prev && a > 0f) { float sz = Mathf.Abs(t.lossyScale.z); z += BehindDepth / (sz > 1e-6f ? sz : 1f); }
                if (lp.z != z) { lp.z = z; t.localPosition = lp; }
            }
        }
    }

    // 古い手を奥へずらす長さ(ワールドの長さ)。見た目には分からない小ささ
    const float BehindDepth = .001f;

    void OnDisable()
    {
        if (arm != null) arm.SetHandTurn(0f);
        ready = false;
        int n = Index(normalHand);
        for (int i = 0; i < hands.Length; i++)
        {
            var r = hands[i] != null ? hands[i].renderer : null; if (r == null) continue;
            var c = r.color; c.a = 1f; r.color = c; r.enabled = i == n;
            if (i < baseZ.Length) { var lp = r.transform.localPosition; lp.z = baseZ[i]; r.transform.localPosition = lp; }
        }
    }
}
