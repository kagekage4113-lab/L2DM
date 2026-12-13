// 自然なしぐさ: 話していないとき、ときどき勝手に「あくび」「ため息」「きょろきょろ」「首をかしげて迷う」「耳づくろい」「うとうと」をする。
//  - 話し始めたり、感情が変わったら、すぐやめてふつうに戻る。
//  - 間隔や、どのしぐさをするかは Inspector で決める(重み0=しない)。
//  - テスト: F1=あくび / F2=ため息 / F3=きょろきょろ / F4=迷う / F5=耳づくろい / F6=うとうと
using System;
using System.Collections;
using UnityEngine;

namespace Openeko
{
    public class OpenekoIdle : MonoBehaviour
    {
        [Header("つなぐ相手(空なら自動で探す)")]
        public OpenekoEmotion emotion;
        public OpenekoMotion motion;
        public OpenekoEars ears;
        public OpenekoGaze gaze;
        public OpenekoBlink blink;
        public OpenekoLipSync lipSync;
        public AudioSource audioSource;               // 話している声(空なら lipSync と同じ所)

        [Header("いつするか")]
        public bool idleGestures = true;
        public Vector2 interval = new Vector2(25f, 70f);   // しぐさとしぐさの間(秒)
        public float quietSeconds = 3f;                    // 話し終えてから、この秒数たつまでは、しない
        public string neutralEmotion = "natural";          // この感情のときだけする

        [Header("どれをするか(重み。0でしない / 大きいほど選ばれやすい)")]
        public float yawnWeight = 1f;                      // あくび
        public float sighWeight = 1f;                      // ため息
        public float lookAroundWeight = 1.5f;              // きょろきょろ
        public float hesitateWeight = 1f;                  // 首をかしげて迷う
        public float earGroomWeight = 1.5f;                // 耳づくろい
        public float drowsyWeight = 0.7f;                  // うとうと

        [Header("しぐさの大きさ")]
        [Range(0.5f, 4f)] public float moveSpeed = 1f;     // しぐさ全体の速さ(1=ふつう / 2=半分の時間)。まぶた以外にも効く
        [Range(0.5f, 10f)] public float lidSpeed = 3f;     // まぶたが落ちる・開く速さだけの倍率(1=ゆっくり0.35秒 / 3=約0.12秒 / 大きいほど速い)
        public float yawnSeconds = 2.2f;                   // あくびの長さ(口を開けて目を閉じている秒数。この間は速さの影響を受けない)
        public float tiltDeg = 5f;                         // かしげる角度
        public bool testKeys = true;                       // F1〜F6 でテスト

        [Header("うとうとの「Zzz」")]
        public bool zzz = true;                            // うとうとのとき、頭の上に「Z」を出す
        public Vector2 zzzOffset = new Vector2(1.0f, 1.2f);   // 頭の位置から、どれだけ離れた所に出すか(右・上がプラス)
        public float zzzSize = 1f;                         // 「Z」の大きさ
        public Color zzzColor = new Color(0.82f, 0.9f, 1f, 1f);
        public float zzzRiseSpeed = 0.35f;                 // 上へ昇っていく速さ

        bool busy, aborted;
        Font zzzFont;
        float nextAt, lastSpeakAt = -100f;
        string startEmotion = "";

        void Start()
        {
            if (emotion == null) emotion = FindObjectOfType<OpenekoEmotion>();
            if (motion == null) motion = FindObjectOfType<OpenekoMotion>();
            if (ears == null) ears = FindObjectOfType<OpenekoEars>();
            if (gaze == null) gaze = FindObjectOfType<OpenekoGaze>();
            if (blink == null) blink = FindObjectOfType<OpenekoBlink>();
            if (lipSync == null) lipSync = FindObjectOfType<OpenekoLipSync>();
            if (audioSource == null && lipSync != null) audioSource = lipSync.GetComponent<AudioSource>();
            Schedule();
        }

        void Schedule() { nextAt = Time.time + UnityEngine.Random.Range(interval.x, Mathf.Max(interval.x, interval.y)); }
        float LidSec() { return 0.35f / Mathf.Max(0.1f, lidSpeed); }      // まぶたが動く秒数
        bool Speaking() { return audioSource != null && audioSource.isPlaying; }
        string Emo() { return emotion != null ? (emotion.current ?? "") : ""; }

