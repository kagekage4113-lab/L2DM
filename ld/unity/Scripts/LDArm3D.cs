// 立体の腕。2D の体に、3D の腕と手(MakeHuman の CC0 の形)と、絵を貼った袖の筒を付ける。作り方・出どころ: LD_claude/Rig/arm3d/README.md
//   使い方: メニュー LD > 20 立体の腕 でアバターに付けるだけ。再生中だけ働き、シーンの中身は書き換えない。「立体の腕を使う」を切ると、前の平たい腕へ戻る。
//   動かし方は今までと同じ: SetEmotion("wave")・SetEmotion("前ならえ") など。姿勢の一覧(ld_arm3d_poses.json)に名前があれば、その立体の姿勢をする。
//   名前が無い動き(ダンス、マウスでつかむ、ふだんの立ち姿)は、平面の腕の骨(LDArmIK)の向きを立体の腕へ写す。
//   どちらの目標へも、肩 → ひじ → 手首 → 指の順に少し遅れて、ばねのように追いつく。
//   平たい腕は消さずに隠すだけなので、LDArmIK・LDRigPlayer・LDPosePlayer はそのまま働く。
//   腕が体と1枚の絵のキャラは、腕を切り離した体の絵(arm3d.py が作る)に、再生中だけ替える。キャラ名で分ける処理は無い。
// 実行順: LDRigPlayer(180)・LDArmIK(190)・腕の網目(200)の後。
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Openeko;

[DefaultExecutionOrder(420)]
[DisallowMultipleComponent]
public sealed class LDArm3D : MonoBehaviour
{
    [Tooltip("オフにすると、前の平たい腕へ戻ります。再生中に切り替えて見比べられます。")]
    [LDLabel("立体の腕を使う")] public bool use3D = true;

    [Header("腕の形と太さ")]
    [Tooltip("腕の太さ。1 で、元の3Dの形をそのままの割合で使います。")]
    [LDLabel("腕の太さ", .5f, 1.5f)] public float thickness = .86f;
    [LDLabel("手の大きさ", .6f, 1.4f)] public float handSize = 1f;

    [Header("動き")]
    [Tooltip("目標の姿勢へ追いつく速さ。大きいほどきびきび動きます。")]
    [LDLabel("追いつく速さ(1 が標準)", .3f, 2.5f)] public float speed = 1f;
    [Tooltip("肩 → ひじ → 手首 → 指の順に遅れる強さ。0 で全部が同時に動きます。")]
    [LDLabel("先へ行くほど遅れる強さ(1 が標準)", 0f, 2f)] public float follow = 1f;
    [Tooltip("手を上げ下げする時に、前腕が真横へ振り出さず、体の前を通る強さ。0 で一番近い道を通ります。")]
    [LDLabel("上げ下げで体の前を通る強さ", 0f, 1f)] public float forward = 1f;
    [Tooltip("腕を上げた時に、肩(鎖骨)も一緒に上がる角度。人は腕を真上へ上げると、肩も上がります。0 で肩は動きません。")]
    [LDLabel("腕を上げた時に肩も上がる角度(度)", 0f, 35f)] public float shoulderLift = 12f;
    [LDLabel("立っている時の腕の揺れ(1 が標準)", 0f, 3f)] public float idle = 1f;
    [LDLabel("振る大きさ(1 が標準)", 0f, 2f)] public float swingSize = 1f;

    [Header("見た目")]
    [Tooltip("輪郭の線の太さ。元の絵の画素(横 1728 の絵での px)。")]
    [LDLabel("線の太さ(px)", 0f, 5f)] public float lineWidth = 1.7f;
    [Tooltip("小さく映した時に、線がこれより細くならないようにします。細すぎると点線に見えます。")]
    [LDLabel("画面での線の細さの下限(px)", 0f, 3f)] public float lineMinPx = 1.1f;
    [Tooltip("腕のふちのぎざぎざをなめらかにします(再生中だけ、画質の設定のアンチエイリアスを4にします)。")]
    [LDLabel("ふちをなめらかにする")] public bool smooth = true;
    [LDLabel("肌の線の色")] public Color skinLine = new Color(.24f, .17f, .17f);
    [LDLabel("袖の線の色")] public Color clothLine = new Color(.2f, .2f, .24f);
    [Tooltip("腕が袖に重なる所・袖が腕にかぶる所の、細い影の濃さ。0 で消えます。")]
    [LDLabel("重なりの影の濃さ", 0f, 1f)] public float contact = .8f;
    [LDLabel("重なりの影のずれ(px)", 0f, 20f)] public float contactShift = 7f;
    [Tooltip("肌の影が始まる所。大きいほど影が広くなります。")]
    [LDLabel("影の広さ", -.6f, .8f)] public float shadeAt = .12f;
    [LDLabel("影の境のやわらかさ", .01f, .5f)] public float shadeSoft = .1f;
    [Tooltip("手の影が始まる所。手の影は腕より少なくして、描いた絵の手のように平らに塗ります。大きいほど影が広くなります。")]
    [LDLabel("手の影の広さ", -.5f, .95f)] public float handShadeAt = .45f;
    [Tooltip("手前へ出た腕が大きく見える強さ。0 で大きさが変わりません。")]
    [LDLabel("遠近の強さ(1 が標準)", 0f, 2f)] public float perspective = 1f;
    [LDLabel("体の後ろへ回った腕を隠す")] public bool behindBody = true;

    [Header("肩のつなぎ目")]
    [Tooltip("胸から上腕までを、元の絵のまま1枚の布のように曲げて、付け根の切れ目を無くします。オフにすると、前の筒だけのつなぎ方に戻ります。")]
    [LDLabel("肩を1枚の布でつなぐ")] public bool useYoke = true;
    [Tooltip("腕を上げた時に、布が元の形(ふくらみ・しわ)を守る強さ。0 で、なめらかに引き伸ばすだけになります。")]
    [LDLabel("肩の布が形を守る強さ", 0f, 1f)] public float yokeStiff = 1f;
    [Tooltip("腕を上げた時に、胸の横から上腕までの、わきの線をなめらかに張る強さ。0 で、わきの下に角(くびれ)が残ります。")]
    [LDLabel("腕を上げた時の、わきの張り", 0f, 1.5f)] public float web = 1f;
    [Tooltip("腕を横や上へ上げた時に、肩から上腕の上側までを丸くふくらませる強さ。0 で、肩の角のすぐ外がくぼみます。")]
    [LDLabel("腕を上げた時の、肩のふくらみ", 0f, 1.5f)] public float deltoid = 1f;

    [Header("指の関節(ゴム手袋に見えないように)")]
    [Tooltip("指が曲がる所の長さ。指の太さが1。小さいほど関節でかくっと折れ、大きいほど管のようにしなります。0 で元の網目のまま(線も付きません)。")]
    [LDLabel("関節の曲がる長さ", 0f, 2.5f)] public float fingerFold = 1.2f;
    [Tooltip("手の網目の細かさ。大きいほど輪郭がなめらかになり、少し重くなります。")]
    [LDLabel("手の輪郭のなめらかさ(0〜2)", 0f, 2f)] public int handSmooth = 1;
    [Tooltip("指の太さ。1 で、お手本の手の絵8枚から測った太さ。")]
    [LDLabel("指の太さ(1 がお手本の絵)", .6f, 1.4f)] public float fingerThick = 1f;
    [Tooltip("指を曲げた時に、節とこぶしの角が外へ出る量。")]
    [LDLabel("曲げた関節の出っぱり", 0f, .4f)] public float fingerBone = .03f;
    [Tooltip("指を、先へ行くほど細くする量。0 で元の太さ。")]
    [LDLabel("指先の細さ", 0f, .5f)] public float fingerTaper = 0f;
    [Tooltip("爪に付ける、うすい色の濃さ。0 で爪を描きません。")]
    [LDLabel("爪の色の濃さ", 0f, 1f)] public float nailTint = .6f;
    [LDLabel("爪のふちの線の濃さ", 0f, 1f)] public float nailInk = 0f;
    [Tooltip("親指の付け根を囲む、手のひらの線1本。")]
    [LDLabel("手のひらの線の濃さ", 0f, 1f)] public float palmInk = 0f;
    [Tooltip("手のひらを横切る、うすい線2本。")]
    [LDLabel("手のひらの薄い線の濃さ", 0f, 1f)] public float palmSoftInk = 0f;
    [Tooltip("指の関節のしわ。入れると写実になります。Live2D の手は、ふつう描きません。")]
    [LDLabel("指の節のしわの濃さ(ふだんは 0)", 0f, 1f)] public float jointInk = 0f;
    [Tooltip("オンで、サインの形になった時に、指と指の間の線を、お手本の絵に合わせます(足りない線が伸び、余計な線が消えます)。")]
    [LDLabel("指の間の線をお手本に合わせる")] public bool seamLines = true;
    [LDLabel("手の線の太さ(輪郭線が1)", 0f, 2f)] public float creaseWidth = 1f;

    [Header("手の絵(ピース・いいね など。描いた手の形を、立体の手のお手本にする)")]
    [Tooltip("オンで、立体の指を、描いた絵の指の長さと位置へ寄せます。手はずっと同じ立体の手のままです。")]
    [LDLabel("絵の手の形に寄せる")] public bool useHandArt = true;
    [Tooltip("サインの形になった時に、指の並び・太さ・手のひらを、お手本の絵の形へ直す強さ。0 で関節の角度だけの形。")]
    [LDLabel("お手本の形に直す強さ", 0f, 1f)] public float handShape = 1f;
    [Tooltip("オンで、手首から先を絵そのものに入れ替えます。塗りが変わるので、入れ替わりが目に付きます。")]
    [LDLabel("絵そのものに入れ替える(ふだんはオフ)")] public bool swapHandArt = false;
    [LDLabel("絵の手の大きさ", .6f, 1.6f)] public float handArtSize = .94f;
    [Tooltip("立体の手と絵の手が入れ替わる時間。この間、2つの手は同じ形に重なっています。")]
    [LDLabel("絵の手と入れ替わる時間(秒)", 0f, .4f)] public float handArtFade = .12f;
    [Tooltip("立体の指の形が、絵の指の形へなじむ時間。")]
    [LDLabel("絵の指の形へなじむ時間(秒)", .01f, .6f)] public float handArtMorph = .16f;
    [Tooltip("指の関節が、絵の形からどれだけずれている間まで絵の手を使うか(手首の太さが1)。大きいほど、早くから絵の手になり、絵の指が大きく動きます。")]
    [LDLabel("絵の指が動いてよい大きさ", .1f, 1.5f)] public float handArtMove = .6f;

