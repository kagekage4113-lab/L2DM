// 関節で絵の網目を曲げる共通の部品(肩・肘・手首・股関節・膝・足首・首・背骨のどれにも同じに使う)。
// Unity の型を使わない(Unity の無い所でも同じ計算を確かめられるように)。Python の写しは ld/rig/hinge.py。
// 座標は LDArmMeshMath と同じ「y が下向き」の平面(絵の座標)、角度はラジアン、正は画面で時計回り。
//
// 曲げ方は2つ(LDRigJoint):
//  (1) 突き合わせ(Make): 固い2つの部分を支点の二等分線で突き合わせる。肩・肘・手首・股関節・膝・足首に使う。
//   ・支点の基準姿勢の二等分線で、網目を親の側と子の側に分ける。それぞれは固く動く(骨の線を弓なりに曲げない)。
//       例: 肘は親 = 上腕、子 = 前腕。膝は親 = 腿、子 = すね。肩・股関節は親 = 体(動かない)、子 = 腕・脚。
//   ・二等分線の上の点は、曲げた後の二等分線の上へ移す。両側とも同じ点へ移るので網目は切れない(付け根が体から離れない)。
//     伸びる側(肘の外側): 元の線をまっすぐ伸ばして交わる所まで出し、角を丸める(「角の丸み」)。
//     縮む側(肘の内側): 太さを変えずに縁を二等分線で突き合わせる。縮める量は「押しつぶし」×横の位置まで。
//       それより深く曲げた分は固いまま重ね、片方を上に描く(V 字にたたむ。すき間を作らない)。
//   ・二等分線から離れるほど動きを減らし、「伸び縮みする長さ」より遠い所は元の絵のまま。
//  (2) しなり(MakeArc): 支点をはさむ長さの中だけを円弧に曲げる。角が出ない。首・背骨に使う。
//   ・円弧は両側の骨の線に接するので、その長さの外は (1) と同じく固く動き、骨の先の位置は骨を回した位置とぴったり同じ。
// 長さ(角の丸み・伸び縮みする長さ・しなりの長さ)はすべて、その関節の太さの半分(half)の倍で決める(絵柄・大きさによらない)。
using System;

// 1つの関節の、今の姿勢での値(毎フレーム作る)
public struct LDRigJoint
{
    // 縮める所は、この割合より強く縮めない(網目が折れ返らないよう、伸び縮みする長さをその所だけ長くする)
    const float MinSqueeze = .35f;
    // 角の丸みは、基準姿勢からこの角度(度)曲げるまでに少しずつ付ける(基準姿勢では絵のまま)
    const float RoundInDegrees = 20f;
    // 深く曲げた時の肉: ふくらみ始める曲げと全部ふくらむ曲げ(度)、関節から片側へ消えるまでの長さ(太さの半分の倍)
    const float FullFrom = 10f, FullTo = 130f, FullLength = 3f, FullInner = .3f;   // FullInner: 内側(折りたたむ側)のふくらみは、外側の何倍か
    // しなり: この角度(ラジアン)より小さい曲がりは、まっすぐとみなす
    const float ArcEps = 1e-4f;
    // しなり: 場所が無い時も、円の半径を太さの半分のこの倍より小さくしない(内側の縁が裏返らない)
    const float ArcTight = 1.1f;

    public float px, py, Ux, Uy, oUx, oUy, Fx, Fy, oFx, oFy, F1x, F1y, oF1x, oF1y;
    public float s0, c0, s1, c1, g, th2, R, T, L, squeeze;
    public bool convexOuter;
    public float fat, fatLen;   // 深く曲げた時に外側の肉をふくらませる量(今の姿勢での倍)と、それが消えるまでの長さ
    // しなり: 円弧にする長さの半分(0 なら突き合わせ)、基準と今の曲がり(ラジアン、外側が伸びる向きが正)
    public float arc, bend0, bend1;

