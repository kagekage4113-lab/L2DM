// 喋る時の動き: 音の切れ目ごとに口を閉じ、声に合わせて頭が小さくうなずき、揺れる。音が無くても、かなの文から口を動かせる。
//   前: uLipSync の音量は、ふつうの声だとすぐ上限に届くので、喋っている間は口が開きっぱなしになりやすかった(同梱の声で、時間の95〜99%が全開)。頭も、声とは関係なく揺れていた。
//   使い方: 何もしなくてよい。再生すると、LDFace のあるアバターに自動で付く。「使う」を切ると、今までの口と頭に戻る。
//     Say("こんにちは。きょうも、いいてんきですね") … 音なしで、かなの文の口の動きをする(声がまだ無い時の試し・字幕だけの時)。漢字は読めないので飛ばす
//   決まり(どのキャラ・どの声の大きさでも同じ):
//     1. 声の大きさを、その人の最近のいちばん大きい声と比べる(小さい声の人でも、大きい声の人でも、同じだけ口が開く)
//     2. 直前の山と谷の間のどこにいるかで口を開く。大きい声が続いても、音と音の間の谷で口が閉じる
//     3. 母音の形は今までどおり uLipSync が選ぶ
//   口は、会話のプログラムから届いた物や、かなの文(下)があれば、そちらが先。この部品は、ふつうに鳴った声の時に働く。
//   2 の式・かなの文の読み方・うなずきの大きさは、mesh-avatar-studio(MIT、(c) 2026 Yuki Shindo)の packages/runtime/src/engine/motion.js(speechMouth)・kana.js・lip-sync.ts から。条文は LD_claude/Rig/mesh_avatar/LICENSES.txt。1 は LD で足した。
// 実行順 -54: 頭の動きを LDFaceDrive(-50)より先に渡す。口の開きは、OpenekoLipSync が毎コマ呼ぶ。
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using OpenekoLD;

namespace Openeko
{
    [DefaultExecutionOrder(-54)]
    [DisallowMultipleComponent]
    public sealed class LDSpeak : MonoBehaviour
    {
        [LDLabel("使う(切ると、今までの口と頭)")] public bool use = true;

        [Header("口")]
        [LDLabel("音の切れ目ごとに口を閉じる")] public bool syllables = true;
        [LDLabel("開きの大きさ", .3f, 1.5f)] public float openness = 1.15f;
        [Tooltip("大きくすると、小さな音の切れ目でもはっきり閉じます。小さくすると、ゆったりした口になります。")]
        [LDLabel("切れ目で閉じる強さ", 0f, 1f)] public float depth = .3f;
        [Tooltip("閉じる速さです。大きいほど、きびきび閉じます。")]
        [LDLabel("閉じる速さ", 6f, 45f)] public float closeSpeed = 32f;
        [LDLabel("開く速さ", 6f, 60f)] public float openSpeed = 40f;
        [Tooltip("これより小さい音は、雑音と見て口を開きません(音の生の大きさ)。")]
        [LDLabel("声と見なさない音の大きさ", 0f, .05f)] public float noise = .0045f;
        [LDLabel("声の大きさの基準を覚えておく時間(秒)", .5f, 15f)] public float memory = 4f;

        [Header("頭")]
        [LDLabel("声に合わせて頭を動かす")] public bool head = true;
        [LDLabel("うなずく大きさ(度)", 0f, 12f)] public float nod = 3.8f;
        [LDLabel("左右に向く大きさ(度)", 0f, 12f)] public float turn = 3.5f;
        [LDLabel("かしげる大きさ(度)", 0f, 8f)] public float tilt = 1.7f;
        [LDLabel("姿勢やダンスの間の強さ", 0f, 1f)] public float inPose = .5f;

        [Header("話し終わった後")]
        [Tooltip("0 なら、表情は変えません。1.2 なら、話し終わって1.2秒たつと、表情を「ふつう」に戻します。")]
        [LDLabel("表情を「ふつう」に戻すまで(秒、0 で戻さない)", 0f, 10f)] public float calmAfter = 0f;

        [Header("かなの文から口を動かす(音なし)")]
        [LDLabel("試しに言う文(かな)")] public string sample = "こんにちは。きょうも、いっしょに あいうえおを れんしゅうしましょう。";
        [LDLabel("1秒に言う音の数", 4f, 12f)] public float speed = 7f;

        /// <summary>声が鳴っているか、かなの文を言っているか。</summary>
        public bool Talking { get { return heard > 0f || moras != null; } }
        /// <summary>声の大きさ(0〜1。その人の最近のいちばん大きい声が 1)。</summary>
        public float Level { get { return heard; } }
        /// <summary>かなの文を言っているか。</summary>
        public bool Saying { get { return moras != null; } }

