// 腕の網目(LDArmMesh)の計算だけをまとめたもの。Unity の型を使わない(Unity の無い所でも同じ計算を確かめられるように)。
// 座標はすべて「y が下向き」の平面(絵の座標と同じ向き)。角度はラジアン、画面の右が 0、下が +90 度。
using System;

public static class LDArmMeshMath
{
    // 絵の濃さ(alpha: 上の行から順に 0〜255)から、step px おきの格子の網目を作る。
    //   濃さが thr(0〜1)を超えるマスだけを使い、縁の半透明を切らないよう 1 マス広げる。
    //   頂点は絵の左上が原点の px(右端・下端は w-1、h-1 で止める)。三角形は 1 マス 2 枚、つぶれた物は除く。
    public static void BuildGrid(byte[] alpha, int w, int h, int step, float thr, out float[] vx, out float[] vy, out int[] tris)
    {
        step = Math.Max(1, step);
        int nx = (w + step - 1) / step, ny = (h + step - 1) / step;
        var xs = new int[nx + 1]; var ys = new int[ny + 1];
        for (int i = 0; i <= nx; i++) xs[i] = Math.Min(i * step, w - 1);
        for (int j = 0; j <= ny; j++) ys[j] = Math.Min(j * step, h - 1);
        float lim = thr * 255f;
        var keep = new bool[ny, nx];
        for (int j = 0; j < ny; j++)
            for (int i = 0; i < nx; i++)
            {
                byte m = 0;
                for (int y = ys[j]; y <= ys[j + 1]; y++)
                    for (int x = xs[i]; x <= xs[i + 1]; x++) { byte a = alpha[y * w + x]; if (a > m) m = a; }
                keep[j, i] = m > lim;
            }
        var k2 = (bool[,])keep.Clone();
        for (int j = 0; j < ny; j++)
            for (int i = 0; i < nx; i++)
            {
                if (!keep[j, i]) continue;
                if (j + 1 < ny) k2[j + 1, i] = true; if (j > 0) k2[j - 1, i] = true;
                if (i + 1 < nx) k2[j, i + 1] = true; if (i > 0) k2[j, i - 1] = true;
            }
        var vid = new int[ny + 1, nx + 1];
        for (int j = 0; j <= ny; j++) for (int i = 0; i <= nx; i++) vid[j, i] = -1;
        var X = new System.Collections.Generic.List<float>(); var Y = new System.Collections.Generic.List<float>();
        var T = new System.Collections.Generic.List<int>();
        Func<int, int, int> V = (i, j) =>
        {
            if (vid[j, i] < 0) { vid[j, i] = X.Count; X.Add(xs[i]); Y.Add(ys[j]); }
            return vid[j, i];
        };
        for (int j = 0; j < ny; j++)
            for (int i = 0; i < nx; i++)
            {
                if (!k2[j, i]) continue;
                int a = V(i, j), b = V(i + 1, j), c = V(i + 1, j + 1), d = V(i, j + 1);
                Tri(T, X, Y, a, b, c); Tri(T, X, Y, a, c, d);
            }
        vx = X.ToArray(); vy = Y.ToArray(); tris = T.ToArray();
    }

    static void Tri(System.Collections.Generic.List<int> T, System.Collections.Generic.List<float> X, System.Collections.Generic.List<float> Y, int a, int b, int c)
    {
        float ar = (X[b] - X[a]) * (Y[c] - Y[a]) - (Y[b] - Y[a]) * (X[c] - X[a]);
        if (Math.Abs(ar) > 1e-6f) { T.Add(a); T.Add(b); T.Add(c); }
    }

    public static float AngDiff(float a, float b)
    {
        double d = (a - b + Math.PI) % (2.0 * Math.PI); if (d < 0) d += 2.0 * Math.PI;
        return (float)Math.Abs(d - Math.PI);
    }

