// 姿勢(悩むポーズなど)を「目標の組」で保存し、名前や感情から呼び出して全身の解き(LDRigSolverCore)へ渡す。ld/rig/pose.py と同じ計算。
//   姿勢は体の大きさに対する割合で書くので、どのキャラにも同じ姿勢が使える。保存する形は poses.json(schema 1)。
using System;
using UnityEngine;
using Openeko;

[Serializable]
public class LDPoseHand
{
    [Tooltip("手を当てる体の場所(骨の名前)。Head・Neck・Chest・Spine・Hips、または OtherUpperArm(反対の上腕)・OtherLowerArm・OwnUpperLeg(自分の側の太もも)など。空ならふだんの手。")]
    [LDLabel("手を当てる骨")] public string anchor = "";
    [Tooltip("骨の元(0)から先(1)まで。Head は 0 があごのあたり、1 が頭のてっぺん。")]
    [LDLabel("骨に沿った位置", -1f, 2f)] public float along;
    [Tooltip("骨から自分の側(その腕のある側)へ離す長さ。骨の長さが 1。マイナスで反対の側。")]
    [LDLabel("自分の側へ離す長さ", -3f, 3f)] public float outward;
    [Tooltip("目標に当てる所。0 で手首、1 で指先。")]
    [LDLabel("当てる所(0 手首・1 指先)", 0f, 1f)] public float contact;
    [LDLabel("手首の返し(度、親指側がプラス)", -35f, 20f)] public float turn;
}

[Serializable]
public class LDPoseBeat
{
    [LDLabel("頭の傾き(度)", -30f, 30f)] public float headRoll;
    [LDLabel("背骨を横へ曲げる(度)", -20f, 20f)] public float lean;
    [LDLabel("腰を横へずらす(胴の長さが1、画面の右がプラス)", -1f, 1f)] public float hipsX;
    [LDLabel("左足を横へ出す(胴の長さが1、画面の右がプラス)", -1f, 1f)] public float leftFootX;
    [LDLabel("右足を横へ出す(胴の長さが1、画面の右がプラス)", -1f, 1f)] public float rightFootX;
    [LDLabel("左の上腕を外へ上げる(度、0 真下・90 真横)", -30f, 120f)] public float leftArm = 16f;
    [Tooltip("プラスで体の前へ曲げ、マイナスで前腕を外から上へ起こします。")]
    [LDLabel("左ひじの曲げ(度、マイナスで上へ)", -110f, 135f)] public float leftElbow;
    [LDLabel("左手首の返し(度、親指側がプラス)", -35f, 20f)] public float leftWrist;
    [LDLabel("右の上腕を外へ上げる(度、0 真下・90 真横)", -30f, 120f)] public float rightArm = 16f;
    [LDLabel("右ひじの曲げ(度、マイナスで上へ)", -110f, 135f)] public float rightElbow;
    [LDLabel("右手首の返し(度、親指側がプラス)", -35f, 20f)] public float rightWrist;
}

[Serializable]
public class LDPoseData
{
    [LDLabel("名前")] public string name = "";
    [Tooltip("別の呼び名。感情の名前(joy など)やジェスチャーの名前(think など)を入れると、それで呼べます。")]
    [LDLabel("別の呼び名")] public string[] keys = new string[0];
    [Tooltip("LDFace の表情の名前(Smile・Joy など)。全身リグの「感情ごとの表情」にこの姿勢の名前がある時は、そちらを使います。")]
    [LDLabel("表情")] public string face = "";
    [LDLabel("移るのにかける時間(秒)", 0f, 3f)] public float blend = .45f;
    [Tooltip("この秒数たったらふだんの姿勢へ戻る。0 で次に呼ばれるまでそのまま。")]
    [LDLabel("続ける時間(秒)", 0f, 20f)] public float hold;
    [LDLabel("頭の傾き(度)", -30f, 30f)] public float headRoll;
    [LDLabel("顔の左右の向き(度)", -60f, 60f)] public float yaw;
    [LDLabel("顔の上下の向き(度、下がプラス)", -30f, 30f)] public float pitch;
    [LDLabel("背骨を横へ曲げる(度)", -20f, 20f)] public float lean;
    [LDLabel("腰を横へずらす(胴の長さが1)", -.5f, .5f)] public float hipsX;
    [LDLabel("腰を下げる(胴の長さが1)", -.2f, 1f)] public float hipsY;
    [LDLabel("腰の傾き(度)", -12f, 12f)] public float hipsRoll;
    [LDLabel("右手(骨の名前が Right の側)")] public LDPoseHand right = new LDPoseHand();
    [LDLabel("左手(骨の名前が Left の側)")] public LDPoseHand left = new LDPoseHand();

