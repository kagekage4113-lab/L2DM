// 部品の絵の切り口(付け根・先)を扱う共通の部品。腕(肩・手首)で使っていた物を、どの関節にも使えるように分けた。
//   付け根: 体とつながる線の無い縁を見つけて、体に留める強さを決め、線を引く(肩・股関節)。
//   先: 先を別の絵(手・足先)にした時の、つなぎ目の透けとはみ出しを整える(手首・足首)。
// Unity の型を使わない。座標は絵の px(y 下向き)。絵はどれも上の行からの RGBA。
using System;

public static class LDRigSeam
{
    // 部品(腕・脚など)の絵の縁のうち、線(輪郭)の無い所 = 体とつながる付け根の切り口を見つける。
    //   rgba: 上の行からの RGBA。(spx,spy)・(epx,epy): 付け根の関節と次の関節(肩と肘、股関節と膝)の絵の上の位置(px)。
    //   切り口は次の関節より付け根に近い所だけを使う(先の切り口は手や足先の絵が隠すので除く)。
    //   線かどうかは絵の明るさで決める(縁から 3px 以内の一番暗い所が、部品の明るい所の半分より暗ければ線)。どの絵柄にも同じに使う。
    //   px,py: 切り口の画素、nx,ny: その外向き(部品の外=体の側。絵の上の向き)。lineLum: 線とみなす明るさ。
    static int FindSeam(byte[] rgba, int w, int h, float spx, float spy, float epx, float epy,
        out float[] px, out float[] py, out float[] nx, out float[] ny, out float lineLum, out bool[] op, out float[] lum)
    {
        lum = new float[w * h]; op = new bool[w * h];
        var hist = new int[256]; int cnt = 0;
        for (int i = 0; i < w * h; i++)
        {
            op[i] = rgba[4 * i + 3] >= 128;
            lum[i] = .299f * rgba[4 * i] + .587f * rgba[4 * i + 1] + .114f * rgba[4 * i + 2];
            if (op[i]) { hist[Math.Min(255, (int)lum[i])]++; cnt++; }
        }
        var lx = new System.Collections.Generic.List<float>(); var ly = new System.Collections.Generic.List<float>();
        var lnx = new System.Collections.Generic.List<float>(); var lny = new System.Collections.Generic.List<float>();
        lineLum = 0f;
        if (cnt > 0)
        {
            int acc = 0, p90 = 255; for (int b = 0; b < 256; b++) { acc += hist[b]; if (acc >= cnt * .9f) { p90 = b; break; } }
            lineLum = p90 * .5f;
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
            {
                int i = y * w + x; if (!op[i]) continue;
                bool edge = x == 0 || y == 0 || x == w - 1 || y == h - 1 || !op[i - 1] || !op[i + 1] || !op[i - w] || !op[i + w];
                if (!edge) continue;
                float ds = (x - spx) * (x - spx) + (y - spy) * (y - spy), de = (x - epx) * (x - epx) + (y - epy) * (y - epy);
                if (ds >= de) continue;
                float mn = 255f;
                for (int yy = Math.Max(0, y - 3); yy <= Math.Min(h - 1, y + 3); yy++)
                    for (int xx = Math.Max(0, x - 3); xx <= Math.Min(w - 1, x + 3); xx++)
                    { int k = yy * w + xx; if (op[k] && lum[k] < mn) mn = lum[k]; }
                if (mn < lineLum) continue;
                // 外向き = 不透明の多い側から少ない側へ(周り 5×5 の不透明の重心の逆)
                float cx = 0f, cy = 0f;
                for (int yy = Math.Max(0, y - 2); yy <= Math.Min(h - 1, y + 2); yy++)
                    for (int xx = Math.Max(0, x - 2); xx <= Math.Min(w - 1, x + 2); xx++)
                        if (op[yy * w + xx]) { cx += xx - x; cy += yy - y; }
                float cl = (float)Math.Sqrt(cx * cx + cy * cy);
                if (cl < 1e-6f) continue;
                lx.Add(x); ly.Add(y); lnx.Add(-cx / cl); lny.Add(-cy / cl);
            }
        }
        if (lx.Count < 3) { lx.Clear(); ly.Clear(); lnx.Clear(); lny.Clear(); }
        px = lx.ToArray(); py = ly.ToArray(); nx = lnx.ToArray(); ny = lny.ToArray();
        return px.Length;
    }

