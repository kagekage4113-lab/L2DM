// 腕どうし・腕と手が重なった所に、輪郭線と接触影を足す(関節の計算は変えない)。
//   ・線: 前腕が自分の上腕・袖や、下に描く反対の腕に重なった所だけ、前腕の外側の縁に線を足す。
//     肘を曲げて前腕の切り口(上腕との境目)が上腕の上に乗る所にも、筆で抜いたように細く終わる線を引く。
//     線の下の絵が前腕の続き(まっすぐに近い所)なら引かない。
//   ・影: 前腕と手の形を少しずらしてぼかし、下にある腕(袖)の色を暗くする。体・背景・ほかの服は暗くしない。
//   線の色と太さ、影の色、腕の太さは、それぞれの腕の絵から測る。キャラ専用の値は無い。
//   両腕の共通の親に置く(無ければ再生した時に LDArmMesh が自動で足す)。止める・値を 0 にすると、線と影の無い元の見た目に戻る。
//   LDArmMesh(200)の後に動く。手の絵は各腕の手首の支点の下にある SpriteRenderer(LDHandSwitch が入れ替える物)を見る。
using System.Collections.Generic;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(210)]
[ExecuteAlways]
public sealed class LDArmOverlap : MonoBehaviour
{
    [Header("重なった所の線")]
    [Tooltip("前腕の縁に足す線の太さ。腕の絵から測った線の太さに掛けます。前腕の絵にも線があるので、0.25 ほどで絵の線と同じくらいの太さに見えます。0 で線を引きません。")]
    [LDLabel("線の太さ(絵の線の何倍)", 0f, 3f)] public float lineWidth = .25f;
    [LDLabel("線の濃さ", 0f, 1f)] public float lineStrength = .8f;
    [Tooltip("肘を曲げて、前腕の切り口(上腕との境目)が上腕の上に乗った所に引く線の濃さ。0 で引きません。")]
    [LDLabel("前腕の切り口に線を引く", 0f, 1f)] public float cutLine = 1f;
    [Tooltip("前腕の切り口の線の太さ。腕の絵から測った線の太さに掛けます。1 で絵の線と同じ太さ。")]
    [LDLabel("切り口の線の太さ(絵の線の何倍)", 0f, 3f)] public float cutWidth = .8f;
    [Tooltip("線の下の絵が、前腕をそのまま延ばした所の絵からこの長さ(腕の太さの半分の倍)ずれた時に、線を濃く出します。小さいほど、軽く曲げただけで線が出ます。0 にすると、ずれを見ずに「肘の奥で消す長さ」で消します。")]
    [LDLabel("線を出す、下の絵のずれ", 0f, 3f)] public float lineGap = .5f;

    [Header("重なった所の影")]
    [Tooltip("前腕が自分の上腕・袖に重なった時、その縁に落とす影。")]
    [LDLabel("前腕が自分の上腕に落とす影", 0f, 1f)] public float shadowOwn = .15f;
    [Tooltip("前腕が下に描く反対の腕に重なった時(腕組み)、その縁に落とす影。")]
    [LDLabel("前腕が反対の腕に落とす影", 0f, 1f)] public float shadowOther = .12f;
    [Tooltip("手が下に描く腕(袖)に触れた時、手のまわりに落とす影。")]
    [LDLabel("手が袖に落とす影", 0f, 1f)] public float shadowHand = .15f;
    [Tooltip("影を落ちる向きへずらす長さ(腕の太さの半分に対する割合)。")]
    [LDLabel("影のずれ", 0f, 1f)] public float offset = .1f;
    [Tooltip("影のぼかしの幅(腕の太さの半分に対する割合)。")]
    [LDLabel("影のぼかし", .01f, 1f)] public float soft = .6f;
    [Tooltip("影の落ちる向き(画面の上で、0 = 右、90 = 下、-90 = 上)。")]
    [LDLabel("影の落ちる向き(度)", -180f, 180f)] public float directionDegrees = 90f;
    [Tooltip("肘の支点からこの長さ(腕の太さの半分の倍)までで、影を薄くして消す(「線を出す、下の絵のずれ」が 0 の時は線も)。")]
    [LDLabel("肘の奥で消す長さ", 0f, 3f)] public float elbowFade = .8f;

    [Header("対象")]
    [Tooltip("空なら、この物の子にある腕の網目(LDArmMesh)を全部使います。")]
    [LDLabel("腕の網目(空なら子から自動)")] public LDArmMesh[] arms = new LDArmMesh[0];

    // 確かめ用: 直前に計算にかかった時間(ミリ秒)
    public float LastMilliseconds { get; private set; }

    readonly List<LDArmMesh> use = new List<LDArmMesh>();
    readonly List<float> stamp = new List<float>(), lastStamp = new List<float>();
    readonly Dictionary<Sprite, HandPix> handPix = new Dictionary<Sprite, HandPix>();
    struct HandPix { public byte[] a; public int w, h; }
    LDArmOverlapMath.Arm[] mArms; float[][] shade, qx, qy; LDArmOverlapMath.Ribbon[] ribbon; Vector2[][] local;

