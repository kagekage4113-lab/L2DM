// 立体の腕の計算だけ(Unity の部品は LDArm3D)。3D の腕と手の網目(ld_arm3d.json)を、キャラの絵の腕の長さに合わせ、骨で曲げ、絵を貼った袖の筒をかぶせる。
//   座標: x 右・y 上・z 手前。単位は「元絵の画素 × scale」(arm3d.json)。全キャラ同じ計算で、キャラごとの処理は無い。
//   腕と手の形: MakeHuman の体(CC0)。ひねりを腕の長さに沿って少しずつ分ける考え方: aigamedev916/anime-body の twist.rs(Apache-2.0)。
using System;
using System.Collections.Generic;
using Openeko;

[Serializable]
public class LDArm3DMesh
{
    public int schema; public string source = ""; public string[] bones = new string[0];
    public float[] joint = new float[0], x = new float[0], normal = new float[0], hollow = new float[0], weight = new float[0]; public int[] bone = new int[0], tri = new int[0];
}

[Serializable]
public class LDArm3DSleeve
{
    public string id = "", side = "", texture = ""; public float[] shoulder = new float[0], elbow = new float[0], wrist = new float[0], skin = new float[0], shade = new float[0], inside = new float[0];
    public int ringSize; public float[] ringAt = new float[0], ring = new float[0], ringUv = new float[0]; public int[] tri = new int[0]; public float sleeveEnd, sleeveHalf; public float[] holeTop = new float[0], holeBottom = new float[0]; public bool sameCloth; public float[] flank = new float[0], flankInk = new float[0];   // flank: わきの下から、胴の横のふちを下へたどった点(LDArm3DWeb)。flankInk: その所に、もう輪郭線が描いてあるか(0〜1)
    public int yokeRows, yokeCols; public float[] yoke = new float[0]; public int[] yokeRings = new int[0]; public float[] yokeBox = new float[0]; public bool inFront;   // 肩の布(LDArm3DYoke)。inFront: 元の絵で、腕が胴の手前に描いてある
}

[Serializable]
public class LDArm3DFile
{
    public int schema; public string name = ""; public int width, height; public float scale = 1f, distance = 4100f, depthMax, face; public bool cut; public float[] center = new float[0], mouth = new float[0], bodyBox = new float[0]; public LDArm3DSleeve[] arms = new LDArm3DSleeve[0];
}

[Serializable]
public class LDArm3DShape
{
    [LDLabel("名前")] public string name = "";
    [LDLabel("指の関節の回転(度、親指から小指、付け根から先)")] public float[] rot = new float[0];
}

[Serializable]
public class LDArm3DSide
{
    [LDLabel("上腕の向き(外・上・手前)")] public float[] u = new float[0];
    [LDLabel("前腕の向き(外・上・手前)")] public float[] l = new float[0];
    [LDLabel("手首の行き先(体の真ん中から。腕の長さが1)")] public float[] reach = new float[0];
    [LDLabel("手を当てる所(空=体の真ん中、chin・mouth=顔、elbow・forearm・hand=反対の腕)")] public string at = "";
    [LDLabel("手のどこを当てるか(0=手首、1=指の付け根。手のひらの側)", -1f, 2f)] public float grip;
    [LDLabel("ひじを向ける方(外・上・手前)")] public float[] pole = new float[0];
    [LDLabel("指先の向き(外・上・手前)")] public float[] f = new float[0];
    [LDLabel("手のひらの向き(外・上・手前)")] public float[] p = new float[0];
    [LDLabel("指の形")] public string shape = "";
    [LDLabel("手の絵の名前(空で立体の手。絵が無い時も立体の手)")] public string hand = "";
    public bool Used { get { return f != null && f.Length == 3; } }
}

[Serializable]
public class LDArm3DPose
{
    [LDLabel("名前")] public string name = "";
    [LDLabel("別の呼び名")] public string[] keys = new string[0];
    [LDLabel("右腕(骨の名前が Right の側)")] public LDArm3DSide right = new LDArm3DSide();
    [LDLabel("左腕(骨の名前が Left の側)")] public LDArm3DSide left = new LDArm3DSide();
    [LDLabel("左右に振る角度(度)", 0f, 45f)] public float swing;
    [LDLabel("上下に動かす角度(度)", 0f, 45f)] public float pump;
    [LDLabel("1秒に振る回数", .2f, 4f)] public float hz = 1f;
    public bool Matches(string key)
    {
        if (string.IsNullOrEmpty(key)) return false; key = key.Trim(); if (string.Equals(name, key, StringComparison.OrdinalIgnoreCase)) return true;
        if (keys != null) foreach (var k in keys) if (string.Equals(k, key, StringComparison.OrdinalIgnoreCase)) return true; return false;
    }
}

[Serializable]
public class LDArm3DPoses { public int schema; public LDArm3DShape[] shapes = new LDArm3DShape[0]; public LDArm3DPose[] poses = new LDArm3DPose[0]; }

/// <summary>手のサインの絵1枚(arm3d_hands.py が測る)。腕が真下へ伸びる向きの右手。単位はまとめた絵の画素。</summary>
[Serializable]
public class LDArm3DHandPic
{
    public const int SeamAt = 16;      // seam: 指と指の間の線。1本を16点で持ち、点ごとに (x, y, z, 太さ)。手首から見た場所で、手首の太さが1(右手)。spots: お手本に無い線が出る所 (x, y, z, 半径)
    public string name = ""; public float[] rect = new float[0], wrist = new float[0], edges = new float[0], marks = new float[0], shape = new float[0], palmShape = new float[0], seam = new float[0], spots = new float[0]; public float width, line;   // marks: 指の関節20点(手首から見た右・上。親指から小指、付け根から先)、rect: 左下と大きさ、wrist: 左下から見た手首、edges: 下の端から手首までの左右のふち(8か所、手首の真ん中から)
}
[Serializable]
public class LDArm3DHands { public int schema, width, height; public LDArm3DHandPic[] hands = new LDArm3DHandPic[0]; public float[] palmAt = new float[0]; }   // shape・palmShape・palmAt: サインごとの形の直し(LDArm3DFingers)

