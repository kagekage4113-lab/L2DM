// 1つの部品の絵(腕・脚・首・胴など)の網目を、つながった関節の列で曲げる。関節ごとの曲げ方は LDRigHinge.cs の LDRigJoint。
// Unity の型を使わない。Python の写しは ld/rig/hinge.py の Chain。
//   作り方: LDRigChain.FromBones(骨, 部品が使う骨の名前の列, 付け根を体に留めるか) → FitLengths → Bind(網目) → Pose(回転)
//   例: 脚 = {LeftUpperLeg, LeftLowerLeg, LeftFoot} 付け根あり。首 = {Neck, Head} 付け根あり。胴 = {Hips, Spine, Chest} 付け根なし(絵ごと腰に付ける)。
using System;

public sealed class LDRigChain
{
    // 隣り合う関節の伸び縮みする所の合計は、間の骨の長さのこの割合までにする(重なって網目が折れるのを防ぐ)
    const float ShareOfBone = .95f;
    // 腕・脚の付け根で体へつながる向き: 骨の反対の向きから体の中心の側へこの角度(度)。
    //   採用済みの腕(下げた腕で、右上 50 度)と同じ傾き。親の骨の位置の測り方のばらつきに左右されないよう、絵の骨の向きだけで決める
    public const float RootInwardDegrees = 40f;

    public readonly int Count;
    public readonly string[] boneNames;                 // 関節の先の骨の名前(無ければ null)
    public readonly float[] px, py;                     // 関節の点(基準姿勢)
    public readonly float[] ux, uy, fx, fy;             // 親の向き・子の向き(基準姿勢)
    public readonly float[] half;                       // 関節の太さの半分
    public readonly LDRigBendSetting[] settings;        // 曲げ方(値を変えたら次の Pose から効く。childOnTop は Bind し直す)
    public readonly float[] fit;                        // 伸び縮みする長さに掛ける割合(FitLengths が決める。1 = そのまま)

    float[] x0, y0; sbyte[] forced; float[] ease; int n;
    readonly LDRigJoint[] js;
    public int[] Pieces { get; private set; }           // 頂点の部分(0 = 付け根の親、k = k 番目の関節より先)
    public int[] DrawTris { get; private set; }         // 重なりの順に並べた三角形
    // 付け根の切り口を体に留める強さと、切り口の外向き(LDRigSeam.SeamWeights。null なら留めない)
    public float[] seam, seamNx, seamNy;

    // jx,jy: 関節の点(元から先の順)。(bodyX,bodyY): 最初の関節から親(体)への向き。(tipX,tipY): 最後の骨の先の点。halves: 関節の太さの半分
    public LDRigChain(float[] jx, float[] jy, float bodyX, float bodyY, float tipX, float tipY, float[] halves, LDRigBendSetting[] st, string[] names = null)
    {
        Count = jx.Length; if (Count == 0) throw new ArgumentException("関節がありません");
        px = (float[])jx.Clone(); py = (float[])jy.Clone(); half = (float[])halves.Clone(); settings = (LDRigBendSetting[])st.Clone(); boneNames = names ?? new string[Count];
        ux = new float[Count]; uy = new float[Count]; fx = new float[Count]; fy = new float[Count]; fit = new float[Count]; js = new LDRigJoint[Count];
        for (int j = 0; j < Count; j++)
        {
            fit[j] = 1f; half[j] = Math.Max(half[j], 1e-4f);
            fx[j] = (j + 1 < Count ? px[j + 1] : tipX) - px[j]; fy[j] = (j + 1 < Count ? py[j + 1] : tipY) - py[j];
            if (j == 0) { ux[j] = bodyX; uy[j] = bodyY; } else { ux[j] = px[j - 1] - px[j]; uy[j] = py[j - 1] - py[j]; }
            // 長さの無い骨は、相手の向きのまっすぐ先とみなす
            if (fx[j] == 0f && fy[j] == 0f) { fx[j] = -ux[j]; fy[j] = -uy[j]; }
            if (ux[j] == 0f && uy[j] == 0f) { ux[j] = -fx[j]; uy[j] = -fy[j]; }
            if (fx[j] == 0f && fy[j] == 0f) throw new ArgumentException("関節 " + j + " の骨の向きが決まりません");
        }
    }