    [Tooltip("この姿勢が始まる時に、放物線で跳ねる回数。0 で跳ねない。高さや長さは LDLively で変えられます。")]
    [LDLabel("跳ねる回数", 0f, 8f)] public int hops;
    [LDLabel("跳ねる高さ(1 が標準)", 0f, 2f)] public float hopHeight = 1f;
    [Tooltip("この姿勢の間、相手を見つめ続けずに、ときどき斜め上へ目をそらします。大きさや長さは LDEyes で変えられます。")]
    [LDLabel("考えている目(斜め上を見る)")] public bool avert;
    [Tooltip("この姿勢の間に、下まぶたのふちにたまる涙の量です。厚さや速さは LDReact で変えられます。")]
    [LDLabel("涙のたまり方(0 でたまらない・1 でいっぱい)", 0f, 1f)] public float tears;

    [Header("身ぶり(腕・手の形・指・頭・体・目を、1つの時計で一緒に動かす)")]
    [Tooltip("poses.json の gestures の名前(wave・point・peace など)。入れると、上の手の目標と頭・体の値は使いません。「続ける時間」が 0 なら、身ぶりが終わった後も表情は残り、腕はふだんの形へ戻ります(待つ所のある身ぶりは、次に呼ばれるまで待ちます)。")]
    [LDLabel("身ぶりの名前")] public string gesture = "";
    [Tooltip("オン: 右手(骨の名前が Right の側)でします。")]
    [LDLabel("右手でする")] public bool gestureRight = true;
    [LDLabel("身ぶりの速さ(1 が標準)", .3f, 2f)] public float gestureSpeed = 1f;

    [Header("くり返す動き(ダンスなど。拍が空なら、止まった姿勢)")]
    [Tooltip("1拍ごとの体の形。拍の頭でその形を通るように、止まらない1本のなめらかな線でつなぎ、最後の拍の次は最初の拍へ戻ります(足だけは、拍ごとに置いて止めます)。入れると、上の頭・背骨・腰・手の値は使いません。")]
    [LDLabel("拍ごとの形")] public LDPoseBeat[] beats = new LDPoseBeat[0];
    [LDLabel("速さ(1分の拍の数)", 30f, 240f)] public float bpm = 120f;
    [Tooltip("この回数くり返したら、ふだんの姿勢へ戻る。0 で次に呼ばれるまで続ける。")]
    [LDLabel("くり返す回数", 0f, 32f)] public float loops;
    [LDLabel("拍ごとに腰を沈める深さ(胴の長さが1)", 0f, .2f)] public float bounce;
    [LDLabel("足を出す時に上げる高さ(胴の長さが1)", 0f, .3f)] public float stepLift = .07f;
    [Tooltip("オン: 1回ごとに左右を入れ替えてくり返します。")]
    [LDLabel("1回ごとに左右を入れ替える")] public bool alternate = true;
    [Tooltip("人の腕は、上腕・ひじ・手首の順に少しずつ遅れて動きます。0 にすると全部が同時に動いて、操り人形のように見えます。")]
    [LDLabel("上腕からひじが遅れる長さ(拍)", 0f, .5f)] public float elbowLag = .16f;
    [LDLabel("上腕から手首が遅れる長さ(拍)", 0f, .8f)] public float wristLag = .34f;
    [LDLabel("手先が振りに引きずられる強さ", 0f, 1f)] public float wristDrag = .45f;
    [LDLabel("腰から頭が遅れる長さ(拍)", 0f, .5f)] public float headLag = .14f;
    public bool Moves { get { return beats != null && beats.Length > 0; } }

