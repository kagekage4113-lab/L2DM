// 全身の解きの計算だけ(Unity の型を使わない。ld/rig/solver.py と同じ式。片方を変えたら必ず両方を変え、solver_check.sh を通す)。
//   頭・両手・両足・腰の目標から、人の可動域の中で全身の骨の角度を決める。
//   座標は元絵の画素、y は下向き。角度の「画面の回り」は画面で時計回りが正(Unity の z 回転はその符号を反対にしたもの)。
//   骨の値(rot)は人の体の向き: 腕・脚は外へ上げる/開く向きが正、肘・膝は曲げが正、手首は親指側が正。体の真ん中の骨は時計回りが正
//   (LDRigBones と同じ向き。違うのは膝だけ: 正面で膝を外へ曲げるとすねは内へ回るので、画面の回り turn をそのまま使うこと)。
//   体の左右は名前(Left/Right)ではなく、絵の中の位置で決める(画面の左にある腕は、左へ上げるのが外)。
// 順番: 胴(腰・背骨・首・頭・肩の付け根)を一度に解く(足は地面に残す) → 胴を少し遅れて付いて行かせる → 腕(LDArmIK と同じ式) → 脚(足首の位置を守る) → 顔の向き
using System;
using System.Collections.Generic;

/// <summary>骨1本(rig.json の bones の1つ)。limits が無い所は標準の可動域を使う。</summary>
public class LDRigSolverBone
{
    public string name, parent;
    public double hx, hy, tx, ty;               // 関節の点と先の点
    public double[] rot, flex, twist, yaw, pitch;   // 可動域(度)。無ければ null。顔・背骨の向きは yaw・pitch でも twist・flex でもよい
}

/// <summary>動きの設定。長さは「胴の長さ」(腰から首の付け根まで)に対する割合。solver.py の DEFAULTS と同じ。</summary>
public class LDRigSolverParams
{
    public double headPos = 1, headRoll = 1, hipsPos = 1.5, hipsRoll = 3, legKeep = 6;
    public double aimStep = .15, aimTurn = 10;   // 1コマに胴の目標を近づける長さ(胴の長さが 1)と角度(度)
    public double reachPull = .28, reachStart = 1, reachCap = .3, balance = .3;
    public double stiffHips = .15, stiffHipsY = .3, stiffHipsRoll = 1, stiffSpine = .15, stiffNeck = .1, stiffHead = .1, stiffClav = .08;
    public double armFollow = .06, armSpeed = 600, elbowUp = 110, directFollow = .02, restSnap = .03, armMinScale = .5, elbowExt = 5, handFollow = .08;
    public double bodyFollow = .12, bodySpeed = 240, hipsSpeed = 4;
    public double legSoft = .05, kneeSide = 0, kneeForward = 1, footTilt = 10, footFollow = .08, footSpeed = 6, legSpeed = 600, kneeExt = 5;
    public double limNeck = 22, headUp = LDRigNeck.HeadUp, neckShare = .5, limSpine = 12, limHipsRoll = 12, limClavUp = 15, limClavDown = 5, limFace = 15;
}

/// <summary>手の目標。kind: 0=ふだんの姿勢 1=画面の点(x,y) 2=体の場所(anchor の骨に沿って along、自分の側へ outward。骨の長さが 1) 4=腕の角度を直に(upper: 上腕を真下から外へ上げた角度、flex: ひじの曲げ。マイナスで前腕を外から上へ起こす。度)。
/// contact: 目標に当てる所(0=手首 1=指先)。turn: 手首の返し(度、親指側が正)。blend が 1 より小さい間は from(胸に付いた点)から目標へ移る途中。</summary>
public class LDRigSolverHand
{
    public int kind; public double x, y; public string anchor = ""; public double along, outward, contact, turn;
    public double fromX, fromY, blend = 1, upper, flex;
    public bool mix; public double fromU, fromF, wU = 1, wF = 1;   // mix: 手の位置ではなく、腕の角度のままでつなぐ(手先が弧をえがき、ひじの曲がる側も急に入れ替わらない)。wU・wF: 上腕とひじの、移った割合(0〜1、少し行き過ぎてもよい)
}

/// <summary>足の目標。dx,dy: 元の足首からのずれ(画素)。tilt: 足の傾き(度)。planted: 地面に残す強さ(0=上げた足。腰を引き止めない)。</summary>
public class LDRigSolverFoot { public double dx, dy, tilt, planted = 1; }

public class LDRigSolverGoal
{
    public double headX, headY, headPosW, headRoll, headRollW = .3, yaw, pitch;
    public double hipsDx, hipsDy, hipsW, hipsRoll, hipsRollW, lean, leanW;
    public LDRigSolverHand[] hands = { new LDRigSolverHand(), new LDRigSolverHand() };   // 0=Left 1=Right(骨の名前)
    public LDRigSolverFoot[] feet = { new LDRigSolverFoot(), new LDRigSolverFoot() };
}

/// <summary>答えの骨1本。rot=人の動きの向きの角度 turn=画面の回り(親に対して、時計回りが正)。どちらも描かれた姿勢からの回転。
/// 可動域は解きの中で守ってあるので、網目へは turn をそのまま渡す(もう一度可動域で止めない。描かれた曲げの分だけ狭くなる)。
/// flex=奥・手前 twist=ひねり(顔の左右) scale=見かけの長さ。角度はすべて度。</summary>
public struct LDRigSolverPose { public string name; public double rot, turn, flex, twist, scale; }

public static class LDRigSolverMath
{
    public const double DEG = Math.PI / 180.0;
    public static double Wrap(double a) { a = (a + Math.PI) % (2 * Math.PI); if (a < 0) a += 2 * Math.PI; return a - Math.PI; }
    public static double Clamp(double v, double lo, double hi) { return v < lo ? lo : (v > hi ? hi : v); }
    public static double Smooth01(double t) { t = Clamp(t, 0, 1); return t * t * (3 - 2 * t); }
    // 0 を越えた分。越え始めだけなだらか(解く時に境目で止まらないように)
    public static double Over(double v, double e) { return v <= 0 ? 0 : v * v / (v + e); }
    // 2本の骨の端から端までが d の時の、曲げの大きさ(0 でまっすぐ)
    public static double FlexOf(double l1, double l2, double d) { return Math.PI - Math.Acos(Clamp((l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2), -1, 1)); }
    public static void Rot(double x, double y, double a, out double ox, out double oy) { double c = Math.Cos(a), s = Math.Sin(a); ox = x * c - y * s; oy = x * s + y * c; }
    public static double Hyp(double x, double y) { return Math.Sqrt(x * x + y * y); }
    public static double Ease(double dt, double sec) { return sec > 0 ? 1 - Math.Exp(-dt / sec) : 1; }

    /// <summary>total を、それぞれの範囲(±)の中で shares の割合に分ける。あふれた分は残りの骨へ。</summary>
    public static void Share(double total, double[] limits, double[] shares, double[] o, bool[] free)
    {
        int n = limits.Length; double left = Math.Abs(total), sg = total >= 0 ? 1 : -1;
        for (int i = 0; i < n; i++) { o[i] = 0; free[i] = limits[i] > 0 && shares[i] > 0; }
        for (int p = 0; p < n; p++)
        {
            double w = 0; for (int i = 0; i < n; i++) if (free[i]) w += shares[i];
            if (left <= 1e-12 || w <= 0) break;
            double q = left / w; for (int i = 0; i < n; i++) if (free[i]) q = Math.Min(q, (limits[i] - o[i]) / shares[i]);
            for (int i = 0; i < n; i++) if (free[i]) { o[i] += q * shares[i]; if (limits[i] - o[i] <= 1e-12) free[i] = false; }
            left -= q * w;
        }
        for (int i = 0; i < n; i++) o[i] *= sg;
    }
}

