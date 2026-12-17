// 腕の網目(LDArmMesh)を、肘と肩で「固い2つの部分を突き合わせて」曲げる計算。Unity の型を使わない(Unity の無い所でも同じ計算を確かめられるように)。
// 座標は LDArmMeshMath と同じ「y が下向き」の平面、角度はラジアン(回る向きも LDArmMeshMath.Deform と同じ)。
//
// 考え方(どの腕・どの絵にも同じに使う。長さはすべて肘の太さの半分の倍で決める):
//   ・支点(肘・肩)の基準姿勢の二等分線で、網目を親の側と子の側に分ける。それぞれは固く動く(腕の線を弓なりに曲げない)。
//       肘: 親 = 上腕、子 = 前腕。肩: 親 = 体(動かない)、子 = 腕。
//   ・二等分線の上の点は、曲げた後の二等分線の上へ移す。両側とも同じ点へ移るので網目は切れない(肩では付け根が体から離れない)。
//     伸びる側(肘の外側): 元の線をまっすぐ伸ばして交わる所まで出し、角を丸める(「角の丸み」)。
//     縮む側(肘の内側): 太さを変えずに縁を二等分線で突き合わせる。縮める量は「押しつぶし」×横の位置まで。
//       それより深く曲げた分は固いまま重ね、子の側(前腕・腕)を上に描く(V 字にたたむ。すき間を作らない)。
//   ・二等分線から離れるほど動きを減らし、「伸び縮みする長さ」より遠い所は元の絵のまま。
using System;

public static class LDArmHinge
{
    // 縮める所は、この割合より強く縮めない(網目が折れ返らないよう、伸び縮みする長さをその所だけ長くする)
    const float MinSqueeze = .35f;
    // 肩の伸びる側の角の丸み(肩は丸いので肘より大きく)
    const float ShoulderRound = 1f;
    // 奥行きで上腕を縮める間は、元の長さのこの割合より短くしない
    const float MinDepthSpan = .15f;
    // 手首の外側の角の丸み(丸めると手の付け根の角から前腕がはみ出すので付けない)
    const float WristRound = 0f;
    // 角の丸みは、基準姿勢からこの角度(度)曲げるまでに少しずつ付ける(基準姿勢では絵のまま)
    const float RoundInDegrees = 20f;
    // 切り口が体から離れるか重なるかの見分けのなだらかさ(動く向きと切り口の向きの余弦)
    const float SeamAway = .3f;
    // 切り口を留めた時に、元の面積のこの割合より小さくなる三角形は「裏返りかけ」として避ける
    const float SeamMinArea = .05f;

    // 1つの支点の、姿勢ごとの値
    struct Joint
    {
        public float px, py, Ux, Uy, oUx, oUy, Fx, Fy, oFx, oFy, F1x, F1y, oF1x, oF1y;
        public float s0, c0, s1, c1, g, th2, R, T, L, squeeze;
        public bool convexOuter;

        // (pivX,pivY): 支点、(ux,uy): 親の向き、(fx,fy): 子の向き(基準姿勢)、rot: 子の回転
        public static Joint Make(float pivX, float pivY, float ux, float uy, float fx, float fy, float rot, float round, float squeeze, float len, float hp)
        {
            var j = new Joint();
            j.px = pivX; j.py = pivY; j.squeeze = Math.Max(squeeze, 0f); j.L = Math.Max(len, .2f) * hp;
            float ul = (float)Math.Sqrt(ux * ux + uy * uy), fl = (float)Math.Sqrt(fx * fx + fy * fy);
            j.Ux = ux / ul; j.Uy = uy / ul; j.Fx = fx / fl; j.Fy = fy / fl;
            // 親から子へ回る角度 a0(基準)と a(今)。曲げるほど小さい
            float a0 = Ang(j.Ux, j.Uy, j.Fx, j.Fy);
            float a = Math.Min(Math.Max(a0 + rot, Deg(10f)), Deg(350f));
            j.s0 = (float)Math.Sin(a0 * .5f); j.c0 = (float)Math.Cos(a0 * .5f); j.s1 = (float)Math.Sin(a * .5f); j.c1 = (float)Math.Cos(a * .5f);
            j.g = j.s0 / j.s1;
            // 外側への向き(親は U を -90 度、子は F を +90 度回した向き)
            j.oUx = j.Uy; j.oUy = -j.Ux; j.oFx = -j.Fy; j.oFy = j.Fx;
            float rot1 = a - a0, rc = (float)Math.Cos(rot1), rs = (float)Math.Sin(rot1);
            j.F1x = rc * j.Fx - rs * j.Fy; j.F1y = rs * j.Fx + rc * j.Fy; j.oF1x = -j.F1y; j.oF1y = j.F1x;
            // 角ができる側(180 度より小さく曲がった時は外側、反り返った時は内側)と、その丸め方
            j.convexOuter = a < (float)Math.PI;
            j.th2 = Math.Abs((float)Math.PI - a) * .5f; j.R = Math.Max(round, 0f) * Smooth(Clamp01(Math.Abs(rot1) / Deg(RoundInDegrees))); j.T = j.R * (float)Math.Tan(j.th2);
            return j;
        }

