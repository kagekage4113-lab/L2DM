// 全身の解き(VR の全身 IK と同じ「目標を置くと、人の範囲で体が付いてくる」形の 2D 版)。計算は LDRigSolverCore。
//   使い方: rig.json(ld.py rig が作る骨の一覧)を入れ、必要な目標(頭・両手・両足・腰・見る先)の Transform を置く。
//   目標を入れない所は、姿勢(LDPosePlayer)か、ふだんの姿勢のまま。答え(骨の角度・腰のずれ・顔の向き)は Pose() で読む。
//   「骨に付ける」に支点の Transform を入れると、その向きも動かす(絵の網目を動かす部品とのつなぎは LDRigPlayer の役目)。
// 目標の位置は、この部品の Transform の中の座標(元絵の真ん中が原点、画素 ÷ 「1 あたりの画素数」)で読む。
using System;
using System.Collections.Generic;
using UnityEngine;
using Openeko;

[Serializable] public class LDRigSolverFileLimits { public float[] rot, flex, twist, yaw, pitch; }
[Serializable] public class LDRigSolverFileBone { public string name, parent; public float[] head, tail; public LDRigSolverFileLimits limits; }
[Serializable] public class LDRigSolverFileImage { public float w, h; }
[Serializable] public class LDRigSolverFile { public int schema; public LDRigSolverFileImage image; public LDRigSolverFileBone[] bones; }

[DefaultExecutionOrder(150)]
public sealed class LDRigSolver : MonoBehaviour
{
    [Serializable] public class Binding { [LDLabel("骨の名前")] public string bone; [LDLabel("支点")] public Transform pivot; [NonSerialized] public Quaternion rest; [NonSerialized] public Vector3 pos; [NonSerialized] public bool ready; }

    [Header("骨")]
    [Tooltip("ld.py rig が作る rig.json。")]
    [LDLabel("骨の一覧(rig.json)")] public TextAsset rigJson;
    [LDLabel("1 あたりの画素数")] public float pixelsPerUnit = 100f;
    [LDLabel("骨に付ける(空でもよい)")] public Binding[] bindings = new Binding[0];

    [Header("目標(空なら使わない)")]
    [LDLabel("頭の目標(首と頭のつなぎ目)")] public Transform headTarget;
    [LDLabel("頭の目標の強さ", 0f, 1f)] public float headWeight = 1f;
    [Tooltip("オン: 頭の目標の Transform の傾きに、頭の傾きも合わせます。")]
    [LDLabel("頭の傾きも合わせる")] public bool headRotation;
    [Tooltip("頭を横へ引いた時に、頭も引いた方へ傾けます。0 にすると頭はまっすぐのままなので、首だけが横へずれて見えます。")]
    [LDLabel("頭を引いた方へ傾ける割合", 0f, 1f)] public float headLean = .5f;
    [LDLabel("見る先")] public Transform lookTarget;
    [LDLabel("見る先を向く強さ", 0f, 1f)] public float lookWeight = 1f;
    [Tooltip("見る先までの奥行き(胴の長さが 1)。小さいほど大きく顔を向けます。")]
    [LDLabel("見る先までの奥行き", .3f, 10f)] public float lookDepth = 2f;
    [LDLabel("左手の目標(手首)")] public Transform leftHandTarget;
    [LDLabel("左手の目標の強さ", 0f, 1f)] public float leftHandWeight = 1f;
    [LDLabel("右手の目標(手首)")] public Transform rightHandTarget;
    [LDLabel("右手の目標の強さ", 0f, 1f)] public float rightHandWeight = 1f;
    [LDLabel("左足の目標(足首)")] public Transform leftFootTarget;
    [LDLabel("右足の目標(足首)")] public Transform rightFootTarget;
    [Tooltip("1 で地面に残します(腰はその足が届く範囲で止まる)。0 で上げた足として扱い、腰を引き止めません。")]
    [LDLabel("左足を地面に残す", 0f, 1f)] public float leftFootPlanted = 1f;
    [LDLabel("右足を地面に残す", 0f, 1f)] public float rightFootPlanted = 1f;
    [LDLabel("腰の目標")] public Transform hipsTarget;
    [LDLabel("腰の目標の強さ", 0f, 1f)] public float hipsWeight = 1f;

