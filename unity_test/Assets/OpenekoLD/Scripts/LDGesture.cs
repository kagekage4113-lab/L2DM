// 身ぶり(手を振る・指さす・ピースなど): 腕・手首・手の形・指・頭・体・目を、1つの時計で一緒に動かす。ld/rig/gesture.py と同じ計算。
//   腕だけを別に動かすと操り人形に見えるので、「いつ・どれだけ動くか」を全部まとめて1つの割り付けにしてある。
//   腕の角度は「元絵の形からの振れ」で書き、大きく上げた所では体つきに寄らない向きになるように、元絵の腕の角度で直す。
//   割り付けの数字と考え方: mvrks-inc/image-to-live2d(Apache-2.0)。入れ方は ld/rig/gesture_import.py、条件は LD_claude/Rig/arm_swap/。
using System;
using UnityEngine;
using Openeko;

[Serializable]
public class LDGestureTrack
{
    [Tooltip("arm 上腕・elbow ひじ・wrist 手首(する側の腕。2 が付くと反対の腕)、yaw・pitch・headRoll 頭、lean・hipsX・lift・shrug 体、gazeX・gazeY・lidL・lidR・smileL・smileR・brow・browIn 目と眉、side 手のひらの返り、grip にぎる、curl0〜4・fan0〜4 親指から小指の曲げと開き。")]
    [LDLabel("動かす所")] public string axis = "";
    [LDLabel("秒と値(交互)")] public float[] keys = new float[0];
}

[Serializable]
public class LDGestureHand
{
    [LDLabel("秒")] public float t;
    [Tooltip("空なら、ふだんの手。")]
    [LDLabel("手の形")] public string hand = "";
}

[Serializable]
public class LDGesture
{
    [LDLabel("名前")] public string name = "";
    [LDLabel("割り付けの元")] public string source = "";
    [LDLabel("長さ(秒)")] public float seconds;
    [Tooltip("ずっと続ける姿勢の時は、この間をゆっくり行き来して待ち、やめた時に残りを動きます。")]
    [LDLabel("待つ所の始まり(秒)")] public float stayFrom;
    [LDLabel("待つ所の終わり(秒)")] public float stayTo;
    [LDLabel("手の形の入れ替え")] public LDGestureHand[] hands = new LDGestureHand[0];
    [LDLabel("動き")] public LDGestureTrack[] tracks = new LDGestureTrack[0];
    public bool Stays { get { return stayTo > stayFrom; } }
}

/// <summary>身ぶりの、1つの時刻の値を出す。線は打った点を全部通り、行き過ぎず、止まる所と折り返す所で速さが 0 になる。</summary>
public sealed class LDGestureRun
{
    public static readonly string[] Axes =
    {
        "arm", "elbow", "wrist", "arm2", "elbow2", "wrist2", "yaw", "pitch", "headRoll", "lean", "hipsX", "lift", "shrug",
        "gazeX", "gazeY", "lidL", "lidR", "smileL", "smileR", "brow", "browIn", "side", "grip",
        "curl0", "curl1", "curl2", "curl3", "curl4", "fan0", "fan1", "fan2", "fan3", "fan4"
    };
    public const int Arm = 0, Elbow = 1, Wrist = 2, Arm2 = 3, Elbow2 = 4, Wrist2 = 5, Yaw = 6, Pitch = 7, Roll = 8, Lean = 9, HipsX = 10, Lift = 11, Shrug = 12,
        GazeX = 13, GazeY = 14, LidL = 15, LidR = 16, SmileL = 17, SmileR = 18, Brow = 19, BrowIn = 20, Side = 21, Grip = 22, Curl = 23, Fan = 28, Count = 33;

    public readonly LDGesture G;
    readonly double[][] ts = new double[Count][], vs = new double[Count][], ms = new double[Count][];
    public readonly double[] v = new double[Count];
    public double time; public bool leaving;
    double wait;
    // 前腕を外から上へ起こす時、この角度(度)より先は、曲げをこの割合に浅くする(1枚の絵のひじが、とがって見えないように。割り付けの強弱は残る)
    public const double DeepFrom = 90, DeepKeep = .6;

    static double Neutral(int a) { return a == LidL || a == LidR ? 1 : 0; }

