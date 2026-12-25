// 全身リグ(LDRigPlayer)の、体の絵1枚(胴と両脚)の計算。Unity の型は使わない(Unity の無い所でも同じ計算を確かめられるように)。
//   LDRigBodyShape: どの頂点をどの列(LDRigChain)で曲げるかと、列の答えの合わせ方。曲げ方そのものは LDRigChain のまま。
//   LDRigLegCut: 1枚の絵に描いてある両脚を、脚の間で切り分ける。  LDRigCover: 脚が服の横からはみ出さない角度。
// 座標は元絵の画素(左上が原点、y 下向き)、角度は画面の時計回りが正。
using System;
using System.Collections.Generic;

/// <summary>画面の中の一次の変換(回転・大きさ・ずれ)。点 (x,y) → (a x + b y + x0, c x + d y + y0)。</summary>
public struct LDRigPlane
{
    public double a, b, c, d, x0, y0;
    public static LDRigPlane Identity { get { return new LDRigPlane { a = 1, d = 1 }; } }
    public LDRigPlane(double a, double b, double c, double d, double x0, double y0) { this.a = a; this.b = b; this.c = c; this.d = d; this.x0 = x0; this.y0 = y0; }
    public void Map(double x, double y, out double ox, out double oy) { ox = a * x + b * y + x0; oy = c * x + d * y + y0; }
    /// <summary>先に q、次に p。</summary>
    public static LDRigPlane operator *(LDRigPlane p, LDRigPlane q)
    {
        p.Map(q.x0, q.y0, out double x, out double y);
        return new LDRigPlane(p.a * q.a + p.b * q.c, p.a * q.b + p.b * q.d, p.c * q.a + p.d * q.c, p.c * q.b + p.d * q.d, x, y);
    }
    public LDRigPlane Inverse
    {
        get { double k = 1 / (a * d - b * c), ia = d * k, ib = -b * k, ic = -c * k, id = a * k; return new LDRigPlane(ia, ib, ic, id, -(ia * x0 + ib * y0), -(ic * x0 + id * y0)); }
    }
    /// <summary>点 (hx,hy) が (px,py) へ動き、そのまわりに r(ラジアン、y 下向きの平面で時計回りが正)回る動き。</summary>
    public static LDRigPlane Turn(double hx, double hy, double px, double py, double r) { double c = Math.Cos(r), s = Math.Sin(r); return new LDRigPlane(c, -s, s, c, px - c * hx + s * hy, py - s * hx - c * hy); }
}

/// <summary>体の絵1枚(胴と両脚)の網目の計算。曲げ方は全部 LDRigChain で、ここは「どの頂点をどの列で曲げるか」と、列の答えの合わせ方だけ。Unity の型は使わない。
/// 答えは「腰の骨に付いた元絵の画素」(腰のずれと傾きは入らない)。</summary>
public sealed class LDRigBodyShape
{
    public static readonly string[] TorsoBones = { "Hips", "Spine", "Chest" };
    static readonly string[] Sides = { "Left", "Right" };
    static readonly string[] LegParts = { "UpperLeg", "LowerLeg", "Foot" };

    public readonly LDRigSkeleton skeleton;
    public readonly int Count;
    public readonly LDRigChain torso;                     // 背骨(無ければ null)
    public readonly LDRigChain[] legs = new LDRigChain[2];   // 0 = Left、1 = Right(無ければ null)
    public readonly int[][] legVerts = new int[2][];      // 脚の列で曲げる頂点の番号
    /// <summary>頂点の持ち主: 0 = 胴・脚、1 = 体の絵に入っている腕(胸と一緒に固く動く)。</summary>
    public readonly byte[] owner;
    /// <summary>重なりの順に並べた三角形。</summary>
    public readonly int[] tris;
    /// <summary>頂点の部分(裏返りを数える時に使う)。</summary>
    public readonly int[] pieces;
    readonly int[] torsoIdx, chestPath; readonly int[][] legIdx = new int[2][];
    readonly float[] x0, y0, tx, ty, torsoRot; readonly float[][] lx = new float[2][], ly = new float[2][], legRot = new float[2][], t1 = new float[2][], t2 = new float[2][];
    readonly float[] len1 = new float[2], len2 = new float[2], dir1x = new float[2], dir1y = new float[2], dir2x = new float[2], dir2y = new float[2];

