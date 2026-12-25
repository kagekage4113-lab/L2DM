// 腕の網目(LDArmMesh)を、肘と肩と手首で「固い2つの部分を突き合わせて」曲げる計算。
// 曲げ方そのものは、どの関節にも使う共通の部品(LDRigHinge.cs の LDRigJoint・LDRigHinge、切り口は LDRigSeam)にあり、
// ここには腕だけの決まり(肩・肘・手首の順、角の丸み、体の前へ出す時に上腕を短く見せる奥行き)を置く。見た目は分ける前と同じ。
// Unity の型を使わない(Unity の無い所でも同じ計算を確かめられるように)。
// 座標は LDArmMeshMath と同じ「y が下向き」の平面、角度はラジアン(回る向きも LDArmMeshMath.Deform と同じ)。
//   肘: 親 = 上腕、子 = 前腕。肩: 親 = 体(動かない)、子 = 腕。手首: 親 = 前腕、子 = 手。深く曲げた分は子の側(前腕・腕)を上に描く。
using System;

public static class LDArmHinge
{
    // 肩の伸びる側の角の丸み(肩は丸いので肘より大きく)
    const float ShoulderRound = 1f;
    // 手首の外側の角の丸み(丸めると手の付け根の角から前腕がはみ出すので付けない)
    const float WristRound = 0f;

