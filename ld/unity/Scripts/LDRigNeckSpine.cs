// 首の傾きと背骨の横曲げ(しなり)。今の動き(OpenekoMotion・OpenekoNeck)の上に、全身リグの曲げを足す。
//   使い方: アバターの一番上の物に付け、「骨(LDRigAsset)」を入れて、右上の︙から「部品を自動で見つける」。
//     下の4つの角度を動かすか、SetTurn(全身の解きの答え)で動かす。
//   ・体・上腕の入った絵は、背骨のしなりで網目ごと曲げる。胸に付く物(襟の奥・ネクタイ・羽など)と頭は、骨と一緒に固く動かす。
//   ・首の絵は、襟の所から頭の付け根まで1本の弧でしならせ、頭はあごの所ではなく頭蓋骨の付け根(耳の下)で回す(LDRigNeck)。首の縁が襟から離れないように、襟の所の縁を留める(LDRigCollar)。OpenekoNeck が曲げた首にも効く。
//   ・腰に付く物(スカート・脚)は動かさない。
//   角度が全部 0 の間と、「全身リグで曲げる」を切った時は、元の絵をそのまま出す(見た目は今までと同じ)。
using System;
using System.Collections.Generic;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(200)]
[ExecuteAlways]
public sealed class LDRigNeckSpine : MonoBehaviour
{
    [Tooltip("オフにすると、今までの首(OpenekoNeck)と体の絵だけに戻します。")]
    [LDLabel("全身リグで曲げる")] public bool useRig = true;

    [Header("曲げる角度(度。画面の右へ傾くのが正)")]
    [LDLabel("背骨(腰)", -10f, 10f)] public float spine;
    [LDLabel("胸", -10f, 10f)] public float chest;
    [LDLabel("首", -11f, 11f)] public float neck;
    [LDLabel("頭", -11f, 11f)] public float head;
    [Tooltip("首を傾けた時に頭が回る中心。0 はあごの所、1 は目の高さ。変えたら「網目を作り直す」を押します。")]
    [LDLabel("頭の回る中心の高さ", 0f, 1f)] public float headUp = (float)LDRigNeck.HeadUp;

    [Header("襟")]
    [Tooltip("首を傾けた時に、首の縁を襟に付けたまま伸ばして、襟と首の間のすき間を埋めます。0 で埋めません。")]
    [LDLabel("襟のすき間を埋める", 0f, 1f)] public float collar = 1f;

    [Header("素材")]
    [LDLabel("骨(LDRigAsset)")] public LDRigAsset rig;
    [Tooltip("rig/generated/legs の legs.json。襟の位置が入っています。空なら、首の付け根の高さを襟とみなします。")]
    [LDLabel("襟の位置(legs.json)")] public TextAsset data;

    [Header("つなぐ所(「部品を自動で見つける」で入ります)")]
    [LDLabel("体の支点(BodyPivot)")] public Transform bodySpace;
    [LDLabel("頭の支点(HeadPivot)")] public Transform headPivot;
    [LDLabel("首の絵")] public SpriteRenderer neckSprite;
    [Tooltip("体・上腕・前腕など、背骨のしなりで網目ごと曲げる絵。")]
    [LDLabel("しならせる絵")] public List<SpriteRenderer> bent = new List<SpriteRenderer>();
    [Tooltip("ネクタイ・襟の奥・羽など、胸と一緒に固く動かす物。")]
    [LDLabel("胸と一緒に動かす物")] public List<Transform> onChest = new List<Transform>();

    // 1枚の絵を網目にした物
    sealed class Piece
    {
        public SpriteRenderer sr; public GameObject go; public MeshRenderer mr; public Mesh mesh; public LDRigChain chain; public MaterialPropertyBlock block;
        public float[] x0, y0, x, y, u, v; public Vector3[] verts; public bool shown;
        public float[] left, right;                        // 首だけ: 襟に留める強さ
        public MeshFilter soft; public MeshRenderer softR; // ほかの部品が作った網目(OpenekoNeck の neck_soft、OpenekoSoftBody の body_soft)。あれば、その動きの上に足す
    }
    // 固く動かす物。base: この部品が動かす前の置き場所、set: この部品が最後に置いた場所
    sealed class Rigid { public Transform t; public Vector3 basePos, setPos; public Quaternion baseRot, setRot; public bool moved; }