    // 支点 (jx,jy) まわりの「子の側の動きをどれだけ受けるか」(0=親と一緒、1=子と一緒)。
    //   親の向き・子の向きから cone 以内は丸ごと親/子(固い所)、その間の角度は直線でつなぐ(ここが伸び縮みする所)。
    //   支点から reach より遠い所は fade の幅で、どちらの側にあるかだけで 0/1 を決める(遠くの絵を曲げない)。
    public static float[] Weights(float[] x, float[] y, float jx, float jy, float pdx, float pdy, float cdx, float cdy, float cone, float reach, float fade)
    {
        float ap = (float)Math.Atan2(pdy, pdx), ac = (float)Math.Atan2(cdy, cdx);
        float pl = (float)Math.Sqrt(pdx * pdx + pdy * pdy), cl = (float)Math.Sqrt(cdx * cdx + cdy * cdy);
        float axx = cdx / cl - pdx / pl, axy = cdy / cl - pdy / pl;
        var w = new float[x.Length];
        for (int i = 0; i < x.Length; i++)
        {
            float dx = x[i] - jx, dy = y[i] - jy, r = (float)Math.Sqrt(dx * dx + dy * dy), phi = (float)Math.Atan2(dy, dx);
            float gp = AngDiff(phi, ap), gc = AngDiff(phi, ac);
            float dp = Math.Max(gp - cone, 0f), dc = Math.Max(gc - cone, 0f);
            float wa = dp + dc > 1e-9f ? dp / Math.Max(dp + dc, 1e-9f) : (gc < gp ? 1f : 0f);
            if (r < 1e-6f) wa = .5f;
            float wh = dx * axx + dy * axy > 0f ? 1f : 0f;
            float k = fade > 0f ? Math.Min(1f, Math.Max(0f, (r - reach) / fade)) : (r > reach ? 1f : 0f);
            k = k * k * (3f - 2f * k);
            w[i] = wa * (1f - k) + wh * k;
        }
        return w;
    }

    // 肘から先(we+ww が大きい)三角形を後に描く順に並べ替える(同じ値は元の順のまま)。深く曲げた内側で前腕が上に来る。
    public static int[] SortForDraw(int[] tris, float[] we, float[] ww)
    {
        int n = tris.Length / 3; var key = new float[n]; var idx = new int[n];
        for (int t = 0; t < n; t++)
        {
            idx[t] = t; float s = 0f;
            for (int k = 0; k < 3; k++) { int v = tris[3 * t + k]; s += we[v] + ww[v]; }
            key[t] = s / 3f;
        }
        Array.Sort(idx, (a, b) => key[a] != key[b] ? key[a].CompareTo(key[b]) : a.CompareTo(b));
        var o = new int[tris.Length];
        for (int t = 0; t < n; t++) for (int k = 0; k < 3; k++) o[3 * t + k] = tris[3 * idx[t] + k];
        return o;
    }

    // 手首まわり th、肘まわり tf、肩まわり tu(ラジアン、y 下向きの回り)を、それぞれの重みの分だけ回す。支点は基準姿勢の位置。
    public static void Deform(float[] x0, float[] y0, float[] ws, float[] we, float[] ww,
        float sx, float sy, float ex, float ey, float wx, float wy, float tu, float tf, float th, float[] ox, float[] oy)
    {
        for (int i = 0; i < x0.Length; i++)
        {
            float x = x0[i], y = y0[i];
            Rot(ref x, ref y, wx, wy, th * ww[i]);
            Rot(ref x, ref y, ex, ey, tf * we[i]);
            Rot(ref x, ref y, sx, sy, tu * ws[i]);
            ox[i] = x; oy[i] = y;
        }
    }

    static void Rot(ref float x, ref float y, float cx, float cy, float a)
    {
        if (a == 0f) return;
        float c = (float)Math.Cos(a), s = (float)Math.Sin(a), dx = x - cx, dy = y - cy;
        x = cx + c * dx - s * dy; y = cy + s * dx + c * dy;
    }
}