/// <summary>2本の骨の腕。LDArmIK と同じ式。座標は「画面左の腕の向き」にそろえてある。</summary>
public class LDRigSolverArm
{
    readonly LDRigSolverParams P;
    public readonly double Sx, Sy, Ex, Ey, Wx, Wy, Tx, Ty, L1; public readonly bool hasTip;
    readonly double au0, f0w, lo, hi, flo, fhi, hlo, hhi;
    public readonly bool locked;
    /// <summary>可動域(度): 体の前へ寄せる・外へ上げる・反り・曲げの上限。</summary>
    public double[] Range { get { return new[] { -lo / LDRigSolverMath.DEG, hi / LDRigSolverMath.DEG, -flo / LDRigSolverMath.DEG, fhi / LDRigSolverMath.DEG }; } }
    public double tu, tf, tk = 1, turn, minScale;
    public bool bodyGoal;
    public double Cx, Cy, l2; double f0, shift;

    public LDRigSolverArm(double sx, double sy, double ex, double ey, double wx, double wy, bool tip, double tx, double ty, double[] limU, double[] limF, double[] limH, LDRigSolverParams p)
    {
        const double D = LDRigSolverMath.DEG;
        P = p; Sx = sx; Sy = sy; Ex = ex; Ey = ey; Wx = wx; Wy = wy; hasTip = tip; Tx = tip ? tx : wx; Ty = tip ? ty : wy;
        L1 = LDRigSolverMath.Hyp(ex - sx, ey - sy);
        au0 = Math.Atan2(ey - sy, ex - sx); f0w = -LDRigSolverMath.Wrap(Math.Atan2(wy - ey, wx - ex) - au0);
        lo = limU[0] * D; hi = limU[1] * D; flo = Math.Min(limF[0], -p.elbowExt) * D; fhi = limF[1] * D; locked = limF[0] == limF[1]; if (locked) flo = fhi = f0w;   // 肘を動かさない腕(絵がまだ無い)は、描かれた曲げのまま
        hlo = -limH[1] * D; hhi = -limH[0] * D;   // 中では小指側を正に数える(LDArmIK と同じ)
        minScale = p.armMinScale; SetContact(0);
    }

    /// <summary>目標に当てる所(手首〜指先)を決め、肘からそこまでを1本の骨と見る。</summary>
    public void SetContact(double c)
    {
        Cx = Wx; Cy = Wy;
        if (c != 0 && hasTip) { LDRigSolverMath.Rot(Tx - Wx, Ty - Wy, turn, out double hx, out double hy); Cx += c * hx; Cy += c * hy; }
        l2 = LDRigSolverMath.Hyp(Cx - Ex, Cy - Ey); f0 = -LDRigSolverMath.Wrap(Math.Atan2(Cy - Ey, Cx - Ex) - au0); shift = f0 - f0w;
    }

    bool AnglesAt(double tx, double ty, double L, out double u, out double f)
    {
        double vx = tx - Sx, vy = ty - Sy, d = LDRigSolverMath.Hyp(vx, vy), a = flo + shift, b = fhi + shift;
        double mag = LDRigSolverMath.FlexOf(L, l2, d), cur = f0 - tf;
        double fl = LDRigSolverMath.Clamp(mag <= -a && cur < 0 ? -mag : mag, a, b);
        double ox = L + l2 * Math.Cos(fl), oy = -l2 * Math.Sin(fl);
        double uu = LDRigSolverMath.Wrap(Math.Atan2(vy, vx) - Math.Atan2(oy, ox) - au0); bool ok = true;
        if (!(lo <= uu && uu <= hi))
        {
            bool near = Math.Abs(LDRigSolverMath.Wrap(uu - lo)) <= Math.Abs(LDRigSolverMath.Wrap(uu - hi));
            bool inner = bodyGoal && tx > Sx;   // 体の場所への目標で、体の側にある: 体の前へ寄せて近づける(外へ回り込まない)
            near = near || inner; ok = !near;
            if (Math.Abs(tu - lo) < LDRigSolverMath.DEG || inner) uu = lo;
            else if (Math.Abs(tu - hi) < LDRigSolverMath.DEG) uu = hi;
            else uu = near ? lo : hi;
            double a1 = au0 + uu, ex = Sx + L * Math.Cos(a1), ey = Sy + L * Math.Sin(a1);
            fl = LDRigSolverMath.Clamp(-LDRigSolverMath.Wrap(Math.Atan2(ty - ey, tx - ex) - a1), a, b);
        }
        u = uu; f = f0 - fl; return ok;
    }

    void Angles(double tx, double ty, out double u, out double f, out double k)
    {
        k = 1;
        if (P.restSnap > 0 && LDRigSolverMath.Hyp(tx - Cx, ty - Cy) <= P.restSnap * (L1 + l2)) { u = 0; f = 0; return; }
        if (AnglesAt(tx, ty, L1, out u, out f) || minScale >= 1) return;
        double a = 1, b = -1;
        for (int i = 1; i <= 16; i++) { double kk = 1 - (1 - minScale) * i / 16.0; if (AnglesAt(tx, ty, L1 * kk, out _, out _)) { b = kk; break; } a = kk; }
        if (b < 0) return;
        for (int i = 0; i < 12; i++) { double m = .5 * (a + b); if (AnglesAt(tx, ty, L1 * m, out _, out _)) b = m; else a = m; }
        k = b; AnglesAt(tx, ty, L1 * k, out u, out f);
    }

    // 前の角度から今の目標へ移る途中。行き過ぎても、可動域からは出さない
    void Between(ref double u, ref double f, double wU, double wF, double fromU, double fromF)
    {
        u = LDRigSolverMath.Clamp(fromU + (u - fromU) * wU, lo, hi);
        f = f0w - LDRigSolverMath.Clamp(f0w - (fromF + (f - fromF) * wF), Math.Min(flo, -P.elbowUp * LDRigSolverMath.DEG), fhi);
    }

    /// <summary>描かれた姿勢の、上腕の向き(真下から外へ、度)と、ひじの曲げ(度)。</summary>
    public double RestUpper { get { return au0 / LDRigSolverMath.DEG - 90; } }
    public double RestFlex { get { return f0w / LDRigSolverMath.DEG; } }
    /// <summary>手首の目標ではなく、角度で動かしているか。</summary>
    public bool direct;
    /// <summary>腕の角度を直に決めて1コマ進める。前腕は、体の前へも、外から上へも曲がる。</summary>
    public void StepAngles(double upper, double flex, double turnGoal, double wU, double wF, double fromU, double fromF, double dt)
    {
        const double D = LDRigSolverMath.DEG; direct = true; if (locked) return;
        double u = LDRigSolverMath.Clamp((90 + upper) * D - au0, lo, hi), f = f0w - LDRigSolverMath.Clamp(flex * D, Math.Min(flo, -P.elbowUp * D), fhi);
        double k = LDRigSolverMath.Ease(dt, P.directFollow), lim = P.armSpeed > 0 ? P.armSpeed * D * dt : 1e9;
        Between(ref u, ref f, wU, wF, fromU, fromF);   // 前の姿勢の角度から移る
        tu += LDRigSolverMath.Clamp(k * (u - tu), -lim, lim); tf += LDRigSolverMath.Clamp(k * (f - tf), -lim, lim); tk += k * (1 - tk); turn += k * (LDRigSolverMath.Clamp(turnGoal, hlo, hhi) - turn);
    }