    // 突き合わせの関節。(pivX,pivY): 支点、(ux,uy): 親の向き(支点から親の骨の元へ)、(fx,fy): 子の向き(支点から子の骨の先へ。どちらも基準姿勢)、
    // rot: 子の回転、round: 角の丸み、squeeze: 押しつぶし、len: 伸び縮みする長さ、hp: 関節の太さの半分、full: 深く曲げた時に外側の肉をふくらませる量(0 で無し)
    public static LDRigJoint Make(float pivX, float pivY, float ux, float uy, float fx, float fy, float rot, float round, float squeeze, float len, float hp, float full = 0f)
    {
        var j = new LDRigJoint();
        j.px = pivX; j.py = pivY; j.squeeze = Math.Max(squeeze, 0f); j.L = Math.Max(len, .2f) * hp;
        float ul = (float)Math.Sqrt(ux * ux + uy * uy), fl = (float)Math.Sqrt(fx * fx + fy * fy);
        j.Ux = ux / ul; j.Uy = uy / ul; j.Fx = fx / fl; j.Fy = fy / fl;
        // 親から子へ回る角度 a0(基準)と a(今)。曲げるほど小さい
        float a0 = LDRigHinge.Ang(j.Ux, j.Uy, j.Fx, j.Fy);
        float a = Math.Min(Math.Max(a0 + rot, LDRigHinge.Deg(10f)), LDRigHinge.Deg(350f));
        j.s0 = (float)Math.Sin(a0 * .5f); j.c0 = (float)Math.Cos(a0 * .5f); j.s1 = (float)Math.Sin(a * .5f); j.c1 = (float)Math.Cos(a * .5f);
        j.g = j.s0 / j.s1;
        // 外側への向き(親は U を -90 度、子は F を +90 度回した向き)
        j.oUx = j.Uy; j.oUy = -j.Ux; j.oFx = -j.Fy; j.oFy = j.Fx;
        float rot1 = a - a0, rc = (float)Math.Cos(rot1), rs = (float)Math.Sin(rot1);
        j.F1x = rc * j.Fx - rs * j.Fy; j.F1y = rs * j.Fx + rc * j.Fy; j.oF1x = -j.F1y; j.oF1y = j.F1x;
        // 角ができる側(180 度より小さく曲がった時は外側、反り返った時は内側)と、その丸め方
        j.convexOuter = a < (float)Math.PI;
        j.th2 = Math.Abs((float)Math.PI - a) * .5f; j.R = Math.Max(round, 0f) * LDRigHinge.Smooth(LDRigHinge.Clamp01(Math.Abs(rot1) / LDRigHinge.Deg(RoundInDegrees))); j.T = j.R * (float)Math.Tan(j.th2);
        if (full > 0f) { j.fat = full * LDRigHinge.Smooth(LDRigHinge.Clamp01((Math.Abs(rot1) - LDRigHinge.Deg(FullFrom)) / LDRigHinge.Deg(FullTo - FullFrom))); j.fatLen = FullLength * hp; }
        j.bend0 = (float)Math.PI - a0; j.bend1 = (float)Math.PI - a;
        return j;
    }

    // しなりの関節。arcLen: 円弧にする長さ(支点をはさんだ全体、hp の倍)。円弧の内側の縁が縮み過ぎない長さ(曲がりが大きい時)へは自動で伸ばす。
    // room: 自動で伸ばしてよい片側の長さ(px。隣の関節の円弧と重ならない所まで。裏返る短さになる時だけは越える)
    public static LDRigJoint MakeArc(float pivX, float pivY, float ux, float uy, float fx, float fy, float rot, float arcLen, float hp, float room = float.MaxValue)
    {
        var j = Make(pivX, pivY, ux, uy, fx, fy, rot, 0f, 0f, 0f, hp);
        float b = Math.Min(Math.Max(Math.Abs(j.bend0), Math.Abs(j.bend1)), LDRigHinge.Deg(150f));
        // 円の半径 = 片側の長さ / tan(曲がり/2)。太さの半分の 1/(1-MinSqueeze) 倍より小さくならないように伸ばし、場所が無くても ArcTight 倍は取る
        float need = (float)Math.Tan(b * .5f) * hp;
        j.arc = Math.Max(Math.Max(Math.Max(arcLen, .2f) * hp * .5f, Math.Min(need / (1f - MinSqueeze), room)), need * ArcTight);
        return j;
    }

    // 基準姿勢の点が子の側か(二等分線で分ける)
    public bool IsChild(float rx, float ry)
    {
        float bx = rx - px, by = ry - py;
        return bx * Fx + by * Fy > bx * Ux + by * Uy;
    }

