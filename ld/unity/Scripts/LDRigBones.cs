// 体の骨の形(LD_claude/Rig/設計.md の3章)。名前は Unity の HumanBodyBones(VRM・VRIK と同じ)。
// Unity の型を使わない。Python の写しは ld/rig/bones.py(表が同じかは rig_core_check.sh で比べる)。
// 座標は元絵の画素(y は下向き)。回転はラジアン、正は画面で時計回り(LDRigHinge と同じ)。
//
// 可動域の「度」は人の動きの向きで書く。画面の回転へ直すのは LDRigSkeleton.ImageSign:
//   腕・脚の付け根: 正 = 外へ(体から離れる)、負 = 内へ。
//   肘: 正 = 曲げる(前腕が体の中心の側から上がる)、負 = 反り。手首: 正 = 親指側、負 = 小指側。
//   膝: 正 = 曲げる(すねが外へ上がる向きを標準とし、横から見た絵などで逆なら骨の flip を立てる)。足首: 正 = つま先が外へ。
//   首・頭・背骨: 正 = 画面で時計回り(画面の右へ傾く)。
using System;
using System.Collections.Generic;

// 曲げ方の種類
public enum LDRigBend
{
    Hinge = 0,   // 突き合わせ(肩・肘・手首・股関節・膝・足首)
    Arc = 1,     // しなり(首・背骨)
}

// 1つの関節の曲げ方の設定(長さは関節の太さの半分の倍)
[Serializable]
public struct LDRigBendSetting
{
    public LDRigBend bend;
    public float round;       // 突き合わせ: 外側の角の丸み
    public float squeeze;     // 突き合わせ: 内側の押しつぶし
    public float length;      // 突き合わせ: 片側の伸び縮みする長さ。しなり: 円弧にする長さ(支点をはさんだ全体)
    public bool childOnTop;   // 重なった時に、先の側を手前に描く
    public float full;        // 突き合わせ: 深く曲げた時に外側の肉をふくらませる量(太さの半分の倍。0 で無し)
    public LDRigBendSetting(LDRigBend bend, float round, float squeeze, float length, bool childOnTop, float full = 0f) { this.bend = bend; this.round = round; this.squeeze = squeeze; this.length = length; this.childOnTop = childOnTop; this.full = full; }
}

// 骨の種類ごとの標準(左右で共通)
public sealed class LDRigBoneKind
{
    public string name, parent;        // 左右のある骨は Left・Right を付けない名前
    public bool paired;
    public float rotMin, rotMax;       // 画面の中(方法A)の可動域(度)
    public float flexMin, flexMax;     // 奥・手前(方法B/C)の可動域(度)。素材がある時だけ使う
    public int outward;                // 正の角度が、画面の左側にある骨で時計回り(+1)か反時計回り(-1)か。左右の無い骨は常に +1
    public LDRigBendSetting bend;
}

public static class LDRigBones
{
    static LDRigBoneKind K(string name, string parent, bool paired, float r0, float r1, float f0, float f1, int outward, LDRigBend b, float round, float squeeze, float len, bool top, float full = 0f)
        => new LDRigBoneKind { name = name, parent = parent, paired = paired, rotMin = r0, rotMax = r1, flexMin = f0, flexMax = f1, outward = outward, bend = new LDRigBendSetting(b, round, squeeze, len, top, full) };