    public bool Matches(string key)
    {
        if (string.IsNullOrEmpty(key)) return false; key = key.Trim();
        if (string.Equals((name ?? "").Trim(), key, StringComparison.OrdinalIgnoreCase)) return true;
        if (keys != null) foreach (var k in keys) if (string.Equals((k ?? "").Trim(), key, StringComparison.OrdinalIgnoreCase)) return true;
        return false;
    }
}

[Serializable]
public class LDPoseFile
{
    public int schema = 1;
    public LDPoseData[] poses = new LDPoseData[0];
    public LDGesture[] gestures = new LDGesture[0];
}

/// <summary>姿勢から姿勢へ、なめらかに移す。goal の中身を書き換える(計算だけ。Unity の部品は LDPosePlayer)。</summary>
public class LDPoseBlend
{
    readonly LDRigSolverCore core; readonly LDRigSolverGoal goal;
    const int N = 9;   // 頭の傾き・顔の左右・上下・背骨・腰の横・腰の下・腰の傾き・左足の横・右足の横
    double[] a = new double[N], b = new double[N], v = new double[N];
    double beat; bool mir; readonly double[] lift = new double[2];
    /// <summary>身ぶりの一覧(poses.json の gestures)。姿勢の gesture の名前で使う。</summary>
    public LDGesture[] gestures = new LDGesture[0];
    LDGestureRun act; int actSide;
    /// <summary>今の身ぶり(していなければ null)と、する側の腕(0 左・1 右。骨の名前)。</summary>
    public LDGestureRun Act { get { return act; } }
    readonly bool[] raised = new bool[2];
    /// <summary>ダンスなどで、前腕を上げているか(手のひらを見せる手の絵にする)。side: 0 左・1 右。</summary>
    public bool Raised(int side) { return Going && raised[side]; }
    public int ActSide { get { return actSide; } }
    /// <summary>体を小さく弾ませる時の、浮く・沈む量(胴の長さが1)。</summary>
    const double LiftSize = .11;
    double wa, wb, t = 1, dur, hold; readonly double[] ca = new double[2], ta = new double[2];
    readonly LDRigSolverHand[] h = { new LDRigSolverHand(), new LDRigSolverHand() };
    public LDPoseData Current { get; private set; }
    /// <summary>くり返す動きの速さと大きさ(1 が姿勢の一覧に書いたまま)。</summary>
    public double tempo = 1, size = 1;
    public bool Moving { get { return t < 1; } }

    public LDPoseBlend(LDRigSolverCore core, LDRigSolverGoal goal) { this.core = core; this.goal = goal; }

    double Now()
    {
        double k = LDRigSolverMath.Smooth01(t); for (int i = 0; i < 7; i++) v[i] = a[i] + (b[i] - a[i]) * k;
        // 足は、外へ出る方の足を先に、片方ずつ動かす(両足で滑らないように)
        double up = Current != null ? Current.stepLift : .07;
        for (int i = 0; i < 2; i++)
        {
            double d = b[7 + i] - a[7 + i], o = b[8 - i] - a[8 - i], q = t; bool first = i == 0 ? d > 0 : d < 0;
            if (t < 1 && Math.Abs(d) > 1e-6 && Math.Abs(o) > 1e-6) q = LDRigSolverMath.Clamp(first ? 2 * t : 2 * t - 1, 0, 1);
            v[7 + i] = a[7 + i] + d * LDRigSolverMath.Smooth01(q);
            if (t < 1 && !Going && act == null) lift[i] = up * Math.Sin(Math.PI * q) * Math.Min(1, Math.Abs(d) / .1);
        }
        return wa + (wb - wa) * k;
    }
    bool Going { get { return act == null && Current != null && Current.Moves; } }

