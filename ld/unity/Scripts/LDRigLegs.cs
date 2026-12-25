// 体の絵から分けた脚(ld/rig/legs.py の legs.json・leg_L.png・leg_R.png・body_rest.png)を、股関節・膝・足首で曲げる。
//   使い方: アバターの一番上の物に付け、「脚の一覧」と3枚の絵を入れて、右上の︙から「脚を組み立てる」。
//     脚の支点(股関節 → 膝 → 足首)ができる。支点を回すか、SetTurn(全身の解きの答え)で動かす。
//   脚を曲げていない間と、「全身リグで曲げる」を切った時は、元の体の絵をそのまま出す(見た目は今までと同じ)。
//   曲げている間だけ、体の絵を「脚を除いた体」へ差し替えて、脚の網目を出す。
using System;
using System.Collections.Generic;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(190)]
[ExecuteAlways]
public sealed class LDRigLegs : MonoBehaviour
{
    [Serializable]
    public sealed class Leg
    {
        [Tooltip("leg_L は画面の左、leg_R は画面の右の脚。")]
        [LDLabel("部品の名前")] public string id = "";
        [LDLabel("股関節の支点")] public Transform hip;
        [LDLabel("膝の支点")] public Transform knee;
        [LDLabel("足首の支点")] public Transform foot;
        [LDLabel("脚の網目")] public LDRigPartMesh mesh;
        [Tooltip("この脚が付く骨(HumanBodyBones。キャラ本人の左右)")]
        [LDLabel("骨(股関節・膝・足首)")] public string[] bones = new string[0];
        [Tooltip("服から付け根が見えない範囲。外へ開くのが正。絵から自動で測った値です。")]
        [LDLabel("股関節を動かしてよい範囲(度)")] public Vector2 hipLimit = new Vector2(-15f, 45f);
        [LDLabel("膝を動かしてよい範囲(度)")] public Vector2 kneeLimit = new Vector2(-140f, 140f);
        [LDLabel("足首を動かしてよい範囲(度)")] public Vector2 footLimit = new Vector2(-20f, 20f);
        [LDLabel("範囲がここで止まった理由")] public string stop = "";
        internal Quaternion[] rest;
    }

    [Tooltip("オフにすると、元の体の絵だけに戻します。")]
    [LDLabel("全身リグで曲げる")] public bool useRig = true;
    [Tooltip("服から付け根が見える角度・絵の外の膝を動かさないように、下の範囲で止めます。")]
    [LDLabel("動かしてよい範囲で止める")] public bool keepInRange = true;

    [Header("素材(rig/generated/legs の中身)")]
    [LDLabel("脚の一覧(legs.json)")] public TextAsset data;
    [LDLabel("脚を除いた体の絵(body_rest)")] public Texture2D bodyRest;
    [LDLabel("画面の左の脚の絵(leg_L)")] public Texture2D legL;
    [LDLabel("画面の右の脚の絵(leg_R)")] public Texture2D legR;

    [Header("つなぐ所(空なら自動で探します)")]
    [LDLabel("体の支点(BodyPivot)")] public Transform bodySpace;
    [LDLabel("体の絵(body)")] public SpriteRenderer body;

    [Header("できた脚")]
    [LDLabel("脚")] public List<Leg> legs = new List<Leg>();

    Sprite original, cut;
    // 脚の網目を出しているか(体の絵を差し替えているか)
    public bool Showing { get; private set; }