public struct LDV3
{
    public double x, y, z; public LDV3(double x, double y, double z) { this.x = x; this.y = y; this.z = z; }
    public static LDV3 operator +(LDV3 a, LDV3 b) { return new LDV3(a.x + b.x, a.y + b.y, a.z + b.z); }
    public static LDV3 operator -(LDV3 a, LDV3 b) { return new LDV3(a.x - b.x, a.y - b.y, a.z - b.z); }
    public static LDV3 operator *(LDV3 a, double k) { return new LDV3(a.x * k, a.y * k, a.z * k); }
    public double Dot(LDV3 b) { return x * b.x + y * b.y + z * b.z; }
    public LDV3 Cross(LDV3 b) { return new LDV3(y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x); }
    public double Length { get { return Math.Sqrt(x * x + y * y + z * z); } }
    public LDV3 Unit { get { double l = Length; return l < 1e-12 ? new LDV3(1, 0, 0) : this * (1 / l); } }
}

/// <summary>3×3 の回転。</summary>
public struct LDM3
{
    public double a, b, c, d, e, f, g, h, i;
    public static readonly LDM3 One = new LDM3 { a = 1, e = 1, i = 1 };
    public static LDM3 Columns(LDV3 x, LDV3 y, LDV3 z) { return new LDM3 { a = x.x, b = y.x, c = z.x, d = x.y, e = y.y, f = z.y, g = x.z, h = y.z, i = z.z }; }
    public LDM3 T { get { return new LDM3 { a = a, b = d, c = g, d = b, e = e, f = h, g = c, h = f, i = i }; } }
    public static LDV3 operator *(LDM3 m, LDV3 v) { return new LDV3(m.a * v.x + m.b * v.y + m.c * v.z, m.d * v.x + m.e * v.y + m.f * v.z, m.g * v.x + m.h * v.y + m.i * v.z); }
    public static LDM3 operator *(LDM3 m, LDM3 n)
    {
        return new LDM3 { a = m.a * n.a + m.b * n.d + m.c * n.g, b = m.a * n.b + m.b * n.e + m.c * n.h, c = m.a * n.c + m.b * n.f + m.c * n.i, d = m.d * n.a + m.e * n.d + m.f * n.g, e = m.d * n.b + m.e * n.e + m.f * n.h, f = m.d * n.c + m.e * n.f + m.f * n.i, g = m.g * n.a + m.h * n.d + m.i * n.g, h = m.g * n.b + m.h * n.e + m.i * n.h, i = m.g * n.c + m.h * n.f + m.i * n.i };
    }
    public static LDM3 Axis(LDV3 n, double t)
    {
        n = n.Unit; double s = Math.Sin(t), k = 1 - Math.Cos(t), o = 1 - k;
        return new LDM3 { a = o + k * n.x * n.x, b = k * n.x * n.y - s * n.z, c = k * n.x * n.z + s * n.y, d = k * n.x * n.y + s * n.z, e = o + k * n.y * n.y, f = k * n.y * n.z - s * n.x, g = k * n.x * n.z - s * n.y, h = k * n.y * n.z + s * n.x, i = o + k * n.z * n.z };
    }
    public static LDM3 Exp(LDV3 v) { double t = v.Length; return t < 1e-9 ? One : Axis(v, t); }
    public LDV3 Log
    {
        get
        {
            double t = Math.Acos(Math.Max(-1, Math.Min(1, (a + e + i - 1) / 2))); if (t < 1e-6) return new LDV3();
            if (t > Math.PI - 1e-3)
            {
                // ほぼ半回転: 回る軸は (R + 1) の一番長い列
                var p = new LDV3(a + 1, d, g); var q = new LDV3(b, e + 1, h); var r = new LDV3(c, f, i + 1); var m = p.Length > q.Length ? p : q; if (r.Length > m.Length) m = r; m = m.Unit;
                var w = new LDV3(h - f, c - g, d - b); return m * (w.Dot(m) < 0 ? -t : t);
            }
            return new LDV3(h - f, c - g, d - b) * (t / (2 * Math.Sin(t)));
        }
    }
    /// <summary>p を q の向きへ、一番近い道で回す。</summary>
    public static LDM3 Swing(LDV3 p, LDV3 q)
    {
        p = p.Unit; q = q.Unit; double c = p.Dot(q); var v = p.Cross(q); if (c < -.9999) return Axis(Math.Abs(p.y) < .9 ? new LDV3(0, 1, 0) : new LDV3(0, 0, 1), Math.PI); double s = v.Length;
        return s < 1e-12 ? One : Axis(v, Math.Atan2(s, c));
    }
    /// <summary>x 軸(腕の向き)まわりのひねり。</summary>
    public double Roll { get { double w = Math.Sqrt(Math.Max(0, 1 + a + e + i)) / 2, x = (h - f) / (4 * w + 1e-9), t = 2 * Math.Atan2(x, w); return t - 2 * Math.PI * Math.Floor((t + Math.PI) / (2 * Math.PI)); } }
}

/// <summary>1本の腕。</summary>
public sealed partial class LDArm3DLimb
{
    public const int Upper = 0, Lower = 1, Hand = 2, Finger = 3, Bones = 18;
    public static int Parent(int b) { return b < 3 ? b - 1 : (b - 3) % 3 == 0 ? Hand : b - 1; }
    const double DEG = Math.PI / 180;

    public readonly bool right; public readonly double sg, lu, ll; public readonly LDV3 S, E, W; public readonly LDArm3DSleeve src;
    readonly LDV3[] rest, nrm, jp = new LDV3[Bones]; int[] bi; float[] bw; public readonly int[] tri, sleeveTri; public readonly float[] hollow;
    /// <summary>曲げた後の点と面の向き(腕・袖)。</summary>
    public readonly LDV3[] skin, skinN, cloth, clothN; public readonly double[] fore, hand;   // fore: ひじより先か(0〜1)、hand: 手首より先か(0〜1)
    readonly LDV3 d1, d2; readonly double ln; readonly double[] along_; public double along(int i) { return along_[i]; }               // along: 上腕 0〜1・前腕 1〜2 の場所
    readonly LDM3[] world = new LDM3[Bones]; readonly LDV3[] at = new LDV3[Bones];
    readonly int[] near; readonly float[] nearK; readonly int[][] link; readonly LDV3[] tmp; readonly int[] order; readonly int lastRing;
    /// <summary>肩が上がってずれた量(手首の行き先を決める時に使う)。</summary>
    public LDV3 shift;
    /// <summary>肩が上がった角度(ラジアン、反時計回り)。袖ぐりも一緒に回す。</summary>
    public double lift;
    /// <summary>鎖骨の付け根(肩の布が体に付いて動くのに使う)。</summary>
    public LDV3 clav;
    /// <summary>肩の布。素材が無い時は null。useYoke で使うかを選ぶ。</summary>
    public readonly LDArm3DYoke yoke; public bool useYoke = true; public double yokeStiff = 1, lineInset = 4;
    /// <summary>付け根の輪の数(この輪までが、肩の布の裏にある筒)。</summary>
    public int RootRing { get { return yoke == null ? 0 : src.yokeRings[0]; } }
    /// <summary>袖の輪ごとの、描く時だけ後ろへ下げる奥行き。</summary>
    public readonly double[] clothBack; double[] updown;
    /// <summary>今の関節の位置(肩・ひじ・手首)。</summary>
    public LDV3 Joint(int b) { return at[b]; }
    /// <summary>今の関節の、画面から見た回転。</summary>
    public LDM3 World(int b) { return world[b]; }
    /// <summary>手首から中指の付け根まで。</summary>
    public double palm { get { return (jp[Finger + 6] - jp[Hand]).Length; } }
    /// <summary>立ち姿の、関節ごとの回転(親から見た値)。</summary>
    public readonly LDM3[] restPose = new LDM3[Bones];