    // 足: 拍の 8 割で次の所に着いて、残りは置いておく
    static double Between(double p, double q, double f) { return p + (q - p) * LDRigSolverMath.Smooth01(f * 1.25); }

    // 足以外: 拍ごとの値を全部通る、速さも速さの変わり方も切れない1本の線(くり返しの3次スプライン)
    const int Head = 0, Lean = 1, Hips = 2, Arm = 3, Elbow = 5, Wrist = 7, Lines = 9;   // Arm・Elbow・Wrist は +0 が左、+1 が右
    double[][] line; int turn;   // turn: 線が1周する拍の数
    void Lay(LDPoseData p)
    {
        int n = p.beats.Length; turn = p.alternate ? 2 * n : n; line = new double[Lines][]; for (int k = 0; k < Lines; k++) line[k] = new double[turn];
        for (int i = 0; i < turn; i++)
        {
            var x = p.beats[i % n]; bool m = i >= n; double s = m ? -1 : 1; int a = m ? 1 : 0, b = 1 - a;
            line[Head][i] = s * x.headRoll; line[Lean][i] = s * x.lean; line[Hips][i] = s * x.hipsX;
            line[Arm + a][i] = x.leftArm; line[Arm + b][i] = x.rightArm; line[Elbow + a][i] = x.leftElbow; line[Elbow + b][i] = x.rightElbow; line[Wrist + a][i] = x.leftWrist; line[Wrist + b][i] = x.rightWrist;
        }
        for (int k = 0; k < Lines; k++)
        {
            var v = line[k]; var c = (double[])v.Clone();
            for (int it = 0; it < 40; it++) for (int i = 0; i < turn; i++) c[i] = (6 * v[i] - c[(i + turn - 1) % turn] - c[(i + 1) % turn]) / 4;
            line[k] = c;
        }
    }
    double At(int k, double t)
    {
        var c = line[k]; double g = Math.Floor(t), f = t - g; int i = (int)(((long)g % turn + turn) % turn);
        return ((1 - f) * (1 - f) * (1 - f) * c[(i + turn - 1) % turn] + (3 * f * f * f - 6 * f * f + 4) * c[i] + (-3 * f * f * f + 3 * f * f + 3 * f + 1) * c[(i + 1) % turn] + f * f * f * c[(i + 2) % turn]) / 6;
    }

    /// <summary>くり返す動きの、今の拍の形を b と手の目標に書く。腕は上腕 → ひじ → 手首の順に遅らせ、手先は前腕の振りに引きずらせる。</summary>
    void Dance()
    {
        var p = Current; int n = p.beats.Length, bi = (int)Math.Floor(beat); double f = beat - Math.Floor(beat), s = (mir ? -1 : 1) * size;
        bool feet = false; for (int i = 0; i < 2; i++) feet = feet || (core.legs[i] != null && !core.legs[i].locked);
        double go = feet ? 1 : .7;   // 足先が絵に無いキャラは、その場でゆれるだけにする
        b[0] = s * At(Head, beat - p.headLag); b[1] = b[2] = b[6] = 0; b[3] = s * At(Lean, beat - .5 * p.headLag); b[4] = s * go * At(Hips, beat);
        double c = Math.Cos(Math.PI * beat); b[5] = p.bounce * size * c * c;
        int t0 = p.alternate ? bi / n % 2 : 0, t1 = p.alternate ? (bi + 1) / n % 2 : 0; var x = p.beats[bi % n]; var y = p.beats[(bi + 1) % n];
        for (int i = 0; i < 2; i++)
        {
            bool own = (i == 0) != mir; double u = own != (t0 == 1) ? x.leftFootX : x.rightFootX, w = own != (t1 == 1) ? y.leftFootX : y.rightFootX; if (t0 == 1) u = -u; if (t1 == 1) w = -w;
            b[7 + i] = s * Between(u, w, f); double e = Math.Min(1, f * 1.25); lift[i] = p.stepLift * Math.Sin(Math.PI * e) * Math.Min(1, Math.Abs(w - u) * size / .1);
            var m = core.arms[i]; var o = h[i]; o.kind = 0; if (m == null) continue; int q = own ? 0 : 1;
            o.kind = 4; o.anchor = ""; o.along = o.outward = o.contact = 0;
            o.upper = m.RestUpper + (At(Arm + q, beat) - m.RestUpper) * size; o.flex = m.RestFlex + (At(Elbow + q, beat - p.elbowLag) - m.RestFlex) * size;
            // 手先は、前腕の画面での向きを少し遅れて追う
            double drag = (At(Arm + q, beat - p.wristLag) - At(Elbow + q, beat - p.wristLag - p.elbowLag)) - (At(Arm + q, beat) - At(Elbow + q, beat - p.elbowLag));
            // 前腕が上を向いている間は、手のひらを見せる手にする(手の甲の絵のまま逆さにしない)。境目で行ったり来たりしないように、上げる時と下ろす時で角度を変える
            double way = o.upper - o.flex; raised[i] = way > (raised[i] ? 85 : 110); o.palm = raised[i];
            o.turn = At(Wrist + q, beat - p.wristLag) * size - 18 * Math.Tanh(p.wristDrag * size * drag / 18);
        }
    }

