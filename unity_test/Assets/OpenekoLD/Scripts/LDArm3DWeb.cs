// 立体の腕の「わきの張り」の計算だけ。腕を上げた時に、胸の横 → わきの下 → 上腕の下側が、抉れずに1本のなめらかな線でつながるようにする。
//   人の体では、腕を上げると胸と背中の筋肉(大胸筋・広背筋)が腕と一緒に引き上げられ、わきに幕が張る。服の布も同じ所で張る。
//   ふちの線(胴の横 + 袖の下側)を1本の折れ線として取り出し、角をなめらかな曲線(ベジエ)に置きかえ、足りない分だけ外へふくらませる。
//   ふくらませ方は「場所 → ずらす量」の1つの式なので、体の絵・肩の布・袖のどれにも同じように掛かり、境目がずれない。絵の中身は、それぞれの絵のまま。キャラごとの処理は無い。
using System;
using System.Collections.Generic;

public sealed class LDArm3DWeb
{
    const int M = 40; readonly LDV3[] p = new LDV3[M + 1], nr = new LDV3[M + 1], raw = new LDV3[64], mv = new LDV3[M + 1], ms = new LDV3[M + 1], tmp = new LDV3[M + 1]; double deep, x0, x1, y0, y1; int used;
    /// <summary>今、ふくらませる量の一番大きい所(元絵の画素 × scale)。0 なら何もしない。</summary>
    public double Most { get; private set; }

    public void Clear() { Most = 0; used = 0; }
    public void Add(LDV3 q) { q.z = 0; if (used < raw.Length && (used == 0 || (q - raw[used - 1]).Length > 1e-3)) raw[used++] = q; }

    /// <summary>Add で入れた折れ線の、角 corner から前へ a・後ろへ b の間を、なめらかな曲線にする。outward: 外の向きが、線の進む向きの左なら 1、右なら -1。deep: 内側のどこまで一緒に動かすか。round: 曲線の丸さ(0〜1)。</summary>
    public void Solve(LDV3 corner, double a, double b, double outward, double deepness, double amount, double round)
    {
        Most = 0; deep = deepness; if (used < 3 || amount <= 0) return; corner.z = 0;
        var at = new double[used]; double best = 1e18, mid = 0; for (int i = 1; i < used; i++) at[i] = at[i - 1] + (raw[i] - raw[i - 1]).Length;
        for (int i = 0; i < used; i++) { double l = (raw[i] - corner).Length; if (l < best) { best = l; mid = at[i]; } }
        double t0 = Math.Max(0, mid - a), t1 = Math.Min(at[used - 1], mid + b); if (t1 - t0 < 1) return;
        for (int i = 0, j = 0; i <= M; i++) { double t = t0 + (t1 - t0) * i / M; while (j + 2 < used && at[j + 1] < t) j++; p[i] = raw[j] + (raw[j + 1] - raw[j]) * ((t - at[j]) / (at[j + 1] - at[j])); }
        // 両はしの向きは、はしの近くを広めに見て決める(細かいでこぼこに引かれないように)
        int e = M / 5; var d0 = (p[e] - p[0]).Unit; var d1 = (p[M] - p[M - e]).Unit; var c1 = p[0] + d0 * (round * (mid - t0)); var c2 = p[M] - d1 * (round * (t1 - mid));
        for (int i = 0; i <= M; i++) { var d = (p[Math.Min(M, i + 4)] - p[Math.Max(0, i - 4)]).Unit; nr[i] = new LDV3(-d.y * outward, d.x * outward, 0); }
        // 曲線の上の、長さで同じ割合の所と比べる
        const int K = 120; var q = new LDV3[K + 1]; var ql = new double[K + 1]; for (int i = 0; i <= K; i++) { double s = i / (double)K, r = 1 - s; q[i] = p[0] * (r * r * r) + c1 * (3 * r * r * s) + c2 * (3 * r * s * s) + p[M] * (s * s * s); if (i > 0) ql[i] = ql[i - 1] + (q[i] - q[i - 1]).Length; }
        for (int i = 0, j = 0; i <= M; i++) { double t = ql[K] * i / M; while (j + 2 <= K && ql[j + 1] < t) j++; var g = q[j] + (q[j + 1] - q[j]) * ((t - ql[j]) / Math.Max(1e-9, ql[j + 1] - ql[j])); double o = Math.Max(0, Math.Min(1, (g - p[i]).Dot(nr[i]) / (.03 * deep))); mv[i] = (g - p[i]) * (o * o * (3 - 2 * o) * amount); }
        mv[0] = mv[M] = new LDV3(); for (int it = 0; it < 3; it++) { for (int i = 1; i < M; i++) tmp[i] = mv[i] * .5 + (mv[i - 1] + mv[i + 1]) * .25; for (int i = 1; i < M; i++) mv[i] = tmp[i]; }
        for (int i = 1; i < M; i++) Most = Math.Max(Most, mv[i].Length);
        x0 = y0 = 1e18; x1 = y1 = -1e18; foreach (var q0 in p) { x0 = Math.Min(x0, q0.x - deep); x1 = Math.Max(x1, q0.x + deep); y0 = Math.Min(y0, q0.y - deep); y1 = Math.Max(y1, q0.y + deep); }
        // ふちから離れた所(服の柄・サスペンダー・フリル)は、山をならした量でずらす。柄が折れて見えないように
        for (int i = 0; i <= M; i++) { double l = 0; var d = new LDV3(); for (int j = -3 * M / 5; j <= M + 3 * M / 5; j++) { double x = (i - j) / (M * .2), g = Math.Exp(-.5 * x * x); l += g; if (j >= 0 && j <= M) d += mv[j] * g; } ms[i] = d * (1 / l); }
    }