    // 基準姿勢の点 (rx,ry) で親・子を決め、今の点 (x,y) を移す。子の側なら true
    //   ease: 伸び縮みの効き(1 = そのまま、0 = 骨と一緒に固く動くだけ)
    public bool Map(float rx, float ry, ref float x, ref float y, float ease = 1f)
    {
        // 動かし方は基準姿勢の点で決め、今の点(先の関節で動いた後)へ同じだけ足す(折り返した先が支点の近くへ来ても、その支点の動きを受けないように)
        float bx = rx - px, by = ry - py, qx = x - px, qy = y - py;
        bool child = bx * Fx + by * Fy > bx * Ux + by * Uy;
        float al = child ? bx * Fx + by * Fy : bx * Ux + by * Uy, sd = child ? bx * oFx + by * oFy : bx * oUx + by * oUy;
        float alq = child ? qx * Fx + qy * Fy : qx * Ux + qy * Uy, sdq = child ? qx * oFx + qy * oFy : qx * oUx + qy * oUy;
        if (arc > 0f)
        {
            float al2 = al, sd2 = sd; Bow(ref al2, ref sd2);
            if (ease < 1f) { al2 = al + (al2 - al) * ease; sd2 = sd + (sd2 - sd) * ease; }
            Put(child, alq + al2 - al, sdq + sd2 - sd, out x, out y);
            return child;
        }
        // 二等分線の上の同じ横位置の点まで(r: 二等分線に沿った支点からの距離、外側が正)と、そこからの距離 d
        float r = sd / s0, d = al + sd * c0 / s0, sf = sd;
        // 深く曲げた時の肉: 外側へふくらませ、内側も少し押し出す(関節から離れるほど消える)。角の丸みもこの太さに合わせて大きくなる
        if (fat > 0f) { sf = sd * (1f + ((sd > 0f) == convexOuter ? fat : fat * FullInner) * (1f - LDRigHinge.Smooth(LDRigHinge.Clamp01(d / fatLen)))); r = sf / s0; }
        float Dx = r * (-g * c1 + c0), Dy = r * (g * s1 - s0);
        // 縮む所は squeeze*|横の位置| まで突き合わせ、残りは重ねる
        if (Dx > 0f) { float cap = squeeze * Math.Abs(sf); if (Dx > cap) { Dy *= cap / Dx; Dx = cap; } }
        float len = L;
        if (Dx > 0f) len = Math.Max(L, Dx * 1.5f / (1f - MinSqueeze));   // smoothstep の傾き 1.5 を見込む
        float k = 1f - LDRigHinge.Smooth(LDRigHinge.Clamp01(d / len));
        float al1 = al + Dx * k, sd1 = sf + Dy * k;
        // 角を丸める: 角(二等分線の上)から T*|s| までを、両側の線に接する円へのせる(|s| に比べた大きさなので入れ子の円になる)
        float m = Math.Abs(sd1);
        if (T > 0f && m > 0f && (sd1 > 0f) == convexOuter)
        {
            float ac = -sd1 * c1 / s1, at = ac + T * m;
            if (al1 < at)
            {
                // 角より先へ重なる所(縮めきれない所)は円へのせず、角の点からそのままずらす(同じ点へ潰さない)
                float over = Math.Min(al1 - ac, 0f), alc = al1 - over;
                float rr = R * m, ph = Math.Min(1f, (at - alc) / Math.Max(at - ac, 1e-6f)) * th2;
                al1 = at - rr * (float)Math.Sin(ph) + over; m = m - rr + rr * (float)Math.Cos(ph); sd1 = sd1 > 0f ? m : -m;
            }
        }
        if (ease < 1f) { al1 = al + (al1 - al) * ease; sd1 = sd + (sd1 - sd) * ease; }
        al1 = alq + al1 - al; sd1 = sdq + sd1 - sd;
        Put(child, al1, sd1, out x, out y);
        return child;
    }

    // 縮み・伸びを付けずに、骨と一緒に固く動かす(別の骨の持ち物の点に使う)
    public void Rigid(bool child, ref float x, ref float y)
    {
        if (!child) return;
        float qx = x - px, qy = y - py;
        Put(true, qx * Fx + qy * Fy, qx * oFx + qy * oFy, out x, out y);
    }

    void Put(bool child, float al1, float sd1, out float x, out float y)
    {
        if (child) { x = px + al1 * F1x + sd1 * oF1x; y = py + al1 * F1y + sd1 * oF1y; }
        else { x = px + al1 * Ux + sd1 * oUx; y = py + al1 * Uy + sd1 * oUy; }
    }