    // 骨から作る。bones: 部品が使う骨の名前(元から先の順)。
    //   pinRoot: true なら最初の骨の付け根でも曲げる(付け根の親 = 体は動かない。絵は体の側に置く: 腕・脚・首)。
    //            false なら最初の骨は絵ごと動く(胴 = Hips から)
    public static LDRigChain FromBones(LDRigSkeleton sk, string[] bones, bool pinRoot)
    {
        int s = pinRoot ? 0 : 1, m = bones.Length - s; if (m <= 0) throw new ArgumentException("曲げる関節がありません");
        var jx = new float[m]; var jy = new float[m]; var hw = new float[m]; var st = new LDRigBendSetting[m]; var nm = new string[m];
        for (int k = 0; k < m; k++)
        {
            int i = sk.Index(bones[k + s]); if (i < 0) throw new ArgumentException("骨がありません: " + bones[k + s]);
            var b = sk.bones[i]; var kind = LDRigBones.Kind(b.name);
            jx[k] = b.headX; jy[k] = b.headY; hw[k] = b.width * .5f; nm[k] = b.name;
            st[k] = kind != null ? kind.bend : new LDRigBendSetting(LDRigBend.Hinge, .5f, 1f, 2f, true);
        }
        // 付け根で体へつながる向き。絵ごと動く部品(胴)は、最初の骨(腰)の関節への向き
        int r = sk.Index(bones[s]); var rb = sk.bones[r]; float bx, by;
        if (pinRoot) RootDirection(rb.tailX - rb.headX, rb.tailY - rb.headY, sk.ImageSide(r), RootInwardDegrees, out bx, out by);
        else { var hip = sk.bones[sk.Index(bones[0])]; bx = hip.headX - jx[0]; by = hip.headY - jy[0]; }
        var last = sk.bones[sk.Index(bones[bones.Length - 1])];
        return new LDRigChain(jx, jy, bx, by, last.tailX, last.tailY, hw, st, nm);
    }

    // 付け根で体へつながる向き: 骨の向き (fx,fy) の反対から、体の中心の側へ inward 度傾けた向き。side: 骨が画面の左(-1)・右(+1)・真ん中(0)
    public static void RootDirection(float fx, float fy, int side, float inward, out float bx, out float by)
    {
        float t = -side * LDRigHinge.Deg(inward), c = (float)Math.Cos(t), q = (float)Math.Sin(t);
        bx = -c * fx + q * fy; by = -q * fx - c * fy;
    }

    // 骨が短い所で、隣り合う関節の伸び縮みする所が重ならないように長さを縮める(足りている所は変えない)
    public void FitLengths()
    {
        for (int j = 0; j < Count; j++) fit[j] = 1f;
        for (int j = 0; j + 1 < Count; j++)
        {
            float d = (float)Math.Sqrt((px[j + 1] - px[j]) * (px[j + 1] - px[j]) + (py[j + 1] - py[j]) * (py[j + 1] - py[j]));
            float sum = Zone(j) + Zone(j + 1); if (sum <= ShareOfBone * d) continue;
            float k = ShareOfBone * d / sum; fit[j] = Math.Min(fit[j], k); fit[j + 1] = Math.Min(fit[j + 1], k);
        }
    }
    // 関節から片側へ伸び縮みする長さ
    float Zone(int j) => settings[j].length * half[j] * (settings[j].bend == LDRigBend.Arc ? .5f : 1f);

    // 網目(基準姿勢の頂点と三角形)を結び付ける。頂点がどの骨の持ち物かと、描く順を決める
    public void Bind(float[] x, float[] y, int[] tris)
    {
        x0 = x; y0 = y; n = x.Length; forced = new sbyte[n * Count]; ease = new float[n * Count]; Pieces = new int[n];
        MakeJoints(null);
        for (int v = 0; v < n; v++)
        {
            int k = NearestBone(x[v], y[v]);   // 0 = 付け根の親、k = k-1 番目の関節から先の骨
            for (int j = 0; j < Count; j++)
            {
                bool c = js[j].IsChild(x[v], y[v]);
                // その関節につながる骨の持ち物なら二等分線で分ける。もっと離れた骨の持ち物なら、二等分線で反対側に見えてもその骨の側にする
                //   (曲がった姿勢で描かれた手足で、別の骨の所が関節の線の向こう側へ回り込んでいる時のため)
                //   しなりは絵のどこでもなめらかにつながる式なので、持ち主の骨では分けない(胴の横の腕などに段を作らない)
                bool soft = settings[j].bend == LDRigBend.Arc;
                if (soft) { } else if (k > j + 1 && !c) forced[v * Count + j] = 1; else if (k < j && c) forced[v * Count + j] = -1;
                // もっと離れた骨の持ち物は、その関節の近くだけで伸び縮みさせ、離れるほど固く動かす(曲がって描かれた手足の先が、離れた関節の伸び縮みを受けないように)
                float near = (settings[j].length * fit[j] + 1f) * half[j], dx = x[v] - px[j], dy = y[v] - py[j];
                ease[v * Count + j] = soft || k == j || k == j + 1 ? 1f : 1f - LDRigHinge.Smooth(LDRigHinge.Clamp01((float)Math.Sqrt(dx * dx + dy * dy) / near - 1f));
                if (forced[v * Count + j] > 0 || (forced[v * Count + j] == 0 && c)) Pieces[v] = j + 1;
            }
        }
        var rank = new int[Count + 1]; for (int j = 0; j < Count; j++) rank[j + 1] = rank[j] + (settings[j].childOnTop ? 1 : -1);
        DrawTris = tris == null ? null : LDRigHinge.SortForDraw(tris, Pieces, rank);
    }