    /// <param name="x">頂点(元絵の画素)</param>
    /// <param name="armsInBody">体の絵に入っている腕の骨の名前(無ければ空)</param>
    /// <param name="withLegs">この絵に脚が描いてあるか(0 = Left、1 = Right)</param>
    /// <param name="legOf">左右の脚の間を切り分けた時の、頂点の脚(0 = Left、1 = Right、-1 = 近い方)</param>
    public LDRigBodyShape(LDRigSkeleton sk, float[] x, float[] y, int[] triangles, ICollection<string> armsInBody, bool[] withLegs, int[] legOf = null)
    {
        skeleton = sk; x0 = x; y0 = y; Count = x.Length; owner = new byte[Count]; pieces = new int[Count]; tx = new float[Count]; ty = new float[Count];
        // ---- 背骨
        var ch = new List<string>(); foreach (var n in new[] { "Hips", "Spine", "Chest", "UpperChest" }) if (sk.Index(n) >= 0) ch.Add(n);
        if (ch.Count > 1)
        {
            torso = LDRigChain.FromBones(sk, ch.ToArray(), false); torso.FitLengths(); torso.Bind(x, y, null);
            torsoIdx = new int[ch.Count - 1]; for (int i = 1; i < ch.Count; i++) torsoIdx[i - 1] = sk.Index(ch[i]); torsoRot = new float[torsoIdx.Length];
        }
        chestPath = torsoIdx ?? new int[0];
        // ---- 頂点の持ち主: 腕が体の絵に入っている時は、腕の骨に一番近い所を腕とする(骨の太さの分だけ近いとみる)
        if (armsInBody != null && armsInBody.Count > 0)
        {
            var arm = new List<int>(); var rest = new List<int>();
            for (int i = 0; i < sk.bones.Length; i++)
            {
                string n = sk.bones[i].name; if (armsInBody.Contains(n)) arm.Add(i);
                else if (Array.IndexOf(TorsoBones, n) >= 0 || n == "UpperChest" || n.EndsWith("Leg", StringComparison.Ordinal) || n.EndsWith("Foot", StringComparison.Ordinal)) rest.Add(i);
            }
            for (int v = 0; v < Count; v++) if (Near(arm, x[v], y[v]) < Near(rest, x[v], y[v])) owner[v] = 1;
        }
        // ---- 脚: 腕でない頂点を、近い方の脚の列で曲げる(列の付け根より体の側は動かないので、腰から上はどちらでも同じ)
        for (int s = 0; s < 2; s++)
        {
            int u = sk.Index(Sides[s] + "UpperLeg"), l = sk.Index(Sides[s] + "LowerLeg"); if (u < 0 || l < 0 || (withLegs != null && !withLegs[s])) continue;
            var names = new List<string>(); var idx = new List<int>();
            foreach (var p in LegParts) { int i = sk.Index(Sides[s] + p); if (i >= 0) { names.Add(Sides[s] + p); idx.Add(i); } }
            legs[s] = LDRigChain.FromBones(Thigh(sk, u, l), names.ToArray(), true); legs[s].FitLengths(); legIdx[s] = idx.ToArray(); legRot[s] = new float[idx.Count];
        }
        for (int s = 0; s < 2; s++)
        {
            if (legs[s] == null) continue;
            var list = new List<int>();
            for (int v = 0; v < Count; v++)
            {
                if (owner[v] != 0) continue;
                if (legOf != null && legOf[v] >= 0 && legs[legOf[v]] != null) { if (legOf[v] == s) list.Add(v); continue; }
                if (legs[1 - s] != null) { float d0 = LegDistance(s, x[v], y[v]), d1 = LegDistance(1 - s, x[v], y[v]); if (d0 > d1 || (d0 == d1 && s == 1)) continue; }
                list.Add(v);
            }
            var a = legVerts[s] = list.ToArray(); int m = a.Length; var ax = new float[m]; var ay = new float[m]; for (int i = 0; i < m; i++) { ax[i] = x[a[i]]; ay[i] = y[a[i]]; }
            legs[s].Bind(ax, ay, null); lx[s] = new float[m]; ly[s] = new float[m];
            // 骨の見かけの長さ(縮み・伸び)を網目へ移すための、腿・すねに沿った位置(0 = 付け根、1 = 先)
            var U = sk.bones[legIdx[s][0]]; var L = sk.bones[legIdx[s][1]]; float ex, ey; if (legIdx[s].Length > 2) { var F = sk.bones[legIdx[s][2]]; ex = F.headX; ey = F.headY; } else { ex = L.tailX; ey = L.tailY; }
            Dir(L.headX - U.headX, L.headY - U.headY, out dir1x[s], out dir1y[s], out len1[s]); Dir(ex - L.headX, ey - L.headY, out dir2x[s], out dir2y[s], out len2[s]);
            t1[s] = new float[m]; t2[s] = new float[m];
            for (int i = 0; i < m; i++)
            {
                t1[s][i] = LDRigHinge.Clamp01(((ax[i] - U.headX) * dir1x[s] + (ay[i] - U.headY) * dir1y[s]) / len1[s]);
                t2[s][i] = LDRigHinge.Clamp01(((ax[i] - L.headX) * dir2x[s] + (ay[i] - L.headY) * dir2y[s]) / len2[s]);
            }
        }
        // ---- 重なりの順: 部分ごとの順は列の決まり(膝は腿が手前)のまま。左右の脚は同じ高さ
        var rank = new List<int> { 0 };
        for (int s = 0; s < 2; s++)
        {
            if (legs[s] == null) continue;
            int b = rank.Count, r = 0; for (int j = 0; j < legs[s].Count; j++) { r += legs[s].settings[j].childOnTop ? 1 : -1; rank.Add(r); }
            for (int i = 0; i < legVerts[s].Length; i++) { int p = legs[s].Pieces[i]; if (p > 0) pieces[legVerts[s][i]] = b + p - 1; }
        }
        if (armsInBody != null) { int b = rank.Count; rank.Add(0); for (int v = 0; v < Count; v++) if (owner[v] == 1) pieces[v] = b; }
        tris = LDRigHinge.SortForDraw(triangles, pieces, rank.ToArray());
    }