    // しなり: 骨に沿った位置 al と横の位置 sd(外側が正)を、基準の円弧から今の円弧へ移す(どちらの側も同じ式。円弧の外はそのまま)
    void Bow(ref float al, ref float sd)
    {
        if (al >= arc) return;
        // 基準姿勢の円弧の上の割合 t(0 = 円弧の端、1 = 支点の真ん中)と、円弧の線からの横の位置 s
        float t, s;
        if (Math.Abs(bend0) < ArcEps) { t = (arc - al) / arc; s = sd; }
        else
        {
            // 円の中心は内側(曲がりが正の時)にある。円弧の端から骨に垂直な線の上
            float rho = arc / (float)Math.Tan(bend0 * .5f), sg = rho > 0f ? 1f : -1f;
            float dx = arc - al, dy = (sd + rho) * sg;
            float ph = (float)Math.Atan2(dx, dy); t = ph * sg / (bend0 * .5f);
            s = ((float)Math.Sqrt(dx * dx + dy * dy)) * sg - rho;
        }
        if (Math.Abs(bend1) < ArcEps) { al = arc - t * arc; sd = s; }
        else
        {
            float rho = arc / (float)Math.Tan(bend1 * .5f), ph = t * bend1 * .5f;
            al = arc - (rho + s) * (float)Math.Sin(ph); sd = (rho + s) * (float)Math.Cos(ph) - rho;
        }
    }
}

public static class LDRigHinge
{
    // 切り口が体から離れるか重なるかの見分けのなだらかさ(動く向きと切り口の向きの余弦)
    const float SeamAway = .3f;
    // 切り口を留めた時に、元の面積のこの割合より小さくなる三角形は「裏返りかけ」として避ける
    const float SeamMinArea = .05f;

    // 頂点ごとの部分(基準姿勢で決める): 0 = 1つ目の関節の親、k = k 番目の関節より先(先の関節を優先)。joints は元から先の順。
    public static int[] Pieces(float[] x, float[] y, LDRigJoint[] joints)
    {
        var p = new int[x.Length];
        for (int v = 0; v < x.Length; v++)
            for (int j = joints.Length - 1; j >= 0; j--) if (joints[j].IsChild(x[v], y[v])) { p[v] = j + 1; break; }
        return p;
    }

    // 三角形が部分の境目をまたぐか(またぐ三角形は、縮めきれずに重なる所で上に描く側の下に隠れるので、裏返っても見えない)
    public static bool Straddles(int[] pieces, int a, int b, int c) => pieces[a] != pieces[b] || pieces[a] != pieces[c];

    // 部分ごとの重なりの順 rank(大きいほど手前。null なら部分の番号 = 先ほど手前)で三角形を並べ替える。
    //   境目をまたぐ三角形はその間。同じ値は元の順のまま。縮めきれずに重なる所では手前の側が上に来て、境目をまたぐ三角形はその下に隠れる。
    public static int[] SortForDraw(int[] tris, int[] pieces, int[] rank = null)
    {
        int n = tris.Length / 3; var key = new int[n]; var idx = new int[n];
        for (int t = 0; t < n; t++)
        {
            idx[t] = t; int a = pieces[tris[3 * t]], b = pieces[tris[3 * t + 1]], c = pieces[tris[3 * t + 2]];
            key[t] = rank == null ? a + b + c : rank[a] + rank[b] + rank[c];
        }
        Array.Sort(idx, (a, b) => key[a] != key[b] ? key[a].CompareTo(key[b]) : a.CompareTo(b));
        var o = new int[tris.Length];
        for (int t = 0; t < n; t++) for (int k = 0; k < 3; k++) o[3 * t + k] = tris[3 * idx[t] + k];
        return o;
    }

    // 裏返った三角形の数と、元に比べた面積の比の最小(部分の境目をまたぐ三角形は数えない。pieces が null なら全部数える)
    public static int CountFlips(int[] tris, int[] pieces, float[] x0, float[] y0, float[] x, float[] y, out float min)
    {
        int bad = 0; min = float.PositiveInfinity;
        for (int t = 0; t + 2 < tris.Length; t += 3)
        {
            int a = tris[t], b = tris[t + 1], c = tris[t + 2];
            if (pieces != null && Straddles(pieces, a, b, c)) continue;
            float ar = (x[b] - x[a]) * (y[c] - y[a]) - (x[c] - x[a]) * (y[b] - y[a]);
            float a0 = (x0[b] - x0[a]) * (y0[c] - y0[a]) - (x0[c] - x0[a]) * (y0[b] - y0[a]);
            float r = ar / a0;
            if (!(r > 0f)) bad++;
            if (r < min) min = r;
        }
        return bad;
    }