    /// <summary>upper・flex: する側と反対の側の腕の、元絵での角度(LDRigSolverArm の RestUpper・RestFlex)。腕が無ければ 0。</summary>
    public LDGestureRun(LDGesture g, double upper, double flex, double upper2, double flex2)
    {
        G = g;
        foreach (var t in g.tracks)
        {
            int a = Array.IndexOf(Axes, t.axis), n = t.keys != null ? t.keys.Length / 2 : 0; if (a < 0 || n == 0) continue;
            var x = new double[n + 2]; var y = new double[n + 2]; x[0] = 0; y[0] = y[n + 1] = Neutral(a); x[n + 1] = g.seconds;
            for (int i = 0; i < n; i++)
            {
                double q = t.keys[2 * i + 1];
                if (a == Arm || a == Arm2) q = -q + (6 - (a == Arm ? upper : upper2)) * Math.Min(1, Math.Abs(q) / 40);       // 外へ上げる向きを正に。大きく上げた所は、真下から 6−q 度
                else if (a == Elbow || a == Elbow2)
                {
                    double r = a == Elbow ? flex : flex2; q += (-2 - r) * Math.Min(1, Math.Abs(q) / 75);
                    double f = q + r; if (f < -DeepFrom) q = -DeepFrom + (f + DeepFrom) * DeepKeep - r;
                }
                x[i + 1] = t.keys[2 * i]; y[i + 1] = q;
            }
            ts[a] = x; vs[a] = y; ms[a] = Slopes(x, y);
        }
        Sample();
    }

    // 点ごとの速さ: 上り続け・下り続けの所だけ、前後の速さの調和平均。ほかは 0
    static double[] Slopes(double[] x, double[] y)
    {
        var m = new double[x.Length];
        for (int i = 1; i < x.Length - 1; i++)
        {
            double a = x[i] - x[i - 1], b = x[i + 1] - x[i]; if (a <= 0 || b <= 0) continue;
            double p = (y[i] - y[i - 1]) / a, q = (y[i + 1] - y[i]) / b; if (p * q > 0) m[i] = 2 * p * q / (p + q);
        }
        return m;
    }

    public double At(int a, double t)
    {
        var x = ts[a]; if (x == null) return Neutral(a); var y = vs[a]; int n = x.Length;
        if (t <= x[0]) return y[0]; if (t >= x[n - 1]) return y[n - 1];
        int i = 0; while (i < n - 2 && t > x[i + 1]) i++;
        double h = x[i + 1] - x[i]; if (h <= 0) return y[i + 1];
        double u = (t - x[i]) / h, w = 1 - u, s = u * u * (3 - 2 * u);
        return y[i] + (y[i + 1] - y[i]) * s + h * u * w * (w * ms[a][i] - u * ms[a][i + 1]);
    }

    /// <summary>腕の割り付けがあるか。無い身ぶり(悩むなど)は、腕は姿勢の手の目標で動かす。</summary>
    public bool HasArms { get { return ts[Arm] != null; } }
    void Sample() { for (int a = 0; a < Count; a++) v[a] = At(a, time); }

    /// <summary>dt 秒進める。hold: 待つ所で待つ(ずっと続ける姿勢)。終わったら false。</summary>
    public bool Step(double dt, bool hold)
    {
        if (G.Stays && hold && !leaving && time + dt >= G.stayFrom)
        {
            // 待つ所: 2倍の遅さで、ゆっくり行き来する
            double L = G.stayTo - G.stayFrom; if (wait <= 0) wait = Math.Max(1e-9, time + dt - G.stayFrom); else wait += dt;
            time = G.stayFrom + L * (.5 - .5 * Math.Cos(Math.PI * wait / (2 * L)));
        }
        else time += dt;
        bool end = time >= G.seconds; if (end) time = G.seconds; Sample(); return !end;
    }

    /// <summary>待つのをやめて、残りを動く。</summary>
    public void Leave() { leaving = true; }
    /// <summary>手のひらの側が見える手の絵か(親指が体の外側に来る)。手首を曲げてよい向きが、手の甲の絵と左右逆になる。</summary>
    public static bool Palm(string hand) { return !string.IsNullOrEmpty(hand) && hand != "rest" && hand != "default" && hand != "original"; }
    /// <summary>今の手の形の名前(空なら、ふだんの手)。</summary>
    public string Hand { get { string h = ""; if (G.hands != null) foreach (var q in G.hands) if (time >= q.t) h = q.hand ?? ""; return h; } }
}
