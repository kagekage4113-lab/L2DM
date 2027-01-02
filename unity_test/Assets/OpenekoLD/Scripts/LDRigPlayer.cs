// 全身を1つのリグとして動かす。rig.json(LDRigAsset) → 全身の解き(LDRigSolver) → 腕(LDArmIK・LDArmMesh)と脚・首・背骨(LDRigChain)。
//   LD で組み立てたアバター(Avatar_LD)に、LDRigSolver・LDPosePlayer と一緒に付けるだけでよい(メニュー LD > 16 全身リグ)。
//   再生中だけ働く。始まった時に、体の部品の並びへ「骨」の入れ物をはさみ、体と首の絵を網目に替える。シーンの中身は書き換えない。
//   「全身リグを使う」を切ると、入れ物と網目をすべて外し、切る前の部品・動き(LDArmIK・OpenekoNeck・胸の揺れ)へそのまま戻す。
// 動かし方(どのキャラも同じ。キャラ名や部品の形で分ける処理は無い):
//   体(脚までが1枚の絵): 1枚の網目のまま、背骨はしなり、股関節・膝・足首は突き合わせで曲げる。腕が体の絵に入っているキャラでは、腕は胸と一緒に動くだけ。
//     分けた脚の絵(rig.legs の legs.json)があれば、脚が動いている間だけ「脚を除いた体 + 左右の脚」に替える。服と脚が1枚の絵でも、服や手が引っぱられない。
//   首: 首と頭のしなり。首の縁は襟に留める(LDRigCollar)。頭の部品は頭の骨、スカートなどは rig.json の「結び付く骨」に付いて動く。
//   腕: 解きの目標を LDArmIK.SolveCanon へ渡す。描く順・手の絵の入れ替え・奥行きは LDArmIK・LDHandSwitch のまま。腕の絵が分かれていないキャラの腕は止めておく。
//   顔の向き: LDRigFaceHook の受け手へ渡す(今は OpenekoHeadTurn)。
// 感情: SetEmotion("think") で、同じ名前の姿勢(LDPosePlayer)と表情(LDFace)が一緒に変わる。
// 実行順: 目標・姿勢 120 → 解き 150 → ここ 180 → 手の入れ替え 195 → 腕の網目 200。体と首の網目は LateUpdate の 180(OpenekoMotion・胸の揺れの後)。
using System;
using System.Collections.Generic;
using UnityEngine;
using Openeko;
using OpenekoLD;

[DefaultExecutionOrder(180)]
[DisallowMultipleComponent]
public sealed class LDRigPlayer : MonoBehaviour
{
    [Serializable]
    public class EmotionFace
    {
        [Tooltip("SetEmotion に渡す名前。姿勢の「別の呼び名」と同じ名前にすると、姿勢と表情が一緒に変わります。")]
        [LDLabel("感情の名前")] public string emotion = "";
        [LDLabel("表情(LDFace)")] public LDFace.Expression expression = LDFace.Expression.Normal;
        [Tooltip("手の絵の名前(think・open・fist など)。空、またはその名前の絵が無い時は、手は今までどおり自動です。")]
        [LDLabel("右手の形(骨の名前が Right の側)")] public string rightHand = "";
        [LDLabel("左手の形(骨の名前が Left の側)")] public string leftHand = "";
        public EmotionFace() { }
        public EmotionFace(string emotion, LDFace.Expression expression, string rightHand = "", string leftHand = "") { this.emotion = emotion; this.expression = expression; this.rightHand = rightHand; this.leftHand = leftHand; }
    }

    [Tooltip("オフにすると、全身リグを付ける前の動き(腕だけの IK・首・胸の揺れ)にそのまま戻ります。再生中に切り替えて見比べられます。")]
    [LDLabel("全身リグを使う")] public bool useRig = true;

    [Header("骨と素材")]
    [Tooltip("メニュー LD > 16 全身リグ > rig.json を読み込む で作った物。空なら下の rig.json を直接読みます。")]
    [LDLabel("骨と素材の一覧(LDRig_名前)")] public LDRigAsset rig;
    [LDLabel("rig.json(上が空の時)")] public TextAsset rigJson;
    [LDLabel("全身の解き(空なら同じ物から)")] public LDRigSolver solver;
    [LDLabel("姿勢(空なら同じ物から)")] public LDPosePlayer poses;

    [Header("体と首の網目")]
    [Tooltip("体の絵を網目にして、背骨・股関節・膝・足首で曲げます。オフなら体の絵は腰と一緒に動くだけです。")]
    [LDLabel("体と脚を曲げる")] public bool bendBody = true;
    [Tooltip("スカートなど、脚の手前にある服の横から脚がはみ出さない所で、脚を開く角度を止めます(深くしゃがむ所も浅くなります)。")]
    [LDLabel("脚を服の横からはみ出させない")] public bool keepCovered = true;
    [Tooltip("首の絵を網目にして、襟の所から頭の付け根まで1本の弧でしならせます。オフなら首の絵は胸と一緒に動くだけです。")]
    [LDLabel("首を曲げる")] public bool bendNeck = true;
    [Tooltip("首を傾けた時に、首の縁を襟に付けたまま伸ばして、襟と首の間のすき間を埋めます。0 で埋めません。")]
    [LDLabel("襟のすき間を埋める", 0f, 1f)] public float collar = 1f;
    [Tooltip("網目の1マスの大きさ(絵の px)。小さいほどなめらかで重くなります。変えると作り直します。")]
    [LDLabel("網目の細かさ(px)", 3f, 32f)] public int step = 6;
    [Tooltip("体を横へ曲げた時に、別の絵になっているスカートの帯も一緒に傾ける割合。上着とスカートの間が開くのを防ぎます。0 で傾けません。")]
    [LDLabel("スカートが体の傾きに付いてくる割合", 0f, 1f)] public float waistFollow = .5f;
    [Tooltip("腕が別の絵のキャラで、肩の付け根が動いた時に、体の絵の肩のまわりも一緒に動かす強さ。0 で動かしません。")]
    [LDLabel("肩のまわりが腕に付いてくる強さ", 0f, 1f)] public float shoulderFollow = 1f;
    [Tooltip("腕を上げた絵(A03、rig.json の shoulderAbd= の絵)が無い腕を、外へ上げてよい上限(度)。これより上は、1枚の絵では肩の付け根が細く見えて体から離れるので止めます。腕を上げた絵がある腕は rig.json の上限まで。")]
    [LDLabel("腕を上げた絵が無い時の上げる上限(度)", 30f, 100f)] public float armRaiseMaxNoSwap = 80f;
    [Tooltip("腕が体と1枚の絵で、ひじから先だけが別の絵のキャラは、ダンスなどで腕を上げる動きの時に、ひじから先だけを外へしならせて振ります。その割合。0 で振りません。")]
    [LDLabel("ひじから先だけの腕を振る割合", 0f, 1f)] public float foreSwing = .4f;
    [Tooltip("これより大きく振ると、ひじの所が細く折れて見えます。")]
    [LDLabel("ひじから先だけの腕を振る上限(度)", 0f, 45f)] public float foreSwingMax = 25f;
    [Tooltip("膝を前へ曲げた脚の絵(L12、rig.json の kneeFlex= の絵)が無い脚の、膝が画面の横へずれてよい上限(度)。人の膝は前後にしか曲がらないので、正面の絵では横へほとんど動きません。大きくすると、ひし形の脚・がに股になります(腰を落とせる深さもここで決まります)。絵がある脚は rig.json の上限まで。")]
    [LDLabel("膝を前へ曲げた絵が無い時の膝の上限(度)", 0f, 140f)] public float kneeMaxNoSwap = (float)LDRigSolver.KneeSideways;
    [Tooltip("脚を横へ開いてよい角度。人の股関節は45度ほどまで開きますが、正面の1枚の絵では、それより手前で脚がスカートの横から出て、体から離れて見えます。")]
    [LDLabel("脚を横へ開く上限(度)", 0f, 45f)] public float legOpenMax = (float)LDRigSolver.HipOut;
    [Tooltip("体の胸・肩の揺れ(OpenekoSoftBody)を、全身リグの網目にも足します。")]
    [LDLabel("胸と肩の揺れも足す")] public bool softMotion = true;

    [Header("分けた脚の絵(無くても動きます)")]
    [Tooltip("python -m rig.legs <キャラ> --unity <プロジェクト> で作った物。服と脚が1枚の絵のキャラでも、脚を開いた時に服や手が引っぱられなくなります。脚が動いている間だけ使います。")]
    [LDLabel("分けた脚の絵を使う")] public bool useLegArt = true;
    [LDLabel("脚の一覧(legs.json)")] public TextAsset legsJson;
    [LDLabel("画面の左の脚の絵(leg_L)")] public Texture2D legL;
    [LDLabel("画面の右の脚の絵(leg_R)")] public Texture2D legR;
    [LDLabel("脚を除いた体の絵(body_rest)")] public Texture2D bodyRest;

    [Header("感情")]
    [Tooltip("SetEmotion(\"think\") で、同じ名前の姿勢と、この一覧の表情・手の形が一緒に変わります。どの感情にどれを当てるかは仮です。")]
    [LDLabel("感情ごとの表情")] public EmotionFace[] emotions = DefaultEmotions();
    [LDLabel("始まる時の感情(空なら何もしない)")] public string startEmotion = "";

    [Header("試す")]
    [Tooltip("再生中に、頭・手・腰・足をマウスでつかんで動かします。離すとその場に残ります。")]
    [LDLabel("マウスでつかんで動かす")] public bool mouse = true;
    [Tooltip("つかめる丸の大きさ(胴の長さが 1)。")]
    [LDLabel("つかめる大きさ", .02f, .5f)] public float grabRadius = .14f;
    [LDLabel("姿勢のボタンを画面に出す")] public bool showButtons;
    [LDLabel("元に戻すキー")] public KeyCode resetKey = KeyCode.R;
    [LDLabel("カメラ(空ならメインカメラ)")] public Camera cam;

    static EmotionFace[] DefaultEmotions()
    {
        return new[]
        {
            new EmotionFace("think", LDFace.Expression.Sad, "think"), new EmotionFace("angry", LDFace.Expression.Angry), new EmotionFace("proud", LDFace.Expression.Smile),
            new EmotionFace("joy", LDFace.Expression.Joy, "open", "open"), new EmotionFace("sorrow", LDFace.Expression.Sad), new EmotionFace("shame", LDFace.Expression.Smile), new EmotionFace("wave", LDFace.Expression.Smile, "open"), new EmotionFace("dance", LDFace.Expression.Joy),
        };
    }

    // ---------------------------------------------------------------- 外から使う
    /// <summary>全身リグが今動いているか。</summary>
    public bool Running { get { return on; } }
    /// <summary>足先が絵に無い(脚が絵の下で切れている)キャラか。</summary>
    public bool FeetCut { get { return core != null && (core.legs[0] == null || core.legs[0].locked) && (core.legs[1] == null || core.legs[1].locked); } }
    /// <summary>動かせなかった時の理由・止めてある所(日本語)。</summary>
    public string Status { get; private set; } = "";
    /// <summary>骨の集まり(rig.json。腕の支点はシーンの腕に合わせた物)。</summary>
    public LDRigSkeleton Skeleton { get { return sk; } }
    /// <summary>体の網目(確かめ用。曲げていない時は null)。</summary>
    public LDRigBodyShape Body { get { return layers.Count > 0 ? layers[0].shape : null; } }

    /// <summary>オン: 表情を LDActor.SetExpression で別に選んでいるので、感情や姿勢が変わっても表情(LDFace)は触らない。</summary>
    [NonSerialized] public bool keepExpression;
    /// <summary>録画した演技の名前なら、それを再生して true を返す(LDActor が入れる)。</summary>
    [NonSerialized] public Func<string, bool> playRecorded;

    /// <summary>感情の名前で、姿勢と表情を一緒に変える(例: "think"・"joy"・"悩む")。知らない名前・空・"natural" なら、ふだんへ戻す。同じ名前の姿勢があれば true。</summary>
    public bool SetEmotion(string emotion)
    {
        if (playRecorded != null && playRecorded(emotion)) return true;
        // OpenekoEmotion(眉・耳・視線など)が付いているキャラでは、そちらにも同じ名前を渡す。姿勢は LDPosePlayer がその感情を見て変えることもある
        if (openekoEmotion != null) openekoEmotion.SetEmotion(string.IsNullOrEmpty(emotion) ? "natural" : emotion);
        var p = poses != null ? poses.Find(emotion) : null;
        if (on && poses != null) { if (p != null) poses.Play(emotion); else poses.Release(); }
        EmotionFace f = null;
        if (emotions != null) foreach (var e in emotions) if (e != null && !string.IsNullOrEmpty(e.emotion) && (Same(e.emotion, emotion) || (p != null && p.Matches(e.emotion)))) { f = e; break; }
        if (f == null && p != null && Enum.TryParse(p.face, true, out LDFace.Expression x)) f = new EmotionFace(emotion, x);
        Face(f, p); return p != null;
    }
    static bool Same(string a, string b) { return string.Equals((a ?? "").Trim(), (b ?? "").Trim(), StringComparison.OrdinalIgnoreCase); }