    readonly List<Piece> pieces = new List<Piece>(); Piece neckPiece; readonly List<Rigid> rigids = new List<Rigid>(); Rigid headRigid;
    Vector2 jSpine, jChest, jNeck, jHead; bool built; float[] rot2 = new float[2];

    internal static Transform Find(Transform root, string name)
    {
        for (int i = 0; i < root.childCount; i++) { var c = root.GetChild(i); if (c.name == name) return c; var d = Find(c, name); if (d != null) return d; }
        return null;
    }

    [ContextMenu("部品を自動で見つける")]
    public void Setup()
    {
        Teardown(); bent.Clear(); onChest.Clear();
        if (rig == null) { Debug.LogWarning("LD 首・背骨: 「骨(LDRigAsset)」を入れてください。", this); return; }
        bodySpace = Find(transform, "BodyPivot") ?? transform; headPivot = Find(transform, "HeadPivot"); neckSprite = null;
        foreach (var p in rig.parts)
        {
            var t = Find(transform, p.id); if (t == null) continue; var sr = t.GetComponent<SpriteRenderer>(); if (sr == null || (headPivot != null && t.IsChildOf(headPivot))) continue;
            // 体と、体と1枚だった腕の絵はしならせる。胸の骨に付く小物は固く動かす。腰の物(スカート)は動かさない
            if (p.id == "neck") neckSprite = sr;
            else if (p.id == "body" || p.id == "body_front" || p.id.StartsWith("forearm", StringComparison.Ordinal)) bent.Add(sr);
            else if (p.bone == "Chest" || p.bone == "UpperChest" || p.bone == "Neck" || p.bone == "LeftShoulder" || p.bone == "RightShoulder") onChest.Add(t);
        }
        // 網目の腕(LDArmMesh)は、腕ごと胸に付いて動く(腕の一番上の物を、胸と一緒に固く動かす)
        foreach (var m in GetComponentsInChildren<LDArmMesh>(true)) { AddTop(m.transform); AddTop(m.shoulder); }
        Build();
    }
    void AddTop(Transform t)
    {
        if (t == null || t == transform || t == bodySpace) return;
        while (t.parent != null && t.parent != bodySpace && t.parent != transform) t = t.parent;
        if (t.parent == null || t == bodySpace || (headPivot != null && headPivot.IsChildOf(t)) || onChest.Contains(t)) return;
        if (t.GetComponent<SpriteRenderer>() != null && bent.Contains(t.GetComponent<SpriteRenderer>())) return;
        onChest.Add(t);
    }

    void OnEnable() { if (!built && rig != null && bodySpace != null) Build(); }
    void OnDisable() { Teardown(); }

