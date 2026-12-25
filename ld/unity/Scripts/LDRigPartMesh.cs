// 部品の絵1枚(脚・首・胴など)を網目にして、つながった支点の回転で曲げる(腕の LDArmMesh と同じ曲げ方を、どの関節にも使う形)。
//   曲げ方の計算は LDRigChain・LDRigHinge。支点の回転は何で回してもよい(このコンポーネントは支点の回転を読むだけ)。
//   支点は元から先の順に親子にする(股関節 → 膝 → 足首)。この物は、付け根の支点の親(体の側)の子に置く。
//   再生していない時も網目を作るので、支点を手で回すと絵も付いてくる。支点を回していない間は、元の絵のまま。
using System;
using System.Collections.Generic;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(200)]
[ExecuteAlways]
[RequireComponent(typeof(MeshFilter), typeof(MeshRenderer))]
public sealed class LDRigPartMesh : MonoBehaviour
{
    public enum BendKind
    {
        [InspectorName("突き合わせ(ひじ・ひざ・足首・付け根)")] Hinge = 0,
        [InspectorName("しなり(首・背骨)")] Arc = 1,
    }
    public enum Side
    {
        [InspectorName("画面の左")] Left = -1,
        [InspectorName("真ん中")] Center = 0,
        [InspectorName("画面の右")] Right = 1,
    }

    [Serializable]
    public sealed class Joint
    {
        [LDLabel("支点")] public Transform pivot;
        [Tooltip("支点から先の骨の名前(HumanBodyBones。例: LeftLowerLeg)。「標準の曲げ方に戻す」で、この名前の標準の値を入れます。")]
        [LDLabel("骨の名前")] public string bone;
        [LDLabel("曲げ方")] public BendKind bend = BendKind.Hinge;
        [Tooltip("突き合わせの時だけ。曲げた時の外側の角の丸み。0 で角が立ち、大きいほど丸くなります。")]
        [LDLabel("外側の角の丸み", 0f, 2f)] public float round = .5f;
        [Tooltip("突き合わせの時だけ。内側(向き合う側)をどこまで押しつぶして突き合わせるか。0 で固いまま重なります。")]
        [LDLabel("内側の押しつぶし", 0f, 2f)] public float squeeze = 1f;
        [Tooltip("関節のまわりで絵が伸び縮みする長さ(関節の太さの半分の何倍か)。突き合わせは片側の長さ、しなりは曲がる所の全体の長さです。")]
        [LDLabel("伸び縮みする長さ", .2f, 8f)] public float length = 2f;
        [Tooltip("深く曲げて重なった時に、先の側を手前に描きます(ひじはオン、ひざは腿が手前になるようオフが標準)。")]
        [LDLabel("重なったら先の側を手前に")] public bool childOnTop = true;
        [Tooltip("突き合わせの時だけ。深く曲げた時に、外側の肉をふくらませて太さを保つ量(関節の太さの半分の何倍か)。0 でふくらませません。ひざは 0.5 が標準です。")]
        [LDLabel("深く曲げた時の肉のふくらみ", 0f, 1f)] public float full;
        [Tooltip("関節の太さの半分(絵の px)。0 なら絵から自動で測ります。")]
        [LDLabel("太さの半分(px、0で自動)")] public float halfPx;
        public LDRigBendSetting Setting => new LDRigBendSetting((LDRigBend)(int)bend, round, squeeze, length, childOnTop, full);
        public void Set(LDRigBendSetting s) { bend = (BendKind)(int)s.bend; round = s.round; squeeze = s.squeeze; length = s.length; childOnTop = s.childOnTop; full = s.full; }
    }

    [Tooltip("オフにすると曲げません(元の絵のまま)。")]
    [LDLabel("リグで曲げる")] public bool useRig = true;

    [Header("骨(支点)")]
    [LDLabel("関節(元から先の順)")] public List<Joint> joints = new List<Joint>();
    [Tooltip("一番先の骨の先の点(つま先・頭のてっぺんなど)。空なら、手前の骨のまっすぐ先とみなします。")]
    [LDLabel("先の点")] public Transform tip;
    [Tooltip("付け根が体のどちら側にあるか。腕・脚は左右、首・胴は真ん中。")]
    [LDLabel("画面での位置")] public Side side = Side.Center;
    [Tooltip("付け根で体へつながる向きを、骨の反対の向きから体の中心の側へ何度傾けるか。「画面での位置」が真ん中の時は使いません。")]
    [LDLabel("付け根を体の側へ傾ける角度(度)", 0f, 90f)] public float rootInward = LDRigChain.RootInwardDegrees;

    [Header("絵")]
    [Tooltip("部品の絵 1 枚。読み取りを許可しておきます(Read/Write)。")]
    [LDLabel("部品の絵(読み取り可)")] public Texture2D texture;
    [Tooltip("絵の左上の角の位置(この物の座標、ユニット)。")]
    [LDLabel("絵の左上の位置")] public Vector2 topLeft;
    [LDLabel("1ユニットのピクセル数")] public float pixelsPerUnit = 100f;
    [LDLabel("描く順(大きいほど手前)")] public int sortingOrder = 1;

