// 立体のスカートの計算だけ(絵・Unity の部品は LDSkirt)。単位は m・kg・秒。x は画面の右、y は上、z は見る人の側。
//   スカートを、腰から下がる1枚の筒(前は絵の横の分け数、後ろは少し粗く)とみて、立体の布として動かす。
//   1コマを細かく分けて、そのたびに1回ずつつなぎを直す(XPBD の small steps)。くり返しを増やすより、伸びと揺れが正しくなる。
//   布に効く物:
//     重さ … 布の面積あたりの重さ。裾には、縁取り・フリルの重さを足す(遠くへ引っぱられ、ゆっくり戻る)
//     空気 … 三角ごとに、面に垂直な動きには強く(1.17)、面に沿った動きには弱く(.02)効く。布がふくらむ・ひるがえる・ふわっと落ちるのはこれで出る
//             式は Physika(voyager-so/physika、MIT または Apache-2.0)の cloth/src/solver.cpp の「breeze」から(Copyright (c) 2026 Nullframe, Inc.、MIT。条文は LD_claude/Skirt3D/LICENSES.txt)。布の重さも同じ所の実測表(絹 .088 kg/m2)を目安にした
//     チュール … 表の布の内側で形を支える、張りのある薄い層。表の布は内側へは入れないが、外へは自由に浮く(2枚重ね)
//     腰に付いて行く … 速く動いた時に、腰のすぐ下の布だけが置いていかれて伸びるのを防ぐ。腰に近いほど体と一緒に動かす
//     引きひも … 腰からの布の長さより遠くへは行かない
//   解き方の正しさは、NeDO(zhojyu/nedo、Apache-2.0)の学習済みモデルで同じスカートを計算した物と比べて確かめた(LD_claude/Skirt3D/README.md)。
using System;