    [Header("体の付いてき方")]
    [Tooltip("手が腕の長さで届かない時に、背骨・肩・腰が付いてくる強さ。0 で腕だけ(今までの腕と同じ動き)。")]
    [LDLabel("手に体が付いてくる強さ", 0f, 1f)] public float reachPull = .28f;
    [Tooltip("腕の長さのこの割合より遠くへ手を伸ばすと、体が付いてき始めます。1 なら、腕が届く間は体は動きません。")]
    [LDLabel("体が付いてき始める伸び", .7f, 1f)] public float reachStart = 1f;
    [LDLabel("重さの真ん中を足の上に残す強さ", 0f, 1f)] public float balance = .3f;
    [Tooltip("首と頭のうち、首が受け持つ割合(頭の可動域が rig.json に無い時)。")]
    [LDLabel("傾きを首が受け持つ割合", 0f, 1f)] public float neckShare = .5f;
    [Tooltip("首と頭を合わせて傾けてよい角度。人は50度ほどまで傾けられますが、正面の絵は1枚なので、自然に見える所で止めます。胸の傾きはこれに含みません。")]
    [LDLabel("首の傾きの上限(度)", 0f, 45f)] public float neckMax = 22f;
    [Tooltip("首を傾けた時に頭が回る中心。0 はあごの所、1 は目の高さ。人の頭は耳の下(頭蓋骨の付け根)で回ります。小さくすると、あごが首の横へ飛び出して、首が折れて見えます。")]
    [LDLabel("頭の回る中心の高さ", 0f, 1f)] public float headUp = (float)LDRigNeck.HeadUp;
    [Tooltip("腰から胸までを合わせて横へ曲げてよい角度。人は50度ほどまで曲げられますが、正面の絵は1枚なので、大きくすると上着とスカートの間が開いて見えます。")]
    [LDLabel("背骨の横曲げの上限(度)", 0f, 30f)] public float spineMax = 12f;
    [LDLabel("背骨の硬さ", .02f, 1f)] public float stiffSpine = .15f;
    [LDLabel("腰の横の硬さ", .02f, 1f)] public float stiffHips = .15f;
    [Tooltip("小さいほど、頭や手を下げた時に腰が落ちて膝が曲がりやすくなります。")]
    [LDLabel("腰の上下の硬さ", .02f, 1f)] public float stiffHipsY = .3f;
    [LDLabel("肩の付け根の硬さ", .02f, 1f)] public float stiffClav = .08f;
    [LDLabel("体が追いつく時間(秒)", 0f, 1f)] public float bodyFollow = .12f;
    [LDLabel("体が回る速さの上限(度/秒)", 30f, 1000f)] public float bodySpeed = 240f;

    [Header("腕(LDArmIK と同じ)")]
    [LDLabel("腕が追いつく時間(秒)", 0f, .5f)] public float armFollow = .06f;
    [LDLabel("腕が回る速さの上限(度/秒)", 60f, 3000f)] public float armSpeed = 600f;
    [Tooltip("体の前へ出す時に上腕が一番短く見える割合。腕の網目が裏返らない割合が分かっている時は SetArmMinScale で腕ごとに決めます。")]
    [LDLabel("上腕が一番短く見える割合", .2f, 1f)] public float armMinScale = .5f;

    [Header("脚")]
    [Tooltip("まっすぐに近い脚で、腰が少し下がった時に、膝を曲げずに脚の縮みで受ける割合。0 だと呼吸くらいの上下でも膝が開きます。")]
    [LDLabel("脚の小さな縮み", 0f, .06f)] public float legSoft = .05f;
    [Tooltip("0 で自動(外へ。内股に描いてある時は内へ)。プラスで外へ、マイナスで内へ曲げます。")]
    [LDLabel("膝を曲げる向き", -1f, 1f)] public float kneeSide = 0f;
    [Tooltip("膝を前へ曲げた絵がある時だけ効きます。1 で真正面へ、0 で外へ。")]
    [LDLabel("膝を前へ向ける割合", 0f, 1f)] public float kneeForward = 1f;
    [Tooltip("腰を深く落とした時に、足が地面から傾いてよい角度。大きいほど深くしゃがめます。")]
    [LDLabel("足が傾いてよい角度(度)", 0f, 45f)] public float footTilt = 10f;
    [LDLabel("足が追いつく時間(秒)", 0f, .5f)] public float footFollow = .08f;

