// 動き・表情・録画した演技を、別々に選んで重ねる入り口。
//   Play("ダンス") … 姿勢・ダンス(LDPosePlayer)か、録画した演技を名前で呼ぶ。表情は変えない。踊りながら、録画した顔の演技を重ねることもできる
//   SetExpression("笑い（喜び）", 1f) … 表情だけを選ぶ。踊っていても、カメラで動かしていても、その上に残る。"" でふつうへ戻す
//   Stop() … 動きを止めて、ふだんへ戻す(表情はそのまま)
//   StartRecording() / StopRecording("あいさつ", false) … カメラの動きを録って、名前で呼べる演技にする。LDRigPlayer.SetEmotion("あいさつ") でも呼べる
//   録画は StreamingAssets/LDRecordings に、1つ1ファイル(JSON)で残る。どのキャラの場面でも同じ録画を使える。
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-60)]   // LDFaceDrive(-50) より先に、演技の値を入れる
    [DisallowMultipleComponent]
    public sealed class LDActor : MonoBehaviour
    {
        [LDLabel("顔を動かす部品(空なら同じ物から)")] public LDFaceDrive drive;
        [Tooltip("StreamingAssets の中のフォルダの名前。")]
        [LDLabel("録画を置くフォルダ")] public string folder = "LDRecordings";
        [LDLabel("録画した演技の強さ", 0f, 1f)] public float strength = 1f;
        [LDLabel("始まる時に呼ぶ動き(空なら何もしない)")] public string startMotion = "";
        [LDLabel("始まる時の表情(空なら何もしない)")] public string startExpression = "";

        readonly List<LDPerformance> list = new List<LDPerformance>(); readonly LDPerformanceRecorder recorder = new LDPerformanceRecorder();
        LDPerformance playing; float time, lastW, fade, oldW; readonly float[] value = LDFaceValues.New(), old = LDFaceValues.New();
        LDRigPlayer rig; LDFace face; OpenekoEmotion emotion; bool ready; int waited;

        /// <summary>録画した演技の一覧。</summary>
        public IList<LDPerformance> Recordings { get { return list; } }
        /// <summary>いま再生している録画の名前(無ければ "")。</summary>
        public string PlayingRecording { get { return playing != null ? playing.name : ""; } }
        /// <summary>いまの姿勢・ダンスの名前(無ければ "")。</summary>
        public string PlayingPose { get { return rig != null && rig.Running && rig.poses != null && rig.poses.Current != null ? rig.poses.Current.name : ""; } }
        public string ExpressionName { get; private set; } = "";
        public float ExpressionStrength { get; private set; } = 1f;
        public bool Recording { get { return recorder.Recording; } }
        public float RecordingSeconds { get { return recorder.Seconds; } }
        /// <summary>一覧や状態が変わるたびに増える。</summary>
        public int Version { get; private set; }
        /// <summary>最後にうまくいかなかった理由・終わったこと(日本語)。</summary>
        public string Message { get; private set; } = "";
        bool Tell(string s, bool ok = false) { Message = s; Version++; if (!ok && s != "") Debug.LogWarning("LD 演技: " + s, this); return ok; }

        public string Folder { get { return Path.Combine(Application.streamingAssetsPath, string.IsNullOrEmpty(folder) ? "LDRecordings" : folder); } }

        void Awake()
        {
            if (drive == null) drive = GetComponentInChildren<LDFaceDrive>(true); rig = GetComponentInChildren<LDRigPlayer>(true); face = GetComponentInChildren<LDFace>(true); emotion = GetComponentInChildren<OpenekoEmotion>(true);
            Reload();
        }
        void OnEnable() { if (rig != null) rig.playRecorded = PlayRecorded; }
        void OnDisable() { if (rig != null) { rig.playRecorded = null; rig.keepExpression = false; } recorder.Cancel(); playing = null; if (drive != null) drive.actingWeight = 0f; }

        /// <summary>フォルダの録画を読み直す。</summary>
        [ContextMenu("録画を読み直す")]
        public void Reload()
        {
            list.Clear(); string bad = "";
            if (Directory.Exists(Folder))
            {
                var files = Directory.GetFiles(Folder, "*.json"); Array.Sort(files, StringComparer.Ordinal);
                foreach (var f in files)
                {
                    LDPerformance p = null; string why; try { p = JsonUtility.FromJson<LDPerformance>(File.ReadAllText(f)); why = p == null ? "読めません" : p.Check(); } catch (Exception e) { why = e.Message; }
                    if (why == null && Find(p.name) == null) list.Add(p); else bad += (bad == "" ? "" : "、") + Path.GetFileName(f) + "(" + (why ?? "同じ名前があります") + ")";
                }
            }
            Tell(bad == "" ? "" : "使えない録画を飛ばしました: " + bad, bad == "");
        }

        public LDPerformance Find(string name) { name = (name ?? "").Trim(); foreach (var p in list) if (string.Equals(p.name, name, StringComparison.OrdinalIgnoreCase)) return p; return null; }

        // ---------------------------------------------------------------- 動き
        /// <summary>呼べる姿勢・ダンスの名前。全身リグが無いキャラでは空。</summary>
        public List<string> PoseNames() { var l = new List<string>(); if (rig != null && rig.Running && rig.poses != null && rig.poses.poses != null) foreach (var p in rig.poses.poses) if (p != null) l.Add(p.name); return l; }

        /// <summary>名前の動きを始める。録画した演技が先、無ければ姿勢・ダンス。表情は変えない。知らない名前なら false。</summary>
        public bool Play(string name)
        {
            if (PlayRecorded(name)) return true;
            if (rig != null && rig.Running && rig.poses != null && rig.poses.Play(name)) { Version++; return true; }
            return Tell("「" + name + "」という動きはありません。");
        }
        bool PlayRecorded(string name)
        {
            if (string.IsNullOrEmpty(name)) { StopRecorded(); return false; }
            var p = Find(name); if (p == null) return false; Hand(); playing = p; time = 0f; Version++; return true;
        }
        /// <summary>姿勢・ダンスだけをやめる。</summary>
        public void StopPose() { if (rig != null && rig.Running && rig.poses != null) rig.poses.Release(); Version++; }
        /// <summary>録画した演技だけをやめる。</summary>
        public void StopRecorded() { if (playing == null) return; Hand(); playing = null; Version++; }
        /// <summary>動きを全部やめて、ふだんへ戻す(表情はそのまま)。</summary>
        public void Stop() { StopRecorded(); StopPose(); }
        void Hand() { Array.Copy(value, old, value.Length); fade = lastW > 0f ? 1f : 0f; oldW = lastW; }   // 今の形から、なめらかに移る

        // ---------------------------------------------------------------- 表情
        static readonly LDFace.Expression[] Faces = (LDFace.Expression[])Enum.GetValues(typeof(LDFace.Expression));
        /// <summary>表情の画面に出す名前(LDFace の Inspector と同じ)。</summary>
        static string Label(LDFace.Expression e)
        {
            var f = typeof(LDFace.Expression).GetField(e.ToString()); var a = f != null ? (InspectorNameAttribute)Attribute.GetCustomAttribute(f, typeof(InspectorNameAttribute)) : null; return a != null ? a.displayName : e.ToString();
        }
        public List<string> ExpressionNames()
        {
            var l = new List<string>(); if (face != null) foreach (var e in Faces) l.Add(Label(e));
            else if (emotion != null && emotion.presets != null) foreach (var p in emotion.presets) if (p != null) l.Add(p.name); return l;
        }
        /// <summary>表情だけを選ぶ。name は一覧の名前か英語の名前(Joy など)。"" で、選ぶのをやめて ふつう へ戻す(感情に合わせて変わるようになる)。</summary>
        public bool SetExpression(string name, float power = 1f)
        {
            name = (name ?? "").Trim(); power = Mathf.Clamp01(power);
            if (face != null)
            {
                bool found = name == ""; var pick = LDFace.Expression.Normal; if (!found) foreach (var e in Faces) if (string.Equals(e.ToString(), name, StringComparison.OrdinalIgnoreCase) || Label(e) == name) { pick = e; found = true; }
                if (!found) return Tell("「" + name + "」という表情はありません。");
                face.expression = pick; face.expressionStrength = name == "" ? 1f : power; if (rig != null) rig.keepExpression = name != ""; name = name == "" ? "" : Label(pick);
            }
            else if (emotion != null) { emotion.SetEmotion(name == "" ? "natural" : name); if (name != "" && !string.Equals(emotion.current, name, StringComparison.OrdinalIgnoreCase)) return Tell("「" + name + "」という表情はありません。"); }
            else return Tell("このキャラには、表情を変える部品がありません。");
            ExpressionName = name; ExpressionStrength = power; Version++; return true;
        }

        // ---------------------------------------------------------------- 録画
        /// <summary>カメラの動きの録画を始める。</summary>
        public bool StartRecording()
        {
            if (drive == null || !drive.cameraOn) return Tell("カメラが動いていないので、録画できません。");
            recorder.Begin(); Tell("", true); return true;
        }
        public void CancelRecording() { recorder.Cancel(); Tell("録画をやめました。", true); }
        /// <summary>録画を止めて、名前を付けて残す。同じ名前があれば、後ろに番号を付ける。</summary>
        public LDPerformance StopRecording(string name, bool loop)
        {
            if (!recorder.Recording) { Tell("録画していません。"); return null; } var now = DateTime.Now;
            var p = recorder.End(Free(Clean(name), now), loop, now.ToString("yyyy-MM-ddTHH:mm:sszzz")); if (p == null) { Tell("短すぎる(1秒より短い)か、動きが無かったので、残しませんでした。"); return null; }
            string why = p.Check(); if (why != null) { Tell("録画を残せませんでした: " + why); return null; }
            if (!Save(p)) return null; list.Add(p); Tell("「" + p.name + "」を残しました(" + p.Length.ToString("F1") + "秒)。", true); return p;
        }
        // ファイルの名前に使えない字を除く
        static string Clean(string s)
        {
            s = (s ?? "").Trim(); foreach (var c in "\\/:*?\"<>|") s = s.Replace(c.ToString(), ""); var b = new System.Text.StringBuilder(); foreach (var c in s) if (!char.IsControl(c)) b.Append(c);
            s = b.ToString().Trim().TrimStart('.').TrimEnd('.', ' '); return s.Length > 40 ? s.Substring(0, 40) : s;
        }
        string Free(string name, DateTime now)
        {
            if (name == "") name = "演技 " + now.ToString("MM-dd HHmm"); string n = name; for (int i = 2; Find(n) != null || Taken(n) || (rig != null && rig.poses != null && rig.poses.Find(n) != null); i++) n = name + " " + i; return n;
        }
        bool Taken(string n) { return File.Exists(PathOf(n)); }
        string PathOf(string name) { return Path.Combine(Folder, name + ".json"); }
        bool Save(LDPerformance p)
        {
            try { Directory.CreateDirectory(Folder); string f = PathOf(p.name), t = f + ".tmp"; File.WriteAllText(t, JsonUtility.ToJson(p)); if (File.Exists(f)) File.Delete(f); File.Move(t, f); return true; }
            catch (Exception e) { Tell("録画をファイルに書けませんでした: " + e.Message); return false; }
        }
        /// <summary>切り取る範囲(秒)・速さ・くり返しを変えて残す。録った動きそのものは変えない。</summary>
        public bool Edit(string name, float from, float to, float speed, bool loop)
        {
            var p = Find(name); if (p == null) return Tell("「" + name + "」という録画はありません。");
            if (!(from >= 0f) || !(to <= p.duration + .01f) || !(to - from >= .3f) || !(speed >= .25f && speed <= 4f)) return Tell("始めと終わりは録画の中で0.3秒以上あけて、速さは0.25〜4で入れてください。");
            p.trimStart = from; p.trimEnd = Mathf.Min(to, p.duration); p.speed = speed; p.loop = loop; if (!Save(p)) return false; return Tell("「" + p.name + "」を直しました(" + p.Length.ToString("F1") + "秒)。", true);
        }
        /// <summary>一覧から外す。ファイルは消さず、「外した録画」フォルダへ移す。</summary>
        public bool Remove(string name)
        {
            var p = Find(name); if (p == null) return Tell("「" + name + "」という録画はありません。"); if (playing == p) StopRecorded();
            try { string d = Path.Combine(Folder, "外した録画"); Directory.CreateDirectory(d); string f = PathOf(p.name), to = Path.Combine(d, p.name + ".json"); for (int i = 2; File.Exists(to); i++) to = Path.Combine(d, p.name + " " + i + ".json"); if (File.Exists(f)) File.Move(f, to); }
            catch (Exception e) { return Tell("ファイルを移せませんでした: " + e.Message); }
            list.Remove(p); return Tell("「" + p.name + "」を外しました。", true);
        }

        // ---------------------------------------------------------------- 毎コマ
        void Update()
        {
            if (!ready && (rig == null || rig.Running || !rig.useRig || rig.Status != "" || waited++ > 5))
            {
                ready = true; Version++; if (startExpression != "") SetExpression(startExpression); if (startMotion != "") Play(startMotion);
            }
            if (rig != null && (rig.Running ? PlayingPose : "") != shownPose) { shownPose = PlayingPose; Version++; }   // 姿勢が自分で終わった時も、画面へ知らせる
            float dt = Time.deltaTime, w = 0f;
            if (playing != null) { bool done; w = playing.Sample(time, value, out done); time += dt; if (done) { playing = null; Version++; } }
            else LDFaceValues.Reset(value);
            if (fade > 0f)
            {
                fade = Mathf.Max(0f, fade - dt / .3f); float q = fade * fade * (3f - 2f * fade), a = oldW * q, b = w * (1f - q), all = a + b;
                if (all > 0f) for (int i = 0; i < value.Length; i++) value[i] = (old[i] * a + value[i] * b) / all; w = all;
            }
            lastW = w; if (drive != null) { Array.Copy(value, drive.Acting, value.Length); drive.actingWeight = w * strength; }
            if (recorder.Recording) Capture(dt);
        }
        string shownPose = "";

        readonly float[] shot = LDFaceValues.New();
        void Capture(float dt)
        {
            if (drive == null) return; LDFaceValues.Reset(shot); LDFaceValues.Layer(shot, drive.CameraNow, drive.CameraWeight);
            if (!recorder.Add(dt, shot)) { var p = StopRecording("", false); if (p != null) Tell("60秒になったので止めて、「" + p.name + "」として残しました。", true); }
        }
    }
}