    // x0,y0: 基準姿勢の頂点。ww,th: 手首の回転(LDArmMeshMath.Deform と同じ、ww は null 可)。
    // (bdx,bdy): 肩で体へつながる向き。halfWidth: 肘の太さの半分。u: 肩の回転、f: 肘の回転。
    // corner: 肘の角の丸み(0 で角が立つ。外側の線の横の位置に比べた丸める半径)
    // squeeze: 内側の押しつぶし(縮む側を横の位置の何倍まで縮めて突き合わせるか。0 で固いまま重ね、子の側を上に描く)
    // bendLen: 肘で伸び縮みする長さ、pinLen: 肩で伸び縮みする長さ(halfWidth の倍。pinLen が 0 なら付け根も腕と一緒に回す)
    public static void Pose(float[] x0, float[] y0, float[] ww,
        float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy, float halfWidth,
        float u, float f, float th, float corner, float squeeze, float bendLen, float pinLen, float[] ox, float[] oy, float[] seam = null, float[] seamNx = null, float[] seamNy = null, int[] tris = null, int[] pieces = null,
        float wristLen = 0f, float hx = float.NaN, float hy = float.NaN, float upperScale = 1f)
    {
        float hp = Math.Max(halfWidth, 1e-4f);
        if (float.IsNaN(hx) || float.IsNaN(hy)) { hx = wx + (wx - ex); hy = wy + (wy - ey); }
        // 奥行き(upperScale < 1): 腕を手前へ出したと見て、基準姿勢の絵のうち上腕を肩から伸びる向きに縮め(肘より先はその分ずらし)、
        //   縮めた形を元の絵の代わりに曲げる(縮めてから曲げるので、肘・肩の突き合わせの形はそのまま保たれる)。
        //   上腕は肩の境目(二等分線)と肘の境目の間で、境目からの割合で縮める(境目を越えて親子が入れ替わらないように)。
        //   脇の切り口を体に留める時も、縮めた形を基準にする
        float lux = ex - sx, luy = ey - sy, lu = (float)Math.Sqrt(lux * lux + luy * luy);
        bool depth = upperScale < 1f && lu > 1e-6f;
        float lex = depth ? lux / lu : 0f, ley = depth ? luy / lu : 0f;
        float dk = depth ? (Math.Max(upperScale, .05f) - 1f) * lu : 0f;
        float[] cx0 = depth && seam != null ? new float[x0.Length] : x0, cy0 = depth && seam != null ? new float[y0.Length] : y0;
        float eUx = sx - ex, eUy = sy - ey, eFx = wx - ex, eFy = wy - ey;
        if (depth) { float a = (float)Math.Sqrt(eFx * eFx + eFy * eFy); eUx = -lex; eUy = -ley; eFx /= Math.Max(a, 1e-6f); eFy /= Math.Max(a, 1e-6f); }
        float ex0 = ex, ey0 = ey;
        // 肩の境目の法線(子=腕の側が正)と、肘の境目の法線(前腕の側が正)。腕の向き le に沿った境目までの距離に使う
        float bl = (float)Math.Sqrt(bdx * bdx + bdy * bdy), n1x = lex - bdx / Math.Max(bl, 1e-6f), n1y = ley - bdy / Math.Max(bl, 1e-6f);
        float n2x = eFx - eUx, n2y = eFy - eUy, l1 = lex * n1x + ley * n1y, l2 = lex * n2x + ley * n2y;
        bool lines = depth && l1 > 1e-3f && l2 > 1e-3f;
        ex += dk * lex; ey += dk * ley; wx += dk * lex; wy += dk * ley; hx += dk * lex; hy += dk * ley;
        // 上腕を縮めた時は、肘と肩で伸び縮みする長さも同じ割合で短くする(縮んだ上腕の中で二つが重ならないように)
        if (depth) { float ks = Math.Max(upperScale, .05f); bendLen *= ks; pinLen *= ks; }
        // 腕の関節を共通の部品(LDRigJoint)で作る。先の関節(手首)から順に動かす
        var elbow = LDRigJoint.Make(ex, ey, sx - ex, sy - ey, wx - ex, wy - ey, f, corner, squeeze, bendLen, hp);
        // 手を別の絵にした時(ww が無い時)の手首: 前腕の先(切り口)も手と同じだけ回し、手首で突き合わせて曲げる
        bool wj = ww == null && wristLen > 0f && th != 0f;
        var wrist = wj ? LDRigJoint.Make(wx, wy, ex - wx, ey - wy, hx - wx, hy - wy, th, WristRound, squeeze, wristLen, hp) : default(LDRigJoint);
        bool pin = pinLen > 0f;
        var shoulder = LDRigJoint.Make(sx, sy, bdx, bdy, ex - sx, ey - sy, u, ShoulderRound, squeeze, pinLen, hp);
        float cu = (float)Math.Cos(u), su = (float)Math.Sin(u);
        for (int i = 0; i < x0.Length; i++)
        {
            float rx = x0[i], ry = y0[i];
            if (depth)
            {
                float bx = rx - ex0, by = ry - ey0;
                bool fore = bx * eFx + by * eFy > bx * eUx + by * eUy;   // 肘より先(Pieces と同じ分け方)
                float d;
                if (fore) d = dk;
                else if (lines)
                {
                    float s1 = ((rx - sx) * n1x + (ry - sy) * n1y) / l1, s2 = -(bx * n2x + by * n2y) / l2;
                    d = s1 <= 0f ? 0f : dk * Math.Min(s1 / Math.Max(s1 + s2, 1e-6f), 1f);
                }
                else { float t = (rx - sx) * lex + (ry - sy) * ley; d = dk / lu * Math.Min(Math.Max(t, 0f), lu); }
                rx += d * lex; ry += d * ley;
                if (cx0 != x0) { cx0[i] = rx; cy0[i] = ry; }
            }
            float x = rx, y = ry;
            if (ww != null && th != 0f) LDRigHinge.Rot(ref x, ref y, wx, wy, th * ww[i]);
            else if (wj) wrist.Map(rx, ry, ref x, ref y);
            elbow.Map(rx, ry, ref x, ref y);
            if (pin) shoulder.Map(rx, ry, ref x, ref y);
            else { float dx = x - sx, dy = y - sy; x = sx + cu * dx - su * dy; y = sy + su * dx + cu * dy; }
            ox[i] = x; oy[i] = y;
        }
        // 体の側の切り口(縫い目)の近くは、体に留めたまま(基準姿勢の位置へ寄せる)
        if (seam != null) LDRigHinge.PinSeam(cx0, cy0, ox, oy, seam, seamNx, seamNy, tris, pieces);
    }

    // 奥行き: 肩 us(ラジアン)と肘 fs(ラジアン、Pose の u・f と同じ)の組み合わせのどれでも、境目をまたがない三角形が
    //   上腕を縮めない時より多く裏返らない、一番短い上腕の割合を返す(kMin まで)。腕を体の前へ出す時の肩・肘を渡す
    public static float SafeUpperScale(float[] x0, float[] y0, float[] ww,
        float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy, float halfWidth, float[] us, float[] fs,
        float corner, float squeeze, float bendLen, float pinLen, float[] seam, float[] seamNx, float[] seamNy, int[] tris, int[] pieces, float kMin)
    {
        kMin = Math.Min(Math.Max(kMin, .05f), 1f);
        if (kMin >= 1f || tris == null || us == null || fs == null || us.Length == 0 || fs.Length == 0) return 1f;
        int n = x0.Length; var ox = new float[n]; var oy = new float[n];
        int poses = us.Length * fs.Length; var base0 = new int[poses];
        for (int p = 0; p < poses; p++) base0[p] = SafeFlips(x0, y0, ww, sx, sy, ex, ey, wx, wy, bdx, bdy, halfWidth, us[p / fs.Length], fs[p % fs.Length], corner, squeeze, bendLen, pinLen, seam, seamNx, seamNy, tris, pieces, 1f, ox, oy);
        Func<float, bool> ok = k =>
        {
            for (int p = 0; p < poses; p++)
                if (SafeFlips(x0, y0, ww, sx, sy, ex, ey, wx, wy, bdx, bdy, halfWidth, us[p / fs.Length], fs[p % fs.Length], corner, squeeze, bendLen, pinLen, seam, seamNx, seamNy, tris, pieces, k, ox, oy) > base0[p]) return false;
            return true;
        };
        if (ok(kMin)) return kMin;
        float lo = kMin, hi = 1f;   // lo は裏返る、hi は裏返らない
        for (int it = 0; it < SafeBisect; it++) { float m = .5f * (lo + hi); if (ok(m)) hi = m; else lo = m; }
        return hi;
    }
    const int SafeBisect = 5;