    public void Step(double tx, double ty, double turnGoal, double dt, bool mix = false, double wU = 1, double wF = 1, double fromU = 0, double fromF = 0)
    {
        direct = mix;
        if (LDRigSolverMath.Hyp(tx - Sx, ty - Sy) >= 1e-6)
        {
            Angles(tx, ty, out double u, out double f, out double k1);
            if (mix) Between(ref u, ref f, wU, wF, fromU, fromF);
            double lim = P.armSpeed > 0 ? P.armSpeed * LDRigSolverMath.DEG * dt : 1e9, k = LDRigSolverMath.Ease(dt, P.armFollow);
            tu += LDRigSolverMath.Clamp(k * LDRigSolverMath.Wrap(u - tu), -lim, lim);
            tf += LDRigSolverMath.Clamp(k * (f - tf), -lim, lim);
            tk += k * (k1 - tk);
            if (tk < 1)
            {
                double half = .5 * -lo, floor = half > 1e-6 ? 1 - (1 - minScale) * LDRigSolverMath.Clamp(-tu / half, 0, 1) : 1;
                tk = Math.Min(Math.Max(tk, floor), 1);
            }
        }
        turn += LDRigSolverMath.Ease(dt, P.handFollow) * (LDRigSolverMath.Clamp(turnGoal, hlo, hhi) - turn);
    }

    public double Flex { get { return f0w - tf; } }

    /// <summary>そろえた座標での 肘・手首・当てる所・指先。</summary>
    public void Joints(out double ex, out double ey, out double wx, out double wy, out double cx, out double cy, out double tx, out double ty)
    {
        double a1 = au0 + tu; ex = Sx + L1 * tk * Math.Cos(a1); ey = Sy + L1 * tk * Math.Sin(a1);
        LDRigSolverMath.Rot(Wx - Ex, Wy - Ey, tu + tf, out wx, out wy); wx += ex; wy += ey;
        LDRigSolverMath.Rot(Cx - Ex, Cy - Ey, tu + tf, out cx, out cy); cx += ex; cy += ey;
        LDRigSolverMath.Rot(Tx - Wx, Ty - Wy, tu + tf + turn, out tx, out ty); tx += wx; ty += wy;
    }

    public void Reset() { tu = tf = turn = 0; tk = 1; bodyGoal = direct = false; SetContact(0); }
}

/// <summary>2本の骨の脚。足首の位置を守り、膝は外へ(または描いてある向きへ)曲げる。膝を前へ曲げた絵がある時(可動域に flex がある時)は、
/// 曲げる面を前へ回し、画面では太もも・すねを短く見せる(どの絵を使うかを選ぶための値を出す)。</summary>
public class LDRigSolverLeg
{
    public struct Out { public double u, k, a, s1, s2, d1, d2, overU, overK, overA, overD; }
    readonly LDRigSolverParams P;
    public readonly double Hx, Hy, Kx, Ky, Ax, Ay, L1, L2, f0;
    readonly double au0, dr, lo, hi, klo, khi, alo, ahi, flexU, flexK;
    /// <summary>膝を曲げる向き(1 で外、-1 で内)。</summary>
    public double side;
    /// <summary>膝を動かさない脚(膝や足が絵の外)。腰を引き止めず、足首の横の位置だけを守って腰と一緒に上下する。</summary>
    public readonly bool locked; readonly bool lockedFoot;   // 足首を動かさない時は、足はすねと一緒に傾く
    public double ru, rk, ra, s1 = 1, s2 = 1, d1, d2; double fx, fy, ft;

    public LDRigSolverLeg(double hx, double hy, double kx, double ky, double ax, double ay, double[] limU, double[] limK, double[] limA, double fu, double fk, LDRigSolverParams p)
    {
        const double D = LDRigSolverMath.DEG;
        P = p; Hx = hx; Hy = hy; Kx = kx; Ky = ky; Ax = ax; Ay = ay;
        L1 = LDRigSolverMath.Hyp(kx - hx, ky - hy); L2 = LDRigSolverMath.Hyp(ax - kx, ay - ky);
        au0 = Math.Atan2(ky - hy, kx - hx); f0 = -LDRigSolverMath.Wrap(Math.Atan2(ay - ky, ax - kx) - au0); dr = LDRigSolverMath.Hyp(ax - hx, ay - hy);
        lo = limU[0] * D; hi = limU[1] * D; klo = Math.Min(-p.kneeExt * D, f0 < 0 ? f0 : 0); khi = Math.Max(limK[1] * D, Math.Abs(f0)); alo = limA[0] * D; ahi = limA[1] * D;
        flexU = fu * D; flexK = fk * D; locked = limK[0] == limK[1]; lockedFoot = limA[0] == limA[1];
        side = p.kneeSide < 0 ? -1 : 1;   // 0(自動)の時は、両脚を見て LDRigSolverCore が決める
        fx = ax; fy = ay;
    }

    // 腰と足首の間が d の時の、膝の曲げ(外が正)と、まっすぐに近い所だけの小さな縮み
    void Bend(double d, out double ph, out double sc)
    {
        double f0s = f0 > 0 ? 1 : (f0 < 0 ? -1 : side), x = 1 - d / dr, c = P.legSoft;
        if (x <= 0)
        {
            double D = L1 + L2;   // 伸び切った先は、c の半分まで伸ばして足を離さない
            ph = f0s * LDRigSolverMath.FlexOf(L1, L2, Math.Min(d, D)); sc = LDRigSolverMath.Clamp(d / D, 1, 1 + .5 * c); return;
        }
        double xe = x;
        if (c > 0) { double q = x / c; xe = x - c * (1 - x) * q / Math.Pow(1 + q * q * q, 1 / 3.0); }   // 小さく腰が下がっただけなら縮みで受ける
        if (f0 * side >= 0) ph = side * LDRigSolverMath.FlexOf(L1, L2, dr * (1 - xe));
        else { double g = LDRigSolverMath.FlexOf(L1, L2, (L1 + L2) * (1 - xe)); ph = side * g + f0 * (1 - LDRigSolverMath.Smooth01(g / (4 * Math.Abs(f0)))); }
        sc = d / Math.Sqrt(L1 * L1 + L2 * L2 + 2 * L1 * L2 * Math.Cos(ph));
    }