    // 腿の太さ: 絵の中で服に隠れて細くしか測れていない時(体の絵の付け根が見えない)は、膝の太さを使う
    static LDRigSkeleton Thigh(LDRigSkeleton sk, int u, int l)
    {
        if (sk.bones[u].width >= sk.bones[l].width) return sk;
        var b = new List<LDRigBone>();
        for (int i = 0; i < sk.bones.Length; i++)
        {
            var o = sk.bones[i]; if (i != u) { b.Add(o); continue; }
            b.Add(new LDRigBone { name = o.name, parent = o.parent, headX = o.headX, headY = o.headY, tailX = o.tailX, tailY = o.tailY, width = sk.bones[l].width, estimated = o.estimated, confidence = o.confidence, rotMin = o.rotMin, rotMax = o.rotMax, flip = o.flip });
        }
        return new LDRigSkeleton(b);
    }

    static void Dir(float x, float y, out float dx, out float dy, out float l) { l = Math.Max((float)Math.Sqrt(x * x + y * y), 1e-3f); dx = x / l; dy = y / l; }
    static float Seg(float x, float y, float ax, float ay, float bx, float by)
    {
        float vx = bx - ax, vy = by - ay, l2 = Math.Max(vx * vx + vy * vy, 1e-9f), t = LDRigHinge.Clamp01(((x - ax) * vx + (y - ay) * vy) / l2), ex = x - ax - t * vx, ey = y - ay - t * vy;
        return (float)Math.Sqrt(ex * ex + ey * ey);
    }
    float Near(List<int> bones, float x, float y)
    {
        float best = float.MaxValue; foreach (int i in bones) { var b = skeleton.bones[i]; best = Math.Min(best, Seg(x, y, b.headX, b.headY, b.tailX, b.tailY) - .5f * b.width); }
        return best;
    }
    float LegDistance(int s, float x, float y)
    {
        float best = float.MaxValue; foreach (int i in legIdx[s]) { var b = skeleton.bones[i]; best = Math.Min(best, Seg(x, y, b.headX, b.headY, b.tailX, b.tailY)); }
        return best;
    }

