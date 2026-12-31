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

    [Header("人の動きの記録から写した腕の動き")]
    [Tooltip("poses.json の motions の名前。入れると、上の手の値や下の拍ではなく、記録した人の腕の動きをそのまま使います(頭・顔・背骨・腰の値は足されます)。空にすると、手の値や拍で動きます。")]
    [LDLabel("使う動きの名前")] public string motion = "";
    [LDLabel("動きの速さ(1 が記録のまま)", .25f, 2f)] public float motionSpeed = 1f;
    [Tooltip("くり返しが始まってこの秒数がたつと、動きがだんだん小さくなり、長く続けても疲れない大きさで落ち着きます。0 で、ずっと同じ大きさ。")]
    [LDLabel("動きが落ち着き始めるまでの時間(秒)", 0f, 20f)] public float calm;
    [Tooltip("腕は、上腕 → ひじ → 手首の順に動き出し、止まる時に少しだけ行き過ぎてから落ち着きます。0 で行き過ぎません。")]
    [LDLabel("腕が行き過ぎてから落ち着く強さ", 0f, 1f)] public float settle = .5f;

    [Header("くり返す動き(拍で書いた物。拍が空なら、止まった姿勢)")]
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

/// <summary>人の動きの記録(モーションキャプチャ)を、この絵の腕の角度へ写した物。ld/rig/mocap.py が作る。並びは1コマに1つ。</summary>
[Serializable]
public class LDPoseMotion
{
    [LDLabel("名前")] public string name = "";
    [LDLabel("元の記録")] public string source = "";
    [LDLabel("1秒のコマ数")] public float fps = 20f;
    [Tooltip("最後のコマの次に戻るコマ。-1 で、くり返さずに最後の形で止まります。")]
    [LDLabel("くり返しの始まりのコマ")] public int loopFrom = -1;
    [Tooltip("くり返しの1回りが、何拍分か。入れると、ダンスの速さ(BPM)に合わせて動きます。0 なら記録の速さのまま。")]
    [LDLabel("1回りの拍の数")] public float beats;
    [HideInInspector] public float[] leftArm = new float[0], leftElbow = new float[0], leftWrist = new float[0], rightArm = new float[0], rightElbow = new float[0], rightWrist = new float[0], headRoll = new float[0], lean = new float[0], hipsX = new float[0], hipsY = new float[0];
    [HideInInspector] public float[] leftFootX = new float[0], rightFootX = new float[0], leftFootLift = new float[0], rightFootLift = new float[0];   // 足は、踏みかえる動きだけに入っている
    public bool Usable { get { int n = leftArm != null ? leftArm.Length : 0; return n > 1 && fps > 0f && loopFrom < n - 1 && Same(leftElbow, n) && Same(leftWrist, n) && Same(rightArm, n) && Same(rightElbow, n) && Same(rightWrist, n) && Same(headRoll, n) && Same(lean, n) && Same(hipsX, n) && Same(hipsY, n); } }
    static bool Same(float[] v, int n) { return v != null && v.Length == n; }

    /// <summary>f コマ目(小数)の値。並びは線を引っぱる点(mocap.py が、線が元の値を通るように決めてある)なので、速さも速さの変わり方も切れない。</summary>
    public double At(float[] v, double f)
    {
        int n = v != null ? v.Length : 0; if (n < 2) return 0; if (loopFrom < 0) f = Math.Min(f, n - 1);
        int g = (int)Math.Floor(f); double t = f - g, a = v[Index(g - 1, n)], b = v[Index(g, n)], c = v[Index(g + 1, n)], d = v[Index(g + 2, n)];
        return ((1 - t) * (1 - t) * (1 - t) * a + (3 * t * t * t - 6 * t * t + 4) * b + (-3 * t * t * t + 3 * t * t + 3 * t + 1) * c + t * t * t * d) / 6;
    }
    /// <summary>くり返す所の平均(動きを小さくする時の真ん中)。</summary>
    public double Mean(float[] v) { int n = v != null ? v.Length : 0, k = Math.Max(0, loopFrom); if (n < 2) return 0; double s = 0; for (int i = k; i < n; i++) s += v[i]; return s / (n - k); }
    int Index(int g, int n) { return g < 0 ? 0 : g < n ? g : loopFrom < 0 ? n - 1 : loopFrom + (g - loopFrom) % (n - loopFrom); }
}