    public void Solve(double hx, double hy, double pr, double tx, double ty, double tilt, out Out o)
    {
        const double D = LDRigSolverMath.DEG;
        double vx = tx - hx, vy = ty - hy, d = Math.Max(LDRigSolverMath.Hyp(vx, vy), 1e-6);
        double ph = f0, sc = 1; if (!locked) Bend(d, out ph, out sc);
        o.overK = Math.Abs(ph) - khi; double pc = locked ? ph : LDRigSolverMath.Clamp(ph, -khi, khi);
        double al = Math.Atan2(L2 * Math.Sin(pc), L1 + L2 * Math.Cos(pc)), be = pc - al, ca = al, cb = be, k1 = 1, k2 = 1; o.d1 = o.d2 = 0;
        if (ph > 0 && flexU > 0 && flexK > 0 && P.kneeForward > 0)
        {
            double sa = Math.Sin(al), sb = Math.Sin(be), top = Math.Max(Math.Max(sa, sb), 1e-9);
            double ss = Math.Min(Math.Sin(90 * D * LDRigSolverMath.Clamp(P.kneeForward, 0, 1)), Math.Sin(Math.Min(Math.Min(flexU, flexK * .5), 90 * D)) / top);
            ss *= LDRigSolverMath.Smooth01((ph - Math.Max(f0, 0)) / (15 * D));   // 絵に描いてある曲げは画面の中のまま。そこから曲げ始めると前へ回る
            double cs = Math.Sqrt(Math.Max(0, 1 - ss * ss));
            ca = Math.Atan2(sa * cs, Math.Cos(al)); k1 = LDRigSolverMath.Hyp(Math.Cos(al), sa * cs); o.d1 = Math.Asin(LDRigSolverMath.Clamp(sa * ss, -1, 1));
            cb = Math.Atan2(sb * cs, Math.Cos(be)); k2 = LDRigSolverMath.Hyp(Math.Cos(be), sb * cs); o.d2 = o.d1 + Math.Asin(LDRigSolverMath.Clamp(sb * ss, -1, 1));
        }
        double u0 = LDRigSolverMath.Wrap(Math.Atan2(vy, vx) + ca - au0 - pr); o.u = LDRigSolverMath.Clamp(u0, lo, hi); o.overU = Math.Abs(u0 - o.u);
        double pp = ca + cb;
        if (o.overU > 0 && !locked)
        {
            double a1 = au0 + pr + o.u, kx = hx + L1 * k1 * sc * Math.Cos(a1), ky = hy + L1 * k1 * sc * Math.Sin(a1);
            pp = LDRigSolverMath.Clamp(-LDRigSolverMath.Wrap(Math.Atan2(ty - ky, tx - kx) - a1), side > 0 ? klo : -khi, khi);
        }
        o.k = f0 - pp;
        double need = LDRigSolverMath.Wrap(tilt - (pr + o.u + o.k)); o.a = LDRigSolverMath.Clamp(need, alo, ahi);
        double raw = LDRigSolverMath.Wrap(tilt - (pr + u0 + f0 - ca - cb));   // はみ出しは、止める前の角度で数える(解く時になめらかに変わるように)
        o.overA = lockedFoot ? 0 : Math.Max(raw - ahi, alo - raw) - P.footTilt * D; o.s1 = k1 * sc; o.s2 = k2 * sc; o.overD = d - L1 - L2;
    }

    public void Step(double hx, double hy, double pr, double tx, double ty, double tilt, double U, double dt)
    {
        double k = LDRigSolverMath.Ease(dt, P.footFollow), dx = k * (tx - fx), dy = k * (ty - fy), n = LDRigSolverMath.Hyp(dx, dy), lim = P.footSpeed > 0 ? P.footSpeed * U * dt : 1e18;
        if (n > lim) { dx *= lim / n; dy *= lim / n; }
        fx += dx; fy += dy; ft += k * LDRigSolverMath.Wrap(tilt - ft);
        Solve(hx, hy, pr, fx, fy, ft, out Out o); s1 = o.s1; s2 = o.s2; d1 = o.d1; d2 = o.d2;
        lim = P.legSpeed > 0 ? P.legSpeed * LDRigSolverMath.DEG * dt : 1e9;
        ru += LDRigSolverMath.Clamp(o.u - ru, -lim, lim); rk += LDRigSolverMath.Clamp(o.k - rk, -lim, lim); ra += LDRigSolverMath.Clamp(o.a - ra, -lim, lim);
    }

    public void Joints(double hx, double hy, double pr, out double kx, out double ky, out double ax, out double ay)
    {
        double a1 = au0 + pr + ru; kx = hx + L1 * s1 * Math.Cos(a1); ky = hy + L1 * s1 * Math.Sin(a1);
        LDRigSolverMath.Rot(Ax - Kx, Ay - Ky, pr + ru + rk, out double vx, out double vy); ax = kx + vx * s2; ay = ky + vy * s2;
    }

    public void Reset() { ru = rk = ra = d1 = d2 = ft = 0; s1 = s2 = 1; fx = Ax; fy = Ay; }
}

public class LDRigSolverCore
{
    const double DEG = LDRigSolverMath.DEG;
    const int Iters = 20;
    static readonly string[] Sides = { "Left", "Right" };
    public readonly LDRigSolverParams P;
    readonly Dictionary<string, LDRigSolverBone> B = new Dictionary<string, LDRigSolverBone>();
    public readonly string[] names;                       // Hips, 背骨…, Neck, Head
    readonly double[] Jx, Jy; readonly int ns, chain, N, M; readonly double topX, topY, chinX, chinY;   // chin: あご(rig.json の Head の点)
    /// <summary>胴の長さ(腰から首の付け根まで、画素)。</summary>
    public readonly double U;
    public readonly double[] m = { 1, 1 };                // 画面の左にあれば 1、右なら -1
    public readonly LDRigSolverArm[] arms = new LDRigSolverArm[2];
    public readonly LDRigSolverLeg[] legs = new LDRigSolverLeg[2];
    readonly double[] rootX = new double[2], rootY = new double[2], clavX = new double[2], clavY = new double[2], hipX = new double[2], hipY = new double[2], toeX = new double[2], toeY = new double[2];
    readonly bool[] hasToe = new bool[2], hasClav = new bool[2];
    readonly double[] lo, hi, st;
    readonly int[] faceIndex; readonly double[] yawLim, pitchLim, faceShare, yawOut, pitchOut; readonly bool[] faceFree;
    /// <summary>今の胴の姿勢(腰の横・縦(胴の長さが 1)、腰の傾き、背骨…、首、頭、左右の肩の付け根。ラジアン)。</summary>
    public readonly double[] q;
    public double yaw, pitch;
    double[] goalQ, x, xn; readonly double[] zero;
    readonly double[] A, Px, Py;
    // 作業用
    double[] r, r2; readonly double[] grad, d, e, rhs; readonly double[,] J, JJ, H, L; readonly bool[] free, fr;
    readonly bool[] hasReach = new bool[2]; readonly double[] reachX = new double[2], reachY = new double[2], tgX = new double[2], tgY = new double[2];

    static double[] Lim(double[] v, double a, double b) { return v != null && v.Length >= 2 ? v : new[] { a, b }; }
    LDRigSolverBone Get(string n) { return B.TryGetValue(n, out var b) ? b : null; }
    static string Up(string n) { return n == "Neck" ? "UpperChest" : n == "UpperChest" ? "Chest" : n == "Chest" ? "Spine" : n == "Spine" ? "Hips" : null; }
    // 書いてある親の骨が無ければ、その上の標準の親へつなぐ(LDRigSkeleton と同じ)
    string Par(string n) { string p = B[n].parent; if (string.IsNullOrEmpty(p)) p = Up(n); while (p != null && !B.ContainsKey(p)) p = Up(p); return p; }
    static double Half(double[] v, double[] v2, double d) { var a = Has(v) ? v : Lim(v2, 0, 0); return Math.Max(d, Math.Min(Math.Abs(a[0]), Math.Abs(a[1]))); }
    static bool Has(double[] v) { return v != null && v.Length >= 2; }