    /// <summary>一度外して元の並びへ戻し、次のフレームで入り直す。部品の並びや絵を替える部品(LDArm3D)が、替える前に呼ぶ。</summary>
    public void Restart() { if (on) Exit(); failed = false; }

    // ---------------------------------------------------------------- 中身
    sealed class Wrap { public Transform node, parent; public int bone, parentBone; public bool waist; public LDRigPlane T, inv; }   // waist: 腰に巻いた服(スカート)。背骨の曲がりにも少し付いて傾く
    sealed class Moved { public Transform t, parent; public int index; }
    sealed class Layer { public LDRigBodyShape shape; public SpriteRenderer src; public GameObject go; public Mesh mesh; public Material mat; public Texture2D tex; public Vector3[] rest, verts; public float[] x, y, ox, oy, u, v; public float lxx, lxy, lyx, lyy; public float[][] shoulderW; public int when; public Renderer mr; public int[][] near; public Vector3[] show; public bool hadPull; }   // when: 0 = いつも、1 = 脚が止まっている時だけ、2 = 脚が動いている時だけ
    sealed class Arm { public LDArmIK ik; public LDHandSwitch hand; public LDArmMesh mesh; public int side; public double ox, oy, xx, xy, yx, yy; public bool mouse; public float flex, ext, abd, add; public string fixedHand, faceHand; public float lastTurn; public LDFingers fingers; }
    struct Shown { public Renderer r; public bool on; }

    bool on, captured, failed, fresh; int builtKey;
    int BuildKey { get { return step * 4 + (bendBody ? 1 : 0) + (bendNeck ? 2 : 0) + (keepCovered ? 100000 : 0) + (useLegArt ? 200000 : 0); } }
    LDRigAsset loaded; LDRigSkeleton sk; LDRigSolverCore core; readonly Dictionary<string, int> boneOf = new Dictionary<string, int>();
    float[] rot, scale, jx, jy, tx, ty, world; double hipX, hipY; LDRigPlane[] D;
    readonly HashSet<Transform> bentParts = new HashSet<Transform>();   // 体と同じしなりで曲げている絵(置き場所は腰に付ける)
    readonly List<Wrap> wraps = new List<Wrap>(); readonly List<Moved> moved = new List<Moved>(); readonly List<Layer> layers = new List<Layer>(); readonly List<Shown> hidden = new List<Shown>();
    sealed class Fore { public Layer l; public int side; public float[] ax = new float[2]; public float ex, ey, len, turn; }   // ひじから先だけの絵。ex,ey: 切り口の真ん中、ax: 手の方、len: しなる長さ、turn: 今の角度(外がプラス、ラジアン)
    readonly List<Fore> fores = new List<Fore>(); string armNote = "";
    readonly Arm[] arms = new Arm[2]; readonly bool[] legFree = new bool[2];
    Transform bodyPivot, headPivot, neckPivot; Vector3 bodyPos, headPos; Quaternion bodyRot = Quaternion.identity, headRot = Quaternion.identity;
    OpenekoMotion motion; OpenekoNeck neckBefore; OpenekoSoftBody soft; Mesh softMesh; readonly List<Vector3> softVerts = new List<Vector3>(); Vector3[] softRest; int softN;
    readonly List<LDShadow> shadows = new List<LDShadow>(); readonly List<bool> shadowShow = new List<bool>();
    readonly List<UnityEngine.Object> madeSprites = new List<UnityEngine.Object>(); LDRigLegArt art; bool legsOn;
    float[] collarL, collarR; float lastCollar;
    /// <summary>絵から測った襟(首の真ん中 x・首の太さの半分・左右の襟の上端 y・左右の首の縁 x、元絵の画素。測れない時は null。確かめ用)。</summary>
    public float[] CollarMeasured { get; private set; }
    float[] neck, chin; Layer neckLayer; float[] lastBody, lastNeck;   // neck: 首の付け根・頭の回る中心・頭の支点(元絵の画素)
    ILDRigFaceTurn face; LDFace ldFace; OpenekoEmotion openekoEmotion; bool faceSet, poseWasOn;
    LDPoke poke; bool pokeOn, pokeHeld;
    static readonly string[] HandleBones = { "Head", "Hips", "LeftHand", "RightHand", "LeftFoot", "RightFoot" };
    readonly Transform[] handles = new Transform[6]; readonly bool[] used = new bool[6]; int drag = -1; Vector3 grab;

    bool quitting;
    void OnApplicationQuit() { quitting = true; }
    void OnEnable() { failed = false; }

    void OnDisable()
    {
        // この部品だけを止めた時は、すぐに元へ戻す。物ごと消える・隠れる時は親子を変えられないので、そのままにする(次に出た時に続きから動く)
        if (on && !quitting && gameObject.activeInHierarchy) Exit();
    }

    void OnDestroy() { if (quitting) return; foreach (var l in layers) Kill(l); if (neckLayer != null) Kill(neckLayer); if (loaded != null && loaded != rig) Destroy(loaded); }

    // 動き始める前(OpenekoMotion が体を動かす前)の支点の位置を一度だけ覚える。元絵の画素と部品の位置を結ぶのに使う
    void Capture()
    {
        captured = true;
        if (solver == null) solver = GetComponent<LDRigSolver>(); if (poses == null) poses = GetComponent<LDPosePlayer>();
        motion = GetComponentInChildren<OpenekoMotion>(true); ldFace = GetComponentInChildren<LDFace>(true); openekoEmotion = GetComponentInChildren<OpenekoEmotion>(true); poke = GetComponentInChildren<LDPoke>(true);
        bodyPivot = motion != null && motion.bodyPivot != null ? motion.bodyPivot : Deep(transform, "BodyPivot"); headPivot = motion != null && motion.headPivot != null ? motion.headPivot : Deep(transform, "HeadPivot");
        if (bodyPivot == null) bodyPivot = transform;                      // 支点の無い組み立て(腕だけの試作など)
        if (headPivot != null) { neckPivot = headPivot.parent; headPos = headPivot.localPosition; headRot = headPivot.localRotation; }
        bodyPos = bodyPivot.localPosition; bodyRot = bodyPivot.localRotation;
    }

    void Update()
    {
        if (!captured) Capture();
        if (on && builtKey != BuildKey) Exit();   // 網目の作り方が変わった: 作り直す
        if (useRig && !on && !failed) Enter(); else if (!useRig && on) Exit();
        if (!useRig) { failed = false; Idle(); }
        if (!on) return;
        if (fresh) { fresh = false; if (!string.IsNullOrEmpty(startEmotion)) SetEmotion(startEmotion); return; }   // 解きは次のフレームから動く
        if (core != solver.Core) { if (solver.Core == null) return; core = solver.Core; HeadPoint(); lastNeck = null; Limits(); }
        ReadPose(); MoveBones(); AimFore(Time.deltaTime); Hands(); Eyes();
        for (int i = 0; i < 2; i++) if (arms[i] != null) Drive(arms[i], Time.deltaTime);
        if (face != null) face.SetFaceAngle(FaceAngle(true), FaceAngle(false));
        if (faceSet && poses != null) { if (poses.Current != null) poseWasOn = true; else if (poseWasOn) Face(null, null); }   // 姿勢が自分で終わったら、表情も戻す
        Handles();
    }

    // 使っていない間は、解きも姿勢も止めておく
    void Idle() { if (solver != null && solver.enabled) solver.enabled = false; if (poses != null && poses.enabled) poses.enabled = false; }

    void LateUpdate()
    {
        if (!on || fresh) return;
        for (int i = 0; i < 2; i++)
        {
            // 手首の返し: LDHandSwitch が決めた分(腕組み)に、姿勢の分を足す
            var a = arms[i]; if (a == null || core.arms[a.side] == null) continue;
            float s = (float)core.arms[a.side].turn; if (s == 0f && a.lastTurn == 0f) continue;
            bool sw = a.hand != null && a.hand.isActiveAndEnabled; a.ik.SetHandTurn((sw ? a.hand.TurnDegrees * Mathf.Deg2Rad : 0f) + (sw && a.hand.Crossed ? 0f : s)); a.lastTurn = s;
        }
        DrawBody(); DrawNeck();
    }

    // ---------------------------------------------------------------- 始める
    bool Fail(string why) { failed = true; Status = why; Debug.LogWarning("LD 全身リグ: " + why, this); return false; }

    bool Enter()
    {
        if (solver == null) return Fail("全身の解き(LDRigSolver)を同じ物に付けてください。");
        var r = rig;
        if (r == null)
        {
            if (rigJson == null) return Fail("骨と素材の一覧(LDRig_名前)か rig.json を入れてください。");
            if (loaded == null) loaded = ScriptableObject.CreateInstance<LDRigAsset>();
            try { loaded.pixelsPerUnit = 100f; loaded.Read(rigJson.text); } catch (Exception e) { return Fail("rig.json を読めません。" + e.Message); }
            r = loaded;
        }
        if (r.width <= 0 || r.height <= 0 || r.bones == null || r.bones.Length == 0) return Fail("rig.json に骨がありません(立ち絵がまだ無いキャラです)。");
        solver.pixelsPerUnit = r.pixelsPerUnit; imageW = r.width; imageH = r.height; ppu = r.pixelsPerUnit;

        // ---- 場面の部品を調べる
        var body = PartWith(r, "Chest", "Hips"); SpriteRenderer bodySr = body != null ? FindSprite(body.id) : null;
        if (bodySr == null) return Fail("体の絵(" + (body != null ? body.id : "Hips と Chest のある部品") + ")が場面にありません。");
        var toPx = PxOf(bodySr.transform.parent); if (!Fits(bodySr, body, toPx, out string off)) return Fail("場面の体の絵の位置が rig.json と合いません(" + off + ")。rig.json を作り直すか、組み立て直してください。");
        FindArms(r); var inBody = new HashSet<string>(body.bones);
        string note = ""; for (int s = 0; s < 2; s++) { legFree[s] = inBody.Contains(Side(s) + "UpperLeg"); if (arms[s] == null && r.Bone(Side(s) + "UpperArm") != null) note += (note == "" ? "" : "、") + (s == 0 ? "左腕" : "右腕"); }
        Status = armNote = note == "" ? "" : note + "は体と分かれた絵が無いので、胸と一緒に動くだけです。";

        // ---- 骨。腕は、今の腕の支点をそのまま使う
        var list = new List<LDRigSolverBone>(); var bones = new List<LDRigBone>();
        foreach (var b in r.bones)
        {
            var o = new LDRigSolverBone { name = b.name, parent = b.parent, hx = b.head.x, hy = b.head.y, tx = b.tail.x, ty = b.tail.y, rot = Range(b, "rot"), flex = Range(b, "flex"), twist = Range(b, "twist"), yaw = Range(b, "yaw"), pitch = Range(b, "pitch") };
            Adjust(o, r); list.Add(o);
            bones.Add(new LDRigBone { name = b.name, parent = b.parent, headX = (float)o.hx, headY = (float)o.hy, tailX = b.tail.x, tailY = b.tail.y, width = b.width, estimated = b.estimated, confidence = b.confidence, rotMin = o.rot != null ? (float)o.rot[0] : 0f, rotMax = o.rot != null ? (float)o.rot[1] : 0f, flip = b.flip });
        }
        FaceRange(list);
        art = ReadLegArt(bodySr); if (keepCovered) { Cover(r, body, bodySr, list); if (art != null) ArtLimits(list); }
        // 骨を渡してから動かす(先に動かすと、解きが自分で rig.json を探す)
        try { sk = new LDRigSkeleton(bones); solver.Setup(list, r.width, r.height); solver.enabled = true; if (poses != null) poses.enabled = true; } catch (ArgumentException e) { return Fail(e.Message); }
        core = solver.Core; int n = sk.bones.Length;
        // 頭の回る中心は解きに合わせる(頭蓋骨の付け根)。あごの点は襟を測る時に使う
        int hb = sk.Index("Head"); chin = new[] { sk.bones[hb].headX, sk.bones[hb].headY }; HeadPoint();
        rot = new float[n]; scale = new float[n]; jx = new float[n]; jy = new float[n]; tx = new float[n]; ty = new float[n]; world = new float[n]; D = new LDRigPlane[n];
        for (int i = 0; i < n; i++) { scale[i] = 1f; D[i] = LDRigPlane.Identity; }
        boneOf.Clear(); for (int i = 0; i < n; i++) boneOf[sk.bones[i].name] = i;

        // ---- 腕の入れ物の座標(動かす前に測る)→ 体と首の網目 → 骨の入れ物をはさむ
        headTop = int.MinValue; foreach (var q in r.parts) if (q.bone == "Head") { var hs = FindSprite(q.id); if (hs != null) headTop = Math.Max(headTop, hs.sortingOrder); }
        for (int s = 0; s < 2; s++) if (arms[s] != null) { Hold(arms[s]); Fingers(arms[s], r); }
        Limits(); builtKey = BuildKey; on = true; fresh = true;
        if (bendBody) BuildBody(r, body, bodySr);
        BuildNeck(r);
        Attach(r, bodySr);
        ReadSoft(bodySr);
        face = LDRigFaceHook.Find(this);
        lastBody = null; lastNeck = null; DrawBody(); DrawNeck();
        return true;
    }