[Serializable]
public class LDPoseFile
{
    public int schema = 1;
    public LDPoseMotion[] motions = new LDPoseMotion[0];
    public LDPoseData[] poses = new LDPoseData[0];
}

/// <summary>姿勢から姿勢へ、なめらかに移す。goal の中身を書き換える(計算だけ。Unity の部品は LDPosePlayer)。</summary>
public class LDPoseBlend
{
    readonly LDRigSolverCore core; readonly LDRigSolverGoal goal;
    const int N = 9;   // 頭の傾き・顔の左右・上下・背骨・腰の横・腰の下・腰の傾き・左足の横・右足の横
    double[] a = new double[N], b = new double[N], v = new double[N];
    double beat; bool mir; readonly double[] lift = new double[2];
    // 腕のつなぎ: 移り始めた時の角度と速さ(速さは、少しずつ消す)
    const double Carry = .1; double since; readonly double[] fu = new double[2], ff = new double[2], vu = new double[2], vf = new double[2], pu = new double[2], pf = new double[2]; double lastDt;
    LDPoseMotion clip; double frame, amp = 1;
    double Rec(float[] v) { double x = clip.At(v, frame); if (amp >= 1) return x; double m = clip.Mean(v); return m + (x - m) * amp; }
    /// <summary>人の動きの記録から写した動きの一覧。姿勢の motion の名前で使う。</summary>
    public LDPoseMotion[] motions = new LDPoseMotion[0];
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
            if (t < 1 && !Going && clip == null) lift[i] = up * Math.Sin(Math.PI * q) * Math.Min(1, Math.Abs(d) / .1);
        }
        return wa + (wb - wa) * k;
    }
    bool Going { get { return clip == null && Current != null && Current.Moves; } }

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
            o.turn = At(Wrist + q, beat - p.wristLag) * size - 18 * Math.Tanh(p.wristDrag * size * drag / 18);
        }
    }

    /// <summary>人の動きの記録の、今のコマの形を b と手の目標に書く。</summary>
    void Record()
    {
        var p = Current; var c = clip; bool d = c.beats > 0; double sz = d ? size : 1, s = mir ? -1 : 1;
        bool feet = c.leftFootX != null && c.leftFootX.Length > 0, own = false; for (int i = 0; i < 2; i++) own = own || (core.legs[i] != null && !core.legs[i].locked);
        double go = feet && !own ? .4 : 1; amp = p.calm > 0 && c.loopFrom >= 0 ? 1 - .65 * LDRigSolverMath.Smooth01((since - p.calm) / p.calm) : 1;   // 足先が絵に無いキャラは、踏みかえずに、その場でゆれるだけにする
        b[0] = s * (p.headRoll + sz * Rec(c.headRoll)); b[3] = s * (p.lean + sz * Rec(c.lean)); b[4] = s * (p.hipsX + sz * go * Rec(c.hipsX)); b[5] = p.hipsY + sz * Math.Max(0, Rec(c.hipsY));   // 腰は、立った高さより上げない(足が浮く。脚が途中で切れた絵では、切れ目が見える)
        for (int i = 0; i < 2; i++)
        {
            bool l = (i == 0) != mir;
            if (feet) { b[7 + i] = s * sz * Rec(l ? c.leftFootX : c.rightFootX); lift[i] = sz * Math.Max(0, Rec(l ? c.leftFootLift : c.rightFootLift)); }
            var m = core.arms[i]; var o = h[i]; o.kind = 0; if (m == null) continue;
            o.kind = 4; o.anchor = ""; o.along = o.outward = o.contact = 0;
            o.upper = m.RestUpper + (Rec(l ? c.leftArm : c.rightArm) - m.RestUpper) * sz; o.flex = m.RestFlex + (Rec(l ? c.leftElbow : c.rightElbow) - m.RestFlex) * sz; o.turn = sz * Rec(l ? c.leftWrist : c.rightWrist);
        }
    }

    /// <summary>腕の移り方: 出だしはなめらかで、止まる前に少し行き過ぎてから落ち着く(減衰するばねの応え)。x は 0〜1、settle が大きいほど行き過ぎる。</summary>
    static double Swing(double x, double settle)
    {
        if (x <= 0) return 0; if (x >= 1) return 1;
        const double A = 4.2; double z = LDRigSolverMath.Clamp(1 - .4 * settle, .5, .98), B = A * Math.Sqrt(1 - z * z) / z;
        return 1 - Math.Exp(-A * x) * (Math.Cos(B * x) + A / B * Math.Sin(B * x)) * (1 - LDRigSolverMath.Smooth01((x - .7) / .3));
    }

    static void Fill(LDPoseHand s, LDRigSolverHand o)
    {
        o.kind = 0; o.anchor = ""; o.along = o.outward = o.contact = o.turn = o.upper = o.flex = 0;
        if (s == null || string.IsNullOrEmpty(s.anchor)) return;
        o.kind = 2; o.anchor = s.anchor; o.along = s.along; o.outward = s.outward; o.contact = s.contact; o.turn = s.turn;
    }

    /// <summary>姿勢へ移り始める。p が null ならふだんの姿勢へ戻す。mirror で左右を入れ替える。seconds が 0 以上なら、かける時間を決め直す。</summary>
    public void Play(LDPoseData p, bool mirror = false, float seconds = -1f)
    {
        wa = Now(); Array.Copy(v, a, N); double k = LDRigSolverMath.Smooth01(t);
        for (int i = 0; i < 2; i++)
        {
            ca[i] += (h[i].contact - ca[i]) * k; ta[i] = goal.hands[i].turn;
            if (core.arms[i] != null) { var m = core.arms[i]; fu[i] = m.tu; ff[i] = m.tf; vu[i] = lastDt > 0 ? (m.tu - pu[i]) / lastDt : 0; vf[i] = lastDt > 0 ? (m.tf - pf[i]) / lastDt : 0; core.ContactPoint(i, out double px, out double py); core.ChestLocal(px, py, out goal.hands[i].fromX, out goal.hands[i].fromY); }
        }
        Current = p; beat = frame = since = 0; mir = mirror; clip = null; if (p != null && !string.IsNullOrEmpty(p.motion) && motions != null) foreach (var c in motions) if (c != null && c.name == p.motion && c.Usable) { clip = c; break; }
        if (Going) Lay(p); for (int i = 0; i < N; i++) b[i] = 0; Fill(null, h[0]); Fill(null, h[1]);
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
        lift[0] = lift[1] = 0; since += dt;
        if (clip != null)
        {
            int n = clip.leftArm.Length - Math.Max(0, clip.loopFrom); frame += dt * Current.motionSpeed * (clip.beats > 0 ? n / (clip.beats * 60 / Current.bpm) * tempo : clip.fps); Record();
        }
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
            var o = goal.hands[i]; var s = h[i]; var m = core.arms[i]; double st = Current != null ? Current.settle : .3, kw = Swing((t - .2) / .8, 0);
            o.mix = m != null; if (m != null) { double e = Carry * (1 - Math.Exp(-since / Carry)); o.fromU = fu[i] + vu[i] * e; o.fromF = ff[i] + vf[i] * e; pu[i] = m.tu; pf[i] = m.tf; }
            o.wU = Swing(t / .85, st); o.wF = Swing((t - .1) / .9, st);
            o.kind = s.kind; o.x = s.x; o.y = s.y; o.anchor = s.anchor; o.along = s.along; o.outward = s.outward;
            var q = goal.feet[i]; q.dx = v[7 + i] * U; q.dy = -lift[i] * U; q.tilt = 0; q.planted = 1 - (lift[i] > 0 ? Math.Min(1, lift[i] / .05) : 0);
            o.upper = s.upper; o.flex = s.flex;
            o.contact = ca[i] + (s.contact - ca[i]) * k; o.turn = ta[i] + (s.turn - ta[i]) * kw; o.blend = t;
        }
        lastDt = dt;
    }
}