    public LDRigSolverCore(IEnumerable<LDRigSolverBone> bones, LDRigSolverParams p = null)
    {
        P = p ?? new LDRigSolverParams();
        foreach (var b in bones) B[b.name] = b;
        foreach (var n in new[] { "Hips", "Neck", "Head" }) if (!B.ContainsKey(n)) throw new ArgumentException("全身の解き: 骨 " + n + " がありません");
        var ch = new List<string>(); string c = Par("Neck");
        while (c != null && c != "Hips" && ch.Count < 8) { ch.Insert(0, c); c = Par(c); }
        if (ch.Count == 0) throw new ArgumentException("全身の解き: 腰と首の間に背骨(Spine・Chest)がありません");
        ns = ch.Count; chain = ns + 3; names = new string[chain]; names[0] = "Hips"; for (int i = 0; i < ns; i++) names[1 + i] = ch[i]; names[ns + 1] = "Neck"; names[ns + 2] = "Head";
        Jx = new double[chain]; Jy = new double[chain]; for (int i = 0; i < chain; i++) { Jx[i] = B[names[i]].hx; Jy[i] = B[names[i]].hy; }
        topX = B["Head"].tx; topY = B["Head"].ty;
        // 頭は、あごの所ではなく頭蓋骨の付け根(耳の下の高さ)で回る。あごの点は、手を当てる所の基準として残す
        chinX = Jx[ns + 2]; chinY = Jy[ns + 2]; double ey = 0; int en = 0; foreach (var n in new[] { "LeftEye", "RightEye" }) if (B.ContainsKey(n)) { ey += B[n].hy; en++; }
        LDRigNeck.HeadPivot(chinX, chinY, topX, topY, en > 0 ? ey / en : double.NaN, P.headUp, out Jx[ns + 2], out Jy[ns + 2]);
        U = Math.Max(LDRigSolverMath.Hyp(Jx[ns + 1] - Jx[0], Jy[ns + 1] - Jy[0]), 1e-6);
        N = 7 + ns; M = N + 18; lo = new double[N]; hi = new double[N]; st = new double[N];
        lo[0] = -.6; hi[0] = .6; lo[1] = -.4; hi[1] = 1.2; Stiffness();
        var a = Lim(B["Hips"].rot, 0, 0); if (a[0] == a[1]) a = new[] { -P.limHipsRoll, P.limHipsRoll };   // 腰は親の無い骨なので、可動域が 0 と書いてあるのは「決めていない」と読む
        lo[2] = a[0] * DEG; hi[2] = a[1] * DEG;
        double s0 = 0, s1 = 0; for (int i = 0; i < ns; i++) { a = Lim(B[ch[i]].rot, -P.limSpine / ns, P.limSpine / ns); s0 += a[0]; s1 += a[1]; }
        s0 = Math.Min(1, P.limSpine / Math.Max(Math.Abs(s0), 1e-9)); s1 = Math.Min(1, P.limSpine / Math.Max(Math.Abs(s1), 1e-9));   // 背骨を合わせた横曲げの上限
        for (int i = 0; i < ns; i++) { a = Lim(B[ch[i]].rot, -P.limSpine / ns, P.limSpine / ns); lo[3 + i] = a[0] * s0 * DEG; hi[3 + i] = a[1] * s1 * DEG; }
        var nk = Lim(B["Neck"].rot, -P.limNeck, P.limNeck); double[] hd; double qn = P.neckShare;
        if (Has(B["Head"].rot)) hd = B["Head"].rot;
        else { hd = new[] { nk[0] * (1 - qn), nk[1] * (1 - qn) }; nk = new[] { nk[0] * qn, nk[1] * qn }; }   // 頭の範囲が無ければ、首の範囲を首と頭で分ける
        double c0 = Math.Min(1, P.limNeck / Math.Max(Math.Abs(nk[0] + hd[0]), 1e-9)), c1 = Math.Min(1, P.limNeck / Math.Max(Math.Abs(nk[1] + hd[1]), 1e-9));   // 首と頭を合わせた傾きの上限
        nk = new[] { nk[0] * c0, nk[1] * c1 }; hd = new[] { hd[0] * c0, hd[1] * c1 };
        int k = 3 + ns; lo[k] = nk[0] * DEG; hi[k] = nk[1] * DEG; lo[k + 1] = hd[0] * DEG; hi[k + 1] = hd[1] * DEG;
        double cx = Jx[ns + 1];
        for (int i = 0; i < 2; i++)
        {
            string s = Sides[i];
            LDRigSolverBone ua = Get(s + "UpperArm"), la = Get(s + "LowerArm"), ha = Get(s + "Hand"), ul = Get(s + "UpperLeg"), ll = Get(s + "LowerLeg"), fo = Get(s + "Foot"), rf = ua ?? ul;
            if (rf == null) continue;
            double w = m[i] = rf.hx <= cx ? 1 : -1;
            if (ua != null && la != null)
            {
                double wx = ha != null ? ha.hx : la.tx, wy = ha != null ? ha.hy : la.ty;
                arms[i] = new LDRigSolverArm(w * ua.hx, ua.hy, w * la.hx, la.hy, w * wx, wy, ha != null, ha != null ? w * ha.tx : 0, ha != null ? ha.ty : 0,
                    Lim(ua.rot, -40, 100), Lim(la.rot, 0, 135), Lim(ha != null ? ha.rot : null, -35, 20), P);
                rootX[i] = clavX[i] = ua.hx; rootY[i] = clavY[i] = ua.hy; var sh = Get(s + "Shoulder");
                if (sh != null) { hasClav[i] = true; clavX[i] = sh.hx; clavY[i] = sh.hy; a = Lim(sh.rot, -P.limClavDown, P.limClavUp); lo[5 + ns + i] = a[0] * DEG; hi[5 + ns + i] = a[1] * DEG; }
            }
            if (ul != null && ll != null)
            {
                double ax = fo != null ? fo.hx : ll.tx, ay = fo != null ? fo.hy : ll.ty;
                legs[i] = new LDRigSolverLeg(w * ul.hx, ul.hy, w * ll.hx, ll.hy, w * ax, ay, Lim(ul.rot, -15, 45), Lim(ll.rot, 0, 140), Lim(fo != null ? fo.rot : null, -20, 20), Lim(ul.flex, 0, 0)[1], Lim(ll.flex, 0, 0)[1], P);
                hipX[i] = ul.hx; hipY[i] = ul.hy; if (fo != null) { hasToe[i] = true; toeX[i] = fo.tx; toeY[i] = fo.ty; }
            }
        }
        // 膝を曲げる向き(自動): 両脚とも内へ曲げて描いてある時(内股)だけ内へ。片方だけなら描き方や測り方のゆれと見て外へ
        if (P.kneeSide == 0 && (legs[0] != null || legs[1] != null) && (legs[0] == null || legs[0].f0 < -8 * DEG) && (legs[1] == null || legs[1].f0 < -8 * DEG))
            for (int i = 0; i < 2; i++) if (legs[i] != null) legs[i].side = -1;
        // 顔の向きを受け持つ範囲。向きの違う絵が無ければ(範囲が無い・0)、頭だけが小さく受け持つ
        int nf = ns + 2; faceIndex = new int[nf]; yawLim = new double[nf]; pitchLim = new double[nf]; faceShare = new double[nf]; yawOut = new double[nf]; pitchOut = new double[nf]; faceFree = new bool[nf];
        for (int i = 0; i < nf; i++)
        {
            faceIndex[i] = chain - 1 - i; var b = B[names[faceIndex[i]]]; double f = i == 0 ? P.limFace : 0; faceShare[i] = i == 0 ? .5 : (i == 1 ? .3 : .2 / ns);
            yawLim[i] = Half(b.yaw, b.twist, f); pitchLim[i] = Half(b.pitch, b.flex, f);
        }
        q = new double[N]; goalQ = new double[N]; x = new double[N]; xn = new double[N]; zero = new double[N]; A = new double[chain]; Px = new double[chain]; Py = new double[chain];
        r = new double[M]; r2 = new double[M]; grad = new double[N]; d = new double[N]; e = new double[N]; rhs = new double[N]; J = new double[M, N]; JJ = new double[N, N]; H = new double[N, N]; L = new double[N, N]; free = new bool[N]; fr = new bool[N];
        Fk(q);
    }

    // 骨の硬さ(毎コマ設定から読む。動かしながら数を変えられるように)
    void Stiffness()
    {
        st[0] = P.stiffHips; st[1] = P.stiffHipsY; st[2] = P.stiffHipsRoll; for (int i = 0; i < ns; i++) st[3 + i] = P.stiffSpine * Math.Sqrt(ns / 2.0);
        st[3 + ns] = P.stiffNeck; st[4 + ns] = P.stiffHead; st[5 + ns] = st[6 + ns] = P.stiffClav;
    }