    [Header("試す")]
    [Tooltip("姿勢の名前(wave・前ならえ・両手でハート など)を入れると、その形を続けます。空で、いつもの動きです。")]
    [LDLabel("試す姿勢の名前(空でふだん)")] public string testPose = "";

    [Header("素材(メニュー LD > 20 立体の腕 が入れます)")]
    [LDLabel("キャラの腕(arm3d.json)")] public TextAsset armJson;
    [LDLabel("腕と手の形(ld_arm3d.json)")] public TextAsset meshJson;
    [LDLabel("姿勢の一覧(ld_arm3d_poses.json)")] public TextAsset posesJson;
    [LDLabel("画面の左の袖の絵(arm_L)")] public Texture2D sleeveL;
    [LDLabel("画面の右の袖の絵(arm_R)")] public Texture2D sleeveR;
    [LDLabel("画面の左の肩の布の絵(shoulder_L)")] public Texture2D shoulderL;
    [LDLabel("画面の右の肩の布の絵(shoulder_R)")] public Texture2D shoulderR;
    [LDLabel("肩の布のシェーダー(LD/Arm3DShoulder)")] public Shader shoulderShader;
    [LDLabel("体の丸み(depth)")] public Texture2D depth;
    [LDLabel("手の絵をまとめた絵(ld_arm3d_hands.png)")] public Texture2D handsArt;
    [LDLabel("手の絵の位置(ld_arm3d_hands.json)")] public TextAsset handsJson;
    [LDLabel("手の絵のシェーダー(LD/Arm3DHand)")] public Shader handShader;
    [LDLabel("手の線のシェーダー(LD/Arm3DCrease)")] public Shader creaseShader;
    [LDLabel("シェーダー(LD/Arm3D)")] public Shader shader;
    [LDLabel("線と影のシェーダー(LD/Arm3DLine)")] public Shader lineShader;
    [Tooltip("腕が体と1枚の絵のキャラだけ。")]
    [LDLabel("腕を切り離した体の絵(body_rest)")] public Texture2D body;
    [LDLabel("腕も脚も切り離した体の絵(body_rest_legs)")] public Texture2D bodyLegs;
    [LDLabel("腕を切り離した時の rig.json")] public TextAsset rigJson;

    /// <summary>動かせなかった時の理由(日本語)。</summary>
    public string Status { get; private set; } = "";
    /// <summary>今動いているか。</summary>
    public bool Running { get { return on; } }
    /// <summary>今している立体の姿勢の名前(無い時は空)。</summary>
    public string PoseName { get { return pose != null ? pose.name : ""; } }
    /// <summary>腕(0: 画面の左、1: 画面の右。確かめ用)。</summary>
    /// <summary>腕(0: 画面の左、1: 画面の右)の肩の布。使っていない時は null(確かめ用)。</summary>
    public LDArm3DYoke Yoke(int i) { var l = Limb(i); return l != null && l.useYoke ? l.yoke : null; }
    public LDArm3DLimb Limb(int i) { return on && sides[i] != null ? sides[i].limb : null; }

    /// <summary>手を当てる姿勢で、手首が求めた場所からどれだけずれているか(腕の長さが1。当てる姿勢でない時は 0。確かめ用)。</summary>
    public double ReachError(int i) { var s = sides[i]; var q = on ? SideOf(s) : null; return q == null || string.IsNullOrEmpty(q.at) ? 0 : (s.limb.Joint(LDArm3DLimb.Hand) + s.limb.shift - s.limb.wanted).Length / (s.limb.lu + s.limb.ll); }

    sealed class Side3
    {
        public Mesh stub, yoke; public Material rootM, yokeM; public MeshRenderer rootR, yokeR; public Vector3[] rv, rn, yv; public Vector2[] r2, ru, y2; public int rootCount; public bool ahead;
        public LDArm3DLimb limb; public LDArm3DSpring spring; public LDM3[] goal = new LDM3[LDArm3DLimb.Bones], flat = new LDM3[LDArm3DLimb.Bones]; public LDArmIK ik; public Transform root, node; public int order; public float sx, unit, tilt; public Vector3 s0; public double wristRest; public Texture2D tex;
        public Mesh skin, cloth; public Vector3[] sv, sn, cv, cn; public Vector2[] s2, c2, cu; public float[] uvs; public Material skinM, clothM, skinL, clothL; public MeshRenderer skinR, clothR, skinLR, clothLR; public bool high, front; public double settle;
        public LDArm3DHandPic art; public float artOn; public bool cut; public int[] triCut; public Mesh crease, seamMesh; public Material seamM; public MeshRenderer seamR; public Vector3[] wv, wn; public Vector2[] wu, w2; public Material creaseM; public MeshRenderer creaseR; public Vector3[] lv, ln; public Vector2[] lu, l2; public Mesh hand; public Material handM; public MeshRenderer handR; public Vector3[] hv; public Vector2[] hu, h2; public double artWide, artFace; public readonly LDM3[] aim = new LDM3[LDArm3DLimb.Bones]; public readonly double[] now20 = new double[40], aim20 = new double[40], bend = new double[40], warp = new double[40]; public int seams; public float seamOn, spotOn; public LDArm3DHandPic spotArt; public Vector2[] su; public bool aimed, bent; public readonly List<Renderer> hidden = new List<Renderer>();
    }
    readonly Side3[] sides = new Side3[2]; bool on, failed, madeArms; LDArm3DFile file; LDArm3DMesh mesh; LDArm3DPoses poses; LDArm3DHands hands; LDRigPlayer player; LDPosePlayer posePlayer; bool builtY; float builtT, builtH, builtF, builtN, builtB, builtS; int builtR = -1; LDArm3DMesh fine;
    LDArm3DPose pose; bool swap; double poseTime; double clock; int frontOrder; double chin; Vector4 canvas; LDArmOverlap overlap; bool overlapOn;
    // 1枚の絵のキャラで、始める前へ戻す物
    SpriteRenderer bodySr; Sprite bodyBefore, bodyMade; LDRigAsset rigBefore; TextAsset rigJsonBefore; Texture2D restBefore; GameObject stash; readonly List<Transform> stashed = new List<Transform>(); readonly List<Transform> stashedFrom = new List<Transform>(); readonly List<int> stashedAt = new List<int>(); readonly List<GameObject> made = new List<GameObject>();
    int lookKey, bodyOrder; bool quitting; void OnApplicationQuit() { quitting = true; }

    void OnEnable() { failed = false; if (use3D && !on) Begin(); }
    void OnDisable() { if (!quitting && gameObject.activeInHierarchy) End(); }
    void OnDestroy() { Plain(); Clean(); }
    int aaBefore = -1; void Plain() { if (aaBefore >= 0) QualitySettings.antiAliasing = aaBefore; aaBefore = -1; }

    void Update()
    {
        if (on && (builtT != thickness || builtH != handSize || builtY != useYoke || builtF != fingerFold || builtN != fingerThick || builtB != fingerBone || builtS != fingerTaper || builtR != handSmooth)) Build();
        if (use3D && !on && !failed) Begin(); else if (!use3D && on) End(); if (!use3D) failed = false;
    }

    bool Fail(string why) { failed = true; Status = why; Debug.LogWarning("LD 立体の腕: " + why, this); return false; }

    // ---------------------------------------------------------------- 始める・戻す
    bool Begin()
    {
        if (armJson == null || meshJson == null || posesJson == null) return Fail("素材が入っていません。メニュー LD > 20 立体の腕 を使ってください。");
        try { file = JsonUtility.FromJson<LDArm3DFile>(armJson.text); mesh = JsonUtility.FromJson<LDArm3DMesh>(meshJson.text); poses = JsonUtility.FromJson<LDArm3DPoses>(posesJson.text); } catch (Exception e) { return Fail("JSON を読めません。" + e.Message); }
        if (file == null || file.arms == null || file.arms.Length != 2 || mesh == null || mesh.x.Length == 0) return Fail("腕のデータがありません。python ld/rig/arm3d.py build を動かし直してください。");
        hands = null; if (handsArt != null && handsJson != null) { try { hands = JsonUtility.FromJson<LDArm3DHands>(handsJson.text); } catch (Exception e) { Debug.LogWarning("LD 立体の腕: 手の絵の JSON を読めないので、立体の手を使います。" + e.Message, this); } }
        player = GetComponent<LDRigPlayer>(); posePlayer = GetComponent<LDPosePlayer>(); if (player != null) player.Restart();   // 部品の並びを替える前に、全身リグを一度外す(次のフレームで入り直す)
        if (file.cut && !MakeArms()) return false;
        if (!Find()) { Undo(); return Fail("腕の骨(LDArmIK)が見つかりません。"); }
        overlap = GetComponentInChildren<LDArmOverlap>(true); if (overlap != null) { overlapOn = overlap.enabled; overlap.enabled = false; }
        frontOrder = int.MinValue; foreach (var s in GetComponentsInChildren<SpriteRenderer>(true)) frontOrder = Math.Max(frontOrder, s.sortingOrder); frontOrder += 2; bodyOrder = int.MinValue; foreach (var s in GetComponentsInChildren<SpriteRenderer>(true)) if (s.name == "body") bodyOrder = s.sortingOrder;
        chin = double.MaxValue; on = true; if (smooth && QualitySettings.antiAliasing < 4) { aaBefore = QualitySettings.antiAliasing; QualitySettings.antiAliasing = 4; } Build(); Status = ""; return true;
    }

