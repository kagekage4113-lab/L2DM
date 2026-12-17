// 腕の絵から、肘の補正で動かしたくない所(ボタン・ベルト・袖口の縫い目のような細かい描き込み)と、影の色の元になる色を測る。
//   肌の色かどうかでは決めない。絵の中の線や色の切り替わりの多さを、同じ絵の輪郭の線の強さで割って測る(描き方が違う絵でも同じ物差しになる)。
//   Unity の型を使わない(Unity の無い所でも同じ計算を確かめられるように)。絵は上の行から並べた RGBA。
using System;

public static class LDArmDetail
{
    // rgba: 上の行から w*h*4、halfWidth: 肘の太さの半分(px)、vx/vy: 頂点の位置(絵の px)
    // detail: 0=滑らかな所(肌や無地の布)〜1=細かい描き込み、r/g/b: 頂点のあたりの絵の色(0〜1、輪郭の線を除いて均したもの)
    public static void Measure(byte[] rgba, int w, int h, float halfWidth, float[] vx, float[] vy,
        out float[] detail, out float[] r, out float[] g, out float[] b)
    {
        int n = w * h;
        var lum = new float[n]; var rg = new float[n]; var bg = new float[n]; var op = new bool[n];
        for (int i = 0; i < n; i++)
        {
            float R = rgba[4 * i] / 255f, G = rgba[4 * i + 1] / 255f, B = rgba[4 * i + 2] / 255f;
            lum[i] = .299f * R + .587f * G + .114f * B; rg[i] = R - G; bg[i] = B - G; op[i] = rgba[4 * i + 3] > 127;
        }
        var grad = new float[n];
        AddSobel(lum, w, h, grad); AddSobel(rg, w, h, grad); AddSobel(bg, w, h, grad);

        var inner = Erode(op, w, h, Math.Max(2, (int)(halfWidth * .12f)));
        var core = Erode(op, w, h, 3);
        // 輪郭の線の強さ = 縁の帯の変化の 75% 点(絵ごとの物差し)
        int nb = 0; for (int i = 0; i < n; i++) if (op[i] && !core[i]) nb++;
        var band = new float[Math.Max(1, nb)]; int k = 0;
        for (int i = 0; i < n; i++) if (op[i] && !core[i]) band[k++] = grad[i];
        Array.Sort(band);
        float ink = band[(int)(.75f * (band.Length - 1))] + 1e-6f;

        var gi = new float[n]; var mi = new float[n];
        var cr = new float[n]; var cg = new float[n]; var cb = new float[n];
        for (int i = 0; i < n; i++)
        {
            if (!inner[i]) continue;
            gi[i] = grad[i]; mi[i] = 1f;
            cr[i] = rgba[4 * i] / 255f; cg[i] = rgba[4 * i + 1] / 255f; cb[i] = rgba[4 * i + 2] / 255f;
        }
        float sd = halfWidth * .35f, sc = halfWidth * .25f;
        var Gd = Blur(gi, w, h, sd); var Md = Blur(mi, w, h, sd);
        var Mc = Blur(mi, w, h, sc); var Cr = Blur(cr, w, h, sc); var Cg = Blur(cg, w, h, sc); var Cb = Blur(cb, w, h, sc);

        int m = vx.Length;
        detail = new float[m]; r = new float[m]; g = new float[m]; b = new float[m];
        for (int v = 0; v < m; v++)
        {
            int x = Math.Min(w - 1, Math.Max(0, (int)Math.Round(vx[v]))), y = Math.Min(h - 1, Math.Max(0, (int)Math.Round(vy[v])));
            int i = y * w + x;
            float d = Gd[i] / Math.Max(Md[i], 1e-3f) / ink;
            float t = Math.Min(1f, Math.Max(0f, (d - .08f) / .14f));
            detail[v] = t * t * (3f - 2f * t);
            float c = Math.Max(Mc[i], 1e-3f);
            if (Mc[i] < 1e-3f) { r[v] = g[v] = b[v] = 1f; }   // 近くに塗りが無い(透明な余白)
            else { r[v] = Cr[i] / c; g[v] = Cg[i] / c; b[v] = Cb[i] / c; }
        }
    }

    static void AddSobel(float[] p, int w, int h, float[] o)
    {
        for (int y = 0; y < h; y++)
        {
            int y0 = Math.Max(0, y - 1), y1 = Math.Min(h - 1, y + 1);
            for (int x = 0; x < w; x++)
            {
                int x0 = Math.Max(0, x - 1), x1 = Math.Min(w - 1, x + 1);
                float gx = p[y0 * w + x1] + 2f * p[y * w + x1] + p[y1 * w + x1] - p[y0 * w + x0] - 2f * p[y * w + x0] - p[y1 * w + x0];
                float gy = p[y1 * w + x0] + 2f * p[y1 * w + x] + p[y1 * w + x1] - p[y0 * w + x0] - 2f * p[y0 * w + x] - p[y0 * w + x1];
                o[y * w + x] += (float)Math.Sqrt(gx * gx + gy * gy);
            }
        }
    }

    // 上下左右の 4 近傍で it 回削る(絵の外は透明として扱う)
    static bool[] Erode(bool[] m, int w, int h, int it)
    {
        var a = (bool[])m.Clone();
        for (int k = 0; k < it; k++)
        {
            var o = new bool[a.Length];
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    int i = y * w + x;
                    o[i] = a[i] && x > 0 && a[i - 1] && x < w - 1 && a[i + 1] && y > 0 && a[i - w] && y < h - 1 && a[i + w];
                }
            a = o;
        }
        return a;
    }

    // ぼかし(ガウス、半径 3σ、絵の外は 0)
    static float[] Blur(float[] p, int w, int h, float s)
    {
        int R = Math.Max(1, (int)Math.Ceiling(3f * s));
        var ker = new float[2 * R + 1]; float sum = 0f;
        for (int i = -R; i <= R; i++) { ker[i + R] = (float)Math.Exp(-.5 * i * i / (s * s)); sum += ker[i + R]; }
        for (int i = 0; i < ker.Length; i++) ker[i] /= sum;
        var t = new float[p.Length]; var o = new float[p.Length];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float a = 0f;
                for (int i = -R; i <= R; i++) { int xx = x + i; if (xx >= 0 && xx < w) a += ker[i + R] * p[y * w + xx]; }
                t[y * w + x] = a;
            }
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float a = 0f;
                for (int i = -R; i <= R; i++) { int yy = y + i; if (yy >= 0 && yy < h) a += ker[i + R] * t[yy * w + x]; }
                o[y * w + x] = a;
            }
        return o;
    }
}
