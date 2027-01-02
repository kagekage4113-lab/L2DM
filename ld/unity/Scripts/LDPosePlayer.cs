// 姿勢の一覧(poses.json)を読み、名前・感情で呼び出して LDRigSolver を動かす。
//   外から: Play("悩む") / Play("think") / Release()。感情に合わせる時は、OpenekoEmotion の今の感情の名前と同じ「別の呼び名」を持つ姿勢へ移る。
//   Inspector で姿勢を直して試し、右クリックメニュー「姿勢を JSON にして Console に出す」で poses.json の中身を取り出せる。
using System;
using UnityEngine;
using Openeko;

[DefaultExecutionOrder(120)]
public sealed class LDPosePlayer : MonoBehaviour
{
    [LDLabel("全身の解き(空なら同じ物から探す)")] public LDRigSolver solver;
    [Tooltip("ld/rig/poses.json の写し。")]
    [LDLabel("姿勢の一覧(poses.json)")] public TextAsset posesJson;
    [Tooltip("オン: 始まる時に poses.json を読み、下の一覧を置き換えます。Inspector で直した値を使う時はオフにします。")]
    [LDLabel("始まる時に JSON を読む")] public bool loadOnStart = true;
    [LDLabel("姿勢")] public LDPoseData[] poses = new LDPoseData[0];
    [LDLabel("身ぶり")] public LDGesture[] gestures = new LDGesture[0];

    [Header("感情とのつなぎ")]
    [Tooltip("オン: 感情が変わったら、同じ名前の姿勢へ移ります。その名前の姿勢が無い感情では、ふだんの姿勢へ戻します。")]
    [LDLabel("感情に合わせて姿勢も変える")] public bool followEmotion = true;
    [LDLabel("感情(空なら自動で探す)")] public OpenekoEmotion emotion;
    [LDLabel("左右を入れ替える")] public bool mirror;

    [Header("くり返す動き(ダンスなど)")]
    [Tooltip("曲に合わせる時は、曲の BPM ÷ 120 を入れます。")]
    [LDLabel("ダンスの速さ(1 で1分に120拍)", .25f, 2f)] public float danceTempo = 1f;
    [LDLabel("ダンスの大きさ(1 が標準)", 0f, 1.5f)] public float danceSize = 1f;

    LDPoseBlend blend; LDRigSolverCore core; string lastEmotion;

    /// <summary>姿勢を始めた・やめた回数(同じ姿勢をもう一度呼んだ時も増える)。</summary>
    public int Started { get; private set; }
    /// <summary>今の身ぶり(していなければ null)と、する側の腕(0 左・1 右。骨の名前)。</summary>
    public LDGestureRun Act { get { return blend != null ? blend.Act : null; } }
    public bool Raised(int side) { return blend != null && blend.Raised(side); }
    public int ActSide { get { return blend != null ? blend.ActSide : 0; } }
    public LDPoseData Current { get { return blend != null ? blend.Current : null; } }

    void OnEnable()
    {
        if (solver == null) solver = GetComponent<LDRigSolver>();
        if (solver == null) { Debug.LogWarning("LD 姿勢: 全身の解き(LDRigSolver)がありません。", this); enabled = false; return; }
        if (loadOnStart && posesJson != null) Load();
        if (emotion == null) { var all = FindObjectsOfType<OpenekoEmotion>(); if (all != null && all.Length > 0) emotion = all[0]; }
        lastEmotion = null;
    }
    void OnDisable() { if (solver != null) solver.posed = false; blend = null; core = null; }

    [ContextMenu("姿勢を JSON から読み直す")]
    public void Load()
    {
        var f = posesJson != null ? JsonUtility.FromJson<LDPoseFile>(posesJson.text) : null;
        if (f == null || f.schema != 1 || f.poses == null) { Debug.LogWarning("LD 姿勢: poses.json の形が違います。", this); return; }
        poses = f.poses; gestures = f.gestures ?? new LDGesture[0];
    }
    [ContextMenu("姿勢を JSON にして Console に出す")]
    void Dump() { Debug.Log(JsonUtility.ToJson(new LDPoseFile { poses = poses, gestures = gestures }, true), this); }

    public LDPoseData Find(string key) { if (poses != null) foreach (var p in poses) if (p != null && p.Matches(key)) return p; return null; }

    /// <summary>名前・別名で姿勢へ移る。見つからなければ何もせず false。</summary>
    public bool Play(string key) { var p = Find(key); if (p == null || !Ready()) return false; blend.gestures = gestures; blend.Play(p, mirror); Started++; return true; }
    /// <summary>ふだんの姿勢へ戻す。</summary>
    public void Release() { if (Ready() && blend.Current != null) { blend.Play(null); Started++; } }

    bool Ready()
    {
        if (solver == null || solver.Core == null) return false;
        if (core != solver.Core) { core = solver.Core; blend = new LDPoseBlend(core, solver.Goal); solver.posed = true; }   // 骨を読み直した時は作り直す
        return true;
    }

    void Update()
    {
        if (!Ready()) return;
        if (followEmotion && emotion != null && emotion.current != lastEmotion)
        {
            lastEmotion = emotion.current;
            if (!Play(lastEmotion)) Release();
        }
        blend.gestures = gestures; blend.tempo = danceTempo; blend.size = danceSize; blend.Update(Mathf.Min(Time.deltaTime, .1f));
    }
}