    void End()
    {
        if (!on) return; on = false; Plain(); if (player != null) { player.ArmLift[0] = player.ArmLift[1] = 0f; player.Restart(); } Clean();
        foreach (var s in sides) if (s != null) foreach (var r in s.hidden) if (r != null) r.forceRenderingOff = false;
        sides[0] = sides[1] = null; if (overlap != null) overlap.enabled = overlapOn; Undo();
    }

    // 平たい腕の骨: 分かれた腕の絵があるキャラは、その LDArmIK。画面の左右は、骨の場所で決める
    bool Find()
    {
        sides[0] = sides[1] = null; var all = GetComponentsInChildren<LDArmIK>(true); var inv = transform.worldToLocalMatrix;
        foreach (var ik in all)
        {
            if (ik == null || ik.shoulder == null || ik.elbow == null || ik.wrist == null || ik.shoulder.parent == null) continue;
            float x = inv.MultiplyPoint3x4(ik.shoulder.position).x; int k = x < 0f ? 0 : 1; if (sides[k] != null) continue; LDArm3DSleeve arm = null; foreach (var a in file.arms) if ((a.id == "L" ? 0 : 1) == k) arm = a; if (arm == null) continue;
            var s = sides[k] = new Side3 { ik = ik, root = ik.shoulder.parent, tex = k == 0 ? sleeveL : sleeveR }; s.sx = 1f; for (var t = s.root; t != null && t != transform; t = t.parent) if (t.localScale.x < 0f) s.sx = -s.sx;
            s.s0 = ik.shoulder.localPosition; float len = Vector2.Distance(new Vector2(arm.shoulder[0], arm.shoulder[1]), new Vector2(arm.elbow[0], arm.elbow[1])); s.unit = ((Vector2)ik.elbow.localPosition).magnitude / Mathf.Max(1e-4f, len);
            s.order = int.MinValue; foreach (var r in s.root.GetComponentsInChildren<Renderer>(true)) s.order = Math.Max(s.order, r.sortingOrder); if (s.order == int.MinValue) s.order = forearmOrder[k];
            s.wristRest = ik.wrist.localRotation.eulerAngles.z;
        }
        return sides[0] != null && sides[1] != null;
    }
    readonly int[] forearmOrder = { 2, 2 };

    // 腕が体と1枚の絵のキャラ: 体の絵を、腕を切り離した絵に替え、平たい腕の骨だけを作る
    bool MakeArms()
    {
        foreach (var s in GetComponentsInChildren<SpriteRenderer>(true)) if (s.name == "body") bodySr = s;
        if (bodySr == null || bodySr.sprite == null) return Fail("体の絵(body)が場面にありません。"); if (body == null || rigJson == null) return Fail("腕を切り離した体の絵か rig.json がありません。python ld/rig/arm3d.py build を動かし直してください。");
        if (GetComponentInChildren<LDArmIK>(true) != null) return true;   // もう腕の骨がある
        madeArms = true; float ppu = bodySr.sprite.pixelsPerUnit, k = 1f / (ppu * file.scale); bodyBefore = bodySr.sprite; bodyMade = Sprite.Create(body, new Rect(0, 0, body.width, body.height), new Vector2(.5f, .5f), ppu, 0, SpriteMeshType.FullRect); bodyMade.name = "body"; bodyMade.hideFlags = HideFlags.DontSave; bodySr.sprite = bodyMade;
        if (player != null) { rigBefore = player.rig; rigJsonBefore = player.rigJson; restBefore = player.bodyRest; player.rig = null; player.rigJson = rigJson; if (bodyLegs != null && player.bodyRest != null) player.bodyRest = bodyLegs; }
        var up = bodySr.transform.parent; var p = bodySr.transform.localPosition; var c = new Vector3(p.x - (file.bodyBox[0] + file.bodyBox[2] * .5f) / ppu, p.y + (file.bodyBox[1] + file.bodyBox[3] * .5f) / ppu, 0f);
        stash = new GameObject("LD 立体の腕: しまった絵"); stash.SetActive(false);
        for (int i = 0; i < 2; i++)
        {
            LDArm3DSleeve a = null; foreach (var q in file.arms) if ((q.id == "L" ? 0 : 1) == i) a = q; forearmOrder[i] = bodySr.sortingOrder + 2;
            foreach (var s in GetComponentsInChildren<SpriteRenderer>(true)) if (s.name == "forearm_" + a.id) { forearmOrder[i] = s.sortingOrder; stashed.Add(s.transform); stashedFrom.Add(s.transform.parent); stashedAt.Add(s.transform.GetSiblingIndex()); s.transform.SetParent(stash.transform, false); }
            // 画面の右の腕は、左右を逆にした入れ物の中に作る(腕の骨の計算が、左の腕と同じになる)
            bool flip = i == 1; Func<float[], Vector3> at = v => new Vector3((flip ? file.width * file.scale - v[0] : v[0]) * k, v[1] * k, 0f); var S = at(a.shoulder); var E = at(a.elbow); var W = at(a.wrist);
            var g = new GameObject("Arm_" + a.id) { hideFlags = HideFlags.DontSave }; made.Add(g); g.transform.SetParent(up, false); g.transform.localPosition = new Vector3(c.x + (flip ? file.width / ppu : 0f), c.y, 0f); g.transform.localScale = new Vector3(flip ? -1f : 1f, 1f, 1f);
            var sh = Child("肩の支点", g.transform, S); var el = Child("肘の支点", sh, E - S); var wr = Child("手首の支点", el, W - E); var hc = Child("手の中心", wr, (W - E) * .32f);
            g.SetActive(false); var ik = g.AddComponent<LDArmIK>(); ik.shoulder = sh; ik.elbow = el; ik.wrist = wr; ik.grabPoint = hc; ik.side = 1f; g.SetActive(true);
        }
        return true;
    }
    static Transform Child(string n, Transform p, Vector3 at) { var t = new GameObject(n) { hideFlags = HideFlags.DontSave }.transform; t.SetParent(p, false); t.localPosition = at; return t; }

    void Undo()
    {
        if (!madeArms) return; madeArms = false; foreach (var g in made) if (g != null) { g.transform.SetParent(null, false); Destroy(g); } made.Clear();
        for (int i = stashed.Count - 1; i >= 0; i--) if (stashed[i] != null && stashedFrom[i] != null) { stashed[i].SetParent(stashedFrom[i], false); stashed[i].SetSiblingIndex(stashedAt[i]); } stashed.Clear(); stashedFrom.Clear(); stashedAt.Clear(); if (stash != null) Destroy(stash);
        if (bodySr != null) bodySr.sprite = bodyBefore; Kill(bodyMade); if (player != null) { player.rig = rigBefore; player.rigJson = rigJsonBefore; player.bodyRest = restBefore; }
    }
    static void Kill(UnityEngine.Object o) { if (o != null) Destroy(o); }
    void Clean() { foreach (var s in sides) if (s != null) { Kill(s.skin); Kill(s.cloth); Kill(s.skinM); Kill(s.clothM); Kill(s.skinL); Kill(s.clothL); Kill(s.hand); Kill(s.handM); Kill(s.stub); Kill(s.rootM); Kill(s.yoke); Kill(s.yokeM); Kill(s.crease); Kill(s.creaseM); Kill(s.seamMesh); Kill(s.seamM); if (s.node != null) { s.node.SetParent(null, false); Destroy(s.node.gameObject); } s.node = null; } }