        void Update()
        {
            if (Speaking()) lastSpeakAt = Time.time;
            if (testKeys && !busy)
            {
                if (Input.GetKeyDown(KeyCode.F1)) Play("yawn");
                if (Input.GetKeyDown(KeyCode.F2)) Play("sigh");
                if (Input.GetKeyDown(KeyCode.F3)) Play("look");
                if (Input.GetKeyDown(KeyCode.F4)) Play("hesitate");
                if (Input.GetKeyDown(KeyCode.F5)) Play("ear");
                if (Input.GetKeyDown(KeyCode.F6)) Play("drowsy");
            }
            if (!idleGestures || busy || Time.time < nextAt) return;
            bool emoOk = string.IsNullOrEmpty(Emo()) || Emo() == neutralEmotion;
            if (Speaking() || Time.time - lastSpeakAt < quietSeconds || !emoOk) { nextAt = Time.time + 2f; return; }
            Play(Pick());
        }

        string Pick()
        {
            float[] w = { yawnWeight, sighWeight, lookAroundWeight, hesitateWeight, earGroomWeight, drowsyWeight };
            string[] n = { "yawn", "sigh", "look", "hesitate", "ear", "drowsy" };
            float sum = 0f; foreach (var x in w) sum += Mathf.Max(0f, x);
            if (sum <= 0f) return null;
            float r = UnityEngine.Random.value * sum;
            for (int i = 0; i < w.Length; i++) { r -= Mathf.Max(0f, w[i]); if (r <= 0f) return n[i]; }
            return n[0];
        }

        // 外から呼べる: yawn / sigh / look / hesitate / ear / drowsy
        public void Play(string name)
        {
            if (busy || string.IsNullOrEmpty(name)) { Schedule(); return; }
            StartCoroutine(Run(name));
        }

        // 「Z」「z」「Z」を、頭の上から順に昇らせて、薄くなって消える
        IEnumerator ZzzRoutine()
        {
            if (zzzFont == null) zzzFont = Font.CreateDynamicFontFromOSFont("Arial", 64);
            string[] letters = { "Z", "z", "Z" };
            for (int i = 0; i < letters.Length; i++)
            {
                StartCoroutine(ZzzLetter(letters[i], i));
                yield return new WaitForSeconds(0.55f);
            }
        }

        IEnumerator ZzzLetter(string text, int index)
        {
            var g = new GameObject("zzz_" + text);
            var tm = g.AddComponent<TextMesh>();
            tm.font = zzzFont; tm.text = text; tm.fontSize = 64; tm.anchor = TextAnchor.MiddleCenter; tm.fontStyle = FontStyle.Bold;
            tm.characterSize = 0.06f * zzzSize; tm.color = zzzColor;
            var mr = g.GetComponent<MeshRenderer>();
            if (zzzFont != null) mr.sharedMaterial = zzzFont.material;
            mr.sortingOrder = 3000;   // LD は描く順番の数字を10倍にしたので、いちばん手前に
            Vector3 origin = (motion != null && motion.headPivot != null ? motion.headPivot.position : transform.position) + new Vector3(zzzOffset.x + index * 0.12f, zzzOffset.y, 0f);
            float life = 1.8f, t = 0f;
            while (t < life)
            {
                t += Time.deltaTime;
                float k = t / life;
                g.transform.position = origin + new Vector3(Mathf.Sin(t * 3f) * 0.05f + k * 0.15f, k * zzzRiseSpeed * life, 0f);
                g.transform.localScale = Vector3.one * (0.8f + 0.5f * k);
                var c = zzzColor; c.a = zzzColor.a * Mathf.Clamp01(1f - Mathf.Pow(k, 2f)); tm.color = c;
                yield return null;
            }
            Destroy(g);
        }

        // 待つ。話し始めたり、感情が変わったら、そこで打ち切る
        IEnumerator W(float seconds, bool scale = true)
        {
            if (scale) seconds /= Mathf.Max(0.1f, moveSpeed);
            float t = 0f;
            while (t < seconds)
            {
                if (Speaking() || (Emo() != startEmotion)) { aborted = true; yield break; }
                t += Time.deltaTime; yield return null;
            }
        }