    /// <summary>すぐに基準姿勢へ戻す。</summary>
    public void Reset()
    {
        for (int i = 0; i < N; i++) q[i] = goalQ[i] = 0; yaw = pitch = 0;
        for (int i = 0; i < 2; i++) { if (arms[i] != null) arms[i].Reset(); if (legs[i] != null) legs[i].Reset(); }
        Fk(q);
    }

    // ---- 胴の形
    void Fk(double[] v)
    {
        double a = v[2], px = Jx[0] + v[0] * U, py = Jy[0] + v[1] * U; A[0] = a; Px[0] = px; Py[0] = py;
        for (int k = 1; k < chain; k++) { LDRigSolverMath.Rot(Jx[k] - Jx[k - 1], Jy[k] - Jy[k - 1], a, out double dx, out double dy); px += dx; py += dy; a += v[2 + k]; A[k] = a; Px[k] = px; Py[k] = py; }
    }
    void At(int k, double x0, double y0, out double ox, out double oy) { LDRigSolverMath.Rot(x0 - Jx[k], y0 - Jy[k], A[k], out ox, out oy); ox += Px[k]; oy += Py[k]; }

    // 腕の付け根の位置と、腕の親(肩の骨)の傾き
    void Shoulder(int i, double[] v, out double ox, out double oy, out double a)
    {
        At(ns, clavX[i], clavY[i], out ox, out oy); a = A[ns] + m[i] * v[5 + ns + i];
        LDRigSolverMath.Rot(rootX[i] - clavX[i], rootY[i] - clavY[i], a, out double dx, out double dy); ox += dx; oy += dy;
    }

    // ---- 胴を解く
    double Residuals(double[] v, LDRigSolverGoal g, double[] o)
    {
        Fk(v); int n = 0, hd = chain - 1; double w;
        for (int i = 0; i < N; i++) o[n++] = st[i] * v[i];
        w = P.headPos * g.headPosW; o[n] = w * (Px[hd] / U - T[0]); o[n + 1] = w * (Py[hd] / U - T[1]);
        o[n + 2] = P.headRoll * g.headRollW * (A[hd] - T[2]);
        w = P.hipsPos * g.hipsW; o[n + 3] = w * (v[0] - T[3]); o[n + 4] = w * (v[1] - T[4]);
        o[n + 5] = P.hipsRoll * g.hipsRollW * (v[2] - T[5]);
        double a = 0; for (int i = 0; i < ns; i++) a += v[3 + i];
        o[n + 6] = P.hipsRoll * g.leanW * (a - T[6]); n += 7;
        for (int i = 0; i < 2; i++)     // 腕の長さで届かない分だけ、体が付いてくる
        {
            double t = 0;
            if (hasReach[i]) { Shoulder(i, v, out double sx, out double sy, out _); double R = (arms[i].L1 + arms[i].l2) * P.reachStart; t = P.reachPull * LDRigSolverMath.Over((LDRigSolverMath.Hyp(reachX[i] - sx, reachY[i] - sy) - R) / U, .05); }
            o[n++] = t;
        }
        double sup = 0, sw = 0;
        for (int i = 0; i < 2; i++)     // 足を地面に残す: 脚の可動域を越える所へ腰を動かさない
        {
            var l = legs[i]; var f = g.feet[i]; o[n] = o[n + 1] = o[n + 2] = o[n + 3] = 0;
            if (l != null && f.planted > 0 && !l.locked)
            {
                At(0, hipX[i], hipY[i], out double hx, out double hy);
                l.Solve(m[i] * hx, hy, m[i] * v[2], l.Ax + m[i] * f.dx, l.Ay + f.dy, m[i] * f.tilt * DEG, out var s);
                w = P.legKeep * f.planted; double ee = 5 * DEG;
                o[n] = w * LDRigSolverMath.Over(s.overU, ee); o[n + 1] = w * LDRigSolverMath.Over(s.overK, ee); o[n + 2] = w * LDRigSolverMath.Over(s.overA, ee); o[n + 3] = w * LDRigSolverMath.Over(s.overD / U, .01);
                sup += f.planted * f.dx; sw += f.planted;
            }
            n += 4;
        }
        o[n] = 0;
        if (sw > 0)                     // 重さの真ん中を足の上に残す
        {
            double com = .35 * (Px[0] - Jx[0]) + .35 * (Px[ns + 1] - Jx[ns + 1]) + .3 * (Px[hd] - Jx[hd]);
            o[n] = P.balance * (com - sup / sw) / U;
        }
        double sum = 0; for (int i = 0; i < M; i++) sum += o[i] * o[i]; return sum;
    }

    // 胴の目標を、前のコマの答えから近い所に置き直す(T)。無理な所にある目標に引っ張られ過ぎず、毎コマ少しずつ近づく
    readonly double[] T = new double[7];
    void Aim(LDRigSolverGoal g)
    {
        double a = P.aimTurn * DEG; int hd = chain - 1; Fk(x);
        Near2(0, Px[hd] / U, Py[hd] / U, g.headX / U, g.headY / U); T[2] = A[hd] + LDRigSolverMath.Clamp(g.headRoll * DEG - A[hd], -a, a);
        Near2(3, x[0], x[1], g.hipsDx / U, g.hipsDy / U); T[5] = x[2] + LDRigSolverMath.Clamp(g.hipsRoll * DEG - x[2], -a, a);
        double l = 0; for (int i = 0; i < ns; i++) l += x[3 + i]; T[6] = l + LDRigSolverMath.Clamp(g.lean * DEG - l, -a, a);
    }
    void Near2(int o, double px, double py, double tx, double ty) { double dx = tx - px, dy = ty - py, n = LDRigSolverMath.Hyp(dx, dy), k = n > P.aimStep ? P.aimStep / n : 1; T[o] = px + dx * k; T[o + 1] = py + dy * k; }

    void SolveBody(LDRigSolverGoal g)
    {
        Array.Copy(goalQ, x, N); Aim(g); double cost = Residuals(x, g, r), c2;   // 前のコマの答えから続ける
        const double h = 1e-6; double mu = 1e-3;
        for (int it = 0; it < Iters; it++)
        {
            if (cost <= 1e-18) break;
            for (int j = 0; j < N; j++) { double keep = x[j]; x[j] = keep + h; Residuals(x, g, r2); x[j] = keep; for (int i = 0; i < M; i++) J[i, j] = (r2[i] - r[i]) / h; }
            for (int j = 0; j < N; j++)
            {
                double s = 0; for (int i = 0; i < M; i++) s += J[i, j] * r[i]; grad[j] = s;
                free[j] = !(hi[j] <= lo[j] || (x[j] <= lo[j] && s > 0) || (x[j] >= hi[j] && s < 0));
                for (int b = 0; b <= j; b++) { double t = 0; for (int i = 0; i < M; i++) t += J[i, j] * J[i, b]; JJ[j, b] = JJ[b, j] = t; }
            }
            bool done = true;
            for (int t = 0; t < 10; t++)            // うまく減るまで、歩幅を小さくする(mu を大きくする)
            {
                for (int j = 0; j < N; j++) { d[j] = 0; fr[j] = free[j]; }
                for (int pass = 0; pass < 4; pass++)   // 可動域の端に当たる骨は端に止め、残りの骨で解き直す
                {
                    for (int j = 0; j < N; j++)
                    {
                        for (int b = 0; b < N; b++) H[j, b] = fr[j] && fr[b] ? JJ[j, b] : 0;
                        H[j, j] = fr[j] ? JJ[j, j] * (1 + mu) + 1e-12 : 1; rhs[j] = 0;
                        if (fr[j]) { double s = -grad[j]; for (int b = 0; b < N; b++) if (!fr[b]) s -= JJ[j, b] * d[b]; rhs[j] = s; }
                    }
                    Cholesky(); bool hit = false;
                    for (int j = 0; j < N; j++) if (fr[j]) { d[j] = e[j]; if (x[j] + e[j] < lo[j] || x[j] + e[j] > hi[j]) { d[j] = LDRigSolverMath.Clamp(x[j] + e[j], lo[j], hi[j]) - x[j]; fr[j] = false; hit = true; } }
                    if (!hit) break;
                }
                for (int j = 0; j < N; j++) xn[j] = LDRigSolverMath.Clamp(x[j] + d[j], lo[j], hi[j]);
                c2 = Residuals(xn, g, r2);
                if (c2 < cost)
                {
                    double move = 0; for (int j = 0; j < N; j++) move = Math.Max(move, Math.Abs(xn[j] - x[j]));
                    done = move < 1e-9 || cost - c2 < 1e-15; Swap(ref x, ref xn); Swap(ref r, ref r2); cost = c2; mu *= .2; break;
                }
                mu = Math.Max(mu * 5, 1e-4);
            }
            if (done) break;
        }
        Array.Copy(x, goalQ, N);
    }