    [Header("網目")]
    [Tooltip("網目の1マスの大きさ(絵の px)。小さいほどなめらかで重くなります。")]
    [LDLabel("網目の細かさ(px)", 2f, 32f)] public int step = 6;
    [Tooltip("これより薄い所(0〜1)は網目に入れません。")]
    [LDLabel("網目に入れる濃さ", 0f, .5f)] public float alphaThreshold = .02f;
    [Tooltip("骨が短い時、隣り合う関節の伸び縮みする所が重ならないように長さを自動で縮めます。")]
    [LDLabel("短い骨に合わせて長さを縮める")] public bool fitLengths = true;

    [Header("付け根の切り口")]
    [Tooltip("付け根の縁で線(輪郭)の無い所 = 体とつながる切り口を自動で見つけ、体から離れる向きに動く時は体に留めたまま網目を伸ばします(付け根の太さの半分のこの倍数まで)。0 で留めません。")]
    [LDLabel("切り口を体に留める長さ", 0f, 6f)] public float seamPin;

    LDRigChain chain; Mesh mesh; Vector3[] verts; Color32[] white;
    float[] x0, y0, px, py, rot, last, gx, gy; int[] gridTris; Quaternion[] rest; byte[] rgba; int texW, texH; bool built; float lastPin = float.NaN;

    public bool Built => built;
    public LDRigChain Chain => chain;
    // 今の姿勢の頂点(この物の座標、y 下向き)。LDArmMesh の PosedX・PosedY と同じ意味
    internal float[] PosedX => px;
    internal float[] PosedY => py;
    // 網目の形が変わるたびに増える
    internal int PoseVersion { get; private set; }

    void OnEnable() { if (!built) Build(); }

    [ContextMenu("網目を作り直す")]
    public void Build()
    {
        built = false;
        int m = joints.Count; bool missing = m == 0 || texture == null; foreach (var j in joints) if (j == null || j.pivot == null) missing = true;
        if (missing) { if (Application.isPlaying) Debug.LogWarning("LD 部品の網目: 支点と部品の絵を入れてください。", this); return; }
        var pix = LDRigMeshTools.Pixels(texture);
        if (pix == null) { Debug.LogWarning("LD 部品の網目: 部品の絵を読めません。画像の設定で読み取り(Read/Write)を許可してください。", this); return; }
        texW = texture.width; texH = texture.height; rgba = LDRigMeshTools.TopDown(pix, texW, texH); var alpha = LDRigMeshTools.Alpha(rgba);
        LDArmMeshMath.BuildGrid(alpha, texW, texH, step, alphaThreshold, out gx, out gy, out gridTris);
        float ppu = Ppu; int n = gx.Length;
        x0 = new float[n]; y0 = new float[n]; px = new float[n]; py = new float[n]; verts = new Vector3[n]; white = new Color32[n]; var uv = new Vector2[n];
        for (int i = 0; i < n; i++)
        {
            x0[i] = topLeft.x + gx[i] / ppu; y0[i] = -(topLeft.y - gy[i] / ppu);     // y 下向きにそろえる
            uv[i] = new Vector2(gx[i] / texW, 1f - gy[i] / texH); white[i] = new Color32(255, 255, 255, 255);
        }
        // 支点の位置・骨の向き・太さ
        var jx = new float[m]; var jy = new float[m]; var hw = new float[m]; var st = new LDRigBendSetting[m]; var nm = new string[m]; rest = new Quaternion[m]; rot = new float[m];
        for (int j = 0; j < m; j++) { Local(joints[j].pivot.position, out jx[j], out jy[j]); rest[j] = joints[j].pivot.localRotation; st[j] = joints[j].Setting; nm[j] = joints[j].bone; }
        float tx, ty;
        if (tip != null) Local(tip.position, out tx, out ty);
        else if (m > 1) { tx = 2f * jx[m - 1] - jx[m - 2]; ty = 2f * jy[m - 1] - jy[m - 2]; }
        else { Debug.LogWarning("LD 部品の網目: 支点が1つの時は「先の点」も入れてください。", this); return; }
        for (int j = 0; j < m; j++)
        {
            float ax = (j + 1 < m ? jx[j + 1] : tx) - jx[j], ay = (j + 1 < m ? jy[j + 1] : ty) - jy[j], al = Mathf.Max(Mathf.Sqrt(ax * ax + ay * ay), 1e-6f); ax /= al; ay /= al;
            if (j > 0) { float bx = jx[j] - jx[j - 1], by = jy[j] - jy[j - 1], bl = Mathf.Max(Mathf.Sqrt(bx * bx + by * by), 1e-6f); ax += bx / bl; ay += by / bl; }   // 曲がっている所は親子の向きの間
            float half = joints[j].halfPx > 0f ? joints[j].halfPx : LDRigChain.MeasureHalf(alpha, texW, texH, (jx[j] - topLeft.x) * ppu, (jy[j] + topLeft.y) * ppu, ax, ay);
            if (half <= 0f) { half = j > 0 ? hw[j - 1] * ppu : 10f; Debug.LogWarning("LD 部品の網目: 支点「" + joints[j].pivot.name + "」が絵の外にあるので、太さを測れません。「太さの半分」を入れてください。", this); }
            hw[j] = half / ppu;
        }
        LDRigChain.RootDirection((m > 1 ? jx[1] : tx) - jx[0], (m > 1 ? jy[1] : ty) - jy[0], (int)side, rootInward, out float rx, out float ry);
        chain = new LDRigChain(jx, jy, rx, ry, tx, ty, hw, st, nm);
        if (fitLengths) chain.FitLengths();
        chain.Bind(x0, y0, gridTris);

        if (mesh == null) { mesh = new Mesh(); mesh.name = "LD 部品の網目"; mesh.hideFlags = HideFlags.DontSave; mesh.MarkDynamic(); }
        mesh.Clear();
        for (int i = 0; i < n; i++) verts[i] = new Vector3(x0[i], -y0[i], 0f);
        mesh.vertices = verts; mesh.uv = uv; mesh.colors32 = white; mesh.triangles = chain.DrawTris; mesh.RecalculateBounds();
        GetComponent<MeshFilter>().sharedMesh = mesh;
        var r = GetComponent<MeshRenderer>();
        if (r.sharedMaterial == null)
        {
            var sh = Shader.Find("Sprites/Default");
            if (sh != null) r.sharedMaterial = new Material(sh) { mainTexture = texture };
        }
        r.sortingOrder = sortingOrder;
        last = null; lastPin = float.NaN; built = true;
        LateUpdate();
    }