    [ContextMenu("網目を作り直す")]
    public void Build()
    {
        Teardown();
        if (rig == null || bodySpace == null) { Debug.LogWarning("LD 首・背骨: 骨と体の支点を入れて、「部品を自動で見つける」を押してください。", this); return; }
        LDRigBone hips = Bone("Hips"), sp = Bone("Spine"), ch = Bone("Chest"), nk = Bone("Neck"), hd = Bone("Head"); if (hips == null || sp == null || ch == null) return;
        jSpine = new Vector2(sp.headX, sp.headY); jChest = new Vector2(ch.headX, ch.headY);
        var trunk = new LDRigSkeleton(new[] { hips, sp, ch }); var names = new[] { "Hips", "Spine", "Chest" };
        foreach (var sr in bent) if (sr != null && sr.sprite != null) { var p = Make(sr); if (p == null) continue; p.chain = LDRigChain.FromBones(trunk, names, false); p.chain.FitLengths(); p.chain.Bind(p.x0, p.y0, p.mesh.triangles); p.mesh.triangles = p.chain.DrawTris; pieces.Add(p); }
        foreach (var t in onChest) if (t != null) rigids.Add(New(t));
        if (nk != null && hd != null)
        {
            jNeck = new Vector2(nk.headX, nk.headY); float ey = 0f; int en = 0; foreach (var n in new[] { "LeftEye", "RightEye" }) { var b = rig.Bone(n); if (b != null) { ey += b.head.y; en++; } }
            LDRigNeck.HeadPivot(hd.headX, hd.headY, hd.tailX, hd.tailY, en > 0 ? ey / en : double.NaN, headUp, out double px, out double py); jHead = new Vector2((float)px, (float)py);
            if (headPivot != null) headRigid = New(headPivot);
            if (neckSprite != null && neckSprite.sprite != null) neckPiece = Make(neckSprite);
            if (neckPiece != null)
            {
                var p = neckPiece;
                float cx = nk.headX, half = nk.width * .5f, tl = nk.headY, tr = tl, el = cx - half, er = cx + half;
                var J = data != null ? LDRigLegs.Get((Dictionary<string, object>)LDRigJson.Parse(data.text), "neck") as Dictionary<string, object> : null;
                if (J != null) { cx = LDRigLegs.Num(J["cx"]); half = LDRigLegs.Num(J["half"]); var a = LDRigLegs.Nums(J["top"]); var b = LDRigLegs.Nums(J["edge"]); tl = a[0]; tr = a[1]; el = b[0]; er = b[1]; }
                LDRigCollar.Weights(p.x0, p.y0, cx, half, tl, tr, el, er, out p.left, out p.right);
            }
        }
        built = true; LateUpdate();
    }

    LDRigBone Bone(string n)
    {
        var b = rig.Bone(n); if (b == null) return null;
        return new LDRigBone(n, b.head.x, b.head.y, b.tail.x, b.tail.y, b.width) { flip = b.flip };
    }

    // 元絵の画素 ⇔ アバターの一番上の物の中の位置
    Vector3 ToRoot(float x, float y) { var q = rig.ToLocal(new Vector2(x, y)); return new Vector3(q.x, q.y, 0f); }
    void ToPixel(Vector3 p, out float x, out float y) { x = p.x * rig.pixelsPerUnit + rig.width * .5f; y = rig.height * .5f - p.y * rig.pixelsPerUnit; }

    Piece Make(SpriteRenderer sr)
    {
        var tex = sr.sprite.texture; var pix = LDRigMeshTools.Pixels(tex);
        if (pix == null) { Debug.LogWarning("LD 首・背骨: 「" + sr.name + "」の絵を読めません。画像の設定で読み取り(Read/Write)を許可してください。", this); return null; }
        int w = tex.width, h = tex.height; float[] gx, gy; int[] tris; int step = Mathf.Max(4, Mathf.RoundToInt(rig.height / 180f));
        if (sr == neckSprite) step = Mathf.Max(3, step / 2);
        LDArmMeshMath.BuildGrid(LDRigMeshTools.Alpha(LDRigMeshTools.TopDown(pix, w, h)), w, h, step, .02f, out gx, out gy, out tris);
        int n = gx.Length; var p = new Piece { sr = sr, x0 = new float[n], y0 = new float[n], x = new float[n], y = new float[n], u = new float[n], v = new float[n], verts = new Vector3[n], block = new MaterialPropertyBlock() }; var uv = new Vector2[n]; var white = new Color32[n];
        // OpenekoNeck が隠している「首の上端の暗い線」は、ここでも出さない
        var s = sr.sprite; var on = sr.GetComponent<OpenekoNeck>(); float cut = on != null && on.enabled ? Mathf.Clamp01((h - Mathf.Max(0f, on.topCutPx)) / h) : 1f;
        for (int i = 0; i < n; i++)
        {
            p.u[i] = (gx[i] - s.pivot.x) / s.pixelsPerUnit; p.v[i] = (h - gy[i] - s.pivot.y) / s.pixelsPerUnit; if (sr.flipX) p.u[i] = -p.u[i];
            uv[i] = new Vector2(gx[i] / w, Mathf.Min(cut, 1f - gy[i] / h)); white[i] = new Color32(255, 255, 255, 255);
            // 立ち姿での位置を、元絵の画素で(曲げる計算はすべて元絵の画素で行う)
            ToPixel(Rest(sr.transform, new Vector3(p.u[i], p.v[i], 0f)), out p.x0[i], out p.y0[i]);
        }
        p.go = new GameObject("LDリグの網目_" + sr.name) { hideFlags = HideFlags.DontSave }; p.go.transform.SetParent(bodySpace, false);
        p.mesh = new Mesh { name = "LD 首・背骨の網目", hideFlags = HideFlags.DontSave }; p.mesh.MarkDynamic(); p.mesh.vertices = p.verts; p.mesh.uv = uv; p.mesh.colors32 = white; p.mesh.triangles = tris;
        p.go.AddComponent<MeshFilter>().sharedMesh = p.mesh; p.mr = p.go.AddComponent<MeshRenderer>(); p.mr.sharedMaterial = sr.sharedMaterial; p.mr.enabled = false;
        return p;
    }
    // 部品の中の点 → アバターの一番上の物の中の位置(組み立てた時の置き場所。動いている間に作り直した時は、その時の体の動きを除く)
    Vector3 Rest(Transform t, Vector3 q) => transform.InverseTransformPoint(t.TransformPoint(q));