    // 頂点ごとに「体に留める強さ」(0〜1)を返す。gx,gy: 頂点の絵の上の位置(px)。lenPx: 切り口から離れて留める強さが 0 になる距離(px)。
    public static float[] SeamWeights(byte[] rgba, int w, int h, float[] gx, float[] gy, float spx, float spy, float epx, float epy, float lenPx)
    { return SeamWeights(rgba, w, h, gx, gy, spx, spy, epx, epy, lenPx, out _, out _); }
    // nx,ny: 頂点ごとに、近くの切り口の外向き(部品の外=体の側へ向く。絵の上の向きで、y は下向き)
    public static float[] SeamWeights(byte[] rgba, int w, int h, float[] gx, float[] gy, float spx, float spy, float epx, float epy, float lenPx, out float[] nx, out float[] ny)
    {
        int n = gx.Length; var wt = new float[n]; nx = new float[n]; ny = new float[n];
        if (lenPx <= 0f) return wt;
        int m = FindSeam(rgba, w, h, spx, spy, epx, epy, out var sx, out var sy, out var snx, out var sny, out _, out _, out _);
        if (m == 0) return wt;
        float r2 = lenPx * lenPx / 9f, sex = epx - spx, sey = epy - spy, sel2 = Math.Max(sex * sex + sey * sey, 1e-6f);
        for (int v = 0; v < n; v++)
        {
            float best = float.MaxValue; int bk = 0;
            for (int k = 0; k < m; k++) { float dx = gx[v] - sx[k], dy = gy[v] - sy[k], d = dx * dx + dy * dy; if (d < best) { best = d; bk = k; } }
            wt[v] = 1f - LDRigHinge.Smooth(LDRigHinge.Clamp01((float)Math.Sqrt(best) / lenPx));
            // 付け根の骨が短い絵でも次の関節まで留めないよう、付け根から次の関節への道のりの 2 割を越えたら弱め、5.5 割で 0 にする
            float t = ((gx[v] - spx) * sex + (gy[v] - spy) * sey) / sel2;
            wt[v] *= 1f - LDRigHinge.Smooth(LDRigHinge.Clamp01((t - .2f) / .35f));
            if (wt[v] <= 0f) continue;
            // 向きは近くの切り口(lenPx/3 の内)を距離で重み付けしてならす(切り口の角で急に変わらないように)
            float ax = 0f, ay = 0f;
            for (int k = 0; k < m; k++)
            {
                float dx = sx[k] - sx[bk], dy = sy[k] - sy[bk], d = dx * dx + dy * dy;
                if (d < r2) { float q = 1f - d / r2; ax += snx[k] * q; ay += sny[k] * q; }
            }
            float al = (float)Math.Sqrt(ax * ax + ay * ay);
            if (al > 1e-6f) { nx[v] = ax / al; ny[v] = ay / al; }
        }
        return wt;
    }