    public LDRigSolverCore Core { get; private set; }
    /// <summary>目標の中身。LDPosePlayer が先に書き、置いてある目標の Transform がその上から書く。</summary>
    public LDRigSolverGoal Goal { get; private set; }
    public LDRigSolverParams Params { get; private set; }
    public Vector2 ImageSize { get; private set; }
    readonly List<LDRigSolverPose> pose = new List<LDRigSolverPose>();
    /// <summary>今の答え(全部の骨)。LDRigSolver が動いた後(実行順 150 より後)に読む。</summary>
    public List<LDRigSolverPose> Pose() { return pose; }
    float usedNeck = float.NaN, usedMax = float.NaN, usedSpine = float.NaN, usedUp = float.NaN, usedKnee = float.NaN, usedArm = float.NaN; List<LDRigSolverBone> source;

    void OnEnable() { if (Core == null) Build(); }
    void OnDisable() { if (Core != null) { Core.Reset(); Core.Bones(pose); Apply(); } }

    /// <summary>rig.json から骨を読んで用意する。</summary>
    [ContextMenu("骨を読み直す")]
    public bool Build()
    {
        Core = null;
        if (rigJson == null) { Debug.LogWarning("LD 全身の解き: 骨の一覧(rig.json)を入れてください。", this); return false; }
        var f = JsonUtility.FromJson<LDRigSolverFile>(rigJson.text);
        if (f == null || f.schema != 1 || f.bones == null || f.image == null) { Debug.LogWarning("LD 全身の解き: rig.json の形が違います。", this); return false; }
        var bones = ToBones(f);
        // 正面の絵は、膝を横へは曲げられない(人の膝は前後にしか曲がらない)。前へ曲げた脚の絵を使う時は LDRigPlayer が範囲を決める
        foreach (var o in bones) {
            if (o.rot == null) continue; double lo = o.rot[0], hi = o.rot[1];
            if (o.name.EndsWith("LowerLeg", StringComparison.Ordinal)) hi = Math.Min(hi, KneeSideways); else if (o.name.EndsWith("UpperLeg", StringComparison.Ordinal)) { lo = Math.Max(lo, HipIn); hi = Math.Min(hi, HipOut); } else continue;
            o.rot = new[] { lo, hi };
        }
        try { Setup(bones, f.image.w, f.image.h); }
        catch (ArgumentException e) { Debug.LogWarning(e.Message, this); return false; }
        return true;
    }

    public static List<LDRigSolverBone> ToBones(LDRigSolverFile f)
    {
        var l = new List<LDRigSolverBone>();
        foreach (var b in f.bones)
        {
            if (b == null || b.head == null || b.tail == null || b.head.Length < 2 || b.tail.Length < 2) continue;
            var o = new LDRigSolverBone { name = b.name, parent = b.parent, hx = b.head[0], hy = b.head[1], tx = b.tail[0], ty = b.tail[1] };
            if (b.limits != null) { o.rot = Dbl(b.limits.rot); o.flex = Dbl(b.limits.flex); o.twist = Dbl(b.limits.twist); o.yaw = Dbl(b.limits.yaw); o.pitch = Dbl(b.limits.pitch); }
            l.Add(o);
        }
        return l;
    }
    /// <summary>正面の絵だけの脚で、膝が画面の横へずれてよい角度。ほんの少しだけ残すと、腰が下がった時に脚が棒に見えない。これより大きいとO脚に見える。</summary>
    public const double KneeSideways = 4;
    /// <summary>正面の1枚の絵で、脚を外へ・内へ動かしてよい角度。人の股関節は外転45・内転20度までだが、それより手前で脚がスカートの横から出て、体から離れて見える。</summary>
    public const double HipOut = 25, HipIn = -10;
    static double[] Dbl(float[] v) { return v != null && v.Length >= 2 ? new double[] { v[0], v[1] } : null; }

