// 腕どうし・腕と手が重なった所の、輪郭線と接触影の計算(Unity に頼らない部分。LDArmOverlap が使う)。
//   ・線: 前腕の外側の縁(絵の線のある縁)を、下にある腕(自分の上腕・袖、または下に描く反対の腕)の上にだけ太らせる。
//     線は前腕の絵の縁に沿うだけで腕を横切らない。肘の奥(支点のそば)では細くなって消える。
//     肘を曲げて前腕の切り口(上腕との境目)が上腕の上に乗る所にも線を引く(まっすぐの時は下の絵が前腕の続きなので引かない)。
//   ・影: 前腕と手の形を少しずらしてぼかし、下にある腕の頂点の色を暗くする(体・背景・ほかの服は暗くしない)。
//     影の色は肘の内側の影(LDElbowProfile)と同じく、受ける絵の色から決める。
//   線の色と太さ、腕の太さは、それぞれの腕の絵から測る。キャラ専用の値は無い。
//   座標: 「共通の座標」はどの腕でも同じ平面(Unity では世界の x,y、確かめ用では絵の上の px)。向きの決まりは無い。
using System;
using System.Collections.Generic;

public static class LDArmOverlapMath
{
    // 設定(Inspector の値をそのまま渡す)
    public struct Settings
    {
        public float lineWidth;      // 線の太さ(絵の線の太さに掛ける倍率、0 で線を引かない)
        public float lineStrength;   // 線の濃さ(0〜1)
        public float shadowOwn;      // 前腕が自分の上腕・袖に落とす影の濃さ
        public float shadowOther;    // 前腕が下にある反対の腕に落とす影の濃さ
        public float shadowHand;     // 手が下にある腕(袖)に落とす影の濃さ
        public float offset;         // 影のずれ(腕の太さの半分に対する割合)
        public float soft;           // 影のぼかし(腕の太さの半分に対する割合)
        public float dirX, dirY;     // 影の落ちる向き(共通の座標、長さ 1)
        public float elbowFade;      // 肘の支点からこの長さ(腕の太さの半分の倍)までで線と影を消す
        public float lineGap;        // 線の下の絵が、前腕の続きからこの長さ(腕の太さの半分の倍)ずれたら線を濃く出す(0 でずれを見ない)
        public float cutLine;        // 前腕の切り口(上腕との境目)に引く線の濃さ(0 で引かない)
        public float cutWidth;       // 切り口の線の太さ(絵の線の太さに掛ける倍率)
    }

    // 腕ひとつ(LDArmMesh の網目)。Build で一度作り、姿勢ごとに Pose で共通の座標の頂点を入れる。
    public sealed class Arm
    {
        public int n; public float[] gx, gy; public int[] lowerTris, foreTris, pureForeTris; public int[] pieces;
        public byte[] alpha; public int w, h; public float halfPx;
        public float[] baseR, baseG, baseB;      // 頂点のあたりの絵の色(0〜1)
        public float[] darkR, darkG, darkB;      // 頂点のあたりの絵の、影の色の割合(影の色 ÷ 明るい所の色)。落ち影の色に使う
        // 前腕の縁(左右2本、肘から手首へ並ぶ)
        public int m; public int[] side; public float[] t;             // t: 肘の支点からの長さ(腕の太さの半分の倍)
        public int[] ca, cb, cc; public float[] l1, l2, l3;               // 縁の点を含む前腕の三角形と、その中の割合
        public byte lineR, lineG, lineB; public float lineWidthPx; public bool lineMeasured;
        // 前腕の切り口(前腕だけの三角形の外周のうち、上腕とまたぐ三角形に接する辺)をつないだ列。cutTri: 各辺の前腕側の三角形
        public int[][] cuts; public int[][] cutTri; public int cutPoints;
        // 姿勢ごと
        public float[] qx, qy; public float scale = 1f; public int order;
        public float[] ex, ey, enx, eny; public bool[] link;              // 縁の点(共通の座標)・外向き・次の点とつながるか
        Grid lowerGrid, allGrid;

        public void Pose(float[] x, float[] y, float pxToShared, int sortingOrder)
        {
            qx = x; qy = y; scale = pxToShared; order = sortingOrder; lowerGrid = null; allGrid = null;
            if (ex == null || ex.Length != m) { ex = new float[m]; ey = new float[m]; enx = new float[m]; eny = new float[m]; link = new bool[m]; }
            for (int k = 0; k < m; k++)
            {
                ex[k] = l1[k] * x[ca[k]] + l2[k] * x[cb[k]] + l3[k] * x[cc[k]];
                ey[k] = l1[k] * y[ca[k]] + l2[k] * y[cb[k]] + l3[k] * y[cc[k]];
            }
            // 外向き: 縁の向きに直角で、反対の縁から離れる向き
            for (int k = 0; k < m; k++)
            {
                int a = k > 0 && side[k - 1] == side[k] ? k - 1 : k, b = k + 1 < m && side[k + 1] == side[k] ? k + 1 : k;
                float tx = ex[b] - ex[a], ty = ey[b] - ey[a], tl = (float)Math.Sqrt(tx * tx + ty * ty);
                if (tl < 1e-9f) { enx[k] = 0f; eny[k] = 0f; continue; }
                float nx = -ty / tl, ny = tx / tl;
                int o = Opposite(k);
                if (o >= 0 && nx * (ex[k] - ex[o]) + ny * (ey[k] - ey[o]) < 0f) { nx = -nx; ny = -ny; }
                enx[k] = nx; eny[k] = ny;
                link[k] = k + 1 < m && side[k + 1] == side[k] && t[k + 1] - t[k] < GapT;
            }
        }
        float GapT => 3f * StepPx / Math.Max(1f, halfPx);
        public float StepPx = 3f;