    /// <summary>ふちの線の少し内側にある点 v を、線の上へ出す量。near までは全部、その 2.5 倍で 0。</summary>
    public LDV3 Snap(LDV3 v, double near)
    {
        if (Most <= 0) return new LDV3(); v.z = 0; double best = 1e18; LDV3 w = new LDV3(), n = w;
        for (int i = 0; i < M; i++) { var a = p[i]; var s = p[i + 1] - a; double l = s.Dot(s), t = l < 1e-12 ? 0 : Math.Max(0, Math.Min(1, (v - a).Dot(s) / l)); var e = a + s * t - v; double r = e.Dot(e); if (r < best) { best = r; w = e; n = nr[i]; } }
        double x = Math.Max(0, Math.Min(1, 1 - (Math.Sqrt(best) / near - 1) / 1.5)); return w.Dot(n) <= 0 ? new LDV3() : w * (x * x * (3 - 2 * x));
    }

    /// <summary>場所 v を、どれだけずらすか。</summary>
    public LDV3 Pull(LDV3 v)
    {
        if (Most <= 0 || v.x < x0 || v.x > x1 || v.y < y0 || v.y > y1) return new LDV3(); v.z = 0; double best = 1e18; LDV3 w = new LDV3(), w2 = w, n = w, d = w;
        for (int i = 0; i < M; i++) { var a = p[i]; var s = p[i + 1] - a; double l = s.Dot(s), t = l < 1e-12 ? 0 : Math.Max(0, Math.Min(1, (v - a).Dot(s) / l)); var e = v - (a + s * t); double r = e.Dot(e); if (r < best) { best = r; d = e; w = mv[i] + (mv[i + 1] - mv[i]) * t; n = nr[i] + (nr[i + 1] - nr[i]) * t; w2 = ms[i] + (ms[i + 1] - ms[i]) * t; } }
        double far = Math.Sqrt(best), x = d.Dot(n) > 0 ? 1 : 1 - far / deep; if (x <= 0) return new LDV3(); double y = Math.Min(1, far / (.35 * deep)); y = y * y * (3 - 2 * y); return (w + (w2 - w) * y) * (x * x * (3 - 2 * x));      // ふちの外の点は、ふちと同じだけ動かす
    }
}

