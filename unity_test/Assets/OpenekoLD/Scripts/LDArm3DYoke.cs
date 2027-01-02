// 立体の腕の「肩の布」の計算だけ(Unity の部品は LDArm3D)。胸から上腕までを、元の絵のまま1枚の網目で張り渡す。
//   胸の側の点は体に、腕の側の点は袖の輪に留める。間の点は「できるだけ形を変えない」曲げ方(As-Rigid-As-Possible)で決める。
//   腕の付け根に切れ目が無く、立ち姿では元の絵と同じになる。網目とどこに留めるかは ld/rig/arm3d.py が絵から作る(yoke)。キャラごとの処理は無い。
//   元にした考え方(コードは写さず書いた): 絵1枚の人物を1枚の網目にして関節で引っぱる facebookresearch/AnimatedDrawings(MIT)、2つの網目の点を留め合わせる nijigenerate/nijilive(BSD-2)の welding、
//   解き方は Sorkine・Alexa「As-Rigid-As-Possible Surface Modeling」(2007)。AnimatedDrawings の解き方のままだと、腕を上げた時に肩がつぶれたため。
using System;
using System.Collections.Generic;

public sealed class LDArm3DYoke
{
    public readonly int rows, cols, count; public readonly int[] tri; public readonly float[] uv;
    /// <summary>今の点。z は手前への奥行き(遠近に使う)。</summary>
    public readonly LDV3[] at; /// <summary>描く時の奥行き。</summary>
    public readonly double[] depth;
    readonly LDArm3DSleeve src; readonly LDV3[] rest, goal, turn; readonly int[] ring = new int[2], pinOf, freeOf; readonly double[] frac; readonly LDV3[] off; readonly int[][] link; readonly double[] inv, bx, by, s_; readonly int free; readonly int hole; readonly double h, sg; LDV3[] before; LDV3 bS, bRoot, bShift; double bCos, bSin, bReach;

    public static bool Has(LDArm3DSleeve s) { return s.yoke != null && s.yokeRows > 3 && s.yokeCols > 2 && s.yoke.Length == 2 * s.yokeRows * s.yokeCols && s.yokeRings != null && s.yokeRings.Length == 2 && s.yokeBox != null && s.yokeBox.Length == 4; }

    public LDArm3DYoke(LDArm3DSleeve s, LDV3 S, LDV3 d, double side)
    {
        src = s; sg = side; rows = s.yokeRows; cols = s.yokeCols; count = rows * cols; h = s.sleeveHalf; rest = new LDV3[count]; at = new LDV3[count]; goal = new LDV3[count]; turn = new LDV3[count]; depth = new double[count]; uv = new float[2 * count]; s_ = new double[rows];
        for (int i = 0; i < count; i++) { rest[i] = at[i] = new LDV3(s.yoke[2 * i], s.yoke[2 * i + 1], 0); uv[2 * i] = (s.yoke[2 * i] - s.yokeBox[0]) / s.yokeBox[2]; uv[2 * i + 1] = 1f - (-s.yoke[2 * i + 1] - s.yokeBox[1]) / s.yokeBox[3]; }
        for (int r = 0; r < rows; r++) s_[r] = Math.Min(1, r / (rows - 2.0));
        if (s.sameCloth && s.holeTop.Length == 2) for (int r = 0; r < rows - 2; r++) if ((rest[r * cols].x - s.holeTop[0]) * sg < 0) hole = r;
        var t = new List<int>(); var ln = new HashSet<int>[count]; for (int i = 0; i < count; i++) ln[i] = new HashSet<int>(); Action<int, int> join = (a, b) => { ln[a].Add(b); ln[b].Add(a); };
        for (int r = 0; r + 1 < rows; r++) for (int c = 0; c + 1 < cols; c++) { int a = r * cols + c, b = a + cols; t.Add(a); t.Add(a + 1); t.Add(b); t.Add(b); t.Add(a + 1); t.Add(b + 1); join(a, a + 1); join(a, b); join(a + 1, b); join(b, b + 1); join(a + 1, b + 1); }
        tri = t.ToArray(); link = new int[count][]; for (int i = 0; i < count; i++) { link[i] = new int[ln[i].Count]; ln[i].CopyTo(link[i]); }
        // 腕の側の2行: 袖の輪のどの点に付くか
        frac = new double[2 * cols]; off = new LDV3[2 * cols]; var nx = new LDV3(-d.y, d.x, 0); int n = s.ringSize;
        for (int q = 0; q < 2; q++)
        {
            int j = ring[q] = Math.Max(0, Math.Min(s.ringAt.Length - 1, s.yokeRings[q])); double hi = s.ring[2 * (j * n)], lo = s.ring[2 * (j * n + n / 2)], mid = (hi + lo) / 2, hw = Math.Max(1, (hi - lo) / 2);
            for (int c = 0; c < cols; c++) { var p = rest[(rows - 2 + q) * cols + c] - S; double u = Math.Acos(Math.Max(-1, Math.Min(1, (p.Dot(nx) - mid) / hw))), f = u / (2 * Math.PI) * n; f = Math.Min(f, n / 2 - 1e-6); frac[q * cols + c] = f; int i = (int)f; double e = f - i, x = s.ring[2 * (j * n + i)] * (1 - e) + s.ring[2 * (j * n + i + 1)] * e; off[q * cols + c] = p - d * s.ringAt[j] - nx * x; }
        }
        // 留める点: 胸の側の1行、腕の側の2行。同じ布なら、体の絵の肩の角がはみ出さないよう、袖ぐりより内側の上のふちも
        pinOf = new int[count]; var list = new List<int>();
        for (int i = 0; i < count; i++) { int r = i / cols, c = i % cols; bool pin = r == 0 || r >= rows - 2 || s.sameCloth && c < 2 && s.holeTop.Length == 2 && (rest[i].x - s.holeTop[0]) * sg < .05 * h; pinOf[i] = pin ? -1 : list.Count; if (!pin) list.Add(i); }
        freeOf = list.ToArray(); free = freeOf.Length; bx = new double[free]; by = new double[free];
        var m = new double[free * free]; for (int k = 0; k < free; k++) { int i = freeOf[k]; m[k * free + k] = link[i].Length; foreach (int j in link[i]) if (pinOf[j] >= 0) m[k * free + pinOf[j]] = -1; }
        inv = Invert(m, free);
    }

