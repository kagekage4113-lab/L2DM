// 立体の手の、指の関節(LDArm3DLimb の続き)。ゴム手袋のように見えないために、次の3つをする。どのキャラも同じ計算で、キャラごとの処理は無い。
//   1. 曲がる所を短くする: 元の網目は指の太さの約2倍の長さをかけて曲がり、管のようにしなる。関節の所だけで折れるように、骨の効き目を決め直す。
//      (曲がる長さの目安は、関節が見える手 = Godot XR Tools の手(CC0、Miodrag Sejic)を測った値。太さの 0.6〜1.2 倍)
//   2. 曲げた関節の角を立てる: 曲げると細くなる外側を、関節から同じ距離へ戻す(指の節とこぶし)。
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
        public int kind, finger;       // kind: 0 節の線、1 手のひらの線(親指の付け根)、2 手のひらの薄い線、3 爪のふち、4 爪の色(塗り)
        public int[] id; public double[] k, thin;  // 点ごとに、三角形の3点と混ぜる割合、細さ(0〜1)
        public int Count { get { return thin.Length; } }
    }
    public readonly List<Crease> creases = new List<Crease>();
    int[] soft; int[][] softLink; double[] softK; int[] foldJoint; double[] foldK, foldR; LDV3[] back; double knuckle;      // 点ごとに3つまで: 関節、効き目、関節からの距離
    readonly double[] fingerR = new double[15];

    LDV3 Ahead(int f, int q) { int b = Finger + 3 * f; return ((q < 2 ? jp[b + q + 1] : tips[f]) - jp[b + q]).Unit; }
    /// <summary>指 f の背の向き(立ち姿)。</summary>
    LDV3 Back(int f, int q) { var a = Ahead(f, q); var d = f == 0 ? new LDV3(.53 * (right ? 1 : -1), -.02, .85) : new LDV3(0, 1, f == 1 ? .12 : f == 2 ? .06 : f == 3 ? -.12 : -.21); return (d - a * d.Dot(a)).Unit; }

    /// <summary>指の関節を作る。width: 関節の曲がる長さ(指の太さが1)、node: 節の太さ、bone: 曲げた関節の出っぱり、taper: 指先を細くする量。</summary>
    void Joints(LDArm3DMesh m, double width, double node, double bone, double taper)
    {
        if (tips == null) Tips(); knuckle = bone; int n = rest.Length; back = new LDV3[15]; for (int f = 0; f < 5; f++) for (int q = 0; q < 3; q++) back[3 * f + q] = Back(f, q);
        var share = new double[5 * n]; for (int v = 0; v < n; v++) for (int j = 0; j < 4; j++) { int b = bi[4 * v + j]; if (b >= Finger) share[5 * v + (b - Finger) / 3] += bw[4 * v + j]; }
        // 関節ごとの指の太さ(半径)
        for (int f = 0; f < 5; f++) for (int q = 0; q < 3; q++)
        {
            int b = Finger + 3 * f + q; var a = Ahead(f, q); double len = ((q < 2 ? jp[b + 1] : tips[f]) - jp[b]).Length, s = 0; int c = 0; for (int v = 0; v < n; v++) { if (share[5 * v + f] < .6) continue; var d = rest[v] - jp[b]; double t = d.Dot(a); if (Math.Abs(t) > .2 * len) continue; s += (d - a * t).Length; c++; } fingerR[3 * f + q] = c > 0 ? s / c : .25 * len;
        }
        bi = (int[])bi.Clone(); bw = (float[])bw.Clone(); foldJoint = new int[3 * n]; foldK = new double[3 * n]; foldR = new double[3 * n]; var w = new double[Bones];
        for (int v = 0; v < n; v++)
        {
            int f = 0; for (int i = 1; i < 5; i++) if (share[5 * v + i] > share[5 * v + f]) f = i; double S = share[5 * v + f]; if (S < .02) continue; int b0 = Finger + 3 * f; double a1 = 0, a2 = 0;
            for (int q = 1; q < 3; q++) { var dir = (Ahead(f, q - 1) + Ahead(f, q)).Unit; double t = (rest[v] - jp[b0 + q]).Dot(dir) / (2 * fingerR[3 * f + q]), g = Smooth(.5 + t / (width * (f == 0 && q == 1 ? 1.5 : 1))); if (q == 1) a1 = g; else a2 = g; }
            Array.Clear(w, 0, Bones); for (int j = 0; j < 4; j++) { int b = bi[4 * v + j]; if (b < b0 || b > b0 + 2) w[b] += bw[4 * v + j]; } w[b0] = S * (1 - a1); w[b0 + 1] = S * a1 * (1 - a2); w[b0 + 2] = S * a1 * a2;
            double sum = 0; for (int j = 0; j < 4; j++) { int x = 0; for (int b = 1; b < Bones; b++) if (w[b] > w[x]) x = b; bi[4 * v + j] = x; bw[4 * v + j] = (float)w[x]; sum += w[x]; w[x] = 0; } for (int j = 0; j < 4; j++) bw[4 * v + j] = (float)(bw[4 * v + j] / sum);
            // 曲げた時に外側へ戻す強さ(関節の真ん中ほど強い。指の背だけ)
            for (int q = 0; q < 3; q++) { double g = q == 0 ? S : q == 1 ? a1 : a2, near = 4 * g * (1 - g); if (q == 0 && f == 0) near = 0; var d = rest[v] - jp[b0 + q]; double up = d.Dot(back[3 * f + q]) / Math.Max(1e-9, d.Length); foldJoint[3 * v + q] = b0 + q; foldK[3 * v + q] = near * Smooth(up * 1.4 + .25) * (q == 0 ? 1 : S); foldR[3 * v + q] = d.Length; }
            // 節を少し太く、節と節の間を少し細く
            if ((node > 0 || taper > 0) && S > .5)
            {
                int q = a1 < .5 ? 0 : a2 < .5 ? 1 : 2; var a = Ahead(f, q); double len = ((q < 2 ? jp[b0 + q + 1] : tips[f]) - jp[b0 + q]).Length, t = (rest[v] - jp[b0 + q]).Dot(a) / len; double near = 0; for (int i = 1; i < 3; i++) { double e = (rest[v] - jp[b0 + i]).Dot(a) / (1.1 * fingerR[3 * f + i]); near += Math.Exp(-e * e); }
                double mid = Math.Sin(Math.PI * Clamp(t)), whole = f == 0 && q == 0 ? 0 : Clamp((q + Clamp(t) - (f == 0 ? 1 : 0)) / (f == 0 ? 2 : 3)), slim = 1 - taper * (f == 0 ? .6 : 1) * whole * (.35 + .65 * whole); var c = jp[b0 + q] + a * (t * len); rest[v] = c + (rest[v] - c) * slim * (1 + node * (near - (q < 2 ? .9 : .5) * mid) * Smooth((S - .5) * 2) * (q == 0 ? Clamp(t * 2) : 1));
            }
        }
        // 曲げた角を丸める点(指の背の関節のまわり)と、その隣の点
        var ids = new List<int>(); var at_ = new int[n]; for (int v = 0; v < n; v++) { at_[v] = -1; if (foldK[3 * v] + foldK[3 * v + 1] + foldK[3 * v + 2] > .05) { at_[v] = ids.Count; ids.Add(v); } } soft = ids.ToArray(); softK = new double[soft.Length]; var near_ = new HashSet<int>[soft.Length]; for (int i = 0; i < soft.Length; i++) near_[i] = new HashSet<int>();
        for (int i = 0; i < m.tri.Length; i += 3) for (int a = 0; a < 3; a++) { int p = m.tri[i + a], q = m.tri[i + (a + 1) % 3]; if (at_[p] >= 0) near_[at_[p]].Add(q); if (at_[q] >= 0) near_[at_[q]].Add(p); }
        softLink = new int[soft.Length][]; for (int i = 0; i < soft.Length; i++) { softLink[i] = new int[near_[i].Count]; near_[i].CopyTo(softLink[i]); }
        Lines(m);
    }

    /// <summary>曲げた関節の外側を、関節から同じ距離へ戻す。Pose の中で、肌を動かした後に呼ぶ。</summary>
    void Knuckles()
    {
        if (foldJoint == null) return; var on = new double[Bones]; for (int b = Finger; b < Bones; b++) { double a = (world[Parent(b)].T * world[b]).Log.Length / DEG; on[b] = Smooth((a - 8) / 50); }
        for (int i = 0; i < foldJoint.Length; i++)
        {
            double k = foldK[i]; if (k <= 0) continue; int b = foldJoint[i]; k *= on[b]; if (k <= 0) continue; int v = i / 3; var d = skin[v] - at[b]; double l = d.Length; if (l < 1e-9) continue; double want = foldR[i] * (1 + knuckle * on[b]); if (want > l) skin[v] += d * ((want / l - 1) * k);
        }
        RoundKnuckles(on);
    }

    // 角ばった節を、隣の点とならして丸める(曲げた分だけ)
    void RoundKnuckles(double[] on)
    {
        for (int i = 0; i < soft.Length; i++) { double k = 0; for (int q = 3 * soft[i]; q < 3 * soft[i] + 3; q++) k = Math.Max(k, foldK[q] * on[foldJoint[q]] * (q % 3 == 0 ? .45 : 1)); softK[i] = Math.Min(1, 1.6 * k) * .4; }
        for (int it = 0; it < 2; it++) { for (int i = 0; i < soft.Length; i++) { var a = new LDV3(); var l = softLink[i]; if (softK[i] <= 0 || l.Length == 0) { tmp[i] = skin[soft[i]]; continue; } for (int j = 0; j < l.Length; j++) a += skin[l[j]]; tmp[i] = skin[soft[i]] + (a * (1.0 / l.Length) - skin[soft[i]]) * softK[i]; } for (int i = 0; i < soft.Length; i++) skin[soft[i]] = tmp[i]; }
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
                Cast(tr, P, D, thin, 2.2 * fingerR[3 * f + 2], new Crease { straight = 1, ink0 = 2, kind = 4, finger = f });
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
    public double FoldLength(int k)
    {
        int f = k / 3, q = k % 3, b = Finger + k; if (q == 0 || tips == null) return 0; var a = (Ahead(f, q - 1) + Ahead(f, q)).Unit; double lo = 1e9, hi = -1e9, R = fingerR[k] > 0 ? fingerR[k] : .17 * palm, len = .9 * (jp[b] - jp[b - 1]).Length;
        for (int v = 0; v < rest.Length; v++) { var d = rest[v] - jp[b]; double t = d.Dot(a), w = 0, s = 0; if (Math.Abs(t) > len) continue; for (int j = 0; j < 4; j++) { int c = bi[4 * v + j]; if (c >= b && c < Finger + 3 * f + 3) w += bw[4 * v + j]; if (c >= Finger + 3 * f && c < Finger + 3 * f + 3) s += bw[4 * v + j]; } if (s < .9) continue; if (w > .1) lo = Math.Min(lo, t); if (w < .9) hi = Math.Max(hi, t); }
        return (hi - lo) / (2 * R);
    }
    /// <summary>爪が、どれだけ見ている側を向いているか(-1〜1)。</summary>
    public double NailFacing(Crease q) { return (world[Finger + 3 * q.finger + 2] * back[3 * q.finger + 2]).z; }
    /// <summary>線 q の、今の濃さと色(0=影の色、1=線の色)。</summary>
    public double Ink(Crease q, out double tone)
    {
        double g = q.joint < 0 ? 0 : Smooth(((world[Parent(q.joint)].T * world[q.joint]).Log.Length / DEG - q.from) / (q.to - q.from)); tone = q.ink0 + (q.ink1 - q.ink0) * g; return q.joint < 0 ? q.straight : q.straight + (q.bent - q.straight) * g;
    }
}