    static bool HasVariant(LDRigAsset r, string bone, string key)
    {
        foreach (var p in r.parts) if (Array.IndexOf(p.bones, bone) >= 0) foreach (var v in p.variants) if (v.key.IndexOf(key, StringComparison.OrdinalIgnoreCase) >= 0) return true;
        return false;
    }

    static bool HasRaiseSwap(LDRigAsset r, string upperArm)
    {
        foreach (var p in r.parts) if (Array.IndexOf(p.bones, upperArm) >= 0) foreach (var v in p.variants) if (v.key.IndexOf("shoulderAbd=", StringComparison.Ordinal) >= 0 || v.key.IndexOf("ShoulderAbd=", StringComparison.Ordinal) >= 0) return true;
        return false;
    }

    // 向き別の絵で回す顔(LDFaceTurn)がある時は、頭の向きの可動域を、その絵で回せる所まで広げる(rig.json の値は、絵が入る前の 0 のことがある)
    void FaceRange(List<LDRigSolverBone> list)
    {
        var ft = GetComponentInChildren<LDFaceTurn>(true); if (ft == null || !ft.enabled || ft.json == null) return;
        Vector2 rx = ft.RangeX, ry = ft.RangeY;
        foreach (var o in list)
        {
            if (o.name != "Head") continue;
            if (rx.y - rx.x > 0f) o.yaw = new double[] { rx.x, rx.y };
            if (ry.y - ry.x > 0f) o.pitch = new double[] { -ry.y, -ry.x };   // 解きの pitch は下が正、LDFaceTurn の angleY は上が正
        }
    }

    int imageW, imageH; float ppu = 100f;
    static string Side(int s) { return s == 0 ? "Left" : "Right"; }
    static double[] Range(LDRigDataBone b, string ch) { foreach (var q in b.ranges) if (q.channel == ch) return new double[] { q.min, q.max }; return null; }
    static LDRigDataPart PartWith(LDRigAsset r, string a, string b) { foreach (var p in r.parts) if (Array.IndexOf(p.bones, a) >= 0 && Array.IndexOf(p.bones, b) >= 0) return p; return null; }
    static bool ArmBone(string n) { return n.EndsWith("Arm", StringComparison.Ordinal) || n.EndsWith("Hand", StringComparison.Ordinal); }

    // 解きに渡す骨を、今ある素材に合わせる: 分かれた腕があれば支点をそれに合わせ、無い腕と、絵の無い脚は動かさない
    void Adjust(LDRigSolverBone b, LDRigAsset r)
    {
        for (int s = 0; s < 2; s++)
        {
            if (!b.name.StartsWith(Side(s), StringComparison.Ordinal)) continue;
            var a = arms[s];
            if (ArmBone(b.name))
            {
                if (a == null) { b.rot = new double[] { 0, 0 }; b.flex = b.twist = b.yaw = b.pitch = null; continue; }
                var t = b.name.EndsWith("UpperArm", StringComparison.Ordinal) ? a.ik.shoulder : b.name.EndsWith("LowerArm", StringComparison.Ordinal) ? a.ik.elbow : a.ik.wrist;
                Px(t, out b.hx, out b.hy);
                // 描かれた肘の反り: 今の腕(LDArmIK)が許している所までは反らせておく
                if (b.name.EndsWith("LowerArm", StringComparison.Ordinal) && b.rot != null && b.rot[0] != b.rot[1]) b.rot = new[] { Math.Min(b.rot[0], -a.ik.extensionMaxDegrees), b.rot[1] };
                // 腕を上げた絵が無い腕は、肩の付け根が細く見えない所まで
                if (b.name.EndsWith("UpperArm", StringComparison.Ordinal) && b.rot != null && b.rot[1] > armRaiseMaxNoSwap && !HasRaiseSwap(r, b.name)) b.rot = new[] { b.rot[0], Math.Max(b.rot[0], (double)armRaiseMaxNoSwap) };
            }
            else if (!legFree[s] && (b.name.EndsWith("Leg", StringComparison.Ordinal) || b.name.EndsWith("Foot", StringComparison.Ordinal))) { b.rot = new double[] { 0, 0 }; b.flex = null; }
            else if (b.name.EndsWith("UpperLeg", StringComparison.Ordinal) && b.rot != null) b.rot = new[] { Math.Max(b.rot[0], LDRigSolver.HipIn), Math.Max(0, Math.Min(b.rot[1], legOpenMax)) };
            else if (b.name.EndsWith("LowerLeg", StringComparison.Ordinal) && b.rot != null && b.rot[1] > kneeMaxNoSwap && !HasVariant(r, b.name, "kneeFlex="))
                b.rot = new[] { b.rot[0], Math.Max(b.rot[0], (double)kneeMaxNoSwap) };   // 前へ曲げた脚の絵が無い脚は、自然に見える所まで
        }
    }

    // ---- 座標: 部品の中の座標(動き始める前の並び)→ アバターの中 → 元絵の画素
    LDRigPlane Local(Transform t)
    {
        Vector3 p = t.localPosition; Quaternion q = t.localRotation; if (t == bodyPivot) { p = bodyPos; q = bodyRot; } else if (t == headPivot) { p = headPos; q = headRot; }
        double s = 2.0 * q.z * q.w, c = 1.0 - 2.0 * q.z * q.z; var k = t.localScale; return new LDRigPlane(c * k.x, -s * k.y, s * k.x, c * k.y, p.x, p.y);
    }
    LDRigPlane PxOf(Transform t)
    {
        var m = LDRigPlane.Identity; for (; t != null && t != transform; t = t.parent) if (!IsWrap(t)) m = Local(t) * m;
        return new LDRigPlane(ppu, 0, 0, -ppu, imageW * .5, imageH * .5) * m;
    }
    bool IsWrap(Transform t) { foreach (var w in wraps) if (w.node == t) return true; return false; }
    void Px(Transform t, out double x, out double y) { PxOf(t.parent).Map(t.localPosition.x, t.localPosition.y, out x, out y); }

    static Transform Deep(Transform t, string n) { if (t.name == n) return t; for (int i = 0; i < t.childCount; i++) { var r = Deep(t.GetChild(i), n); if (r != null) return r; } return null; }
    SpriteRenderer FindSprite(string n) { foreach (var s in GetComponentsInChildren<SpriteRenderer>(true)) if (s.name == n && s.sprite != null) return s; return null; }

    bool Fits(SpriteRenderer s, LDRigDataPart p, LDRigPlane px, out string off)
    {
        off = ""; var v = p.Find("front"); if (v == null) return true;
        var sp = s.sprite; var m = px * Local(s.transform); float fx = s.flipX ? -1f : 1f; m.Map(fx * (sp.rect.width * .5f - sp.pivot.x) / sp.pixelsPerUnit, (sp.rect.height * .5f - sp.pivot.y) / sp.pixelsPerUnit, out double cx, out double cy);
        double dx = cx - (v.position.x + v.size.x * .5), dy = cy - (v.position.y + v.size.y * .5), d = Math.Sqrt(dx * dx + dy * dy);
        if (d <= Math.Max(3.0, .004 * imageH)) return true;
        off = "ずれ " + d.ToString("F0") + "px"; return false;
    }

    // ---- 腕
    void FindArms(LDRigAsset r)
    {
        arms[0] = arms[1] = null; var all = GetComponentsInChildren<LDArmIK>(true); var L = r.Bone("LeftUpperArm"); var R = r.Bone("RightUpperArm");
        foreach (var ik in all)
        {
            if (ik == null || !ik.isActiveAndEnabled || ik.shoulder == null || ik.elbow == null || ik.wrist == null) continue;
            Px(ik.shoulder, out double x, out _); double dl = L != null ? Math.Abs(L.head.x - x) : 1e9, dr = R != null ? Math.Abs(R.head.x - x) : 1e9; if (L == null && R == null) continue;
            int s = dl <= dr ? 0 : 1; if (arms[s] != null) continue;
            var a = arms[s] = new Arm { ik = ik, side = s, hand = null, mesh = null };
            foreach (var h in GetComponentsInChildren<LDHandSwitch>(true)) if (h.arm == ik) a.hand = h;
            foreach (var m in GetComponentsInChildren<LDArmMesh>(true)) if (m.shoulder == ik.shoulder) a.mesh = m;
        }
    }

    int headTop = int.MinValue;   // 頭に付いた絵(髪飾り・帽子も)の、いちばん手前の描く順
    // 腕の IK の設定を預かり、元絵の画素 → そろえた座標(LDArmIK の計算の座標)の変換を測る
    void Hold(Arm a)
    {
        var ik = a.ik; a.mouse = ik.mouse; a.flex = ik.flexMaxDegrees; a.ext = ik.extensionMaxDegrees; a.abd = ik.abductionMaxDegrees; a.add = ik.adductionMaxDegrees; a.fixedHand = a.hand != null ? a.hand.fixedHand : ""; a.lastTurn = 0f;
        ik.ResetPose(); ik.mouse = false; if (ik.frontOfHair && headTop != int.MinValue) ik.FrontOver(headTop);
        var root = ik.shoulder.parent; var inv = PxOf(root).Inverse; float sd = ik.side == 0f ? 1f : ik.side;
        inv.Map(0, 0, out double x0, out double y0); a.ox = sd * x0; a.oy = -y0; a.xx = sd * inv.a; a.xy = -inv.c; a.yx = sd * inv.b; a.yy = -inv.d;
    }

    // 可動域と、上腕を一番短く見せてよい割合を、解きと腕の IK でそろえる
    void Limits()
    {
        for (int s = 0; s < 2; s++)
        {
            var a = arms[s]; if (a == null || core.arms[s] == null) continue;
            var g = core.arms[s].Range; var ik = a.ik; ik.adductionMaxDegrees = (float)g[0]; ik.abductionMaxDegrees = (float)g[1]; ik.extensionMaxDegrees = (float)g[2]; ik.flexMaxDegrees = (float)g[3];
            float km = Mathf.Clamp(ik.depthMinScale, .05f, 1f);
            if (km < 1f && a.mesh != null && a.mesh.Built)
            {
                // LDArmIK が自分の下限を決める時と同じ姿勢の組で測る(同じ答えになる)
                float FS = ik.flexSign < 0f ? -1f : 1f, AS = ik.abductionSign < 0f ? -1f : 1f, sg = Mathf.Sign(ik.side == 0f ? 1f : ik.side), ad = -AS * ik.adductionMaxDegrees * Mathf.Deg2Rad, f0;
                ik.CanonRestJoints(out var S, out var E, out var W); f0 = Wrapped(Mathf.Atan2(W.y - E.y, W.x - E.x) - Mathf.Atan2(E.y - S.y, E.x - S.x)) * FS;
                var us = new[] { sg * ad, sg * ad * .75f, sg * ad * .5f }; var fs = new float[10]; for (int i = 0; i < 10; i++) fs[i] = sg * (ik.flexMaxDegrees * Mathf.Deg2Rad * i / 9 - f0) * FS;
                km = Mathf.Max(km, a.mesh.SafeUpperScale(us, fs, km));
            }
            solver.SetArmMinScale(s, km);
        }
    }
    static float Wrapped(float a) { a = (a + Mathf.PI) % (2f * Mathf.PI); if (a < 0f) a += 2f * Mathf.PI; return a - Mathf.PI; }

    void Drive(Arm a, float dt)
    {
        var s = core.arms[a.side]; if (s == null) return;
        var ik = a.ik; double w = core.m[a.side], x, y; float fo = ik.followSeconds, sp = ik.maxDegreesPerSecond, sn = ik.restSnapFraction;
        if (s.direct) { ik.SetAngles((float)s.tu, (float)s.tf, (float)s.tk); return; }   // 角度で動かしている間(ダンスなど)
        if (s.Cx == s.Wx && s.Cy == s.Wy)
        {
            // 手首を当てる目標: 解きと同じ目標を渡す。追いつく時間・速さ・基準姿勢へ戻る近さも解きと同じにするので、同じ角度になる
            core.ArmTarget(a.side, out x, out y); ik.followSeconds = solver.armFollow; ik.maxDegreesPerSecond = solver.armSpeed; ik.restSnapFraction = (float)solver.Params.restSnap;
        }
        else
        {
            // 手のひら・指先を当てる目標: LDArmIK は手首しか知らないので、解きが決めた手首の今の位置へ、遅れなしで合わせる
            s.Joints(out _, out _, out x, out y, out _, out _, out _, out _); ik.followSeconds = 0f; ik.maxDegreesPerSecond = 0f; ik.restSnapFraction = 0f;
        }
        x *= w; ik.SolveCanon(new Vector2((float)(a.ox + a.xx * x + a.yx * y), (float)(a.oy + a.xy * x + a.yy * y)), Mathf.Min(dt, .1f));
        ik.followSeconds = fo; ik.maxDegreesPerSecond = sp; ik.restSnapFraction = sn;
    }