    static void Swap(ref double[] a, ref double[] b) { var t = a; a = b; b = t; }

    void Cholesky()
    {
        for (int i = 0; i < N; i++) for (int j = 0; j <= i; j++) { double v = H[i, j]; for (int k = 0; k < j; k++) v -= L[i, k] * L[j, k]; L[i, j] = i == j ? Math.Sqrt(Math.Max(v, 1e-30)) : v / L[j, j]; }
        for (int i = 0; i < N; i++) { double v = rhs[i]; for (int k = 0; k < i; k++) v -= L[i, k] * e[k]; e[i] = v / L[i, i]; }
        for (int i = N - 1; i >= 0; i--) { double v = e[i]; for (int k = i + 1; k < N; k++) v -= L[k, i] * e[k]; e[i] = v / L[i, i]; }
    }

    // ---- 手の目標
    void FromArm(int i, double x0, double y0, out double ox, out double oy)
    {
        Shoulder(i, q, out double sx, out double sy, out double a); LDRigSolverMath.Rot(m[i] * x0 - rootX[i], y0 - rootY[i], a, out ox, out oy); ox += sx; oy += sy;
    }
    void ToArm(int i, double x0, double y0, out double ox, out double oy)
    {
        Shoulder(i, q, out double sx, out double sy, out double a); LDRigSolverMath.Rot(x0 - sx, y0 - sy, -a, out ox, out oy); ox = m[i] * (ox + rootX[i]); oy += rootY[i];
    }

    /// <summary>体の場所(骨に沿って along、手の側へ outward)の、今の画面の位置。その骨が無ければ false。</summary>
    public bool Anchor(int i, LDRigSolverHand g, out double ox, out double oy)
    {
        ox = oy = 0; string part = g.anchor ?? ""; int side = -1;
        if (part.StartsWith("Own", StringComparison.Ordinal)) { side = i; part = part.Substring(3); } else if (part.StartsWith("Other", StringComparison.Ordinal)) { side = 1 - i; part = part.Substring(5); }
        double ax, ay, bx, by, pax, pay, pbx, pby;   // 元の骨の両端と、今の両端
        if (side < 0)
        {
            int k = Array.IndexOf(names, part); if (k < 0) return false;
            ax = k == chain - 1 ? chinX : Jx[k]; ay = k == chain - 1 ? chinY : Jy[k]; bx = k + 1 < chain ? Jx[k + 1] : topX; by = k + 1 < chain ? Jy[k + 1] : topY; At(k, ax, ay, out pax, out pay); At(k, bx, by, out pbx, out pby);
        }
        else
        {
            var a = arms[side]; var l = legs[side]; double w = m[side];
            if (a != null && (part == "UpperArm" || part == "LowerArm" || part == "Hand"))
            {
                a.Joints(out double ex, out double ey, out double wx, out double wy, out _, out _, out double tx, out double ty);
                if (part == "UpperArm") { ax = a.Sx; ay = a.Sy; bx = a.Ex; by = a.Ey; FromArm(side, a.Sx, a.Sy, out pax, out pay); FromArm(side, ex, ey, out pbx, out pby); }
                else if (part == "LowerArm") { ax = a.Ex; ay = a.Ey; bx = a.Wx; by = a.Wy; FromArm(side, ex, ey, out pax, out pay); FromArm(side, wx, wy, out pbx, out pby); }
                else { ax = a.Wx; ay = a.Wy; bx = a.Tx; by = a.Ty; FromArm(side, wx, wy, out pax, out pay); FromArm(side, tx, ty, out pbx, out pby); }
            }
            else if (l != null && (part == "UpperLeg" || part == "LowerLeg"))
            {
                At(0, hipX[side], hipY[side], out double hx, out double hy); l.Joints(w * hx, hy, w * A[0], out double kx, out double ky, out double fx, out double fy);
                if (part == "UpperLeg") { ax = l.Hx; ay = l.Hy; bx = l.Kx; by = l.Ky; pax = hx; pay = hy; pbx = w * kx; pby = ky; }
                else { ax = l.Kx; ay = l.Ky; bx = l.Ax; by = l.Ay; pax = w * kx; pay = ky; pbx = w * fx; pby = fy; }
            }
            else return false;
            ax *= w; bx *= w;
        }
        double sg = -(by - ay) * -m[i] >= 0 ? 1 : -1;    // 骨に直角な向きのうち、自分の側
        double dx = pbx - pax, dy = pby - pay;
        ox = pax + g.along * dx - sg * g.outward * dy; oy = pay + g.along * dy + sg * g.outward * dx; return true;
    }

    /// <summary>画面の点 → 胸に付いた点(胸が動いても一緒に動く。元絵の座標で表す)。</summary>
    public void ChestLocal(double x0, double y0, out double ox, out double oy) { LDRigSolverMath.Rot(x0 - Px[ns], y0 - Py[ns], -A[ns], out ox, out oy); ox += Jx[ns]; oy += Jy[ns]; }
    /// <summary>目標に当てている所(手首〜指先)の今の画面の位置。</summary>
    public void ContactPoint(int i, out double ox, out double oy) { arms[i].Joints(out _, out _, out _, out _, out double cx, out double cy, out _, out _); FromArm(i, cx, cy, out ox, out oy); }
    /// <summary>腕の目標(腕の親の中の、そろえた座標)。今の腕の部品(LDArmIK.SolveCanon)へそのまま渡せる。</summary>
    public void ArmTarget(int i, out double ox, out double oy) { ox = tgX[i]; oy = tgY[i]; }