// 腕への掛け方。計算は全部、遠近を掛けた後の画面の上の場所でする(袖の筒・肩の布・体で、手前への奥行きが違っても、ふちがそろうように)
public sealed partial class LDArm3DLimb
{
    /// <summary>わきの張り(胸の横 → わきの下 → 上腕の下側)と、肩の上の角をならす分。</summary>
    public readonly LDArm3DWeb under = new LDArm3DWeb(), over = new LDArm3DWeb(); /// <summary>わきの張りの強さ(0 で無し)。</summary>
    public double web = 1; /// <summary>目の遠さと、遠近の真ん中(LDArm3D の描き方と同じ値)。</summary>
    public double eye = 1e9, eyeX, eyeY;

    double Near(LDV3 p) { return eye / Math.Max(eye * .2, eye - p.z); }
    LDV3 Flat(LDV3 p) { double k = Near(p); return new LDV3(eyeX + (p.x - eyeX) * k, eyeY + (p.y - eyeY) * k, 0); }
    LDV3 FlankAt(int i) { return yoke.Body(new LDV3(src.flank[2 * i], src.flank[2 * i + 1], 0)); }
    // 腕の下側(わきの側)の向き。Outer: 袖の輪の中で、そこへ一番出ている点(画面の上)
    LDV3 Down { get { var d = at[Lower] - at[Upper]; return new LDV3(-d.y, d.x, 0).Unit * -sg; } }
    LDV3 Outer(double ring, LDV3 d) { int n = src.ringSize, q = (int)Math.Round(ring) * n; double b = -1e18; var o = new LDV3(); for (int i = 0; i < n; i++) { var f = Flat(cloth[q + i]); double v = f.Dot(d); if (v > b) { b = v; o = f; } } return o; }
    // 上腕の、外から見えるふち: corner(わきの下・肩の先)から袖の輪までを EDGE 個に分け、肩の布(列 c)と袖の筒の、外へ出ている方を取る。side: 下側 1、上側 -1
    const int EDGE = 26; readonly LDV3[] edge = new LDV3[EDGE], crest = new LDV3[EDGE]; bool edged;
    bool Edge(LDV3[] o, LDV3 B, double start, int c, int side)
    {
        var d = Flat(at[Lower]) - Flat(at[Upper]); d.z = 0; if (d.Length < .2 * lu) return false; d = d.Unit; var w = new LDV3(-d.y, d.x, 0) * (-sg * side); int r1 = src.yokeRings[1]; double u0 = B.Dot(d) + start, u1 = Outer(r1, w).Dot(d); if (u1 - u0 < .5 * src.sleeveHalf) return false;
        var v = new double[EDGE]; for (int i = 0; i < EDGE; i++) v[i] = -1e18;
        Action<LDV3, LDV3> seg = (p, q) => { double a = p.Dot(d), b = q.Dot(d), pa = p.Dot(w), pb = q.Dot(w); if (a > b) { double t = a; a = b; b = t; t = pa; pa = pb; pb = t; } for (int i = 0; i < EDGE; i++) { double u = u0 + (u1 - u0) * i / (EDGE - 1); if (u < a || u > b) continue; v[i] = Math.Max(v[i], b - a < 1e-6 ? Math.Max(pa, pb) : pa + (pb - pa) * (u - a) / (b - a)); } };
        for (int r = 0; r + 1 < yoke.rows; r++) seg(Flat(yoke.at[r * yoke.cols + c]), Flat(yoke.at[(r + 1) * yoke.cols + c]));
        for (int q = 0; q + 2 < src.ringAt.Length && q <= r1 + 2; q += 2) seg(Outer(q, w), Outer(q + 2, w));
        int last = -1; for (int i = 0; i < EDGE; i++) if (v[i] > -1e17) { if (last < 0) for (int j = 0; j < i; j++) v[j] = v[i]; else for (int j = last + 1; j < i; j++) v[j] = v[last] + (v[i] - v[last]) * (j - last) / (i - last); last = i; } if (last < 0) return false; for (int j = last + 1; j < EDGE; j++) v[j] = v[last];
        for (int i = 0; i < EDGE; i++) o[i] = d * (u0 + (u1 - u0) * i / (EDGE - 1)) + w * v[i]; return true;
    }
    // 肩の布の1行を、下のふちで v だけずらす(上へ行くほど少なく)
    void Shift(int row, LDV3 v) { int c = yoke.cols; for (int i = 1; i < c; i++) { double w = i / (c - 1.0); yoke.at[row * c + i] = yoke.at[row * c + i] + v * (w * w * w); } }