    [ContextMenu("脚を組み立てる")]
    public void Build()
    {
        Show(false); Clear();
        if (data == null) { Debug.LogWarning("LD 脚: 「脚の一覧(legs.json)」を入れてください。", this); return; }
        var J = (Dictionary<string, object>)LDRigJson.Parse(data.text);
        if (bodySpace == null) bodySpace = LDRigNeckSpine.Find(transform, "BodyPivot") ?? transform;
        if (body == null) { var t = LDRigNeckSpine.Find(transform, "body"); if (t != null) body = t.GetComponent<SpriteRenderer>(); }
        var bj = Get(J, "body") as Dictionary<string, object>; var list = Get(J, "legs") as List<object>;
        if (bj == null || list == null || list.Count == 0) { Debug.LogWarning("LD 脚: この絵には、動かせる脚がありません。", this); return; }
        if (body == null || body.sprite == null || bodyRest == null) { Debug.LogWarning("LD 脚: 体の絵(body)と「脚を除いた体の絵」を入れてください。", this); return; }
        // 元絵の画素 → 体の支点の中の位置: 体の絵の置き場所から決める
        var box = Nums(bj["box"]); var sp = body.sprite; float ppu = sp.pixelsPerUnit; int fail = 0;
        Func<float, float, Vector3> at = (x, y) => { float lx = (x - box[0] - (body.flipX ? box[2] - sp.pivot.x : sp.pivot.x)) / ppu, ly = (box[1] + box[3] - y - sp.pivot.y) / ppu; return bodySpace.InverseTransformPoint(body.transform.TransformPoint(new Vector3(lx, ly, 0f))); };
        float unit = (at(box[0] + 100f, box[1]) - at(box[0], box[1])).magnitude / 100f;      // 1画素の大きさ(体の支点の中)
        foreach (Dictionary<string, object> q in list)
        {
            var L = new Leg { id = (string)q["id"], stop = Get(q, "stop") as string ?? "" }; var tex = L.id.EndsWith("L", StringComparison.Ordinal) ? legL : legR;
            if (tex == null) { Debug.LogWarning("LD 脚: 「" + L.id + "」の絵がありません。", this); fail++; continue; }
            var js = (List<object>)q["joints"]; var half = Nums(q["half"]); var tip = Nums(q["tip"]); var b = Nums(q["box"]); var names = new List<string>(); foreach (var n in (List<object>)q["bones"]) names.Add((string)n);
            L.bones = names.ToArray(); var lim = (Dictionary<string, object>)q["limits"]; L.hipLimit = Range(lim["hip"]); L.kneeLimit = Range(lim["knee"]); L.footLimit = Range(lim["foot"]);
            string jp = L.id.EndsWith("L", StringComparison.Ordinal) ? "画面の左" : "画面の右"; Transform par = bodySpace; var piv = new Transform[4]; string[] nm = { "股関節", "膝", "足首", "つま先" };
            for (int k = 0; k < 4; k++)
            {
                var p = k < 3 ? Nums(js[k]) : tip; var g = new GameObject("LD脚の支点_" + nm[k] + "(" + jp + ")"); g.transform.SetParent(par, false);
                g.transform.localPosition = par.InverseTransformPoint(bodySpace.TransformPoint(at(p[0], p[1]))); piv[k] = g.transform; par = g.transform;
            }
            L.hip = piv[0]; L.knee = piv[1]; L.foot = piv[2];
            var m = new GameObject("LD脚の絵(" + jp + ")"); m.SetActive(false); m.transform.SetParent(bodySpace, false); m.AddComponent<MeshFilter>(); m.AddComponent<MeshRenderer>();
            var pm = m.AddComponent<LDRigPartMesh>(); L.mesh = pm;
            for (int k = 0; k < 3; k++) pm.joints.Add(new LDRigPartMesh.Joint { pivot = piv[k], bone = L.bones[k], halfPx = half[k] });
            foreach (var j in pm.joints) { var kd = LDRigBones.Kind(j.bone); if (kd != null) j.Set(kd.bend); }
            pm.tip = piv[3]; pm.texture = tex; var tl = at(b[0], b[1]); pm.topLeft = new Vector2(tl.x, tl.y); pm.pixelsPerUnit = 1f / unit; pm.sortingOrder = (int)Num(q["order"]);
            pm.side = piv[0].localPosition.x < at((Num(((Dictionary<string, object>)J["image"])["w"])) * .5f, 0f).x ? LDRigPartMesh.Side.Left : LDRigPartMesh.Side.Right;
            pm.step = Mathf.Max(4, Mathf.RoundToInt(half[1] / 5f));
            legs.Add(L);
        }
        if (fail > 0) { Clear(); return; }
        foreach (var L in legs) { L.mesh.gameObject.SetActive(true); if (!L.mesh.Built) L.mesh.Build(); var r = L.mesh.GetComponent<MeshRenderer>(); r.enabled = false; }
        Remember(); LateUpdate();
    }

    [ContextMenu("組み立てた脚を消す")]
    public void Clear()
    {
        Show(false);
        foreach (var L in legs) { if (L.mesh != null) LDRigMeshTools.Kill(L.mesh.gameObject); if (L.hip != null) LDRigMeshTools.Kill(L.hip.gameObject); }
        legs.Clear();
    }

    void Remember() { foreach (var L in legs) L.rest = new[] { L.hip.localRotation, L.knee.localRotation, L.foot.localRotation }; }
    void OnEnable() { bool ready = legs.Count > 0; foreach (var L in legs) if (L.hip == null || L.knee == null || L.foot == null || L.mesh == null) ready = false; if (ready) { foreach (var L in legs) { L.hip.localRotation = L.knee.localRotation = L.foot.localRotation = Quaternion.identity; } Remember(); } }
    void OnDisable() { Show(false); }
    void OnDestroy() { LDRigMeshTools.Kill(cut); }

