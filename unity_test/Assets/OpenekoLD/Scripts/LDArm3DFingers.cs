// 立体の手の、指の関節(LDArm3DLimb の続き)。ゴム手袋のように見えないために、次の3つをする。どのキャラも同じ計算で、キャラごとの処理は無い。
//   1. 曲がる所を短くする: 元の網目は指の太さの約2倍の長さをかけて曲がり、管のようにしなる。関節の所だけで折れるようにする。
//      (曲がる長さの目安は、関節が見える手 = Godot XR Tools の手(CC0、Miodrag Sejic)を測った値。太さの 0.6〜1.2 倍)
//   2. 指を、でこぼこの無い丸い棒にする: 太さはお手本の手の絵8枚から測った値。曲げた時は、丸く曲がった真ん中の線に沿って並べるので、つぶれも角ばりも出ない。
//   3. 線と爪を付けられる: 爪の色・爪のふち・手のひらの線・節の線。肌の面に付いて一緒に動く。
//      (Live2D の手は、節のしわを描かず、手のひらの線は無いか1本、爪は薄い色だけ。だから、ふだんの濃さはほとんど 0。濃さは LDArm3D の Inspector で決める)
using System;
using System.Collections.Generic;

public sealed partial class LDArm3DLimb
{
    /// <summary>肌の上の線1本。場所は、肌の三角形の中の点で持つ(指を曲げても付いて動く)。</summary>
    public sealed class Crease
    {
        public int joint = -1;                       // この関節を曲げると濃さが変わる(-1 でいつも同じ)
        public double from, to = 1, straight, bent;  // from〜to(度)の間で、濃さが straight から bent へ変わる
        public double ink0, ink1, wide = 1;          // 色(0=影の色、1=線の色、2=爪の色。まっすぐ・曲げた時)、太さ(輪郭線が1)
        public int kind, finger, across;       // kind: 0 節の線、1 手のひらの線(親指の付け根)、2 手のひらの薄い線、3 爪のふち、4 爪の色(塗り)
        public int[] id; public double[] k, thin;  // 点ごとに、三角形の3点と混ぜる割合、細さ(0〜1)
        public int Count { get { return thin.Length; } }
    }
    public readonly List<Crease> creases = new List<Crease>();
    LDV3[] back;
    readonly double[] fingerR = new double[15];

    LDV3 Ahead(int f, int q) { int b = Finger + 3 * f; return ((q < 2 ? jp[b + q + 1] : tips[f]) - jp[b + q]).Unit; }
    /// <summary>指 f の背の向き(立ち姿)。</summary>
    LDV3 Back(int f, int q) { var a = Ahead(f, q); var d = f == 0 ? new LDV3(.53 * (right ? 1 : -1), -.02, .85) : new LDV3(0, 1, f == 1 ? .12 : f == 2 ? .06 : f == 3 ? -.12 : -.21); return (d - a * d.Dot(a)).Unit; }

    // 指の太さ(手首の太さが1)。お手本の手の絵8枚で測った値: 付け根の側・真ん中の節・先の節。指ごとに、ほぼ同じ太さの丸い棒になる
    static readonly double[] Thick = { .40, .375, .32, .345, .33, .315, .355, .34, .325, .34, .325, .305, .31, .29, .265 };
    const int Steps = 48;                       // 指1本を、付け根から先まで何こまに分けて曲げるか
    sealed class Tube { public double from, step, end; public readonly double[] joint = new double[3], half = new double[3]; public readonly LDM3[] rest = new LDM3[3]; public readonly LDV3[] c = new LDV3[Steps + 1], t = new LDV3[Steps + 1], y = new LDV3[Steps + 1], z = new LDV3[Steps + 1], k = new LDV3[Steps + 1]; public readonly double[] g = new double[Steps + 1]; }
    readonly Tube[] tubes = new Tube[5]; int[] swV, swF, swI, swU; double[] swA, swX, swY, swZ, swS, swL; LDV3[] swN; double knuckle;

