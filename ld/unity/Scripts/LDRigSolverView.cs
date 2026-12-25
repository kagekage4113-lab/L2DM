// 全身の解きを、絵が無くても試せる棒人間の画面(確かめ用。配信などには要らない)。
//   空のオブジェクトに LDRigSolver(rig.json を入れる)と、必要なら LDPosePlayer(poses.json を入れる)と、これを付けて再生する。
//   丸(頭・両手・両足・腰)をマウスでつかんで動かす。離すとその場に残る。R で全部ふだんへ。左上のボタンで姿勢を呼ぶ。
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(260)]
public sealed class LDRigSolverView : MonoBehaviour
{
    [LDLabel("全身の解き(空なら同じ物から探す)")] public LDRigSolver solver;
    [LDLabel("姿勢(空なら同じ物から探す)")] public LDPosePlayer player;
    [LDLabel("カメラ(空ならメインカメラ)")] public Camera cam;
    [LDLabel("線の太さ", .01f, .5f)] public float lineWidth = .08f;
    [LDLabel("つかむ丸の大きさ", .05f, 1f)] public float handleSize = .25f;
    [LDLabel("描く順")] public int order = 500;
    [LDLabel("姿勢のボタンを出す")] public bool showButtons = true;

    static readonly string[] BoneNames = { "Spine", "Chest", "Neck", "Head", "LeftShoulder", "RightShoulder", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm", "RightHand",
        "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot" };
    static readonly string[] HandleBones = { "Head", "Hips", "LeftHand", "RightHand", "LeftFoot", "RightFoot" };
    readonly LineRenderer[] lines = new LineRenderer[18]; readonly LineRenderer[] rings = new LineRenderer[6];
    readonly Transform[] handles = new Transform[6]; readonly bool[] used = new bool[6];
    Material mat; int drag = -1; Vector3 grab; GameObject holder;

    void OnEnable()
    {
        if (solver == null) solver = GetComponent<LDRigSolver>(); if (player == null) player = GetComponent<LDPosePlayer>();
        if (solver == null) { Debug.LogWarning("LD 棒人間: 全身の解き(LDRigSolver)がありません。", this); enabled = false; return; }
        mat = new Material(Shader.Find("Sprites/Default")); holder = new GameObject("LD 棒人間"); holder.transform.SetParent(transform, false);
        for (int i = 0; i < lines.Length; i++) lines[i] = Line(BoneNames[i], 2, BoneNames[i].StartsWith("Left") ? new Color(.2f, .45f, .85f) : BoneNames[i].StartsWith("Right") ? new Color(.85f, .3f, .2f) : new Color(.25f, .25f, .25f));
        for (int i = 0; i < rings.Length; i++) { rings[i] = Line("つかむ所 " + HandleBones[i], 17, new Color(1f, .6f, 0f)); handles[i] = new GameObject("目標 " + HandleBones[i]).transform; handles[i].SetParent(holder.transform, false); }
    }
    void OnDisable() { ReleaseAll(); if (holder != null) Destroy(holder); if (mat != null) Destroy(mat); }

    LineRenderer Line(string n, int points, Color c)
    {
        var g = new GameObject(n); g.transform.SetParent(holder.transform, false); var l = g.AddComponent<LineRenderer>();
        l.sharedMaterial = mat; l.useWorldSpace = true; l.positionCount = points; l.startColor = l.endColor = c; l.sortingOrder = order; return l;
    }

    void ReleaseAll() { for (int i = 0; i < 6; i++) { used[i] = false; Bind(i, null); } drag = -1; }
    void Bind(int i, Transform t)
    {
        if (solver == null) return;
        if (i == 0) solver.headTarget = t; else if (i == 1) solver.hipsTarget = t; else if (i == 2) solver.leftHandTarget = t; else if (i == 3) solver.rightHandTarget = t; else if (i == 4) solver.leftFootTarget = t; else solver.rightFootTarget = t;
    }

    bool HandlePoint(int i, out Vector3 p)
    {
        // 手は手首、足は足首、頭は首とのつなぎ目、腰は腰の点
        bool ok = solver.Core.Segment(HandleBones[i], out double ax, out double ay, out _, out _);
        if (!ok) { string alt = i == 2 ? "LeftLowerArm" : i == 3 ? "RightLowerArm" : i == 4 ? "LeftLowerLeg" : i == 5 ? "RightLowerLeg" : ""; if (alt != "") ok = solver.Core.Segment(alt, out _, out _, out ax, out ay); }
        p = ok ? solver.FromImage(ax, ay) : Vector3.zero; return ok;
    }

    void Update()
    {
        if (solver == null || solver.Core == null) return;
        if (Input.GetKeyDown(KeyCode.R)) { ReleaseAll(); if (player != null) player.Release(); return; }
        var c = cam ? cam : Camera.main; if (c == null) return;
        var m = Input.mousePosition; m.z = Mathf.Abs(c.transform.position.z - transform.position.z); var w = c.ScreenToWorldPoint(m); w.z = transform.position.z;
        if (Input.GetMouseButtonDown(0))
        {
            float best = handleSize * 1.5f; drag = -1;
            for (int i = 0; i < 6; i++) if (HandlePoint(i, out var p)) { p.z = w.z; float d = (p - w).magnitude; if (d < best) { best = d; drag = i; grab = p - w; } }
            if (drag >= 0) { handles[drag].position = w + grab; handles[drag].rotation = transform.rotation; used[drag] = true; Bind(drag, handles[drag]); }
        }
        if (Input.GetMouseButtonUp(0)) drag = -1;
        if (drag >= 0) handles[drag].position = w + grab;
    }

    void LateUpdate()
    {
        if (solver == null || solver.Core == null) return;
        for (int i = 0; i < lines.Length; i++)
        {
            bool on = solver.Core.Segment(BoneNames[i], out double ax, out double ay, out double bx, out double by); lines[i].enabled = on; if (!on) continue;
            lines[i].startWidth = lines[i].endWidth = lineWidth; lines[i].SetPosition(0, solver.FromImage(ax, ay)); lines[i].SetPosition(1, solver.FromImage(bx, by));
        }
        for (int i = 0; i < 6; i++)
        {
            bool on = HandlePoint(i, out var p); rings[i].enabled = on; if (!on) continue;
            if (used[i]) p = handles[i].position; rings[i].startWidth = rings[i].endWidth = lineWidth * .5f;
            for (int k = 0; k <= 16; k++) { float a = k * Mathf.PI / 8f; rings[i].SetPosition(k, p + new Vector3(Mathf.Cos(a), Mathf.Sin(a), 0f) * handleSize); }
        }
    }

    void OnGUI()
    {
        if (!showButtons || player == null || player.poses == null) return;
        float y = 10f;
        if (GUI.Button(new Rect(10f, y, 130f, 26f), "ふだん")) { ReleaseAll(); player.Release(); }
        foreach (var p in player.poses) { y += 30f; if (p != null && GUI.Button(new Rect(10f, y, 130f, 26f), p.name)) { ReleaseAll(); player.Play(p.name); } }
    }
}