    /// <summary>肩の先(袖ぐりの上の端)にあたる行。</summary>
    public int Hole { get { return hole; } }

    static double[] Invert(double[] a, int n)
    {
        var o = new double[n * n]; for (int i = 0; i < n; i++) o[i * n + i] = 1;
        for (int c = 0; c < n; c++)
        {
            double p = 1 / a[c * n + c]; for (int j = 0; j < n; j++) { a[c * n + j] *= p; o[c * n + j] *= p; }      // 対角が強い行列なので、並べ替えは要らない
            for (int r = 0; r < n; r++) { double f = a[r * n + c]; if (r == c || f == 0) continue; for (int j = 0; j < n; j++) { a[r * n + j] -= f * a[c * n + j]; o[r * n + j] -= f * o[c * n + j]; } }
        }
        return o;
    }
    /// <summary>上腕が立ち姿からどれだけ動いたか(度)。</summary>
    public double bend;
    static double Smooth(double v) { v = v < 0 ? 0 : v > 1 ? 1 : v; return v * v * (3 - 2 * v); }

    /// <summary>今の袖の輪 cloth に合わせて曲げる。S: 肩。R: 上腕の回転、dir: 上腕の向き。lift・shift・root: 鎖骨の回転(ラジアン)・それで肩がずれた量・鎖骨の付け根。stiff: 形を守る強さ(0〜1)。ahead: 腕が手前へ出ている度合い(0〜1)。</summary>
    public void Pose(LDV3[] cloth, double[] back, LDV3 S, LDV3 d, LDM3 R, LDV3 dir, double lift, LDV3 shift, LDV3 root, double stiff, double ahead)
    {
        int n = src.ringSize; double cs = Math.Cos(lift) - 1, sn = Math.Sin(lift), reach = Math.Max(1, (S - root).Length);
        // 胸の側: 体の絵の網目(LDRigPlayer の「肩のまわりが腕に付いてくる」)と同じ式で、鎖骨に付いて動く
        bS = S; bRoot = root; bShift = shift; bCos = cs; bSin = sn; bReach = reach; for (int i = 0; i < count; i++) goal[i] = Body(rest[i]);
        for (int q = 0; q < 2; q++) for (int c = 0; c < cols; c++) { double f = frac[q * cols + c]; int i = (int)f, j = ring[q] * n + i; f -= i; at[(rows - 2 + q) * cols + c] = cloth[j] * (1 - f) + cloth[j + 1] * f + R * off[q * cols + c]; }
        // はじめの形: 胸の側の動きと腕の側の動きを、なめらかに混ぜる
        int e = (rows - 2) * cols; for (int c = 0; c < cols; c++)
        {
            var A = goal[c] - rest[c]; var Z = at[e + c] - rest[e + c]; double L = 0; for (int r = 1; r < rows - 1; r++) L += (rest[r * cols + c] - rest[(r - 1) * cols + c]).Length; var T = (dir - d) * (.9 * L);
            for (int r = 0; r < rows - 1; r++) { double s = s_[r], s2 = s * s, s3 = s2 * s, k = 3 * s2 - 2 * s3; int i = r * cols + c; bool body = pinOf[i] < 0 && r < rows - 2; var p = body ? goal[i] : rest[i] + A * (1 - k) + Z * k + T * (s3 - s2); if (r == rows - 2) p = at[i]; p.z = Z.z * k; at[i] = p; }
        }
        // 真上近くまで上げた腕は、形を守ると付け根がくぼむので、なめらかに引き伸ばす方へ寄せる。前へ出した腕は、画面の中では縮んで見えるので、袖の筒に沿わせる
        bend = Math.Acos(Math.Max(-1, Math.Min(1, dir.Dot(d)))) * 180 / Math.PI; double firm = stiff * (1 - Smooth((bend - 70) / 50)) * (1 - ahead); if (firm > 0) Firm(firm);
        if (ahead > 0) for (int i = cols; i < e; i++)
        {
            int r = i / cols, c = i % cols; double q = Math.Max(0, (r - hole) / (double)(rows - 2 - hole)) * ring[0], f = frac[c]; int a = (int)q, k = (int)f; q -= a; f -= k; a *= n; int b = Math.Min(ring[0] * n, a + n); var p = (cloth[a + k] * (1 - f) + cloth[a + k + 1] * f) * (1 - q) + (cloth[b + k] * (1 - f) + cloth[b + k + 1] * f) * q; double low = c / (cols - 1.0), w = ahead * (1 - .7 * low * low * low) * Smooth((r - hole + 1) / 4.0 + (src.sameCloth ? 0 : 1)); at[i] = at[i] + (p - at[i]) * w;
        }
        double front = 1.2 * h; for (int i = 0; i < count; i++) { int r = i / cols; double k = s_[r]; depth[i] = (src.sameCloth ? front : -1.15 * h * (1 - ahead) + .55 * h * ahead) * (1 - k) + (at[i].z + 5) * k - back[ring[0]] * k; if (r == rows - 1) depth[i] = at[i].z + 5 - back[ring[1]]; }
    }