        LDFaceDrive drive; LDFace face; OpenekoLipSync lip; LDPosePlayer poses; LDActor actor; LDRigPlayer rig; bool started;
        float loud = Floor, peak, low, mouth, heard, bow, amount, seed, quietFor = -1f; const float Floor = .02f;
        List<Mora> moras; float saidAt, saidAll; string sayVowel = "";

        // ---------------------------------------------------------------- 自動で付ける
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Watch() { SceneManager.sceneLoaded -= Loaded; SceneManager.sceneLoaded += Loaded; }
        static void Loaded(Scene s, LoadSceneMode m) { AttachAll(); }
        /// <summary>場面の LDFace のあるアバターのうち、まだ付いていない物に付ける。</summary>
        public static void AttachAll()
        {
            foreach (var f in FindObjectsOfType<LDFace>()) if (f.GetComponentInParent<LDSpeak>() == null && f.GetComponentInChildren<LDSpeak>(true) == null) Top(f).AddComponent<LDSpeak>();
        }

        /// <summary>LDFaceDrive のある入れ物(無ければ、体を動かす部品のある所)。</summary>
        public static GameObject Top(LDFace f) { var d = f.GetComponentInParent<LDFaceDrive>(); if (d != null) return d.gameObject; var m = f.GetComponentInParent<OpenekoMotion>(); return m != null ? m.gameObject : f.gameObject; }

        T Get<T>() where T : Component { var c = GetComponentInChildren<T>(true); return c != null ? c : GetComponentInParent<T>(); }
        void Search()
        {
            started = true; drive = Get<LDFaceDrive>(); face = Get<LDFace>(); lip = Get<OpenekoLipSync>(); poses = Get<LDPosePlayer>(); actor = Get<LDActor>(); rig = Get<LDRigPlayer>(); seed = Mathf.Abs(GetInstanceID() % 991) * .41f + 7.7f;
        }
        void OnDisable() { if (lip != null && lip.opener == Open) lip.opener = null; if (lip != null) lip.sayVowel = ""; moras = null; heard = mouth = bow = amount = 0f; quietFor = -1f; Still(); }
        void Still() { if (drive != null) drive.talkYaw = drive.talkPitch = drive.talkRoll = 0f; }

        // ---------------------------------------------------------------- 口: 声から
        /// <summary>1コマ進めて、口の開き(0〜1)を返す。raw: 声の生の大きさ(RMS)。</summary>
        public float Hear(float raw, float dt)
        {
            if (!(raw >= noise)) raw = 0f; loud = raw > loud ? raw : Mathf.Max(Floor, loud * Mathf.Exp(-dt / Mathf.Max(.1f, memory))); float v = Mathf.Clamp01(raw / loud); heard = v;
            // 直前の山と谷: 越えたらすぐ、越えなければ0.2秒ほどで今の大きさへ戻る
            float k = 1f - Mathf.Exp(-dt * 5f); peak = v > peak ? v : peak + (v - peak) * k; low = v < low ? v : low + (v - low) * k;
            float span = peak - low, rise = span < Mathf.Max(peak, .05f) * .3f ? 1f : Mathf.Clamp01((v - low) / span), goal = Mathf.Min(1f, Mathf.Pow(v, .7f) * 1.15f) * Mathf.Pow(rise, depth) * openness;
            return Follow(Mathf.Clamp01(goal), dt);
        }
        float Follow(float goal, float dt) { mouth += (goal - mouth) * (1f - Mathf.Exp(-dt * (goal > mouth ? openSpeed : closeSpeed))); if (goal <= 0f && mouth < .005f) mouth = 0f; return mouth; }

        // OpenekoLipSync が毎コマ呼ぶ。負の数を返すと、今までの開き方になる
        float Open(float raw, float dt)
        {
            if (moras != null) { Mora m; float want = Sample(out m); if (m == null) { StopSaying(); return Follow(0f, dt); } if (m.vowel != 'N') sayVowel = m.vowel.ToString(); lip.sayVowel = sayVowel; heard = m.vowel == 'N' ? 0f : .55f; return Follow(Mathf.Clamp01(want * openness), dt); }
            float o = Hear(raw, dt); return syllables ? o : -1f;
        }

        // ---------------------------------------------------------------- 口: かなの文から
        /// <summary>1つの音。vowel: A I U E O か、口を閉じる N。start: 始まりの開き(ま・ば・ぱ行は閉じてから、ほかの子音は半分から)。</summary>
        public sealed class Mora { public char vowel; public float seconds, start; }
        static readonly string[] Rows = { "あかさたなはまやらわがざだばぱぁゎ", "いきしちにひみりぎじぢびぴぃ", "うくすつぬふむゆるぐずづぶぷぅゔ", "えけせてねへめれげぜでべぺぇ", "おこそとのほもよろをごぞどぼぽぉ" };
        const string Lips = "まみむめもばびぶべぼぱぴぷぺぽ", Plain = "あいうえおぁぃぅぇぉ", Stops = "、。，．,.！？!? 　…\n", Vowels = "AIUEO";