    /// <summary>指の関節を作る。width: 関節の曲がる長さ(指の太さが1)、thick: 指の太さ(1 でお手本の絵と同じ)、bone: 曲げた関節の出っぱり、taper: 指先を細くする量。</summary>
    void Joints(LDArm3DMesh m, double width, double thick, double bone, double taper)
    {
        if (tips == null) Tips(); knuckle = bone; int n = rest.Length; back = new LDV3[15]; for (int f = 0; f < 5; f++) for (int q = 0; q < 3; q++) back[3 * f + q] = Back(f, q);
        var share = new double[5 * n]; for (int v = 0; v < n; v++) for (int j = 0; j < 4; j++) { int b = bi[4 * v + j]; if (b >= Finger) share[5 * v + (b - Finger) / 3] += bw[4 * v + j]; }
        double wide = palm * .481 / 1.08; for (int k = 0; k < 15; k++) fingerR[k] = Thick[k] * .5 * wide * thick;
        bi = (int[])bi.Clone(); bw = (float[])bw.Clone();
        for (int f = 0; f < 5; f++)
        {
            int b = Finger + 3 * f; var T = tubes[f] = new Tube(); double l0 = (jp[b + 1] - jp[b]).Length, l1 = (jp[b + 2] - jp[b + 1]).Length, l2 = (tips[f] - jp[b + 2]).Length / .93; T.joint[1] = l0; T.joint[2] = l0 + l1; T.end = l0 + l1 + l2 + (f == 0 ? .2 : .5) * fingerR[3 * f + 2]; T.from = -.5 * l0; T.step = (T.end - T.from) / Steps;
            for (int q = 0; q < 3; q++) { var a = Ahead(f, q); T.rest[q] = LDM3.Columns(a, back[3 * f + q], a.Cross(back[3 * f + q])); double room = q == 0 ? .45 * l0 : .47 * Math.Min(q == 1 ? l0 : l1, q == 1 ? l1 : l2); T.half[q] = q == 0 ? (f == 0 ? 0 : Math.Min(room, 1.1 * fingerR[3 * f])) : Math.Min(room, width * fingerR[3 * f + q]); }
            for (int q = 0; q < 3; q++) world[b + q] = LDM3.One; var hand0 = world[Hand]; world[Hand] = LDM3.One; var a0 = at[b]; at[b] = jp[b]; Sweep(f); at[b] = a0; world[Hand] = hand0;
        }
        // となりの点と、ならすための表(手だけ)
        var near = new HashSet<int>[n]; for (int i = 0; i < m.tri.Length; i += 3) for (int a = 0; a < 3; a++) { int p = m.tri[i + a], q = m.tri[i + (a + 1) % 3]; if (hand[p] < .5 || hand[q] < .5) continue; if (near[p] == null) near[p] = new HashSet<int>(); if (near[q] == null) near[q] = new HashSet<int>(); near[p].Add(q); near[q].Add(p); }
        // 指ごとの受け持ちの境を、なだらかにする
        for (int it = 0; it < 6; it++) { var old = (double[])share.Clone(); for (int v = 0; v < n; v++) if (near[v] != null) for (int f = 0; f < 5; f++) { double a = 0; foreach (int q in near[v]) a += old[5 * q + f]; share[5 * v + f] += (a / near[v].Count - share[5 * v + f]) * .5; } }
        // 付け根から先は、お手本の絵の太さの、でこぼこの無い丸い棒にする
        var mix = new double[n]; double x0, y0, z0, along0, s0_; int i0; var last = new double[5]; for (int v = 0; v < n; v++) for (int f = 0; f < 5; f++) if (share[5 * v + f] > .6) { Place(tubes[f], rest[v], out i0, out x0, out along0, out y0, out z0, out s0_); last[f] = Math.Max(last[f], s0_ + Math.Max(0, along0)); }
        for (int v = 0; v < n; v++)
        {
            int f = 0; for (int i = 1; i < 5; i++) if (share[5 * v + i] > share[5 * v + f]) f = i; double S = share[5 * v + f]; if (S < .02) continue; var T = tubes[f]; Place(T, rest[v], out i0, out x0, out along0, out y0, out z0, out s0_);
            double l = Math.Sqrt(y0 * y0 + z0 * z0), k = f == 0 ? Smooth((s0_ / T.joint[1] - .35) / .6) : Smooth((s0_ / T.joint[1] - .02) / .3); k *= Smooth((S - .3) / .6); mix[v] = Math.Max(1 - Math.Abs(2 * k - 1), k > .5 ? 0 : Math.Min(1, 3 * S)); if (k <= 0) continue; double j2 = T.joint[2]; if (s0_ > j2 && last[f] > j2) { double a = (Math.Min(T.end, j2 + (s0_ + Math.Max(0, along0) - j2) * (T.end - j2) / (last[f] - j2)) - T.from) / T.step; i0 = Math.Max(0, Math.Min(Steps - 1, (int)a)); x0 = a - i0; s0_ = T.from + a * T.step; along0 = 0; }   // 先の点を、指の先の丸みの頂点まで広げる
            double R, dR; Radius(f, s0_, taper, out R, out dR); if (l < 1e-9) l = 1e-9; double g = 1 + (R / l - 1) * k, q = Math.Sqrt(1 + dR * dR); LDV3 c, tt, ty, tz; Frame(T, i0, x0, out c, out tt, out ty, out tz); var n1 = ty * (y0 / l / q) + tz * (z0 / l / q) - tt * (dR / q); rest[v] = c + tt * (along0 * (1 - k)) + ty * (y0 * g) + tz * (z0 * g); nrm[v] = (nrm[v] * (1 - k) + n1 * k).Unit;
        }
        for (int it = 0; it < 10; it++) { var old = (LDV3[])rest.Clone(); var oldN = (LDV3[])nrm.Clone(); for (int v = 0; v < n; v++) if (mix[v] > 0 && near[v] != null) { LDV3 a = new LDV3(), b = new LDV3(); foreach (int q in near[v]) { a += old[q]; b += oldN[q]; } rest[v] += (a * (1.0 / near[v].Count) - rest[v]) * (.5 * mix[v]); nrm[v] = (nrm[v] * (1 - .6 * mix[v]) + b.Unit * (.6 * mix[v])).Unit; } }
        // 曲げる時に使う、真ん中の線から見た場所
        var V = new List<int>(); var F = new List<int>(); var I = new List<int>(); var A = new List<double>(); var X = new List<double>(); var Y = new List<double>(); var Z = new List<double>(); var W = new List<double>(); var N = new List<LDV3>(); var U = new List<int>(); var left = new List<double>();
        for (int v = 0; v < n; v++)
        {
            double all = 0; for (int f = 0; f < 5; f++)
            {
                double S = share[5 * v + f]; if (S < .01) continue; var T = tubes[f]; Place(T, rest[v], out i0, out x0, out along0, out y0, out z0, out s0_); LDV3 c, tt, ty, tz; Frame(T, i0, x0, out c, out tt, out ty, out tz); all += S; V.Add(v); F.Add(f); I.Add(i0); A.Add(x0); X.Add(along0); Y.Add(y0); Z.Add(z0); W.Add(S); N.Add(new LDV3(nrm[v].Dot(tt), nrm[v].Dot(ty), nrm[v].Dot(tz)));
            }
            double rem = 0; for (int j = 0; j < 4; j++) { if (bi[4 * v + j] >= Finger) bw[4 * v + j] = 0; rem += bw[4 * v + j]; } if (all == 0) { if (rem > 1e-6) for (int j = 0; j < 4; j++) bw[4 * v + j] = (float)(bw[4 * v + j] / rem); else { bi[4 * v] = Hand; bw[4 * v] = 1; } continue; }
            if (all > .99) { for (int i = W.Count - 1; i >= 0 && V[i] == v; i--) W[i] /= all; all = 1; } U.Add(v); left.Add(1 - all); if (rem > 1e-6) for (int j = 0; j < 4; j++) bw[4 * v + j] = (float)(bw[4 * v + j] * (1 - all) / rem); else { bi[4 * v] = Hand; bw[4 * v] = (float)(1 - all); }
        }
        swV = V.ToArray(); swF = F.ToArray(); swI = I.ToArray(); swA = A.ToArray(); swX = X.ToArray(); swY = Y.ToArray(); swZ = Z.ToArray(); swS = W.ToArray(); swN = N.ToArray(); swU = U.ToArray(); swL = left.ToArray();
        // 指と手のひらの境(形を直した時に、ここの段をならす)
        var all_ = new double[n]; for (int i = 0; i < V.Count; i++) all_[V[i]] = Math.Max(all_[V[i]], W[i]); var wv = new List<int>(); var wk = new List<double>(); var wide_ = new double[n]; for (int v = 0; v < n; v++) wide_[v] = all_[v] > .02 && all_[v] < .985 ? 1 : 0; for (int it = 0; it < 3; it++) { var old = (double[])wide_.Clone(); for (int v = 0; v < n; v++) if (near[v] != null) { double a = 0; foreach (int q in near[v]) a += old[q]; wide_[v] = Math.Max(old[v], .75 * a / near[v].Count); } } for (int v = 0; v < n; v++) if (wide_[v] > .05 && near[v] != null) { wv.Add(v); wk.Add(Math.Min(1, wide_[v])); }
        webV = wv.ToArray(); webK = wk.ToArray(); webN = new int[webV.Length][]; for (int i = 0; i < webN.Length; i++) { webN[i] = new int[near[webV[i]].Count]; near[webV[i]].CopyTo(webN[i]); } webT = new LDV3[webV.Length];
        Lines(m);
    }
    static void Frame(Tube T, int i, double x, out LDV3 c, out LDV3 t, out LDV3 y, out LDV3 z) { c = T.c[i] + (T.c[i + 1] - T.c[i]) * x; t = (T.t[i] + (T.t[i + 1] - T.t[i]) * x).Unit; y = (T.y[i] + (T.y[i + 1] - T.y[i]) * x).Unit; z = (T.z[i] + (T.z[i + 1] - T.z[i]) * x).Unit; }
    // 点 p が、指の真ん中の線のどこにあるか
    static void Place(Tube T, LDV3 p, out int i, out double x, out double along, out double y, out double z, out double s)
    {
        int best = 0; double far = 1e18; for (int j = 0; j <= Steps; j++) { var d = p - T.c[j]; double l = d.Dot(d); if (l < far) { far = l; best = j; } } double a = Math.Max(0, Math.Min(Steps, best + (p - T.c[best]).Dot(T.t[best]) / T.step)); i = Math.Min(Steps - 1, (int)a); x = a - i; LDV3 c, t, u, w; Frame(T, i, x, out c, out t, out u, out w); var o = p - c; along = o.Dot(t); y = o.Dot(u); z = o.Dot(w); s = T.from + a * T.step;
    }
    // 指 f の、付け根から s の所の半径と、その傾き。先は丸く閉じる
    void Radius(int f, double s, double taper, out double R, out double dR)
    {
        var T = tubes[f]; Func<double, double> g = x =>
        {
            double a = T.joint[1] * .5, b = (T.joint[1] + T.joint[2]) * .5, c = (T.joint[2] + T.end) * .5, r = x < b ? fingerR[3 * f] + (fingerR[3 * f + 1] - fingerR[3 * f]) * Smooth((x - a) / (b - a)) : fingerR[3 * f + 1] + (fingerR[3 * f + 2] - fingerR[3 * f + 1]) * Smooth((x - b) / (c - b)); r *= 1 - taper * Clamp(x / T.end) * Clamp(x / T.end);
            double cap = 1.9 * fingerR[3 * f + 2], e = Clamp((x - (T.end - cap)) / cap); return r * Math.Pow(1 - Math.Pow(e, 2.3), .55);
        };
        double d = .02 * T.end; R = g(s); dR = Math.Max(-4, Math.Min(1, (g(s + .5 * d) - g(s - .5 * d)) / d));
    }
    // 指の真ん中の線を、今の関節の向きに合わせて作る。関節では、half の長さをかけて丸く曲げる(両どなりの骨の場所は変わらない)
    void Sweep(int f)
    {
        var T = tubes[f]; int b = Finger + 3 * f; var P = new LDM3[4]; P[0] = f == 0 ? world[b] * T.rest[0] : world[Hand] * T.rest[0]; for (int q = 0; q < 3; q++) P[q + 1] = world[b + q] * T.rest[q];
        var log = new LDV3[3]; var fix = new double[3]; for (int q = 0; q < 3; q++)
        {
            log[q] = (P[q].T * P[q + 1]).Log; fix[q] = 1; if (T.half[q] <= 0) continue; var sum = new LDV3(); var ex = new LDV3(1, 0, 0); const int M = 16; for (int i = 0; i < M; i++) sum += LDM3.Exp(log[q] * Smooth((i + .5) / M)) * ex * (1.0 / M); var want = (ex + LDM3.Exp(log[q]) * ex) * .5; fix[q] = sum.Length > 1e-6 ? want.Dot(sum) / sum.Dot(sum) : 1;
        }
        Func<double, LDM3> at_ = s => { var R = P[0]; for (int q = 0; q < 3; q++) { double g = T.half[q] <= 0 ? (s >= T.joint[q] ? 1 : 0) : Smooth((s - T.joint[q]) / (2 * T.half[q]) + .5); if (g > 0) R = R * LDM3.Exp(log[q] * g); } return R; };
        var xx = new LDV3(1, 0, 0); var yy = new LDV3(0, 1, 0); var zz = new LDV3(0, 0, 1); for (int i = 0; i <= Steps; i++) { var R = at_(T.from + i * T.step); T.t[i] = R * xx; T.y[i] = R * yy; T.z[i] = R * zz; }
        T.c[0] = at[b] + P[0] * xx * T.from; const int Sub = 4; for (int i = 0; i < Steps; i++) { var d = new LDV3(); for (int j = 0; j < Sub; j++) { double s = T.from + (i + (j + .5) / Sub) * T.step, w = 1; for (int q = 0; q < 3; q++) if (Math.Abs(s - T.joint[q]) < T.half[q]) w *= fix[q]; d += at_(s) * xx * (w * T.step / Sub); } T.c[i + 1] = T.c[i] + d; }
        Shape(f, T);
        for (int i = 0; i <= Steps; i++) { int p = Math.Max(0, i - 1), q = Math.Min(Steps, i + 1); double l = (T.c[q] - T.c[p]).Length; T.k[i] = l > 1e-9 ? (T.t[q] - T.t[p]) * (1 / l) : new LDV3(); }
    }