    static int SafeFlips(float[] x0, float[] y0, float[] ww,
        float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy, float halfWidth, float u, float f,
        float corner, float squeeze, float bendLen, float pinLen, float[] seam, float[] seamNx, float[] seamNy, int[] tris, int[] pieces, float k, float[] ox, float[] oy)
    {
        Pose(x0, y0, ww, sx, sy, ex, ey, wx, wy, bdx, bdy, halfWidth, u, f, 0f, corner, squeeze, bendLen, pinLen, ox, oy, seam, seamNx, seamNy, tris, pieces, 0f, float.NaN, float.NaN, k);
        return LDRigHinge.CountFlips(tris, pieces, x0, y0, ox, oy, out _);
    }

    // ---------- 共通の部品を腕の呼び方で使う口 ----------
    // 最後の姿勢で、裏返りを避けるために切り口を留める強さを何倍にしたか(1 で弱めていない)
    public static float LastSeamScale => LDRigHinge.LastSeamScale;

    // 頂点ごとの部分(基準姿勢で決める): 0 = 体(肩より体の側)、1 = 上腕、2 = 前腕。
    public static int[] Pieces(float[] x, float[] y, float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy)
        => LDRigHinge.Pieces(x, y, new[] {
            LDRigJoint.Make(sx, sy, bdx, bdy, ex - sx, ey - sy, 0f, 0f, 0f, 1f, 1f),
            LDRigJoint.Make(ex, ey, sx - ex, sy - ey, wx - ex, wy - ey, 0f, 0f, 0f, 1f, 1f) });

    // 三角形が部分の境目をまたぐか
    public static bool Straddles(int[] pieces, int a, int b, int c) => LDRigHinge.Straddles(pieces, a, b, c);

    // 子の側の三角形を後に描く順に並べ替える(体 → 上腕 → 前腕)
    public static int[] SortForDraw(int[] tris, float[] x, float[] y, float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy)
        => LDRigHinge.SortForDraw(tris, Pieces(x, y, sx, sy, ex, ey, wx, wy, bdx, bdy));

    // 脇の切り口: (spx,spy)・(epx,epy) は肩・肘の絵の上の位置(px)
    public static float[] SeamWeights(byte[] rgba, int w, int h, float[] gx, float[] gy, float spx, float spy, float epx, float epy, float lenPx)
        => LDRigSeam.SeamWeights(rgba, w, h, gx, gy, spx, spy, epx, epy, lenPx, out _, out _);
    public static float[] SeamWeights(byte[] rgba, int w, int h, float[] gx, float[] gy, float spx, float spy, float epx, float epy, float lenPx, out float[] nx, out float[] ny)
        => LDRigSeam.SeamWeights(rgba, w, h, gx, gy, spx, spy, epx, epy, lenPx, out nx, out ny);
    public static byte[] DrawSeamLine(byte[] rgba, int w, int h, float spx, float spy, float epx, float epy, float width)
        => LDRigSeam.DrawSeamLine(rgba, w, h, spx, spy, epx, epy, width);

    // 手首の切り口(前腕の先)と、別の絵の手の付け根
    public static byte[] FillWristEnd(byte[] rgba, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
        => LDRigSeam.FillEnd(rgba, w, h, wpx, wpy, epx, epy, reachPx);
    public static byte[] TrimHand(byte[] hand, int hw, int hh, float a, float b, float c, float d, float tx, float ty,
        byte[] arm, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
        => LDRigSeam.TrimTip(hand, hw, hh, a, b, c, d, tx, ty, arm, w, h, wpx, wpy, epx, epy, reachPx);
}