    /// <summary>rot: 骨(skeleton の番号)ごとの回転(親に比べた回転、ラジアン、画面の時計回りが正)。scale: 骨ごとの見かけの長さの割合。</summary>
    public void Pose(float[] rot, float[] scale, float[] ox, float[] oy)
    {
        if (torso != null) { for (int i = 0; i < torsoIdx.Length; i++) torsoRot[i] = rot[torsoIdx[i]]; torso.Pose(torsoRot, ox, oy); }
        else { Array.Copy(x0, ox, Count); Array.Copy(y0, oy, Count); }
        // 体の絵に入っている腕は、背骨のしなりを受けずに胸と一緒に固く動く
        var chest = LDRigPlane.Identity; bool moved = false;
        foreach (int i in chestPath) { if (rot[i] != 0f) moved = true; var b = skeleton.bones[i]; chest = chest * LDRigPlane.Turn(b.headX, b.headY, b.headX, b.headY, rot[i]); }
        if (moved) for (int v = 0; v < Count; v++) if (owner[v] == 1) { chest.Map(x0[v], y0[v], out double cx, out double cy); ox[v] = (float)cx; oy[v] = (float)cy; }
        for (int s = 0; s < 2; s++)
        {
            if (legs[s] == null) continue;
            var a = legVerts[s]; var X = lx[s]; var Y = ly[s]; for (int j = 0; j < legIdx[s].Length; j++) legRot[s][j] = rot[legIdx[s][j]];
            legs[s].Pose(legRot[s], X, Y);
            float g1 = (scale[legIdx[s][0]] - 1f) * len1[s], g2 = (scale[legIdx[s][1]] - 1f) * len2[s], r1 = legRot[s][0], r2 = r1 + legRot[s][1];
            float c1 = (float)Math.Cos(r1), s1 = (float)Math.Sin(r1), c2 = (float)Math.Cos(r2), s2 = (float)Math.Sin(r2);
            float e1x = g1 * (c1 * dir1x[s] - s1 * dir1y[s]), e1y = g1 * (s1 * dir1x[s] + c1 * dir1y[s]), e2x = g2 * (c2 * dir2x[s] - s2 * dir2y[s]), e2y = g2 * (s2 * dir2x[s] + c2 * dir2y[s]);
            for (int i = 0; i < a.Length; i++)
            {
                // 背骨と股関節の伸び縮みする所が重なる所(腰まわり)は、それぞれの動きを足す
                int v = a[i]; ox[v] += X[i] - x0[v] + t1[s][i] * e1x + t2[s][i] * e2x; oy[v] += Y[i] - y0[v] + t1[s][i] * e1y + t2[s][i] * e2y;
            }
        }
    }

    public int CountFlips(float[] ox, float[] oy, out float min) { return LDRigHinge.CountFlips(tris, pieces, x0, y0, ox, oy, out min); }
}

/// <summary>体の絵1枚に描いてある両脚を、脚の間で切り分ける線。絵の中で脚の間が透けている所(または透け始めより上の、服に隠れて脚が触れ合っている所)に沿う。
/// 切り分けないと、脚を開いた時に、両脚にまたがる網目が引き伸ばされて見える。座標は元絵の画素。</summary>
public sealed class LDRigLegCut
{
    /// <summary>切り始めの高さ(これより上は切らない)と、行ごとの線の位置。</summary>
    public readonly int top; readonly float[] line; readonly int left, right;   // left・right: 画面の左・右にある脚(0 = Left、1 = Right)

    LDRigLegCut(int top, float[] line, int left) { this.top = top; this.line = line; this.left = left; right = 1 - left; }
    float X(float y) { int i = (int)Math.Round(y); return line[i < 0 ? 0 : i >= line.Length ? line.Length - 1 : i]; }