    // ---------------------------------------------------------------- 網目と絵の具
    void Build()
    {
        builtT = thickness; builtH = handSize; builtY = useYoke; if (fingerFold > 0f != builtF > 0f) fine = null; builtF = fingerFold; builtN = fingerThick; builtB = fingerBone; builtS = fingerTaper; if (fine == null || builtR != handSmooth) fine = fingerFold > 0f ? LDArm3DLimb.Refine(mesh, Mathf.Clamp(handSmooth, 0, 2)) : mesh; builtR = handSmooth; Clean(); if (shader == null) shader = Shader.Find("LD/Arm3D"); if (lineShader == null) lineShader = Shader.Find("LD/Arm3DLine");
        canvas = new Vector4(1f / (file.width * file.scale), 1f / (file.height * file.scale), 0f, 1f);
        for (int i = 0; i < 2; i++)
        {
            var s = sides[i]; var a = s.limb != null ? s.limb.src : null; foreach (var q in file.arms) if ((q.id == "L" ? 0 : 1) == i) a = q;
            var m = s.limb = new LDArm3DLimb(fine, a, thickness, handSize, fingerFold, fingerThick, fingerBone, fingerTaper); if (hands != null && fingerFold > 0f) m.PalmPoints(hands.palmAt); Rest(s); Array.Copy(s.flat, s.goal, s.goal.Length); if (s.spring == null) s.spring = new LDArm3DSpring(s.goal);
            s.node = new GameObject("立体の腕 " + a.id) { hideFlags = HideFlags.DontSave }.transform; s.node.SetParent(s.root, false); s.node.localPosition = new Vector3(s.s0.x, s.s0.y, 0f); s.node.localScale = new Vector3(s.sx, 1f, 1f);
            int n = m.skin.Length, c = m.cloth.Length; s.sv = new Vector3[n]; s.sn = new Vector3[n]; s.s2 = new Vector2[n]; s.cv = new Vector3[c]; s.cn = new Vector3[c]; s.c2 = new Vector2[c]; var uv = new Vector2[c]; for (int j = 0; j < c; j++) uv[j] = new Vector2(a.ringUv[2 * j], a.ringUv[2 * j + 1]); var h = new Vector2[n]; for (int j = 0; j < n; j++) h[j] = new Vector2(m.hollow[j], 0f);
            var mo = new Vector2[n]; for (int j = 0; j < n; j++) mo[j] = new Vector2((float)m.hand[j], (float)m.fore[j]); var co = new Vector2[c]; for (int j = 0; j < c; j++) co[j] = new Vector2(m.Mouth(j) ? 1f : 0f, .4f);   // 線を袖口の外まで出す点・線を手前へ寄せる割合
            MakeYoke(s, uv, co); s.skin = NewMesh("立体の腕 肌", s.sv, h, mo, m.tri); s.cloth = NewMesh("立体の腕 袖", s.cv, uv, co, s.yoke == null ? m.sleeveTri : Rings(m, m.RootRing, int.MaxValue));
            s.skinM = new Material(shader) { hideFlags = HideFlags.DontSave }; s.clothM = new Material(shader) { hideFlags = HideFlags.DontSave }; s.skinL = new Material(lineShader) { hideFlags = HideFlags.DontSave }; s.clothL = new Material(lineShader) { hideFlags = HideFlags.DontSave };
            s.clothM.mainTexture = s.tex; s.clothR = Put(s, "袖", s.cloth, s.clothM); s.skinR = Put(s, "肌", s.skin, s.skinM); s.clothLR = Put(s, "袖の線と影", s.cloth, s.clothL); s.skinLR = Put(s, "肌の線と影", s.skin, s.skinL); MakeHand(s); MakeCrease(s); MakeSeam(s); Look(s);
        }
    }
    // 肩の布と、その裏の筒(わきの下の側)。素材が無い時・オフの時は作らず、袖の筒だけでつなぐ
    void MakeYoke(Side3 s, Vector2[] uv, Vector2[] co)
    {
        var m = s.limb; var tex = s == sides[0] ? shoulderL : shoulderR; if (shoulderShader == null) shoulderShader = Shader.Find("LD/Arm3DShoulder"); m.useYoke = useYoke && m.yoke != null && tex != null && shoulderShader != null; s.stub = s.yoke = null; s.rootR = s.yokeR = null; if (!m.useYoke) return;
        int n = s.rootCount = (m.RootRing + 1) * m.src.ringSize, c = m.yoke.count; s.rv = new Vector3[n]; s.rn = new Vector3[n]; s.r2 = new Vector2[n]; s.ru = new Vector2[n]; s.yv = new Vector3[c]; s.y2 = new Vector2[c]; var u = new Vector2[c]; var e = new Vector2[c];
        for (int i = 0; i < c; i++) { int r = i / m.yoke.cols; u[i] = new Vector2(m.yoke.uv[2 * i], m.yoke.uv[2 * i + 1]); e[i] = new Vector2(m.src.sameCloth && (r == 0 || r == m.yoke.rows - 1) ? 0f : 1f, 0f); } var mo = new Vector2[n]; Array.Copy(co, mo, n);
        s.stub = NewMesh("立体の腕 袖の付け根", s.rv, s.ru, mo, Rings(m, 0, m.RootRing)); s.yoke = NewMesh("立体の腕 肩の布", s.yv, u, e, m.yoke.tri); s.rootM = new Material(shader) { hideFlags = HideFlags.DontSave }; s.rootM.mainTexture = s.tex; s.yokeM = new Material(shoulderShader) { hideFlags = HideFlags.DontSave }; s.yokeM.mainTexture = tex;
        s.rootR = Put(s, "袖の付け根", s.stub, s.rootM); s.yokeR = Put(s, "肩の布", s.yoke, s.yokeM);
    }
    static int[] Rings(LDArm3DLimb m, int from, int to) { var o = new List<int>(); var t = m.sleeveTri; int n = m.src.ringSize; for (int i = 0; i < t.Length; i += 3) { int a = Math.Min(t[i], Math.Min(t[i + 1], t[i + 2])) / n; if (a >= from && a < to) { o.Add(t[i]); o.Add(t[i + 1]); o.Add(t[i + 2]); } } return o.ToArray(); }
    static Mesh NewMesh(string name, Vector3[] v, Vector2[] uv, Vector2[] more, int[] tri) { var m = new Mesh { name = name, hideFlags = HideFlags.DontSave }; m.MarkDynamic(); m.vertices = v; m.normals = v; m.uv = uv; m.uv3 = more; m.triangles = tri; return m; }
    static MeshRenderer Put(Side3 s, string name, Mesh m, Material mat) { var g = new GameObject(name) { hideFlags = HideFlags.DontSave }; g.transform.SetParent(s.node, false); g.AddComponent<MeshFilter>().sharedMesh = m; var r = g.AddComponent<MeshRenderer>(); r.sharedMaterial = mat; r.shadowCastingMode = ShadowCastingMode.Off; r.receiveShadows = false; r.sortingLayerID = LayerOf(s); return r; }
    static int LayerOf(Side3 s) { foreach (var r in s.root.GetComponentsInChildren<Renderer>(true)) if (r.sortingLayerID != 0) return r.sortingLayerID; return 0; }

    static Color Rgb(float[] v) { return new Color(v[0], v[1], v[2], 1f); }
    void Look(Side3 s)
    {
        var a = s.limb.src; float u = s.unit;
        foreach (var m in new[] { s.skinM, s.clothM, s.skinL, s.clothL, s.rootM })
        {
            if (m == null) continue; bool cloth = m == s.clothM || m == s.clothL || m == s.rootM; m.SetFloat("_Cloth", cloth ? 1f : 0f); m.SetFloat("_Width", lineWidth * u); m.SetFloat("_MinPx", lineMinPx); m.SetColor("_Line", cloth ? clothLine : skinLine); m.SetFloat("_Range", 1600f);
            // 番号: 画面の左の肌 1・袖 2、右の肌 3・袖 4。影は相手の番号の所だけ、線は自分の番号でない所に描く
            int id = (s == sides[0] ? 0 : 2) + (cloth ? 2 : 1), no = 7; m.SetFloat("_Id", id); m.SetFloat("_Own", id); m.SetFloat("_Other", cloth ? id - 1 : id + 1); m.SetFloat("_Other2", cloth ? no : id ^ 2); m.SetFloat("_Other3", cloth ? no : (id ^ 2) + 1); m.SetFloat("_Px", u); m.SetVector("_CanvasST", canvas); m.SetTexture("_Depth", depth); m.SetFloat("_DepthMax", behindBody && depth != null ? file.depthMax : 0f);
        }
        if (s.creaseM != null) { var m = s.creaseM; m.SetColor("_Line", skinLine); m.SetColor("_Soft", Rgb(new[] { a.shade[0] + (skinLine.r - a.shade[0]) * .22f, a.shade[1] + (skinLine.g - a.shade[1]) * .22f, a.shade[2] + (skinLine.b - a.shade[2]) * .22f })); m.SetColor("_Nail", new Color(a.skin[0], a.skin[1] * .84f, a.skin[2] * .84f)); m.SetFloat("_Width", lineWidth * u); m.SetFloat("_MinPx", lineMinPx); m.SetFloat("_Range", 1600f); m.SetFloat("_Px", u); m.SetVector("_CanvasST", canvas); m.SetTexture("_Depth", depth); m.SetFloat("_DepthMax", behindBody && depth != null ? file.depthMax : 0f); }
        if (s.seamM != null) { var m = s.seamM; m.SetColor("_Line", clothLine); m.SetFloat("_Width", lineWidth * u); m.SetFloat("_MinPx", lineMinPx); m.SetFloat("_Range", 1600f); m.SetFloat("_Px", u); m.SetVector("_CanvasST", canvas); m.SetFloat("_DepthMax", 0f); }
        if (s.handM != null) { var m = s.handM; m.SetColor("_Base", Rgb(a.skin)); m.SetColor("_Shade", Rgb(a.shade)); m.SetColor("_Line", skinLine); m.SetFloat("_Range", 1600f); m.SetFloat("_Id", s == sides[0] ? 1 : 3); m.SetFloat("_Px", u); m.SetVector("_CanvasST", canvas); m.SetTexture("_Depth", depth); m.SetFloat("_DepthMax", behindBody && depth != null ? file.depthMax : 0f); }
        s.skinM.SetColor("_Base", Rgb(a.skin)); s.skinM.SetColor("_Shade", Rgb(a.shade)); s.skinM.SetFloat("_ShadeAt", shadeAt); s.skinM.SetFloat("_ShadeSoft", shadeSoft); s.skinM.SetFloat("_HandShadeAt", handShadeAt); var inside = a.inside != null && a.inside.Length == 3 ? Rgb(a.inside) : new Color(.62f, .62f, .74f); s.clothM.SetColor("_Base", Color.white); s.clothM.SetColor("_Shade", inside); if (s.rootM != null) { s.rootM.SetColor("_Base", Color.white); s.rootM.SetColor("_Shade", inside); }
        if (s.yokeM != null) { var m = s.yokeM; m.SetFloat("_Range", 1600f); m.SetFloat("_Id", s == sides[0] ? 2 : 4); m.SetFloat("_Px", u); m.SetFloat("_Width", 0f); m.SetVector("_CanvasST", canvas); m.SetTexture("_Depth", depth); m.SetFloat("_DepthMax", !a.sameCloth && behindBody && depth != null ? file.depthMax : 0f); }
        // 影: 肌の影は袖へ、袖の影は肌(ひじの側)へ落ちる
        s.skinL.SetColor("_Shadow", new Color(1f - .16f * contact, 1f - .16f * contact, 1f - .10f * contact)); s.clothL.SetColor("_Shadow", new Color(1f - .045f * contact, 1f - .16f * contact, 1f - .17f * contact)); s.skinL.SetFloat("_Shift", contactShift * u); s.clothL.SetFloat("_Shift", contactShift * u);
    }