    // ---------------------------------------------------------------- 骨の入れ物
    // 部品とその親の間に、骨と一緒に動く入れ物を1つはさむ。部品の中の座標は変えないので、部品を動かすほかの仕組みはそのまま働く
    void Put(Transform child, int bone, int parentBone, bool waist = false)
    {
        var p = child.parent; Wrap w = null; foreach (var q in wraps) if (q.parent == p && q.bone == bone && q.waist == waist) w = q;
        if (w == null)
        {
            var T = PxOf(p); var node = new GameObject("リグの骨 " + sk.bones[bone].name).transform; node.SetParent(p, false);
            w = new Wrap { node = node, parent = p, bone = bone, parentBone = parentBone, waist = waist, T = T, inv = T.Inverse }; wraps.Add(w);
        }
        moved.Add(new Moved { t = child, parent = p, index = child.GetSiblingIndex() }); child.SetParent(w.node, false);
    }

    void Attach(LDRigAsset r, SpriteRenderer body)
    {
        int hips = B("Hips", -1), chest = B("UpperChest", B("Chest", B("Spine", hips))), head = B("Head", chest);
        AttachUnder(r, bodyPivot, body.transform, hips, chest, head);
        if (neckPivot != null && neckPivot != bodyPivot && headPivot.IsChildOf(transform) && neckPivot.IsChildOf(bodyPivot)) Put(headPivot, head, chest);   // 首の支点は胸に付いているので、その中では胸からの動きだけ
    }
    int B(string n, int other) { return boneOf.TryGetValue(n, out int i) ? i : other; }

    void AttachUnder(LDRigAsset r, Transform box, Transform body, int hips, int chest, int head)
    {
        var list = new List<Transform>(); for (int i = 0; i < box.childCount; i++) { var c = box.GetChild(i); if (!IsWrap(c)) list.Add(c); }
        foreach (var c in list)
        {
            int m = 0; Arm one = null; foreach (var a in arms) if (a != null && a.ik.shoulder.IsChildOf(c)) { m++; one = a; }
            if (m > 1) { AttachUnder(r, c, body, hips, chest, head); continue; }                       // 両腕のまとまり: 中の腕を1本ずつ
            if (m == 1 && c != body) { Put(c, B(Side(one.side) + "Shoulder", chest), -1); continue; }
            if (c == body || body.IsChildOf(c)) { Put(c, hips, -1); continue; }
            if (neckPivot != null && (c == neckPivot || neckPivot.IsChildOf(c))) { Put(c, chest, -1); continue; }
            if (c.GetComponentInChildren<Renderer>(true) == null || c == headPivot) { if (c == headPivot) Put(c, head, -1); continue; }
            bool bent = false; foreach (var q in bentParts) bent |= q == c || q.IsChildOf(c);
            int at = bent ? hips : BoneFor(r, c, hips, chest); var wp = r.Part(c.name); Put(c, at, -1, at == hips && !bent && wp != null && wp.bone == "Hips" && B("Spine", -1) >= 0);
        }
    }

    // 部品がどの骨と一緒に動くか: rig.json の「結び付く骨」。腕の入った絵は胸、脚だけの絵は腰。rig.json に無い物は高さで決める
    int BoneFor(LDRigAsset r, Transform c, int hips, int chest)
    {
        LDRigDataPart p = r.Part(c.name); if (p == null) foreach (var s in c.GetComponentsInChildren<SpriteRenderer>(true)) if ((p = r.Part(s.name)) != null) break;
        if (p != null)
        {
            foreach (var n in p.bones) if (ArmBone(n)) return chest;
            if (p.bone.EndsWith("Leg", StringComparison.Ordinal) || p.bone.EndsWith("Foot", StringComparison.Ordinal)) return hips;
            return B(p.bone, chest);
        }
        Px(c, out _, out double y); int sp = B("Spine", hips); return y > sk.bones[sp].headY ? hips : chest;
    }

    // ---------------------------------------------------------------- 網目
    // 絵1枚を網目にする。網目は元の絵の子に置く(絵の子の網を写す仕組み(LDFaceTurn など)が、そのまま見つけられる)
    // art: 元の絵の代わりに使う絵(同じ所に置ける支点の物)
    Layer MakeLayer(SpriteRenderer src, string name, Material mat, out int[] grid, Sprite art = null)
    {
        grid = null; var sp = art != null ? art : src.sprite; var rgba = LDArmMesh.ReadSprite(sp, out int w, out int h); if (rgba == null) return null;
        var alpha = LDRigMeshTools.Alpha(rgba);
        LDArmMeshMath.BuildGrid(alpha, w, h, step, .004f, out var gx, out var gy, out grid); int n = gx.Length; if (n == 0) return null;
        var l = new Layer { src = src, mat = mat, x = new float[n], y = new float[n], ox = new float[n], oy = new float[n], u = new float[n], v = new float[n], rest = new Vector3[n], verts = new Vector3[n] };
        var t = src.transform; var px = PxOf(t.parent) * Local(t); var uv = new Vector2[n]; var tr = sp.textureRect; float tw = sp.texture.width, th = sp.texture.height;
        // 絵の一番外の画素まで網目に入れる(網目の右端・下端は最後の画素の真ん中なので、画素の端まで広げる)
        for (int i = 0; i < n; i++)
        {
            float gx1 = gx[i] >= w - 1 ? w : gx[i], gy1 = gy[i] >= h - 1 ? h : gy[i];
            float sx = (gx1 - sp.pivot.x) / sp.pixelsPerUnit, sy = (h - gy1 - sp.pivot.y) / sp.pixelsPerUnit; if (src.flipX) sx = -sx; if (src.flipY) sy = -sy;
            l.rest[i] = l.verts[i] = new Vector3(sx, sy, 0f);
            px.Map(sx, sy, out double ix, out double iy); l.x[i] = (float)ix; l.y[i] = (float)iy; l.u[i] = gx1 / w; l.v[i] = 1f - gy1 / h;
            uv[i] = new Vector2((tr.x + gx1) / tw, (tr.y + h - gy1) / th);
        }
        var inv = px.Inverse; l.lxx = (float)inv.a; l.lxy = (float)inv.c; l.lyx = (float)inv.b; l.lyy = (float)inv.d;
        l.go = new GameObject(name); l.go.transform.SetParent(t, false);
        l.mesh = new Mesh { name = name, hideFlags = HideFlags.DontSave }; if (n > 65000) l.mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32; l.mesh.MarkDynamic(); l.mesh.vertices = l.rest; l.mesh.uv = uv;
        var c = new Color[n]; for (int i = 0; i < n; i++) c[i] = src.color; l.mesh.colors = c;
        l.go.AddComponent<MeshFilter>().sharedMesh = l.mesh; var mr = l.go.AddComponent<MeshRenderer>(); mr.sharedMaterial = mat; mr.sortingLayerID = src.sortingLayerID; mr.sortingOrder = src.sortingOrder; l.mr = mr;
        return l;
    }
    static Material SpriteMaterial(Texture t) { return new Material(Shader.Find("Sprites/Default")) { mainTexture = t, hideFlags = HideFlags.DontSave }; }
    void Hide(Renderer r) { if (r == null) return; hidden.Add(new Shown { r = r, on = r.enabled }); r.enabled = false; }