        /// <summary>かなの文を、音の並びにする。かな以外は飛ばす。</summary>
        public static List<Mora> Read(string text, float one)
        {
            var l = new List<Mora>();
            foreach (var c0 in text ?? "")
            {
                char c = c0 >= 'ァ' && c0 <= 'ヶ' ? (char)(c0 - 0x60) : c0; var last = l.Count > 0 ? l[l.Count - 1] : null; int y = "ゃゅょ".IndexOf(c);
                if (y >= 0 && last != null) { last.vowel = "AUO"[y]; continue; }
                if (c == 'ー' && last != null) { last.seconds += one; continue; }
                if (c == 'っ') { l.Add(new Mora { vowel = 'N', seconds = one * .8f }); continue; }
                if (c == 'ん') { l.Add(new Mora { vowel = 'N', seconds = one }); continue; }
                if (Stops.IndexOf(c) >= 0) { l.Add(new Mora { vowel = 'N', seconds = one * 2.2f }); continue; }
                for (int r = 0; r < 5; r++) if (Rows[r].IndexOf(c) >= 0) { l.Add(new Mora { vowel = Vowels[r], seconds = one, start = Lips.IndexOf(c) >= 0 ? .05f : Plain.IndexOf(c) >= 0 ? 1f : .45f }); break; }
            }
            return l;
        }
        static float Wide(char v) { switch (v) { case 'A': return .9f; case 'I': return .62f; case 'U': return .6f; case 'E': return .7f; case 'O': return .8f; default: return 0f; } }      // い・う は、LD では絵のほうが低く描いてあるので、元(.5・.4)より開く
        float Sample(out Mora m)
        {
            float from = 0f; m = null; foreach (var q in moras) { if (saidAt < from + q.seconds) { m = q; float x = (saidAt - from) / q.seconds; return Wide(q.vowel) * (x < .35f ? Mathf.Lerp(q.start, 1f, x / .35f) : 1f); } from += q.seconds; }
            return 0f;
        }

        /// <summary>音なしで、かなの文の口の動きをする。読めるかなが無ければ false。</summary>
        public bool Say(string text) { if (!started) Search(); var l = Read(text, 1f / Mathf.Clamp(speed, 4f, 12f)); bool any = false; foreach (var q in l) any |= q.vowel != 'N'; if (!any || !use || lip == null) return false; moras = l; saidAt = 0f; saidAll = 0f; foreach (var q in l) saidAll += q.seconds; return true; }
        public void StopSaying() { moras = null; heard = 0f; if (lip != null) lip.sayVowel = ""; }
        /// <summary>言い終わるまでの残り(秒)。</summary>
        public float Remaining { get { return moras == null ? 0f : Mathf.Max(0f, saidAll - saidAt); } }
        [ContextMenu("文を言う(試し)")] void Try() { Say(sample); }

        // ---------------------------------------------------------------- 毎コマ: 頭
        void Update()
        {
            if (!started) Search(); if (!use) { if (lip != null && lip.opener != null || amount > 0f) OnDisable(); return; }
            float dt = Time.deltaTime; if (lip != null && lip.opener == null) lip.opener = Open; if (moras != null) saidAt += dt;
            float level = heard > 0f || mouth > .01f || lip == null || drive != null && drive.Weight > .02f ? heard : lip.Open;      // 口の開きだけを、ほかの部品(会話のプログラムなど)が決めている時は、その開きに合わせてうなずく
            if (level > .05f) quietFor = 0f; else if (quietFor >= 0f) { quietFor += dt; if (calmAfter > 0f && quietFor >= calmAfter) { quietFor = -1f; if (actor != null) actor.SetExpression(""); else if (face != null) face.expression = LDFace.Expression.Normal; } }
            bool on = head && quietFor >= 0f && quietFor < .6f; amount = Mathf.MoveTowards(amount, on ? 1f : 0f, dt / (on ? .4f : .8f)); bow += (level - bow) * (1f - Mathf.Exp(-dt * 6f)); if (level <= 0f && bow < .001f) bow = 0f;
            if (drive == null) return; float w = amount <= 0f ? 0f : amount * amount * (3f - 2f * amount) * (1f - Mathf.Clamp01(drive.Weight)); if (poses != null && poses.Current != null) w *= inPose; if (w <= 0f) { Still(); return; }
            float t = Time.time; drive.talkPitch = -bow * nod * w; drive.talkYaw = LDLively.Noise(t, 2.7f, seed) * turn * w; drive.talkRoll = LDLively.Noise(t, 3.3f, seed + 31.3f) * tilt * w;
        }
    }
}