    // ---------------------------------------------------------------- 動かす
    void LateUpdate()
    {
        if (!on) return; double dt = Mathf.Min(Time.deltaTime, .1f); clock += dt; Choose(dt);
        int key = (lineWidth, lineMinPx, skinLine.r, skinLine.g, skinLine.b, clothLine.r, clothLine.g).GetHashCode() * 31 + (clothLine.b, contact, contactShift, shadeAt, shadeSoft, behindBody, handShadeAt).GetHashCode(); bool looks = key != lookKey; lookKey = key;   // 見た目の数字が変わった時だけ入れ直す
        for (int i = 0; i < 2; i++)
        {
            var s = sides[i]; if (s.ik == null || s.node == null) { on = false; failed = true; return; }
            Clavicle(s); Goal(s); s.limb.Front(s.spring.Now, s.goal, forward); s.spring.Step(s.goal, dt, speed, follow); s.limb.yokeStiff = yokeStiff; s.limb.web = web; s.limb.deltoid = deltoid; s.limb.eye = perspective <= 0f ? 1e9 : file.distance / perspective; s.limb.eyeX = file.center[0]; s.limb.eyeY = file.center[1]; s.limb.lineInset = 2 + lineWidth * 1.5; s.limb.Pose(s.spring.Now); HandArt(s, dt); Draw(s); Spots(s); DrawCrease(s); DrawSeam(s); if (s.artOn > 0f) DrawHand(s); Orders(s); Hide(s); if (looks) Look(s);
        }
        if (player != null) Flank();
    }

    // わきの張りを、体の絵にも同じ式で掛ける(肩の布・袖と、ふちがずれないように)
    void Flank()
    {
        for (int i = 0; i < 2; i++)
        {
            var m = sides[i].limb; int b = m.right ? 1 : 0; float k = file.scale; if (!useYoke || m.yoke == null || m.under.Most <= 0) { player.Pull(b, null, Vector2.zero, 0f); continue; }
            var hb = m.src.holeBottom; player.Pull(b, pulls[i] ?? (pulls[i] = (x, y) => { var v = m.under.Pull(m.yoke.Body(new LDV3(x * k, -y * k, 0))); return new Vector2((float)(v.x / k), (float)(-v.y / k)); }), new Vector2(hb[0] / k, -hb[1] / k), 3.4f * m.src.sleeveHalf / k);
        }
        player.PutPull();
    }
    readonly Func<float, float, Vector2>[] pulls = new Func<float, float, Vector2>[2];

    // 肩: 腕を上げた分だけ鎖骨も上げる。腕の入れ物は鎖骨と一緒に回るので、その分を戻して、腕の向きは胸から見た向きのままにする
    void Clavicle(Side3 s)
    {
        if (player == null) return; var d = (s.limb.Joint(LDArm3DLimb.Lower) - s.limb.Joint(LDArm3DLimb.Upper)).Unit; double up = Math.Acos(Math.Max(-1, Math.Min(1, -d.y))) * 180 / Math.PI, t = Math.Min(1, Math.Max(0, (up - 30) / 120)); t = t * t * (3 - 2 * t);
        bool left = !s.limb.right; player.ArmLift[left ? 0 : 1] = (float)(shoulderLift * t * (1 - .5 * d.z * d.z)); float turn; Vector2 h; if (!player.Clavicle(left, out turn, out h)) { s.tilt = 0f; s.limb.shift = new LDV3(); s.limb.lift = 0; s.limb.clav = s.limb.S; return; }
        s.tilt = turn * s.sx; s.node.localRotation = Quaternion.Euler(0f, 0f, s.tilt); double a = s.limb.lift = -turn * Math.PI / 180, x = s.limb.S.x - h.x * file.scale, y = s.limb.S.y + h.y * file.scale; s.limb.shift = new LDV3(x * Math.Cos(a) - y * Math.Sin(a) - x, x * Math.Sin(a) + y * Math.Cos(a) - y, 0); s.limb.clav = new LDV3(h.x * file.scale, -h.y * file.scale, 0);
    }

    LDArm3DPose FindPose(string key) { if (!string.IsNullOrEmpty(key)) foreach (var p in poses.poses) if (p.Matches(key)) return p; return null; }

    // 今の身ぶり・姿勢と同じ名前の、立体の姿勢を選ぶ
    void Choose(double dt)
    {
        LDArm3DPose p = null; bool sw = false; string t = testPose == null ? "" : testPose.Trim(); if (t != "") p = FindPose(t);
        else if (posePlayer != null && posePlayer.enabled)
        {
            var act = posePlayer.Act; var cur = posePlayer.Current;
            if (act != null && act.G != null) { if (!act.leaving && (act.G.Stays || act.time < act.G.seconds - .55)) { p = FindPose(act.G.name); sw = posePlayer.ActSide == 0; } }
            else if (cur != null) { p = FindPose(cur.name); if (p == null && cur.keys != null) foreach (var k in cur.keys) if ((p = FindPose(k)) != null) break; sw = posePlayer.mirror; }
        }
        if (p != pose) { if (pose != null) for (int i = 0; i < 2; i++) if (SideOf(sides[i]) != null) sides[i].settle = 1.3; poseTime = 0; } pose = p; swap = sw; poseTime += dt;
    }

    LDArm3DSide SideOf(Side3 s) { if (pose == null) return null; var q = s.limb.right != swap ? pose.right : pose.left; return q != null && q.Used ? q : null; }
    float[] ShapeOf(string n) { foreach (var s in poses.shapes) if (s.name == n) return s.rot; return null; }

    void Goal(Side3 s)
    {
        var q = SideOf(s); var m = s.limb;
        s.settle -= Time.deltaTime; if (q == null) { Flat(s); Array.Copy(s.flat, s.goal, s.goal.Length); return; }
        double w = 2 * Math.PI * pose.hz * Math.Max(0, poseTime - .3), on_ = Math.Min(1, Math.Max(0, (poseTime - .3) / .35)) * swingSize, k = Math.PI / 180;
        m.Solve(q, ShapeOf(q.shape), From(q, m), 0, 0, s.aim); m.Solve(q, ShapeOf(q.shape), From(q, m), m.sg * pose.swing * k * on_ * Math.Sin(w), pose.pump * k * on_ * Math.Sin(w), s.goal);
        // じっとしている姿勢も、ほんの少し揺らす
        double e = idle * .6 * k; s.goal[0] = LDM3.Axis(new LDV3(0, 0, 1), e * Math.Sin(clock * 1.5 + (m.right ? 0 : .7))) * s.goal[0]; s.goal[1] = s.goal[1] * LDM3.Exp(new LDV3(0, e * .8 * Math.Sin(clock * 1.9 + 1), e * Math.Sin(clock * 1.3)));
    }

    // 手を当てる所。反対の腕に当てる時は、その腕がこれから行く所へ向かう(途中の腕を追いかけて、手が顔の前を横切らないように)(キャラの腕の長さや肩の幅が違っても、手が宙に浮かない)
    LDV3 From(LDArm3DSide q, LDArm3DLimb m)
    {
        var side = sides[m == sides[0].limb ? 1 : 0]; var o = side.limb; var g = side.goal; Func<int, LDV3> j = b => o.JointOf(g, b) + o.shift;
        switch (q.at)
        {
            case "elbow": return j(LDArm3DLimb.Lower); case "forearm": return (j(LDArm3DLimb.Lower) + j(LDArm3DLimb.Hand)) * .5; case "hand": return j(LDArm3DLimb.Hand) + g[0] * (g[1] * g[2]) * new LDV3(o.sg * o.palm * .6, 0, 0);
            case "chin": case "mouth":
                if (file.mouth == null || file.mouth.Length != 2) break; float y = file.mouth[1] - (q.at == "chin" ? .47f * file.face : 0f); var p = player != null ? player.HeadPointFromChest(file.mouth[0] / file.scale, -y / file.scale) : new Vector2(file.mouth[0] / file.scale, -y / file.scale); return new LDV3(p.x * file.scale, -p.y * file.scale, 0);
        }
        return new LDV3(file.center[0], m.S.y, 0);
    }

    void Rest(Side3 s) { Array.Copy(s.limb.restPose, s.flat, s.flat.Length); s.limb.Fingers(ShapeOf("rest"), s.flat); }

    // 平面の腕の骨の向きを、立体の腕へ写す。立ち姿に近い時は、絵の腕と同じ形へ寄せる
    void Flat(Side3 s)
    {
        var m = s.limb; var inv = s.root.worldToLocalMatrix; Vector2 S = inv.MultiplyPoint3x4(s.ik.shoulder.position), E = inv.MultiplyPoint3x4(s.ik.elbow.position), W = inv.MultiplyPoint3x4(s.ik.wrist.position); var un = Quaternion.Euler(0f, 0f, -s.tilt); E = S + (Vector2)(un * (E - S)); W = S + (Vector2)(un * (W - S));
        double lu = m.lu * s.unit, ll = m.ll * s.unit, ux = s.sx * (E.x - S.x) / lu, uy = (E.y - S.y) / lu, lx = s.sx * (W.x - E.x) / ll, ly = (W.y - E.y) / ll; float z = Mathf.DeltaAngle((float)s.wristRest, s.ik.wrist.localRotation.eulerAngles.z); double turn = Mathf.Clamp(z, -60f, 60f) * Mathf.Deg2Rad * s.sx * m.sg;
        // 立ち姿との角度の差
        var d1 = (m.E - m.S).Unit; var d2 = (m.W - m.E).Unit; double a = Math.Max(Ang(d1, ux, uy), Ang(d2, lx, ly)), g = Math.Min(1, a / 22); g = g * g * (3 - 2 * g); Rest(s);
        if (s.settle > 0) { if (g < .3) s.settle = 0; else g = 0; }   // 立体の姿勢を終えた時は、平たい腕の下ろし方(横を通る)をまねず、まっすぐ立ち姿へ戻る
       
        if (g > 0)
        {
            m.Flat(ux, uy, lx, ly, turn, s.goal); for (int b = 0; b < 3; b++) s.flat[b] = s.flat[b] * LDM3.Exp((s.flat[b].T * s.goal[b]).Log * g);
            m.Fingers(ShapeOf("open"), s.goal); double up = Math.Min(1, Math.Max(0, (Math.Abs(Math.Atan2(m.sg * lx, -ly)) * 180 / Math.PI - 60) / 50)) * g * .8; for (int b = LDArm3DLimb.Finger; b < LDArm3DLimb.Bones; b++) s.flat[b] = s.flat[b] * LDM3.Exp((s.flat[b].T * s.goal[b]).Log * up);
        }
        double k = idle * Math.PI / 180, q = m.right ? 0 : .9; var w = new LDV3(0, 0, 1);
        s.flat[0] = LDM3.Axis(w, m.sg * .9 * k * Math.Sin(clock * 1.35 + q)) * s.flat[0]; s.flat[1] = s.flat[1] * LDM3.Axis(w, m.sg * 1.5 * k * Math.Sin(clock * 1.35 + q - .7)); s.flat[2] = s.flat[2] * LDM3.Axis(w, m.sg * 2 * k * Math.Sin(clock * 1.35 + q - 1.2)); var f = LDM3.Axis(w, 2.2 * k * m.sg * -1 * Math.Sin(clock * .9 + q)); for (int b = LDArm3DLimb.Finger + 3; b < LDArm3DLimb.Bones; b += 3) s.flat[b] = s.flat[b] * f;
    }
    static double Ang(LDV3 d, double x, double y) { double n = Math.Sqrt(x * x + y * y); return n < 1e-6 ? 90 : Math.Acos(Math.Max(-1, Math.Min(1, (d.x * x + d.y * y) / n))) * 180 / Math.PI; }