    /// <summary>骨の名前の脚を、描かれた姿勢からの回転(度、画面で時計回りが正。全身の解き LDRigSolver の turn と同じ向き)で曲げる</summary>
    public void SetTurn(string upperLegBone, float hip, float knee, float foot)
    {
        foreach (var L in legs)
        {
            if (L.rest == null || L.bones.Length < 1 || L.bones[0] != upperLegBone) continue;
            if (keepInRange) Clamp(L, ref hip, ref knee, ref foot);
            Turn(L.hip, L.rest[0], hip); Turn(L.knee, L.rest[1], knee); Turn(L.foot, L.rest[2], foot);
        }
    }
    // 股関節・足首の範囲は「外へが正」、膝はどちらへも同じ幅なので画面の向きのまま
    static void Clamp(Leg L, ref float hip, ref float knee, ref float foot)
    {
        float s = OutSign(L); hip = s * Mathf.Clamp(s * hip, L.hipLimit.x, L.hipLimit.y); knee = Mathf.Clamp(knee, L.kneeLimit.x, L.kneeLimit.y); foot = s * Mathf.Clamp(s * foot, L.footLimit.x, L.footLimit.y);
    }
    // 画面の左の脚は、時計回りで外へ開く
    static float OutSign(Leg L) => L.mesh != null && L.mesh.side == LDRigPartMesh.Side.Right ? -1f : 1f;
    static void Turn(Transform t, Quaternion rest, float deg) { t.localRotation = rest * Quaternion.AngleAxis(-deg, Vector3.forward); }

    void LateUpdate()
    {
        if (legs.Count == 0) return;
        bool on = false;
        if (useRig) foreach (var L in legs)
        {
            if (L.rest == null || L.hip == null || L.knee == null || L.foot == null) return;
            if (keepInRange)
            {
                // 支点を手で回した時も範囲で止める
                float h = -Deg(L.rest[0], L.hip), k = -Deg(L.rest[1], L.knee), f = -Deg(L.rest[2], L.foot), h0 = h, k0 = k, f0 = f; Clamp(L, ref h, ref k, ref f);
                if (Mathf.Abs(h - h0) > .01f) Turn(L.hip, L.rest[0], h); if (Mathf.Abs(k - k0) > .01f) Turn(L.knee, L.rest[1], k); if (Mathf.Abs(f - f0) > .01f) Turn(L.foot, L.rest[2], f);
            }
            if (Mathf.Abs(Deg(L.rest[0], L.hip)) + Mathf.Abs(Deg(L.rest[1], L.knee)) + Mathf.Abs(Deg(L.rest[2], L.foot)) > .01f) on = true;
        }
        Show(on);
    }
    static float Deg(Quaternion rest, Transform t) => LDRigMeshTools.DeltaZ(rest, t.localRotation) * Mathf.Rad2Deg;

    // 体の絵を「脚を除いた体」へ差し替えて脚の網目を出す・元へ戻す
    void Show(bool on)
    {
        if (body == null) return;
        if (on == Showing) { if (on) Soft(true); return; }
        if (on)
        {
            var o = body.sprite; if (o == null || bodyRest == null) return;
            if (cut == null || original != o) { LDRigMeshTools.Kill(cut); cut = Sprite.Create(bodyRest, new Rect(0, 0, bodyRest.width, bodyRest.height), new Vector2(o.pivot.x / o.rect.width, o.pivot.y / o.rect.height), o.pixelsPerUnit * bodyRest.width / o.rect.width, 0, SpriteMeshType.FullRect); cut.name = "body_rest"; cut.hideFlags = HideFlags.DontSave; }
            original = o; body.sprite = cut;
        }
        else if (original != null && body.sprite == cut) body.sprite = original;
        foreach (var L in legs) if (L.mesh != null) { var r = L.mesh.GetComponent<MeshRenderer>(); if (r != null) r.enabled = on; }
        Showing = on; Soft(on);
    }
    // OpenekoSoftBody が作った体の網目(body_soft)が出ている時は、その絵も差し替える
    void Soft(bool on)
    {
        if (original == null) return; var t = LDRigNeckSpine.Find(body.transform, "body_soft"); var r = t != null ? t.GetComponent<MeshRenderer>() : null;
        if (r != null && r.sharedMaterial != null) { Texture want = on ? bodyRest : original.texture; if (r.sharedMaterial.mainTexture != want) r.sharedMaterial.mainTexture = want; }
    }

    internal static object Get(Dictionary<string, object> d, string k) { object v; return d.TryGetValue(k, out v) ? v : null; }
    internal static float Num(object o) => Convert.ToSingle(o, System.Globalization.CultureInfo.InvariantCulture);
    internal static float[] Nums(object o) { var l = (List<object>)o; var r = new float[l.Count]; for (int i = 0; i < r.Length; i++) r[i] = Num(l[i]); return r; }
    static Vector2 Range(object o) { var v = Nums(o); return new Vector2(v[0], v[1]); }
}
