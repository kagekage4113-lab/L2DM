// プレイ中の反応。STS2などのゲームの出来事(Pythonから「ジェスチャーだけ」で届く名前)に合わせて、体と視線を動かす。
//   lean_in=前のめり / flinch=びくっ / worry=はらはら / cheer=喜んで跳ねる / relief=ほっとする / slump=しょんぼり / think=考える
//   play_on / play_off = プレイ中の視線(ゲーム画面を見て、ときどきカメラを見る)のオン・オフ
// 腕や手は無いので、「手を動かす」代わりに、画面を見る・体で反応する、で「遊んでいる感じ」を出す。
// 体は OpenekoMotion の bodyPivot に、毎フレーム上乗せする(Motion が毎フレーム位置を決め直すので、溜まらない)。
// テスト(Playして): 1=前のめり 2=びくっ 3=喜ぶ 4=しょんぼり 5=考える 6=プレイ中の視線のオン・オフ
using System;
using System.Collections.Generic;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(130)]
    public class OpenekoPlayReact : MonoBehaviour
    {
        [Header("つなぐ相手(空なら自動で探す)")]
        public OpenekoMotion motion;
        public OpenekoGaze gaze;
        public OpenekoEmotion emotion;
        public OpenekoVoiceReceiver receiver;

        [Header("プレイ中の視線(Pythonの play_on / play_off で切り替わる)")]
        public bool プレイ中 = false;
        [Tooltip("ゲーム画面がある方向。x: -1=画面の左 / +1=右、y: +1=上 / -1=下。アバターの右にゲーム画面があるなら、右向き(プラス)にする")]
        public Vector2 ゲーム画面の向き = new Vector2(-0.8f, -0.15f);
        [Range(0f, 1f)] public float 画面を見る割合 = 0.8f;       // 残りの時間は、カメラ(視聴者)を見る
        public Vector2 視線を変える間隔 = new Vector2(2.5f, 6f);   // 秒(最小, 最大)
        public float 視線のばらつき = 0.2f;
        public bool 声の最中は視線を触らない = true;

        [Header("反応の大きさ(0.01 = 元絵で1px)")]
        public float 前のめりの量 = 0.025f;
        public float 前のめりの秒 = 3f;
        public float びくっの高さ = 0.05f;
        public float びくっの秒 = 0.5f;
        public float 跳ねの高さ = 0.035f;
        public int 跳ねの回数 = 2;
        public float しょんぼりの量 = 0.04f;
        public float しょんぼりの秒 = 4f;
        public float 表情を戻すまでの秒 = 2.5f;

        [Header("テストキー(1〜6)")]
        public bool テストキー = true;

        class Fx { public string kind; public float t0; public float dur; public float sign; }
        readonly List<Fx> active = new List<Fx>();
        float nextGazeAt, gazeLockUntil, emotionResetAt = -1f;
        Vector3 lastWritten; bool wrote;

        void Start()
        {
            if (motion == null) motion = FindObjectOfType<OpenekoMotion>();
            if (gaze == null) gaze = FindObjectOfType<OpenekoGaze>();
            if (emotion == null) emotion = FindObjectOfType<OpenekoEmotion>();
            if (receiver == null) receiver = FindObjectOfType<OpenekoVoiceReceiver>();
        }

        bool Speaking { get { return receiver != null && receiver.audioSource != null && receiver.audioSource.isPlaying; } }

        // Python(や受信側)から呼ばれる
        public void Play(string name)
        {
            if (string.IsNullOrEmpty(name)) return;
            string n = name.Trim().ToLowerInvariant();
            float now = Time.time;
            float sign = UnityEngine.Random.value < 0.5f ? -1f : 1f;
            switch (n)
            {
                case "play_on": プレイ中 = true; nextGazeAt = now; return;
                case "play_off": プレイ中 = false; if (gaze != null && !Speaking) gaze.SetGaze(0f, 0f); return;
                case "lean_in": Add("lean_in", 0.5f + 前のめりの秒 + 1f, sign); break;
                case "flinch": Add("flinch", びくっの秒, sign); if (motion != null) motion.Tilt(sign * 4f, 1f); break;
                case "worry": Add("worry", びくっの秒 * 1.2f, sign); if (motion != null) motion.Tilt(sign * 6f, 2.5f); break;
                case "cheer":
                    Add("cheer", 0.45f * Mathf.Max(1, 跳ねの回数), sign);
                    if (motion != null) motion.Nod(1f, 2);
                    SetEmotionFor("joy", 表情を戻すまでの秒);
                    break;
                case "relief": Add("relief", 0.5f, sign); if (motion != null) motion.Nod(0.8f, 1); break;
                case "slump":
                    Add("slump", 0.8f + しょんぼりの秒 + 1.2f, sign);
                    if (motion != null) motion.Tilt(sign * 4f, しょんぼりの秒);
                    SetEmotionFor("sorrow", しょんぼりの秒);
                    break;
                case "think":
                    if (motion != null) motion.Tilt(sign * 6f, 2f);
                    if (gaze != null && !Speaking) { gaze.SetGaze(-0.4f * sign, 0.6f); gazeLockUntil = now + 1.6f; }
                    break;
                default: return;
            }
        }

        void Add(string kind, float dur, float sign)
        {
            active.Add(new Fx { kind = kind, t0 = Time.time, dur = dur, sign = sign });
        }

        void SetEmotionFor(string tag, float seconds)
        {
            if (emotion == null) return;
            emotion.SetEmotion(tag);
            emotionResetAt = Time.time + Mathf.Max(0.5f, seconds);
        }

        static float Env(float t, float up, float hold, float down)
        {
            if (t < 0f) return 0f;
            if (t < up) { float x = t / Mathf.Max(0.01f, up); return x * x * (3f - 2f * x); }
            if (t < up + hold) return 1f;
            float y = (t - up - hold) / Mathf.Max(0.01f, down);
            if (y >= 1f) return 0f;
            y = 1f - y; return y * y * (3f - 2f * y);
        }

        void Update()
        {
            if (テストキー)
            {
                if (Input.GetKeyDown(KeyCode.Alpha1)) Play("lean_in");
                if (Input.GetKeyDown(KeyCode.Alpha2)) Play("flinch");
                if (Input.GetKeyDown(KeyCode.Alpha3)) Play("cheer");
                if (Input.GetKeyDown(KeyCode.Alpha4)) Play("slump");
                if (Input.GetKeyDown(KeyCode.Alpha5)) Play("think");
                if (Input.GetKeyDown(KeyCode.Alpha6)) Play(プレイ中 ? "play_off" : "play_on");
            }

            float now = Time.time;

            // 表情を戻す(声の最中は受信側が決めるので触らない)
            if (emotionResetAt > 0f && now >= emotionResetAt)
            {
                emotionResetAt = -1f;
                if (!Speaking && emotion != null) emotion.SetEmotion(receiver != null ? receiver.neutralEmotion : "natural");
            }

            // プレイ中の視線: ゲーム画面を見て、ときどきカメラを見る
            if (プレイ中 && gaze != null && now >= nextGazeAt && now >= gazeLockUntil)
            {
                if (Speaking && 声の最中は視線を触らない) nextGazeAt = now + 0.8f;
                else
                {
                    if (UnityEngine.Random.value < 画面を見る割合)
                    {
                        var j = new Vector2(UnityEngine.Random.Range(-1f, 1f), UnityEngine.Random.Range(-1f, 1f)) * 視線のばらつき;
                        var v = ゲーム画面の向き + j;
                        gaze.SetGaze(Mathf.Clamp(v.x, -1f, 1f), Mathf.Clamp(v.y, -1f, 1f));
                    }
                    else gaze.SetGaze(0f, 0f);
                    nextGazeAt = now + UnityEngine.Random.Range(視線を変える間隔.x, 視線を変える間隔.y);
                }
            }
        }

        void LateUpdate()
        {
            if (motion == null || motion.bodyPivot == null) return;
            float now = Time.time;
            float y = 0f, rz = 0f;
            for (int i = active.Count - 1; i >= 0; i--)
            {
                var f = active[i]; float t = now - f.t0;
                if (t >= f.dur) { active.RemoveAt(i); continue; }
                switch (f.kind)
                {
                    case "lean_in": y -= 前のめりの量 * Env(t, 0.5f, 前のめりの秒, 1f); break;
                    case "flinch": { float s = Mathf.Sin(Mathf.PI * t / f.dur); y += びくっの高さ * s; rz += f.sign * 2f * s; break; }
                    case "worry": { float s = Mathf.Sin(Mathf.PI * t / f.dur); y += びくっの高さ * 0.5f * s; rz += f.sign * 1.5f * s; y -= 前のめりの量 * 0.5f * Env(t, 0.3f, f.dur, 0.5f); break; }
                    case "cheer": y += 跳ねの高さ * Mathf.Abs(Mathf.Sin(Mathf.PI * t / 0.45f)); break;
                    case "relief": y += 跳ねの高さ * 0.5f * Mathf.Sin(Mathf.PI * t / f.dur); break;
                    case "slump": y -= しょんぼりの量 * Env(t, 0.8f, しょんぼりの秒, 1.2f); break;
                }
            }
            // Motion が今フレームに決めた位置の上に、反応ぶんを足す(Motion が無効で位置を触らないときは、前に足した分を引いてから足す)
            var tr = motion.bodyPivot;
            var pos = tr.localPosition;
            if (wrote && (pos - lastWritten).sqrMagnitude < 1e-10f) pos.y -= lastY;
            pos.y += y; tr.localPosition = pos;
            lastWritten = pos; lastY = y; wrote = true;
            if (Mathf.Abs(rz) > 0.0001f) tr.localRotation = tr.localRotation * Quaternion.Euler(0f, 0f, rz);
        }
        float lastY;
    }
}