    void Draw(Side3 s)
    {
        var m = s.limb; float u = s.unit; double D = perspective <= 0f ? 1e9 : file.distance / perspective, cx = file.center[0], cy = file.center[1], ox = m.S.x, oy = m.S.y;
        Action<LDV3[], LDV3[], Vector3[], Vector3[], Vector2[]> to = (v, n, o, on_, o2) => { var bk = v == m.cloth ? m.clothBack : null; int rn = m.src.ringSize; for (int i = 0; i < v.Length; i++) { var p = v[i]; double k = D / Math.Max(D * .2, D - p.z), x = cx + (p.x - cx) * k, y = cy + (p.y - cy) * k; o[i] = new Vector3((float)((x - ox) * u), (float)((y - oy) * u), (float)(bk == null ? p.z : p.z - bk[i / rn])); if (on_ != null) on_[i] = new Vector3((float)n[i].x, (float)n[i].y, (float)n[i].z); o2[i] = new Vector2((float)x, (float)y); } };
        to(m.skin, m.skinN, s.sv, s.sn, s.s2); to(m.cloth, m.clothN, s.cv, s.cn, s.c2);
        if (s.cu == null || s.cu.Length != s.cv.Length) { s.cu = new Vector2[s.cv.Length]; s.uvs = new float[2 * s.cv.Length]; } m.SleeveUv(s.uvs); for (int i = 0; i < s.cu.Length; i++) s.cu[i] = new Vector2(s.uvs[2 * i], s.uvs[2 * i + 1]); s.cloth.uv = s.cu;
        s.skin.vertices = s.sv; s.skin.normals = s.sn; s.skin.uv2 = s.s2; s.cloth.vertices = s.cv; s.cloth.normals = s.cn; s.cloth.uv2 = s.c2; s.skin.RecalculateBounds(); s.cloth.RecalculateBounds(); Flatten(s.skin); Flatten(s.cloth);
        if (s.stub != null)
        {
            Array.Copy(s.cv, s.rv, s.rootCount); Array.Copy(s.cn, s.rn, s.rootCount); Array.Copy(s.c2, s.r2, s.rootCount); Array.Copy(s.cu, s.ru, s.rootCount); s.stub.vertices = s.rv; s.stub.normals = s.rn; s.stub.uv2 = s.r2; s.stub.uv = s.ru; s.stub.RecalculateBounds(); Flatten(s.stub);
            to(m.yoke.at, null, s.yv, null, s.y2); for (int i = 0; i < s.yv.Length; i++) s.yv[i].z = (float)m.yoke.depth[i]; s.yoke.vertices = s.yv; s.yoke.uv2 = s.y2; s.yoke.RecalculateBounds(); Flatten(s.yoke);
        }
        var t = m.Tip; s.clothM.SetVector("_Tip", new Vector4((float)t.x, (float)t.y, 0f, 0f)); s.clothL.SetVector("_Tip", new Vector4((float)t.x, (float)t.y, 0f, 0f));
    }
    // 網目の z は画素の奥行き(シェーダーが使う)なので、画面の外と間違えられないよう、囲みだけは平たくする
    static void Flatten(Mesh m) { var b = m.bounds; b.center = new Vector3(b.center.x, b.center.y, 0f); b.size = new Vector3(b.size.x * 1.1f, b.size.y * 1.1f, .2f); m.bounds = b; }

