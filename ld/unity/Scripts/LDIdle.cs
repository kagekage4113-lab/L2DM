// ふだんのしぐさ: 何もしていない時に、まわりを見る・うとうとする・首を伸ばす などの小さな動きを、時々する。
//   前: 立っている間は、くり返さない小さな揺れとまばたきだけで、頭・目・眉・体がそろって動く「しぐさ」が無かった。
//   動きそのものは持っていない。LDMotions の中のファイル(言葉で足した動き)のうち "idle": true の物を、LDActor に頼んで動かす。
//     しぐさを増やす: 動きのファイルを足して "idle": true と書く。減らす: false にするか、Inspector の「自分からはしないしぐさ」に名前を書く。
//   使い方: 何もしなくてよい。再生すると、LDFace のあるアバターに自動で付く。「使う」を切ると、今までと同じ。
//   自分から始めるのは、次の時だけ: カメラ・録画した演技・呼ばれた動き・姿勢・ダンス・声・会話・考え中のどれでもなく、マウスもしばらく動いていない。途中でそうなったら、静かにやめる。
//     物や、会話で指された方を見ている間も始めない。しぐさをしていても眠くなるまでの時間は進み、眠くなったらしぐさは休む(LDReact)。
//   何もしていない時に、小さなしぐさを間をあけてする・続けて同じ物をしない・触られたらやめる、という決まりは、mesh-avatar-studio(MIT、(c) 2026 Yuki Shindo)の packages/runtime/src/engine/motion.js から。条文は LD_claude/Rig/mesh_avatar/LICENSES.txt。
// 実行順 -61: LDActor(-60)の前。
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-61)]
    [DisallowMultipleComponent]
    public sealed class LDIdle : MonoBehaviour
    {
        [LDLabel("使う(切ると、自分からしぐさをしない)")] public bool use = true;
        [LDLabel("しぐさとしぐさの間(秒)最短・最長")] public Vector2 rest = new Vector2(5f, 12f);
        [LDLabel("しぐさの大きさ", .2f, 1.5f)] public float size = 1f;
        [LDLabel("しぐさの速さ", .25f, 2f)] public float speed = 1f;
        [Tooltip("「、」で区切って名前を書くと、そのしぐさは自分からはしません。例: うとうと、そわそわ")]
        [LDLabel("自分からはしないしぐさ")] public string skip = "";
        [LDLabel("マウスが止まってから、始めるまで(秒)", 0f, 20f)] public float quiet = 3f;

        /// <summary>いま自分からしているしぐさの名前(無ければ "")。</summary>
        public string Playing { get { return actor != null && actor.Idling ? actor.PlayingMotion : ""; } }

        LDFaceDrive drive; LDFace face; LDActor actor; OpenekoLipSync lip; LDEyes eyes; LDReact react; LDSpeak speak; LDTalk talk; bool started; string last = ""; float next, moved; Vector3 mouse;

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LDFace のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>()) if (f.GetComponentInParent<LDIdle>() == null && f.GetComponentInChildren<LDIdle>(true) == null) LDSpeak.Top(f).AddComponent<LDIdle>();
        }

        T Get<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Search() { started = true; drive = Get<LDFaceDrive>(); face = Get<LDFace>(); actor = Get<LDActor>(); lip = Get<OpenekoLipSync>(); eyes = Get<LDEyes>(); react = Get<LDReact>(); speak = Get<LDSpeak>(); talk = Get<LDTalk>(); mouse = Input.mousePosition; next = Pick(rest); }
        static float Pick(Vector2 v) { return UnityEngine.Random.Range(Mathf.Min(v.x, v.y), Mathf.Max(v.x, v.y)); }
        void OnDisable() { if (actor != null && actor.Idling) actor.StopMotion(); started = false; }

        // 自分から始めてよいか(自分のしぐさのほかに、何も動かしていない)
        bool Free
        {
            get
            {
                if (drive != null && (drive.cameraOn || drive.Weight > .02f && !actor.Idling)) return false; if (actor.PlayingRecording != "" || actor.PlayingMotion != "" && !actor.Idling || actor.PlayingPose != "") return false;
                if (talk != null && talk.use && (talk.Speaking || talk.Thinking)) return false; if (speak != null && speak.Talking || lip != null && lip.Open > .02f) return false; if (eyes != null && (eyes.Thinking || eyes.Averting || eyes.shy || eyes.target != null) || react != null && react.led) return false;
                if (react != null && react.use && (react.Drowsy > .2f || react.Dazzled > .2f)) return false; return moved >= quiet;
            }
        }

        // 自分からしてよい動きから、続けて同じ物にならないように1つ選ぶ
        string Choose()
        {
            var l = new List<string>(); string no = "、" + (skip ?? "").Replace(" ", "").Replace(",", "、") + "、"; if (!actor.useMotions) return "";
            foreach (var m in actor.Motions) if (m.idle && !m.loop && m.name != last && no.IndexOf("、" + m.name + "、", StringComparison.Ordinal) < 0) l.Add(m.name); return l.Count > 0 ? l[UnityEngine.Random.Range(0, l.Count)] : "";
        }

        void Update()
        {
            if (!use) { if (started) OnDisable(); return; }      // 切っている間は、乱数も使わない(耳がぴくっと動く時刻などが、付ける前と同じになる)
            if (!started || actor == null) { Search(); if (actor == null) return; }
            float dt = Time.deltaTime; var m = Input.mousePosition; bool sees = face != null && face.followMouse; if (sees && (m - mouse).sqrMagnitude > 4f) moved = 0f; else moved += dt; if (!sees) moved = Mathf.Max(moved, quiet); mouse = m;
            bool free = Free; if (actor.Idling) { if (!free) actor.StopMotion(); next = Mathf.Max(next, 0f); return; }
            if (!free) { next = Mathf.Max(next, .5f * Mathf.Min(rest.x, rest.y)); return; }
            if ((next -= dt) > 0f) return; string name = Choose(); next = Pick(rest); if (name != "" && actor.PlayIdle(name, size, speed)) last = name;
        }
    }
}