    // 親が先に来る順。背骨の ±20 度は Spine と Chest で、首の ±30 度は Neck と Head で半分ずつ受け持つ
    public static readonly LDRigBoneKind[] Kinds =
    {
        K("Hips",       null,         false,   0f,   0f,   0f,   0f,  1, LDRigBend.Hinge, 0f,  1f, 1f, true),
        K("Spine",      "Hips",       false, -10f,  10f,   0f,  15f,  1, LDRigBend.Arc,   0f,  1f, 2f, true),
        K("Chest",      "Spine",      false, -10f,  10f,   0f,  15f,  1, LDRigBend.Arc,   0f,  1f, 2f, true),
        K("UpperChest", "Chest",      false,   0f,   0f,   0f,   0f,  1, LDRigBend.Arc,   0f,  1f, 2f, true),
        K("Neck",       "UpperChest", false, -15f,  15f, -12f,  17f,  1, LDRigBend.Arc,   0f,  1f, 2f, true),
        K("Head",       "Neck",       false, -15f,  15f, -13f,  18f,  1, LDRigBend.Arc,   0f,  1f, 2f, true),
        K("Eye",        "Head",       true,    0f,   0f,   0f,   0f,  1, LDRigBend.Hinge, 0f,  1f, 1f, true),
        K("Shoulder",   "UpperChest", true,   -5f,  15f,   0f,   0f,  1, LDRigBend.Hinge, 1f,  1f, 2f, true),
        K("UpperArm",   "Shoulder",   true,  -40f, 100f,   0f,  40f,  1, LDRigBend.Hinge, 1f,  1f, 2f, true),
        K("LowerArm",   "UpperArm",   true,   -5f, 135f,   0f,   0f, -1, LDRigBend.Hinge, .5f, 1f, 3f, true),
        K("Hand",       "LowerArm",   true,  -35f,  20f,   0f,   0f, -1, LDRigBend.Hinge, 0f,  1f, 1f, true),
        K("UpperLeg",   "Hips",       true,  -15f,  45f,   0f,  90f,  1, LDRigBend.Hinge, 1f,  1f, 2f, true),
        K("LowerLeg",   "UpperLeg",   true,    0f, 140f,   0f, 130f,  1, LDRigBend.Hinge, 1.2f, 1f, 3f, false, .5f),
        K("Foot",       "LowerLeg",   true,  -20f,  20f, -30f,  30f,  1, LDRigBend.Hinge, .5f, 1f, 1f, true),
        K("Toes",       "Foot",       true,    0f,   0f,   0f,   0f,  1, LDRigBend.Hinge, 0f,  1f, 1f, true),
    };

    // 骨の名前(HumanBodyBones)を全部、親が先に来る順で返す
    public static string[] AllNames()
    {
        var o = new List<string>();
        foreach (var k in Kinds) { if (!k.paired) o.Add(k.name); else { o.Add("Left" + k.name); o.Add("Right" + k.name); } }
        return o.ToArray();
    }

    // 左右を外した種類の名前と、左右(-1 = Left、+1 = Right、0 = 無し)
    public static string KindName(string bone, out int side)
    {
        side = 0;
        if (bone == null) return null;
        if (bone.StartsWith("Left", StringComparison.Ordinal)) { side = -1; return bone.Substring(4); }
        if (bone.StartsWith("Right", StringComparison.Ordinal)) { side = 1; return bone.Substring(5); }
        return bone;
    }

    // 骨の種類(知らない名前は null)
    public static LDRigBoneKind Kind(string bone)
    {
        string n = KindName(bone, out int side);
        foreach (var k in Kinds) if (k.name == n) return k.paired == (side != 0) ? k : null;
        return null;
    }

    // 標準の親の名前(無ければ null)
    public static string Parent(string bone)
    {
        var k = Kind(bone); if (k == null || k.parent == null) return null;
        KindName(bone, out int side); var p = Find(k.parent);
        return p != null && p.paired ? (side < 0 ? "Left" : "Right") + k.parent : k.parent;
    }
    static LDRigBoneKind Find(string kind) { foreach (var k in Kinds) if (k.name == kind) return k; return null; }
}

// 骨1本(rig.json の bones と同じ中身)
[Serializable]
public sealed class LDRigBone
{
    public string name, parent;
    public float headX, headY, tailX, tailY;   // 関節の点(支点)と先の点(元絵の画素)
    public float width;                         // 関節での太さ(画素)
    public bool estimated; public float confidence = 1f;
    public float rotMin, rotMax;                // 画面の中の可動域(度、人の動きの向き)
    public bool flip;                           // 正の角度の向きを標準と逆にする(横から見た絵の膝など)

    public LDRigBone() { }
    // 可動域は標準の値を入れる
    public LDRigBone(string name, float hx, float hy, float tx, float ty, float width)
    {
        this.name = name; parent = LDRigBones.Parent(name); headX = hx; headY = hy; tailX = tx; tailY = ty; this.width = width;
        var k = LDRigBones.Kind(name); if (k != null) { rotMin = k.rotMin; rotMax = k.rotMax; }
    }
}

// 骨の集まり。親子をたどり、角度から骨の今の位置を出す
public sealed class LDRigSkeleton
{
    public readonly LDRigBone[] bones;      // 親が先に来る順
    public readonly int[] parent;           // 親の番号(-1 = 無し)。親の骨が無い時は、その上の骨へつなぐ
    readonly Dictionary<string, int> index = new Dictionary<string, int>();
    readonly int[] sign;