    // 脚の手前にある服(rig.json で腰・背骨に付く部品のうち、体より手前に描く物)の、行ごとの左右の端(元絵の画素)
    void ClothRows(LDRigAsset r, SpriteRenderer body, out int[] x0, out int[] x1)
    {
        x0 = new int[imageH]; x1 = new int[imageH]; for (int i = 0; i < imageH; i++) { x0[i] = int.MaxValue; x1[i] = int.MinValue; }
        foreach (var p in r.parts)
        {
            if (p.bone != "Hips" && p.bone != "Spine") continue; var s = FindSprite(p.id); if (s == null || s == body || s.sortingOrder <= body.sortingOrder || !s.gameObject.activeInHierarchy || s.GetComponent<LDShadow>() != null) continue;
            var rgba = LDArmMesh.ReadSprite(s.sprite, out int w, out int h); if (rgba == null) continue; var m = SpriteToImage(s);
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) if (rgba[4 * (y * w + x) + 3] > 127) { m.Map(x + .5, y + .5, out double ix, out double iy); int j = (int)Math.Floor(iy); if (j < 0 || j >= imageH) continue; int i = (int)Math.Floor(ix); if (i < x0[j]) x0[j] = i; if (i > x1[j]) x1[j] = i; }
        }
        // 裾の先(フリルの山だけの行など、急に狭くなる所)は、服の横の端とは見ない
        int wide = 0, at = 0; for (int i = 0; i < imageH; i++) if (x1[i] >= x0[i] && x1[i] - x0[i] > wide) { wide = x1[i] - x0[i]; at = i; }
        for (int i = at; i < imageH; i++) if (x1[i] >= x0[i] && x1[i] - x0[i] < .85f * wide) { x0[i] = int.MaxValue; x1[i] = int.MinValue; }
    }
    // 絵の画素(左上が原点)→ 元絵の画素
    LDRigPlane SpriteToImage(SpriteRenderer s)
    {
        var sp = s.sprite; double k = 1.0 / sp.pixelsPerUnit, fx = s.flipX ? -k : k, fy = s.flipY ? -k : k; int h = Mathf.RoundToInt(sp.textureRect.height);
        return PxOf(s.transform.parent) * Local(s.transform) * new LDRigPlane(fx, 0, 0, -fy, -sp.pivot.x * fx, (h - sp.pivot.y) * fy);
    }

    void Cover(LDRigAsset r, LDRigDataPart part, SpriteRenderer sr, List<LDRigSolverBone> list)
    {
        if (!legFree[0] && !legFree[1]) return;
        ClothRows(r, sr, out var x0, out var x1); var rgba = LDArmMesh.ReadSprite(sr.sprite, out int w, out int h); if (rgba == null) return; var m = SpriteToImage(sr);
        for (int s = 0; s < 2; s++)
        {
            var u = list.Find(b => b.name == Side(s) + "UpperLeg"); var l = list.Find(b => b.name == Side(s) + "LowerLeg"); if (!legFree[s] || u == null || l == null) continue;
            var o = list.Find(b => b.name == Side(1 - s) + "UpperLeg"); int side = o != null ? (u.hx < o.hx ? -1 : 1) : (u.hx < .5 * imageW ? -1 : 1);
            // 腿の外側の縁(付け根の少し下から膝まで、行ごとに一番外の画素)
            var ex = new Dictionary<int, float>(); double y0 = u.hy + .25 * (l.hy - u.hy);   // 付け根のすぐ下は、突き合わせで体に付いたまま曲がるので見ない
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
            {
                if (rgba[4 * (y * w + x) + 3] < 128) continue; m.Map(x + .5, y + .5, out double ix, out double iy); if (iy < y0 || iy > l.hy) continue;
                double t = (iy - u.hy) / (l.hy - u.hy), ax = u.hx + t * (l.hx - u.hx); if (Math.Abs(ix - ax) > .3 * (l.hy - u.hy)) continue;   // 体の絵に入っている腕などは見ない
                int j = (int)iy; if (!ex.TryGetValue(j, out float q) || side * ix > side * q) ex[j] = (float)ix;
            }
            var px = new float[ex.Count]; var py = new float[ex.Count]; int n = 0; foreach (var e in ex) { px[n] = e.Value; py[n++] = e.Key; }
            var rot = u.rot != null ? u.rot : new double[] { -15, 45 }; double max = LDRigCover.MaxOut((float)u.hx, (float)u.hy, side, px, py, x0, x1, .001f * imageH, (float)rot[1]);
            u.rot = new[] { Math.Min(rot[0], max), Math.Max(max, Math.Min(0, rot[1])) };
        }
    }

    // 左右の脚の間を切り分けた網目にする
    static T[] Pick<T>(T[] a, int[] from, int[] to, float[] at, Func<T, T, float, T> mix) { if (a == null) return null; var o = new T[from.Length]; for (int i = 0; i < o.Length; i++) o[i] = at[i] == 0f ? a[from[i]] : mix(a[from[i]], a[to[i]], at[i]); return o; }
    int[] CutLegs(Layer l, LDRigLegCut cut, ref int[] grid)
    {
        if (cut == null) return null;
        cut.Apply(l.x, l.y, grid, out var from, out var to, out var at, out var tris, out var leg); Func<float, float, float, float> f = (a, b, t) => a + (b - a) * t;
        l.x = Pick(l.x, from, to, at, f); l.y = Pick(l.y, from, to, at, f); l.u = Pick(l.u, from, to, at, f); l.v = Pick(l.v, from, to, at, f); l.rest = Pick(l.rest, from, to, at, (a, b, t) => a + (b - a) * t);
        l.verts = (Vector3[])l.rest.Clone(); l.ox = new float[from.Length]; l.oy = new float[from.Length]; var uv = Pick(l.mesh.uv, from, to, at, (a, b, t) => a + (b - a) * t); var c = l.mesh.colors[0];
        var cs = new Color[from.Length]; for (int i = 0; i < cs.Length; i++) cs[i] = c; if (from.Length > 65000) l.mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32; l.mesh.vertices = l.rest; l.mesh.uv = uv; l.mesh.colors = cs; grid = tris; return leg;
    }

    // ---- 分けた脚の絵(rig.legs)
    // 使えるなら読む。体の絵が、脚を分けた時の絵と同じ物か(大きさの比)も見る
    LDRigLegArt ReadLegArt(SpriteRenderer sr)
    {
        if (!useLegArt || !bendBody || legsJson == null || bodyRest == null) return null;
        LDRigLegArt a; try { a = LDRigLegArt.Read(legsJson.text); } catch (Exception e) { Debug.LogWarning("LD 全身リグ: 脚の一覧(legs.json)を読めません。" + e.Message, this); return null; }
        if (a == null || a.legs.Count == 0) return null;
        var sp = sr.sprite; a.legs.RemoveAll(q => !legFree[q.side] || (q.id.EndsWith("L", StringComparison.Ordinal) ? legL : legR) == null); if (a.legs.Count == 0) return null;
        double dw = a.body[2] / sp.rect.width - a.body[3] / sp.rect.height; if (Math.Abs(dw) > .01 || bodyRest.width != (int)a.body[2] || bodyRest.height != (int)a.body[3] || sr.flipX || sr.flipY)
        { Debug.LogWarning("LD 全身リグ: 分けた脚の絵が、今の体の絵と合いません。python -m rig.legs で作り直してください(今は体の絵1枚のまま曲げます)。", this); return null; }
        return a;
    }
    // 腿を開く角度は、絵から測った「服の中が見えない範囲」で止める
    void ArtLimits(List<LDRigSolverBone> list)
    {
        foreach (var q in art.legs) { var u = list.Find(b => b.name == Side(q.side) + "UpperLeg"); if (u == null || u.rot == null) continue; var h = Human(u.name); u.rot = new[] { Math.Min(0, Math.Max(Math.Max(h[0], LDRigSolver.HipIn), q.hipMin)), Math.Max(0, Math.Min(Math.Min(h[1], legOpenMax), q.hipMax)) }; }
    }
    double[] Human(string bone) { var b = (rig != null ? rig : loaded).Bone(bone); return Range(b, "rot") ?? new double[] { 0, 0 }; }
    // 体の絵の中の置き場所(元絵の画素 box)に合う支点の Sprite を作る
    Sprite ArtSprite(Texture2D t, SpriteRenderer sr, float[] box)
    {
        var sp = sr.sprite; float k = art.body[2] / sp.rect.width; var pv = new Vector2(sp.pivot.x * k - (box[0] - art.body[0]), sp.pivot.y * k - (art.body[1] + art.body[3] - box[1] - box[3]));
        var s = Sprite.Create(t, new Rect(0, 0, t.width, t.height), new Vector2(pv.x / t.width, pv.y / t.height), sp.pixelsPerUnit * k, 0, SpriteMeshType.FullRect); s.name = t.name; s.hideFlags = HideFlags.DontSave; madeSprites.Add(s); return s;
    }
    // 脚が動いている時に出す3枚: 脚を除いた体と、左右の脚。曲げ方は体の絵1枚の時と同じ計算
    void BuildLegArt(SpriteRenderer sr, HashSet<string> inArms)
    {
        var rest = MakeLayer(sr, "全身リグ 脚を除いた体", SpriteMaterial(bodyRest), out var grid, ArtSprite(bodyRest, sr, art.body)); if (rest == null) return;
        var still = new[] { legFree[0], legFree[1] }; foreach (var q in art.legs) still[q.side] = false;
        rest.shape = new LDRigBodyShape(sk, rest.x, rest.y, grid, inArms, still); rest.mesh.triangles = rest.shape.tris; rest.when = 2; rest.mr.enabled = false; Finish(rest);
        foreach (var q in art.legs)
        {
            var t = q.id.EndsWith("L", StringComparison.Ordinal) ? legL : legR; var l = MakeLayer(sr, "全身リグ " + q.id, SpriteMaterial(t), out grid, ArtSprite(t, sr, q.box)); if (l == null) continue;
            l.shape = new LDRigBodyShape(sk, l.x, l.y, grid, null, new[] { q.side == 0, q.side == 1 }); l.mesh.triangles = l.shape.tris; l.u = l.v = null; l.when = 2; l.mr.enabled = false; l.mr.sortingOrder = sr.sortingOrder + (q.order > 0 && Taken(sr, q.order) ? 0 : q.order);   // 描く順の刻みが細かい場面では、スカートと同じ順になって手前に出てしまうので、体と同じ順の少し手前にする
            // 同じ描く順の物があっても、体より手前・影より奥になるように、少しだけ手前へ置く
            l.go.transform.localPosition = new Vector3(0f, 0f, q.order > 0 ? -.001f : .001f);
            Finish(l);
        }
        layers[0].when = 1;
    }

    // 体から up 枚手前までに、もうほかの部品(スカートなど)があるか
    bool Taken(SpriteRenderer sr, int up)
    {
        foreach (var o in GetComponentsInChildren<Renderer>(true)) if (o != sr && o.name.IndexOf("全身リグ", StringComparison.Ordinal) < 0 && o.sortingOrder > sr.sortingOrder && o.sortingOrder <= sr.sortingOrder + up) return true;
        return false;
    }

    void BuildBody(LDRigAsset r, LDRigDataPart part, SpriteRenderer sr)
    {
        var l = MakeLayer(sr, "全身リグ " + sr.name, SpriteMaterial(sr.sprite.texture), out var grid);
        if (l == null) { Debug.LogWarning("LD 全身リグ: 体の絵を読めないので、体は曲げません。", this); return; }
        var inArms = new HashSet<string>(); foreach (var n in part.bones) if (ArmBone(n)) inArms.Add(n);
        if (inArms.Count > 0) foreach (var b in r.bones) if (ArmBone(b.name) && arms[b.name.StartsWith("Left", StringComparison.Ordinal) ? 0 : 1] == null) inArms.Add(b.name);
        // 両脚の間を切り分ける
        var bodyPix = LDArmMesh.ReadSprite(sr.sprite, out int bw, out int bh); var toBodyPx = SpriteToImage(sr).Inverse; LDRigLegCut cut = null;
        if (legFree[0] && legFree[1])
        {
            ClothRows(r, sr, out var c0, out var c1); Func<int, int, byte> at = (x, y) => { toBodyPx.Map(x + .5, y + .5, out double a, out double b); int i = (int)Math.Floor(a), j = (int)Math.Floor(b); return i < 0 || j < 0 || i >= bw || j >= bh ? (byte)0 : bodyPix[4 * (j * bw + i) + 3]; };
            cut = LDRigLegCut.Find(sk, imageH, at, (x, y) => x >= c0[y] && x <= c1[y]);
        }
        var leg = CutLegs(l, cut, ref grid); l.shape = new LDRigBodyShape(sk, l.x, l.y, grid, inArms, legFree, leg); l.mesh.triangles = l.shape.tris; Finish(l);
        if (art != null) BuildLegArt(sr, inArms);
        // 体の手前に重ねた絵(上着の前・体と1枚の腕の先)も、体と同じしなりで曲げる。固いまま動かすと、体の絵との境目が裂けて見える
        foreach (var p in r.parts)
        {
            bool arm = false; foreach (var n in p.bones) arm |= ArmBone(n); if (p == part || !(arm || p.id.StartsWith("body_", StringComparison.Ordinal))) continue;
            var q = FindSprite(p.id); if (q == null || !q.gameObject.activeInHierarchy || !q.enabled || q.GetComponentInChildren<MeshRenderer>(true) != null) continue;
            bool own = false; foreach (var a in arms) own |= a != null && (q.transform.IsChildOf(a.ik.shoulder) || q.transform.IsChildOf(a.ik.transform)); if (own) continue;
            var f = MakeLayer(q, "全身リグ " + q.name, SpriteMaterial(q.sprite.texture), out var g); if (f == null) continue;
            f.shape = new LDRigBodyShape(sk, f.x, f.y, g, null, new bool[2]); f.mesh.triangles = f.shape.tris; Finish(f); f.u = f.v = null; Hide(q); bentParts.Add(q.transform); AddFore(f, p.bones);
        }
        // 体の形の中にだけ落ちる影(スカートの影など)は、脚の表面に付いた絵として一緒に曲げる
        var bodyA = LDRigMeshTools.Alpha(bodyPix); var toBody = (PxOf(sr.transform.parent) * Local(sr.transform)).Inverse;
        foreach (var sh in GetComponentsInChildren<LDShadow>(true))
        {
            if (sh.receiver != sr || !sh.isActiveAndEnabled || !sh.show) continue;
            var ss = sh.GetComponent<SpriteRenderer>(); var shader = Shader.Find("LD/Shadow"); if (ss == null || ss.sprite == null || shader == null) continue;
            var pix = LDArmMesh.ReadSprite(ss.sprite, out int w, out int h); if (pix == null) continue;
            var toPx = PxOf(ss.transform.parent) * Local(ss.transform); var m = toBody * toPx; var a = new byte[w * h]; var sp = ss.sprite; var bp = sr.sprite; float bx = sr.flipX ? -1f : 1f, sx = ss.flipX ? -1f : 1f;
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
            {
                int k = y * w + x; if (pix[4 * k + 3] == 0) continue;
                m.Map(sx * (x + .5f - sp.pivot.x) / sp.pixelsPerUnit, (h - y - .5f - sp.pivot.y) / sp.pixelsPerUnit, out double lx, out double ly);
                int ix = (int)Math.Floor(bx * lx * bp.pixelsPerUnit + bp.pivot.x), iy = (int)Math.Floor(bh - (ly * bp.pixelsPerUnit + bp.pivot.y));
                int al = ix >= 0 && iy >= 0 && ix < bw && iy < bh ? bodyA[iy * bw + ix] : 0; pix[4 * k + 3] = a[k] = (byte)(pix[4 * k + 3] * al / 255);
            }
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false) { hideFlags = HideFlags.DontSave, name = ss.name + "(体の形で切った影)", wrapMode = TextureWrapMode.Clamp }; tex.SetPixels32(LDRigMeshTools.BottomUp(pix, w, h)); tex.Apply(false);
            var mat = new Material(shader) { mainTexture = tex, hideFlags = HideFlags.DontSave }; mat.SetVector("_MaskST", new Vector4(0f, 0f, .5f, .5f)); mat.SetFloat("_Strength", sh.strength);   // もう切ってあるので、受ける形は全部が中
            // 影の部品の親(スカートなど)ではなく、体と同じ所に置く
            var l2 = MakeShadowLayer(ss, sr, toPx, mat, tex, a, w, h, out var g2); if (l2 == null) { Destroy(mat); Destroy(tex); continue; }
            leg = CutLegs(l2, cut, ref g2); l2.shape = new LDRigBodyShape(sk, l2.x, l2.y, g2, inArms, legFree, leg); l2.mesh.triangles = l2.shape.tris; Finish(l2);
            shadows.Add(sh); shadowShow.Add(sh.show); sh.show = false;
        }
    }

    // ひじの所で切れた絵なら、切り口を体に付けたまま、その先だけをしならせられるようにする
    void AddFore(Layer l, ICollection<string> bones)
    {
        int side = bones.Contains("LeftLowerArm") ? 0 : bones.Contains("RightLowerArm") ? 1 : -1; if (side < 0 || bones.Contains(Side(side) + "UpperArm") || arms[side] != null) return;
        int b = B(Side(side) + "LowerArm", -1), u = B(Side(side) + "UpperArm", -1); if (b < 0 || u < 0) return; int n = l.x.Length; if (n < 8) return;
        var q = sk.bones[b]; float dx = q.tailX - q.headX, dy = q.tailY - q.headY; bool tall = Mathf.Abs(dy) >= Mathf.Abs(dx); float sg = (tall ? dy : dx) < 0f ? -1f : 1f, lo = float.MaxValue, hi = float.MinValue;
        for (int i = 0; i < n; i++) { float t = sg * (tall ? l.y[i] : l.x[i]); lo = Mathf.Min(lo, t); hi = Mathf.Max(hi, t); }
        float w0 = float.MaxValue, w1 = float.MinValue, tx = 0f, ty = 0f; int m = 0;
        for (int i = 0; i < n; i++)
        {
            float t = sg * (tall ? l.y[i] : l.x[i]); if (t <= lo + step) { float w = tall ? l.x[i] : l.y[i]; w0 = Mathf.Min(w0, w); w1 = Mathf.Max(w1, w); }
            if (t >= hi - .35f * (hi - lo)) { tx += l.x[i]; ty += l.y[i]; m++; }
        }
        if (w1 - w0 < 2f || hi - lo < 1.5f * (w1 - w0)) return;   // 細長くない絵は、腕の先として曲げない
        var f = new Fore { l = l, side = side, ex = tall ? .5f * (w0 + w1) : sg * lo, ey = tall ? sg * lo : .5f * (w0 + w1), len = 1.3f * (w1 - w0) };
        f.ax[0] = tx / m - f.ex; f.ax[1] = ty / m - f.ey; float k = Mathf.Sqrt(f.ax[0] * f.ax[0] + f.ax[1] * f.ax[1]); f.ax[0] /= k; f.ax[1] /= k; fores.Add(f);
        if (fores.Count == 1 && armNote != "") Status = Status.Replace(armNote, armNote.Replace("動くだけです。", "動きます(ダンスなどでは、ひじから先だけ外へ振ります)。"));
    }

    // 腕を上げる動き(ダンスなど、角度の目標)の上腕の角度を、ひじから先の角度に直す
    void AimFore(float dt)
    {
        foreach (var f in fores)
        {
            var h = solver.Goal.hands[f.side]; var a = core.arms[f.side]; double want = 0;
            if (a != null && h.kind == 4 && foreSwing > 0f)
            {
                double max = foreSwingMax * LDRigSolverMath.DEG;
                want = LDRigSolverMath.Clamp((h.upper - a.RestUpper) * LDRigSolverMath.DEG * foreSwing, -.4 * max, max) * LDRigSolverMath.Smooth01(h.blend);
            }
            f.turn += (float)(LDRigSolverMath.Ease(dt, .06) * (want - f.turn)); if (want == 0 && Mathf.Abs(f.turn) < 1e-4f) f.turn = 0f;
        }
    }
    void BendFore(Fore f)
    {
        if (f.turn == 0f) return; var l = f.l; const int N = 24; int c = B("Chest", B("Spine", 0)); float cw = Mathf.Cos(world[c]), sw = Mathf.Sin(world[c]), out_ = f.ex > sk.bones[c].headX ? -1f : 1f, end = f.len;
        var px = new float[N + 1]; var py = new float[N + 1]; var ph = new float[N + 1]; float hs = end / N;
        for (int i = 0; i <= N; i++)
        {
            float t = i / (float)N; ph[i] = out_ * f.turn * t * t * (3f - 2f * t); if (i == 0) { px[0] = f.ex; py[0] = f.ey; continue; }
            float p = .5f * (ph[i] + ph[i - 1]), co = Mathf.Cos(p), si = Mathf.Sin(p); px[i] = px[i - 1] + hs * (co * f.ax[0] - si * f.ax[1]); py[i] = py[i - 1] + hs * (si * f.ax[0] + co * f.ax[1]);
        }
        for (int i = 0; i < l.x.Length; i++)
        {
            float rx = l.x[i] - f.ex, ry = l.y[i] - f.ey, d = rx * f.ax[0] + ry * f.ax[1]; if (d <= 0f) continue;
            float g = Mathf.Min(d / hs, N); int j = Mathf.Min((int)g, N - 1); float e = g - j, a = ph[j] + (ph[j + 1] - ph[j]) * e, co = Mathf.Cos(a), si = Mathf.Sin(a), over = Mathf.Max(0f, d - end);
            float bx = px[j] + (px[j + 1] - px[j]) * e, by = py[j] + (py[j + 1] - py[j]) * e, ox = rx - d * f.ax[0] + over * f.ax[0], oy = ry - d * f.ax[1] + over * f.ax[1];
            float mx = bx + co * ox - si * oy - l.x[i], my = by + si * ox + co * oy - l.y[i]; l.ox[i] += cw * mx - sw * my; l.oy[i] += sw * mx + cw * my;
        }
    }

    Layer MakeShadowLayer(SpriteRenderer ss, SpriteRenderer body, LDRigPlane toPx, Material mat, Texture2D tex, byte[] alpha, int w, int h, out int[] grid)
    {
        LDArmMeshMath.BuildGrid(alpha, w, h, step, .004f, out var gx, out var gy, out grid); int n = gx.Length; if (n == 0) return null;
        var sp = ss.sprite; var box = body.transform; var inv = (PxOf(box.parent) * Local(box)).Inverse; var uv = new Vector2[n];
        var l = new Layer { src = body, tex = tex, mat = mat, x = new float[n], y = new float[n], ox = new float[n], oy = new float[n], u = null, v = null, rest = new Vector3[n], verts = new Vector3[n] };
        for (int i = 0; i < n; i++)
        {
            float gx1 = gx[i] >= w - 1 ? w : gx[i], gy1 = gy[i] >= h - 1 ? h : gy[i];
            toPx.Map((ss.flipX ? -1f : 1f) * (gx1 - sp.pivot.x) / sp.pixelsPerUnit, (h - gy1 - sp.pivot.y) / sp.pixelsPerUnit, out double ix, out double iy); l.x[i] = (float)ix; l.y[i] = (float)iy;
            inv.Map(ix, iy, out double lx, out double ly); l.rest[i] = l.verts[i] = new Vector3((float)lx, (float)ly, 0f); uv[i] = new Vector2(gx1 / w, 1f - gy1 / h);
        }
        l.lxx = (float)inv.a; l.lxy = (float)inv.c; l.lyx = (float)inv.b; l.lyy = (float)inv.d;
        l.go = new GameObject("全身リグ " + ss.name); l.go.transform.SetParent(box, false); if (art != null) l.go.transform.localPosition = new Vector3(0f, 0f, -.002f);   /* 分けた脚の絵より手前 */ l.mesh = new Mesh { name = l.go.name, hideFlags = HideFlags.DontSave }; l.mesh.MarkDynamic(); l.mesh.vertices = l.rest; l.mesh.uv = uv;
        var c = new Color[n]; for (int i = 0; i < n; i++) c[i] = ss.color; l.mesh.colors = c;
        l.go.AddComponent<MeshFilter>().sharedMesh = l.mesh; var mr = l.go.AddComponent<MeshRenderer>(); mr.sharedMaterial = mat; mr.sortingLayerID = ss.sortingLayerID; mr.sortingOrder = ss.sortingOrder;
        return l;
    }

    // 肩の付け根(鎖骨)に付いていく所: 腕の付け根に近いほど強く。腕が別の絵の時だけ
    void Finish(Layer l)
    {
        l.shoulderW = new float[2][]; l.mesh.RecalculateBounds(); layers.Add(l);
        for (int s = 0; s < 2; s++)
        {
            int b = B(Side(s) + "Shoulder", -1); if (arms[s] == null || b < 0) continue;
            var q = sk.bones[b]; int u = B(Side(s) + "UpperArm", -1); if (u < 0) continue; float ax = sk.bones[u].headX, ay = sk.bones[u].headY, R = Mathf.Max(Mathf.Sqrt((ax - q.headX) * (ax - q.headX) + (ay - q.headY) * (ay - q.headY)), 1f);
            var w = new float[l.x.Length]; bool any = false; for (int i = 0; i < w.Length; i++) { float d = Mathf.Sqrt((l.x[i] - ax) * (l.x[i] - ax) + (l.y[i] - ay) * (l.y[i] - ay)); w[i] = LDRigHinge.Smooth(LDRigHinge.Clamp01(1.25f - d / R)); if (w[i] > 0f) any = true; }
            if (any) l.shoulderW[s] = w;
        }
    }

    void HeadPoint()
    {
        if (!core.RestPoint("Head", out double x, out double y)) return; var b = sk.bones[sk.Index("Head")]; b.headX = (float)x; b.headY = (float)y; if (neck != null) { neck[2] = b.headX; neck[3] = b.headY; }
    }

    void BuildNeck(LDRigAsset r)
    {
        neck = null; neckLayer = null; if (!bendNeck || B("Neck", -1) < 0 || B("Head", -1) < 0) return;
        LDRigDataPart p = null; foreach (var q in r.parts) if (q.bone == "Neck" && q.method == "hinge") { p = q; break; }
        var sr = p != null ? FindSprite(p.id) : null; if (sr == null || !sr.gameObject.activeInHierarchy) return;
        var nb = sr.GetComponent<OpenekoNeck>();
        var l = MakeLayer(sr, "全身リグ " + sr.name, SpriteMaterial(sr.sprite.texture), out var grid); if (l == null) return;
        l.mesh.triangles = grid; l.mesh.RecalculateBounds(); neckLayer = l;
        // 付け根(襟の所)から頭の回る中心まで、1本の弧でしならせる(LDRigNeck)。頭の支点(首かしげ・うなずきの中心)の場所も覚えておく
        neck = new[] { sk.bones[B("Neck", -1)].headX, sk.bones[B("Neck", -1)].headY, sk.bones[B("Head", -1)].headX, sk.bones[B("Head", -1)].headY, 0f, 0f };
        if (headPivot != null) { PxOf(headPivot.parent).Map(headPos.x, headPos.y, out double hx, out double hy); neck[4] = (float)hx; neck[5] = (float)hy; }
        Collar(r, sr, l);
        // 今の首の網(OpenekoNeck)は止めて、絵を1つだけにする
        if (nb != null && nb.enabled) { neckBefore = nb; nb.enabled = false; if (motion != null && motion.neck == nb) motion.neck = null; }
        Hide(sr);
    }

    // 襟の上端を絵から測って、首の縁を留める強さを決める(LDRigCollar)
    void Collar(LDRigAsset r, SpriteRenderer sr, Layer l)
    {
        collarL = collarR = CollarMeasured = null; if (B("Head", -1) < 0) return; var rgba = LDArmMesh.ReadSprite(sr.sprite, out int w, out int h); if (rgba == null) return;
        var m = SpriteToImage(sr); if (Math.Abs(m.b) > 1e-6 || Math.Abs(m.c) > 1e-6 || m.a <= 0 || m.d <= 0) return;
        // 首の絵を、元絵の画素の升目へ写す(大きさが違う絵でも測れるように)
        int x0 = (int)Math.Round(m.x0), y0 = (int)Math.Round(m.y0), W = Math.Max(1, (int)Math.Round(w * m.a)), H = Math.Max(1, (int)Math.Round(h * m.d)); var a = new byte[W * H];
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) a[y * W + x] = rgba[4 * (Math.Min(h - 1, (int)((y + .5) / m.d)) * w + Math.Min(w - 1, (int)((x + .5) / m.a))) + 3];
        // 首より手前にある服(頭と首の物は除く)
        var im = new List<LDRigPlane>(); var px = new List<byte[]>(); var ws = new List<int>(); var hs = new List<int>();
        foreach (var p in r.parts)
        {
            if (p.bone == "Head" || p.bone == "Neck" || p.bone.EndsWith("Eye", StringComparison.Ordinal)) continue; var s = FindSprite(p.id);
            if (s == null || s == sr || s.sortingOrder <= sr.sortingOrder || !s.gameObject.activeInHierarchy || s.GetComponent<LDShadow>() != null) continue; var q = LDArmMesh.ReadSprite(s.sprite, out int sw, out int sh); if (q == null) continue;
            im.Add(SpriteToImage(s).Inverse); px.Add(q); ws.Add(sw); hs.Add(sh);
        }
        Func<int, int, bool> cloth = (x, y) => { for (int i = 0; i < px.Count; i++) { im[i].Map(x + .5, y + .5, out double u, out double v); int c = (int)Math.Floor(u), d = (int)Math.Floor(v); if (c >= 0 && d >= 0 && c < ws[i] && d < hs[i] && px[i][4 * (d * ws[i] + c) + 3] > 127) return true; } return false; };
        var nk = sk.bones[B("Neck", -1)];
        if (LDRigCollar.Measure(a, W, H, x0, y0, cloth, nk.headX, nk.headY, chin[0], chin[1], out float cx, out float half, out float tl, out float tr, out float el, out float er)) { CollarMeasured = new[] { cx, half, tl, tr, el, er }; LDRigCollar.Weights(l.x, l.y, cx, half, tl, tr, el, er, out collarL, out collarR); }
    }

    // 胸・肩の揺れの網(OpenekoSoftBody)。描くのは止めて、動きだけを写す
    bool Made(Renderer r) { foreach (var l in layers) if (l.go == r.gameObject) return true; return false; }
    void ReadSoft(SpriteRenderer body)
    {
        softMesh = null; soft = body.GetComponent<OpenekoSoftBody>(); if (layers.Count == 0) return;
        Hide(body); foreach (var r in body.GetComponentsInChildren<MeshRenderer>(true)) if (r.transform.parent == body.transform && !Made(r)) { Hide(r); var f = r.GetComponent<MeshFilter>(); if (soft != null && f != null && f.sharedMesh != null) softMesh = f.sharedMesh; }
        if (softMesh == null) return;
        softMesh.GetVertices(softVerts); softN = Mathf.RoundToInt(Mathf.Sqrt(softVerts.Count)); if (softN < 2 || softN * softN != softVerts.Count) { softMesh = null; return; }
        var sp = body.sprite; softRest = new Vector3[softVerts.Count];
        for (int y = 0; y < softN; y++) for (int x = 0; x < softN; x++) softRest[y * softN + x] = new Vector3((x / (float)(softN - 1) * sp.textureRect.width - sp.pivot.x) / sp.pixelsPerUnit, (y / (float)(softN - 1) * sp.textureRect.height - sp.pivot.y) / sp.pixelsPerUnit, 0f);
    }

    // ---------------------------------------------------------------- 毎フレーム
    void ReadPose()
    {
        foreach (var p in solver.Pose()) if (boneOf.TryGetValue(p.name, out int i)) { rot[i] = (float)(p.turn * LDRigSolverMath.DEG); scale[i] = (float)p.scale; }
        for (int i = 0; i < 2; i++) { int b = B(Side(i) + "Shoulder", -1), u = B(Side(i) + "UpperArm", -1); if (b < 0 || u < 0 || ArmLift[i] <= 0f) continue; float w = sk.bones[b].headX - sk.bones[u].headX > 0f ? 1f : -1f; rot[b] = w * Mathf.Max(w * rot[b], ArmLift[i] * Mathf.Deg2Rad); }
        core.HipsOffset(out hipX, out hipY);
    }
    /// <summary>腕を上げた分だけ肩も上げる角度(度。0 = Left、1 = Right)。立体の腕(LDArm3D)が入れる。</summary>
    [NonSerialized] public readonly float[] ArmLift = new float[2];
    /// <summary>鎖骨の今の回転(度、画面の時計回りが正)と、鎖骨の付け根(元絵の画素)。骨が無ければ false。</summary>
    public bool Clavicle(bool left, out float turn, out Vector2 root) { int b = on ? B((left ? "Left" : "Right") + "Shoulder", -1) : -1; turn = b < 0 ? 0f : rot[b] * Mathf.Rad2Deg; root = b < 0 ? Vector2.zero : new Vector2(sk.bones[b].headX, sk.bones[b].headY); return b >= 0; }
    /// <summary>頭に付いた点(元絵の画素)が、今、胸から見てどこにあるか(元絵の画素)。</summary>
    public Vector2 HeadPointFromChest(float x, float y) { int h = on ? B("Head", -1) : -1, c = B("UpperChest", B("Chest", -1)); if (h < 0 || c < 0) return new Vector2(x, y); LDRigPlane q = D[c].Inverse * D[h]; q.Map(x, y, out double a, out double b); return new Vector2((float)a, (float)b); }

    // 解きの答え → 骨ごとの動き(元絵の画素の平面)→ 骨の入れ物
    void MoveBones()
    {
        sk.Pose(rot, (float)hipX, (float)hipY, jx, jy, tx, ty, world);
        for (int i = 0; i < sk.bones.Length; i++) D[i] = LDRigPlane.Turn(sk.bones[i].headX, sk.bones[i].headY, jx[i], jy[i], world[i]);
        foreach (var w in wraps)
        {
            LDRigPlane d = D[w.bone]; float lean = w.waist ? waistFollow * rot[B("Spine", -1)] : 0f;
            if (lean != 0f) { int sp = B("Spine", -1); d = LDRigPlane.Turn(sk.bones[sp].headX, sk.bones[sp].headY, jx[sp], jy[sp], world[w.bone] + lean); }
            bool still = lean == 0f && hipX == 0 && hipY == 0 && world[w.bone] == 0f && jx[w.bone] == sk.bones[w.bone].headX && jy[w.bone] == sk.bones[w.bone].headY;
            if (still) { w.node.localPosition = Vector3.zero; w.node.localRotation = Quaternion.identity; continue; }
            var m = w.inv * (w.parentBone >= 0 ? D[w.parentBone].Inverse * d : d) * w.T;
            w.node.localPosition = new Vector3((float)m.x0, (float)m.y0, 0f); w.node.localRotation = Quaternion.AngleAxis((float)(Math.Atan2(m.c, m.a) * 180.0 / Math.PI), Vector3.forward);
        }
    }

    float FaceAngle(bool yaw) { double a = 0; foreach (var p in solver.Pose()) if (p.name == "Head" || p.name == "Neck" || p.name == "Spine" || p.name == "Chest" || p.name == "UpperChest") a += yaw ? p.twist : p.flex; return (float)a; }

    bool Soft { get { return softMotion && softMesh != null && soft != null && soft.isActiveAndEnabled; } }

    static bool Changed(ref float[] last, float[] now) { bool same = last != null && last.Length == now.Length; for (int i = 0; same && i < now.Length; i++) if (last[i] != now[i]) same = false; if (!same) last = now; return !same; }

    void DrawBody()
    {
        if (layers.Count == 0) return;
        bool sf = Soft; int n = sk.bones.Length; var now = new float[2 * n + 2 + fores.Count]; for (int i = 0; i < fores.Count; i++) now[2 * n + 2 + i] = fores[i].turn; Array.Copy(rot, now, n); Array.Copy(scale, 0, now, n, n); now[2 * n] = shoulderFollow; now[2 * n + 1] = sf ? 1f : 0f;
        bool pose = Changed(ref lastBody, now); if (!pose && !sf) return;
        if (sf) softMesh.GetVertices(softVerts);
        if (pose && art != null) ShowLegs();
        for (int k = 0; k < layers.Count; k++)
        {
            var l = layers[k]; if (l.when != 0 && (l.when == 2) != legsOn) continue; int m = l.x.Length; if (!pose && l.u == null) continue; if (pose) l.shape.Pose(rot, scale, l.ox, l.oy);
            for (int s = 0; s < 2; s++)
            {
                if (!pose) break; var w = l.shoulderW[s]; int b = B(Side(s) + "Shoulder", -1); if (w == null || b < 0 || shoulderFollow <= 0f || rot[b] == 0f) continue;
                // 鎖骨の回転だけを、肩の近くへ足す(胸の動きは網目の側に入っている)
                float c = Mathf.Cos(rot[b]) - 1f, q = Mathf.Sin(rot[b]), hx = sk.bones[b].headX, hy = sk.bones[b].headY; for (int i = 0; i < m; i++) if (w[i] > 0f) { float dx = l.x[i] - hx, dy = l.y[i] - hy, e = w[i] * shoulderFollow; l.ox[i] += e * (c * dx - q * dy); l.oy[i] += e * (q * dx + c * dy); }
            }
            if (pose) foreach (var f in fores) if (f.l == l) BendFore(f);
            for (int i = 0; i < m; i++) { float dx = l.ox[i] - l.x[i], dy = l.oy[i] - l.y[i]; l.verts[i] = new Vector3(l.rest[i].x + l.lxx * dx + l.lyx * dy, l.rest[i].y + l.lxy * dx + l.lyy * dy, l.rest[i].z); }
            if (sf && l.u != null) AddSoft(l);
            l.mesh.vertices = l.verts; l.mesh.RecalculateBounds();
        }
    }

    // 脚が動いている間だけ、分けた脚の絵に替える(止まっている時は元の絵のまま)
    void ShowLegs()
    {
        legsOn = false; for (int s = 0; s < 2; s++) foreach (var n in new[] { "UpperLeg", "LowerLeg", "Foot" }) { int i = B(Side(s) + n, -1); if (i >= 0 && (Mathf.Abs(rot[i]) > 1e-4f || Mathf.Abs(scale[i] - 1f) > 1e-4f)) legsOn = true; }
        foreach (var l in layers) if (l.when != 0) l.mr.enabled = (l.when == 2) == legsOn;
    }

    // ---------------------------------------------------------------- わきの張り(立体の腕 LDArm3D が、毎フレーム DrawBody の後に入れる)
    readonly Func<float, float, Vector2>[] pull = new Func<float, float, Vector2>[2]; readonly Vector2[] pullAt = new Vector2[2]; readonly float[] pullR = new float[2]; bool pulled;
    /// <summary>体の絵の点を、さらにずらす式(元絵の画素 → ずらす量。null で無し)。side: 0 = Left、1 = Right。at・r: 効く所の中心と半径。入れたら PutPull を呼ぶ。</summary>
    public void Pull(int side, Func<float, float, Vector2> f, Vector2 at, float r) { pull[side] = f; if (f == null || pullAt[side].x == at.x && pullAt[side].y == at.y && pullR[side] == r) return; pullAt[side] = at; pullR[side] = r; foreach (var l in layers) if (l.near != null) l.near[side] = null; }
    public void PutPull()
    {
        bool any = on && (pull[0] != null || pull[1] != null); if (!any && !pulled) return; pulled = any; int u = B("UpperChest", B("Chest", -1)); float a = u < 0 || !any ? 0f : world[u], c = Mathf.Cos(a), q = Mathf.Sin(a);
        foreach (var l in layers)
        {
            if (!any) { l.mesh.vertices = l.verts; continue; } if (l.near == null) { l.near = new int[2][]; l.show = new Vector3[l.verts.Length]; } Array.Copy(l.verts, l.show, l.verts.Length); bool hit = false;
            for (int s = 0; s < 2; s++)
            {
                if (pull[s] == null) continue; var n = l.near[s]; if (n == null) { var t = new List<int>(); for (int i = 0; i < l.x.Length; i++) if ((l.x[i] - pullAt[s].x) * (l.x[i] - pullAt[s].x) + (l.y[i] - pullAt[s].y) * (l.y[i] - pullAt[s].y) < pullR[s] * pullR[s]) t.Add(i); n = l.near[s] = t.ToArray(); }
                foreach (int i in n) { var v = pull[s](l.x[i], l.y[i]); if (v.x == 0f && v.y == 0f) continue; hit = true; float dx = c * v.x - q * v.y, dy = q * v.x + c * v.y; l.show[i].x += l.lxx * dx + l.lyx * dy; l.show[i].y += l.lxy * dx + l.lyy * dy; }
            }
            if (hit || l.hadPull) l.mesh.vertices = l.show; l.hadPull = hit;
        }
    }

    void AddSoft(Layer l)
    {
        int g = softN - 1;
        for (int i = 0; i < l.verts.Length; i++)
        {
            float fx = l.u[i] * g, fy = l.v[i] * g; int ix = Mathf.Clamp((int)fx, 0, g - 1), iy = Mathf.Clamp((int)fy, 0, g - 1); fx -= ix; fy -= iy; int a = iy * softN + ix;
            float w00 = (1 - fx) * (1 - fy), w10 = fx * (1 - fy), w01 = (1 - fx) * fy, w11 = fx * fy;
            float dx = w00 * (softVerts[a].x - softRest[a].x) + w10 * (softVerts[a + 1].x - softRest[a + 1].x) + w01 * (softVerts[a + softN].x - softRest[a + softN].x) + w11 * (softVerts[a + softN + 1].x - softRest[a + softN + 1].x);
            float dy = w00 * (softVerts[a].y - softRest[a].y) + w10 * (softVerts[a + 1].y - softRest[a + 1].y) + w01 * (softVerts[a + softN].y - softRest[a + softN].y) + w11 * (softVerts[a + softN + 1].y - softRest[a + softN + 1].y);
            l.verts[i].x += dx; l.verts[i].y += dy;
        }
    }

    void DrawNeck()
    {
        if (neck == null) return;
        // 首かしげ・頭のゆれ(OpenekoMotion が頭の支点を回す分)も、首と頭の境目の曲がりに足す
        float roll = 0f, mx = 0f, my = 0f;
        if (headPivot != null)
        {
            roll = -LDRigMeshTools.DeltaZ(headRot, headPivot.localRotation); var d = headPivot.localPosition - headPos; mx = d.x; my = d.y;
        }
        float rn = rot[B("Neck", -1)], turn = rn + rot[B("Head", -1)];
        var now = new float[] { rn, turn, roll, mx, my }; if (!Changed(ref lastNeck, now) && lastCollar == collar) return; lastCollar = collar;
        var l = neckLayer; var dl = l.src.transform.InverseTransformVector(neckPivot != null ? neckPivot.TransformVector(new Vector3(mx, my, 0f)) : new Vector3(mx, my, 0f)); float det = l.lxx * l.lyy - l.lyx * l.lxy;
        double ix = (l.lyy * dl.x - l.lyx * dl.y) / det, iy = (l.lxx * dl.y - l.lxy * dl.x) / det;
        // 頭の回る中心の今の場所: 頭の支点の動き(首かしげ・うなずき)→ 全身リグの頭 → 首、の順に重ねる。首の上の端は、いつも頭と同じ所・同じ向き
        double c = Math.Cos(roll), s = Math.Sin(roll), dx = neck[2] - neck[4], dy = neck[3] - neck[5], qx = neck[4] + c * dx - s * dy + ix - neck[2], qy = neck[5] + s * dx + c * dy + iy - neck[3];
        LDRigNeck.Place(neck[0], neck[1], neck[2], neck[3], rn, out double nx, out double ny); c = Math.Cos(turn); s = Math.Sin(turn); nx += c * qx - s * qy; ny += s * qx + c * qy;
        Array.Copy(l.x, l.ox, l.x.Length); Array.Copy(l.y, l.oy, l.y.Length); LDRigNeck.Pose(l.ox, l.oy, neck[0], neck[1], neck[2], neck[3], nx, ny, turn + roll);
        if (collarL != null) LDRigCollar.Hold(l.x, l.ox, collarL, collarR, collar);   // 襟より下の首の縁は、立ち姿の位置より内側へ入れない
        for (int i = 0; i < l.x.Length; i++) { float ex = l.ox[i] - l.x[i], ey = l.oy[i] - l.y[i]; l.verts[i] = new Vector3(l.rest[i].x + l.lxx * ex + l.lyx * ey, l.rest[i].y + l.lxy * ex + l.lyy * ey, l.rest[i].z); }
        l.mesh.vertices = l.verts; l.mesh.RecalculateBounds();
    }

    // ---------------------------------------------------------------- 終わる
    static void Kill(Layer l) { if (l.go != null) { l.go.transform.SetParent(null, false); Destroy(l.go); } LDRigMeshTools.Kill(l.mesh); LDRigMeshTools.Kill(l.mat); LDRigMeshTools.Kill(l.tex); }

    void Exit()
    {
        on = false; ReleaseTargets(); Face(null, null); if (face != null) { face.ReleaseFace(); face = null; }
        for (int i = moved.Count - 1; i >= 0; i--) { var m = moved[i]; if (m.t == null || m.parent == null) continue; m.t.SetParent(m.parent, false); m.t.SetSiblingIndex(m.index); }
        moved.Clear(); foreach (var w in wraps) if (w.node != null) { w.node.SetParent(null, false); Destroy(w.node.gameObject); } wraps.Clear();   // 壊すのはフレームの終わりなので、先に並びから外す
        foreach (var l in layers) Kill(l); layers.Clear(); foreach (var s in madeSprites) LDRigMeshTools.Kill(s); madeSprites.Clear(); art = null; bentParts.Clear(); fores.Clear(); legsOn = false; if (neckLayer != null) Kill(neckLayer); neckLayer = null; neck = null;
        for (int i = 0; i < shadows.Count; i++) if (shadows[i] != null) shadows[i].show = shadowShow[i]; shadows.Clear(); shadowShow.Clear();
        for (int i = hidden.Count - 1; i >= 0; i--) if (hidden[i].r != null) hidden[i].r.enabled = hidden[i].on; hidden.Clear();
        if (neckBefore != null) { neckBefore.enabled = true; if (motion != null) motion.neck = neckBefore; neckBefore = null; }
        for (int s = 0; s < 2; s++)
        {
            var a = arms[s]; if (a == null || a.ik == null) { arms[s] = null; continue; }
            a.ik.ResetPose(); a.ik.mouse = a.mouse; a.ik.flexMaxDegrees = a.flex; a.ik.extensionMaxDegrees = a.ext; a.ik.abductionMaxDegrees = a.abd; a.ik.adductionMaxDegrees = a.add; if (a.hand != null) a.hand.fixedHand = a.fixedHand; if (a.fingers != null) { if (a.fingers.auto) { fingerSet[s] = a.fingers.Settings; DestroyImmediate(a.fingers); } else a.fingers.enabled = false; } arms[s] = null;
        }
        if (poke != null && pokeHeld) { poke.on = pokeOn; pokeHeld = false; }
        for (int i = 0; i < 6; i++) if (handles[i] != null) { handles[i].SetParent(null, false); Destroy(handles[i].gameObject); handles[i] = null; }
        softMesh = null; soft = null; core = null; Idle();
    }

    // ---------------------------------------------------------------- 表情と手の形
    // 身ぶりの間は、する側の手の形を身ぶりの割り付けで替える。その形の絵が無い手は、いちばん近い形の絵で代わりにする
    static readonly string[] Instead = { "peace", "open", "good", "fist", "heart", "point", "ok", "open", "side", "open", "present", "open" };
    void Hands()
    {
        var act = poses != null && poses.enabled ? poses.Act : null;
        for (int s = 0; s < 2; s++)
        {
            var a = arms[s]; if (a == null || a.hand == null) continue; string w = a.faceHand ?? a.fixedHand;
            if (act != null)
            {
                string h = s == poses.ActSide ? act.Hand : ""; w = a.fixedHand;
                if (h != "") { if (!Knows(a.hand, h)) for (int i = 0; i < Instead.Length; i += 2) if (Instead[i] == h) { h = Instead[i + 1]; break; } if (Knows(a.hand, h)) w = h; }
            }
            else if (w == a.fixedHand && poses != null && poses.enabled && poses.Raised(s) && Knows(a.hand, "open")) w = "open";
            a.hand.fixedHand = w;
            if (a.fingers == null) continue; bool me = act != null && s == poses.ActSide; var v = me ? act.v : null;
            // 握る途中の形は、ふだんの手だけに使う(握りこぶしなどの絵に替わった後は、その絵のまま開く)
            a.fingers.Set(v, LDGestureRun.Curl, LDGestureRun.Fan, me ? v[LDGestureRun.Grip] : 0, me ? v[LDGestureRun.Side] : 0);
        }
    }
    // 手の絵に指の骨がある時は、指を曲げる網目(LDFingers)を付ける
    readonly float[][] fingerSet = new float[2][];   // 切って入れ直しても、再生中に変えた数字を残す
    void Fingers(Arm a, LDRigAsset r)
    {
        if (a.hand == null || a.hand.hands == null) return; string bone = Side(a.side) + "Hand"; LDRigDataPart part = null; foreach (var q in r.parts) if (q.bone == bone && q.method == "swap") part = q; if (part == null) return;
        var src = new List<SpriteRenderer>(); var P = new List<Vector2[][]>(); var I = new List<int[]>(); var R = new List<float[]>(); int bones = 0;
        foreach (var h in a.hand.hands)
        {
            if (h == null || h.renderer == null || h.renderer.sprite == null) continue; LDRigDataVariant v = null; foreach (var q in part.variants) if (q.swapName == h.name) v = q; if (v == null) continue;
            int n = v.fingers != null ? v.fingers.Length : 0; bones += n; var p = new Vector2[n][]; var id = new int[n]; var rr = new float[n]; var sp = h.renderer.sprite; float ppu = sp.pixelsPerUnit;
            for (int i = 0; i < n; i++)
            {
                var f = v.fingers[i]; id[i] = f.id; rr[i] = f.radius / ppu; p[i] = new Vector2[f.points.Length];
                for (int j = 0; j < p[i].Length; j++) { float x = f.points[j].x - v.position.x, y = f.points[j].y - v.position.y; if (v.flip) x = v.size.x - x; p[i][j] = new Vector2((x - sp.pivot.x) / ppu, (sp.rect.height - y - sp.pivot.y) / ppu); }
            }
            src.Add(h.renderer); P.Add(p); I.Add(id); R.Add(rr);
        }
        if (bones == 0) return; a.fingers = a.hand.GetComponent<LDFingers>(); if (a.fingers == null) { a.fingers = a.hand.gameObject.AddComponent<LDFingers>(); a.fingers.auto = true; if (fingerSet[a.side] != null) a.fingers.Settings = fingerSet[a.side]; }
        a.fingers.enabled = true; a.fingers.Build(a.ik.wrist, src.ToArray(), P.ToArray(), I.ToArray(), R.ToArray());
    }
    // 身ぶりの間の、目・眉の動き。Inspector の値は触らず、自分が足した分だけを入れ替える
    readonly float[] eyeAdd = new float[7];
    void Eyes()
    {
        if (ldFace == null) return; var act = poses != null && poses.enabled ? poses.Act : null; float gx = 0, gy = 0, l = 0, r = 0, b = 0, bi = 0, sm = 0;
        if (act != null)
        {
            bool right = poses.ActSide == 1; var v = act.v; float lim = ldFace.gazeLimit;   // 割り付けは左手(画面の右)で書いてあるので、右手の時は左右を入れ替える
            gx = (right ? -1f : 1f) * lim * (float)v[LDGestureRun.GazeX]; gy = lim * (float)v[LDGestureRun.GazeY]; b = 3f * (float)v[LDGestureRun.Brow]; bi = 3f * (float)v[LDGestureRun.BrowIn];
            l = 1f - (float)v[right ? LDGestureRun.LidL : LDGestureRun.LidR]; r = 1f - (float)v[right ? LDGestureRun.LidR : LDGestureRun.LidL]; sm = Mathf.Clamp01(Mathf.Max(l, r));   // 閉じる時は、笑った目の形で
        }
        ldFace.gaze += new Vector2(gx - eyeAdd[0], gy - eyeAdd[1]); ldFace.lidAddL += l - eyeAdd[2]; ldFace.lidAddR += r - eyeAdd[3]; ldFace.browHeightAdd += b - eyeAdd[4]; ldFace.browInnerAdd += bi - eyeAdd[5]; ldFace.smileAdd += sm - eyeAdd[6];
        eyeAdd[0] = gx; eyeAdd[1] = gy; eyeAdd[2] = l; eyeAdd[3] = r; eyeAdd[4] = b; eyeAdd[5] = bi; eyeAdd[6] = sm;
    }
    static bool Knows(LDHandSwitch s, string n) { foreach (var q in s.hands) if (q != null && q.name == n) return true; return false; }

    void Face(EmotionFace f, LDPoseData p)
    {
        if (ldFace != null && !keepExpression && (f != null || faceSet)) ldFace.expression = f != null ? f.expression : LDFace.Expression.Normal;
        for (int s = 0; s < 2; s++)
        {
            var a = arms[s]; if (a == null || a.hand == null) continue;
            string h = f == null || p == null ? "" : s == 0 ? f.leftHand : f.rightHand; bool known = false; if (!string.IsNullOrEmpty(h)) foreach (var q in a.hand.hands) if (q != null && q.name == h) known = true;
            a.hand.fixedHand = a.faceHand = known ? h : a.fixedHand;
        }
        faceSet = f != null; poseWasOn = false;
    }

    // ---------------------------------------------------------------- マウスでつかんで動かす・ボタン
    void Bind(int i, Transform t)
    {
        if (i == 0) solver.headTarget = t; else if (i == 1) solver.hipsTarget = t; else if (i == 2) solver.leftHandTarget = t; else if (i == 3) solver.rightHandTarget = t;
        else if (i == 4) { solver.leftFootTarget = t; solver.leftFootPlanted = t != null ? 0f : 1f; } else { solver.rightFootTarget = t; solver.rightFootPlanted = t != null ? 0f : 1f; }
    }
    /// <summary>つかんで動かした目標をすべて外す。</summary>
    public void ReleaseTargets() { for (int i = 0; i < 6; i++) { if (used[i] && solver != null) Bind(i, null); used[i] = false; } drag = -1; }

    /// <summary>頭・腰・手・足の目標を、元絵の画素で置く(what: Head・Hips・LeftHand・RightHand・LeftFoot・RightFoot)。動かせない所なら false。</summary>
    public bool SetTarget(string what, double x, double y)
    {
        int i = Array.IndexOf(HandleBones, what); if (!on || i < 0 || !Free(i)) return false;
        Handle(i).position = solver.FromImage(x, y); if (!used[i]) { used[i] = true; Bind(i, handles[i]); }
        return true;
    }
    Transform Handle(int i) { if (handles[i] == null) { handles[i] = new GameObject("リグの目標 " + HandleBones[i]).transform; handles[i].SetParent(transform, false); } handles[i].rotation = transform.rotation; return handles[i]; }

    // 動かせる所か(分かれた腕の無い手、絵の外の足は、つかめない)
    bool Free(int i)
    {
        if (i < 2) return true; int s = i % 2; if (i < 4) return arms[s] != null && core.arms[s] != null && !core.arms[s].locked;
        return legFree[s] && core.legs[s] != null && !core.legs[s].locked;
    }
    bool HandlePoint(int i, out Vector3 p)
    {
        p = Vector3.zero; if (!Free(i)) return false; string b = HandleBones[i]; if (i >= 2 && B(b, -1) < 0) return false;
        if (!core.Segment(b, out double ax, out double ay, out _, out _)) return false; p = solver.FromImage(ax, ay); return true;
    }

    void Handles()
    {
        if (Input.GetKeyDown(resetKey)) { ReleaseTargets(); SetEmotion(""); }
        var c = cam ? cam : Camera.main; if (!mouse || c == null) { Poke(false); return; }
        var m = Input.mousePosition; m.z = Mathf.Abs(c.transform.position.z - transform.position.z); var w = c.ScreenToWorldPoint(m); w.z = transform.position.z;
        int near = -1; if (drag < 0) { float best = grabRadius * (float)core.U / ppu * Mathf.Abs(transform.lossyScale.y); for (int i = 0; i < 6; i++) if (HandlePoint(i, out var p)) { p.z = w.z; float d = (p - w).magnitude; if (d < best) { best = d; near = i; grab = p - w; } } }
        if (near >= 0 && Input.GetMouseButtonDown(0)) { drag = near; var h = Handle(drag); h.position = w + grab; if (!used[drag]) { used[drag] = true; Bind(drag, h); } }
        if (Input.GetMouseButtonUp(0)) drag = -1;
        if (drag >= 0) handles[drag].position = w + grab;
        Poke(drag >= 0 || near >= 0);
    }
    // つかめる所の上では、髪や布をつまむ試し(LDPoke)を休ませる(スカートと腰を同時につかまないように)
    void Poke(bool hold)
    {
        if (poke == null || hold == pokeHeld || Input.GetMouseButton(0) && !hold) return;
        if (hold) { if (Input.GetMouseButton(0) && drag < 0) return; pokeOn = poke.on; poke.on = false; } else poke.on = pokeOn; pokeHeld = hold;
    }

    void OnGUI()
    {
        if (!showButtons) return;
        float y = 10f; if (GUI.Button(new Rect(10f, y, 150f, 26f), useRig ? "全身リグ: 使う" : "全身リグ: 使わない")) useRig = !useRig;
        if (!on) return;
        y += 34f; if (GUI.Button(new Rect(10f, y, 150f, 26f), "ふだん")) { ReleaseTargets(); SetEmotion(""); }
        if (poses != null && poses.poses != null) foreach (var p in poses.poses) { if (p == null) continue; y += 30f; if (GUI.Button(new Rect(10f, y, 150f, 26f), p.name)) { ReleaseTargets(); SetEmotion(p.name); } }
        y += 36f; GUI.Label(new Rect(10f, y, 420f, 60f), "頭・手・腰・足の丸をつかむと動きます。" + resetKey + " で戻ります。" + (Status == "" ? "" : "\n" + Status));
        var c = cam ? cam : Camera.main; if (!mouse || c == null) return;
        for (int i = 0; i < 6; i++) if (HandlePoint(i, out var q)) { var s = c.WorldToScreenPoint(q); GUI.Label(new Rect(s.x - 8f, Screen.height - s.y - 11f, 22f, 22f), "◎"); }
    }
}