    public LDArm3DLimb(LDArm3DMesh m, LDArm3DSleeve s, double thick, double handSize, double fold = 0, double fat_ = 1, double bone = 0, double taper = 0)
    {
        src = s; right = s.side == "right"; sg = right ? -1 : 1; S = P2(s.shoulder); E = P2(s.elbow); W = P2(s.wrist); lu = (E - S).Length; ll = (W - E).Length;
        for (int b = 0; b < Bones; b++) jp[b] = new LDV3(m.joint[3 * b] * (right ? 1 : -1), m.joint[3 * b + 1], m.joint[3 * b + 2]);
        double mu = Math.Abs(jp[Lower].x - jp[Upper].x), ml = Math.Abs(jp[Hand].x - jp[Lower].x), k = (lu + ll) / (mu + ml), ku = lu / mu, kl = ll / ml, kh = k * handSize, end = s.sleeveEnd;
        var u = jp[Upper]; Func<LDV3, LDV3> fit = v =>
        {
            double t = (v.x - u.x) * sg, x = t < mu ? t * ku : t < mu + ml ? lu + (t - mu) * kl : lu + ll + (t - mu - ml) * kh, f = Clamp((t - mu - ml * .55) / (ml * .45)), r = k * thick * (1 - f) + kh * f;
            return new LDV3(sg * x, (v.y - u.y) * r, (v.z - u.z) * r);
        };
        int n = m.x.Length / 3; rest = new LDV3[n]; nrm = new LDV3[n]; hollow = m.hollow; bi = m.bone; bw = m.weight; along_ = new double[n]; fore = new double[n];
        for (int i = 0; i < n; i++)
        {
            double mx = right ? 1 : -1; var q = fit(new LDV3(m.x[3 * i] * mx, m.x[3 * i + 1], m.x[3 * i + 2])); nrm[i] = new LDV3(m.normal[3 * i] * mx, m.normal[3 * i + 1], m.normal[3 * i + 2]); double t = q.x * sg;
            // 袖の中に入る所は、少し細くする(袖の布から突き出ないように)
            double thin = 1 - Clamp((end - 4 - t) / 20) * .24; q.y *= thin; q.z *= thin; rest[i] = q; along_[i] = t < lu ? t / lu : 1 + (t - lu) / ll; fore[i] = Smooth((t - lu) / (.35 * ll));
        }
        for (int b = 0; b < Bones; b++) jp[b] = fit(jp[b]);
                // 手の面の向きを、まわりとならす(関節のしわごとに影が縞にならず、描いた絵のような大きな影になる)
        hand = new double[n]; for (int i = 0; i < n; i++) hand[i] = Smooth((along_[i] - 1.93) / .1);
        for (int it = 0; it < 14; it++)
        {
            var a = new LDV3[n]; for (int i = 0; i < m.tri.Length; i += 3) { int p0 = m.tri[i], p1 = m.tri[i + 1], p2 = m.tri[i + 2]; if (hand[p0] + hand[p1] + hand[p2] <= 0) continue; var c = nrm[p0] + nrm[p1] + nrm[p2]; a[p0] += c; a[p1] += c; a[p2] += c; }
            for (int i = 0; i < n; i++) if (hand[i] > 0 && a[i].Length > 1e-9) nrm[i] = (nrm[i] * (1 - hand[i]) + a[i].Unit * hand[i]).Unit;
        }
        if (fold > 0) Joints(m, fold, fat_, bone, taper);
        var list = new List<int>(); for (int i = 0; i < m.tri.Length; i += 3)
        {
            int p = m.tri[i], q = m.tri[i + 1], r = m.tri[i + 2]; if (rest[p].x * sg < end - 40 && rest[q].x * sg < end - 40 && rest[r].x * sg < end - 40) continue;   // 袖に隠れる所は描かない
            if (right) { list.Add(p); list.Add(q); list.Add(r); } else { list.Add(p); list.Add(r); list.Add(q); }
        }
        tri = list.ToArray(); skin = new LDV3[n]; skinN = new LDV3[n]; tmp = new LDV3[n];
        // ひじのまわりの点と、隣の点(曲げた角をならすのに使う)
        var ids = new List<int>(); var ks = new List<float>(); var idx = new int[n]; for (int i = 0; i < n; i++) { idx[i] = -1; double w = Clamp(1.5 - (rest[i] - jp[Lower]).Length / (.17 * (lu + ll))); if (w > 0) { idx[i] = ids.Count; ids.Add(i); ks.Add((float)w); } }
        near = ids.ToArray(); nearK = ks.ToArray(); var ln_ = new HashSet<int>[near.Length]; for (int i = 0; i < ln_.Length; i++) ln_[i] = new HashSet<int>();
        for (int i = 0; i < m.tri.Length; i += 3) for (int a = 0; a < 3; a++) { int p = m.tri[i + a], q = m.tri[i + (a + 1) % 3]; if (idx[p] >= 0) ln_[idx[p]].Add(q); if (idx[q] >= 0) ln_[idx[q]].Add(p); }
        link = new int[near.Length][]; for (int i = 0; i < link.Length; i++) { link[i] = new int[ln_[i].Count]; ln_[i].CopyTo(link[i]); }
        // 袖
        d1 = (E - S).Unit; d2 = (W - E).Unit; ln = lu; int rings = s.ringAt.Length; cloth = new LDV3[s.ring.Length / 2]; clothN = new LDV3[cloth.Length]; order = new int[rings]; var keys = new double[rings]; for (int i = 0; i < rings; i++) { order[i] = i; keys[i] = s.ringAt[i]; } Array.Sort(keys, order); lastRing = rings > 0 ? order[rings - 1] : 0; clothBack = new double[rings]; updown = new double[Math.Max(1, s.ringSize)]; clav = S; if (LDArm3DYoke.Has(s)) yoke = new LDArm3DYoke(s, S, d1, sg);
        Rest(); Pose(restPose);
        // 筒の面の表が外を向く並びにする(一番手前の面が手前を向いているか)
        sleeveTri = (int[])s.tri.Clone(); int best = -1; double far = double.MinValue; for (int i = 0; i < sleeveTri.Length; i += 3) { double z = cloth[sleeveTri[i]].z + cloth[sleeveTri[i + 1]].z + cloth[sleeveTri[i + 2]].z; if (z > far) { far = z; best = i; } }
        if (best >= 0 && (cloth[sleeveTri[best + 1]] - cloth[sleeveTri[best]]).Cross(cloth[sleeveTri[best + 2]] - cloth[sleeveTri[best]]).z > 0) for (int i = 0; i < sleeveTri.Length; i += 3) { int t = sleeveTri[i + 1]; sleeveTri[i + 1] = sleeveTri[i + 2]; sleeveTri[i + 2] = t; }
        Pose(restPose);
    }
    // ---------------------------------------------------------------- 手の関節の20点(絵の手と重ねるのに使う)
    public const int Marks = 20; LDV3[] tips; int[] mk; float[] mw;      // mk・mw: 手の点ごとに、どの点の動きをどれだけ受けるか(6つずつ)
    /// <summary>姿勢 r の時の、手の関節20点の場所。手首から見て、画面で前腕の向きを上、右手として見た時の右を右にする。facing: 手のひらがどれだけ手前を向くか(-1〜1)。D・cx・cy: 遠近の距離と画面の真ん中(手前の指ほど、真ん中から外へずれて見える)。</summary>
    public void MarksOf(LDM3[] r, double[] o, out double facing, double D = 1e9, double cx = 0, double cy = 0)
    {
        if (tips == null) Tips(); var Rl = r[Upper] * r[Lower]; var H = Rl * r[Hand]; double dx, dy; Up(Rl * (jp[Hand] - jp[Lower]), out dx, out dy); facing = (H * new LDV3(0, -1, 0)).z; double f = right ? 1 : -1; var w = JointOf(r, Hand); double near = Math.Max(D * .2, D - w.z);
        for (int i = 0; i < 5; i++) { int b = Finger + 3 * i; var R = H; var p = H * (jp[b] - jp[Hand]); for (int j = 0; j < 4; j++) { int k = 2 * (4 * i + j); double g = near / Math.Max(D * .2, D - w.z - p.z), x = p.x * g + (w.x - cx) * (g - 1), y = p.y * g + (w.y - cy) * (g - 1); o[k] = f * (x * dy - y * dx); o[k + 1] = x * dx + y * dy; if (j < 3) { R = R * r[b + j]; p += R * ((j < 2 ? jp[b + j + 1] : tips[i]) - jp[b + j]); } } }
    }
    /// <summary>前腕の、画面での向き。画面へまっすぐ向いている時は、上とみなす。</summary>
    public static double Up(LDV3 v, out double dx, out double dy) { double l = Math.Sqrt(v.x * v.x + v.y * v.y), a = v.Length; if (l < .2 * a) { dx = 0; dy = 1; return a; } dx = v.x / l; dy = v.y / l; return l; }
    void Tips()
    {
        tips = new LDV3[5]; for (int i = 0; i < 5; i++) { int b = Finger + 3 * i + 2; double far = 0; for (int q = 0; q < 2; q++) { var c = new LDV3(); int n = 0; for (int v = 0; v < rest.Length; v++) { double w = 0; for (int j = 0; j < 4; j++) if (bi[4 * v + j] == b) w += bw[4 * v + j]; if (w <= .5) continue; double d = (rest[v] - jp[b]).Length; if (q == 0) far = Math.Max(far, d); else if (d > far * .93) { c += rest[v]; n++; } } if (q == 1) tips[i] = jp[b] + (c * (1.0 / Math.Max(1, n)) - jp[b]) * .93; } }
        mk = new int[6 * rest.Length]; mw = new float[6 * rest.Length]; var sum = new double[Marks];
        for (int v = 0; v < rest.Length; v++)
        {
            Array.Clear(sum, 0, Marks);
            for (int j = 0; j < 4; j++)
            {
                int b = bi[4 * v + j]; double w = bw[4 * v + j]; if (w <= 0 || b < Hand) continue;
                if (b == Hand) { double t = 0; var k = new double[6]; for (int i = 0; i < 6; i++) { var d = rest[v] - (i < 5 ? jp[Finger + 3 * i] : jp[Hand]); t += k[i] = 1 / (d.Dot(d) + .01 * palm * palm); } for (int i = 0; i < 5; i++) sum[4 * i] += w * k[i] / t; }
                else { int i = (b - Finger) / 3, q = (b - Finger) % 3; var d = (q < 2 ? jp[b + 1] : tips[i]) - jp[b]; double t = Clamp((rest[v] - jp[b]).Dot(d) / d.Dot(d)); sum[4 * i + q] += w * (1 - t); sum[4 * i + q + 1] += w * t; }
            }
            for (int q = 0; q < 6; q++) { int m = 0; for (int i = 1; i < Marks; i++) if (sum[i] > sum[m]) m = i; mk[6 * v + q] = m; mw[6 * v + q] = (float)sum[m]; sum[m] = 0; }
        }
    }
    /// <summary>立体の手を、画面の中で d(20点のずれ、MarksOf と同じ向き)だけ形を変える。thin だけ細くする(絵の手の下からはみ出さないように)。Pose の後に呼ぶ。</summary>
    public void Bend(double[] d, double thin = 0)
    {
        if (tips == null) Tips(); double dx, dy; Up(at[Hand] - at[Lower], out dx, out dy); double f = right ? 1 : -1;
        for (int v = 0; v < skin.Length; v++) { if (mw[6 * v] <= 0) continue; double x = 0, y = 0; for (int q = 6 * v; q < 6 * v + 6; q++) { double w = mw[q]; if (w <= 0) break; x += w * d[2 * mk[q]]; y += w * d[2 * mk[q] + 1]; } x *= f; double t = thin * Clamp((along_[v] - 1.97) / .06); skin[v] += new LDV3(x * dy + y * dx - skinN[v].x * t, -x * dx + y * dy - skinN[v].y * t, 0); }
    }
    /// <summary>手の一番手前の奥行き。</summary>
    public double HandFront { get { double z = at[Hand].z; for (int v = 0; v < skin.Length; v++) if (along_[v] > 1.9) z = Math.Max(z, skin[v].z); return z; } }
    /// <summary>絵の中の点 (x, y) が、20点のずれ d でどれだけ動くか。m: 絵の20点。w: 手首の太さ。近い指の骨に付いて動き、手首より下は動かない。</summary>
    public static void Warp(double[] m, double[] d, double w, double x, double y, out double ox, out double oy)
    {
        double e = .05 * w * w, sum = 0; ox = oy = 0;
        for (int i = -1; i < 5; i++) for (int j = i < 0 ? 0 : -1; j < (i < 0 ? 1 : 3); j++)
        {
            int a = 2 * (4 * i + j), b = a + 2; bool root = j < 0; double ax = i < 0 || root ? 0 : m[a], ay = i < 0 ? -1.5 * w : root ? 0 : m[a + 1], bx = i < 0 ? 0 : m[b], by = i < 0 ? 0 : m[b + 1], ux = bx - ax, uy = by - ay, t = Clamp(((x - ax) * ux + (y - ay) * uy) / (ux * ux + uy * uy + 1e-9)), qx = x - ax - t * ux, qy = y - ay - t * uy, k = 1 / (qx * qx + qy * qy + e); k *= k; sum += k; if (i < 0) continue;
            ox += k * ((root ? 0 : d[a] * (1 - t)) + d[b] * t); oy += k * ((root ? 0 : d[a + 1] * (1 - t)) + d[b + 1] * t);
        }
        ox /= sum; oy /= sum;
    }
    /// <summary>手の先を除いた肌の三角形(絵の手を付けている時)。</summary>
    public int[] TriWithout(double from) { var o = new List<int>(); for (int i = 0; i < tri.Length; i += 3) if (along_[tri[i]] < from && along_[tri[i + 1]] < from && along_[tri[i + 2]] < from) { o.Add(tri[i]); o.Add(tri[i + 1]); o.Add(tri[i + 2]); } return o.ToArray(); }
    /// <summary>手首の太さ(立ち姿の、広い方)。</summary>
    public double wristWide { get { double a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (int i = 0; i < rest.Length; i++) if (Math.Abs(along_[i] - 1.98) < .035) { a = Math.Min(a, rest[i].y); b = Math.Max(b, rest[i].y); c = Math.Min(c, rest[i].z); d = Math.Max(d, rest[i].z); } return Math.Max(b - a, d - c); } }
    /// <summary>前腕の t(1〜2)の所の、画面で見た太さ。d: 前腕の向き(画面)。lo・hi: 腕の真ん中の線から左右のふちまで、deep: 手前へのふくらみ。</summary>
    public void Girth(double t, double dx, double dy, out double lo, out double hi, out double deep)
    {
        var c = at[Lower] + (at[Hand] - at[Lower]) * (t - 1); lo = 1e9; hi = -1e9; deep = 0; for (int i = 0; i < skin.Length; i++) if (Math.Abs(along_[i] - t) < .04) { var q = skin[i] - c; double x = q.x * dy - q.y * dx; lo = Math.Min(lo, x); hi = Math.Max(hi, x); deep = Math.Max(deep, q.z); }
        if (hi < lo) lo = hi = 0;
    }
    static LDV3 P2(float[] v) { return new LDV3(v[0], v[1], 0); }
    static double Clamp(double v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
    static double Smooth(double v) { v = Clamp(v); return v * v * (3 - 2 * v); }

    /// <summary>姿勢 r の時の関節の場所(腕は動かさずに計算だけ)。</summary>
    public LDV3 JointOf(LDM3[] r, int b) { var e = S + r[Upper] * (jp[Lower] - jp[Upper]); return b == Upper ? S : b == Lower ? e : e + r[Upper] * (r[Lower] * (jp[Hand] - jp[Lower])); }
    /// <summary>身ぶりの1本分(向きと手)を、関節ごとの回転(親から見た値)にする。from: 手首の行き先を測り始める点(体の真ん中の肩の高さ、または手を当てる所)。swing・pump: 前腕と手を振る角度(ラジアン)。</summary>
    public void Solve(LDArm3DSide q, float[] shape, LDV3 from, double swing, double pump, LDM3[] o)
    {
        LDV3 u, l, x = new LDV3(sg, 0, 0); var goalAt = S + shift; Func<float[], LDV3> v = a => new LDV3(a[0] * sg, a[1], a[2]);
        if (q.reach != null && q.reach.Length == 3)
        {
            double A = lu + ll; var d = from + new LDV3(sg * q.reach[0] * A, q.reach[1] * A, q.reach[2] * A) - S - shift; if (q.grip != 0) { var hf = v(q.f).Unit; var hp = v(q.p); hp = (hp - hf * hp.Dot(hf)).Unit; d -= hf * (q.grip * palm) + hp * (.28 * palm); } goalAt = d + S + shift; double top = A * .985, h2 = top * top - d.x * d.x - d.z * d.z; if (d.Length > top && h2 > 0) d.y = Math.Sign(d.y) * Math.Sqrt(h2);   // 届かない時は、左右と奥行きを守って高さで合わせる
            double L = Math.Max(Math.Abs(lu - ll) * 1.05, Math.Min(A * .998, d.Length)); d = d.Unit;
            double k = (lu * lu + L * L - ll * ll) / (2 * L), h = Math.Sqrt(Math.Max(0, lu * lu - k * k)); var p = v(q.pole != null && q.pole.Length == 3 ? q.pole : new[] { 1f, -1f, 0f }); p = (p - d * p.Dot(d)).Unit; var e = d * k + p * h; u = e.Unit; l = (d * L - e).Unit;
        }
        else { u = v(q.u).Unit; l = v(q.l).Unit; }
        var f = v(q.f).Unit; var pm = v(q.p);
        if (swing != 0) { var z = new LDV3(0, 0, 1); l = LDM3.Axis(z, swing) * l; var r = LDM3.Axis(z, 1.55 * swing); f = r * f; pm = r * pm; }
        if (pump != 0) { var r = LDM3.Axis(u.Cross(l), pump); l = r * l; f = r * f; pm = r * pm; }
        pm = (pm - f * pm.Dot(f)).Unit; var H = LDM3.Columns(f, pm, f.Cross(pm)) * LDM3.Columns(x, new LDV3(0, -1, 0), x.Cross(new LDV3(0, -1, 0))).T;
        From(u, l, H, o); Fingers(shape, o); wanted = goalAt;
    }
    /// <summary>姿勢が求めた手首の場所(reach を使う時)。</summary>
    public LDV3 wanted;
    void From(LDV3 u, LDV3 l, LDM3 H, LDM3[] o)
    {
        var x = new LDV3(sg, 0, 0); var hx = H * x; double bend = Math.Acos(Math.Max(-1, Math.Min(1, hx.Dot(l)))), max = 75 * DEG; if (bend > max) { var k = LDM3.Axis(hx.Cross(l), bend - max); H = k * H; hx = H * x; }   // 人の手首は 75 度ほどまで
        var Rl = LDM3.Swing(hx, l) * H; var Ru = LDM3.Swing(Rl * x, u) * Rl; o[Upper] = Ru; o[Lower] = Ru.T * Rl; o[Hand] = Rl.T * H;
    }
    /// <summary>指の形。null なら立ち姿の指。</summary>
    public void Fingers(float[] shape, LDM3[] o)
    {
        for (int i = 0; i < 15; i++) o[Finger + i] = shape == null || shape.Length < 45 ? restPose[Finger + i] : LDM3.Exp(new LDV3(shape[3 * i], shape[3 * i + 1] * (right ? 1 : -1), shape[3 * i + 2] * (right ? 1 : -1)) * DEG);
    }
    /// <summary>上げ下げの途中で前腕が真横へ振り出さないよう、体の前を通る道へ目標を寄せる(人が手を上げる時と同じ)。今の前腕が目標の向きに近づくと、元の目標へ戻る。</summary>
    public void Front(LDM3[] now, LDM3[] goal, double strength)
    {
        var x = new LDV3(sg, 0, 0); var Ru = goal[Upper]; var Rl = Ru * goal[Lower]; var c = now[Upper] * now[Lower] * x; var g = Rl * x; double ang = Math.Acos(Math.Max(-1, Math.Min(1, c.Dot(g)))) / DEG, w = Smooth((ang - 30) / 50) * strength; if (w <= 0) return;
        var mid = (c * .55 + g + new LDV3((Ru * x).y > 0 ? .5 * sg : -.35 * sg, 0, 1.5)).Unit; var R = LDM3.Exp(LDM3.Swing(g, mid).Log * w) * Rl; goal[Lower] = Ru.T * R;
    }
    void Rest()
    {
        var x = new LDV3(sg, 0, 0); var d = E - S; var l = W - E; l.z += .1 * (lu + ll); var Ru = LDM3.Swing(x, d) * LDM3.Axis(new LDV3(1, 0, 0), -20 * DEG); var Rl = LDM3.Swing(d, l) * Ru; restPose[Upper] = Ru; restPose[Lower] = Ru.T * Rl; restPose[Hand] = LDM3.One; for (int i = Finger; i < Bones; i++) restPose[i] = LDM3.One;
    }
    /// <summary>平面の腕の向き(画面の中の上腕・前腕。長さ 1 より短い分は手前へ出ている)から。ダンスやマウスでつかむ時、立ち姿に使う。turn: 手首の回転(外へがプラス、ラジアン)。</summary>
    public void Flat(double ux, double uy, double lx, double ly, double turn, LDM3[] o)
    {
        // 前腕は少し手前へ出す。上を向いた前腕は手のひらを前へ、下を向いた前腕は手のひらを体へ向ける
        double way = Math.Atan2(sg * lx, -ly), up = Smooth((Math.Abs(way) / DEG - 60) / 60), a = way + turn, du = ux * ux + uy * uy, dl = lx * lx + ly * ly;
        var u = new LDV3(ux, uy, Math.Max(.1, Math.Sqrt(Math.Max(0, 1 - du)))); var l = new LDV3(lx, ly, Math.Max(.14 + .2 * up, Math.Sqrt(Math.Max(0, 1 - dl)))); var f = new LDV3(sg * Math.Sin(a), -Math.Cos(a), .1);
        var p = new LDV3(-sg * Math.Cos(a), -Math.Sin(a), .2) * (1 - up) + new LDV3(0, 0, 1) * up; f = f.Unit; p = (p - f * p.Dot(f)).Unit; var x = new LDV3(sg, 0, 0); var y = new LDV3(0, -1, 0);
        From(u.Unit, l.Unit, LDM3.Columns(f, p, f.Cross(p)) * LDM3.Columns(x, y, x.Cross(y)).T, o);
    }

    /// <summary>関節ごとの回転(親から見た値)で、腕と袖を曲げる。</summary>
    public void Pose(LDM3[] r)
    {
        for (int b = 0; b < Bones; b++) { int p = Parent(b); if (p < 0) { world[b] = r[b]; at[b] = S; } else { world[b] = world[p] * r[b]; at[b] = at[p] + world[p] * (jp[b] - jp[p]); } }
        double ru = -r[Upper].Roll, rl = -r[Lower].Roll, rh = r[Hand].Roll;
        for (int i = 0; i < rest.Length; i++)
        {
            LDV3 v = new LDV3(), n = new LDV3(); double t = along_[i];
            for (int j = 0; j < 4; j++)
            {
                double w = bw[4 * i + j]; if (w <= 0) continue; int b = bi[4 * i + j]; var q = rest[i] - jp[b]; var m = nrm[i];
                if (b < 2)
                {
                    // ひねり: 上腕は付け根で、前腕はひじで、ひねりを全部戻す。前腕の先は手のひねりに合わせる
                    double x = b == 0 ? t : t - 1, s, tw; if (b == 0) { s = Clamp((.65 - x) / .69); s = (s < .5 ? s * s : s - .25) / .75; tw = ru * s; } else { s = Clamp((1 - x) / .95); tw = rl * s + rh * (1 - s); }
                    double c = Math.Cos(tw), k = Math.Sin(tw); q = new LDV3(q.x, q.y * c - q.z * k, q.y * k + q.z * c); m = new LDV3(m.x, m.y * c - m.z * k, m.y * k + m.z * c);
                }
                v += (world[b] * q + at[b]) * w; n += (world[b] * m) * w;
            }
            skin[i] = v; skinN[i] = n.Unit;
        }
        PoseFingers();
        // ひじを深く曲げた角を、まわりの点とならして丸める。細くなった分は面の向きへ戻す
        double g = Clamp(((world[Upper].T * world[Lower]).Log.Length / DEG - 50) / 70);
        if (g > 0)
        {
            for (int it = 0; it < 10; it++)
            {
                for (int i = 0; i < near.Length; i++) { var a = new LDV3(); var k = link[i]; for (int j = 0; j < k.Length; j++) a += skin[k[j]]; tmp[i] = k.Length == 0 ? skin[near[i]] : skin[near[i]] + (a * (1.0 / k.Length) - skin[near[i]]) * (nearK[i] * g * .5); }
                for (int i = 0; i < near.Length; i++) skin[near[i]] = tmp[i];
            }
            double fat = .0075 * (lu + ll); for (int i = 0; i < near.Length; i++) skin[near[i]] += skinN[near[i]] * (nearK[i] * g * fat);
        }
        PoseSleeve();
    }

    // 輪の中心を、ひじでなめらかに曲がる線に沿って並べる
    LDM3 R1, R2; LDV3 lv, dR; double k0; bool longSleeve; double wElbow;
    void Frame(double x, out LDM3 R, out LDV3 d)
    {
        double k = k0 + (1 - k0) * Smooth((x / ln + .05) / .6), g = longSleeve ? Smooth((x - ln + wElbow) / (2 * wElbow)) : 0; R = k < 1 ? LDM3.Exp(lv * k) : R1; if (g > 0) R = R1 * LDM3.Exp(dR * g); d = (d1 + (d2 - d1) * g).Unit;
    }
    void PoseSleeve()
    {
        int n = src.ringSize, m = src.ringAt.Length; if (n == 0 || m == 0) return;
        R1 = LDM3.Swing(d1, at[Lower] - at[Upper]); R2 = LDM3.Swing(R1 * d2, at[Hand] - at[Lower]) * R1; lv = R1.Log; dR = (R1.T * R2).Log; wElbow = src.sleeveHalf * 1.7; longSleeve = src.ringAt[lastRing] > ln * 1.2;
        bool hole = src.holeTop.Length == 2 && src.holeBottom.Length == 2; double join = hole ? 1 : 0; k0 = hole ? join : Clamp((lv.Length / DEG - 50) / 80) * .8;
        // 長袖: なめらかな線は、ひじの角を近道するので、袖口が手首からずれる。その分を、ひじから先で少しずつ戻す
        LDV3 off = new LDV3(); double tl = src.ringAt[lastRing];
        if (longSleeve) { LDV3 e = S; double st = tl / 60; for (int i = 0; i < 60; i++) { double xm = (i + .5) * st; LDM3 q; LDV3 v; Frame(xm, out q, out v); if (xm < ln * .6) q = R1; e += (q * v) * st; } off = at[Lower] + (at[Hand] - at[Lower]).Unit * (tl - ln) - e; }
        LDV3 c = S; double x = 0; LDM3 R; LDV3 d;
        for (int q = 0; q < m; q++)
        {
            int j = order[q]; double t = src.ringAt[j]; LDV3 o;
            if (t < 0) { LDM3 r0; LDV3 e0; Frame(0, out r0, out e0); o = S + (r0 * e0) * t; Frame(t, out R, out d); }
            else { int s = Math.Max(1, (int)((t - x) / 3)); double st = (t - x) / s; for (int i = 0; i < s; i++) { double xm = x + st / 2; Frame(xm, out R, out d); if (xm < ln * .6) R = R1; c += (R * d) * st; x += st; } o = c; Frame(t, out R, out d); }
            if (longSleeve) o += off * Smooth((t - .55 * ln) / (.75 * (tl - .55 * ln)));
            var nx = new LDV3(-d.y, d.x, 0); for (int i = 0; i < n; i++) { int v = j * n + i; cloth[v] = o + R * (nx * src.ring[2 * v] + new LDV3(0, 0, src.ring[2 * v + 1])); }
            if (j == lastRing) tip = (R * d).Unit;
        }
        if (join > 0) Join(join);
        bool yk = yoke != null && useYoke; Array.Clear(clothBack, 0, clothBack.Length); if (join > 0 && (!src.sameCloth || yk && !src.inFront))
        {
            // 服の下から出る袖: 腕を手前へ出していない時は、上腕を服(ベスト・フリルなど)の後ろへ置く。服のふちの線が袖で隠れないように
            double back = 1 - Smooth(((at[Lower] - at[Upper]).Unit.z - .15) / .4), far = Math.Min(.95 * ln, src.sleeveEnd - .9 * src.sleeveHalf); for (int q = 0; q < m; q++) { double w = back * (1 - Smooth((src.ringAt[order[q]] - .4 * far) / (.6 * far))) * 1.7 * src.sleeveHalf; if (w > 0) clothBack[order[q]] = w; }
        }
        if (yk) { yoke.Pose(cloth, clothBack, S, d1, R1, (at[Lower] - at[Upper]).Unit, lift, shift, clav, yokeStiff, Pointing); if (join > 0) Under(1 - Pointing); Web(1 - Pointing); }
        moved = Math.Max(Smooth((lv.Length / DEG - 15) / 45), Smooth((dR.Length / DEG - 15) / 45));
        if (sleeveTri == null) return; for (int i = 0; i < clothN.Length; i++) clothN[i] = new LDV3();
        for (int i = 0; i < sleeveTri.Length; i += 3) { int a = sleeveTri[i], b = sleeveTri[i + 1], e = sleeveTri[i + 2]; var w = (cloth[e] - cloth[a]).Cross(cloth[b] - cloth[a]); clothN[a] += w; clothN[b] += w; clothN[e] += w; }
        for (int i = 0; i < clothN.Length; i++) clothN[i] = clothN[i].Unit;
    }
    // 肩の布の裏にある筒を、布の上のふちからはみ出さないように寄せる。見えるのは、わきの下の側だけになる
    double Pointing { get { return Smooth(((at[Lower] - at[Upper]).Unit.z - .25) / .6); } }      // 腕が手前へ出ている度合い
    void Under(double amount)
    {
        int n = src.ringSize, near = src.yokeRings[0]; double t0 = src.ringAt[0], t1 = src.ringAt[near]; int top = 0; for (int i = 1; i < n; i++) if (updown[i] > updown[top]) top = i;
        for (int q = 0; q <= near; q++) { var U = yoke.Top((src.ringAt[q] - t0) / (t1 - t0), lineInset) - cloth[q * n + top]; U.z = 0; for (int i = 0; i < n; i++) cloth[q * n + i] += U * (amount * (updown[i] + 1) / 2); }
    }
    /// <summary>袖を、服の袖ぐり(肩の先とわきの下を通る輪)につなぐ。輪は服に付いたまま動かず、そこから上腕の途中まで、面をなめらかに張り渡す。だから腕を上げても、付け根の丸い端や、わきの切れ目が出ない。</summary>
    void Join(double g)
    {
        int n = src.ringSize, m = src.ringAt.Length, near = -1; double end = Math.Min(.5 * ln, .72 * src.ringAt[lastRing]); for (int q = 0; q < m; q++) if (src.ringAt[order[q]] <= end) near = q; if (near < 2) return;
        double h = src.sleeveHalf, t0 = src.ringAt[order[0]], t1 = src.ringAt[order[near]]; var roll = LDM3.Axis(new LDV3(0, 0, 1), lift); LDV3 T = roll * (P2(src.holeTop) - P2(src.shoulder)) + S, B = roll * (P2(src.holeBottom) - P2(src.shoulder)) + S, C = (T + B) * .5, up = (T - B) * .5; double H = up.Length; up = up.Unit; var z = new LDV3(0, 0, 1); var outw = new LDV3(-sg * up.y, sg * up.x, 0); if (outw.x * sg > 0 == false) outw = outw * -1;
        // 輪の中の点と、腕の輪の点の対応: 腕の向きを、服から外へ向く向きへ一番近い道で戻した時に、同じ向きにある点
        var dir = (at[Lower] - at[Upper]).Unit; var back = LDM3.Swing(dir, outw); int j1 = order[near]; LDV3 c1 = new LDV3(); for (int i = 0; i < n; i++) c1 += cloth[j1 * n + i] * (1.0 / n);
        double rise = Smooth((dir.y + .2) / 1.0), deep = !src.sameCloth ? -1.15 * h : yoke != null && useYoke ? (-1.15 + 1.7 * Pointing) * h : .55 * h;      // 同じ布なら服の手前に重ね、違う布なら服の後ろから出す
        for (int i = 0; i < n; i++)
        {
            var e = back * (cloth[j1 * n + i] - c1).Unit; double a = e.Dot(up), b = e.z, l = Math.Sqrt(a * a + b * b); if (l < 1e-6) { a = 1; b = 0; l = 1; } a /= l; b /= l; updown[i] = a;
            var A = C + up * (a * H) - outw * (.12 * h) + z * (b * .85 * h + deep); var P1 = cloth[j1 * n + i]; double L = (P1 - A).Length; var go = (P1 - A).Unit;
            var ta = (go * (.55 + .45 * rise) + outw * (.45 * (1 - rise))) * L; var tb = (dir * .6 + go * .4) * L;
            for (int q = 0; q < near; q++)
            {
                int v = order[q] * n + i; double s = (src.ringAt[order[q]] - t0) / (t1 - t0), s2 = s * s, s3 = s2 * s; var p = A * (2 * s3 - 3 * s2 + 1) + ta * (s3 - 2 * s2 + s) + P1 * (3 * s2 - 2 * s3) + tb * (s3 - s2); cloth[v] = cloth[v] + (p - cloth[v]) * g;
            }
        }
    }
    double moved;
    /// <summary>袖に貼る絵の場所。立ち姿では元の絵と同じ。腕を動かした時は、筒の横や後ろが見えるので、絵を筒に沿って均等に回し、付け根は少し先の絵を使う(ふちの線や、引き伸ばした絵が出ないように)。</summary>
    public void SleeveUv(float[] o)
    {
        int n = src.ringSize, m = src.ringAt.Length, b = 0; for (int q = 0; q < m; q++) if (src.ringAt[order[q]] <= .6 * src.sleeveHalf) b = q; double g = moved; int near = yoke != null && useYoke ? src.yokeRings[0] : -1; bool hole = src.holeTop.Length == 2;
        for (int q = 0; q < m; q++)
        {
            int j = order[q], k = order[q < b ? b : q], j0 = hole ? k : j; for (int i = 0; i < n; i++)
            {
                double t = 2.0 * i / n; t = t > 1 ? t - 1 : 1 - t; int v = j * n + i, p = k * n, r = k * n + n / 2;      // t: 絵の端(1)から反対の端(0)まで
                double gq = near < 0 ? g : g * Smooth((src.ringAt[j] - src.ringAt[near]) / (.7 * ln)); for (int c = 0; c < 2; c++) { double a = src.ringUv[2 * (j0 * n + i) + c], e = src.ringUv[2 * r + c] + (src.ringUv[2 * p + c] - src.ringUv[2 * r + c]) * (.06 + .88 * t); o[2 * v + c] = (float)(a + (e - a) * gq); }
            }
        }
    }
    LDV3 tip;
    /// <summary>袖の先の向き(縁の線を袖口の外まで出すのに使う)。</summary>
    public LDV3 Tip { get { return tip; } }
    /// <summary>袖口の点か。</summary>
    public bool Mouth(int v) { return v / src.ringSize == lastRing; }
}

/// <summary>関節ごとの目標へ、肩 → ひじ → 手首 → 指の順に少し遅れて、ばねのように追いつく。</summary>
public sealed class LDArm3DSpring
{
    const int N = LDArm3DLimb.Bones, Keep = 16; public const double Dt = 1 / 120.0; readonly LDM3[] now = new LDM3[N]; readonly LDV3[] v = new LDV3[N]; readonly LDM3[][] past = new LDM3[Keep][]; int head; double rest;
    public LDM3[] Now { get { return now; } }
    public LDArm3DSpring(LDM3[] start) { for (int i = 0; i < Keep; i++) past[i] = (LDM3[])start.Clone(); Array.Copy(start, now, N); }
    static void Kind(int b, out double delay, out double w, out double z) { if (b == 0) { delay = 0; w = 9; z = .95; } else if (b == 1) { delay = .035; w = 10; z = .88; } else if (b == 2) { delay = .06; w = 11; z = .82; } else { delay = .07; w = 14; z = .85; } }
    /// <summary>dt 秒進める。speed: 追いつく速さ(1 が標準)、follow: 先へ行くほど遅れる強さ(1 が標準)。</summary>
    public void Step(LDM3[] goal, double dt, double speed, double follow)
    {
        rest += dt; int guard = 0;
        while (rest >= Dt && guard++ < 60)
        {
            rest -= Dt; head = (head + 1) % Keep; Array.Copy(goal, past[head], N);
            for (int b = 0; b < N; b++)
            {
                double delay, w, z; Kind(b, out delay, out w, out z); w *= speed; int k = Math.Min(Keep - 1, (int)Math.Round(delay * follow / Dt)); var g = (now[b].T * past[(head - k + Keep) % Keep][b]).Log;
                v[b] += (g * (w * w) - v[b] * (2 * z * w)) * Dt; now[b] = now[b] * LDM3.Exp(v[b] * Dt);
            }
        }
        if (guard >= 60) rest = 0;
    }
}