    static Rigid New(Transform t) => new Rigid { t = t, basePos = t.localPosition, baseRot = t.localRotation, setPos = t.localPosition, setRot = t.localRotation };

    void Teardown()
    {
        foreach (var r in rigids) Restore(r); if (headRigid != null) Restore(headRigid);
        foreach (var p in pieces) Drop(p); if (neckPiece != null) Drop(neckPiece);
        pieces.Clear(); rigids.Clear(); neckPiece = null; headRigid = null; built = false;
    }
    void Drop(Piece p) { Swap(p, false); LDRigMeshTools.Kill(p.go); LDRigMeshTools.Kill(p.mesh); }
    static void Restore(Rigid r) { if (r.t != null && r.moved) { r.t.localPosition = r.basePos; r.t.localRotation = r.baseRot; } r.moved = false; }

    /// <summary>描かれた姿勢からの回転(度、画面で時計回りが正。全身の解き LDRigSolver の turn と同じ向き)を入れる</summary>
    public void SetTurn(float spineTurn, float chestTurn, float neckTurn, float headTurn) { spine = spineTurn; chest = chestTurn; neck = neckTurn; head = headTurn; }

    void LateUpdate()
    {
        if (!built || bodySpace == null) return;
        bool trunk = useRig && (spine != 0f || chest != 0f), neckOn = useRig && (neck != 0f || head != 0f);
        // 元絵の画素での、胸・頭の固い動き
        var c = Move.Identity; if (trunk) c = Move.Turn(jSpine, spine).Then(Move.Turn(jChest, chest));
        var hd = c; if (neckOn) hd = c.Then(Move.Turn(jNeck, neck)).Then(Move.Turn(jHead, head));
        foreach (var r in rigids) Place(r, c, trunk);
        if (headRigid != null) Place(headRigid, hd, trunk || neckOn);
        foreach (var p in pieces)
        {
            Swap(p, trunk); if (!trunk) continue;
            Current(p); rot2[0] = LDRigHinge.Deg(spine); rot2[1] = LDRigHinge.Deg(chest); p.chain.Pose(rot2, p.x, p.y, true); Upload(p, Move.Identity);
        }
        if (neckPiece != null) Neck(neckPiece, c, trunk, neckOn);
    }