    /// <summary>身ぶりの、今の時刻の形を b と手の目標に書く。</summary>
    void Gesture()
    {
        var q = act.v; double s = actSide == 0 ? 1 : -1;   // 割り付けは左手(画面の右)で書いてある
        b[0] = s * q[LDGestureRun.Roll]; b[1] = s * q[LDGestureRun.Yaw]; b[2] = q[LDGestureRun.Pitch]; b[3] = s * q[LDGestureRun.Lean]; b[4] = s * q[LDGestureRun.HipsX];
        b[5] = Math.Max(0, -q[LDGestureRun.Lift]) * LiftSize; b[6] = b[7] = b[8] = 0;
        if (act.HasArms) for (int i = 0; i < 2; i++)
        {
            var m = core.arms[i]; var o = h[i]; o.kind = 0; if (m == null) continue; bool own = i == actSide;
            o.kind = 4; o.anchor = ""; o.along = o.outward = o.contact = 0;
            o.upper = m.RestUpper + q[own ? LDGestureRun.Arm : LDGestureRun.Arm2]; o.flex = m.RestFlex + q[own ? LDGestureRun.Elbow : LDGestureRun.Elbow2]; o.turn = q[own ? LDGestureRun.Wrist : LDGestureRun.Wrist2]; o.palm = own && LDGestureRun.Palm(act.Hand);
        }
    }
    void EndGesture() { bool left = act.leaving; act = null; Play(hold > 0 || left ? null : Rest(Current), false, .25f); }
    // 身ぶりが終わった後の、表情だけが残る形(腕も体もふだんのまま)
    static LDPoseData Rest(LDPoseData p) { return p == null ? null : new LDPoseData { name = p.name, keys = p.keys, blend = .25f, avert = p.avert }; }

    static void Fill(LDPoseHand s, LDRigSolverHand o)
    {
        o.kind = 0; o.anchor = ""; o.along = o.outward = o.contact = o.turn = o.upper = o.flex = 0; o.palm = false;
        if (s == null || string.IsNullOrEmpty(s.anchor)) return;
        o.kind = 2; o.anchor = s.anchor; o.along = s.along; o.outward = s.outward; o.contact = s.contact; o.turn = s.turn;
    }