        // 反対の縁で、肘からの長さがいちばん近い点
        int Opposite(int k)
        {
            int best = -1; float bd = float.MaxValue;
            for (int j = 0; j < m; j++) if (side[j] != side[k]) { float d = Math.Abs(t[j] - t[k]); if (d < bd) { bd = d; best = j; } }
            return best;
        }

        // 共通の座標の点に、この腕の絵がどれだけ濃く描かれているか(0〜1)。lowerOnly: 前腕より先に描く所だけ
        // 前腕より先に描く所の、共通の座標の点に描かれている絵の上の位置(px)。無ければ false
        public bool LowerUv(float x, float y, out float u, out float v)
        {
            var g = lowerGrid ?? (lowerGrid = new Grid(this, lowerTris));
            return g.Sample(x, y, out u, out v) > .5f;
        }

        // 前腕の三角形(A,B,C)を共通の座標の点まで延ばした時の、絵の上の位置(px)
        public bool ForeUv(int A, int B, int C, float x, float y, out float u, out float v)
        {
            float ax = qx[A], ay = qy[A], bx = qx[B], by = qy[B], cx = qx[C], cy = qy[C];
            float d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
            if (Math.Abs(d) < 1e-12f) { u = v = 0f; return false; }
            float u1 = ((bx - x) * (cy - y) - (cx - x) * (by - y)) / d, u2 = ((cx - x) * (ay - y) - (ax - x) * (cy - y)) / d, u3 = 1f - u1 - u2;
            u = u1 * gx[A] + u2 * gx[B] + u3 * gx[C]; v = u1 * gy[A] + u2 * gy[B] + u3 * gy[C]; return true;
        }

        public float Cover(float x, float y, bool lowerOnly)
        {
            var g = lowerOnly ? (lowerGrid ?? (lowerGrid = new Grid(this, lowerTris))) : (allGrid ?? (allGrid = new Grid(this, Concat(lowerTris, foreTris))));
            return g.Alpha(x, y);
        }

        // 前腕の形(縁より内側)を、外へ soft の幅でぼかした濃さ(0〜1)と、いちばん近い縁の点の肘からの長さ
        public float Field(float x, float y, float soft, out float tNear)
        {
            tNear = 0f; if (m == 0) return 0f;
            int best = -1; float bd = float.MaxValue;
            for (int k = 0; k < m; k++) { float dx = x - ex[k], dy = y - ey[k], d = dx * dx + dy * dy; if (d < bd) { bd = d; best = k; } }
            float d0 = (x - ex[best]) * enx[best] + (y - ey[best]) * eny[best];
            // 縁の端(肘・手首の側)より先は、縁の続きの向きへ出た分も外とみなす
            int a = best > 0 && side[best - 1] == side[best] ? best - 1 : -1, b = best + 1 < m && side[best + 1] == side[best] ? best + 1 : -1;
            if (a < 0 || b < 0)
            {
                int o = a < 0 ? b : a; if (o >= 0)
                {
                    float tx = ex[best] - ex[o], ty = ey[best] - ey[o], tl = (float)Math.Sqrt(tx * tx + ty * ty);
                    if (tl > 1e-9f) { float along = ((x - ex[best]) * tx + (y - ey[best]) * ty) / tl; if (along > d0) d0 = along; }
                }
            }
            tNear = t[best];
            // 縁から内側へ離れるほど薄くする(前腕の絵の隙間から、奥の濃い影が点で見えないように)
            if (d0 <= 0f) { float inner = Math.Max(soft, 2f * halfPx * scale * .15f); return Smooth(2f + d0 / inner); }
            if (soft <= 1e-9f) return 0f;
            return Smooth(1f - d0 / soft);
        }

        static int[] Concat(int[] a, int[] b) { var o = new int[a.Length + b.Length]; Array.Copy(a, o, a.Length); Array.Copy(b, 0, o, a.Length, b.Length); return o; }
    }

    // 手の絵(腕の網目とは別の絵)。toPx: 共通の座標 → 手の絵の画素(上の行から)の変換 [a b c; d e f]
    public sealed class Hand
    {
        public byte[] alpha; public int w, h; public float[] toPx = new float[6]; public float opacity = 1f; public int order; public Arm owner; public float pxToShared = 1f;
        public float Alpha(float x, float y)
        {
            float u = toPx[0] * x + toPx[1] * y + toPx[2], v = toPx[3] * x + toPx[4] * y + toPx[5];
            return Bilinear(alpha, w, h, u, v);
        }
        // ぼかした濃さ(半径 r の 9 点の平均。r は共通の座標)
        public float Blurred(float x, float y, float r)
        {
            if (r <= 1e-9f) return Alpha(x, y);
            float s = 0f; const float c = .70710678f;
            s += Alpha(x, y) * 2f;
            s += Alpha(x + r, y) + Alpha(x - r, y) + Alpha(x, y + r) + Alpha(x, y - r);
            s += Alpha(x + c * r, y + c * r) + Alpha(x - c * r, y + c * r) + Alpha(x + c * r, y - c * r) + Alpha(x - c * r, y - c * r);
            return s / 10f;
        }
    }