    /// <summary>体の絵の点(立ち姿の場所)が、鎖骨に付いて、今どこにあるか。</summary>
    public LDV3 Body(LDV3 p) { double w = bSin == 0 ? 0 : Smooth(1.25 - (p - bS).Length / bReach), x = p.x - bRoot.x, y = p.y - bRoot.y; return new LDV3(p.x + w * (bCos * x - bSin * y) - bShift.x, p.y + w * (bSin * x + bCos * y) - bShift.y, 0); }

    // できるだけ形を変えない曲げ方: 点ごとの回転を決める → 全部の点を一度に解く、を繰り返す
    void Firm(double amount)
    {
        if (before == null) before = new LDV3[count]; Array.Copy(at, before, count);
        for (int it = 0; it < 10; it++)
        {
            for (int i = 0; i < count; i++) { double c = 0, s = 0; foreach (int j in link[i]) { double ex = rest[j].x - rest[i].x, ey = rest[j].y - rest[i].y, fx = at[j].x - at[i].x, fy = at[j].y - at[i].y; c += ex * fx + ey * fy; s += ex * fy - ey * fx; } double l = Math.Sqrt(c * c + s * s); turn[i] = l < 1e-9 ? new LDV3(1, 0, 0) : new LDV3(c / l, s / l, 0); }
            for (int k = 0; k < free; k++)
            {
                int i = freeOf[k]; double x = 0, y = 0; foreach (int j in link[i]) { double ex = rest[i].x - rest[j].x, ey = rest[i].y - rest[j].y, c = (turn[i].x + turn[j].x) * .5, s = (turn[i].y + turn[j].y) * .5; x += c * ex - s * ey; y += s * ex + c * ey; if (pinOf[j] < 0) { x += at[j].x; y += at[j].y; } } bx[k] = x; by[k] = y;
            }
            for (int k = 0; k < free; k++) { double x = 0, y = 0; int o = k * free; for (int j = 0; j < free; j++) { double w = inv[o + j]; x += w * bx[j]; y += w * by[j]; } int i = freeOf[k]; at[i].x = x; at[i].y = y; }
        }
        if (amount < 1) for (int k = 0; k < free; k++) { int i = freeOf[k]; at[i].x = before[i].x + (at[i].x - before[i].x) * amount; at[i].y = before[i].y + (at[i].y - before[i].y) * amount; }
    }

    /// <summary>上のふちの、袖ぐりから腕の側の輪までの場所(0〜1)。内側へ inset だけ寄せた点。</summary>
    public LDV3 Top(double s, double inset)
    {
        int a = hole; double f = a + (rows - 2 - a) * s; int i = Math.Min(rows - 3, (int)f); f -= i; var p = at[i * cols] * (1 - f) + at[(i + 1) * cols] * f; var q = at[i * cols + 1] * (1 - f) + at[(i + 1) * cols + 1] * f; return p + (q - p).Unit * inset;
    }
    /// <summary>立ち姿の絵から、点が一番ずれている量(確かめ用)。</summary>
    public double FromRest { get { double m = 0; for (int i = 0; i < count; i++) { double x = at[i].x - rest[i].x, y = at[i].y - rest[i].y; m = Math.Max(m, Math.Sqrt(x * x + y * y)); } return m / h; } }
    /// <summary>隣り合う面が裏返っている割合(確かめ用)。</summary>
    public double Flipped { get { int bad = 0, all = 0; for (int k = 0; k < tri.Length; k += 3) { var a = rest[tri[k]]; double u = (rest[tri[k + 1]] - a).Cross(rest[tri[k + 2]] - a).z; var b = at[tri[k]]; double v = (at[tri[k + 1]] - b).Cross(at[tri[k + 2]] - b).z; if (Math.Abs(u) < 4) continue; all++; if (u * v < 0) bad++; } return bad / (double)Math.Max(1, all); } }
}