    // 切り口に線を引いた絵を返す(元の絵は変えない。切り口が無ければ同じ中身の写し)。
    //   線の太さと色は、同じ部品の絵の、線のある縁から測る(縁から内側へ暗い所が続く長さの中央値と、その色の平均)。
    //   width: 測った太さに掛ける倍率(0 で線を引かない)。
    public static byte[] DrawSeamLine(byte[] rgba, int w, int h, float spx, float spy, float epx, float epy, float width)
    {
        var o = (byte[])rgba.Clone();
        if (width <= 0f) return o;
        int m = FindSeam(rgba, w, h, spx, spy, epx, epy, out var sx, out var sy, out var snx, out var sny, out float lineLum, out var op, out var lum);
        if (m == 0) return o;
        // 線のある縁で、内側へ暗い所が続く長さと色を測る
        var runs = new System.Collections.Generic.List<int>(); double cr = 0, cg = 0, cb = 0; int cn = 0;
        for (int y = 2; y < h - 2; y += 2) for (int x = 2; x < w - 2; x += 2)
        {
            int i = y * w + x; if (!op[i]) continue;
            if (op[i - 1] && op[i + 1] && op[i - w] && op[i + w]) continue;
            if (lum[i] >= lineLum) continue;
            float cx = 0f, cy = 0f;
            for (int yy = y - 2; yy <= y + 2; yy++) for (int xx = x - 2; xx <= x + 2; xx++) if (op[yy * w + xx]) { cx += xx - x; cy += yy - y; }
            float cl = (float)Math.Sqrt(cx * cx + cy * cy); if (cl < 1e-6f) continue;
            cx /= cl; cy /= cl; int run = 0;
            for (int s = 0; s < 12; s++)
            {
                int xx = (int)Math.Round(x + cx * s), yy = (int)Math.Round(y + cy * s);
                if (xx < 0 || yy < 0 || xx >= w || yy >= h) break;
                int k = yy * w + xx; if (!op[k] || lum[k] >= lineLum) break;
                run++; cr += rgba[4 * k]; cg += rgba[4 * k + 1]; cb += rgba[4 * k + 2]; cn++;
            }
            if (run > 0) runs.Add(run);
        }
        if (runs.Count == 0 || cn == 0) return o;
        runs.Sort(); float t = Math.Max(1f, runs[runs.Count / 2] * width);
        byte lr = (byte)(cr / cn), lg = (byte)(cg / cn), lb = (byte)(cb / cn);
        // 切り口の画素からの距離が t 以内の不透明な画素を線の色へ(端は半分だけ)
        int rad = (int)Math.Ceiling(t) + 1;
        var dist = new float[w * h]; for (int i = 0; i < dist.Length; i++) dist[i] = float.MaxValue;
        for (int k = 0; k < m; k++)
        {
            int x0 = (int)sx[k], y0 = (int)sy[k];
            for (int yy = Math.Max(0, y0 - rad); yy <= Math.Min(h - 1, y0 + rad); yy++)
                for (int xx = Math.Max(0, x0 - rad); xx <= Math.Min(w - 1, x0 + rad); xx++)
                {
                    float dx = xx - x0, dy = yy - y0, d = (float)Math.Sqrt(dx * dx + dy * dy);
                    int i = yy * w + xx; if (d < dist[i]) dist[i] = d;
                }
        }
        for (int i = 0; i < w * h; i++)
        {
            if (!op[i] || dist[i] == float.MaxValue) continue;
            float a = LDRigHinge.Clamp01(t + .5f - dist[i]); if (a <= 0f) continue;
            o[4 * i] = (byte)(rgba[4 * i] + (lr - rgba[4 * i]) * a);
            o[4 * i + 1] = (byte)(rgba[4 * i + 1] + (lg - rgba[4 * i + 1]) * a);
            o[4 * i + 2] = (byte)(rgba[4 * i + 2] + (lb - rgba[4 * i + 2]) * a);
        }
        return o;
    }