    // 三角形を引くための升目
    sealed class Grid
    {
        readonly Arm a; readonly int[] tris; readonly float x0, y0, cs; readonly int nx, ny; readonly List<int>[] cells;
        public Grid(Arm arm, int[] tr)
        {
            a = arm; tris = tr;
            float minx = float.MaxValue, miny = float.MaxValue, maxx = float.MinValue, maxy = float.MinValue;
            foreach (int v in tr) { if (a.qx[v] < minx) minx = a.qx[v]; if (a.qx[v] > maxx) maxx = a.qx[v]; if (a.qy[v] < miny) miny = a.qy[v]; if (a.qy[v] > maxy) maxy = a.qy[v]; }
            if (tr.Length == 0) { minx = miny = 0f; maxx = maxy = 1f; }
            cs = Math.Max(1e-6f, 16f * a.scale); x0 = minx; y0 = miny;
            nx = Math.Max(1, Math.Min(512, (int)((maxx - minx) / cs) + 1)); ny = Math.Max(1, Math.Min(512, (int)((maxy - miny) / cs) + 1));
            cells = new List<int>[nx * ny];
            for (int t = 0; t < tr.Length / 3; t++)
            {
                int A = tr[3 * t], B = tr[3 * t + 1], C = tr[3 * t + 2];
                float bx0 = Math.Min(a.qx[A], Math.Min(a.qx[B], a.qx[C])), bx1 = Math.Max(a.qx[A], Math.Max(a.qx[B], a.qx[C]));
                float by0 = Math.Min(a.qy[A], Math.Min(a.qy[B], a.qy[C])), by1 = Math.Max(a.qy[A], Math.Max(a.qy[B], a.qy[C]));
                int i0 = Cl((int)((bx0 - x0) / cs), nx), i1 = Cl((int)((bx1 - x0) / cs), nx), j0 = Cl((int)((by0 - y0) / cs), ny), j1 = Cl((int)((by1 - y0) / cs), ny);
                for (int j = j0; j <= j1; j++) for (int i = i0; i <= i1; i++) { var c = cells[j * nx + i] ?? (cells[j * nx + i] = new List<int>()); c.Add(t); }
            }
        }
        static int Cl(int v, int n) => v < 0 ? 0 : v >= n ? n - 1 : v;
        public float Alpha(float x, float y) => Sample(x, y, out _, out _);
        public float Sample(float x, float y, out float bu, out float bv)
        {
            bu = bv = 0f;
            int i = (int)Math.Floor((x - x0) / cs), j = (int)Math.Floor((y - y0) / cs);
            if (i < 0 || j < 0 || i >= nx || j >= ny) return 0f;
            var c = cells[j * nx + i]; if (c == null) return 0f;
            float best = 0f;
            foreach (int t in c)
            {
                int A = tris[3 * t], B = tris[3 * t + 1], C = tris[3 * t + 2];
                float ax = a.qx[A], ay = a.qy[A], bx = a.qx[B], by = a.qy[B], cx = a.qx[C], cy = a.qy[C];
                float d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay); if (Math.Abs(d) < 1e-12f) continue;
                float u1 = ((bx - x) * (cy - y) - (cx - x) * (by - y)) / d, u2 = ((cx - x) * (ay - y) - (ax - x) * (cy - y)) / d, u3 = 1f - u1 - u2;
                if (u1 < -1e-5f || u2 < -1e-5f || u3 < -1e-5f) continue;
                float px = u1 * a.gx[A] + u2 * a.gx[B] + u3 * a.gx[C], py = u1 * a.gy[A] + u2 * a.gy[B] + u3 * a.gy[C];
                float al = Bilinear(a.alpha, a.w, a.h, px, py); if (al > best) { best = al; bu = px; bv = py; }
            }
            return best;
        }
    }

    // ---------- 腕ごとに一度 ----------
    //   rgba: 腕の絵(上の行から)。gx,gy: 頂点の絵の上の位置(px)。tris: 描く順の三角形。pieces: 頂点の部分(LDArmHinge.Pieces、2 = 前腕)
    //   epx..wpy: 肘・手首の支点(絵の上の px)。halfPx: 肘の太さの半分(px)。baseR..: 頂点のあたりの色(LDArmDetail.Measure)
    public static Arm Build(byte[] rgba, int w, int h, float[] gx, float[] gy, int[] tris, int[] pieces,
        float epx, float epy, float wpx, float wpy, float halfPx, float[] baseR, float[] baseG, float[] baseB)
    {
        var a = new Arm { n = gx.Length, gx = gx, gy = gy, pieces = pieces, w = w, h = h, halfPx = Math.Max(1f, halfPx), baseR = baseR, baseG = baseG, baseB = baseB };
        a.alpha = new byte[w * h]; for (int i = 0; i < w * h; i++) a.alpha[i] = rgba[4 * i + 3];
        // 前腕より先に描く所(前腕の頂点を持たない三角形)と、前腕(前腕の頂点を持つ三角形。上腕との境をまたぐ物も)。描く順はそのまま
        var lo = new List<int>(); var fo = new List<int>(); var pf = new List<int>();
        for (int t = 0; t < tris.Length / 3; t++)
        {
            int A = tris[3 * t], B = tris[3 * t + 1], C = tris[3 * t + 2];
            bool any = pieces[A] == 2 || pieces[B] == 2 || pieces[C] == 2, all = pieces[A] == 2 && pieces[B] == 2 && pieces[C] == 2;
            var l = any ? fo : lo; l.Add(A); l.Add(B); l.Add(C);
            if (all) { pf.Add(A); pf.Add(B); pf.Add(C); }
        }
        a.lowerTris = lo.ToArray(); a.foreTris = fo.ToArray(); a.pureForeTris = pf.ToArray();
        // 前腕の三角形が覆う画素
        var cover = new int[w * h]; for (int i = 0; i < cover.Length; i++) cover[i] = -1;
        for (int t = 0; t < a.pureForeTris.Length / 3; t++)
        {
            int A = a.pureForeTris[3 * t], B = a.pureForeTris[3 * t + 1], C = a.pureForeTris[3 * t + 2];
            int x0 = Math.Max(0, (int)Math.Floor(Math.Min(gx[A], Math.Min(gx[B], gx[C])))), x1 = Math.Min(w - 1, (int)Math.Ceiling(Math.Max(gx[A], Math.Max(gx[B], gx[C]))));
            int y0 = Math.Max(0, (int)Math.Floor(Math.Min(gy[A], Math.Min(gy[B], gy[C])))), y1 = Math.Min(h - 1, (int)Math.Ceiling(Math.Max(gy[A], Math.Max(gy[B], gy[C]))));
            for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++)
                if (Bary(gx[A], gy[A], gx[B], gy[B], gx[C], gy[C], x + .5f, y + .5f, out _, out _, out _)) cover[y * w + x] = t;
        }
        // 縁: 肘から手首へ一定の間隔で、前腕の向きに直角に外へ探す
        float Fx = wpx - epx, Fy = wpy - epy, fl = (float)Math.Sqrt(Fx * Fx + Fy * Fy); if (fl < 1e-6f) fl = 1f; Fx /= fl; Fy /= fl;
        float Nx = -Fy, Ny = Fx, ds = Clamp(a.halfPx / 12f, 2f, 4f); a.StepPx = ds;
        var S = new List<int>(); var T = new List<float>(); var CA = new List<int>(); var CB = new List<int>(); var CC = new List<int>(); var L1 = new List<float>(); var L2 = new List<float>(); var L3 = new List<float>();
        var runs = new List<int>(); double sr = 0, sg = 0, sb = 0; int sn = 0, tried = 0;
        float reach = 3f * a.halfPx, tMax = fl + 2f * a.halfPx;
        for (int s = 0; s < 2; s++)
        {
            float sx = s == 0 ? Nx : -Nx, sy = s == 0 ? Ny : -Ny;
            for (float tt = ds; tt <= tMax; tt += ds)
            {
                float bx = epx + Fx * tt, by = epy + Fy * tt;
                float last = -1f; int gap = 0; bool seen = false;
                for (float r = 0f; r <= reach; r += .5f)
                {
                    int x = (int)Math.Floor(bx + sx * r), y = (int)Math.Floor(by + sy * r);
                    if (x < 0 || y < 0 || x >= w || y >= h) break;
                    if (a.alpha[y * w + x] >= 128) { last = r; seen = true; gap = 0; }
                    else if (seen && ++gap >= 6) break;
                }
                if (last < 0f) continue;
                float px = bx + sx * last, py = by + sy * last;
                int ix = (int)Math.Floor(px), iy = (int)Math.Floor(py);
                if (ix < 0 || iy < 0 || ix >= w || iy >= h || cover[iy * w + ix] < 0) continue;   // 縁が前腕のものでない(肘のそばの上腕など)
                // 少し内側の点を、前腕の三角形の中の割合で覚える
                float qx = px - sx * .75f, qy = py - sy * .75f; int ti = cover[Math.Max(0, Math.Min(h - 1, (int)Math.Floor(qy))) * w + Math.Max(0, Math.Min(w - 1, (int)Math.Floor(qx)))];
                if (ti < 0) ti = cover[iy * w + ix];
                int A = a.pureForeTris[3 * ti], B = a.pureForeTris[3 * ti + 1], C = a.pureForeTris[3 * ti + 2];
                Bary(gx[A], gy[A], gx[B], gy[B], gx[C], gy[C], px, py, out float u1, out float u2, out float u3);
                S.Add(s); T.Add(tt / a.halfPx); CA.Add(A); CB.Add(B); CC.Add(C); L1.Add(u1); L2.Add(u2); L3.Add(u3);
                // 絵の線: 縁から内へ、奥の色より暗い所が続く長さと色
                tried++;
                float refL = 0f; int refN = 0; var col = new float[16 * 3]; var lum = new float[16];
                for (int d = 0; d < 16; d++)
                {
                    int x = (int)Math.Floor(px - sx * d), y = (int)Math.Floor(py - sy * d);
                    if (x < 0 || y < 0 || x >= w || y >= h || rgba[4 * (y * w + x) + 3] < 128) { lum[d] = -1f; continue; }
                    int k = 4 * (y * w + x); col[3 * d] = rgba[k]; col[3 * d + 1] = rgba[k + 1]; col[3 * d + 2] = rgba[k + 2];
                    lum[d] = .299f * rgba[k] + .587f * rgba[k + 1] + .114f * rgba[k + 2];
                    if (d >= 7 && d < 14) { refL += lum[d]; refN++; }
                }
                if (refN == 0) continue; refL /= refN;
                int run = 0;
                for (int d = 0; d < 7; d++) { if (lum[d] < 0f || lum[d] >= refL * .88f) break; run++; sr += col[3 * d]; sg += col[3 * d + 1]; sb += col[3 * d + 2]; sn++; }
                if (run > 0) runs.Add(run);
            }
        }
        a.m = S.Count; a.side = S.ToArray(); a.t = T.ToArray(); a.ca = CA.ToArray(); a.cb = CB.ToArray(); a.cc = CC.ToArray(); a.l1 = L1.ToArray(); a.l2 = L2.ToArray(); a.l3 = L3.ToArray();
        if (runs.Count >= Math.Max(4, tried / 4) && sn > 0)
        {
            runs.Sort(); a.lineWidthPx = Math.Max(1f, runs[runs.Count / 2]);
            a.lineR = (byte)(sr / sn); a.lineG = (byte)(sg / sn); a.lineB = (byte)(sb / sn); a.lineMeasured = true;
        }
        else
        {
            // 縁に線の無い絵: 前腕の色を暗くした色で、細い線
            double r = 0, g = 0, b = 0; int c = 0;
            for (int i = 0; i < w * h; i++) if (cover[i] >= 0 && rgba[4 * i + 3] >= 128) { r += rgba[4 * i]; g += rgba[4 * i + 1]; b += rgba[4 * i + 2]; c++; }
            if (c == 0) c = 1;
            a.lineR = (byte)(r / c * .45); a.lineG = (byte)(g / c * .45); a.lineB = (byte)(b / c * .45);
            a.lineWidthPx = Math.Max(1f, a.halfPx * .03f); a.lineMeasured = false;
        }
        BuildCuts(a, tris);
        MeasureDark(a, rgba);
        return a;
    }

    static long Key(int p, int q) => p < q ? ((long)p << 32) | (uint)q : ((long)q << 32) | (uint)p;

    // 前腕の切り口: 前腕だけの三角形の外周の辺のうち、ほかの三角形(上腕とまたぐ物)にも接し、絵の描かれている所の辺をつなぐ
    static void BuildCuts(Arm a, int[] tris)
    {
        var all = new Dictionary<long, int>(); var pure = new Dictionary<long, int>(); var pureTri = new Dictionary<long, int>();
        for (int t = 0; t < tris.Length / 3; t++) for (int e = 0; e < 3; e++) { long k = Key(tris[3 * t + e], tris[3 * t + (e + 1) % 3]); all.TryGetValue(k, out int c); all[k] = c + 1; }
        for (int t = 0; t < a.pureForeTris.Length / 3; t++) for (int e = 0; e < 3; e++)
        { long k = Key(a.pureForeTris[3 * t + e], a.pureForeTris[3 * t + (e + 1) % 3]); pure.TryGetValue(k, out int c); pure[k] = c + 1; pureTri[k] = t; }
        var adj = new Dictionary<int, List<int>>();
        foreach (var kv in pure)
        {
            if (kv.Value != 1 || !all.TryGetValue(kv.Key, out int c) || c < 2) continue;
            int p = (int)(kv.Key >> 32), q = (int)(kv.Key & 0xffffffff);
            float mx = .5f * (a.gx[p] + a.gx[q]), my = .5f * (a.gy[p] + a.gy[q]);
            if (Bilinear(a.alpha, a.w, a.h, mx, my) < .25f) continue;
            if (!adj.TryGetValue(p, out var lp)) adj[p] = lp = new List<int>(); lp.Add(q);
            if (!adj.TryGetValue(q, out var lq)) adj[q] = lq = new List<int>(); lq.Add(p);
        }
        var used = new HashSet<long>(); var chains = new List<int[]>(); var ctri = new List<int[]>();
        // 端(つながる辺が1本)から先に、次に輪になった物
        foreach (bool ends in new[] { true, false })
            foreach (var kv in adj)
            {
                if (ends && kv.Value.Count != 1) continue;
                foreach (int first in kv.Value)
                {
                    if (used.Contains(Key(kv.Key, first))) continue;
                    var ch = new List<int> { kv.Key }; var tl = new List<int>(); int cur = kv.Key, nxt = first;
                    while (true)
                    {
                        long k = Key(cur, nxt); if (used.Contains(k)) break; used.Add(k); ch.Add(nxt); tl.Add(pureTri[k]);
                        int go = -1; foreach (int w in adj[nxt]) if (!used.Contains(Key(nxt, w))) { go = w; break; }
                        if (go < 0) break; cur = nxt; nxt = go;
                    }
                    if (ch.Count >= 3) { chains.Add(ch.ToArray()); ctri.Add(tl.ToArray()); }
                }
            }
        a.cuts = chains.ToArray(); a.cutTri = ctri.ToArray(); a.cutPoints = 0; foreach (var c in a.cuts) a.cutPoints += c.Length;
    }

    // 頂点のあたりの、絵の中の影の色の割合(暗い方 12〜30% の色 ÷ 明るい方 55〜85% の色)。線の色と透けた所は使わない。
    //   白い袖なら袖の影の色、肌なら肌の影の色になる(受ける絵ごとに違う色の影になる)。描き分けの無い絵は 0.8 にする。
    static void MeasureDark(Arm a, byte[] rgba)
    {
        int w = a.w, h = a.h; int cs = Math.Max(4, (int)(a.halfPx * .5f)), nx = (w + cs - 1) / cs, ny = (h + cs - 1) / cs;
        var cr = new float[nx * ny]; var cg = new float[nx * ny]; var cb = new float[nx * ny];
        var lums = new List<int>(); var keys = new List<long>();
        for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++)
        {
            keys.Clear();
            int x0 = Math.Max(0, (i - 1) * cs), x1 = Math.Min(w, (i + 2) * cs), y0 = Math.Max(0, (j - 1) * cs), y1 = Math.Min(h, (j + 2) * cs);
            for (int y = y0; y < y1; y += 1) for (int x = x0; x < x1; x += 1)
            {
                int k = 4 * (y * w + x); if (rgba[k + 3] < 220) continue;
                int l = (299 * rgba[k] + 587 * rgba[k + 1] + 114 * rgba[k + 2]) / 1000;
                keys.Add(((long)l << 32) | (uint)(y * w + x));
            }
            float rr = .8f, rg = .8f, rb = .8f;
            if (keys.Count >= 16)
            {
                keys.Sort(); int c = keys.Count;
                // 線の色(いちばん暗い所)を避けるため、暗い方は 12〜30%
                double dr = 0, dg = 0, db = 0, lr = 0, lg = 0, lb = 0; int dn = 0, ln = 0;
                for (int q = (int)(c * .12f); q < (int)(c * .30f); q++) { int k = 4 * (int)(keys[q] & 0xffffffff); dr += rgba[k]; dg += rgba[k + 1]; db += rgba[k + 2]; dn++; }
                for (int q = (int)(c * .55f); q < (int)(c * .85f); q++) { int k = 4 * (int)(keys[q] & 0xffffffff); lr += rgba[k]; lg += rgba[k + 1]; lb += rgba[k + 2]; ln++; }
                if (dn > 0 && ln > 0 && lr > 0 && lg > 0 && lb > 0)
                {
                    rr = (float)(dr / dn / (lr / ln)); rg = (float)(dg / dn / (lg / ln)); rb = (float)(db / dn / (lb / ln));
                    float mx = Math.Max(rr, Math.Max(rg, rb));
                    if (mx > .92f) { float k2 = .8f / mx; rr *= k2; rg *= k2; rb *= k2; }   // ほとんど描き分けが無い
                }
            }
            cr[j * nx + i] = Clamp(rr, .45f, .95f); cg[j * nx + i] = Clamp(rg, .45f, .95f); cb[j * nx + i] = Clamp(rb, .45f, .95f);
        }
        a.darkR = new float[a.n]; a.darkG = new float[a.n]; a.darkB = new float[a.n];
        for (int v = 0; v < a.n; v++)
        {
            int i = Math.Max(0, Math.Min(nx - 1, (int)(a.gx[v] / cs))), j = Math.Max(0, Math.Min(ny - 1, (int)(a.gy[v] / cs)));
            a.darkR[v] = cr[j * nx + i]; a.darkG[v] = cg[j * nx + i]; a.darkB[v] = cb[j * nx + i];
        }
    }

    // ---------- 姿勢ごと ----------
    // 受ける腕の頂点ごとの影の強さ(0〜1)を shade[腕][頂点] に、線の帯を ribbon に返す。
    //   arms: Pose 済みの腕。hands: 見えている手の絵(opacity が濃さ)。
    //   帯は、腕ごとに「前腕より先に描く所 → 帯 → 前腕」の順に描く(帯の頂点は共通の座標、色は線の色と濃さ)。
    public sealed class Ribbon { public List<float> x = new List<float>(), y = new List<float>(); public List<byte> a = new List<byte>(); public List<int> tris = new List<int>(), topTris = new List<int>(); public byte r, g, b; }

    // 線の下の絵(自分の上腕の側)が、前腕を延ばした所の絵からどれだけずれているかで線の濃さを決める(まっすぐの時は 0)
    static float GapFade(Arm C, int A, int B, int Cc, float x, float y, float lineGap)
    {
        if (lineGap <= 0f) return 1f;
        if (!C.LowerUv(x, y, out float lu, out float lv) || !C.ForeUv(A, B, Cc, x, y, out float fu, out float fv)) return 1f;
        float du = lu - fu, dv = lv - fv, g = (float)Math.Sqrt(du * du + dv * dv) / C.halfPx;
        return Smooth((g - .25f * lineGap) / (.75f * lineGap));
    }

    public static void Evaluate(Arm[] arms, Hand[] hands, Settings s, float[][] shade, Ribbon[] ribbon)
    {
        for (int i = 0; i < arms.Length; i++)
        {
            var R = arms[i]; var sh = shade[i]; Array.Clear(sh, 0, sh.Length);
            if (R.qx == null) continue;
            for (int c = 0; c < arms.Length; c++)
            {
                var C = arms[c]; if (C.qx == null || C.m == 0) continue;
                bool own = c == i; if (!own && C.order <= R.order) continue;
                float str = own ? s.shadowOwn : s.shadowOther; if (str <= 0f) continue;
                float off = s.offset * C.halfPx * C.scale, soft = Math.Max(1e-6f, s.soft * C.halfPx * C.scale);
                float bx0 = float.MaxValue, by0 = float.MaxValue, bx1 = float.MinValue, by1 = float.MinValue;
                for (int k = 0; k < C.m; k++) { bx0 = Math.Min(bx0, C.ex[k]); bx1 = Math.Max(bx1, C.ex[k]); by0 = Math.Min(by0, C.ey[k]); by1 = Math.Max(by1, C.ey[k]); }
                float pad = off + soft; bx0 -= pad; by0 -= pad; bx1 += pad; by1 += pad;
                for (int v = 0; v < R.n; v++)
                {
                    if (own && R.pieces[v] == 2) continue;
                    float x = R.qx[v] - s.dirX * off, y = R.qy[v] - s.dirY * off;
                    if (x < bx0 || x > bx1 || y < by0 || y > by1) continue;
                    float f = C.Field(x, y, soft, out float tn); if (f <= 0f) continue;
                    float amt = str * f * ElbowFade(tn, s.elbowFade);
                    if (amt > sh[v]) sh[v] = amt;
                }
            }
            if (hands != null && s.shadowHand > 0f)
                foreach (var H in hands)
                {
                    if (H == null || H.opacity <= 0f || H.owner == R || H.order <= R.order) continue;
                    float hp = (H.owner != null ? H.owner.halfPx * H.owner.scale : 20f * H.pxToShared);
                    float off = s.offset * hp, soft = Math.Max(0f, s.soft * hp);
                    for (int v = 0; v < R.n; v++)
                    {
                        float f = H.Blurred(R.qx[v] - s.dirX * off, R.qy[v] - s.dirY * off, soft * .5f); if (f <= 0f) continue;
                        float amt = s.shadowHand * H.opacity * f; if (amt > sh[v]) sh[v] = amt;
                    }
                }
        }
        // 線の帯
        for (int i = 0; i < arms.Length; i++)
        {
            var C = arms[i]; var rb = ribbon[i]; rb.x.Clear(); rb.y.Clear(); rb.a.Clear(); rb.tris.Clear(); rb.topTris.Clear();
            rb.r = C.lineR; rb.g = C.lineG; rb.b = C.lineB;
            if (C.qx == null || C.m == 0 || s.lineWidth <= 0f || s.lineStrength <= 0f) continue;
            float tuck = .5f * C.scale, fringe = .75f * C.scale;
            int prev = -1;
            for (int k = 0; k < C.m; k++)
            {
                // 肘の奥で消すのは、下の絵のずれを見ない時(lineGap 0)だけ。見る時は、ずれが小さい所(まっすぐに近い所)で自然に消える
                float fade = s.lineGap > 0f ? 1f : ElbowFade(C.t[k], s.elbowFade);
                float wv = C.lineWidthPx * s.lineWidth * C.scale * (.35f + .65f * fade);
                float sx = C.ex[k] + C.enx[k] * wv * .5f, sy = C.ey[k] + C.eny[k] * wv * .5f;
                float cov = 0f;
                for (int j = 0; j < arms.Length; j++)
                {
                    var R = arms[j]; if (R.qx == null) continue;
                    if (j == i) { float cv = R.Cover(sx, sy, true); if (cv > 0f) cov = Math.Max(cov, cv * GapFade(C, C.ca[k], C.cb[k], C.cc[k], sx, sy, s.lineGap)); }
                    else if (R.order < C.order) cov = Math.Max(cov, R.Cover(sx, sy, false));
                }
                // 自分の手の上には引かない(手は腕より先に描くので、帯が手に乗ってしまう)
                if (hands != null) foreach (var H in hands) if (H != null && H.owner == C && H.opacity > 0f) cov *= 1f - H.opacity * H.Alpha(sx, sy);
                float al = Clamp01(s.lineStrength * fade * cov);
                int b = rb.x.Count;
                rb.x.Add(C.ex[k] - C.enx[k] * tuck); rb.y.Add(C.ey[k] - C.eny[k] * tuck); rb.a.Add((byte)Math.Round(255f * al));
                rb.x.Add(C.ex[k] + C.enx[k] * wv); rb.y.Add(C.ey[k] + C.eny[k] * wv); rb.a.Add((byte)Math.Round(255f * al));
                rb.x.Add(C.ex[k] + C.enx[k] * (wv + fringe)); rb.y.Add(C.ey[k] + C.eny[k] * (wv + fringe)); rb.a.Add(0);
                if (prev >= 0 && C.link[k - 1])
                {
                    int p = prev;
                    rb.tris.Add(p); rb.tris.Add(p + 1); rb.tris.Add(b); rb.tris.Add(b); rb.tris.Add(p + 1); rb.tris.Add(b + 1);
                    rb.tris.Add(p + 1); rb.tris.Add(p + 2); rb.tris.Add(b + 1); rb.tris.Add(b + 1); rb.tris.Add(p + 2); rb.tris.Add(b + 2);
                }
                prev = b;
            }
            // 前腕の切り口の線(前腕の後に描き、ギザギザの切り口を覆う)
            if (C.cuts == null || s.cutLine <= 0f || s.cutWidth <= 0f) continue;
            float hw = .5f * C.lineWidthPx * s.cutWidth * C.scale, fr = .6f * C.scale;
            for (int ci = 0; ci < C.cuts.Length; ci++)
            {
                var ch = C.cuts[ci]; var tt = C.cutTri[ci]; int L = ch.Length, b0 = rb.x.Count;
                var PX = new float[L]; var PY = new float[L]; var NX = new float[L]; var NY = new float[L]; var CV = new float[L]; var CR = new float[L];
                for (int q = 0; q < L; q++)
                {
                    float px = 0f, py = 0f; int cnt = 0;
                    for (int z = Math.Max(0, q - 2); z <= Math.Min(L - 1, q + 2); z++) { px += C.qx[ch[z]]; py += C.qy[ch[z]]; cnt++; }
                    px /= cnt; py /= cnt;
                    int qa = Math.Max(0, q - 1), qb = Math.Min(L - 1, q + 1);
                    float tx = C.qx[ch[qb]] - C.qx[ch[qa]], ty = C.qy[ch[qb]] - C.qy[ch[qa]], tl = (float)Math.Sqrt(tx * tx + ty * ty);
                    float nx = tl > 1e-9f ? -ty / tl : 0f, ny = tl > 1e-9f ? tx / tl : 0f;
                    int e = Math.Min(q, L - 2), T = tt[e];
                    int A = C.pureForeTris[3 * T], B = C.pureForeTris[3 * T + 1], Cc = C.pureForeTris[3 * T + 2];
                    float cx = (C.qx[A] + C.qx[B] + C.qx[Cc]) / 3f, cy = (C.qy[A] + C.qy[B] + C.qy[Cc]) / 3f;
                    if (nx * (px - cx) + ny * (py - cy) < 0f) { nx = -nx; ny = -ny; }
                    float ox = px + nx * 2f * hw, oy = py + ny * 2f * hw;
                    float cov = 0f, cv = C.Cover(ox, oy, true);
                    if (cv > 0f) cov = cv * GapFade(C, A, B, Cc, ox, oy, s.lineGap);
                    float raw = cv;
                    for (int j = 0; j < arms.Length; j++) { var R = arms[j]; if (j != i && R.qx != null && R.order < C.order) { float o2 = R.Cover(ox, oy, false); cov = Math.Max(cov, o2); raw = Math.Max(raw, o2); } }
                    CR[q] = raw; PX[q] = px; PY[q] = py; NX[q] = nx; NY[q] = ny; CV[q] = cov;
                }
                // 濃さを列に沿ってならし、筆で抜いたように細く薄く終える
                const int Rw = 4;
                for (int q = 0; q < L; q++)
                {
                    float sum = 0f, wsum = 0f;
                    for (int z = Math.Max(0, q - Rw); z <= Math.Min(L - 1, q + Rw); z++) { float wt = Rw + 1 - Math.Abs(z - q); sum += CV[z] * wt; wsum += wt; }
                    float cov = sum / wsum * CR[q];   // 下に絵の無い所には出さない
                    float af = Clamp01(s.cutLine * s.lineStrength * cov), h = hw * (.3f + .7f * Clamp01(cov));
                    byte al = (byte)Math.Round(255f * af); float px = PX[q], py = PY[q], nx = NX[q], ny = NY[q];
                    rb.x.Add(px - nx * (h + fr)); rb.y.Add(py - ny * (h + fr)); rb.a.Add(0);
                    rb.x.Add(px - nx * h); rb.y.Add(py - ny * h); rb.a.Add(al);
                    rb.x.Add(px + nx * h); rb.y.Add(py + ny * h); rb.a.Add(al);
                    rb.x.Add(px + nx * (h + fr)); rb.y.Add(py + ny * (h + fr)); rb.a.Add(0);
                    if (q > 0)
                    {
                        int p0 = b0 + 4 * (q - 1), p1 = b0 + 4 * q;
                        for (int z = 0; z < 3; z++) { rb.topTris.Add(p0 + z); rb.topTris.Add(p0 + z + 1); rb.topTris.Add(p1 + z); rb.topTris.Add(p1 + z); rb.topTris.Add(p0 + z + 1); rb.topTris.Add(p1 + z + 1); }
                    }
                }
            }
        }
    }

    // 肘の奥で消す割合: 肘の支点から fade の 3 割までは 0、fade で 1
    public static float ElbowFade(float t, float fade) { if (fade <= 1e-6f) return 1f; return Smooth((t - .3f * fade) / (.7f * fade)); }

    // 影の強さ c(0〜1)から頂点の色に掛ける割合。c = 1 で、その所の絵の影の色の割合(dark)。
    public static float DarkMul(float c, float dark) => 1f - Clamp01(c) * (1f - dark);

    // ---------- 小さな道具 ----------
    public static float Bilinear(byte[] al, int w, int h, float x, float y)
    {
        float fx = x - .5f, fy = y - .5f; int x0 = (int)Math.Floor(fx), y0 = (int)Math.Floor(fy); float ax = fx - x0, ay = fy - y0;
        float s = 0f;
        for (int dy = 0; dy < 2; dy++) for (int dx = 0; dx < 2; dx++)
        {
            int xx = x0 + dx, yy = y0 + dy; if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue;
            s += al[yy * w + xx] * (dx == 1 ? ax : 1f - ax) * (dy == 1 ? ay : 1f - ay);
        }
        return s / 255f;
    }
    static bool Bary(float ax, float ay, float bx, float by, float cx, float cy, float x, float y, out float u1, out float u2, out float u3)
    {
        float d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
        if (Math.Abs(d) < 1e-12f) { u1 = 1f; u2 = u3 = 0f; return false; }
        u1 = ((bx - x) * (cy - y) - (cx - x) * (by - y)) / d; u2 = ((cx - x) * (ay - y) - (ax - x) * (cy - y)) / d; u3 = 1f - u1 - u2;
        return u1 >= -1e-5f && u2 >= -1e-5f && u3 >= -1e-5f;
    }
    static float Clamp(float v, float a, float b) => v < a ? a : v > b ? b : v;
    static float Clamp01(float v) => v < 0f ? 0f : v > 1f ? 1f : v;
    static float Smooth(float v) { v = Clamp01(v); return v * v * (3f - 2f * v); }
}