    void Neck(Piece p, Move c, bool trunk, bool neckOn)
    {
        // OpenekoNeck が首を曲げている時は、角度が 0 でも襟のすき間だけ埋める
        var on = p.sr.GetComponent<OpenekoNeck>(); bool bend = on != null && on.isActiveAndEnabled && (on.bendDeg != 0f || on.headDeg != 0f || on.shift.x != 0f);
        bool show = useRig && (trunk || neckOn || (bend && collar > 0f)); Swap(p, show); if (!show) return;
        Current(p);
        if (neckOn) { float a = LDRigHinge.Deg(neck); LDRigNeck.Place(jNeck.x, jNeck.y, jHead.x, jHead.y, a, out double nx, out double ny); LDRigNeck.Pose(p.x, p.y, jNeck.x, jNeck.y, jHead.x, jHead.y, nx, ny, a + LDRigHinge.Deg(head)); }
        LDRigCollar.Hold(p.x0, p.x, p.left, p.right, collar);
        Upload(p, c);
    }

    // ほかの部品が作った網目を探す(再生を始めた時に、絵の子に「…_soft」の名前でできる)
    static void FindSoft(Piece p)
    {
        if (p.soft != null || p.sr == null) return; var t = p.sr.transform;
        for (int i = 0; i < t.childCount; i++) { var c = t.GetChild(i); if (!c.name.EndsWith("_soft", StringComparison.Ordinal)) continue; var f = c.GetComponent<MeshFilter>(); var q = c.GetComponent<MeshRenderer>(); if (f != null && q != null) { p.soft = f; p.softR = q; return; } }
    }

    // 今の頂点(ほかの部品が動かした後)を、立ち姿の体の中の画素で p.x・p.y に入れる。体全体の動き(BodyPivot)は含めない
    void Current(Piece p)
    {
        var t = p.sr.transform; int n = p.x.Length; var m = p.soft != null && p.soft.sharedMesh != null ? p.soft.sharedMesh.vertices : null;
        // 部品の中 → 画素の変換(平行移動・回転・大きさ)を3点から
        float ox, oy, ax, ay, bx, by; Pix(t, new Vector3(0f, 0f, 0f), out ox, out oy); Pix(t, new Vector3(1f, 0f, 0f), out ax, out ay); Pix(t, new Vector3(0f, 1f, 0f), out bx, out by); ax -= ox; ay -= oy; bx -= ox; by -= oy;
        // 等間隔の升目(横 g+1 点。OpenekoNeck は上に1段足すことがあるので、余りは使わない)
        int k = m == null ? 0 : (int)Math.Sqrt(m.Length); int g = k - 1; var s = p.sr.sprite; if (g < 2 || s == null) m = null;
        float w = m != null ? s.textureRect.width : 1f, h = m != null ? s.textureRect.height : 1f, sg = p.sr.flipX ? -1f : 1f;
        for (int i = 0; i < n; i++)
        {
            float lx = p.u[i], ly = p.v[i];
            if (m != null)
            {
                float fu = Mathf.Clamp01((p.u[i] * sg * s.pixelsPerUnit + s.pivot.x) / w) * g, fv = Mathf.Clamp01((p.v[i] * s.pixelsPerUnit + s.pivot.y) / h) * g; int a = Mathf.Min((int)fu, g - 1), b = Mathf.Min((int)fv, g - 1); fu -= a; fv -= b;
                Vector3 q0 = m[b * k + a], q1 = m[b * k + a + 1], q2 = m[(b + 1) * k + a], q3 = m[(b + 1) * k + a + 1];
                lx = (q0.x * (1f - fu) + q1.x * fu) * (1f - fv) + (q2.x * (1f - fu) + q3.x * fu) * fv; ly = (q0.y * (1f - fu) + q1.y * fu) * (1f - fv) + (q2.y * (1f - fu) + q3.y * fu) * fv;
            }
            p.x[i] = ox + lx * ax + ly * bx; p.y[i] = oy + lx * ay + ly * by;
        }
    }
    void Pix(Transform t, Vector3 q, out float x, out float y) => ToPixel(BodyToRoot(bodySpace.InverseTransformPoint(t.TransformPoint(q))), out x, out y);

    // 体の支点の中 ⇔ 立ち姿でのアバターの中(体の支点は、立ち姿では回っていない)
    Vector3 pivotRest; bool pivotKnown;
    Vector3 PivotRest() { if (!pivotKnown) { pivotRest = transform.InverseTransformPoint(bodySpace.position); pivotKnown = true; } return pivotRest; }
    Vector3 BodyToRoot(Vector3 q) => q + PivotRest();
    Vector3 RootToBody(Vector3 q) => q - PivotRest();