    // ---------------------------------------------------------------- サインごとの形の直し
    // 関節の角度だけでは、お手本の絵の形に届かない。そこで、サインの形になった時だけ、指の真ん中の線・太さ・手のひらを少し動かす(ゲームや映画の人の体で使う「姿勢ごとの形の直し」と同じ考え)。
    // 動かす量は、お手本の絵から ld/rig/arm3d_match.py が計算で出す。手首の太さが1、手の骨と一緒に回る向き(x=指先の方。左手は左右を逆にして使う)。どのキャラも同じ値。
    public const int ShapeAt = 8, ShapeFrom = 10; static double[] hill;      // 指1本を8か所で動かす(付け根〜先)
    /// <summary>今の直し。shape: 指5本×8か所×(x, y, z, 太さの log)。shapePalm: 手のひらの点ごとの (x, y, z)。</summary>
    public readonly double[] shape = new double[5 * ShapeAt * 4]; public double[] shapePalm = new double[0]; int[] palmV, webV; float[] palmK; int palmN; double[] webK; int[][] webN; LDV3[] webT; public double shapeOn;
    static double[] Hill()
    {
        const int d = 3; var t = new double[ShapeAt + d + 1]; for (int i = 0; i < t.Length; i++) t[i] = Clamp((i - d) / (double)(ShapeAt - d)); var o = new double[(Steps + 1) * ShapeAt];
        for (int i = 0; i <= Steps; i++) { double x = Math.Min(1 - 1e-9, Clamp((i - ShapeFrom) / (double)(Steps - ShapeFrom))); var b = new double[ShapeAt + d]; for (int j = 0; j < b.Length; j++) b[j] = x >= t[j] && x < t[j + 1] ? 1 : 0; for (int e = 1; e <= d; e++) for (int j = 0; j < ShapeAt + d - e; j++) { double l = t[j + e] - t[j], r = t[j + e + 1] - t[j + 1]; b[j] = (l > 0 ? (x - t[j]) / l * b[j] : 0) + (r > 0 ? (t[j + e + 1] - x) / r * b[j + 1] : 0); } for (int j = 0; j < ShapeAt; j++) o[i * ShapeAt + j] = b[j]; }
        return o;
    }
    LDV3 FromHand(double x, double y, double z) { double w = palm * .481; return world[Hand] * new LDV3(x * sg * w, y * w, z * w); }
    /// <summary>手の骨に付いた点(手首から、手首の太さが1。右手で書いた値)の、今の場所。</summary>
    public LDV3 OnHand(double x, double y, double z) { return at[Hand] + FromHand(x, y, z); }
    void Shape(int f, Tube T)
    {
        bool any = false; for (int j = 0; j < ShapeAt * 4; j++) any |= shape[f * ShapeAt * 4 + j] != 0; for (int i = 0; i <= Steps; i++) T.g[i] = 1; if (!any) return; if (hill == null) hill = Hill();
        for (int i = 0; i <= Steps; i++) { double x = 0, y = 0, z = 0, g = 0; for (int j = 0; j < ShapeAt; j++) { double h = hill[i * ShapeAt + j]; if (h == 0) continue; int q = 4 * (f * ShapeAt + j); x += h * shape[q]; y += h * shape[q + 1]; z += h * shape[q + 2]; g += h * shape[q + 3]; } T.c[i] += FromHand(x, y, z); T.g[i] = Math.Exp(g); }
        for (int i = 0; i <= Steps; i++) { var d = T.c[Math.Min(Steps, i + 1)] - T.c[Math.Max(0, i - 1)]; if (d.Length < .2 * T.step) continue; var R = LDM3.Swing(T.t[i], d.Unit); T.t[i] = R * T.t[i]; T.y[i] = R * T.y[i]; T.z[i] = R * T.z[i]; }
    }
    /// <summary>手のひらの、動かす点の場所(手首から、手首の太さが1)を決める。</summary>
    public void PalmPoints(float[] at_)
    {
        palmN = at_ == null ? 0 : at_.Length / 3; shapePalm = new double[3 * palmN]; var V = new List<int>(); var K_ = new List<float>(); double w = palm * .481; var k = new double[palmN];
        if (palmN > 0) for (int v = 0; v < rest.Length; v++) { double a = Smooth((along_[v] - 2) / .2), b = 0, sum = 0; for (int j = 0; j < 4; j++) b += bw[4 * v + j]; a *= b; if (a <= 1e-3) continue; var q = (rest[v] - jp[Hand]) * (1 / w); for (int i = 0; i < palmN; i++) { var d = q - new LDV3(at_[3 * i] * sg, at_[3 * i + 1], at_[3 * i + 2]); sum += k[i] = Math.Exp(-d.Dot(d) / (2 * .3 * .3)) + 1e-9; } V.Add(v); for (int i = 0; i < palmN; i++) K_.Add((float)(a * k[i] / sum)); }
        palmV = V.ToArray(); palmK = K_.ToArray();
    }
    // 直しの量が違う指と手のひらの境で、網目が折れたり段が付いたりしないように、境の所だけをならす
    void Web()
    {
        if (shapeOn <= 1e-3 || webV == null) return; for (int it = 0; it < 10; it++) { for (int i = 0; i < webV.Length; i++) { var a = new LDV3(); var k = webN[i]; for (int j = 0; j < k.Length; j++) a += skin[k[j]]; var p = skin[webV[i]]; webT[i] = p + (a * (1.0 / k.Length) - p) * (.6 * webK[i] * shapeOn); } for (int i = 0; i < webV.Length; i++) skin[webV[i]] = webT[i]; }
    }
    void PosePalm()
    {
        if (palmN == 0) return; var d = new LDV3[palmN]; bool any = false; for (int i = 0; i < palmN; i++) { any |= shapePalm[3 * i] != 0 || shapePalm[3 * i + 1] != 0 || shapePalm[3 * i + 2] != 0; d[i] = FromHand(shapePalm[3 * i], shapePalm[3 * i + 1], shapePalm[3 * i + 2]); } if (!any) return;
        for (int v = 0; v < palmV.Length; v++) { var o = new LDV3(); for (int i = 0; i < palmN; i++) { double k = palmK[v * palmN + i]; if (k > 1e-4) o += d[i] * k; } skin[palmV[v]] += o; }
    }