    // ---------------------------------------------------------------- 手の線(指の節・手のひら・爪)
    void MakeCrease(Side3 s)
    {
        if (creaseShader == null) creaseShader = Shader.Find("LD/Arm3DCrease"); s.creaseR = null; if (creaseShader == null || s.limb.creases.Count == 0) return;
        int n = 0; var tri = new List<int>(); foreach (var q in s.limb.creases)
        {
            if (q.kind == 4) { for (int i = 0; i + q.across < q.Count; i += q.across) for (int j = 0; j < q.across - 1; j++) { int a = n + i + j, b = a + q.across; tri.AddRange(new[] { a, a + 1, b, b, a + 1, b + 1 }); } n += q.Count; }
            else { for (int i = 0; i < q.Count - 1; i++) { int a = n + 2 * i; tri.AddRange(new[] { a, a + 1, a + 2, a + 2, a + 1, a + 3 }); } n += 2 * q.Count; }
        }
        s.seams = 0; if (hands != null && fingerFold > 0f) foreach (var h in hands.hands) if (h.seam != null) s.seams = Math.Max(s.seams, h.seam.Length / (4 * LDArm3DHandPic.SeamAt));
        for (int l = 0; l < s.seams; l++, n += 2 * LDArm3DHandPic.SeamAt) for (int i = 0; i < LDArm3DHandPic.SeamAt - 1; i++) { int a = n + 2 * i; tri.AddRange(new[] { a, a + 1, a + 2, a + 2, a + 1, a + 3 }); }
        s.lv = new Vector3[n]; s.ln = new Vector3[n]; s.lu = new Vector2[n]; s.l2 = new Vector2[n];
        s.crease = NewMesh("立体の腕 手の線", s.lv, s.lu, new Vector2[n], tri.ToArray()); s.creaseM = new Material(creaseShader) { hideFlags = HideFlags.DontSave }; s.creaseR = Put(s, "手の線", s.crease, s.creaseM);
    }
    // 線は点ごとに左右2点、爪の塗りは点ごとに1点
    float Ink(int kind) { return kind == 0 ? jointInk : kind == 1 ? palmInk : kind == 2 ? palmSoftInk : kind == 3 ? nailInk : nailTint; }
    // お手本の絵に無い線が出る所(spots)の、輪郭線を引っこめる割合。点ごとに、網目の uv.y へ入れる
    void Spots(Side3 s)
    {
        if (s.seamOn <= 0f) { s.spotArt = null; return; } if (s.spotArt == s.art && s.spotOn >= 1f) return; var sp = s.art.spots; if (s.su == null || s.su.Length != s.sv.Length) s.su = s.skin.uv; for (int i = 0; i < s.su.Length; i++) s.su[i].y = 0f; s.spotArt = s.art; s.spotOn = s.seamOn;
        for (int q = 0; sp != null && q + 3 < sp.Length; q += 4)
        {
            Vector2 c = Flat2(s, s.limb.OnHand(sp[q], sp[q + 1], sp[q + 2])); float r = (float)(sp[q + 3] * s.limb.palm * .481 * s.unit); for (int i = 0; i < s.sv.Length; i++) { float dx = s.sv[i].x - c.x, dy = s.sv[i].y - c.y, d = dx * dx + dy * dy; if (d < 4 * r * r) s.su[i].y = Mathf.Max(s.su[i].y, Mathf.Clamp01(3.5f - 2.5f * Mathf.Sqrt(d) / r)); }
        }
        s.skin.uv = s.su;
    }
    Vector2 Flat2(Side3 s, LDV3 p) { double D = perspective <= 0f ? 1e9 : file.distance / perspective, k = D / Math.Max(D * .2, D - p.z); return new Vector2((float)((file.center[0] + (p.x - file.center[0]) * k - s.limb.S.x) * s.unit), (float)((file.center[1] + (p.y - file.center[1]) * k - s.limb.S.y) * s.unit)); }
    // わきの線: 肩の布の下のふちと、腕の下に隠れていて輪郭線の無い胴の横に、袖と同じ線を引く
    void MakeSeam(Side3 s)
    {
        int n = s.limb.SeamCount; if (n == 0 || creaseShader == null || s.yokeR == null) return; s.wv = new Vector3[2 * n]; s.wn = new Vector3[2 * n]; s.wu = new Vector2[2 * n]; s.w2 = new Vector2[2 * n]; var t = new int[6 * (n - 1)];
        for (int i = 0; i + 1 < n; i++) { int a = 2 * i; t[6 * i] = a; t[6 * i + 1] = a + 1; t[6 * i + 2] = a + 2; t[6 * i + 3] = a + 2; t[6 * i + 4] = a + 1; t[6 * i + 5] = a + 3; }
        s.seamMesh = NewMesh("立体の腕 わきの線", s.wv, s.wu, new Vector2[2 * n], t); s.seamM = new Material(creaseShader) { hideFlags = HideFlags.DontSave, renderQueue = 3002 }; s.seamR = Put(s, "わきの線", s.seamMesh, s.seamM);
    }
    void DrawSeam(Side3 s)
    {
        if (s.seamR == null) return; int n = s.limb.SeamCount; double D = perspective <= 0f ? 1e9 : file.distance / perspective, most = 0;
        for (int i = 0; i < n; i++) { double w, dz; var p = s.limb.Seam(i, out w, out dz); most = Math.Max(most, w); double k = D / Math.Max(D * .2, D - p.z), x = file.center[0] + (p.x - file.center[0]) * k, y = file.center[1] + (p.y - file.center[1]) * k; s.wv[2 * i] = s.wv[2 * i + 1] = new Vector3((float)((x - s.limb.S.x) * s.unit), (float)((y - s.limb.S.y) * s.unit), (float)dz); s.w2[2 * i] = s.w2[2 * i + 1] = new Vector2((float)x, (float)y); s.wu[2 * i] = s.wu[2 * i + 1] = new Vector2(Mathf.Clamp01((float)w * 3f), 1f); s.wn[2 * i].z = (float)w; }
        bool show = most > .02 && lineWidth > 0f; if (s.seamR.enabled != show) s.seamR.enabled = show; if (!show) return;
        for (int i = 0; i < n; i++) { Vector3 d = s.wv[2 * Mathf.Min(n - 1, i + 1)] - s.wv[2 * Mathf.Max(0, i - 1)]; float w = s.wn[2 * i].z * .7f / Mathf.Max(1e-7f, Mathf.Sqrt(d.x * d.x + d.y * d.y)); s.wn[2 * i] = new Vector3(-d.y * w, d.x * w, 0f); s.wn[2 * i + 1] = new Vector3(d.y * w, -d.x * w, 0f); }
        s.seamMesh.vertices = s.wv; s.seamMesh.normals = s.wn; s.seamMesh.uv = s.wu; s.seamMesh.uv2 = s.w2; s.seamMesh.RecalculateBounds(); Flatten(s.seamMesh);
    }
    void DrawCrease(Side3 s)
    {
        if (s.creaseR == null) return; bool show = jointInk + palmInk + palmSoftInk + nailInk + nailTint + s.seamOn > 0f && s.artOn <= 0f; if (s.creaseR.enabled != show) s.creaseR.enabled = show; if (!show) return; int v = 0;
        foreach (var q in s.limb.creases)
        {
            int n = q.Count, each = q.kind == 4 ? 1 : 2; double tone, ink = s.limb.Ink(q, out tone) * Ink(q.kind); if (q.kind >= 3) ink *= Mathf.Clamp01(((float)s.limb.NailFacing(q) - .32f) / .25f);      // 爪は、横から見える時は描かない
            for (int i = 0; i < n; i++)
            {
                int c = i, o = v + each * i; Vector3 p = Vector3.zero, m = Vector3.zero; Vector2 w2 = Vector2.zero; for (int j = 0; j < 3; j++) { int a = q.id[3 * c + j]; float w = (float)q.k[3 * c + j]; p += s.sv[a] * w; m += s.sn[a] * w; w2 += s.s2[a] * w; }
                float f = q.kind == 4 ? 1f : Mathf.Clamp01((m.z / Mathf.Max(1e-6f, m.magnitude) - .08f) / .3f) * Mathf.Clamp01((float)q.thin[c] * 2.5f); s.lv[o] = p; s.l2[o] = w2; s.lu[o] = new Vector2((float)ink * f, (float)tone); s.ln[o] = Vector3.zero; if (each == 2) { s.lv[o + 1] = p; s.l2[o + 1] = w2; s.lu[o + 1] = s.lu[o]; }      // 横を向いた所は、輪郭線と重ならないように消す
            }
            if (q.kind != 4) for (int i = 0; i < n; i++) { Vector3 d = s.lv[v + 2 * Mathf.Min(n - 1, i + 1)] - s.lv[v + 2 * Mathf.Max(0, i - 1)]; float l = Mathf.Sqrt(d.x * d.x + d.y * d.y), w = l < 1e-7f ? 0f : (float)(q.wide * (.35 + .65 * q.thin[i])) * creaseWidth / l; s.ln[v + 2 * i] = new Vector3(-d.y * w, d.x * w, 0f); s.ln[v + 2 * i + 1] = new Vector3(d.y * w, -d.x * w, 0f); }
            v += each * n;
        }
        // 指と指の間の線: サインの形に着いた時だけ、お手本の絵と同じ所まで線を伸ばす
        double D = perspective <= 0f ? 1e9 : file.distance / perspective; const int G = LDArm3DHandPic.SeamAt; var sm = s.art != null ? s.art.seam : null; for (int l = 0; l < s.seams; l++, v += 2 * G)
        {
            bool any = s.seamOn > 0f && sm != null && 4 * G * (l + 1) <= sm.Length; for (int i = 0; i < G; i++)
            {
                int a = v + 2 * i, q = 4 * (G * l + i); if (!any) { s.lu[a] = s.lu[a + 1] = Vector2.zero; s.ln[a] = s.ln[a + 1] = Vector3.zero; continue; }
                var p = s.limb.OnHand(sm[q], sm[q + 1], sm[q + 2]); double k = D / Math.Max(D * .2, D - p.z), x = file.center[0] + (p.x - file.center[0]) * k, y = file.center[1] + (p.y - file.center[1]) * k; s.lv[a] = s.lv[a + 1] = new Vector3((float)((x - s.limb.S.x) * s.unit), (float)((y - s.limb.S.y) * s.unit), (float)(p.z + .05 * s.limb.palm)); s.l2[a] = s.l2[a + 1] = new Vector2((float)x, (float)y); s.lu[a] = s.lu[a + 1] = new Vector2(s.seamOn * Mathf.Clamp01(sm[q + 3] * 4f), 1f);
            }
            if (any) for (int i = 0; i < G; i++) { Vector3 d = s.lv[v + 2 * Mathf.Min(G - 1, i + 1)] - s.lv[v + 2 * Mathf.Max(0, i - 1)]; float w = sm[4 * (G * l + i) + 3] * creaseWidth / Mathf.Max(1e-7f, Mathf.Sqrt(d.x * d.x + d.y * d.y)); s.ln[v + 2 * i] = new Vector3(-d.y * w, d.x * w, 0f); s.ln[v + 2 * i + 1] = new Vector3(d.y * w, -d.x * w, 0f); }
        }
        s.crease.vertices = s.lv; s.crease.normals = s.ln; s.crease.uv = s.lu; s.crease.uv2 = s.l2; s.crease.RecalculateBounds(); Flatten(s.crease);
    }

    // ---------------------------------------------------------------- 手の絵
    const int HandRows = 32, HandLow = 8, HandCols = 17;   // 絵の手の網目: 行の数、そのうち手首より下、列の数
    void MakeHand(Side3 s)
    {
        s.art = null; s.artOn = 0f; s.cut = false; if (hands == null || hands.hands == null || hands.hands.Length == 0) return; if (handShader == null) handShader = Shader.Find("LD/Arm3DHand"); if (handShader == null) return;
        int n = HandRows * HandCols; s.hv = new Vector3[n]; s.hu = new Vector2[n]; s.h2 = new Vector2[n]; var t = new int[(HandRows - 1) * (HandCols - 1) * 6]; for (int r = 0, k = 0; r < HandRows - 1; r++) for (int c = 0; c < HandCols - 1; c++) { int a = HandCols * r + c, b = a + HandCols; t[k++] = a; t[k++] = b; t[k++] = a + 1; t[k++] = a + 1; t[k++] = b; t[k++] = b + 1; }
        s.hand = NewMesh("立体の腕 手の絵", s.hv, s.hu, new Vector2[n], t); s.handM = new Material(handShader) { hideFlags = HideFlags.DontSave }; s.handM.mainTexture = handsArt; s.handR = Put(s, "手の絵", s.hand, s.handM); s.handR.enabled = false; s.artWide = s.limb.palm * .481; double low = double.MaxValue; foreach (var h in hands.hands) if (h.wrist.Length == 2 && h.width > 0) low = Math.Min(low, h.wrist[1] * s.artWide / h.width); s.triCut = s.limb.TriWithout(2 - .3 * Math.Min(low, .5 * s.limb.ll) / s.limb.ll);   // 立体の肌は、絵の腕の真ん中あたりまで残す
    }
    LDArm3DHandPic PicOf(string n) { if (!string.IsNullOrEmpty(n) && hands != null) foreach (var h in hands.hands) if (h.name == n && h.rect.Length == 4 && h.wrist.Length == 2 && h.edges.Length == 2 * HandLow) return h; return null; }

    /// <summary>今、絵の手がどれだけ見えているか(0〜1。確かめ用)。</summary>
    public float HandArtOn(int i) { return on && sides[i] != null ? sides[i].artOn : 0f; }