    void Upload(Piece p, Move m)
    {
        for (int i = 0; i < p.x.Length; i++) { float x = p.x[i], y = p.y[i]; m.Apply(ref x, ref y); p.verts[i] = RootToBody(ToRoot(x, y)); }
        p.mesh.vertices = p.verts; p.mesh.RecalculateBounds();
        // 絵・色・描く順は元の絵に合わせる(体の絵が「脚を除いた体」に替わっても付いていく)
        var s = p.sr.sprite; if (s != null) { p.mr.GetPropertyBlock(p.block); p.block.SetTexture("_MainTex", s.texture); p.block.SetColor("_Color", p.sr.color); p.mr.SetPropertyBlock(p.block); }
        p.mr.sortingLayerID = p.sr.sortingLayerID; p.mr.sortingOrder = p.sr.sortingOrder;
    }

    // 元の絵と網目を入れ替える
    void Swap(Piece p, bool on)
    {
        if (!on && !p.shown) return;
        FindSoft(p);
        if (p.mr != null) p.mr.enabled = on;
        if (p.sr != null)
        {
            if (on) { p.sr.enabled = false; if (p.softR != null) p.softR.enabled = false; }
            else if (p.softR != null) p.softR.enabled = true; else p.sr.enabled = true;
        }
        p.shown = on;
    }

    // 固く動かす: 今の置き場所(ほかの物が毎フレーム書いた所)の上に、元絵の画素での動きを足す
    void Place(Rigid r, Move m, bool on)
    {
        var t = r.t; if (t == null) return;
        // 前のフレームにここで置いたままなら、ほかの物は動かしていないので、置く前の所から数え直す
        if (!r.moved || !Same(t.localPosition, r.setPos) || !Same(t.localRotation, r.setRot)) { r.basePos = t.localPosition; r.baseRot = t.localRotation; }
        if (!on) { if (r.moved) { t.localPosition = r.basePos; t.localRotation = r.baseRot; r.moved = false; } return; }
        t.localPosition = r.basePos; t.localRotation = r.baseRot;
        float x, y; ToPixel(BodyToRoot(bodySpace.InverseTransformPoint(t.position)), out x, out y); m.Apply(ref x, ref y);
        var pos = bodySpace.TransformPoint(RootToBody(ToRoot(x, y))); var par = t.parent; var lp = par != null ? par.InverseTransformPoint(pos) : pos;
        t.localPosition = new Vector3(lp.x, lp.y, r.basePos.z);
        t.localRotation = Quaternion.AngleAxis(-m.deg, Vector3.forward) * r.baseRot;
        r.setPos = t.localPosition; r.setRot = t.localRotation; r.moved = true;
    }
    static bool Same(Vector3 a, Vector3 b) => a.x == b.x && a.y == b.y && a.z == b.z;
    static bool Same(Quaternion a, Quaternion b) => a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w;

    // 元絵の画素での、回転と移動(y 下向き、度は時計回りが正)
    struct Move
    {
        public float deg, c, s, x, y;
        public static Move Identity => new Move { c = 1f };
        public static Move Turn(Vector2 p, float deg)
        {
            float a = LDRigHinge.Deg(deg), c = (float)Math.Cos(a), s = (float)Math.Sin(a);
            return new Move { deg = deg, c = c, s = s, x = p.x - c * p.x + s * p.y, y = p.y - s * p.x - c * p.y };
        }
        // この動きの中で(先に m を、次にこれを)
        public Move Then(Move m) => new Move { deg = deg + m.deg, c = c * m.c - s * m.s, s = s * m.c + c * m.s, x = c * m.x - s * m.y + x, y = s * m.x + c * m.y + y };
        public void Apply(ref float px, ref float py) { float a = c * px - s * py + x, b = s * px + c * py + y; px = a; py = b; }
    }
}