    public LDRigSkeleton(IEnumerable<LDRigBone> list)
    {
        var src = new List<LDRigBone>(list); var names = new HashSet<string>();
        foreach (var b in src) if (!names.Add(b.name)) throw new ArgumentException("同じ名前の骨があります: " + b.name);
        // 親(無ければその上の標準の親)を先に並べる
        var par = new Dictionary<string, string>();
        foreach (var b in src)
        {
            string p = string.IsNullOrEmpty(b.parent) ? LDRigBones.Parent(b.name) : b.parent;
            while (p != null && !names.Contains(p)) p = LDRigBones.Parent(p);
            par[b.name] = p;
        }
        var order = new List<LDRigBone>(); var done = new HashSet<string>();
        while (order.Count < src.Count)
        {
            int before = order.Count;
            foreach (var b in src) if (!done.Contains(b.name) && (par[b.name] == null || done.Contains(par[b.name]))) { order.Add(b); done.Add(b.name); }
            if (order.Count == before) throw new ArgumentException("骨の親子が輪になっています");
        }
        bones = order.ToArray(); parent = new int[bones.Length]; sign = new int[bones.Length];
        for (int i = 0; i < bones.Length; i++) index[bones[i].name] = i;
        for (int i = 0; i < bones.Length; i++) parent[i] = par[bones[i].name] == null ? -1 : index[par[bones[i].name]];
        for (int i = 0; i < bones.Length; i++) sign[i] = SignOf(i);
    }

    public int Index(string name) => name != null && index.TryGetValue(name, out int i) ? i : -1;

    // 人の動きの向きの度 → 画面の回転(時計回りが正)の符号
    public int ImageSign(int bone) => sign[bone];
    int SignOf(int i)
    {
        var b = bones[i]; var k = LDRigBones.Kind(b.name); int f = b.flip ? -1 : 1;
        if (k == null || !k.paired) return f;
        return f * k.outward * -ImageSide(i);
    }

    // 骨が画面のどちら側にあるか(-1 = 左、+1 = 右、0 = 左右の無い骨)。対になる骨と比べて決める(後ろ姿・反転した絵でも合う)。
    // 対が無ければ名前で決める(正面の絵では Left は画面の右)
    public int ImageSide(int i)
    {
        var b = bones[i]; var k = LDRigBones.Kind(b.name); if (k == null || !k.paired) return 0;
        LDRigBones.KindName(b.name, out int side); int o = Index((side < 0 ? "Right" : "Left") + k.name);
        return o >= 0 && bones[o].headX != b.headX ? (b.headX < bones[o].headX ? -1 : 1) : -side;
    }

    // 人の動きの向きの度を可動域で止めて、画面の回転(ラジアン)にする
    public float ToImage(int bone, float degrees)
    {
        var b = bones[bone]; float d = Math.Min(Math.Max(degrees, Math.Min(b.rotMin, b.rotMax)), Math.Max(b.rotMin, b.rotMax));
        return LDRigHinge.Deg(d * sign[bone]);
    }

    // 骨ごとの回転 rot(親に比べた回転、ラジアン、画面の時計回りが正)から、今の関節の点・先の点・骨の向きの回転を出す。
    //   (dx,dy): 一番上の骨(Hips)の移動。Unity で支点を親子にして localRotation で回すのと同じ
    public void Pose(float[] rot, float dx, float dy, float[] headX, float[] headY, float[] tailX, float[] tailY, float[] world)
    {
        for (int i = 0; i < bones.Length; i++)
        {
            var b = bones[i]; int p = parent[i]; float hx = b.headX, hy = b.headY, w = 0f;
            if (p < 0) { hx += dx; hy += dy; }
            else
            {
                w = world[p]; float c = (float)Math.Cos(w), s = (float)Math.Sin(w), ox = b.headX - bones[p].headX, oy = b.headY - bones[p].headY;
                hx = headX[p] + c * ox - s * oy; hy = headY[p] + s * ox + c * oy;
            }
            w += rot[i]; world[i] = w; headX[i] = hx; headY[i] = hy;
            float cw = (float)Math.Cos(w), sw = (float)Math.Sin(w), tx = b.tailX - b.headX, ty = b.tailY - b.headY;
            tailX[i] = hx + cw * tx - sw * ty; tailY[i] = hy + sw * tx + cw * ty;
        }
    }
}