    /// <summary>骨を直接渡して用意する(rig.json を別の部品が読む時)。</summary>
    public void Setup(List<LDRigSolverBone> bones, float width, float height)
    {
        if (Params == null) Params = new LDRigSolverParams();
        ReadParams(); usedNeck = neckShare; usedMax = neckMax; usedSpine = spineMax; usedUp = headUp; usedKnee = kneeSide; usedArm = armMinScale; source = bones;
        Core = new LDRigSolverCore(bones, Params); Goal = new LDRigSolverGoal(); ImageSize = new Vector2(width, height);
        foreach (var b in bindings) if (b != null && b.pivot != null && !b.ready) { b.rest = b.pivot.localRotation; b.pos = b.pivot.localPosition; b.ready = true; }
        Core.Bones(pose);
    }

    /// <summary>腕ごとに、上腕を一番短く見せてよい割合を決める(LDArmMesh.SafeUpperScale の答えなど)。</summary>
    public void SetArmMinScale(int side, float k) { if (Core != null && Core.arms[side] != null) Core.arms[side].minScale = k; }

    void ReadParams()
    {
        var p = Params; p.limNeck = neckMax; p.limSpine = spineMax; p.headUp = headUp;
        p.reachPull = reachPull; p.reachStart = reachStart; p.balance = balance; p.neckShare = neckShare; p.stiffSpine = stiffSpine; p.stiffHips = stiffHips; p.stiffHipsY = stiffHipsY; p.stiffClav = stiffClav; p.bodyFollow = bodyFollow; p.bodySpeed = bodySpeed;
        p.armFollow = armFollow; p.armSpeed = armSpeed; p.armMinScale = armMinScale; p.legSoft = legSoft; p.kneeSide = kneeSide; p.kneeForward = kneeForward; p.footTilt = footTilt; p.footFollow = footFollow;
    }

    /// <summary>この部品の中の座標 ↔ 元絵の画素。</summary>
    public Vector2 ToImage(Vector3 world) { var p = transform.InverseTransformPoint(world); return new Vector2(p.x * pixelsPerUnit + ImageSize.x * .5f, ImageSize.y * .5f - p.y * pixelsPerUnit); }
    public Vector3 FromImage(double x, double y) { return transform.TransformPoint(new Vector3(((float)x - ImageSize.x * .5f) / pixelsPerUnit, (ImageSize.y * .5f - (float)y) / pixelsPerUnit, 0f)); }

    void Update()
    {
        if (Core == null) return;
        ReadParams();
        // 起動時に決まる項目を触った時だけ、骨を組み直す
        if (usedNeck != neckShare || usedMax != neckMax || usedSpine != spineMax || usedUp != headUp || usedKnee != kneeSide) Setup(source, ImageSize.x, ImageSize.y);
        if (usedArm != armMinScale) { usedArm = armMinScale; SetArmMinScale(0, armMinScale); SetArmMinScale(1, armMinScale); }
        ReadTargets(); AddDrive();
        Core.Step(Goal, Mathf.Min(Time.deltaTime, .1f));
        Core.Bones(pose); Apply();
    }

    float Roll(Transform t) { float a = Mathf.DeltaAngle(transform.eulerAngles.z, t.eulerAngles.z); return -a; }