    /// <summary>指を、曲がった真ん中の線に沿って並べる。Pose の中で、肌を動かした後に呼ぶ。</summary>
    void PoseFingers()
    {
        if (swV == null) return; PosePalm(); for (int f = 0; f < 5; f++) Sweep(f); for (int i = 0; i < swU.Length; i++) skinN[swU[i]] = skinN[swU[i]] * swL[i];
        for (int i = 0; i < swV.Length; i++)
        {
            var T = tubes[swF[i]]; int a = swI[i], b = a + 1, v = swV[i]; double x = swA[i], S = swS[i]; var c = T.c[a] + (T.c[b] - T.c[a]) * x; var ty = T.y[a] + (T.y[b] - T.y[a]) * x; var tz = T.z[a] + (T.z[b] - T.z[a]) * x; var k = T.k[a] + (T.k[b] - T.k[a]) * x; double fat = T.g[a] + (T.g[b] - T.g[a]) * x; var o = ty * (swY[i] * fat) + tz * (swZ[i] * fat);
            double e = o.Dot(k); if (e > .9) o -= k * ((e - .9) / k.Dot(k)); else if (e < 0 && knuckle > 0) o = o * (1 + knuckle * Math.Min(1, -e));      // 内側は、折れ目で止める(裏返らない)。外側は、節を少し出す
            var t = T.t[a] + (T.t[b] - T.t[a]) * x; skin[v] += (c + o + t * swX[i]) * S; var n = t * swN[i].x + ty * swN[i].y + tz * swN[i].z; skinN[v] += n * S;
        }
        for (int i = 0; i < swU.Length; i++) skinN[swU[i]] = skinN[swU[i]].Unit; Web();
    }

