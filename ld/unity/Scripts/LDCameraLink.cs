// カメラで動かす: 再生すると、このパソコンの中だけの小さな画面(http://127.0.0.1:50110/)をブラウザで開き、そこで読んだ顔の数値を受け取る。
//   カメラの映像はブラウザの中だけで使い、Unity にも外にも送らない。届くのは、角度や目の開きなど14個の数字だけ。
//   追加のインストールは要らない(顔を読む部品 MediaPipe も StreamingAssets/LDCamera に入っている)。
//   画面からは、録画・動き・表情も選べる(LDActor へ渡す)。
//   付け方: メニュー LD > 18。LDFaceDrive・LDActor と一緒に付く。
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(-70)]   // 演技(-60)・顔(-50)より先
    [DisallowMultipleComponent]
    public sealed class LDCameraLink : MonoBehaviour
    {
        [LDLabel("顔を動かす部品(空なら同じ物から)")] public LDFaceDrive drive;
        [LDLabel("録画・動き・表情(空なら同じ物から)")] public LDActor actor;
        [Tooltip("ほかのプログラムが使っている時は、次の番号を順に試します。")]
        [LDLabel("画面の番号(ポート)")] public int port = 50110;
        [LDLabel("再生したら、カメラの画面をブラウザで開く")] public bool openBrowser = true;
        [LDLabel("つながりの様子を画面に出す")] public bool showStatus = true;
        [LDLabel("カメラの画面を開くキー")] public KeyCode openKey = KeyCode.F10;

        [Serializable] class Pose { public int v = 0; public float[] p = null; public float w = 0; }
        [Serializable] class Command { public string cmd = "", name = ""; public float value = 1f, from = 0f, to = 0f, speed = 1f, smooth = 0f; public bool loop = false; }

        /// <summary>カメラの画面の場所。動いていなければ ""。</summary>
        public string Address { get { return server != null ? "http://127.0.0.1:" + server.Port + "/" : ""; } }
        /// <summary>ブラウザの画面とつながっているか。</summary>
        public bool PageOpen { get { return Time.realtimeSinceStartup - pageAt < 2f; } }

        LDLocalServer server; string poseText; readonly object gate = new object(); readonly ConcurrentQueue<string> commands = new ConcurrentQueue<string>();
        volatile string state = "{}"; volatile int stateId; volatile int touched; int seenTouch; float pageAt = -100f, poseAt = -100f, startedAt; bool toOpen, wasRecording; int seenVersion = -1; string seenStatus = null;
        int session;

        void OnEnable()
        {
            if (drive == null) drive = GetComponentInChildren<LDFaceDrive>(true); if (actor == null) actor = GetComponentInChildren<LDActor>(true);
            if (drive == null) { Debug.LogWarning("LD カメラ: 顔を動かす部品(LDFaceDrive)がありません。メニュー LD > 18 で付けてください。", this); return; }
            string folder = Path.Combine(Application.streamingAssetsPath, "LDCamera"); if (!File.Exists(Path.Combine(folder, "index.html"))) { Debug.LogWarning("LD カメラ: 画面のファイルがありません: " + folder, this); return; }
            Application.runInBackground = true;   // ブラウザを触っている間も動き続ける
            session = Environment.TickCount & 0x7fffffff; server = new LDLocalServer(folder) { Answer = Answer }; if (!server.Start(port)) { Debug.LogWarning("LD カメラ: 画面の番号 " + port + " からの10個が、どれも使えません。" + server.Error, this); server = null; return; }
            startedAt = Time.realtimeSinceStartup; toOpen = openBrowser; seenVersion = -1; Refresh(); Debug.Log("LD カメラ: " + Address + " をブラウザで開いてください。", this);
        }
        void OnDisable() { if (server != null) server.Dispose(); server = null; if (drive != null) drive.cameraOn = false; pageAt = poseAt = -100f; string s; while (commands.TryDequeue(out s)) { } lock (gate) poseText = null; }

        /// <summary>カメラの画面をブラウザで開く。</summary>
        [ContextMenu("カメラの画面を開く")]
        public void Open() { if (server != null) Application.OpenURL(Address); }

        // ブラウザからの呼び出し(別のスレッド)。Unity の物には触らず、文字だけを受け渡す
        string Answer(bool post, string path, string body)
        {
            if (path == "/state" && !post) { touched++; return state; }
            if (path == "/live" && post) { touched++; lock (gate) poseText = body; return "{\"s\":" + stateId + "}"; }
            if (path == "/cmd" && post) { touched++; if (commands.Count < 64) commands.Enqueue(body); return "{\"s\":" + stateId + "}"; }
            return null;
        }

        void Update()
        {
            if (server == null) return; float now = Time.realtimeSinceStartup;
            if (touched != seenTouch) { seenTouch = touched; pageAt = now; }
            if (toOpen && PageOpen) toOpen = false; else if (toOpen && now - startedAt > 2.5f) { toOpen = false; Open(); }   // 前に開いた画面が残っていれば、そのまま使う
            if (Input.GetKeyDown(openKey)) Open();
            string s; lock (gate) { s = poseText; poseText = null; } if (s != null) Read(s, now);
            bool live = now - poseAt < .5f; if (drive.cameraOn && !live) drive.cameraOn = false;
            for (int i = 0; i < 16 && commands.TryDequeue(out s); i++) { Command c = null; try { c = JsonUtility.FromJson<Command>(s); } catch (ArgumentException) { } if (c != null) Do(c); }
            if (actor != null) actor.watch = PageOpen; Refresh();
        }

        void Read(string s, float now)
        {
            Pose p; try { p = JsonUtility.FromJson<Pose>(s); } catch (ArgumentException) { return; } if (p == null || p.v != 1 || p.p == null || p.p.Length != LDFaceValues.Count) return;
            if (!(p.w > .5f)) { drive.cameraOn = false; poseAt = -100f; return; }   // 顔が見えていない
            for (int i = 0; i < LDFaceValues.Count; i++) drive.Camera[i] = LDFaceValues.Clean(i, p.p[i]); drive.cameraOn = true; poseAt = now;
        }

        void Do(Command c)
        {
            if (actor == null) return;
            switch (c.cmd)
            {
                case "play": actor.Play(c.name, c.value, c.speed); break;
                case "stopPose": actor.StopPose(); break;
                case "stopMotion": actor.StopMotion(); break;
                case "stopRecorded": actor.StopRecorded(); break;
                case "expression": actor.SetExpression(c.name, c.value); break;
                case "recordStart": actor.StartRecording(); break;
                case "recordStop": actor.StopRecording(c.name, c.loop); break;
                case "recordCancel": actor.CancelRecording(); break;
                case "edit": actor.Edit(c.name, c.from, c.to, c.speed, c.loop, c.smooth); break;
                case "try": actor.Preview(c.name, c.from, c.to, c.speed, c.loop, c.smooth); break;
                case "remove": actor.Remove(c.name); break;
                case "reload": actor.Reload(); break;
            }
        }

        // 画面に出す一覧。変わった時だけ作り直す
        void Refresh()
        {
            int v = actor != null ? actor.Version : 0; bool rec = actor != null && actor.Recording; if (v == seenVersion && rec == wasRecording && drive.Status == seenStatus) return; seenVersion = v; wasRecording = rec; seenStatus = drive.Status;
            var b = new StringBuilder("{\"id\":").Append(stateId + 1).Append(",\"session\":").Append(session).Append(",\"character\":").Append(Q(Character())).Append(",\"status\":").Append(Q(drive.Status));
            if (actor != null)
            {
                b.Append(",\"message\":").Append(Q(actor.Message)).Append(",\"recording\":").Append(rec ? "true" : "false").Append(",\"pose\":").Append(Q(actor.PlayingPose)).Append(",\"playing\":").Append(Q(actor.PlayingRecording));
                b.Append(",\"expression\":").Append(Q(actor.ExpressionName)).Append(",\"power\":").Append(N(actor.ExpressionStrength)); L(b, "poses", actor.PoseNames()); L(b, "expressions", actor.ExpressionNames());
                b.Append(",\"motion\":").Append(Q(actor.PlayingMotion)).Append(",\"motions\":["); int j = 0; if (actor.useMotions) foreach (var m in actor.Motions) b.Append(j++ > 0 ? "," : "").Append("{\"name\":").Append(Q(m.name)).Append(",\"about\":").Append(Q(m.about)).Append(",\"loop\":").Append(m.loop ? "true" : "false").Append("}"); b.Append("]"); if (actor.useMotions) L(b, "badMotions", new List<string>(actor.BadMotions));
                b.Append(",\"recordings\":["); int k = 0; foreach (var p in actor.Recordings) b.Append(k++ > 0 ? "," : "").Append("{\"name\":").Append(Q(p.name)).Append(",\"loop\":").Append(p.loop ? "true" : "false").Append(",\"duration\":").Append(N(p.duration)).Append(",\"from\":").Append(N(p.trimStart)).Append(",\"to\":").Append(N(p.trimEnd > p.trimStart ? p.trimEnd : p.duration)).Append(",\"speed\":").Append(N(p.speed)).Append(",\"smooth\":").Append(N(p.smooth)).Append(",\"length\":").Append(N(p.Length)).Append("}"); b.Append("]");
            }
            state = b.Append("}").ToString(); stateId++;
        }
        string Character() { var p = gameObject.scene.path; if (!string.IsNullOrEmpty(p)) { var d = Path.GetFileName(Path.GetDirectoryName(p)); if (!string.IsNullOrEmpty(d)) return d; } return name; }
        static string N(float x) { return x.ToString("0.###", CultureInfo.InvariantCulture); }
        static void L(StringBuilder b, string key, List<string> l) { b.Append(",\"").Append(key).Append("\":["); for (int i = 0; i < l.Count; i++) b.Append(i > 0 ? "," : "").Append(Q(l[i])); b.Append("]"); }
        static string Q(string s)
        {
            var b = new StringBuilder("\""); foreach (char c in s ?? "") if (c == '"' || c == '\\') b.Append('\\').Append(c); else if (c < ' ') b.Append("\\u").Append(((int)c).ToString("x4")); else b.Append(c); return b.Append('"').ToString();
        }

        void OnGUI()
        {
            if (!showStatus || server == null) return; string s = drive.cameraOn ? "カメラで動いています" : PageOpen ? "カメラの画面で「カメラを使う」を押してください" : "カメラの画面とつながっていません(" + openKey + " で開く)";
            if (actor != null && actor.Recording) s = "● 録画中 " + actor.RecordingSeconds.ToString("F1") + "秒"; GUI.Label(new Rect(10f, Screen.height - 28f, 520f, 24f), s);
        }
    }
}