        IEnumerator Run(string name)
        {
            busy = true; aborted = false; startEmotion = Emo();
            Sprite savedRest = lipSync != null ? lipSync.restSprite : null;
            try
            {
                switch (name)
                {
                    case "yawn":
                        if (blink != null) blink.SetLid(2, LidSec());
                        if (ears != null) ears.SetPosture(0.5f, 0f);
                        if (motion != null) motion.Tilt(tiltDeg * 0.6f, yawnSeconds + 1f);
                        yield return W(0.35f); if (aborted) break;
                        if (blink != null) blink.SetHold(true, false, LidSec());
                        if (lipSync != null && lipSync.o != null) lipSync.SetRestSprite(lipSync.o);
                        yield return W(yawnSeconds, false); if (aborted) break;
                        break;
                    case "sigh":
                        if (gaze != null) gaze.SetGazeByName("down");
                        if (blink != null) blink.SetLid(1, LidSec());
                        if (ears != null) ears.SetPosture(0.35f, 0f);
                        yield return W(0.4f); if (aborted) break;
                        if (motion != null) motion.Nod(0.6f, 1);
                        if (lipSync != null && lipSync.u != null) lipSync.SetRestSprite(lipSync.u);   // 息を吐く口(小さく丸く)
                        yield return W(1.2f); if (aborted) break;
                        if (lipSync != null) lipSync.SetRestSprite(savedRest);
                        yield return W(0.4f); if (aborted) break;
                        break;
                    case "look":
                        if (gaze != null) gaze.SetGazeByName("left");
                        if (motion != null) motion.Tilt(tiltDeg * 0.5f, 1.2f);
                        yield return W(0.9f); if (aborted) break;
                        if (gaze != null) gaze.SetGazeByName("right");
                        if (motion != null) motion.Tilt(-tiltDeg * 0.5f, 1.2f);
                        yield return W(1.0f); if (aborted) break;
                        if (gaze != null) gaze.SetGazeByName("up");
                        yield return W(0.7f); if (aborted) break;
                        break;
                    case "hesitate":
                        if (motion != null) motion.Tilt(tiltDeg, 0.6f);
                        yield return W(0.7f); if (aborted) break;
                        if (motion != null) motion.Tilt(-tiltDeg, 0.6f);
                        yield return W(0.7f); if (aborted) break;
                        if (motion != null) motion.Tilt(tiltDeg * 0.5f, 0.8f);
                        yield return W(0.8f); if (aborted) break;
                        break;
                    case "ear":
                        if (motion != null) motion.Tilt(tiltDeg, 1.6f);
                        for (int i = 0; i < 3 && !aborted; i++)
                        {
                            if (ears != null) ears.Twitch();
                            yield return W(0.28f);
                        }
                        yield return W(0.5f);
                        break;
                    case "drowsy":
                        if (blink != null) blink.SetLid(1, LidSec());
                        yield return W(0.5f); if (aborted) break;
                        if (blink != null) blink.SetLid(2, LidSec());
                        if (ears != null) ears.SetPosture(0.4f, 0f);
                        if (zzz) StartCoroutine(ZzzRoutine());
                        yield return W(0.5f); if (aborted) break;
                        if (blink != null) blink.SetHold(true, false, LidSec());          // 目を閉じて
                        if (motion != null) motion.Nod(0.8f, 1);                          // こっくり
                        yield return W(1.1f); if (aborted) break;
                        if (motion != null) motion.Nod(0.6f, 1);                          // もう一回こっくり
                        yield return W(1.0f); if (aborted) break;
                        if (blink != null) { blink.SetHold(false, false, LidSec()); blink.SetLid(0, LidSec()); }   // はっとして
                        if (motion != null) motion.Nod(0.5f, 1);
                        yield return W(0.4f); if (aborted) break;
                        break;
                }
            }
            finally
            {
                if (blink != null) { blink.SetHold(false, false, LidSec()); blink.SetLid(0, LidSec()); }
                if (lipSync != null) lipSync.SetRestSprite(savedRest);
                if (ears != null) ears.SetPosture(0f, 0f);
                if (gaze != null && (name == "sigh" || name == "look")) gaze.SetGazeByName("camera");
                busy = false; Schedule();
            }
            yield break;
        }
    }
}