    /// <summary>手の網目を細かくする(1回で、三角形が4つに分かれる。手から先だけ)。輪郭の角ばりを減らす。</summary>
    public static LDArm3DMesh Refine(LDArm3DMesh m, int times)
    {
        for (int k = 0; k < times; k++) m = Split(m); return m;
    }
    static LDArm3DMesh Split(LDArm3DMesh m)
    {
        int n = m.x.Length / 3; double wrist = Math.Abs(m.joint[3 * Hand]), fore = Math.Abs(m.joint[3 * Hand] - m.joint[3 * Lower]); Func<int, bool> far = v => Math.Abs(m.x[3 * v]) > wrist - .12 * fore;
        var mid = new Dictionary<long, int>(); var ends = new List<int[]>(); var opp = new List<List<int>>(); Func<int, int, long> key = (a, b) => (long)Math.Min(a, b) * n + Math.Max(a, b); var near = new Dictionary<int, HashSet<int>>(); var open = new Dictionary<long, int>();
        for (int i = 0; i < m.tri.Length; i += 3) for (int a = 0; a < 3; a++) { int p = m.tri[i + a], q = m.tri[i + (a + 1) % 3]; long e = key(p, q); int c; open.TryGetValue(e, out c); open[e] = c + 1; }
        for (int i = 0; i < m.tri.Length; i += 3)
        {
            bool go = far(m.tri[i]) && far(m.tri[i + 1]) && far(m.tri[i + 2]); if (!go) continue;
            for (int a = 0; a < 3; a++) { int p = m.tri[i + a], q = m.tri[i + (a + 1) % 3], r = m.tri[i + (a + 2) % 3]; long e = key(p, q); int id; if (!mid.TryGetValue(e, out id)) { id = ends.Count; mid[e] = id; ends.Add(new[] { p, q }); opp.Add(new List<int>()); } opp[id].Add(r); HashSet<int> s; if (!near.TryGetValue(p, out s)) near[p] = s = new HashSet<int>(); s.Add(q); if (!near.TryGetValue(q, out s)) near[q] = s = new HashSet<int>(); s.Add(p); }
        }
        // なめらかな面の上へ点を置く(Loop の細分。Charles Loop 1987)
        int N = n + ends.Count; var o = new LDArm3DMesh { schema = m.schema, source = m.source, bones = m.bones, joint = m.joint, x = new float[3 * N], normal = new float[3 * N], hollow = new float[N], weight = new float[4 * N], bone = new int[4 * N] };
        Array.Copy(m.x, o.x, 3 * n); Array.Copy(m.normal, o.normal, 3 * n); Array.Copy(m.hollow, o.hollow, n); Array.Copy(m.weight, o.weight, 4 * n); Array.Copy(m.bone, o.bone, 4 * n);
        var edge = new HashSet<int>(); foreach (var e in mid) if (opp[e.Value].Count < 2) { edge.Add(ends[e.Value][0]); edge.Add(ends[e.Value][1]); }
        foreach (var e in near) { if (edge.Contains(e.Key)) continue; int c = e.Value.Count; double b = c == 3 ? 3.0 / 16 : 3.0 / (8 * c); for (int a = 0; a < 3; a++) { double s = 0; foreach (int q in e.Value) s += m.x[3 * q + a]; o.x[3 * e.Key + a] = (float)(m.x[3 * e.Key + a] * (1 - c * b) + s * b); } }
        var w = new Dictionary<int, double>(); for (int i = 0; i < ends.Count; i++)
        {
            int p = ends[i][0], q = ends[i][1], v = n + i; bool inner = opp[i].Count == 2; for (int a = 0; a < 3; a++) { o.x[3 * v + a] = (float)(inner ? .375 * (m.x[3 * p + a] + m.x[3 * q + a]) + .125 * (m.x[3 * opp[i][0] + a] + m.x[3 * opp[i][1] + a]) : .5 * (m.x[3 * p + a] + m.x[3 * q + a])); o.normal[3 * v + a] = .5f * (m.normal[3 * p + a] + m.normal[3 * q + a]); } o.hollow[v] = .5f * (m.hollow[p] + m.hollow[q]);
            w.Clear(); foreach (int u in ends[i]) for (int j = 0; j < 4; j++) { double c; int b = m.bone[4 * u + j]; w.TryGetValue(b, out c); w[b] = c + .5 * m.weight[4 * u + j]; } double sum = 0; for (int j = 0; j < 4; j++) { int best = 0; double top = 0; foreach (var e in w) if (e.Value > top) { top = e.Value; best = e.Key; } o.bone[4 * v + j] = best; o.weight[4 * v + j] = (float)top; sum += top; if (top > 0) w[best] = 0; } for (int j = 0; j < 4; j++) o.weight[4 * v + j] = (float)(o.weight[4 * v + j] / sum);
        }
        var tri = new List<int>(); for (int i = 0; i < m.tri.Length; i += 3)
        {
            int a = m.tri[i], b = m.tri[i + 1], c = m.tri[i + 2], ab, bc, ca; if (!mid.TryGetValue(key(a, b), out ab)) ab = -1; else ab += n; if (!mid.TryGetValue(key(b, c), out bc)) bc = -1; else bc += n; if (!mid.TryGetValue(key(c, a), out ca)) ca = -1; else ca += n;
            if (ab >= 0 && bc >= 0 && ca >= 0) tri.AddRange(new[] { a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca });
            else { var ring = new List<int> { a }; if (ab >= 0) ring.Add(ab); ring.Add(b); if (bc >= 0) ring.Add(bc); ring.Add(c); if (ca >= 0) ring.Add(ca); int s = 0; if (ring.Count == 4) { s = ab >= 0 ? 1 : bc >= 0 ? 2 : 3; } else if (ring.Count == 5) s = ab < 0 ? 3 : bc < 0 ? 1 : 1; for (int j = 1; j < ring.Count - 1; j++) tri.AddRange(new[] { ring[s], ring[(s + j) % ring.Count], ring[(s + j + 1) % ring.Count] }); }
        }
        o.tri = tri.ToArray(); return o;
    }