    // 基準姿勢で一番近い骨(付け根の親と最後の骨は先が無いものとして遠くまで伸ばす)
    int NearestBone(float x, float y)
    {
        int best = 0; float bd = float.MaxValue;
        for (int k = 0; k <= Count; k++)
        {
            int o = k == 0 ? 0 : k - 1; float vx = k == 0 ? ux[0] : fx[o], vy = k == 0 ? uy[0] : fy[o], l2 = vx * vx + vy * vy, dx = x - px[o], dy = y - py[o];
            float t = Math.Max((dx * vx + dy * vy) / l2, 0f); if (k > 0 && k < Count) t = Math.Min(t, 1f);
            float ex = dx - t * vx, ey = dy - t * vy, d = ex * ex + ey * ey;
            if (d < bd) { bd = d; best = k; }
        }
        return best;
    }

    // しなりを自動で伸ばしてよい片側の長さ: 隣の関節までの半分まで
    float Room(int j)
    {
        float r = float.MaxValue;
        for (int q = j - 1; q <= j; q++)
            if (q >= 0 && q + 1 < Count) r = Math.Min(r, ShareOfBone * .5f * (float)Math.Sqrt((px[q + 1] - px[q]) * (px[q + 1] - px[q]) + (py[q + 1] - py[q]) * (py[q + 1] - py[q])));
        return r;
    }

    void MakeJoints(float[] rot)
    {
        for (int j = 0; j < Count; j++)
        {
            var s = settings[j]; float r = rot == null ? 0f : rot[j];
            js[j] = s.bend == LDRigBend.Arc
                ? LDRigJoint.MakeArc(px[j], py[j], ux[j], uy[j], fx[j], fy[j], r, s.length * fit[j], half[j], Room(j))
                : LDRigJoint.Make(px[j], py[j], ux[j], uy[j], fx[j], fy[j], r, s.round, s.squeeze, s.length * fit[j], half[j], s.full);
        }
    }

    // rot: 関節ごとの回転(親に比べた回転、ラジアン、画面の時計回りが正)。ox,oy: 動かした頂点。先の関節から順に動かす
    // onTop: true なら、ox,oy に入っている今の点(ほかの物が先に動かした後の点)の上に、この曲げを足す
    public void Pose(float[] rot, float[] ox, float[] oy, bool onTop = false)
    {
        if (x0 == null) throw new InvalidOperationException("先に Bind してください");
        MakeJoints(rot);
        for (int v = 0; v < n; v++)
        {
            float rx = x0[v], ry = y0[v], x = onTop ? ox[v] : rx, y = onTop ? oy[v] : ry;
            for (int j = Count - 1; j >= 0; j--)
            {
                if (rot[j] == 0f) continue;   // 曲げていない関節は何も変えない(基準姿勢は絵のまま)
                int f = forced[v * Count + j];
                if (f != 0) js[j].Rigid(f > 0, ref x, ref y); else js[j].Map(rx, ry, ref x, ref y, ease[v * Count + j]);
            }
            ox[v] = x; oy[v] = y;
        }
        if (seam != null) LDRigHinge.PinSeam(x0, y0, ox, oy, seam, seamNx, seamNy, DrawTris, Pieces);
    }

    // 今の結び付きで、動かした頂点 ox,oy の裏返った三角形の数(境目をまたぐ物は除く)と面積の比の最小
    public int CountFlips(float[] ox, float[] oy, out float min) => LDRigHinge.CountFlips(DrawTris, Pieces, x0, y0, ox, oy, out min);

    // 関節 joint だけを limit(ラジアン、符号つき)へ向けて曲げた時に、三角形が裏返らない一番大きい角度(limit まで。steps 段で調べる)
    public float SafeAngle(int joint, float limit, int steps = 12)
    {
        var r = new float[Count]; var ox = new float[n]; var oy = new float[n]; float ok = 0f;
        for (int i = 1; i <= steps; i++)
        {
            r[joint] = limit * i / steps; Pose(r, ox, oy);
            if (CountFlips(ox, oy, out _) > 0) return ok;
            ok = r[joint];
        }
        return ok;
    }

    // 関節での絵の太さの半分(px): 骨に垂直な線の上で、関節から両側へ不透明な所が続く長さの平均。関節が絵の外なら 0
    //   alpha: 上の行から 0〜255。(x,y): 絵の上の関節の位置(px)。(dx,dy): 骨の向き(曲がっている所では親子の向きの間)
    public static float MeasureHalf(byte[] alpha, int w, int h, float x, float y, float dx, float dy)
    {
        float l = (float)Math.Sqrt(dx * dx + dy * dy); if (l < 1e-6f) return 0f;
        float nx = -dy / l, ny = dx / l; int run = 0;
        if (!Opaque(alpha, w, h, x, y)) return 0f;
        for (int s = -1; s <= 1; s += 2) for (int t = 1; t < w + h && Opaque(alpha, w, h, x + s * t * nx, y + s * t * ny); t++) run++;
        return (run + 1) * .5f;
    }
    static bool Opaque(byte[] a, int w, int h, float x, float y)
    {
        int ix = (int)Math.Floor(x), iy = (int)Math.Floor(y);
        return ix >= 0 && iy >= 0 && ix < w && iy < h && a[iy * w + ix] >= 128;
    }
}
