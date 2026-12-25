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
    [LDLabel("左腕を外へ上げる(度、0 真下・90 真横)", -30f, 120f)] public float leftArm = 20f;
    [Tooltip("肩から手首までの長さ。腕をまっすぐ伸ばした時が 1。小さくするとひじが曲がります。")]
    [LDLabel("左腕の伸ばし方", .4f, 1f)] public float leftReach = .98f;
    [LDLabel("右腕を外へ上げる(度、0 真下・90 真横)", -30f, 120f)] public float rightArm = 20f;
    [LDLabel("右腕の伸ばし方", .4f, 1f)] public float rightReach = .98f;
}

[Serializable]
public class LDPoseData
{
    [LDLabel("名前")] public string name = "";
    [Tooltip("別の呼び名。感情の名前(joy など)やジェスチャーの名前(think など)を入れると、それで呼べます。")]
    [LDLabel("別の呼び名")] public string[] keys = new string[0];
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

    [Header("くり返す動き(ダンスなど。拍が空なら、止まった姿勢)")]
    [Tooltip("1拍ごとの体の形。拍の頭でその形になるようにつなぎ、最後の拍の次は最初の拍へ戻ります。入れると、上の頭・背骨・腰・手の値は使いません。")]
    [LDLabel("拍ごとの形")] public LDPoseBeat[] beats = new LDPoseBeat[0];
    [LDLabel("速さ(1分の拍の数)", 30f, 240f)] public float bpm = 120f;
    [Tooltip("この回数くり返したら、ふだんの姿勢へ戻る。0 で次に呼ばれるまで続ける。")]
    [LDLabel("くり返す回数", 0f, 32f)] public float loops;
    [LDLabel("拍ごとに腰を沈める深さ(胴の長さが1)", 0f, .2f)] public float bounce;
    [LDLabel("足を出す時に上げる高さ(胴の長さが1)", 0f, .3f)] public float stepLift = .07f;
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
}

/// <summary>姿勢から姿勢へ、なめらかに移す。goal の中身を書き換える(計算だけ。Unity の部品は LDPosePlayer)。</summary>
public class LDPoseBlend
{
    readonly LDRigSolverCore core; readonly LDRigSolverGoal goal;
    const int N = 9;   // 頭の傾き・顔の左右・上下・背骨・腰の横・腰の下・腰の傾き・左足の横・右足の横
    double[] a = new double[N], b = new double[N], v = new double[N];
    double beat; bool mir; readonly double[] lift = new double[2];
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
            if (t < 1 && !Going) lift[i] = up * Math.Sin(Math.PI * q) * Math.Min(1, Math.Abs(d) / .1);
        }
        return wa + (wb - wa) * k;
    }
    bool Going { get { return Current != null && Current.Moves; } }

    // 拍と拍の間。拍の 8 割で次の形に着いて、残りは止める
    static double Between(double p, double q, double f) { return p + (q - p) * LDRigSolverMath.Smooth01(f * 1.25); }
    /// <summary>くり返す動きの、今の拍の形を b と手の目標に書く。</summary>
    void Dance()
    {
        var p = Current; int n = p.beats.Length, i0 = (int)Math.Floor(beat) % n; double f = beat - Math.Floor(beat), s = (mir ? -1 : 1) * size; var x = p.beats[i0]; var y = p.beats[(i0 + 1) % n];
        bool feet = false; for (int i = 0; i < 2; i++) feet = feet || (core.legs[i] != null && !core.legs[i].locked);
        double go = feet ? 1 : .7;   // 足先が絵に無いキャラは、その場でゆれるだけにする
        b[0] = s * Between(x.headRoll, y.headRoll, f); b[1] = b[2] = b[6] = 0; b[3] = s * Between(x.lean, y.lean, f); b[4] = s * go * Between(x.hipsX, y.hipsX, f);
        double c = Math.Cos(Math.PI * beat); b[5] = p.bounce * size * c * c;
        for (int i = 0; i < 2; i++)
        {
            bool left = (i == 0) != mir; double u = left ? x.leftFootX : x.rightFootX, w = left ? y.leftFootX : y.rightFootX;
            b[7 + i] = s * Between(u, w, f); double e = Math.Min(1, f * 1.25); lift[i] = p.stepLift * Math.Sin(Math.PI * e) * Math.Min(1, Math.Abs(w - u) * size / .1);
            var m = core.arms[i]; var o = h[i];   // 腕の座標は、体の外の側が x の小さい方 o.kind = 0; if (m == null) continue;
            double an = Between(left ? x.leftArm : x.rightArm, left ? y.leftArm : y.rightArm, f), r = Between(left ? x.leftReach : x.rightReach, left ? y.leftReach : y.rightReach, f) * (m.L1 + m.l2);
            double rest = Math.Atan2(m.Sx - m.Wx, m.Wy - m.Sy) / LDRigSolverMath.DEG; an = (rest + (an - rest) * size) * LDRigSolverMath.DEG;
            o.kind = 3; o.anchor = ""; o.along = o.outward = o.contact = o.turn = 0; o.x = core.m[i] * (m.Sx - r * Math.Sin(an)); o.y = m.Sy + r * Math.Cos(an);
        }
    }

    static void Fill(LDPoseHand s, LDRigSolverHand o)
    {
        o.kind = 0; o.anchor = ""; o.along = o.outward = o.contact = o.turn = 0;
        if (s == null || string.IsNullOrEmpty(s.anchor)) return;
        o.kind = 2; o.anchor = s.anchor; o.along = s.along; o.outward = s.outward; o.contact = s.contact; o.turn = s.turn;
    }

    /// <summary>姿勢へ移り始める。p が null ならふだんの姿勢へ戻す。mirror で左右を入れ替える。seconds が 0 以上なら、かける時間を決め直す。</summary>
    public void Play(LDPoseData p, bool mirror = false, float seconds = -1f)
    {
        wa = Now(); Array.Copy(v, a, N); double k = LDRigSolverMath.Smooth01(t);
        for (int i = 0; i < 2; i++)
        {
            ca[i] += (h[i].contact - ca[i]) * k; ta[i] += (h[i].turn - ta[i]) * k;
            if (core.arms[i] != null) { core.ContactPoint(i, out double px, out double py); core.ChestLocal(px, py, out goal.hands[i].fromX, out goal.hands[i].fromY); }
        }
        Current = p; beat = 0; mir = mirror; for (int i = 0; i < N; i++) b[i] = 0; Fill(null, h[0]); Fill(null, h[1]);
        if (p != null)
        {
            double s = mirror ? -1 : 1;
            b[0] = s * p.headRoll; b[1] = s * p.yaw; b[2] = p.pitch; b[3] = s * p.lean; b[4] = s * p.hipsX; b[5] = p.hipsY; b[6] = s * p.hipsRoll;
            Fill(p.left, h[mirror ? 1 : 0]); Fill(p.right, h[mirror ? 0 : 1]);
        }
        wb = p != null ? 1 : 0; dur = seconds >= 0 ? seconds : (p != null ? p.blend : .45f); t = dur > 0 ? 0 : 1; hold = p != null ? p.hold : 0;
    }

    public void Update(double dt)
    {
        if (t < 1) t = Math.Min(1, t + dt / dur);
        else if (hold > 0 && Current != null) { hold -= dt; if (hold <= 0) Play(null); }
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
            o.contact = ca[i] + (s.contact - ca[i]) * k; o.turn = ta[i] + (s.turn - ta[i]) * k; o.blend = t;
        }
    }
}