    // 付け根の切り口(縫い目)の近くを、切り口が体から離れる向きに動く時だけ体に留める(基準姿勢の位置へ寄せて網目を伸ばす)。
    // 体の上へ重なる向きに動く時は留めない(留めると押し縮めて折れ返る)。
    // 大きく回すと留めた所の端で網目が裏返ることがあるので、その姿勢では裏返らない所まで留める強さを全体で弱める。
    //   seam・nx・ny: 頂点ごとの留める強さ(0〜1)と切り口の外向き(LDRigSeam.SeamWeights)
    public static void PinSeam(float[] x0, float[] y0, float[] ox, float[] oy, float[] seam, float[] nx, float[] ny, int[] tris, int[] pieces)
    {
        int n = x0.Length; var k = new float[n]; var dx = new float[n]; var dy = new float[n]; bool any = false;
        for (int i = 0; i < n; i++)
        {
            if (seam[i] <= 0f) continue;
            float ex = ox[i] - x0[i], ey = oy[i] - y0[i], dl = (float)Math.Sqrt(ex * ex + ey * ey);
            if (dl <= 1e-6f) continue;
            float c = (ex * nx[i] + ey * ny[i]) / dl;
            k[i] = seam[i] * Smooth(Clamp01((SeamAway - c) / (2f * SeamAway)));
            if (k[i] > 0f) { dx[i] = ex; dy[i] = ey; any = true; }
        }
        if (!any) return;
        float sc = 1f;
        if (tris != null)
        {
            int base0 = Flips(x0, y0, ox, oy, k, dx, dy, 0f, tris, pieces);
            if (Flips(x0, y0, ox, oy, k, dx, dy, 1f, tris, pieces) > base0)
            {
                float lo = 0f, hi = 1f;
                for (int it = 0; it < 7; it++) { float m = (lo + hi) * .5f; if (Flips(x0, y0, ox, oy, k, dx, dy, m, tris, pieces) > base0) hi = m; else lo = m; }
                sc = lo;
            }
        }
        LastSeamScale = sc;
        for (int i = 0; i < n; i++) if (k[i] > 0f) { ox[i] -= dx[i] * k[i] * sc; oy[i] -= dy[i] * k[i] * sc; }
    }
    // 最後の姿勢で、裏返りを避けるために切り口を留める強さを何倍にしたか(1 で弱めていない)
    public static float LastSeamScale = 1f;

    static int Flips(float[] x0, float[] y0, float[] ox, float[] oy, float[] k, float[] dx, float[] dy, float sc, int[] tris, int[] pieces)
    {
        int f = 0;
        for (int t = 0; t + 2 < tris.Length; t += 3)
        {
            int a = tris[t], b = tris[t + 1], c = tris[t + 2];
            if (k[a] <= 0f && k[b] <= 0f && k[c] <= 0f) continue;
            if (pieces != null && Straddles(pieces, a, b, c)) continue;
            float ax = ox[a] - dx[a] * k[a] * sc, ay = oy[a] - dy[a] * k[a] * sc;
            float bx = ox[b] - dx[b] * k[b] * sc, by = oy[b] - dy[b] * k[b] * sc;
            float cx = ox[c] - dx[c] * k[c] * sc, cy = oy[c] - dy[c] * k[c] * sc;
            float ar = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
            float a0 = (x0[b] - x0[a]) * (y0[c] - y0[a]) - (x0[c] - x0[a]) * (y0[b] - y0[a]);
            if (!(ar / a0 > SeamMinArea)) f++;   // 裏返る・ほぼつぶれる三角形を数える
        }
        return f;
    }

    // U から F へ回る角度(0〜2π、LDArmMeshMath と同じ回る向き)
    public static float Ang(float ax, float ay, float bx, float by)
    {
        double t = Math.Atan2(ax * by - ay * bx, ax * bx + ay * by);
        if (t < 0) t += 2 * Math.PI;
        return (float)t;
    }
    public static float Deg(float d) => d * (float)Math.PI / 180f;
    public static float Clamp01(float v) => v < 0f ? 0f : v > 1f ? 1f : v;
    public static float Smooth(float t) => t * t * (3f - 2f * t);
    public static void Rot(ref float x, ref float y, float cx, float cy, float a)
    {
        float c = (float)Math.Cos(a), s = (float)Math.Sin(a), dx = x - cx, dy = y - cy;
        x = cx + c * dx - s * dy; y = cy + s * dx + c * dy;
    }
}