    bool Active => lineWidth * lineStrength > 0f || shadowOwn > 0f || shadowOther > 0f || shadowHand > 0f;

    void OnDisable()
    {
        foreach (var a in use) if (a != null) { a.ClearOverlap(); if (a.overlapOwner == this) a.overlapOwner = null; }
        use.Clear(); lastStamp.Clear(); handPix.Clear();
    }

    void Collect()
    {
        var list = arms != null && arms.Length > 0 ? arms : GetComponentsInChildren<LDArmMesh>();
        var now = new List<LDArmMesh>();
        foreach (var a in list) if (a != null && a.isActiveAndEnabled && (a.overlapOwner == null || a.overlapOwner == this || !a.overlapOwner.isActiveAndEnabled)) now.Add(a);
        foreach (var a in use) if (a != null && !now.Contains(a)) { a.ClearOverlap(); if (a.overlapOwner == this) a.overlapOwner = null; }
        use.Clear(); use.AddRange(now);
        foreach (var a in use) a.overlapOwner = this;
    }

    void LateUpdate()
    {
        Collect();
        if (!Active) { foreach (var a in use) a.ClearOverlap(); lastStamp.Clear(); return; }
        // 計算に入れる腕(網目ができていて、突き合わせの曲げ方の物)
        var ok = new List<LDArmMesh>();
        foreach (var a in use) { if (a.Built && a.hinge && a.OverlapArm != null && a.OverlapArm.m > 0) ok.Add(a); else a.ClearOverlap(); }
        if (ok.Count == 0) return;

        // 共通の座標: 世界の x と、下向きの y を、最初の腕の絵の画素の大きさで測る
        float k = ok[0].PixelsPerUnit / Mathf.Max(1e-6f, Mathf.Abs(ok[0].transform.lossyScale.y));
        var hands = new List<LDArmOverlapMath.Hand>();
        var handR = new List<SpriteRenderer>();
        for (int i = 0; i < ok.Count; i++)
            if (ok[i].wrist != null)
                foreach (var r in ok[i].wrist.GetComponentsInChildren<SpriteRenderer>(false))
                    if (r.enabled && r.sprite != null && r.color.a > 0f) handR.Add(r);

        // 変わった時だけ計算する
        stamp.Clear();
        stamp.Add(lineWidth); stamp.Add(lineStrength); stamp.Add(shadowOwn); stamp.Add(shadowOther); stamp.Add(shadowHand);
        stamp.Add(offset); stamp.Add(soft); stamp.Add(directionDegrees); stamp.Add(elbowFade); stamp.Add(cutLine); stamp.Add(cutWidth); stamp.Add(lineGap); stamp.Add(ok.Count);
        foreach (var a in ok) { stamp.Add(a.PoseVersion); stamp.Add(a.GetComponent<MeshRenderer>().sortingOrder); Stamp(a.transform.localToWorldMatrix); }
        foreach (var r in handR) { stamp.Add(r.sprite.GetInstanceID()); stamp.Add(r.color.a); stamp.Add(r.sortingOrder); stamp.Add(r.flipX ? 1 : 0); stamp.Add(r.flipY ? 1 : 0); Stamp(r.transform.localToWorldMatrix); }
        bool same = stamp.Count == lastStamp.Count;
        for (int i = 0; same && i < stamp.Count; i++) same = stamp[i] == lastStamp[i];
        if (same) return;
        lastStamp.Clear(); lastStamp.AddRange(stamp);

        var sw = System.Diagnostics.Stopwatch.StartNew();
        int n = ok.Count;
        if (mArms == null || mArms.Length != n) { mArms = new LDArmOverlapMath.Arm[n]; shade = new float[n][]; qx = new float[n][]; qy = new float[n][]; ribbon = new LDArmOverlapMath.Ribbon[n]; local = new Vector2[n][]; }
        for (int i = 0; i < n; i++)
        {
            var a = ok[i]; var A = a.OverlapArm; mArms[i] = A;
            var px = a.PosedX; var py = a.PosedY; int nv = px.Length;
            if (qx[i] == null || qx[i].Length != nv) { qx[i] = new float[nv]; qy[i] = new float[nv]; shade[i] = new float[nv]; }
            var m = a.transform.localToWorldMatrix;
            for (int v = 0; v < nv; v++) { var w = m.MultiplyPoint3x4(new Vector3(px[v], -py[v], 0f)); qx[i][v] = w.x * k; qy[i][v] = -w.y * k; }
            float pxToShared = k * Mathf.Abs(a.transform.lossyScale.y) / a.PixelsPerUnit;
            A.Pose(qx[i], qy[i], pxToShared, a.GetComponent<MeshRenderer>().sortingOrder);
            if (ribbon[i] == null) ribbon[i] = new LDArmOverlapMath.Ribbon();
        }
        foreach (var r in handR)
        {
            int owner = -1;
            for (int i = 0; i < n; i++) if (ok[i].wrist != null && r.transform.IsChildOf(ok[i].wrist)) { owner = i; break; }
            if (!handPix.TryGetValue(r.sprite, out var hp))
            {
                var rgba = LDArmMesh.ReadSprite(r.sprite, out int hw, out int hh);
                hp = new HandPix { w = hw, h = hh };
                if (rgba != null) { hp.a = new byte[hw * hh]; for (int i = 0; i < hw * hh; i++) hp.a[i] = rgba[4 * i + 3]; }
                handPix[r.sprite] = hp;
            }
            if (hp.a == null) continue;
            var H = new LDArmOverlapMath.Hand { alpha = hp.a, w = hp.w, h = hp.h, opacity = r.color.a, order = r.sortingOrder, owner = owner >= 0 ? mArms[owner] : null, pxToShared = k / r.sprite.pixelsPerUnit * Mathf.Abs(r.transform.lossyScale.y) };
            // 共通の座標 → 手の絵の画素(上の行から)。3 点で一次の変換を作る
            Vector2 o0 = ToHandPx(r, hp.h, 0f, 0f, k), ox = ToHandPx(r, hp.h, 1f, 0f, k) - o0, oy = ToHandPx(r, hp.h, 0f, 1f, k) - o0;
            H.toPx[0] = ox.x; H.toPx[1] = oy.x; H.toPx[2] = o0.x; H.toPx[3] = ox.y; H.toPx[4] = oy.y; H.toPx[5] = o0.y;
            hands.Add(H);
        }
        float dg = directionDegrees * Mathf.Deg2Rad;
        var s = new LDArmOverlapMath.Settings
        {
            lineWidth = lineWidth, lineStrength = lineStrength, shadowOwn = shadowOwn, shadowOther = shadowOther, shadowHand = shadowHand,
            offset = offset, soft = soft, dirX = Mathf.Cos(dg), dirY = Mathf.Sin(dg), elbowFade = elbowFade,
            cutLine = cutLine, cutWidth = cutWidth, lineGap = lineGap
        };
        LDArmOverlapMath.Evaluate(mArms, hands.ToArray(), s, shade, ribbon);
        for (int i = 0; i < n; i++)
        {
            var rb = ribbon[i]; var inv = ok[i].transform.worldToLocalMatrix;
            if (local[i] == null || local[i].Length < rb.x.Count) local[i] = new Vector2[Mathf.Max(rb.x.Count, 3 * mArms[i].m + 4 * mArms[i].cutPoints)];
            for (int j = 0; j < rb.x.Count; j++) { var p = inv.MultiplyPoint3x4(new Vector3(rb.x[j] / k, -rb.y[j] / k, 0f)); local[i][j] = new Vector2(p.x, p.y); }
            ok[i].ApplyOverlap(shade[i], rb, local[i]);
        }
        LastMilliseconds = (float)sw.Elapsed.TotalMilliseconds;
    }