    /// <param name="alpha">元絵の画素 (x,y) の濃さ</param>
    /// <param name="hidden">この行の脚の間が、手前の服に隠れているか</param>
    /// <returns>脚の間に透けた所が無ければ null</returns>
    public static LDRigLegCut Find(LDRigSkeleton sk, int height, Func<int, int, byte> alpha, Func<int, int, bool> hidden)
    {
        int lu = sk.Index("LeftUpperLeg"), ru = sk.Index("RightUpperLeg"), ll = sk.Index("LeftLowerLeg"), rl = sk.Index("RightLowerLeg"); if (lu < 0 || ru < 0 || ll < 0 || rl < 0) return null;
        int L = sk.bones[ll].headX < sk.bones[rl].headX ? 0 : 1; var A = Axis(sk, L); var B = Axis(sk, 1 - L);
        float hip = Math.Max(sk.bones[lu].headY, sk.bones[ru].headY), knee = .5f * (sk.bones[ll].headY + sk.bones[rl].headY); int y0 = Math.Max(0, (int)hip); var g = new float[height]; int top = -1, run = 0;
        for (int y = height - 1; y >= y0; y--)
        {
            g[y] = float.NaN; int a = (int)Math.Ceiling(At(A, y)), b = (int)Math.Floor(At(B, y)); int best = 0, s = -1;
            for (int x = a; x <= b + 1; x++) { bool clear = x <= b && alpha(x, y) <= 8; if (clear && s < 0) s = x; if (!clear && s >= 0) { if (x - s > best) { best = x - s; g[y] = .5f * (s + x - 1); } s = -1; } }
            // 小さな穴を切り始めにしない: 6 行続いている所まで
            run = best > 0 ? run + 1 : 0; if (run >= 6) top = y;
        }
        if (top < 0) return null;
        // 透けた所の上で脚が触れ合っている時: 膝より上で分かれているか、服に隠れているなら、腿の付け根の近くまで切る
        int up = (int)(hip + .35f * (knee - hip)); float tx = g[top];
        if (top > up && (top < knee || hidden((int)tx, top))) { float mx = .5f * (At(A, up) + At(B, up)); for (int y = up; y < top; y++) g[y] = mx + (tx - mx) * (y - up) / (top - up); top = up; }
        // 途中で触れ合っている行は、上下からつなぐ
        for (int y = top; y < height; y++)
        {
            if (!float.IsNaN(g[y])) continue; int e = y; while (e < height && float.IsNaN(g[e])) e++;
            float p = g[y - 1], q = e < height ? g[e] : p; for (int i = y; i < e; i++) g[i] = p + (q - p) * (i - y + 1) / (e - y + 1); y = e;
        }
        return new LDRigLegCut(top, g, L);
    }
    static float[] Axis(LDRigSkeleton sk, int s)
    {
        string n = s == 0 ? "Left" : "Right"; var u = sk.bones[sk.Index(n + "UpperLeg")]; var l = sk.bones[sk.Index(n + "LowerLeg")]; int f = sk.Index(n + "Foot");
        return new[] { u.headX, u.headY, l.headX, l.headY, f >= 0 ? sk.bones[f].headX : l.tailX, f >= 0 ? sk.bones[f].headY : l.tailY };
    }
    static float At(float[] a, float y)
    {
        int k = y < a[3] ? 0 : 2; float t = (y - a[k + 1]) / Math.Max(a[k + 3] - a[k + 1], 1e-3f); return a[k] + (a[k + 2] - a[k]) * (t < 0 ? 0 : t > 1 ? 1 : t);
    }