    /// <summary>姿勢へ移り始める。p が null ならふだんの姿勢へ戻す。mirror で左右を入れ替える。seconds が 0 以上なら、かける時間を決め直す。</summary>
    public void Play(LDPoseData p, bool mirror = false, float seconds = -1f)
    {
        if (p == null && act != null && act.HasArms && act.G.Stays && !act.leaving) { act.Leave(); return; }   // 待っている身ぶりをやめる時は、割り付けの残りで腕を下ろす
        wa = Now(); Array.Copy(v, a, N); double k = LDRigSolverMath.Smooth01(t);
        for (int i = 0; i < 2; i++)
        {
            ca[i] += (h[i].contact - ca[i]) * k; ta[i] += (h[i].turn - ta[i]) * k;
            if (core.arms[i] != null) { var m = core.arms[i]; goal.hands[i].mix = m.direct; goal.hands[i].fromU = m.tu; goal.hands[i].fromF = m.tf; core.ContactPoint(i, out double px, out double py); core.ChestLocal(px, py, out goal.hands[i].fromX, out goal.hands[i].fromY); }
        }
        Current = p; beat = 0; mir = mirror; act = null; raised[0] = raised[1] = false; if (p != null && !string.IsNullOrEmpty(p.gesture) && gestures != null) foreach (var g in gestures) if (g != null && g.name == p.gesture && g.seconds > 0f) { Begin(g, p.gestureRight != mirror ? 1 : 0); break; }
        if (Going) Lay(p); for (int i = 0; i < N; i++) b[i] = 0; Fill(null, h[0]); Fill(null, h[1]);
        if (p != null)
        {
            double s = mirror ? -1 : 1;
            b[0] = s * p.headRoll; b[1] = s * p.yaw; b[2] = p.pitch; b[3] = s * p.lean; b[4] = s * p.hipsX; b[5] = p.hipsY; b[6] = s * p.hipsRoll;
            Fill(p.left, h[mirror ? 1 : 0]); Fill(p.right, h[mirror ? 0 : 1]); if (act != null) Gesture();
        }
        wb = p != null ? 1 : 0; dur = seconds >= 0 ? seconds : (p != null ? p.blend : .45f); t = dur > 0 ? 0 : 1; hold = p != null ? p.hold : 0;
    }

    void Begin(LDGesture g, int side)
    {
        actSide = side; var m = core.arms[side]; var o = core.arms[1 - side];
        act = new LDGestureRun(g, m != null ? m.RestUpper : 0, m != null ? m.RestFlex : 0, o != null ? o.RestUpper : 0, o != null ? o.RestFlex : 0);
    }

    public void Update(double dt)
    {
        if (act != null) { if (act.Step(dt * Current.gestureSpeed, hold <= 0)) Gesture(); else EndGesture(); }
        if (t < 1) t = Math.Min(1, t + dt / dur);
        else if (act == null && hold > 0 && Current != null) { hold -= dt; if (hold <= 0) Play(null); }
        lift[0] = lift[1] = 0;
        if (Going)
        {
            beat += dt * Current.bpm / 60 * tempo;
            if (Current.loops > 0 && beat >= Math.Round(Current.loops) * Current.beats.Length) Play(null); else Dance();
        }
        double w = Now(), U = core.U, k = LDRigSolverMath.Smooth01(t);
        goal.headRoll = v[0]; goal.yaw = v[1]; goal.pitch = v[2]; goal.lean = v[3]; goal.hipsDx = v[4] * U; goal.hipsDy = v[5] * U; goal.hipsRoll = v[6];
        goal.headRollW = .3 + .7 * w; goal.hipsW = goal.hipsRollW = goal.leanW = w;
        for (int i = 0; i < 2; i++)
        {
            var o = goal.hands[i]; var s = h[i];
            o.kind = s.kind; o.x = s.x; o.y = s.y; o.anchor = s.anchor; o.along = s.along; o.outward = s.outward;
            var q = goal.feet[i]; q.dx = v[7 + i] * U; q.dy = -lift[i] * U; q.tilt = 0; q.planted = 1 - (lift[i] > 0 ? Math.Min(1, lift[i] / .05) : 0);
            o.upper = s.upper; o.flex = s.flex; o.palm = s.palm;
            o.contact = ca[i] + (s.contact - ca[i]) * k; o.turn = ta[i] + (s.turn - ta[i]) * k; o.blend = t;
        }
    }
}
