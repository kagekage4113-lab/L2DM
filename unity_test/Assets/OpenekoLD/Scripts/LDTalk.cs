// 会話の入口: 外の会話プログラム(自作の Python、AITuber OnAir など)から、声・感情・字幕・「考え中」を受け取って、キャラを動かす。
//   使い方: LDCameraLink のある場面(scene_camera)では、再生すると自動で付く。ほかの場面では、メニュー LD > 23 で付ける。「使う」を切ると、受け口も開かず、前と同じ。
//   受け口は2つ。どちらも、このパソコンの中からだけ:
//     http://127.0.0.1:50120/talk … JSON を POST する(中身は docs/使い方/10_会話とつなぐ.md。Python の見本は ld/tools/talk/ld_talk.py)
//     50007 番                     … 前からの VoiceReceiver と同じ形(LDTalkWire)。今までの Python は、そのままつながる
//   声の鳴らし方も2つ:
//     LD が鳴らす  … WAV を送る。順番に鳴らし、母音は今までどおり uLipSync が聞き分ける。口の開きは、1音ごとに開いて閉じる形にする(LDTalkVoice)
//     相手が鳴らす … 声はブラウザなどで鳴らし、口の開きだけを送る(まとめて、または1コマずつ)
//   動きは、今ある部品へ渡すだけ: 表情 = LDActor・LDFace、姿勢 = LDRigPlayer、考える目 = LDEyes、うとうとから起こす = LDReact、息と揺れ = LDLively、口 = OpenekoLipSync・LDMouth、字幕 = OpenekoSubtitle。
//   どのキャラも同じ決まり。全身リグの無いキャラは、表情・目・揺れだけが変わる。
//   感情ごとの揺れの大きさと速さ・震え、話している間は感情を保つ決まり、言葉から笑い・涙を選ぶ決まりは AITuber OnAir(MIT、(c) 2025 Yuki Shindo)の purupuruReactions.ts・purupuruRenderer.ts・vrmReactions.ts から。
//   同じ身ぶりを続けない決まりは、同じ作品の manneri(話のくり返しを見つける部品)の考え方を、身ぶりに当てた物。条文は LD_claude/Rig/talk/LICENSES.txt。
// 実行順 -65: LDCameraLink(-70)の後、LDActor(-60)・LDLively(-55)・LDEyes(-45)・OpenekoLipSync(0)より先に、今コマの値を渡す。
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-65)]
    [DisallowMultipleComponent]
    public sealed class LDTalk : MonoBehaviour
    {
        [Serializable]
        public class Feeling
        {
            [Tooltip("会話のプログラムが送ってくる感情の名前。文の頭の [happy] のような印も、ここで探します。「、」で区切って、いくつでも。")]
            [LDLabel("感情の名前")] public string names = "";
            [Tooltip("空でなければ、文にこの言葉のどれかが入っている時だけ、この行を使います。「、」で区切ります。同じ感情の、言葉が空の行より先に選ばれます。")]
            [LDLabel("文の中の言葉(空ならいつも)")] public string words = "";
            [LDLabel("表情")] public LDFace.Expression face = LDFace.Expression.Normal;
            [LDLabel("表情の強さ", 0f, 1f)] public float power = 1f;
            [Tooltip("姿勢・ダンス(全身リグのあるキャラだけ)、録画した演技、言葉で足した動きの名前。空なら、変えません。")]
            [LDLabel("姿勢の名前(空なら変えない)")] public string pose = "";
            [LDLabel("息と揺れの大きさ(1 でふだん)", 0f, 2f)] public float size = 1f;
            [LDLabel("息と揺れの速さ(1 でふだん)", .3f, 2f)] public float speed = 1f;
            [LDLabel("始まりに跳ねる高さ(0 で跳ねない)", 0f, 1f)] public float hop;
            [LDLabel("始まりに震える強さ", 0f, 1f)] public float shake;
            [LDLabel("気分が変わるのにかける時間(秒)", .1f, 2f)] public float fade = .36f;
            public Feeling() { }
            public Feeling(string names, string words, LDFace.Expression face, float power, string pose, float size, float speed, float hop, float shake, float fade) { this.names = names; this.words = words; this.face = face; this.power = power; this.pose = pose; this.size = size; this.speed = speed; this.hop = hop; this.shake = shake; this.fade = fade; }
        }

        [LDLabel("使う(切ると、受け口も開かない)")] public bool use = true;

        [Header("受け口(このパソコンの中だけ)")]
        [Tooltip("ほかのプログラムが使っている時は、次の番号を順に試します。使っている番号は Console に出ます。")]
        [LDLabel("受け口の番号(ポート)")] public int port = 50120;
        [LDLabel("前の VoiceReceiver と同じ形でも受ける")] public bool oldWire = true;
        [LDLabel("前の形の番号(ポート)")] public int oldPort = 50007;
        [Tooltip("会話を別のパソコンで動かす時だけ入れます。同じ家のネットワークのどの機械からもつながるようになります。効くのは、前の形の受け口だけです。")]
        [LDLabel("前の形は、ほかのパソコンからも受ける")] public bool otherPc = false;

        [Header("口")]
        [Tooltip("口は少し遅れて動くので、その分だけ声より先を見ます。LD が声を鳴らす時だけ効きます。")]
        [LDLabel("声より先に口を動かす時間(秒)", 0f, .2f)] public float mouthLead = .06f;
        [Tooltip("0 にすると、音の大きさだけで開く今までの口になります(文の間、開いたままになりやすい)。")]
        [LDLabel("1音ごとに閉じる強さ", 0f, 1f)] public float mouthShape = 1f;
        [LDLabel("口の大きさが届かなくなった時、話し終わったと見なす時間(秒)", .5f, 10f)] public float liveTimeout = 3f;

        [Header("感情")]
        [LDLabel("感情ごとの動き")] public Feeling[] feelings = Defaults();
        [LDLabel("話し終わってから、ふだんへ戻るまで(秒)", 0f, 10f)] public float hold = 1.5f;
        [Tooltip("同じ姿勢・跳ねる動きを、次の何回の返事の間は使わないか。その間は、表情と揺れだけで見せます。0 で、毎回します。")]
        [LDLabel("同じ身ぶりを休む回数", 0, 10)] public int rest = 2;
        [LDLabel("息と揺れを、感情で変える強さ", 0f, 2f)] public float mood = 1f;
        [Tooltip("話している間と考えている間だけ、マウスを目で追うのをやめて、正面の相手を見ます。")]
        [LDLabel("会話の間は、相手を見る")] public bool lookAtYou = true;

        [Header("考え中")]
        [LDLabel("考えている目にする")] public bool thinkEyes = true;
        [Tooltip("返事に時間がかかった時だけ、姿勢「悩む」になります。0 で、しません。")]
        [LDLabel("「悩む」姿勢になるまで(秒)", 0f, 30f)] public float thinkPose = 4f;
        [Tooltip("会話のプログラムが止まってしまった時に、考え続けないための物です。")]
        [LDLabel("返事が来ない時に、やめるまで(秒)", 5f, 600f)] public float thinkLimit = 120f;

        [Header("字幕")]
        [LDLabel("字幕を出す")] public bool subtitle = true;
        [LDLabel("「名前:」で始まる時は、名前を消す")] public bool cutName = true;
        [LDLabel("話し終わってから、字幕を残す時間(秒)", 0f, 10f)] public float subtitleHold = .8f;

        [Header("視線")]
        [Tooltip("gaze に comment と送ると、ここを見ます。コメント欄を置いた方向にします。右と上がプラス、1 で視線の端まで。")]
        [LDLabel("コメント欄の方向(右・上)")] public Vector2 commentAt = new Vector2(.9f, .15f);

        /// <summary>はじめの割り当て。上の行ほど先に選ばれる(言葉が合った行は、言葉が空の行より先)。</summary>
        public static Feeling[] Defaults()
        {
            return new[]
            {
                //           名前                                   文の中の言葉                                表情                            強さ   姿勢         大きさ 速さ  跳ねる 震え 時間
                new Feeling("happy、smile、fun、嬉しい、楽しい", "笑、ｗ、ww、あは、えへ、ふふ、lol、やった", LDFace.Expression.Joy, 1f, "喜ぶ", 1.08f, 1.08f, 0f, 0f, .34f),
                new Feeling("happy、smile、fun、嬉しい、楽しい", "", LDFace.Expression.Smile, 1f, "", 1.08f, 1.08f, .35f, 0f, .34f),
                new Feeling("joy、cheer、laugh、喜び、喜ぶ、笑い", "", LDFace.Expression.Joy, 1f, "喜ぶ", 1.08f, 1.08f, 0f, 0f, .34f),
                new Feeling("surprised、surprise、驚き、驚く", "", LDFace.Expression.Surprise, .8f, "", 1.08f, 1f, .5f, 0f, .32f),
                new Feeling("sad、sorrow、悲しい、悲しみ", "泣、涙、うるうる、悲し、寂し、さみし、つらい、ごめん", LDFace.Expression.Sad, 1f, "しょんぼり", .5f, .72f, 0f, 0f, .42f),
                new Feeling("sad、sorrow、悲しい、悲しみ", "", LDFace.Expression.Sad, .8f, "", .5f, .72f, 0f, 0f, .42f),
                new Feeling("angry、anger、怒り、怒る", "ぷん、むっ、怒、腹立、ひどい、もうっ", LDFace.Expression.Angry, 1f, "腕組み", .9f, 1.28f, 0f, .45f, .28f),
                new Feeling("angry、anger、怒り、怒る", "", LDFace.Expression.Angry, .75f, "", .9f, 1.28f, 0f, .45f, .28f),
                new Feeling("relaxed、calm、安心、落ち着き", "", LDFace.Expression.Smile, .6f, "", .62f, .68f, 0f, 0f, .46f),
                new Feeling("thinking、think、worry、考える、悩む", "", LDFace.Expression.Sad, .5f, "悩む", .55f, .75f, 0f, 0f, .42f),
                new Feeling("shame、shy、照れ、照れる", "", LDFace.Expression.Smile, .8f, "照れる", .8f, 1f, 0f, 0f, .4f),
                new Feeling("proud、dya、得意", "", LDFace.Expression.Smile, 1f, "腰に手", 1f, 1f, 0f, 0f, .36f),
                new Feeling("cold、jito、disgusted、呆れ、ジト目", "", LDFace.Expression.Jito, 1f, "", .7f, .9f, 0f, 0f, .36f),
                new Feeling("serious、真面目", "", LDFace.Expression.Serious, 1f, "", .8f, 1f, 0f, 0f, .36f),
                new Feeling("sleepy、眠い", "", LDFace.Expression.Sleepy, 1f, "", .55f, .6f, 0f, 0f, .8f),
                new Feeling("wave、hello、bye、手を振る", "", LDFace.Expression.Smile, 1f, "手を振る", 1f, 1f, 0f, 0f, .36f),
                new Feeling("mutter、つぶやき", "", LDFace.Expression.Normal, 1f, "", .62f, .8f, 0f, 0f, .4f),
                new Feeling("neutral、natural、normal、ふつう、ふだん", "", LDFace.Expression.Normal, 1f, "", 1f, 1f, 0f, 0f, .36f),
            };
        }

        // ---------------------------------------------------------------- 様子
        /// <summary>話しているか(声・口の値・字幕だけの文のどれか)。</summary>
        public bool Speaking { get { return now != null; } }
        /// <summary>考え中か。</summary>
        public bool Thinking { get { return thinking; } }
        /// <summary>まだ話していない文の数。</summary>
        public int Waiting { get { return queue.Count + old.Count; } }
        /// <summary>いまの感情(無ければ "")と、今回の口の開き(検査用)。</summary>
        public string Mood { get { return felt ? moodName : ""; } }
        public float MouthOpen { get; private set; }
        /// <summary>今回の返事で、身ぶりを休んだか(検査用)。</summary>
        public bool Rested { get; private set; }
        /// <summary>受け口の場所。開いていなければ ""。</summary>
        public string Address { get { return server != null ? "http://127.0.0.1:" + server.Port + "/talk" : ""; } }
        /// <summary>最後の知らせ(日本語)。</summary>
        public string Message { get; private set; } = "";

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LDCameraLink のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var l in FindObjectsOfType<LDCameraLink>()) if (l.GetComponentInParent<LDTalk>() == null && l.GetComponentInChildren<LDTalk>(true) == null) l.gameObject.AddComponent<LDTalk>();
        }

        // ---------------------------------------------------------------- 届く物
        [Serializable] class Note { public string cmd = "", text = "", emotion = "", voice = "", vowels = "", vowel = "", gaze = "", gesture = "", state = ""; public float[] mouth = null; public float fps = 30f, open = 0f, seconds = 0f; public bool now = false; }
        [Serializable] class OldNote { public int index = 0; public string emoTag = "", gaze_target = "", text = "", gesture = ""; }
        sealed class Line { public string cmd = "say", text = "", emotion = "", gaze = "", gesture = "", vowels = "", vowel = "", state = ""; public LDTalkVoice voice; public float[] mouth; public float fps = 30f, open, seconds; public bool now, isOld; public int index; }

        LDLocalServer server; LDTalkWire wire; readonly ConcurrentQueue<Line> inbox = new ConcurrentQueue<Line>(); volatile string shown = "{}"; bool opened;
        readonly Queue<Line> queue = new Queue<Line>(); readonly SortedList<int, Line> old = new SortedList<int, Line>(); int nextOld; float oldWait;

        void Open()
        {
            opened = true; Application.runInBackground = true;      // ほかの窓を触っている間も動き続ける
            server = new LDLocalServer(null) { Answer = Answer, LocalPages = true, MaxBody = 64 << 20 }; if (!server.Start(port)) { Tell("受け口の番号 " + port + " からの10個が、どれも使えません。" + server.Error, true); server = null; }
            string more = ""; bool taken = false; foreach (var r in FindObjectsOfType<OpenekoVoiceReceiver>()) if (r.isActiveAndEnabled) taken = true;
            if (oldWire && !taken)
            {
                wire = new LDTalkWire { Got = GotOld }; if (wire.Start(oldPort, otherPc)) more = "、前の形は " + oldPort + " 番" + (otherPc ? "(ほかのパソコンからも)" : "");
                else { wire = null; Tell("前の形の番号 " + oldPort + " は、ほかのプログラム(3D版など)が使っています。その形で受けたい時は、どちらかを止めるか番号を変えてください。", true); }
            }
            if (server != null) Debug.Log("LD 会話: " + Address + " で待っています" + more + "。", this);
        }
        void Close() { opened = false; if (server != null) server.Dispose(); if (wire != null) wire.Dispose(); server = null; wire = null; Line l; while (inbox.TryDequeue(out l)) { } }
        void OnDisable() { Close(); Off(); }
        // 前と同じ状態へ、全部戻す
        void Off()
        {
            Cut(); SetThinking(false); Calm(); gazeOn = false; if (mouseOff && face != null) { mouseOff = false; face.followMouse = mouseWas; } if (eyes != null && spot != null && eyes.target == spot) eyes.target = null; if (react != null) react.led = false;
            size = speed = 1f; shake = 0f; if (lively != null) { lively.moodSize = lively.moodSpeed = 1f; lively.moodShake = 0f; } if (sub != null) Subtitle(""); subtitleOff = -1f; off = true;
        }
        bool off;
        void Tell(string s, bool warn = false) { Message = s; if (warn) Debug.LogWarning("LD 会話: " + s, this); }

        // 別のスレッド。重い仕事(WAV を読む・口の形を作る)は、ここで済ませる
        string Answer(bool post, string path, string body)
        {
            if (path == "/state" && !post) return shown; if (path != "/talk" || !post) return null;
            Note n = null; try { lock (reading) n = JsonUtility.FromJson<Note>(body); } catch (ArgumentException) { } if (n == null || string.IsNullOrEmpty(n.cmd)) return "{\"ok\":false,\"error\":\"JSON の形が違います。cmd が要ります。\"}";
            if (Array.IndexOf(Commands, n.cmd) < 0) return "{\"ok\":false,\"error\":\"知らない cmd です: " + Safe(n.cmd) + "\"}";
            var l = new Line { cmd = n.cmd, text = Cap(n.text), emotion = Cap(n.emotion), gaze = n.gaze ?? "", gesture = Cap(n.gesture), vowels = n.vowels ?? "", vowel = n.vowel ?? "", state = n.state ?? "", fps = n.fps > 0f && n.fps <= 1000f ? n.fps : 30f, open = n.open, seconds = n.seconds, now = n.now, mouth = n.mouth != null && n.mouth.Length > 0 ? n.mouth : null };
            if (!string.IsNullOrEmpty(n.voice)) { string why = ""; try { int c = n.voice.StartsWith("data:", StringComparison.Ordinal) ? n.voice.IndexOf(',') + 1 : 0; l.voice = LDTalkVoice.FromWav(Convert.FromBase64String(c > 0 ? n.voice.Substring(c) : n.voice), out why); } catch (FormatException) { why = "voice は、WAV を base64 にした文字にしてください。"; } if (l.voice == null) return "{\"ok\":false,\"error\":\"" + Safe(why) + "\"}"; }
            if (inbox.Count > 512) return "{\"ok\":false,\"error\":\"たまりすぎています。\"}"; inbox.Enqueue(l); return "{\"ok\":true,\"seconds\":" + N(l.voice != null ? l.voice.Seconds : l.mouth != null ? l.mouth.Length / l.fps : 0f) + "}";
        }
        static readonly object reading = new object();
        static readonly string[] Commands = { "say", "start", "mouth", "end", "state", "emotion", "subtitle", "gaze", "gesture", "stop" };
        static string Cap(string s) { return s == null ? "" : s.Length > 4000 ? s.Substring(0, 4000) : s; }

        void GotOld(string text, byte[] voice)
        {
            OldNote h = null; try { lock (reading) h = JsonUtility.FromJson<OldNote>(text); } catch (ArgumentException) { } if (h == null || inbox.Count > 512) return;
            var l = new Line { isOld = true, index = h.index, text = Cap(h.text), emotion = Cap(h.emoTag), gaze = h.gaze_target ?? "", gesture = Cap(h.gesture) };
            if (voice != null && voice.Length >= 44) { string why; l.voice = LDTalkVoice.FromWav(voice, out why); if (l.voice == null) Message = why; } inbox.Enqueue(l);
        }

        // ---------------------------------------------------------------- C# から使う
        /// <summary>文を1つ話す(前の文が終わってから)。voice: WAV の中身。無ければ、字幕と感情だけ。</summary>
        public bool Say(string text, string emotion = "", byte[] voice = null) { string why = ""; var v = voice != null ? LDTalkVoice.FromWav(voice, out why) : null; if (voice != null && v == null) { Tell(why, true); return false; } Take(new Line { text = text ?? "", emotion = emotion ?? "", voice = v }); return true; }
        /// <summary>考え中にする・やめる。</summary>
        public void Think(bool on) { Take(new Line { cmd = "state", state = on ? "thinking" : "idle" }); }
        /// <summary>話すのをやめて、待っている文も消す。</summary>
        public void Stop() { Take(new Line { cmd = "stop" }); }

        // ---------------------------------------------------------------- 使う部品
        LDActor actor; LDRigPlayer rig; LDFace face; LDFaceDrive drive; LDEyes eyes; LDReact react; LDLively lively; OpenekoLipSync lip; OpenekoMotion motion; OpenekoSubtitle sub; OpenekoEmotion oldEmotion; AudioSource source; AudioClip clip; Transform spot; bool found;
        T Find<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Parts()
        {
            found = true; actor = Find<LDActor>(); rig = Find<LDRigPlayer>(); face = Find<LDFace>(); drive = Find<LDFaceDrive>(); eyes = Find<LDEyes>(); lively = Find<LDLively>(); lip = Find<OpenekoLipSync>(); motion = Find<OpenekoMotion>(); oldEmotion = Find<OpenekoEmotion>();
            source = lip == null ? null : lip.lipSync != null ? lip.lipSync.GetComponent<AudioSource>() : lip.GetComponent<AudioSource>(); if (source == null) source = Find<AudioSource>(); if (source == null) { source = gameObject.AddComponent<AudioSource>(); source.playOnAwake = false; }
            if (lip == null) Tell("口の部品(OpenekoLipSync)が無いので、口は動きません。", true);
        }

        // ---------------------------------------------------------------- 毎コマ
        Line now; float at, quiet, liveAt, subtitleOff = -1f; bool started; readonly LDTalkVoice.Steps steps = new LDTalkVoice.Steps(); int turn;
        bool felt, thinking; string moodName = ""; Feeling row; float thinkFor;
        void Update()
        {
            if (!use) { if (opened) Close(); if (found && !off) Off(); return; }
            off = false; if (!found) Parts(); if (!opened) Open(); float dt = Time.deltaTime;
            Line l; bool came = false; for (int i = 0; i < 64 && inbox.TryDequeue(out l); i++) { Take(l); came = true; }
            if (react == null && (came || now != null || thinking)) react = Find<LDReact>(); if (react != null && (came || now != null || thinking)) react.Wake();      // 声や「考え中」が来たら、うとうとから起きる(話している間も、考えている間も、眠くならない)
            Next(dt); Speak(dt);
            if (thinking) { thinkFor += dt; if (thinkFor >= thinkLimit) { Tell("返事が来ないので、考えるのをやめました。", true); SetThinking(false); } else if (thinkPose > 0f && thinkFor >= thinkPose && thinkFor - dt < thinkPose) { var f = Pick("thinking", ""); if (f != null && !string.IsNullOrEmpty(f.pose)) Pose(f.pose.Trim(), true); } }
            if (now == null && felt && !thinking) { quiet += dt; if (quiet >= hold && Waiting == 0) Calm(); }
            if (subtitleOff >= 0f && (subtitleOff -= dt) < 0f) Subtitle("");
            Look(dt); Mix(dt); Report();
        }

        void Take(Line l)
        {
            if (!found) Parts();
            if (l.isOld) { TakeOld(l); return; }
            switch (l.cmd)
            {
                case "say": if (l.now || l.voice == null && l.mouth != null) Cut(); queue.Enqueue(l); break;      // 口の形だけが届いた時は、相手がもう鳴らし始めているので、待たせない
                case "start": Cut(); l.cmd = "live"; Begin(l); break;
                case "mouth": if (now == null || now.cmd != "live") Begin(new Line { cmd = "live" }); now.open = l.open; now.vowel = l.vowel; liveAt = at; break;
                case "end": if (now != null && (now.cmd == "live" || now.voice == null)) Done(); break;
                case "state": if (l.state == "thinking") SetThinking(true); else { SetThinking(false); if (l.state == "idle" && now == null && Waiting == 0) Calm(); } break;
                case "emotion": Feel(l.emotion, l.text); quiet = Mathf.Min(0f, hold - Mathf.Max(0f, l.seconds)); break;      // seconds: その感情を続ける時間
                case "subtitle": Subtitle(l.text); subtitleOff = l.text != "" && l.seconds > 0f ? l.seconds : -1f; break;
                case "gaze": Gaze(l.gaze, l.seconds); break;
                case "gesture": Gesture(l.gesture); break;
                case "stop": Cut(); SetThinking(false); Subtitle(""); Calm(); break;
            }
        }
        void TakeOld(Line l)
        {
            if (l.index >= 0) { old[l.index] = l; return; }
            if (l.index == -200) { Gesture(l.emotion); return; }
            if (l.index == -100) { old.Clear(); nextOld = 0; Cut(); Subtitle(""); turn++; } else if (l.index == -50) Subtitle("");
            if (l.gaze != "") Gaze(l.gaze, 0f); if (l.emotion != "") { Feel(l.emotion, ""); quiet = 0f; }
        }

        // 次の文へ
        void Next(float dt)
        {
            if (now != null) return; Line l;
            if (queue.Count > 0) { Begin(queue.Dequeue()); return; }
            if (old.Count == 0) { oldWait = 0f; return; }
            if (!old.TryGetValue(nextOld, out l)) { oldWait += dt; if (oldWait < 5f) return; nextOld = old.Keys[0]; l = old.Values[0]; }      // 番号が抜けた時は、5秒待ってから次へ進む
            oldWait = 0f; old.Remove(nextOld++); Begin(l);
        }

        void Begin(Line l)
        {
            if (!felt || thinking) turn++; SetThinking(false); now = l; at = liveAt = quiet = 0f; started = false; string tag, text = Tag(l.text, out tag); if (l.emotion == "") l.emotion = tag; l.text = text;
            if (l.emotion != "") Feel(l.emotion, text); else if (!felt) { felt = true; moodName = ""; row = null; Rested = false; Keep(); }      // 印の無い文は、同じ返事の続きなら、前の感情のまま
            if (l.gaze != "") Gaze(l.gaze, 0f); if (l.gesture != "") Gesture(l.gesture); if (text != "") { Subtitle(text); subtitleOff = -1f; } steps.Start(text);
            if (l.voice != null)
            {
                source.Stop(); if (clip != null) Destroy(clip); clip = AudioClip.Create("LD 会話", l.voice.samples.Length, 1, l.voice.rate, false); clip.SetData(l.voice.samples, 0); source.clip = clip; source.loop = false; source.Play();
            }
            else if (l.mouth == null && l.cmd != "live" && l.seconds <= 0f && !l.isOld) l.seconds = Mathf.Clamp(.6f + text.Length * .13f, 1f, 20f);      // 声の無い文は、読めるくらいの間だけ出す
        }

        void Speak(float dt)
        {
            if (now == null) return;
            at += dt; float open = 0f; string vowel = ""; bool done;
            if (now.voice != null)
            {
                bool on = source.isPlaying; float t = on ? source.time : at; if (on) started = true; done = started ? !on : at > now.voice.Seconds + 1f;
                float s = LDTalkVoice.At(now.voice.open, LDTalkVoice.Hop, t + mouthLead); if (mouthShape < 1f) s = Mathf.Lerp(Flat(now.voice, t + mouthLead), s, mouthShape); open = on ? s : 0f;
                if (now.vowels.Length > 0) vowel = Vowel(t + mouthLead, ref open);      // 声と一緒に母音の並びが届いた時(音声合成が音の時刻を知っている場合)は、聞き分けより正確なので、そちらを使う
                else if (lip == null || lip.lipSync == null) vowel = steps.Next(open);
            }
            else if (now.mouth != null)
            {
                open = LDTalkVoice.At(now.mouth, 1f / now.fps, at); done = at >= now.mouth.Length / now.fps;
                string a = steps.Next(open); vowel = now.vowels.Length == 0 ? a : Vowel(at, ref open);
            }
            else if (now.cmd == "live") { open = now.open; string a = steps.Next(open); vowel = now.vowel != "" ? now.vowel : a; done = at - liveAt > liveTimeout; if (at - liveAt > .25f) open = 0f; }
            else done = at >= now.seconds;
            MouthOpen = float.IsNaN(open) ? 0f : Mathf.Clamp01(open); if (lip != null) { lip.talkOn = true; lip.talkOpen = MouthOpen; lip.talkVowel = vowel; }
            if (done) Done();
        }
        // 届いた母音の並びの、t 秒の所。母音でない文字の所は、口を閉じる
        string Vowel(float t, ref float open) { string v = now.vowels[Mathf.Clamp((int)(t * now.fps), 0, now.vowels.Length - 1)].ToString(); if ("AIUEOaiueo".IndexOf(v, StringComparison.Ordinal) >= 0) return v; open = Mathf.Min(open, .02f); return ""; }
        // 音の大きさだけの開き(1音ごとに閉じない)
        static float Flat(LDTalkVoice v, float t) { int i = (int)(t / LDTalkVoice.Hop); float m = 0f; for (int k = Mathf.Max(0, i - 6); k <= Mathf.Min(v.open.Length - 1, i + 6); k++) m = Mathf.Max(m, v.open[k]); return m; }

        void Done() { bool isOld = now != null && now.isOld; now = null; quiet = 0f; Shut(); if (thinkNext && Waiting == 0) { SetThinking(true); return; } if (!isOld) subtitleOff = Mathf.Max(0f, subtitleHold); }
        void Shut() { MouthOpen = 0f; if (lip != null && lip.talkOn) { lip.talkOn = false; lip.talkOpen = 0f; lip.talkVowel = ""; lip.talkQuiet = true; lip.talkSource = source; } }
        void Cut() { queue.Clear(); old.Clear(); if (now != null && now.voice != null && source != null) source.Stop(); now = null; Shut(); }

        // ---------------------------------------------------------------- 感情
        static readonly Regex Mark = new Regex(@"[\[［]\s*([^\[\]［］]{1,24}?)\s*[\]］]\s*");
        /// <summary>文の中の [happy] のような印を取って、最初の1つの名前を返す。知っている名前と、英字だけの印が対象(「[注]」などは残す)。</summary>
        string Tag(string text, out string tag)
        {
            string first = ""; if (string.IsNullOrEmpty(text)) { tag = ""; return ""; }
            string s = Mark.Replace(text, m => { string k = m.Groups[1].Value; if (!Regex.IsMatch(k, "^[A-Za-z_]+$") && !Known(k)) return m.Value; if (first == "") first = k; return ""; });
            tag = first; return s.Trim();
        }
        bool Known(string name) { foreach (var f in feelings) if (f != null && Has(f.names, name)) return true; return PoseNamed(name); }
        bool PoseNamed(string name) { return HasPose(name) || Word(name) != null; }
        bool HasPose(string name) { return rig != null && rig.poses != null && rig.poses.Find(name) != null || actor != null && actor.Find(name) != null; }
        // 言葉で足した動き(LDMotions のファイル)。同じ名前の姿勢があれば、姿勢が先
        LDWordMotion Word(string name) { if (actor == null || !actor.useMotions || HasPose(name)) return null; foreach (var m in actor.Motions) if (m.Matches(name)) return m; return null; }
        string loopWord = "";      // くり返す動きは、ふだんへ戻る時に止める。1回だけの動きは、終わりまでさせる
        void PlayWord(LDWordMotion m) { actor.Play(m.name); loopWord = m.loop ? m.name : ""; }
        static readonly char[] Cuts = { '、', ',', '，' };
        static bool Has(string list, string name) { foreach (var s in (list ?? "").Split(Cuts)) if (string.Equals(s.Trim(), name.Trim(), StringComparison.OrdinalIgnoreCase)) return true; return false; }
        static bool Says(string list, string text) { foreach (var s in list.Split(Cuts)) { var w = s.Trim(); if (w != "" && text.IndexOf(w, StringComparison.OrdinalIgnoreCase) >= 0) return true; } return false; }
        /// <summary>感情の名前と文から、行を選ぶ。無ければ null。</summary>
        public Feeling Pick(string name, string text)
        {
            Feeling plain = null; if (feelings == null) return null;
            foreach (var f in feelings) { if (f == null || !Has(f.names, name ?? "")) continue; if (string.IsNullOrEmpty((f.words ?? "").Trim())) { if (plain == null) plain = f; } else if (!string.IsNullOrEmpty(text) && Says(f.words, text)) return f; }
            return plain;
        }

        // 身ぶりを使った返事の番号。同じ物を続けて使わないため
        readonly Dictionary<string, int> used = new Dictionary<string, int>();
        bool Free(string key) { int t; return rest <= 0 || !used.TryGetValue(key, out t) || t == turn || turn - t > rest; }

        void Feel(string name, string text)
        {
            var f = Pick(name, text); if (f == null) { if (PoseNamed(name)) { Keep(); felt = true; moodName = name; Pose(name, true); return; } Tell("「" + name + "」という感情は、一覧にありません。ふつうの顔にします。"); f = Pick("neutral", "") ?? new Feeling(); }
            if (felt && row == f) return; bool first = row != f; Keep(); felt = true; row = f; moodName = name; Rested = false;      // 同じ感情が続く間は、姿勢をやり直さない
            Face(f.face, f.power); string pose = (f.pose ?? "").Trim(); if (pose != "") Pose(pose, false); else Release();
            if (first && f.hop > 0f && lively != null && lively.isActiveAndEnabled) { if (Free("跳ねる")) { used["跳ねる"] = turn; lively.Hop(1, f.hop); } else Rested = true; }
            shake = Mathf.Max(shake, f.shake);
        }

        // 前の様子を覚える。会話が終わったら、ここへ戻す
        bool kept, before; LDFace.Expression faceWas; float powerWas; string pickedWas = "", pose = "";
        void Keep()
        {
            if (kept) return; kept = true; if (actor != null) actor.ReturnFace(); if (face != null) { faceWas = face.expression; powerWas = face.expressionStrength; } pickedWas = actor != null ? actor.ExpressionName : ""; before = rig != null && rig.keepExpression;
        }
        void Face(LDFace.Expression e, float power)
        {
            if (face != null) { if (actor != null) actor.SetExpression(e.ToString(), power); else { face.expression = e; face.expressionStrength = power; if (rig != null) rig.keepExpression = true; } }
            else if (oldEmotion != null) oldEmotion.SetEmotion(moodName);
        }
        // 姿勢: 人が自分で選んだ姿勢・ダンスをしている間は、触らない
        string Playing { get { return rig != null && rig.Running && rig.poses != null && rig.poses.Current != null ? rig.poses.Current.name : ""; } }
        void Pose(string name, bool always)
        {
            var word = Word(name); if (word != null) { if (!always && !Free(name)) { Rested = true; Release(); return; } Release(); used[name] = turn; PlayWord(word); return; }
            if (rig == null || !rig.Running || rig.poses == null) { if (actor != null && actor.Find(name) != null) actor.Play(name); return; }
            string on = Playing; if (on != "" && on != pose) return; if (!always && !Free(name)) { Rested = true; Release(); return; }
            used[name] = turn; bool keep = rig.keepExpression; if (always && row == null) rig.keepExpression = false; rig.SetEmotion(name); rig.keepExpression = keep; pose = Playing;
        }
        void Release() { if (loopWord != "") { if (actor != null && actor.PlayingMotion == loopWord) actor.StopMotion(); loopWord = ""; } if (pose == "") return; if (Playing == pose) { bool keep = rig.keepExpression; rig.keepExpression = true; rig.SetEmotion(""); rig.keepExpression = keep; } pose = ""; }

        // ふだんへ戻す
        void Calm()
        {
            Release(); felt = false; row = null; moodName = ""; if (gazeFor < 0f) gazeOn = false; if (!kept) return; kept = false;
            if (actor != null && face != null) { actor.SetExpression(pickedWas, pickedWas != "" ? powerWas : 1f); if (pickedWas == "") { face.expression = faceWas; face.expressionStrength = powerWas; } }
            else if (face != null) { face.expression = faceWas; face.expressionStrength = powerWas; if (rig != null) rig.keepExpression = before; } else if (oldEmotion != null) oldEmotion.SetEmotion("natural");
        }

        // ---------------------------------------------------------------- 考え中
        bool thinkNext;      // 話している間に「考え中」が届いた時は、話し終わってからにする
        void SetThinking(bool on)
        {
            thinkNext = on && now != null; if (on == thinking || thinkNext) return; thinking = on; thinkFor = 0f; if (on) { Calm(); Keep(); felt = true; row = null; moodName = "thinking"; if (eyes != null && thinkEyes) eyes.Thinking = true; Subtitle(""); }
            else { if (eyes != null && thinkEyes) eyes.Thinking = false; Calm(); }
        }

        // ---------------------------------------------------------------- 息と揺れ(気分が変わる時は、なめらかに移る)
        float size = 1f, speed = 1f, shake;
        void Mix(float dt)
        {
            if (lively == null) return; float s = 1f, v = 1f, fade = .36f; var f = thinking ? Pick("thinking", "") : row; if (f != null) { s = f.size; v = f.speed; fade = Mathf.Max(.05f, f.fade); }
            s = Mathf.Max(0f, 1f + (s - 1f) * mood); v = Mathf.Clamp(1f + (v - 1f) * mood, .2f, 3f); float k = 1f - Mathf.Exp(-dt * 5.5f / fade); size += (s - size) * k; speed += (v - speed) * k; if (Mathf.Abs(size - s) < .001f) size = s; if (Mathf.Abs(speed - v) < .001f) speed = v;
            shake = Mathf.Max(0f, shake - dt * 2.8f); lively.moodSize = size; lively.moodSpeed = speed; lively.moodShake = shake > 0f ? Mathf.Sin(Time.time * 56f) * shake * 1.6f * mood : 0f;
        }

        // ---------------------------------------------------------------- 視線
        bool gazeOn, mouseWas, mouseOff; Vector2 gazeTo; float gazeFor;
        /// <summary>見る方向。left・right・up・down(つなげてもよい)・comment(コメント欄の方)・camera(正面)。seconds が 0 なら、話し終わるまで。</summary>
        void Gaze(string name, float seconds)
        {
            name = (name ?? "").Trim().ToLowerInvariant(); Vector2 d = name == "comment" ? commentAt : new Vector2((name.Contains("right") ? 1f : 0f) - (name.Contains("left") ? 1f : 0f), (name.Contains("up") ? 1f : 0f) - (name.Contains("down") ? 1f : 0f)) * .8f;
            gazeOn = d.sqrMagnitude > 0f; gazeTo = Vector2.ClampMagnitude(d, 1f); gazeFor = seconds > 0f ? seconds : -1f; quiet = 0f;
        }
        void Look(float dt)
        {
            if (face == null || eyes == null) return; if (gazeOn && gazeFor > 0f && (gazeFor -= dt) <= 0f) gazeOn = false;
            if (react != null) react.led = gazeOn;      // 見る方向を指された間は、照れて目をそらさない
            bool busy = lookAtYou && (now != null || felt || thinking) || gazeOn;
            if (busy && !mouseOff) { mouseOff = true; mouseWas = face.followMouse; face.followMouse = false; } else if (!busy && mouseOff) { mouseOff = false; face.followMouse = mouseWas; }
            if (!gazeOn) { if (spot != null && eyes.target == spot) eyes.target = null; return; } var cam = Camera.main; if (cam == null || eyes.target != null && eyes.target != spot) return;
            if (spot == null) { spot = new GameObject("LD 会話の見る所") { hideFlags = HideFlags.HideAndDontSave }.transform; }
            float high = cam.orthographic ? cam.orthographicSize * 2f : 1.15f * Mathf.Abs(face.EyeMiddle.z - cam.transform.position.z); spot.position = face.EyeMiddle + new Vector3(gazeTo.x, gazeTo.y, 0f) * (face.mouseRange * high); eyes.target = spot;
        }

        // ---------------------------------------------------------------- 身ぶり・字幕
        void Gesture(string name)
        {
            name = (name ?? "").Trim(); if (name == "") return; string k = name.ToLowerInvariant();
            if (motion != null) { if (k == "nod") { motion.Nod(1f, 1); return; } if (k == "nod2" || k == "nodnod") { motion.Nod(1f, 2); return; } if (k == "tilt" || k == "tilt_l") { motion.Tilt(8f); return; } if (k == "tilt_r") { motion.Tilt(-8f); return; } }
            if (k == "shake") { shake = 1f; return; } if (k == "hop" || k == "cheer" && (rig == null || !rig.Running)) { if (lively != null) lively.Hop(2, 1f); return; }
            var m = Word(name); if (m != null && !m.loop) { PlayWord(m); return; }
            if (PoseNamed(name)) { Keep(); felt = true; quiet = 0f; Pose(name, true); } else Tell("「" + name + "」という身ぶりはありません。");
        }
        void Subtitle(string s)
        {
            if (cutName && !string.IsNullOrEmpty(s)) { int i = s.IndexOfAny(new[] { ':', '：' }); if (i > 0 && i <= 8 && s.IndexOf('。') < 0 | s.IndexOf('。') > i && !char.IsDigit(s[i - 1])) s = s.Substring(i + 1).TrimStart(); }
            if (!subtitle) s = ""; if (sub == null) { if (string.IsNullOrEmpty(s)) return; sub = FindObjectOfType<OpenekoSubtitle>(); if (sub == null) { sub = new GameObject("LD 会話の字幕").AddComponent<OpenekoSubtitle>(); sub.lines = new OpenekoSubtitle.Line[0]; } }
            sub.SetLine(s ?? "");
        }

        // ---------------------------------------------------------------- 様子を返す
        float reportAt, listAt; string motions = "";
        void Report()
        {
            if (server == null || (reportAt -= Time.deltaTime) > 0f) return; reportAt = .05f; var b = new StringBuilder("{\"v\":1,\"state\":\"").Append(now != null ? "speaking" : thinking ? "thinking" : "idle").Append("\",\"waiting\":").Append(Waiting).Append(",\"emotion\":\"").Append(Safe(Mood)).Append("\",\"pose\":\"").Append(Safe(Playing)).Append("\",\"message\":\"").Append(Safe(Message)).Append("\",\"emotions\":[");
            int n = 0; if (feelings != null) foreach (var f in feelings) if (f != null && string.IsNullOrEmpty((f.words ?? "").Trim())) b.Append(n++ > 0 ? "," : "").Append('"').Append(Safe((f.names ?? "").Split(Cuts)[0].Trim())).Append('"');
            b.Append("],\"poses\":["); n = 0; if (rig != null && rig.Running && rig.poses != null && rig.poses.poses != null) foreach (var p in rig.poses.poses) if (p != null) b.Append(n++ > 0 ? "," : "").Append('"').Append(Safe(p.name)).Append('"'); 
            if (Time.time >= listAt) { listAt = Time.time + 5f; var q = new StringBuilder(); if (actor != null && actor.useMotions) foreach (var m in actor.Motions) q.Append(q.Length > 0 ? "," : "").Append('"').Append(Safe(m.name)).Append('"'); motions = q.ToString(); }
            shown = b.Append("],\"motions\":[").Append(motions).Append("]}").ToString();
        }
        static string N(float x) { return x.ToString("0.###", CultureInfo.InvariantCulture); }
        static string Safe(string s) { var b = new StringBuilder(); foreach (char c in s ?? "") if (c == '"' || c == '\\') b.Append('\\').Append(c); else if (c < ' ') b.Append("\\u").Append(((int)c).ToString("x4")); else b.Append(c); return b.ToString(); }
        void OnDestroy() { if (clip != null) Destroy(clip); if (spot != null) Destroy(spot.gameObject); }
    }
}