    [ContextMenu("標準の曲げ方に戻す(骨の名前から)")]
    public void ResetSettings()
    {
        foreach (var j in joints) { var k = LDRigBones.Kind(j.bone); if (k != null) j.Set(k.bend); }
        Build();
    }

    float Ppu => pixelsPerUnit > 0f ? pixelsPerUnit : 100f;
    // 世界の点 → この物の座標(y を下向きにそろえる)
    void Local(Vector3 world, out float x, out float y) { var p = transform.InverseTransformPoint(world); x = p.x; y = -p.y; }

    // 今の支点の回転と設定(変わっていなければ何もしない)
    float[] State()
    {
        int m = chain.Count; var s = new float[m * 7 + 2];
        for (int j = 0; j < m; j++)
        {
            var q = joints[j]; s[j] = useRig && q.pivot != null ? -LDRigMeshTools.DeltaZ(rest[j], q.pivot.localRotation) : 0f;   // y を下向きにそろえた座標では回る向きが逆になる
            int o = m + 6 * j; s[o] = (float)q.bend; s[o + 1] = q.round; s[o + 2] = q.squeeze; s[o + 3] = q.length; s[o + 4] = q.childOnTop ? 1f : 0f; s[o + 5] = q.full;
        }
        s[m * 7] = seamPin; s[m * 7 + 1] = fitLengths ? 1f : 0f;
        return s;
    }

    void LateUpdate()
    {
        if (!built) return;
        if (joints.Count != chain.Count) { Build(); return; }
        var s = State(); int m = chain.Count; bool same = last != null, set = last == null;
        if (last != null) for (int i = 0; i < s.Length; i++) if (s[i] != last[i]) { same = false; if (i >= m) set = true; }
        if (same) return;
        last = s; Array.Copy(s, rot, m);
        if (set)
        {
            // 曲げ方の設定が変わった: 長さと描く順を決め直す
            for (int j = 0; j < m; j++) { chain.settings[j] = joints[j].Setting; chain.fit[j] = 1f; }
            if (fitLengths) chain.FitLengths();
            chain.Bind(x0, y0, gridTris); mesh.triangles = chain.DrawTris;
            if (seamPin != lastPin)
            {
                lastPin = seamPin; float ppu = Ppu; int e = Mathf.Min(1, m - 1);
                // 次の関節が無い部品では、骨の先の点を使う
                float nx = m > 1 ? chain.px[e] : chain.px[0] + chain.fx[0], ny = m > 1 ? chain.py[e] : chain.py[0] + chain.fy[0];
                chain.seam = seamPin > 0f ? LDRigSeam.SeamWeights(rgba, texW, texH, gx, gy, (chain.px[0] - topLeft.x) * ppu, (chain.py[0] + topLeft.y) * ppu, (nx - topLeft.x) * ppu, (ny + topLeft.y) * ppu,
                    seamPin * chain.half[0] * ppu, out chain.seamNx, out chain.seamNy) : null;
            }
        }
        chain.Pose(rot, px, py); PoseVersion++;
        for (int i = 0; i < px.Length; i++) verts[i] = new Vector3(px[i], -py[i], 0f);
        mesh.vertices = verts; mesh.RecalculateBounds();
    }

    // 支点 joint(0 から)だけを limitDegrees(画面の時計回りが正)へ向けて曲げた時に、網目が裏返らない一番大きい角度(度)
    public float SafeDegrees(int joint, float limitDegrees) => built ? chain.SafeAngle(joint, limitDegrees * Mathf.Deg2Rad) * Mathf.Rad2Deg : 0f;

    void OnDestroy() { LDRigMeshTools.Kill(mesh); }
}