    void Web(double side)
    {
        under.Clear(); over.Clear(); edged = yoke.bend > 25 && side > 0 && src.flank != null && Edge(edge, yoke.Body(P2(src.holeBottom)), .25 * src.sleeveHalf, yoke.cols - 1, 1); int n = src.ringSize; double h = src.sleeveHalf, up = yoke.bend, k = Smooth((up - 40) / 50) * side * web; if (k <= 0 || !edged || src.flank.Length < 8) return;
        // 真横ではわきの角を小さく丸め、上げるほど、長く張る
        const int R = 4; double s = Smooth((up - 60) / 80), a = (.8 + .9 * s) * h, b = Math.Min((.9 + 2.9 * s) * h, .7 * src.sleeveEnd), one = Math.Min(1, k); int r1 = src.yokeRings[1], c = yoke.cols; var down = Down;
        for (int i = src.flank.Length / 2 - 1; i >= 1; i--) under.Add(FlankAt(i));
        foreach (var e in edge) under.Add(e);
        for (int q = r1 + 2; q < src.ringAt.Length && src.ringAt[q] < src.ringAt[r1] + 2.6 * h; q += 4) under.Add(Outer(q, down));
        under.Solve(yoke.Body(P2(src.holeBottom)), a, b, -sg, 1.35 * h, k, .42 - .12 * s);
        // 肩の上: 腕を上げると、肩の筋肉(三角筋)が盛り上がって、肩の線から腕の上側までがつながる。違う布の服(ベストなど)は、肩の先から袖だけ
        var T = yoke.Body(P2(src.holeTop)); if (Edge(crest, T, src.sameCloth ? .1 * h : .05 * h, 0, -1))
        {
            if (src.sameCloth) for (int r = 0; r <= yoke.Hole; r++) over.Add(Flat(yoke.at[r * c])); else over.Add(T); foreach (var e in crest) over.Add(e); for (int q = r1 + 2; q < src.ringAt.Length && src.ringAt[q] < src.ringAt[r1] + 2.6 * h; q += 4) over.Add(Outer(q, down * -1));
            over.Solve(T, .88 * h, (2.4 + .2 * s) * h, sg, .9 * h, k, .6 - .12 * s);
        }
        if (under.Most <= 0 && over.Most <= 0) return;
        if (src.sameCloth && under.Most > 0) for (int r = R - 1; r < yoke.rows - 1; r++) { var p = yoke.at[r * c + c - 1]; Shift(r, under.Snap(Flat(p), .25 * h) * (one / Near(p))); }
        if (over.Most > 0) for (int r = yoke.Hole + 1; r < yoke.rows - 1; r++) { var p = yoke.at[r * c]; var v = over.Snap(Flat(p), .25 * h) * (one / Near(p)); for (int i = 0; i < c - 1; i++) { double w = 1 - i / (c - 1.0); yoke.at[r * c + i] = yoke.at[r * c + i] + v * (w * w * w); } }
        for (int i = 0; i < yoke.count; i++) yoke.at[i] = Pulled(yoke.at[i]); for (int i = 0; i < cloth.Length; i++) cloth[i] = Pulled(cloth[i]);
        if (!src.sameCloth || under.Most <= 0) return;
        // 布のわきの先を、胴の横の線に沿って細く伸ばす(わきの下に、先のとがった段が出ないように)
        var L = new LDV3[4]; L[0] = Flat(yoke.at[R * c + c - 1]); for (int i = 1; i < 4; i++) L[i] = Pulled(FlankAt(i)) - down * (.012 * h * i); double a1 = (L[1] - L[0]).Length, a2 = a1 + (L[2] - L[1]).Length, a3 = a2 + (L[3] - L[2]).Length;
        for (int r = 0; r < R; r++) { double t = a3 * (R - r) / R; var p = t < a1 ? L[0] + (L[1] - L[0]) * (t / a1) : t < a2 ? L[1] + (L[2] - L[1]) * ((t - a1) / (a2 - a1)) : L[2] + (L[3] - L[2]) * ((t - a2) / (a3 - a2)); var q = yoke.at[r * c + c - 1]; Shift(r, (p - Flat(q)) * (one / Near(q))); }
        /*WEBEND*/
    }
    LDV3 Pulled(LDV3 p) { var f = Flat(p); return p + (under.Pull(f) + over.Pull(f)) * (1 / Near(p)); }