    void Stamp(Matrix4x4 m) { stamp.Add(m.m00); stamp.Add(m.m01); stamp.Add(m.m03); stamp.Add(m.m10); stamp.Add(m.m11); stamp.Add(m.m13); }

    // 共通の座標の点 → 手の絵の画素(上の行から)。LDArmMesh の手の絵の扱いと同じ決まり
    static Vector2 ToHandPx(SpriteRenderer r, int hh, float x, float y, float k)
    {
        var sp = r.sprite;
        var p = r.transform.InverseTransformPoint(new Vector3(x / k, -y / k, r.transform.position.z));
        float lx = p.x, ly = p.y;
        if (r.flipX) lx = -lx;
        if (r.flipY) ly = -ly;
        return new Vector2(lx * sp.pixelsPerUnit + sp.pivot.x, hh - (ly * sp.pixelsPerUnit + sp.pivot.y));
    }

    // 再生した時、腕の網目の共通の親にこれが無ければ足す(LDArmMesh から呼ぶ)
    internal static void Ensure(LDArmMesh arm)
    {
        if (!Application.isPlaying || arm == null || arm.GetComponentInParent<LDArmOverlap>() != null) return;
        // 腕の網目を2つ以上含む、いちばん近い親。無ければ腕の親の親
        Transform t = arm.transform.parent, pick = null;
        for (; t != null; t = t.parent) if (t.GetComponentsInChildren<LDArmMesh>(true).Length >= 2) { pick = t; break; }
        if (pick == null) pick = arm.transform.parent != null && arm.transform.parent.parent != null ? arm.transform.parent.parent : arm.transform.parent;
        if (pick == null || pick.GetComponent<LDArmOverlap>() != null) return;
        pick.gameObject.AddComponent<LDArmOverlap>();
    }
}