    void ReadTargets()
    {
        var g = Goal; g.headPosW = 0;
        if (!posed) { g.yaw = g.pitch = g.headRoll = 0; g.headRollW = .3; g.hipsRollW = g.leanW = 0; }
        if (headTarget != null && headWeight > 0f)
        {
            var p = ToImage(headTarget.position); g.headX = p.x; g.headY = p.y; g.headPosW = headWeight;
            if (headRotation) { g.headRoll = Roll(headTarget); g.headRollW = headWeight; }
            else if (headLean > 0f) { Core.RestPoint("Head", out double hx, out _); g.headRoll += headLean * headWeight * Math.Atan2(p.x - hx, Core.U) / LDRigSolverMath.DEG; }
        }
        if (lookTarget != null && lookWeight > 0f)
        {
            Core.Segment("Head", out double ax, out double ay, out double bx, out double by); var p = ToImage(lookTarget.position); double z = Math.Max(lookDepth, .05f) * Core.U;
            g.yaw = Mathf.Lerp((float)g.yaw, (float)(Math.Atan2(p.x - .5 * (ax + bx), z) / LDRigSolverMath.DEG), lookWeight);
            g.pitch = Mathf.Lerp((float)g.pitch, (float)(Math.Atan2(p.y - .5 * (ay + by), z) / LDRigSolverMath.DEG), lookWeight);
        }
        Hand(0, leftHandTarget, leftHandWeight); Hand(1, rightHandTarget, rightHandWeight);
        Foot(0, leftFootTarget, leftFootPlanted); Foot(1, rightFootTarget, rightFootPlanted);
        if (hipsTarget != null && hipsWeight > 0f)
        {
            Core.RestPoint("Hips", out double hx, out double hy); var p = ToImage(hipsTarget.position); g.hipsDx = p.x - hx; g.hipsDy = p.y - hy; g.hipsW = hipsWeight;
        }
        else if (!posed) g.hipsW = 0;
    }
    /// <summary>カメラや録画した演技が、姿勢の上に足す分(LDFaceDrive が毎コマ入れる。度、画面の右へ傾くのが正。強さ 0 なら今までと同じ)。</summary>
    [NonSerialized] public float driveHead, driveLean, driveWeight, driveHeadWeight;
    void AddDrive()
    {
        var g = Goal; if (driveHeadWeight > 0f) { g.headRoll += driveHead; g.headRollW = Math.Max(g.headRollW, driveHeadWeight); }
        if (driveWeight <= 0f) return; if (!posed) g.lean = 0; g.lean += driveLean; g.leanW = Math.Max(g.leanW, driveWeight);
    }
    /// <summary>LDPosePlayer が姿勢を書いている間は true(腰の強さを消さない)。</summary>
    [NonSerialized] public bool posed;

    void Hand(int i, Transform t, float w)
    {
        var h = Goal.hands[i];
        if (t == null || w <= 0f) { if (!posed) { h.kind = 0; h.contact = h.turn = 0; h.blend = 1; } return; }
        var a = Core.arms[i]; if (a == null) return;
        var p = ToImage(t.position); h.kind = 1; h.x = p.x; h.y = p.y; h.contact = 0; h.turn = 0; h.blend = w; h.mix = false;
        h.fromX = Core.m[i] * a.Wx; h.fromY = a.Wy;   // 強さが 1 より小さい時は、ふだんの手首の位置との間
    }

    void Foot(int i, Transform t, float planted)
    {
        var f = Goal.feet[i]; if (t == null && posed) { f.planted *= planted; return; }   // 姿勢(ダンスなど)が置いた足
        f.planted = planted; f.dx = f.dy = f.tilt = 0;
        if (t == null || Core.legs[i] == null) return;
        var p = ToImage(t.position); f.dx = p.x - Core.m[i] * Core.legs[i].Ax; f.dy = p.y - Core.legs[i].Ay; f.tilt = Roll(t);
    }

    void Apply()
    {
        if (bindings == null) return;
        foreach (var b in bindings)
        {
            if (b == null || b.pivot == null || !b.ready) continue;
            for (int i = 0; i < pose.Count; i++) if (pose[i].name == b.bone)
            {
                b.pivot.localRotation = b.rest * Quaternion.AngleAxis(-(float)pose[i].turn, Vector3.forward);
                if (b.bone == "Hips") { Core.HipsOffset(out double dx, out double dy); b.pivot.localPosition = b.pos + new Vector3((float)dx / pixelsPerUnit, -(float)dy / pixelsPerUnit, 0f); }
                break;
            }
        }
    }
}