    /// <summary>わきの線(肩の布の下のふちと、胴の横)の点の数。違う布の服(ベストなど)では、服の下から出た袖の下側だけ。</summary>
    public int SeamCount { get { return yoke == null || src.flank == null || src.flank.Length < 8 ? 0 : (src.sameCloth ? src.flank.Length / 2 : 0) + EDGE; } }
    /// <summary>腕の付け根の太さ(上のふちと、わきの側のふちの、一番近い所。袖の太さが 1)。腕を下ろしている時は 1。確かめ用。</summary>
    public double Armpit { get { if (!edged) return 1; var t = new List<LDV3>(); if (src.sameCloth) for (int r = 0; r < yoke.rows - 1; r++) t.Add(Flat(yoke.at[r * yoke.cols])); for (int q = 0; q <= src.yokeRings[1]; q += 3) t.Add(Outer(q, Down * -1)); double b = 1e18; foreach (var p in t) { for (int i = 0; i < EDGE; i++) b = Math.Min(b, (Pulled(edge[i]) - p).Length); for (int i = 1; i < src.flank.Length / 2; i++) b = Math.Min(b, (Pulled(FlankAt(i)) - p).Length); } return b / (2 * src.sleeveHalf); } }
    /// <summary>わきの線の、一番きつい折れ角(度)。0.5 × sleeveHalf 離れた3点で測る。確かめ用。</summary>
    public double Kink { get { if (!edged) return 0; var l = new List<LDV3>(); for (int i = src.flank.Length / 2 - 1; i >= 1; i--) l.Add(Pulled(FlankAt(i))); foreach (var e in edge) l.Add(Pulled(e)); double w = .5 * src.sleeveHalf, m = 0; for (int i = 0; i < l.Count; i++) { int a = i, b = i; while (a > 0 && (l[a] - l[i]).Length < w) a--; while (b < l.Count - 1 && (l[b] - l[i]).Length < w) b++; if ((l[a] - l[i]).Length < w || (l[b] - l[i]).Length < w) continue; var p = (l[i] - l[a]).Unit; var q = (l[b] - l[i]).Unit; m = Math.Max(m, Math.Atan2(p.Cross(q).z * sg * -1, p.Dot(q)) * 180 / Math.PI); } return m; } }
    double InkAt(int i) { return src.flankInk != null && i < src.flankInk.Length ? src.flankInk[i] : 1; }
    /// <summary>わきの線の点。thick: 線の太さの割合(もう線が描いてある所は 0)。depth: 描く時の奥行き。腕を下ろしている時は出さない。</summary>
    public LDV3 Seam(int i, out double thick, out double depth)
    {
        int f = src.sameCloth ? src.flank.Length / 2 : 0; double h = src.sleeveHalf, on = edged ? Smooth((yoke.bend - 25) / 25) * (1 - Pointing) : 0; depth = 1.6 * h;
        if (i < f) { int j = f - 1 - i; thick = on * (1 - InkAt(j)) * Smooth(i / 2.5) * Smooth((j - .5) / 2.0); return Pulled(FlankAt(j)); }
        i -= f; thick = on * Smooth((EDGE - 1 - i) / 5.0) * (src.sameCloth ? Smooth(i / 4.0) : 1); return Pulled(edge[i]);
    }
}