    // ---------------------------------------------------------------- 線
    void Lines(LDArm3DMesh m)
    {
        creases.Clear(); var T = new List<int>(); for (int i = 0; i < m.tri.Length; i += 3) if (hand[m.tri[i]] > .5 && hand[m.tri[i + 1]] > .5 && hand[m.tri[i + 2]] > .5) { T.Add(m.tri[i]); T.Add(m.tri[i + 1]); T.Add(m.tri[i + 2]); } var tr = T.ToArray();
        for (int f = 0; f < 5; f++)
        {
            int b = Finger + 3 * f;
            // 指の内側の節の線。まっすぐな時は短く薄く、曲げると濃い線になる
            for (int q = 1; q < 3; q++)
            {
                var a = (Ahead(f, q - 1) + Ahead(f, q)).Unit; var u = back[3 * f + q] * -1; u = (u - a * u.Dot(a)).Unit; var s = a.Cross(u); double R = fingerR[3 * f + q];
                Ring(tr, jp[b + q], a, u, s, R, f == 0 && q == 1 ? 58 : 86, .10, 9, new Crease { joint = b + q, from = 18, to = 55, straight = 0, bent = .95, ink0 = .7, ink1 = 1, wide = .8 });
                Ring(tr, jp[b + q], a, u, s, R, 34, .10, 7, new Crease { joint = b + q, from = 18, to = 45, straight = .75, bent = 0, ink0 = .1, ink1 = .1, wide = .8 });
                if (q == 1 && f > 0) Ring(tr, jp[b + q] - a * (.34 * R), a, u, s, R, 22, .06, 7, new Crease { joint = b + q, from = 18, to = 45, straight = .6, bent = 0, ink0 = .05, ink1 = .05, wide = .7 });
                // 指の背のしわ。曲げると伸びて消える
                var o = u * -1; for (int i = 0; i < (q == 1 && f > 0 ? 2 : 1); i++) Ring(tr, jp[b + q] + a * ((i == 0 ? .22 : -.22) * R), a, o, s, R, i == 0 ? 30 : 24, i == 0 ? -.10 : .10, 7, new Crease { joint = b + q, from = 10, to = 40, straight = .8, bent = 0, ink0 = .18, ink1 = .18, wide = .7 });
            }
            // 爪: 付け根の丸い線と両わき、指先のふち
            {
                var a = Ahead(f, 2); var o = back[3 * f + 2]; var s = a.Cross(o); double len = (tips[f] - jp[b + 2]).Length / .93, lo = f == 0 ? .54 : .50, hi = f == 0 ? .95 : .97; var P = new List<LDV3>(); var D = new List<LDV3>(); var thin = new List<double>();
                Action<double, double, double> add = (t, deg, k) => { P.Add(jp[b + 2] + a * (t * len)); D.Add(o * Math.Cos(deg * DEG) + s * Math.Sin(deg * DEG)); thin.Add(k); };
                double w = 42; for (int i = 0; i <= 4; i++) add(hi - (hi - lo - .1) * i / 4.0, -w * (.86 + .14 * i / 4), .55 + .45 * i / 4); for (int i = 1; i < 6; i++) { double x = Math.PI * i / 6; add(lo + .1 - .1 * Math.Sin(x), -w * Math.Cos(x), 1); } for (int i = 4; i >= 0; i--) add(hi - (hi - lo - .1) * i / 4.0, w * (.86 + .14 * i / 4), .55 + .45 * i / 4);
const int G = 15, H = 7; var P2_ = new List<LDV3>(); var D2 = new List<LDV3>(); var th2 = new List<double>(); for (int i = 0; i < G; i++) for (int j = 0; j < H; j++) { double u = 2.0 * i / (G - 1) - 1, x = Math.Pow(Math.Max(0, 1 - Math.Pow(Math.Abs(u), 2.6)), 1 / 2.6) * w * (2.0 * j / (H - 1) - 1); P2_.Add(jp[b + 2] + a * (((lo + hi) / 2 + u * (hi - lo) / 2) * len)); D2.Add(o * Math.Cos(x * DEG) + s * Math.Sin(x * DEG)); th2.Add(1); }
                Cast(tr, P2_, D2, th2, 2.2 * fingerR[3 * f + 2], new Crease { straight = 1, ink0 = 2, kind = 4, finger = f, across = H });
                Cast(tr, P, D, thin, 2.2 * fingerR[3 * f + 2], new Crease { straight = .9, ink0 = .6, wide = .62, kind = 3, finger = f });
            }
        }
        // 手のひらの線。場所は、手首(0)から中指の付け根(1)までと、真ん中の線から人さし指の側への割合で決める
        Palm(tr, new[] { .70, .235, .62, .165, .52, .11, .42, .08, .34, .07 }, new Crease { joint = Finger, from = 0, to = 30, straight = .85, bent = 1, ink0 = .7, ink1 = .9, wide = .85, kind = 1 });     // 親指の付け根を囲む線
        Palm(tr, new[] { .72, .28, .69, .17, .63, .05, .555, -.08, .49, -.19 }, new Crease { straight = .8, ink0 = .12, ink1 = .12, wide = .85, kind = 2 });
        Palm(tr, new[] { .70, -.37, .745, -.26, .80, -.13, .86, -.02, .925, .07 }, new Crease { straight = .8, ink0 = .12, ink1 = .12, wide = .85, kind = 2 });
    }
    static double Taper(double t) { return Math.Pow(Math.Max(0, Math.Sin(Math.PI * t)), .7); }
    // 指を回る線: u の向きを真ん中に、両わきへ span 度まで。arc: 端が指先の側へ反る量
    void Ring(int[] tr, LDV3 c, LDV3 a, LDV3 u, LDV3 s, double R, double span, double arc, int n, Crease q)
    {
        var P = new List<LDV3>(); var D = new List<LDV3>(); var thin = new List<double>(); for (int i = 0; i < n; i++) { double t = 2.0 * i / (n - 1) - 1, g = t * span * DEG; P.Add(c + a * (arc * R * t * t)); D.Add(u * Math.Cos(g) + s * Math.Sin(g)); thin.Add(Taper((t + 1) / 2)); } Cast(tr, P, D, thin, 1.6 * R, q);
    }
    void Palm(int[] tr, double[] p, Crease q)
    {
        var f = jp[Finger + 6] - jp[Hand]; double L = f.Length; f = f.Unit; var up = new LDV3(0, 1, 0); up = (up - f * up.Dot(f)).Unit; var s = f.Cross(up); if (s.Dot(jp[Finger + 3] - jp[Finger + 12]) < 0) s = s * -1; int n = p.Length / 2, N = 3 * (n - 1) + 1; var P = new List<LDV3>(); var D = new List<LDV3>(); var thin = new List<double>();
        for (int i = 0; i < N; i++)
        {
            double t = i / 3.0; int j = Math.Min(n - 2, (int)t); double x = t - j; Func<int, double> g = c => { double a = p[2 * Math.Max(0, j - 1) + c], b = p[2 * j + c], d = p[2 * j + 2 + c], e = p[2 * Math.Min(n - 1, j + 2) + c]; return .5 * (2 * b + (d - a) * x + (2 * a - 5 * b + 4 * d - e) * x * x + (3 * b - a - 3 * d + e) * x * x * x); };
            P.Add(jp[Hand] + f * (g(0) * L) + s * (g(1) * L) - up * (.6 * L)); D.Add(up); thin.Add(Taper((i + .3) / (N - .4)));
        }
        Cast(tr, P, D, thin, L, q);
    }
    // 点 P から D の向きへ進んで、肌に当たる所を探す。far より遠い所しか無い点は捨てる
    void Cast(int[] tr, List<LDV3> P, List<LDV3> D, List<double> thin, double far, Crease q)
    {
        var id = new List<int>(); var k = new List<double>(); var th = new List<double>();
        for (int i = 0; i < P.Count; i++)
        {
            double best = far; int hit = -1; double hu = 0, hv = 0; var o = P[i]; var d = D[i].Unit;
            for (int t = 0; t < tr.Length; t += 3)
            {
                var A = rest[tr[t]]; var e1 = rest[tr[t + 1]] - A; var e2 = rest[tr[t + 2]] - A; var h = d.Cross(e2); double det = e1.Dot(h); if (Math.Abs(det) < 1e-12) continue; var s = o - A; double u = s.Dot(h) / det; if (u < -1e-6 || u > 1 + 1e-6) continue; var x = s.Cross(e1); double v = d.Dot(x) / det; if (v < -1e-6 || u + v > 1 + 1e-6) continue; double l = e2.Dot(x) / det; if (l > 0 && l < best) { best = l; hit = t; hu = u; hv = v; }
            }
            if (hit < 0) continue; for (int j = 0; j < 3; j++) id.Add(tr[hit + j]); k.Add(1 - hu - hv); k.Add(hu); k.Add(hv); th.Add(thin[i]);
        }
        if (th.Count < 3) return; q.id = id.ToArray(); q.k = k.ToArray(); q.thin = th.ToArray(); creases.Add(q);
    }
    /// <summary>指の関節(0〜14)が曲がり始めてから曲がり終わるまでの長さ。指の太さが1(確かめ用)。</summary>
    public double FoldLength(int k) { int f = k / 3, q = k % 3; return q == 0 || tubes[f] == null ? 0 : tubes[f].half[q] * 2 * .8 / (2 * fingerR[k]); }
    /// <summary>指 f の真ん中の線の i 番目(0〜48)の場所と、そこの太さ(半径)。形を測る道具用。</summary>
    public LDV3 Line(int f, int i, out double radius) { double d; radius = 0; if (tubes[f] == null) return at[Finger + 3 * f]; Radius(f, tubes[f].from + i * tubes[f].step, 0, out radius, out d); return tubes[f].c[i]; }
    /// <summary>点の、立ち姿での場所(手首から)。形を測る道具用。</summary>
    public LDV3 Rest0(int i) { return rest[i] - jp[Hand]; }
    /// <summary>点ごとに、一番近い指(-1 は手のひら・腕)と、その指の付け根からどこまで先か(1 で2つ目の関節)、その指に付いて動く割合(0〜1)。形を測る道具用。</summary>
    public int[] Parts(out double[] far, out double[] share) { int n = rest.Length; var o = new int[n]; share = new double[n]; far = new double[n]; for (int i = 0; i < n; i++) o[i] = -1; if (swV != null) for (int i = 0; i < swV.Length; i++) if (swS[i] > share[swV[i]]) { int v = swV[i]; var T = tubes[swF[i]]; share[v] = swS[i]; o[v] = swF[i]; far[v] = (T.from + (swI[i] + swA[i]) * T.step) / T.joint[1]; } return o; }
    /// <summary>今の指の太さの、真ん中の線から測ったむら(曲がった所の外側で、立ち姿の太さから最大どれだけ違うか。確かめ用)。</summary>
    public double Uneven()
    {
        double worst = 0; if (swV == null) return 0; for (int i = 0; i < swV.Length; i++) { if (swS[i] < .999) continue; var T = tubes[swF[i]]; int a = swI[i]; var c = T.c[a] + (T.c[a + 1] - T.c[a]) * swA[i]; var o = skin[swV[i]] - c; if (o.Dot(T.k[a]) > 0) continue; double r = Math.Sqrt(swY[i] * swY[i] + swZ[i] * swZ[i]) * T.g[a]; if (r > .3 * fingerR[3 * swF[i] + 2]) worst = Math.Max(worst, Math.Abs(o.Length / Math.Sqrt(r * r + swX[i] * swX[i]) - 1)); } return worst;
    }
    /// <summary>爪が、どれだけ見ている側を向いているか(-1〜1)。</summary>
    public double NailFacing(Crease q) { return (world[Finger + 3 * q.finger + 2] * back[3 * q.finger + 2]).z; }
    /// <summary>線 q の、今の濃さと色(0=影の色、1=線の色)。</summary>
    public double Ink(Crease q, out double tone)
    {
        double g = q.joint < 0 ? 0 : Smooth(((world[Parent(q.joint)].T * world[q.joint]).Log.Length / DEG - q.from) / (q.to - q.from)); tone = q.ink0 + (q.ink1 - q.ink0) * g; return q.joint < 0 ? q.straight : q.straight + (q.bent - q.straight) * g;
    }
}