        // 基準姿勢の点 (rx,ry) で親・子を決め、今の点 (x,y) を移す。子の側なら true
        public bool Map(float rx, float ry, ref float x, ref float y)
        {
            // 動かし方は基準姿勢の点で決め、今の点(手首・肘で動いた後)へ同じだけ足す(折り返した前腕が肩の近くへ来ても肩の動きを受けないように)
            float bx = rx - px, by = ry - py, qx = x - px, qy = y - py;
            bool child = bx * Fx + by * Fy > bx * Ux + by * Uy;
            float al = child ? bx * Fx + by * Fy : bx * Ux + by * Uy, sd = child ? bx * oFx + by * oFy : bx * oUx + by * oUy;
            float alq = child ? qx * Fx + qy * Fy : qx * Ux + qy * Uy, sdq = child ? qx * oFx + qy * oFy : qx * oUx + qy * oUy;
            // 二等分線の上の同じ横位置の点まで(r: 二等分線に沿った支点からの距離、外側が正)と、そこからの距離 d
            float r = sd / s0, d = al + sd * c0 / s0;
            float Dx = r * (-g * c1 + c0), Dy = r * (g * s1 - s0);
            // 縮む所は squeeze*|横の位置| まで突き合わせ、残りは重ねる
            if (Dx > 0f) { float cap = squeeze * Math.Abs(sd); if (Dx > cap) { Dy *= cap / Dx; Dx = cap; } }
            float len = L;
            if (Dx > 0f) len = Math.Max(L, Dx * 1.5f / (1f - MinSqueeze));   // smoothstep の傾き 1.5 を見込む
            float k = 1f - Smooth(Clamp01(d / len));
            float al1 = al + Dx * k, sd1 = sd + Dy * k;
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
            al1 = alq + al1 - al; sd1 = sdq + sd1 - sd;
            if (child) { x = px + al1 * F1x + sd1 * oF1x; y = py + al1 * F1y + sd1 * oF1y; }
            else { x = px + al1 * Ux + sd1 * oUx; y = py + al1 * Uy + sd1 * oUy; }
            return child;
        }
    }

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
        var elbow = Joint.Make(ex, ey, sx - ex, sy - ey, wx - ex, wy - ey, f, corner, squeeze, bendLen, hp);
        // 手を別の絵にした時(ww が無い時)の手首: 前腕の先(切り口)も手と同じだけ回し、手首で突き合わせて曲げる
        bool wj = ww == null && wristLen > 0f && th != 0f;
        var wrist = wj ? Joint.Make(wx, wy, ex - wx, ey - wy, hx - wx, hy - wy, th, WristRound, squeeze, wristLen, hp) : default(Joint);
        bool pin = pinLen > 0f;
        var shoulder = Joint.Make(sx, sy, bdx, bdy, ex - sx, ey - sy, u, ShoulderRound, squeeze, pinLen, hp);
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
            if (ww != null && th != 0f) Rot(ref x, ref y, wx, wy, th * ww[i]);
            else if (wj) wrist.Map(rx, ry, ref x, ref y);
            elbow.Map(rx, ry, ref x, ref y);
            if (pin) shoulder.Map(rx, ry, ref x, ref y);
            else { float dx = x - sx, dy = y - sy; x = sx + cu * dx - su * dy; y = sy + su * dx + cu * dy; }
            ox[i] = x; oy[i] = y;
        }
        // 体の側の切り口(縫い目)の近くは、体に留めたまま(基準姿勢の位置へ寄せる)
        if (seam != null) PinSeam(cx0, cy0, ox, oy, seam, seamNx, seamNy, tris, pieces);
    }

    // 手を別の絵にした時の前腕の先(手首の切り口): 薄く消えていく所を、手前の濃い所の色のまま不透明にした絵を返す(元の絵は変えない)。
    //   手首を曲げると前腕の先と手が少しずれるので、薄い所の後ろに手が無くなって背景が透けて見える。それを防ぐ。
    //   (wpx,wpy)・(epx,epy): 絵の上の手首・肘の位置(px、y 下向き)。reachPx: 手首からこの距離の中だけを見る。
    public static byte[] FillWristEnd(byte[] rgba, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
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
                // 肘の方へ戻って、いちばん近い濃い画素を探す(その線の上に濃い所が無ければそのまま)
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

    // 別の絵の手(付け根が前腕の下へ入り込んでいる絵)から、基準姿勢で前腕に隠れている所と、
    // 手首より肘の側で前腕の横へはみ出している所(付け根の薄い端)を消した絵を返す(元の絵は変えない)。
    //   基準姿勢では見えていない所だけを消すので、基準姿勢の見た目はほぼ変わらない。手首を返した時に付け根の端が横へはみ出さない。
    //   hand: 手の絵(上の行から、RGBA)。手の画素 (x,y)(画素の真ん中、y 下向き)の腕の絵の上の位置は (a*x+b*y+tx, c*x+d*y+ty)。
    //   arm: 腕の絵(上の行から、RGBA、元の絵)。(wpx,wpy)・(epx,epy): 腕の絵の上の手首・肘(px)。reachPx: 手首からこの距離の中だけを見る。
    public static byte[] TrimHand(byte[] hand, int hw, int hh, float a, float b, float c, float d, float tx, float ty,
        byte[] arm, int w, int h, float wpx, float wpy, float epx, float epy, float reachPx)
    {
        var o = (byte[])hand.Clone();
        float ax = wpx - epx, ay = wpy - epy, al = (float)Math.Sqrt(ax * ax + ay * ay);
        if (al < 1e-6f) return o;
        ax /= al; ay /= al;
        for (int y = 0; y < hh; y++)
            for (int x = 0; x < hw; x++)
            {
                int k = 4 * (y * hw + x);
                if (hand[k + 3] == 0) continue;
                float px = a * (x + .5f) + b * (y + .5f) + tx, py = c * (x + .5f) + d * (y + .5f) + ty;
                float keep = 1f;
                int ix = (int)Math.Floor(px), iy = (int)Math.Floor(py);
                if (ix >= 0 && iy >= 0 && ix < w && iy < h)
                {
                    // 前腕に隠れている所(前腕がほぼ不透明)
                    float aa = arm[4 * (iy * w + ix) + 3] / 255f;
                    keep = Clamp01((1f - aa) / HiddenMargin);
                }
                float dd = (px - wpx) * ax + (py - wpy) * ay;
                if (keep > 0f && dd < 0f && dd > -reachPx)
                {
                    // 手首より肘の側: 肘の方へたどって前腕に当たらなければ、前腕の横へはみ出した付け根の端
                    bool hit = false;
                    for (float t = 1f; t <= reachPx && !hit; t += 1f)
                    {
                        int qx = (int)Math.Floor(px - ax * t), qy = (int)Math.Floor(py - ay * t);
                        if (qx >= 0 && qy >= 0 && qx < w && qy < h && arm[4 * (qy * w + qx) + 3] >= 128) hit = true;
                    }
                    if (!hit) keep = 0f;
                }
                if (keep < 1f) o[k + 3] = (byte)Math.Round(hand[k + 3] * keep);
            }
        return o;
    }
    // 前腕の濃さがこの割合(1 から引いた残り)より濃い所は、隠れているとみなす
    const float HiddenMargin = .03f;

    // 体の側の切り口(縫い目)の近くは、切り口が体から離れる向きに動く時だけ体に留める(基準姿勢の位置へ寄せて網目を伸ばす)。
    // 体の上へ重なる向きに動く時は留めない(留めると押し縮めて折れ返る)。
    // 腕を大きく回すと留めた所の端で網目が裏返ることがあるので、その姿勢では裏返らない所まで留める強さを全体で弱める。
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
        int bad = 0;
        for (int t = 0; t + 2 < tris.Length; t += 3)
        {
            int a = tris[t], b = tris[t + 1], c = tris[t + 2];
            if (pieces != null && Straddles(pieces, a, b, c)) continue;
            float ar = (ox[b] - ox[a]) * (oy[c] - oy[a]) - (ox[c] - ox[a]) * (oy[b] - oy[a]);
            float a0 = (x0[b] - x0[a]) * (y0[c] - y0[a]) - (x0[c] - x0[a]) * (y0[b] - y0[a]);
            if (!(ar / a0 > 0f)) bad++;
        }
        return bad;
    }

    static void PinSeam(float[] x0, float[] y0, float[] ox, float[] oy, float[] seam, float[] nx, float[] ny, int[] tris, int[] pieces)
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

    // 腕の絵の縁のうち、線(輪郭)の無い所 = 体とつながる切り口を見つける。
    //   rgba: 上の行からの RGBA。(spx,spy)・(epx,epy): 肩・肘の絵の上の位置(px)。
    //   切り口は肘より肩に近い所だけを使う(手首の切り口は手の絵が隠すので除く)。
    //   線かどうかは絵の明るさで決める(縁から 3px 以内の一番暗い所が、腕の明るい所の半分より暗ければ線)。どの絵柄にも同じに使う。
    //   px,py: 切り口の画素、nx,ny: その外向き(腕の外=体の側。絵の上の向き)。lineLum: 線とみなす明るさ。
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
    // nx,ny: 頂点ごとに、近くの切り口の外向き(腕の外=体の側へ向く。絵の上の向きで、y は下向き)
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
            wt[v] = 1f - Smooth(Clamp01((float)Math.Sqrt(best) / lenPx));
            // 上腕の短い絵でも肘まで留めないよう、肩から肘への道のりの 2 割を越えたら弱め、5.5 割で 0 にする
            float t = ((gx[v] - spx) * sex + (gy[v] - spy) * sey) / sel2;
            wt[v] *= 1f - Smooth(Clamp01((t - .2f) / .35f));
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
    //   線の太さと色は、同じ腕の絵の、線のある縁から測る(縁から内側へ暗い所が続く長さの中央値と、その色の平均)。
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
            float a = Clamp01(t + .5f - dist[i]); if (a <= 0f) continue;
            o[4 * i] = (byte)(rgba[4 * i] + (lr - rgba[4 * i]) * a);
            o[4 * i + 1] = (byte)(rgba[4 * i + 1] + (lg - rgba[4 * i + 1]) * a);
            o[4 * i + 2] = (byte)(rgba[4 * i + 2] + (lb - rgba[4 * i + 2]) * a);
        }
        return o;
    }

    // 頂点ごとの部分(基準姿勢で決める): 0 = 体(肩より体の側)、1 = 上腕、2 = 前腕。
    public static int[] Pieces(float[] x, float[] y, float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy)
    {
        float Ux = sx - ex, Uy = sy - ey, ul = (float)Math.Sqrt(Ux * Ux + Uy * Uy); Ux /= ul; Uy /= ul;
        float Fx = wx - ex, Fy = wy - ey, fl = (float)Math.Sqrt(Fx * Fx + Fy * Fy); Fx /= fl; Fy /= fl;
        float bl = (float)Math.Sqrt(bdx * bdx + bdy * bdy), Bx = bdx / bl, By = bdy / bl;
        var p = new int[x.Length];
        for (int v = 0; v < x.Length; v++)
        {
            float rx = x[v] - ex, ry = y[v] - ey, qx = x[v] - sx, qy = y[v] - sy;
            if (rx * Fx + ry * Fy > rx * Ux + ry * Uy) p[v] = 2;
            else if (-(qx * Ux + qy * Uy) > qx * Bx + qy * By) p[v] = 1;
        }
        return p;
    }

    // 三角形が部分の境目をまたぐか(またぐ三角形は、縮めきれずに重なる所で子の側の下に隠れるので、裏返っても見えない)
    public static bool Straddles(int[] pieces, int a, int b, int c) => pieces[a] != pieces[b] || pieces[a] != pieces[c];

    // 子の側の三角形を後に描く順に並べ替える(体 → 上腕 → 前腕。境目をまたぐ三角形はその間。同じ値は元の順のまま)。
    //   縮めきれずに重なる所では子の側が上に来て、境目をまたぐ三角形はその下に隠れる。
    public static int[] SortForDraw(int[] tris, float[] x, float[] y, float sx, float sy, float ex, float ey, float wx, float wy, float bdx, float bdy)
    {
        var pc = Pieces(x, y, sx, sy, ex, ey, wx, wy, bdx, bdy);
        int n = tris.Length / 3; var key = new int[n]; var idx = new int[n];
        for (int t = 0; t < n; t++) { idx[t] = t; key[t] = pc[tris[3 * t]] + pc[tris[3 * t + 1]] + pc[tris[3 * t + 2]]; }
        Array.Sort(idx, (a, b) => key[a] != key[b] ? key[a].CompareTo(key[b]) : a.CompareTo(b));
        var o = new int[tris.Length];
        for (int t = 0; t < n; t++) for (int k = 0; k < 3; k++) o[3 * t + k] = tris[3 * idx[t] + k];
        return o;
    }

    // U から F へ回る角度(0〜2π、LDArmMeshMath と同じ回る向き)
    static float Ang(float ax, float ay, float bx, float by)
    {
        double t = Math.Atan2(ax * by - ay * bx, ax * bx + ay * by);
        if (t < 0) t += 2 * Math.PI;
        return (float)t;
    }
    static float Deg(float d) => d * (float)Math.PI / 180f;
    static float Clamp01(float v) => v < 0f ? 0f : v > 1f ? 1f : v;
    static float Smooth(float t) => t * t * (3f - 2f * t);
    static void Rot(ref float x, ref float y, float cx, float cy, float a)
    {
        float c = (float)Math.Cos(a), s = (float)Math.Sin(a), dx = x - cx, dy = y - cy;
        x = cx + c * dx - s * dy; y = cy + s * dx + c * dy;
    }
}