    // 先を別の絵(手・足先・頭)にした時の、手前の部品の先の切り口: 薄く消えていく所を、手前の濃い所の色のまま不透明にした絵を返す(元の絵は変えない)。
    //   関節を曲げると手前の部品と先の絵が少しずれるので、薄い所の後ろに先の絵が無くなって背景が透けて見える。それを防ぐ。
    //   (wpx,wpy)・(epx,epy): 絵の上の、この関節と1つ手前の関節の位置(px、y 下向き。例: 手首と肘、足首と膝)。reachPx: 関節からこの距離の中だけを見る。
    public static byte[] FillEnd(byte[] rgba, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
    {
        var o = (byte[])rgba.Clone();
        float ax = wpx - epx, ay = wpy - epy, al = (float)Math.Sqrt(ax * ax + ay * ay);
        if (al < 1e-6f || reachPx <= 0f) return o;
        ax /= al; ay /= al;
        int x0 = Math.Max(0, (int)Math.Floor(wpx - 2f * reachPx)), x1 = Math.Min(w - 1, (int)Math.Ceiling(wpx + 2f * reachPx));
        int y0 = Math.Max(0, (int)Math.Floor(wpy - 2f * reachPx)), y1 = Math.Min(h - 1, (int)Math.Ceiling(wpy + 2f * reachPx));
        for (int y = y0; y <= y1; y++)
            for (int x = x0; x <= x1; x++)
            {
                int k = 4 * (y * w + x);
                if (rgba[k + 3] == 0 || rgba[k + 3] >= OpaqueByte) continue;
                float dx = x + .5f - wpx, dy = y + .5f - wpy, d = dx * ax + dy * ay;
                if (d < -reachPx || d > reachPx) continue;
                // 1つ手前の関節の方へ戻って、いちばん近い濃い画素を探す(その線の上に濃い所が無ければそのまま)
                for (float t = 1f; t <= reachPx; t += 1f)
                {
                    int qx = (int)Math.Floor(x + .5f - ax * t), qy = (int)Math.Floor(y + .5f - ay * t);
                    if (qx < 0 || qy < 0 || qx >= w || qy >= h) break;
                    int q = 4 * (qy * w + qx);
                    if (rgba[q + 3] >= OpaqueByte) { o[k] = rgba[q]; o[k + 1] = rgba[q + 1]; o[k + 2] = rgba[q + 2]; o[k + 3] = 255; break; }
                    if (rgba[q + 3] == 0) break;
                }
            }
        return o;
    }
    const byte OpaqueByte = 247;

    // 別の絵の先の部品(手など。付け根が手前の部品 = 前腕などの下へ入り込んでいる絵)から、基準姿勢で手前の部品に隠れている所と、
    // 関節より手前の側で横へはみ出している所(付け根の薄い端)を消した絵を返す(元の絵は変えない)。
    //   基準姿勢では見えていない所だけを消すので、基準姿勢の見た目はほぼ変わらない。関節を曲げた時に付け根の端が横へはみ出さない。
    //   tip: 先の絵(上の行から、RGBA)。先の絵の画素 (x,y)(画素の真ん中、y 下向き)の、手前の部品の絵の上の位置は (a*x+b*y+tx, c*x+d*y+ty)。
    //   part: 手前の部品の絵(上の行から、RGBA、元の絵)。(wpx,wpy)・(epx,epy): その絵の上の、この関節と1つ手前の関節(px)。reachPx: 関節からこの距離の中だけを見る。
    public static byte[] TrimTip(byte[] tip, int hw, int hh, float a, float b, float c, float d, float tx, float ty,
        byte[] part, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
    {
        var o = (byte[])tip.Clone();
        float ax = wpx - epx, ay = wpy - epy, al = (float)Math.Sqrt(ax * ax + ay * ay);
        if (al < 1e-6f) return o;
        ax /= al; ay /= al;
        for (int y = 0; y < hh; y++)
            for (int x = 0; x < hw; x++)
            {
                int k = 4 * (y * hw + x);
                if (tip[k + 3] == 0) continue;
                float px = a * (x + .5f) + b * (y + .5f) + tx, py = c * (x + .5f) + d * (y + .5f) + ty;
                float keep = 1f;
                int ix = (int)Math.Floor(px), iy = (int)Math.Floor(py);
                if (ix >= 0 && iy >= 0 && ix < w && iy < h)
                {
                    // 手前の部品に隠れている所(手前の部品がほぼ不透明)
                    float aa = part[4 * (iy * w + ix) + 3] / 255f;
                    keep = LDRigHinge.Clamp01((1f - aa) / HiddenMargin);
                }
                float dd = (px - wpx) * ax + (py - wpy) * ay;
                if (keep > 0f && dd < 0f && dd > -reachPx)
                {
                    // 関節より手前の側: 1つ手前の関節の方へたどって手前の部品に当たらなければ、横へはみ出した付け根の端
                    bool hit = false;
                    for (float t = 1f; t <= reachPx && !hit; t += 1f)
                    {
                        int qx = (int)Math.Floor(px - ax * t), qy = (int)Math.Floor(py - ay * t);
                        if (qx >= 0 && qy >= 0 && qx < w && qy < h && part[4 * (qy * w + qx) + 3] >= 128) hit = true;
                    }
                    if (!hit) keep = 0f;
                }
                if (keep < 1f) o[k + 3] = (byte)Math.Round(tip[k + 3] * keep);
            }
        return o;
    }
    // 手前の部品の濃さがこの割合(1 から引いた残り)より濃い所は、隠れているとみなす
    const float HiddenMargin = .03f;
}