namespace Openeko
{
    /// <summary>立体の点・向き</summary>
    public struct LDV3
    {
        public float x, y, z;
        public LDV3(float x, float y, float z) { this.x = x; this.y = y; this.z = z; }
        public static LDV3 operator +(LDV3 a, LDV3 b) { a.x += b.x; a.y += b.y; a.z += b.z; return a; }
        public static LDV3 operator -(LDV3 a, LDV3 b) { a.x -= b.x; a.y -= b.y; a.z -= b.z; return a; }
        public static LDV3 operator *(LDV3 a, float k) { a.x *= k; a.y *= k; a.z *= k; return a; }
        public static float Dot(LDV3 a, LDV3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
        public static LDV3 Cross(LDV3 a, LDV3 b) { return new LDV3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
        public float Length { get { return (float)Math.Sqrt(x * x + y * y + z * z); } }
    }

    /// <summary>腰の場所と向き。turn: 体の軸まわりの回り(ラジアン)、tilt: 画面の中の傾き(ラジアン、左回りが正)</summary>
    public struct LDHip
    {
        public LDV3 at; public float tilt, turn;
        public LDV3 Out(LDV3 p) { return new LDFrame(this).Out(p); }
        public LDV3 In(LDV3 p) { return new LDFrame(this).In(p); }
        public static LDHip Mix(LDHip a, LDHip b, float k) { return new LDHip { at = a.at + (b.at - a.at) * k, tilt = a.tilt + (b.tilt - a.tilt) * k, turn = a.turn + (b.turn - a.turn) * k }; }
    }

    /// <summary>腰の向きの sin・cos を1度だけ求めた物(点の数だけくり返すため)</summary>
    public struct LDFrame
    {
        readonly LDV3 at; readonly float ct, st, c, s;
        public LDFrame(LDHip h) { at = h.at; ct = (float)Math.Cos(h.turn); st = (float)Math.Sin(h.turn); c = (float)Math.Cos(h.tilt); s = (float)Math.Sin(h.tilt); }
        /// <summary>腰から見た向き → 世界の向き</summary>
        public LDV3 Turn(LDV3 p) { float x = ct * p.x + st * p.z; return new LDV3(c * x - s * p.y, s * x + c * p.y, ct * p.z - st * p.x); }
        public LDV3 Out(LDV3 p) { p = Turn(p); p.x += at.x; p.y += at.y; p.z += at.z; return p; }
        public LDV3 In(LDV3 p) { float dx = p.x - at.x, dy = p.y - at.y, dz = p.z - at.z, x = c * dx + s * dy; return new LDV3(ct * x - st * dz, c * dy - s * dx, st * x + ct * dz); }
    }

    /// <summary>布の種類。選ぶと、下の数字がその布の値に入れ替わる(その後、1つずつ直してよい)</summary>
    public enum LDCloth
    {
        [UnityEngine.InspectorName("軽い布(はじめの値)")] Light, [UnityEngine.InspectorName("シフォン(薄くて、ふわふわ)")] Chiffon, [UnityEngine.InspectorName("サテン(つやがあり、とろっと流れる)")] Satin,
        [UnityEngine.InspectorName("綿(少し張りがある)")] Cotton, [UnityEngine.InspectorName("制服のひだ(縦の筋が通る)")] Pleats, [UnityEngine.InspectorName("厚手(デニム・ウール)")] Heavy
    }

    [Serializable]
    public class LDSkirtFabric
    {
        /// <summary>その布の値を入れる</summary>
        public void Use(LDCloth kind)
        {
            switch (kind)
            {   //                       軽さ  重さ   裾     空気  縦横   ななめ 折れ  縦の張り 余り  こもる チュール 落ち着き こすれ 風
                case LDCloth.Chiffon: Put(1.1f, .05f, .004f, 2f, 1200f, 3f, .4f, 7f, 1.4f, 2.5f, 1.1f, .5f, 2f, .35f); break;
                case LDCloth.Satin: Put(.8f, .14f, .015f, 1.3f, 1500f, 3f, .5f, 6f, .8f, 1.5f, 1.1f, .5f, 2f, .2f); break;
                case LDCloth.Cotton: Put(.75f, .13f, .01f, 1.5f, 1500f, 16f, 3f, 25f, .6f, 1.5f, 1.6f, .6f, 3f, .2f); break;
                case LDCloth.Pleats: Put(.9f, .15f, .012f, 1.6f, 1500f, 5f, .6f, 50f, 1.3f, 2f, 1.5f, .6f, 2f, .2f); break;
                case LDCloth.Heavy: Put(.4f, .32f, .02f, 1f, 3000f, 60f, 14f, 60f, .3f, 1f, 2.2f, .8f, 5f, .1f); break;
                default: Put(1f, .08f, .008f, 1.8f, 1500f, 6f, .8f, 12f, 1f, 2f, 1.3f, .5f, 2f, .25f); break;
            }
        }
        void Put(float light, float weight, float hem, float air, float stretch, float shear, float bend, float pleat, float flare, float cup, float tulle, float calm, float rub, float breeze)
        {
            this.light = light; this.weight = weight; hemWeight = hem; this.air = air; this.stretch = stretch; this.shear = shear; this.bend = bend; this.pleat = pleat; this.flare = flare; this.cup = cup; this.tulle = tulle; tulleCalm = calm; this.rub = rub; this.breeze = breeze;
        }
        [LDLabel("軽さ(0 = 重いサテン、1 = 軽い布、1.5 = 羽のよう)。ほかの数字はそのまま、全体をまとめて変える", 0f, 2f)] public float light = 1f;
        [LDLabel("布の重さ(kg/m2。絹 0.09・綿 0.15・デニム 0.35)", .02f, .8f)] public float weight = .08f;
        [LDLabel("裾の重さ(kg/m。縁取りやフリルの分。大きいほど大きく振れて、ゆっくり戻る)", 0f, .3f)] public float hemWeight = .008f;
        [LDLabel("空気の濃さ(1 = ふつうの空気。大きいほど、ふくらんで、ふわっと落ちる)", 0f, 8f)] public float air = 1.8f;
        [LDLabel("重力(1 = 地球)", .02f, 2f)] public float gravity = .18f;
        [LDLabel("縦横の伸びにくさ(N/m)", 50f, 5000f)] public float stretch = 1500f;
        [LDLabel("ななめの伸びにくさ(N/m。小さいほど、しなやか)", .5f, 300f)] public float shear = 6f;
        [LDLabel("折れにくさ(N/m。小さいほど、細かく波打つ)", 0f, 60f)] public float bend = .8f;
        [LDLabel("ひだに隠れている布の余り(0 = 無し、.5 = 裾が1.5倍まで広がる。大きいほど、跳ねた時や回った時にふわっと開く)", 0f, 3f)] public float flare = 1f;
        [LDLabel("ひだの縦の張り(N/m。大きいほど、縦の筋が通り、横へ折れてふくらまない)", 0f, 120f)] public float pleat = 12f;
        [LDLabel("中にこもる空気(大きいほど、開いた裾がふわっと遅れて閉じる)", 0f, 12f)] public float cup = 2f;
        [LDLabel("布どうしのこすれ(大きいほど、細かい震えが早く消える)", 0f, 30f)] public float rub = 2f;
        [LDLabel("そよ風(m/秒)", 0f, 6f)] public float breeze = .25f;
        [LDLabel("チュールの張り(1秒に揺れる回数。大きいほど、描いた形を保つ)", .2f, 8f)] public float tulle = 1.3f;
        [LDLabel("チュールの落ち着き(1 = 行き過ぎない)", .05f, 2f)] public float tulleCalm = .5f;
        [LDLabel("腰の近くが体に付いて行く割合(速く動いた時に、腰の布が置いていかれない)", 0f, 1f)] public float waistFollow = .35f;
        [LDLabel("1コマを何回に分けて計算するか", 2, 30)] public int steps = 8;
        [NonSerialized] public bool bare;   // 検査用: チュール・引きひも・空気を外し、布だけを落とす
    }

    public sealed class LDSkirtCore
    {
        public readonly int front, ring, rows;          // 前の横の分け数、1周の点の数、縦の分け数
        public readonly LDV3[] rest;                    // 描いた形(腰から見た場所)
        public readonly LDV3[] x, v, liner;             // 表の布の場所と速さ、チュールの場所(どれも世界)
        public LDSkirtFabric f;
        public LDHip hip; LDFrame now; public LDV3 wind;
        /// <summary>折れ重なった布を、チュールの形へ引き戻す強さ(0〜1)。つまんで持ち上げた布をはなした後だけ使う</summary>
        public float recall; public float time;
        /// <summary>止まってからの静まり方(0〜1)。ひだに余りのある布は、止まっていてもゆっくりさまよう事があるので、体が止まってしばらくしたら、その時の形で休ませる(そよ風では揺れる)</summary>
        public float hushed;
        /// <summary>裾を引いて張っている度合い(0〜1)。張っている布では、ひだの余りが伸びきって、引いた所につられて全体が上がる</summary>
        public float taut;

        readonly LDV3[] was, linerV, normal, mean, keep; bool kept; readonly float[] area, hemLen, w, wl, follow, omega, span; readonly int[] tri;
        struct Link { public int a, b; public float len, far, wide, low; public int kind; }
        readonly Link[] links; readonly int[] star; readonly LDV3[] gust, last; bool odd;
        // つまんでいる所: 0 = マウス、1・2 = 左右の手。布の点1つと、そのまわりの付いて行く割合
        struct Pin { public int node; public LDV3 at; public float[] w; }
        readonly Pin[] pins = { new Pin { node = -1 }, new Pin { node = -1 }, new Pin { node = -1 } };

        public int At(int c, int r) { return r * ring + ((c % ring) + ring) % ring; }

        /// <param name="rest">1周 ring 点 × (rows+1) 段。0 段目は腰(体に付く)。点 0〜front が前(画面の左から右)、残りが後ろ(右から左)</param>
        public LDSkirtCore(LDV3[] rest, int front, int ring, int rows, LDSkirtFabric fabric)
        {
            this.rest = rest; this.front = front; this.ring = ring; this.rows = rows; f = fabric; int n = rest.Length;
            x = (LDV3[])rest.Clone(); v = new LDV3[n]; liner = (LDV3[])rest.Clone(); linerV = new LDV3[n]; was = new LDV3[n]; normal = new LDV3[n]; mean = new LDV3[n]; keep = new LDV3[n]; area = new float[n]; hemLen = new float[n]; w = new float[n]; wl = new float[n]; follow = new float[n]; omega = new float[n]; span = new float[n];
            var t = new int[6 * ring * rows]; int k = 0;
            for (int r = 0; r < rows; r++) for (int c = 0; c < ring; c++)
                {
                    int a = At(c, r), b = At(c + 1, r), d = At(c, r + 1), e = At(c + 1, r + 1);
                    // ななめの向きを1マスおきに替える(左右で違うくせを付けない)
                    if (((r + c) & 1) == 0) { t[k++] = a; t[k++] = d; t[k++] = b; t[k++] = b; t[k++] = d; t[k++] = e; } else { t[k++] = a; t[k++] = d; t[k++] = e; t[k++] = a; t[k++] = e; t[k++] = b; }
                }
            tri = t; gust = new LDV3[ring]; last = new LDV3[n];
            for (int i = 0; i < t.Length; i += 3) { var q = LDV3.Cross(rest[t[i + 1]] - rest[t[i]], rest[t[i + 2]] - rest[t[i]]); float s = q.Length / 6f; for (int j = 0; j < 3; j++) { area[t[i + j]] += s; normal[t[i + j]] = normal[t[i + j]] + q; } }
            for (int i = 0; i < n; i++) { float l = normal[i].Length; normal[i] = l > 1e-12f ? normal[i] * (1f / l) : new LDV3(0f, 0f, 1f); }
            for (int c = 0; c < ring; c++) hemLen[At(c, rows)] = .5f * ((rest[At(c + 1, rows)] - rest[At(c, rows)]).Length + (rest[At(c - 1, rows)] - rest[At(c, rows)]).Length);
            for (int c = 0; c < ring; c++) for (int r = 1; r <= rows; r++) span[At(c, r)] = span[At(c, r - 1)] + (rest[At(c, r)] - rest[At(c, r - 1)]).Length;
            var L = new System.Collections.Generic.List<Link>(); Action<int, int, int> add = (a, b, kind) => L.Add(new Link { a = a, b = b, len = (rest[a] - rest[b]).Length, kind = kind });
            for (int r = 1; r <= rows; r++) for (int c = 0; c < ring; c += 2) add(At(c, r), At(c + 1, r), 0);
            for (int r = 1; r <= rows; r++) for (int c = 1; c < ring; c += 2) add(At(c, r), At(c + 1, r), 0);
            for (int r = 1; r <= rows; r++) for (int c = 0; c < ring; c++) { add(At(c, r - 1), At(c, r), 0); add(At(c, r - 1), At(c + 1, r), 1); add(At(c + 1, r - 1), At(c, r), 1); }
            for (int r = 1; r <= rows; r++) for (int c = 0; c < ring; c++) { add(At(c - 1, r), At(c + 1, r), 2); if (r >= 2) add(At(c, r - 2), At(c, r), 3); }
            links = L.ToArray();
            // つなぎごとの、横向きの分の長さと高さ(0 = 腰、1 = 裾)。ひだが開いた時に、どこまで長くなってよいかを決める
            for (int i = 0; i < links.Length; i++)
            {
                int a = links[i].a, b = links[i].b, ca = a % ring, cb = b % ring, ra = a / ring, rb = b / ring, gap = ((cb - ca) % ring + ring) % ring; if (gap > ring / 2) { ca = cb; gap = ring - gap; } float side = 0f;
                for (int q = 0; q < gap; q++) side += .5f * ((rest[At(ca + q + 1, ra)] - rest[At(ca + q, ra)]).Length + (rest[At(ca + q + 1, rb)] - rest[At(ca + q, rb)]).Length); links[i].wide = side * side; links[i].low = .5f * (ra + rb) / rows;
            }
            star = new int[4 * n]; for (int r = 0; r <= rows; r++) for (int c = 0; c < ring; c++) { int i = At(c, r); star[4 * i] = At(c - 1, r); star[4 * i + 1] = At(c + 1, r); star[4 * i + 2] = At(c, Math.Max(0, r - 1)); star[4 * i + 3] = At(c, Math.Min(rows, r + 1)); }
            Weigh();
        }

        // 調整の値から、点ごとの重さなどを決め直す(再生中に数字を変えても効くように、毎コマ呼ぶ)
        void Weigh()
        {
            float cloth = Math.Max(.01f, f.weight), loose = Math.Max(0f, f.flare * f.light * (1f - taut)); for (int i = 0; i < links.Length; i++) { float e = 1f + loose * links[i].low; links[i].far = (float)Math.Sqrt(links[i].len * links[i].len + links[i].wide * (e * e - 1f)); }
            for (int r = 0; r <= rows; r++)
            {
                float t = r / (float)rows;
                for (int c = 0; c < ring; c++)
                {
                    int i = At(c, r); w[i] = r == 0 ? 0f : 1f / (area[i] * cloth + hemLen[i] * Math.Max(0f, f.hemWeight)); wl[i] = r == 0 ? 0f : 1f / (area[i] * .6f * cloth);
                    follow[i] = Math.Min(1f, Math.Max(0f, f.waistFollow)) * (1f - t) * (1f - t); omega[i] = 6.2831853f * Math.Max(.1f, f.tulle) * (1f + 2.5f * (1f - t) * (1f - t));
                }
            }
        }

        /// <summary>描いた形に戻して、止める</summary>
        public void Reset(LDHip h) { hip = h; now = new LDFrame(h); for (int i = 0; i < x.Length; i++) { x[i] = liner[i] = h.Out(rest[i]); v[i] = linerV[i] = mean[i] = last[i] = new LDV3(); } for (int i = 0; i < pins.Length; i++) pins[i].node = -1; }

        public void Hold(int slot, int node, float[] weights) { pins[slot].node = node; pins[slot].w = weights; pins[slot].at = x[node]; }
        public void HoldAt(int slot, LDV3 p) { pins[slot].at = p; }
        public void Release(int slot) { pins[slot].node = -1; }
        public int Held(int slot) { return pins[slot].node; }
        public bool AnyHeld { get { foreach (var q in pins) if (q.node >= 0) return true; return false; } }

        /// <summary>計算の網の三角・裾の重さ(検査用)</summary>
        public int[] Triangles { get { return tri; } }
        public float[] HemMass() { var m = new float[hemLen.Length]; for (int i = 0; i < m.Length; i++) m[i] = hemLen[i] * f.hemWeight; return m; }

        static float Wave(float t, float a) { return .6f * (float)Math.Sin(1.13f * t + a) + .4f * (float)Math.Sin(2.71f * t + 2.3f * a + 1f); }

        /// <summary>腰を next へ動かしながら、dt 秒すすめる</summary>
        public void Step(float dt, LDHip next)
        {
            if (dt <= 0f) return; Weigh(); int S = Math.Max(1, f.steps), n = x.Length; float h = dt / S; LDHip from = hip, a = hip; if (hushed <= 0f) kept = false; else if (!kept) { kept = true; for (int i = ring; i < n; i++) keep[i] = now.In(x[i]); } float g = -9.81f * f.gravity * (float)Math.Pow(4, 1 - f.light), rho = 1.2f * Math.Max(0f, f.air), calm = Math.Max(0f, f.tulleCalm), rub = Math.Min(.5f, f.rub * h);
            for (int s = 1; s <= S; s++)
            {
                LDHip b = LDHip.Mix(from, next, s / (float)S); LDFrame A = new LDFrame(a), B = new LDFrame(b); time += h;
                // 1) 腰に近い布は、体と一緒に動かす(速さは付けない)
                for (int i = ring; i < n; i++)
                {
                    float k = follow[i]; if (k > 0f) { var p = B.Out(A.In(x[i])); x[i] = x[i] + (p - x[i]) * k; }
                    // チュール: 腰に付いた、張りのある層
                    var goal = B.Out(rest[i]); var gv = (goal - A.Out(rest[i])) * (1f / h); float o = omega[i], z = 2f * calm * o * h, den = 1f / (1f + z + o * o * h * h);
                    linerV[i] = (linerV[i] + (goal - liner[i]) * (o * o * h) + gv * z) * den; liner[i] = liner[i] + linerV[i] * h;
                }
                for (int i = 0; i < ring; i++) { x[i] = liner[i] = B.Out(rest[i]); v[i] = new LDV3(); }
                // 2) 空気: 三角ごと。風から見た布の動きを、面に垂直な分と沿った分に分ける
                if (rho > 0f) Air(h, rho);
                // 3) 重さ、こすれ、進める
                float back = recall * 300f * h, slow = recall * 12f * h, hush = Math.Min(.5f, hushed * 6f * h); for (int i = ring; i < n; i++) { if (recall > 0f) v[i] = v[i] + (liner[i] - x[i]) * back - (v[i] - linerV[i]) * slow; if (hush > 0f) v[i] = v[i] + (B.Out(keep[i]) - x[i]) * (60f * hushed * h) - (v[i] - linerV[i]) * hush; v[i].y += g * h; was[i] = x[i]; }
                if (rub > 0f) for (int i = ring; i < n; i++) { int q = 4 * i; var m = (v[star[q]] + v[star[q + 1]] + v[star[q + 2]] + v[star[q + 3]]) * .25f; if (star[q + 2] >= ring) v[i] = v[i] + (m - v[i]) * rub; }
                for (int i = ring; i < n; i++) x[i] = x[i] + v[i] * h;
                // 4) つなぎ・チュール・引きひも・つまみ
                Solve(h); if (!f.bare) { Lean(B); Tether(); }
                Pinch();
                float ih = 1f / h; for (int i = ring; i < n; i++) { var now = (x[i] - was[i]) * ih; mean[i] = (now + last[i]) * .5f; last[i] = now; v[i] = now + (mean[i] - now) * .25f; }   // 空気が見る速さは2回の平均。つなぎを直す順を毎回逆にするので、1回ごとの速さには行って戻る細かい震えが乗る。その震えだけを弱める分も、ここで混ぜる
                a = b;
            }
            hip = next; now = new LDFrame(hip);
        }

        void Air(float h, float rho)
        {
            float br = f.breeze, cup = 1f + Math.Max(0f, f.cup); for (int c = 0; c < ring; c++) { var g = wind; if (br > 0f) { float ph = .22f * c; g.x += br * Wave(time, ph); g.y += .3f * br * Wave(1.3f * time, ph + 4f); g.z += br * Wave(.9f * time, 1.7f * ph + 2f); } gust[c] = g; }
            for (int i = 0; i < tri.Length; i += 3)
            {
                int a = tri[i], b = tri[i + 1], c = tri[i + 2]; var q = LDV3.Cross(x[b] - x[a], x[c] - x[a]); float l = q.Length; if (!(l > 1e-12f)) continue; var nrm = q * (1f / l);
                var u = gust[(i / 6) % ring] - (mean[a] + mean[b] + mean[c]) * (1f / 3f); float un = LDV3.Dot(u, nrm), across = 1.17f * Math.Abs(un) * (un > 0f ? cup : 1f), along = .02f * u.Length, k = rho * l * .25f / 3f * h;   // 1/2 ρ・面積(l/2)を3点へ
                var d = u * along + nrm * ((across - along) * un);
                if (w[a] > 0f) v[a] = v[a] + d * Math.Min(k * w[a], .5f / (across + 1e-6f)); if (w[b] > 0f) v[b] = v[b] + d * Math.Min(k * w[b], .5f / (across + 1e-6f)); if (w[c] > 0f) v[c] = v[c] + d * Math.Min(k * w[c], .5f / (across + 1e-6f));
            }
        }

        void Solve(float h)
        {
            float ih2 = 1f / (h * h), pull = ih2 / Math.Max(1f, f.stretch), push = pull * 40f, shear = ih2 / Math.Max(.01f, f.shear), bend = f.bend > 0f ? ih2 / f.bend : -1f, pleat = f.pleat > 0f ? ih2 / f.pleat : -1f; odd = !odd; int m = links.Length;
            for (int q = 0; q < m; q++)
            {
                int k = odd ? q : m - 1 - q, a = links[k].a, b = links[k].b, kind = links[k].kind; float dx = x[b].x - x[a].x, dy = x[b].y - x[a].y, dz = x[b].z - x[a].z, len = (float)Math.Sqrt(dx * dx + dy * dy + dz * dz); if (!(len > 1e-9f)) continue;
                float c = len - links[k].len; if (c > 0f) { c = len - links[k].far; if (c < 0f) continue; } float soft = kind == 0 ? (c > 0f ? pull : push) : kind == 1 ? shear : kind == 2 ? bend : pleat, wa = w[a], wb = w[b]; if (soft < 0f || wa + wb <= 0f) continue;
                c /= len * (wa + wb + soft); wa *= c; wb *= c; x[a].x += dx * wa; x[a].y += dy * wa; x[a].z += dz * wa; x[b].x -= dx * wb; x[b].y -= dy * wb; x[b].z -= dz * wb;
            }
        }

        // 表の布は、チュールより内側へ入らない(外へは自由に浮く)
        void Lean(LDFrame b)
        {
            for (int i = ring; i < x.Length; i++)
            {
                var q = b.Turn(normal[i]);
                float d = LDV3.Dot(x[i] - liner[i], q); if (d >= 0f) continue; float k = -d / (w[i] + wl[i]); x[i] = x[i] + q * (k * w[i]); var m = q * (-k * wl[i]); liner[i] = liner[i] + m; linerV[i] = linerV[i] + m * (.5f * f.steps * 60f);
            }
        }

        void Tether()
        {
            for (int r = 1; r <= rows; r++) for (int c = 0; c < ring; c++) { int i = At(c, r), p = At(c, 0); var d = x[i] - x[p]; float l = d.Length, lim = 1.02f * span[i]; if (l > lim) x[i] = x[p] + d * (lim / l); }
        }

        void Pinch()
        {
            foreach (var q in pins)
            {
                if (q.node < 0) continue; float dx = q.at.x - x[q.node].x, dy = q.at.y - x[q.node].y; var k = q.w; for (int i = ring; i < x.Length; i++) { float a = k[i]; if (a > 0f) { x[i].x += dx * a; x[i].y += dy * a; } }
            }
        }

        /// <summary>腰から見た、表の布の場所</summary>
        public LDV3 Local(int i) { return now.In(x[i]); }
        public float Fastest() { float m = 0f; for (int i = ring; i < v.Length; i++) m = Math.Max(m, v[i].Length); return m; }
    }
}
