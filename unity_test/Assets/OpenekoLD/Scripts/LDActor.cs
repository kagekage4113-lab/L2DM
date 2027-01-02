// 動き・表情・録画した演技を、別々に選んで重ねる入り口。
//   Play("うなずく") … 言葉で足した動き(StreamingAssets/LDMotions の中の、AI が書いたファイル。LDWordMotion)。LDRigPlayer.SetEmotion("うなずく") でも呼べる。大きさと速さも変えられる: Play("うなずく", .6f, 1.2f)
//   Play("ダンス") … 姿勢・ダンス(LDPosePlayer)か、録画した演技を名前で呼ぶ。表情は変えない。踊りながら、録画した顔の演技を重ねることもできる
//   SetExpression("笑い（喜び）", 1f) … 表情だけを選ぶ。踊っていても、カメラで動かしていても、その上に残る。"" でふつうへ戻す
//   Stop() … 動きを止めて、ふだんへ戻す(表情はそのまま)
//   StartRecording() / StopRecording("あいさつ", false) … カメラの動きを録って、名前で呼べる演技にする。LDRigPlayer.SetEmotion("あいさつ") でも呼べる
//   録画は StreamingAssets/LDRecordings に、1つ1ファイル(JSON)で残る。どのキャラの場面でも同じ録画を使える。
//   付け方: 何もしなくてよい。再生すると、LD のアバターに自動で付く(数字を変えて残したい時は、自分で付けて直す)。
//   再生中に F6 を押すと、足した動きのボタンが出る。ファイルを直して保存すると、そのまま読み直す。
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;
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

        [Header("言葉で足した動き(LDMotions の中のファイル)")]
        [Tooltip("切ると、ファイルがあっても、無い時と同じになります。")]
        [LDLabel("使う")] public bool useMotions = true;
        [Tooltip("StreamingAssets の中のフォルダの名前。")]
        [LDLabel("動きを置くフォルダ")] public string motionFolder = "LDMotions";
        [LDLabel("動きの大きさ(1 で書いたとおり)", 0f, 1.5f)] public float motionSize = 1f;
        [LDLabel("動きの速さ(1 で書いたとおり)", .25f, 2f)] public float motionSpeed = 1f;
        [Tooltip("目が先に動き、顔、首の傾き、体の順に付いてくるまでの遅れです。0 にすると全部が同時に動いて、人形のように見えます。")]
        [LDLabel("目・頭・体のずれ(1 が標準)", 0f, 2f)] public float motionStagger = 1f;
        [LDLabel("顔を左右に振った時に、髪が遅れる強さ", 0f, 1f)] public float hairDrag = .35f;
        [LDLabel("足した動きのボタンを出すキー")] public KeyCode listKey = KeyCode.F6;
        [LDLabel("足した動きのボタンを出しておく")] public bool showList;

        [Header("始まる時")]
        [LDLabel("始まる時に呼ぶ動き(空なら何もしない)")] public string startMotion = "";
        [LDLabel("始まる時の表情(空なら何もしない)")] public string startExpression = "";

        readonly List<LDPerformance> list = new List<LDPerformance>(); readonly LDPerformanceRecorder recorder = new LDPerformanceRecorder();
        LDPerformance playing; float time, lastW, fade, oldW; readonly float[] value = LDFaceValues.New(), old = LDFaceValues.New();
        LDRigPlayer rig; LDFace face; OpenekoEmotion emotion; bool ready; int waited;
        readonly LDWordMotionList words = new LDWordMotionList(); LDWordMotion word; float wordSize = 1f, wordSpeed = 1f, turned; bool hopped, faceOn, noFace, keepWas, byIdle, idleTail; LDPoseData wordPose; LDFace.Expression faceWas; float powerWas; OpenekoMotion body; LDLively lively; LDReact react;

        /// <summary>録画した演技の一覧。</summary>
        public IList<LDPerformance> Recordings { get { return list; } }
        /// <summary>いま再生している録画の名前(無ければ "")。</summary>
        public string PlayingRecording { get { return playing != null ? playing.name : ""; } }
        /// <summary>言葉で足した動きの一覧。</summary>
        public IList<LDWordMotion> Motions { get { Look(); return words.Items; } }
        /// <summary>使えなかった動きのファイルと、その理由。</summary>
        public IList<string> BadMotions { get { Look(); return words.Bad; } }
        /// <summary>いま再生している、言葉で足した動きの名前(無ければ "")。</summary>
        public string PlayingMotion { get { return word != null ? word.name : ""; } }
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

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LD のアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var m in FindObjectsOfType<OpenekoMotion>()) if (m.GetComponentInChildren<LDFace>(true) != null && m.GetComponentInParent<LDActor>() == null && m.GetComponentInChildren<LDActor>(true) == null) m.gameObject.AddComponent<LDActor>();
        }
        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }

        public string Folder { get { return Path.Combine(Application.streamingAssetsPath, string.IsNullOrEmpty(folder) ? "LDRecordings" : folder); } }

        void Awake()
        {
            rig = Find<LDRigPlayer>(); face = Find<LDFace>(); emotion = Find<OpenekoEmotion>(); body = Find<OpenekoMotion>();
            if (drive == null) drive = Find<LDFaceDrive>(); if (drive == null && face != null) drive = gameObject.AddComponent<LDFaceDrive>();
            Reload();
        }
        void OnEnable() { if (rig != null) rig.playRecorded = PlayRecorded; }
        void OnDisable() { if (rig != null) { rig.playRecorded = null; rig.keepExpression = false; } recorder.Cancel(); playing = null; EndWord(); idleTail = false; if (react != null) react.idling = false; if (drive != null) { drive.actingWeight = 0f; drive.actingUses = LDWordMotion.All; } }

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
        public bool Play(string name) { return Play(name, 1f, 1f); }
        /// <summary>size・speed は、言葉で足した動きだけに効く(1 でふつう。大きさ 0.2〜1.5、速さ 0.25〜2)。</summary>
        public bool Play(string name, float size, float speed)
        {
            if (PlayRecorded(name, size, speed)) return true;
            if (rig != null && rig.Running && rig.poses != null && rig.poses.Play(name)) { Version++; return true; }
            return Tell("「" + name + "」という動きはありません。");
        }
        bool PlayRecorded(string name) { return PlayRecorded(name, 1f, 1f); }
        bool PlayRecorded(string name, float size, float speed)
        {
            if (string.IsNullOrEmpty(name)) { StopRecorded(); return false; }
            var p = Find(name); if (p == null) return PlayWord(name, size, speed); Hand(); EndWord(); playing = p; time = 0f; Version++; return true;
        }

        /// <summary>何もしていない時のしぐさ(LDIdle)として始める。呼ばれた動きと違い、眠くなるのを止めない。</summary>
        public bool PlayIdle(string name, float size, float speed) { if (playing != null || word != null || PlayingPose != "" || !PlayWord(name, size, speed)) return false; byIdle = true; return true; }
        /// <summary>いまの動きは、自分から始めたしぐさか。</summary>
        public bool Idling { get { return word != null && byIdle; } }

        // ---------------------------------------------------------------- 言葉で足した動き
        /// <summary>フォルダが変わっていれば、読み直す。</summary>
        void Look() { if (useMotions && words.Refresh(Path.Combine(Application.streamingAssetsPath, string.IsNullOrEmpty(motionFolder) ? "LDMotions" : motionFolder))) { Version++; foreach (var b in words.Bad) Debug.LogWarning("LD 動き: 使えないファイルを飛ばしました。" + b, this); } }
        bool PlayWord(string name, float size, float speed)
        {
            if (!useMotions) return false; if (rig != null && rig.Running && rig.poses != null && rig.poses.Find(name) != null) { LetFace(); noFace = true; return false; }   // 前からある姿勢の名前が先
            var m = words.Find((name ?? "").Trim()); if (m == null) { Look(); m = words.Find((name ?? "").Trim()); } if (m == null) { LetFace(); noFace = true; return false; }
            Hand(); EndWord(); word = m; playing = null; time = 0f; turned = 0f; hopped = noFace = byIdle = false; wordSize = Mathf.Clamp(size, .2f, 1.5f); wordSpeed = Mathf.Clamp(speed, .25f, 2f);
            if (m.pose != "" && rig != null && rig.Running && rig.poses != null && rig.poses.Find(m.pose) != null) { rig.SetEmotion(m.pose); wordPose = rig.poses.Current; noFace = false; }
            Version++; return true;
        }
        /// <summary>言葉で足した動きだけをやめる。</summary>
        public void StopMotion() { if (word == null) return; Hand(); EndWord(); Version++; }
        void EndWord()
        {
            if (word == null) return; LetFace(); word = null; if (wordPose != null && rig != null && rig.Running && rig.poses != null && rig.poses.Current != null && rig.poses.Current.name == wordPose.name) rig.SetEmotion("");
            wordPose = null; if (body != null) body.driveTurnSpeed = 0f; if (react != null) { react.moreBlush = 0f; react.calm = false; idleTail = byIdle; }
        }
        // 表情を借りる・返す。SetExpression で選んだ表情がある間と、途中で別の感情が呼ばれた後(noFace)は、借りない
        void TakeFace()
        {
            if (faceOn || noFace || face == null || ExpressionName != "" || word == null) return; LDFace.Expression pick; if (!Expression(word.expression, out pick)) return;
            faceWas = face.expression; powerWas = face.expressionStrength; keepWas = rig != null && rig.keepExpression; faceOn = true; face.expression = pick; face.expressionStrength = Mathf.Clamp01(word.expressionStrength); if (rig != null) rig.keepExpression = true;
        }
        /// <summary>借りている表情を、今すぐ返す(LDTalk が、話す前の表情を覚える時に使う)。</summary>
        public void ReturnFace() { LetFace(); noFace = true; }
        void LetFace() { if (!faceOn) return; faceOn = false; if (face != null) { face.expression = faceWas; face.expressionStrength = powerWas; } if (rig != null) rig.keepExpression = keepWas; }
        static bool Expression(string name, out LDFace.Expression pick)
        {
            name = (name ?? "").Trim(); foreach (var e in Faces) if (string.Equals(e.ToString(), name, StringComparison.OrdinalIgnoreCase) || Label(e) == name) { pick = e; return true; } pick = LDFace.Expression.Normal; return false;
        }
        float Word(float dt)
        {
            bool done; float w = word.Sample(time, motionStagger, value, out done); if (done) { EndWord(); LDFaceValues.Reset(value); Version++; return 0f; }
            float k = wordSize * motionSize; if (k != 1f) for (int i = 0; i < value.Length; i++) { float n = LDFaceValues.Neutral(i); value[i] = LDFaceValues.Clean(i, n + (value[i] - n) * k); }
            if (word.Shows(time)) TakeFace(); else LetFace();
            if (word.hops > 0 && !hopped && time >= word.hopAt) { hopped = true; if (lively == null) lively = Find<LDLively>(); if (lively != null && lively.use && lively.hop) lively.Hop(word.hops, word.hopHeight * k); }
            if (react == null) react = Find<LDReact>(); if (react != null) { if (!byIdle) react.Wake(); react.moreBlush = word.blush * w; react.calm = true; react.idling = byIdle; }   // 動いている間は、眠くならない
            float yaw = value[LDFaceValues.AngleX] * w; if (body != null && dt > 0f) body.driveTurnSpeed = (yaw - turned) / dt * hairDrag; turned = yaw; time += dt * wordSpeed * motionSpeed; return w;
        }
        /// <summary>姿勢・ダンスだけをやめる。</summary>
        public void StopPose() { if (rig != null && rig.Running && rig.poses != null) rig.poses.Release(); Version++; }
        /// <summary>録画した演技だけをやめる。</summary>
        public void StopRecorded() { StopMotion(); if (playing == null) return; Hand(); playing = null; Version++; }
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
                LDFace.Expression pick = LDFace.Expression.Normal; if (name != "" && !Expression(name, out pick)) return Tell("「" + name + "」という表情はありません。");
                LetFace(); noFace = true; face.expression = pick; face.expressionStrength = name == "" ? 1f : power; if (rig != null) rig.keepExpression = name != ""; name = name == "" ? "" : Label(pick);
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
        /// <summary>切り取る範囲(秒)・速さ・くり返し・なめらかさ(0〜1)を変えて残す。録った動きそのものは変えない。</summary>
        public bool Edit(string name, float from, float to, float speed, bool loop, float smooth = 0f)
        {
            var p = Find(name); if (!Right(p, name, from, to, speed, smooth)) return false;
            p.trimStart = from; p.trimEnd = Mathf.Min(to, p.duration); p.speed = speed; p.loop = loop; p.smooth = smooth; if (!Save(p)) return false; return Tell("「" + p.name + "」を直しました(" + p.Length.ToString("F1") + "秒)。", true);
        }
        bool Right(LDPerformance p, string name, float from, float to, float speed, float smooth)
        {
            if (p == null) return Tell("「" + name + "」という録画はありません。");
            if (!(from >= 0f) || !(to <= p.duration + .01f) || !(to - from >= .3f) || !(speed >= .25f && speed <= 4f) || !(smooth >= 0f && smooth <= 1f)) return Tell("始めと終わりは録画の中で0.3秒以上あけて、速さは0.25〜4、なめらかさは0〜1で入れてください。"); return true;
        }
        /// <summary>直した形を、残さずに再生してみる。ファイルも一覧の録画も変えない。</summary>
        public bool Preview(string name, float from, float to, float speed, bool loop, float smooth)
        {
            var p = Find(name); if (!Right(p, name, from, to, speed, smooth)) return false;
            var q = new LDPerformance { name = p.name, recordedAt = p.recordedAt, duration = p.duration, lines = p.lines, trimStart = from, trimEnd = Mathf.Min(to, p.duration), speed = speed, loop = loop, smooth = smooth }; if (q.Check() != null) return false;
            Hand(); EndWord(); playing = q; time = 0f; return Tell("「" + p.name + "」の直した形を試しています(まだ残していません)。", true);
        }
        /// <summary>一覧から外す。ファイルは消さず、「外した録画」フォルダへ移す。</summary>
        public bool Remove(string name)
        {
            var p = Find(name); if (p == null) return Tell("「" + name + "」という録画はありません。"); if (playing != null && playing.name == p.name) StopRecorded();
            try { string d = Path.Combine(Folder, "外した録画"); Directory.CreateDirectory(d); string f = PathOf(p.name), to = Path.Combine(d, p.name + ".json"); for (int i = 2; File.Exists(to); i++) to = Path.Combine(d, p.name + " " + i + ".json"); if (File.Exists(f)) File.Move(f, to); }
            catch (Exception e) { return Tell("ファイルを移せませんでした: " + e.Message); }
            list.Remove(p); return Tell("「" + p.name + "」を外しました。", true);
        }

        // ---------------------------------------------------------------- 毎コマ
        void Update()
        {
            if (!ready && (rig == null || rig.Running || !rig.useRig || rig.Status != "" || waited++ > 5))
            {
                ready = true; Look(); Version++; if (startExpression != "") SetExpression(startExpression); if (startMotion != "") Play(startMotion);
            }
            if (rig != null && (rig.Running ? PlayingPose : "") != shownPose) { shownPose = PlayingPose; Version++; }   // 姿勢が自分で終わった時も、画面へ知らせる
            float dt = Time.deltaTime, w = 0f; int uses = word != null ? word.Uses : playing != null ? LDWordMotion.All : usesWas; Keys();
            if (word != null) w = Word(dt);
            else if (playing != null) { bool done; w = playing.Sample(time, value, out done); time += dt; if (done) { playing = null; Version++; } }
            else LDFaceValues.Reset(value);
            if (fade > 0f)
            {
                fade = Mathf.Max(0f, fade - dt / .3f); float q = fade * fade * (3f - 2f * fade), a = oldW * q, b = w * (1f - q), all = a + b;
                if (all > 0f) for (int i = 0; i < value.Length; i++) value[i] = (old[i] * a + value[i] * b) / all; w = all;
            }
            if (word == null && react != null) { if (fade <= 0f) idleTail = false; react.idling = idleTail; }      // しぐさをやめて、ふだんへ戻る間も、しぐさのうち
            if (fade > 0f) uses |= usesWas; else usesWas = uses;
            lastW = w; if (drive != null) { Array.Copy(value, drive.Acting, value.Length); drive.actingWeight = w * (word != null ? 1f : strength); drive.actingUses = uses; }
            if (recorder.Recording) Capture(dt);
        }
        string shownPose = ""; int usesWas = LDWordMotion.All;

        // ---------------------------------------------------------------- 足した動きのボタン
        /// <summary>フォルダを見張って、ファイルが変わったら読み直す(カメラの画面が開いている間。ボタンを出している間は、いつも)。</summary>
        [NonSerialized] public bool watch;
        float lookAt; Vector2 scroll; GUIStyle small;
        void Keys() { if (useMotions && Input.GetKeyDown(listKey)) { showList = !showList; lookAt = 0f; } if ((showList || watch) && useMotions && Time.realtimeSinceStartup >= lookAt) { lookAt = Time.realtimeSinceStartup + .7f; Look(); } }
        void OnGUI()
        {
            if (!showList || !useMotions) return; float x = Screen.width - 230f, y = 10f, h = Screen.height - 20f; GUI.Box(new Rect(x - 8f, y - 4f, 228f, h), ""); if (small == null) small = new GUIStyle(GUI.skin.label) { fontSize = 11, wordWrap = true };
            GUI.Label(new Rect(x, y, 212f, 22f), "言葉で足した動き(" + listKey + " で閉じる)"); y += 24f; if (GUI.Button(new Rect(x, y, 212f, 26f), word != null ? "止める" : "(押すと動きます)")) StopMotion(); y += 32f;
            float all = words.Items.Count * 30f + words.Bad.Count * 64f; scroll = GUI.BeginScrollView(new Rect(x, y, 216f, h - y), scroll, new Rect(0f, 0f, 198f, all)); float at = 0f;
            foreach (var m in words.Items) { if (GUI.Button(new Rect(0f, at, 198f, 26f), (word == m ? "▶ " : "") + m.name + (m.loop ? "(くり返す)" : ""))) { Play(m.name); break; } at += 30f; }
            foreach (var b in words.Bad) { GUI.Label(new Rect(0f, at, 198f, 62f), "使えません: " + b, small); at += 64f; }
            GUI.EndScrollView();
        }

        readonly float[] shot = LDFaceValues.New();
        void Capture(float dt)
        {
            if (drive == null) return; LDFaceValues.Reset(shot); LDFaceValues.Layer(shot, drive.CameraNow, drive.CameraWeight);
            if (!recorder.Add(dt, shot)) { var p = StopRecording("", false); if (p != null) Tell("60秒になったので止めて、「" + p.name + "」として残しました。", true); }
        }
    }
}