    /// <summary>網目(頂点が横の行にそろった格子)を線で切り分ける。新しい頂点 i は、元の頂点 from[i] と to[i] の間 at[i] の所。</summary>
    public void Apply(float[] x, float[] y, int[] tris, out int[] from, out int[] to, out float[] at, out int[] newTris, out int[] legOf)
    {
        var F = new List<int>(); var T = new List<int>(); var K = new List<float>(); var S = new List<int>(); int n = x.Length; for (int i = 0; i < n; i++) { F.Add(i); T.Add(i); K.Add(0f); S.Add(-1); }
        float first = float.MaxValue; foreach (float v in y) if (v >= top && v < first) first = v;   // 切り始めの行
        var d = new float[n]; for (int i = 0; i < n; i++) { d[i] = x[i] - X(y[i]); if (Math.Abs(d[i]) < .01f) d[i] = 0f; }
        var made = new Dictionary<long, int>(); var o = new List<int>();
        Func<int, int, float, int, int> mk = (a, b, t, side) =>
        {
            if (y[a] <= first && y[b] <= first) side = 0;                                   // 切り始めの点は、左右で同じ点を使う
            if (a == b && side == 0) return a; if (a > b) { int q = a; a = b; b = q; t = 1f - t; }
            long key = ((long)a * n + b) * 3 + side + 1; if (made.TryGetValue(key, out int id)) return id;
            id = F.Count; F.Add(a); T.Add(b); K.Add(t); S.Add(side == 0 ? -1 : side < 0 ? left : right); made[key] = id; return id;
        };
        var poly = new List<int>(); var pd = new List<float>(); var np = new List<int>();
        for (int k = 0; k < tris.Length; k += 3)
        {
            int a = tris[k], b = tris[k + 1], c = tris[k + 2]; float lo = Math.Min(y[a], Math.Min(y[b], y[c])), hi = Math.Max(y[a], Math.Max(y[b], y[c]));
            if (hi < first) { o.Add(a); o.Add(b); o.Add(c); continue; }
            var v = new[] { a, b, c };
            if (hi <= first)
            {
                // 切り始めの行のすぐ上: 下の辺に切り始めの点があれば、そこで2枚に分ける
                bool cut = false; for (int i = 0; i < 3 && !cut; i++)
                {
                    int p = v[i], q = v[(i + 1) % 3], r = v[(i + 2) % 3]; if (y[p] != first || y[q] != first || d[p] * d[q] >= 0f) continue;
                    int m = mk(p, q, d[p] / (d[p] - d[q]), 0); o.Add(p); o.Add(m); o.Add(r); o.Add(m); o.Add(q); o.Add(r); cut = true;
                }
                if (!cut) { o.Add(a); o.Add(b); o.Add(c); } continue;
            }
            for (int side = -1; side <= 1; side += 2)
            {
                np.Clear();
                for (int i = 0; i < 3; i++)
                {
                    int p = v[i], q = v[(i + 1) % 3]; if (d[p] * side >= 0f) np.Add(mk(p, p, 0f, side)); if (d[p] * d[q] < 0f) np.Add(mk(p, q, d[p] / (d[p] - d[q]), side));
                }
                for (int i = 2; i < np.Count; i++) if (np[0] != np[i - 1] && np[i - 1] != np[i] && np[0] != np[i] && Big(np[0], np[i - 1], np[i], F, T, K, x, y)) { o.Add(np[0]); o.Add(np[i - 1]); o.Add(np[i]); }
            }
        }
        // 使わなくなった元の頂点は残しておく(番号を変えない)
        from = F.ToArray(); to = T.ToArray(); at = K.ToArray(); legOf = S.ToArray(); newTris = o.ToArray();
    }
    static bool Big(int a, int b, int c, List<int> F, List<int> T, List<float> K, float[] x, float[] y)
    {
        Func<int, float> px = i => x[F[i]] + (x[T[i]] - x[F[i]]) * K[i], py = i => y[F[i]] + (y[T[i]] - y[F[i]]) * K[i];
        return Math.Abs((px(b) - px(a)) * (py(c) - py(a)) - (py(b) - py(a)) * (px(c) - px(a))) > 1e-4f;
    }
}

/// <summary>脚を外へ開いてよい角度を、手前の服(スカートなど)の横から脚がはみ出さない所までにする。服の中に描いてある所を、服の横から見せないため。</summary>
public static class LDRigCover
{
    /// <param name="side">画面の左にある脚なら -1、右なら 1</param>
    /// <param name="legX">腿の画素(元絵)</param>
    /// <param name="x0">行ごとの、服の左の端(服が無い行は x0 &gt; x1)</param>
    /// <returns>はみ出さない一番大きい角度(度)。服が無ければ max のまま</returns>
    public static float MaxOut(float hipX, float hipY, int side, float[] legX, float[] legY, int[] x0, int[] x1, float slack, float max)
    {
        for (float a = 1f; a <= max; a += 1f)
        {
            double r = -side * a * Math.PI / 180, c = Math.Cos(r), s = Math.Sin(r);
            for (int i = 0; i < legX.Length; i++)
            {
                double dx = legX[i] - hipX, dy = legY[i] - hipY, x = hipX + c * dx - s * dy; int y = (int)Math.Round(hipY + s * dx + c * dy); if (y < 0 || y >= x0.Length || x0[y] > x1[y]) continue;
                if (side < 0 ? x < x0[y] - slack : x > x1[y] + slack) return a - 1f;
            }
        }
        return max;
    }
}