    // 立体の手と絵の手を、同じ形に重ねたまま入れ替える。
    //   絵にも立体の手にも、指の関節の20点がある。絵の姿勢になった時の立体の手の20点と絵の20点の差(bend)だけ、立体の手を画面の中で絵の形へ寄せる。
    //   絵の手は、いつも「今の立体の手の20点」に合わせて曲げて描く。だから、入れ替わる前も後も指は同じ所にあり、腕が動いている間は絵の指も一緒に動く。
    void HandArt(Side3 s, double dt)
    {
        if (s.handR == null) return; var q = SideOf(s); var want = useHandArt && q != null ? PicOf(q.hand) : null; var m = s.limb; double face, face0, far = 0, tip = 0, D = perspective <= 0f ? 1e9 : file.distance / perspective; m.MarksOf(s.spring.Now, s.now20, out face, D, file.center[0], file.center[1]);
        // 今の絵の姿勢(姿勢が終わった後も、腕が離れるまでは前の姿勢と比べる)
        if (want != null && (s.art == want || s.artOn <= 0f)) { m.MarksOf(s.aim, s.aim20, out face0, D, file.center[0], file.center[1]); s.art = want; s.artFace = face0; s.aimed = true; } bool same = want != null && s.art == want;
        if (s.aimed) { for (int i = 0; i < 20; i++) { double g = Math.Sqrt(Sq(s.now20[2 * i] - s.aim20[2 * i]) + Sq(s.now20[2 * i + 1] - s.aim20[2 * i + 1])) / s.artWide; far += g / 20; tip = Math.Max(tip, g); } far = Math.Max(far, .5 * tip); if (Math.Abs(face - s.artFace) > .55) far = 9; }
        bool show = s.aimed && useHandArt && far < handArtMove * (same && s.artOn > 0f ? 1.5 : same ? 1 : .42); bool pts = s.art != null && s.art.marks != null && s.art.marks.Length == 40;
        double k = s.art != null ? s.artWide / s.art.width * handArtSize : 1, t = 1 - Math.Exp(-dt / Math.Max(.01, handArtMorph * .5)), big = 0; bool own = s.art != null && !swapHandArt && fingerFold > 0f && s.art.shape != null && s.art.shape.Length == m.shape.Length;      // お手本から計算した形の直しがある時は、そちらを使う
        m.shapeOn += ((show && own ? Math.Min(1, 2 * handShape) : 0) - m.shapeOn) * t; for (int i = 0; i < m.shape.Length; i++) m.shape[i] += ((show && own ? s.art.shape[i] * handShape : 0) - m.shape[i]) * t; for (int i = 0; i < m.shapePalm.Length; i++) m.shapePalm[i] += ((show && own && s.art.palmShape.Length == m.shapePalm.Length ? s.art.palmShape[i] * handShape : 0) - m.shapePalm[i]) * t;
        double off = show && own && seamLines && s.seams > 0 && handShape > .9f ? 0 : 9; if (off == 0) for (int i = 0; i < m.shape.Length; i++) off = Math.Max(off, Math.Abs(s.art.shape[i] * handShape - m.shape[i])); s.seamOn = Mathf.Clamp01((float)(1.3 - off / .03));      // 形の直しが着いた時だけ、指の間の線を出す
        if (s.skinM != null) s.skinM.SetFloat("_FoldStep", (float)(s.seamOn * m.palm));      // お手本に無い線は引っこめる(場所は Spots)
        for (int i = 0; i < 40; i++) { double to = show && pts && !own ? s.art.marks[i] * k - s.aim20[i] : 0; s.bend[i] += (to - s.bend[i]) * t; big = Math.Max(big, Math.Abs(s.bend[i])); }
        float step = handArtFade <= 0f ? 1f : (float)(dt / handArtFade); s.artOn = Mathf.Clamp01(s.artOn + (show && swapHandArt ? step : -1.3f * step)); if (s.artOn <= 0f && !same) s.aimed = false;
        bool cut = s.artOn >= 1f; if (cut != s.cut) { s.cut = cut; s.skin.triangles = cut ? s.triCut : m.tri; } s.handR.enabled = s.artOn > 0f; if (big > .002 * s.artWide || s.artOn > 0f) m.Bend(s.bend, .1 * s.artWide * Ease(s.artOn * 2 - 1));
        for (int i = 0; i < 40; i++) s.warp[i] = pts ? s.now20[i] + s.bend[i] - s.art.marks[i] * k : 0;
    }
    static double Sq(double v) { return v * v; }

    void DrawHand(Side3 s)
    {
        var m = s.limb; var h = s.art; var e = m.Joint(LDArm3DLimb.Lower); var w = m.Joint(LDArm3DLimb.Hand); double dx = w.x - e.x, dy = w.y - e.y, len = Math.Sqrt(dx * dx + dy * dy), full = (w - e).Length; if (len < .2 * full) { dx = 0; dy = 1; len = full; } else { dx /= len; dy /= len; }
        double k = s.artWide / h.width * handArtSize, low = Math.Min(h.wrist[1] * k, .5 * len), flip = m.right ? 1 : -1, line = lineWidth;
        double lo, hi, deep, most = 0; var wl = new double[HandLow]; var wr = new double[HandLow];
        for (int r = 0; r < HandLow; r++)
        {
            // 手首より下の行は、立体の前腕の太さに合わせる(線がつながるように)。手首に近い所からは同じ割合のまま、手の中で絵の太さへ戻す
            double q = 1 - r / (HandLow - 1.0), pl = h.edges[2 * r] * k, pr = h.edges[2 * r + 1] * k; if (flip < 0) { double t = pl; pl = -pr; pr = -t; } m.Girth(2 - low * q / len, dx, dy, out lo, out hi, out deep); most = Math.Max(most, deep); double g = hi - lo < .2 * s.artWide ? 0 : 1; if (r > 0 && q < .28) { wl[r] = wl[r - 1]; wr[r] = wr[r - 1]; continue; }
            wl[r] = pl == 0 ? 1 : 1 + ((lo - line) / pl - 1) * g; wr[r] = pr == 0 ? 1 : 1 + ((hi + line) / pr - 1) * g;
        }
        double cover = m.src.sleeveEnd > m.lu + .6 * m.ll ? .5 : 1.12, z = w.z + most * cover + 2, zf = s.artOn < 1f ? Math.Max(z, m.HandFront + 2) : z; var pm = new double[40]; bool warp = h.marks != null && h.marks.Length == 40; if (warp) for (int i = 0; i < 40; i++) pm[i] = h.marks[i] * k; double D = perspective <= 0f ? 1e9 : file.distance / perspective; float u = s.unit; double x0 = -h.wrist[0] * k, x1 = (h.rect[2] - h.wrist[0]) * k; if (flip < 0) { double t = x0; x0 = -x1; x1 = -t; }
        double top = (h.rect[3] - h.wrist[1]) * k, W = s.artWide, nx = dy, ny = -dx;
        for (int r = 0; r < HandRows; r++)
        {
            double v = r < HandLow ? -low + low * r / (HandLow - 1) : top * (r - HandLow + 1) / (HandRows - HandLow), g = 1 - Ease(v / (.9 * W)), kl = r < HandLow ? wl[r] : 1 + (wl[HandLow - 1] - 1) * g, kr = r < HandLow ? wr[r] : 1 + (wr[HandLow - 1] - 1) * g, zz = z + (v < 0 ? (e.z - w.z) * (-v / len) : (zf - z) * Ease(v / (.4 * W)));   // 入れ替わる間だけ、絵の手を立体の指より手前に置く(袖口より下はそのまま)
            for (int c = 0; c < HandCols; c++)
            {
                double t = c / (HandCols - 1.0), x = t < .5 ? x0 * (1 - 2 * t) : x1 * (2 * t - 1), off = x * (x < 0 ? kl : kr), up = v, ox = 0, oy = 0; if (warp) LDArm3DLimb.Warp(pm, s.warp, W, flip * x, v, out ox, out oy); off += flip * ox; up += oy;
                double X = w.x + nx * off + dx * up, Y = w.y + ny * off + dy * up, p = D / Math.Max(D * .2, D - w.z); X = file.center[0] + (X - file.center[0]) * p; Y = file.center[1] + (Y - file.center[1]) * p; int i = HandCols * r + c;
                s.hv[i] = new Vector3((float)((X - m.S.x) * u), (float)((Y - m.S.y) * u), (float)zz); s.h2[i] = new Vector2((float)X, (float)Y); s.hu[i] = new Vector2((float)((h.rect[0] + h.wrist[0] + flip * x / k) / hands.width), (float)((h.rect[1] + h.wrist[1] + v / k) / hands.height));
            }
        }
        s.hand.vertices = s.hv; s.hand.uv = s.hu; s.hand.uv2 = s.h2; s.hand.RecalculateBounds(); Flatten(s.hand); s.handM.SetVector("_Fade", new Vector4(s.artOn, (float)((h.rect[1] + .5f) / hands.height), (float)((h.rect[1] + .3f * h.wrist[1]) / hands.height), 0f));
    }
    static double Ease(double t) { t = t < 0 ? 0 : t > 1 ? 1 : t; return t * t * (3 - 2 * t); }

    // 描く順: 手が顔の高さへ来た時・手前へ出た時は、髪や顔より手前へ。袖は、ひじが手前へ出た時か、肩より上がった時だけ
    void Orders(Side3 s)
    {
        if (chin == double.MaxValue && player != null && player.Skeleton != null) { int h = player.Skeleton.Index("Head"); chin = h < 0 ? double.MaxValue : -player.Skeleton.bones[h].headY * file.scale; } var m = s.limb; double A = m.lu + m.ll; var w = m.Joint(LDArm3DLimb.Hand); var e = m.Joint(LDArm3DLimb.Lower); double c = chin == double.MaxValue ? m.S.y + .3 * A : chin, r = .03 * A;
        s.high = w.y + .12 * A > c - (s.high ? r : 0) || w.z > (s.high ? .22 : .25) * A; s.front = e.z > (s.front ? .25 : .28) * A || e.y > m.S.y - (s.front ? r : 0);
        int a = s.front ? frontOrder : s.order, b = Math.Max(a, s.high ? frontOrder : s.order); if (s.rootR != null) { var d = (e - m.Joint(LDArm3DLimb.Upper)).Unit; bool ahead = d.z > (s.ahead ? .5 : .55); s.ahead = ahead; bool hide = !ahead && bodyOrder != int.MinValue && behindBody; s.rootR.sortingOrder = hide ? bodyOrder : a; s.rootM.renderQueue = hide ? 2997 : 3000; s.rootM.SetFloat("_DepthMax", hide || depth == null || !behindBody ? 0f : file.depthMax); bool under = hide && !m.src.sameCloth; s.yokeR.sortingOrder = under ? bodyOrder : a; s.yokeM.renderQueue = under ? 2998 : 3001; if (s.seamR != null) { s.seamR.sortingOrder = under ? bodyOrder : a; s.seamM.renderQueue = under ? 2999 : 3002; } }
        s.clothR.sortingOrder = a; s.skinR.sortingOrder = b + 1; if (s.handR != null) s.handR.sortingOrder = b + 2; if (s.creaseR != null) s.creaseR.sortingOrder = b + 2; s.clothLR.sortingOrder = b + 3; s.skinLR.sortingOrder = b + 3;
    }

    readonly List<Renderer> found = new List<Renderer>();
    void Hide(Side3 s)
    {
        found.Clear(); s.root.GetComponentsInChildren<Renderer>(true, found); foreach (var r in found) { if (r == null || r.transform.IsChildOf(s.node) || r.forceRenderingOff) continue; r.forceRenderingOff = true; if (!s.hidden.Contains(r)) s.hidden.Add(r); }
    }
}