    // ---- 1コマ進める
    public void Step(LDRigSolverGoal g, double dt)
    {
        Stiffness();
        for (int i = 0; i < 2; i++)
        {
            hasReach[i] = false; var h = g.hands[i]; var a = arms[i]; if (a == null) continue;
            a.SetContact(h.contact);
            if (h.kind == 1)
            {
                Fk(zero); Shoulder(i, zero, out double sx, out double sy, out _);
                double dx = h.x - sx, dy = h.y - sy, dd = LDRigSolverMath.Hyp(dx, dy), R = (a.L1 + a.l2) * P.reachStart, ee = Math.Min(dd, R + P.reachCap * U * LDRigSolverMath.Smooth01(h.blend));
                if (dd > 1e-9 && ee > R) { hasReach[i] = true; reachX[i] = sx + dx * ee / dd; reachY[i] = sy + dy * ee / dd; }
            }
        }
        SolveBody(g);
        double k = LDRigSolverMath.Ease(dt, P.bodyFollow), la = P.bodySpeed > 0 ? P.bodySpeed * DEG * dt : 1e9, lp = P.hipsSpeed > 0 ? P.hipsSpeed * dt : 1e9;
        for (int j = 0; j < N; j++) { double lim = j < 2 ? lp : la; q[j] += LDRigSolverMath.Clamp(k * (goalQ[j] - q[j]), -lim, lim); }
        yaw += LDRigSolverMath.Clamp(k * (g.yaw - yaw), -la / DEG, la / DEG); pitch += LDRigSolverMath.Clamp(k * (g.pitch - pitch), -la / DEG, la / DEG);
        Fk(q);
        // 手の目標は、動いた後の体の上で決める(両手とも、相手の腕は前のコマの形で見る)
        for (int i = 0; i < 2; i++)
        {
            var h = g.hands[i]; var a = arms[i]; if (a == null) continue;
            double px = 0, py = 0; bool ok = false;
            if (h.kind == 1) { px = h.x; py = h.y; ok = true; } else if (h.kind == 2) ok = Anchor(i, h, out px, out py);
            if (!ok) FromArm(i, a.Cx, a.Cy, out px, out py);
            if (h.blend < 1 && !h.mix) { double t = LDRigSolverMath.Smooth01(h.blend); At(ns, h.fromX, h.fromY, out double fx, out double fy); px = fx + (px - fx) * t; py = fy + (py - fy) * t; }
            ToArm(i, px, py, out tgX[i], out tgY[i]);
        }
        for (int i = 0; i < 2; i++) if (arms[i] != null) { var h = g.hands[i]; var a = arms[i]; a.bodyGoal = h.kind == 2; if (h.kind == 4) a.StepAngles(h.upper, h.flex, -h.turn * DEG, h.wU, h.wF, h.fromU, h.fromF, dt); else a.Step(tgX[i], tgY[i], -h.turn * DEG, dt, h.mix && h.blend < 1, h.wU, h.wF, h.fromU, h.fromF); }
        for (int i = 0; i < 2; i++)
        {
            var l = legs[i]; var f = g.feet[i]; if (l == null) continue;
            At(0, hipX[i], hipY[i], out double hx, out double hy); l.Step(m[i] * hx, hy, m[i] * A[0], l.Ax + m[i] * f.dx, l.Ay + f.dy + (l.locked ? hy - l.Hy : 0), m[i] * f.tilt * DEG, U, dt);
        }
    }

    // ---- 答え
    /// <summary>腰のずれ(画素)。</summary>
    public void HipsOffset(out double dx, out double dy) { dx = q[0] * U; dy = q[1] * U; }

    /// <summary>全部の骨の答えを o に入れる(o は使い回せる)。</summary>
    public void Bones(List<LDRigSolverPose> o)
    {
        o.Clear();
        LDRigSolverMath.Share(yaw, yawLim, faceShare, yawOut, faceFree); LDRigSolverMath.Share(pitch, pitchLim, faceShare, pitchOut, faceFree);
        for (int k = 0; k < chain; k++) { int f = chain - 1 - k; bool face = f < yawOut.Length; Put(o, names[k], q[2 + k], q[2 + k], face ? pitchOut[f] : 0, face ? yawOut[f] : 0, 1); }
        for (int i = 0; i < 2; i++)
        {
            var a = arms[i]; var l = legs[i]; double w = m[i]; bool left = i == 0;
            if (a != null)
            {
                double c = q[5 + ns + i]; if (hasClav[i]) Put(o, left ? "LeftShoulder" : "RightShoulder", c, w * c, 0, 0, 1);
                Put(o, left ? "LeftUpperArm" : "RightUpperArm", a.tu, w * a.tu, 0, 0, a.tk); Put(o, left ? "LeftLowerArm" : "RightLowerArm", -a.tf, w * a.tf, 0, 0, 1);
                if (a.hasTip) Put(o, left ? "LeftHand" : "RightHand", -a.turn, w * a.turn, 0, 0, 1);
            }
            if (l != null)
            {
                Put(o, left ? "LeftUpperLeg" : "RightUpperLeg", l.ru, w * l.ru, l.d1 / DEG, 0, l.s1); Put(o, left ? "LeftLowerLeg" : "RightLowerLeg", -l.rk, w * l.rk, l.d2 / DEG, 0, l.s2);
                if (hasToe[i]) Put(o, left ? "LeftFoot" : "RightFoot", l.ra, w * l.ra, 0, 0, 1);
            }
        }
    }
    static void Put(List<LDRigSolverPose> o, string n, double rot, double turn, double flex, double twist, double scale) { o.Add(new LDRigSolverPose { name = n, rot = rot / DEG, turn = turn / DEG, flex = flex, twist = twist, scale = scale }); }

    /// <summary>体の真ん中の骨の、元絵での関節の位置。</summary>
    public bool RestPoint(string bone, out double ox, out double oy) { int k = Array.IndexOf(names, bone); ox = k >= 0 ? Jx[k] : 0; oy = k >= 0 ? Jy[k] : 0; return k >= 0; }

    /// <summary>棒人間用: 骨の元の点と先の点(画面、画素)。その骨が無ければ false。</summary>
    public bool Segment(string bone, out double ax, out double ay, out double bx, out double by)
    {
        ax = ay = bx = by = 0; int k = Array.IndexOf(names, bone);
        if (k >= 0) { ax = Px[k]; ay = Py[k]; At(k, k + 1 < chain ? Jx[k + 1] : topX, k + 1 < chain ? Jy[k + 1] : topY, out bx, out by); return true; }
        int i = bone.StartsWith("Left", StringComparison.Ordinal) ? 0 : 1; string part = bone.Substring(i == 0 ? 4 : 5); var a = arms[i]; var l = legs[i]; double w = m[i];
        if (part == "Shoulder" || part == "UpperArm" || part == "LowerArm" || part == "Hand")
        {
            if (a == null) return false;
            a.Joints(out double ex, out double ey, out double wx, out double wy, out _, out _, out double tx, out double ty);
            if (part == "Shoulder") { At(ns, clavX[i], clavY[i], out ax, out ay); Shoulder(i, q, out bx, out by, out _); }
            else if (part == "UpperArm") { Shoulder(i, q, out ax, out ay, out _); FromArm(i, ex, ey, out bx, out by); }
            else if (part == "LowerArm") { FromArm(i, ex, ey, out ax, out ay); FromArm(i, wx, wy, out bx, out by); }
            else { FromArm(i, wx, wy, out ax, out ay); FromArm(i, tx, ty, out bx, out by); }
            return true;
        }
        if (l == null) return false;
        At(0, hipX[i], hipY[i], out double hx, out double hy); l.Joints(w * hx, hy, w * A[0], out double kx, out double ky, out double fx, out double fy);
        if (part == "UpperLeg") { ax = hx; ay = hy; bx = w * kx; by = ky; return true; }
        if (part == "LowerLeg") { ax = w * kx; ay = ky; bx = w * fx; by = fy; return true; }
        if (part == "Foot" && hasToe[i]) { ax = w * fx; ay = fy; LDRigSolverMath.Rot(toeX[i] - w * l.Ax, toeY[i] - l.Ay, A[0] + w * (l.ru + l.rk + l.ra), out double dx, out double dy); bx = ax + dx; by = ay + dy; return true; }
        return false;
    }
}
