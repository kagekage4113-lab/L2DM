// Python(アマデウス)から、声・感情・視線・字幕を受け取って、オペねこに反映する。
// 通信のしかたは3D版の VoiceReceiver と同じ(ポート番号 / ヘッダJSON + WAV)なので、Python側は何も変えなくてよい。
//   ヘッダ: index(順番) / emoTag(感情) / gaze_target(視線) / text(字幕) / gesture(頷きなど)
//   index -100 = 会話リセット / -50 = 字幕を消す / -200 = ジェスチャーだけ
// 注意: 3D版の VoiceReceiver と同じポートは同時に使えない。どちらかを止めるか、下の「ポート番号」を変える。
using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using UnityEngine;

namespace Openeko
{
    [Serializable]
    public class OpenekoVoiceHeader
    {
        public int index;
        public string emoTag;
        public string gaze_target;
        public string text;
        public string gesture;
    }

    public class OpenekoVoiceReceiver : MonoBehaviour
    {
        [Header("通信")]
        public int port = 50007;                            // Python側の UNITY_PORT と同じ数字にする

        [Header("つなぐ相手(空なら自動で探す)")]
        public AudioSource audioSource;
        public OpenekoEmotion emotion;
        public OpenekoGaze gaze;
        public OpenekoMotion motion;
        public OpenekoSubtitle subtitle;
        public OpenekoPlayReact playReact;                  // ゲームの出来事への反応(前のめり・びくっ…)。Add Play React で付く

        [Header("字幕")]
        public bool removeSpeakerName = true;               // 「霊夢:」のような先頭の名前を消して表示する

        [Header("しずかになったとき")]
        public float gazeResetSeconds = 0.5f;               // 声が止んでから、視線を正面に戻すまでの秒数
        public float emotionResetSeconds = 1.5f;            // 声が止んでから、感情をふつうに戻すまでの秒数
        public string neutralEmotion = "natural";

        [Header("ジェスチャー")]
        public float gestureTiltDeg = 8f;                   // 「tilt」で首をかしげる角度
        public float gestureNodStrength = 1f;               // 「nod」で頷く強さ

        [Header("状態(見るだけ)")]
        [NonSerialized] public int waitingChunks;
        [NonSerialized] public string lastEmotion = "";

        class Packet
        {
            public string emoTag, gaze, text, gesture;
            public AudioClip clip;
        }
        class Raw { public OpenekoVoiceHeader h; public byte[] audio; }

        readonly ConcurrentQueue<Raw> inbox = new ConcurrentQueue<Raw>();
        readonly SortedList<int, Packet> buffer = new SortedList<int, Packet>();
        int nextIndex = 0;
        float silence = 0f;
        bool faceReset = true, gazeResetDone = true;
        TcpListener listener;
        Thread thread;
        volatile bool running;

        void Start()
        {
            if (audioSource == null) audioSource = GetComponent<AudioSource>();
            if (audioSource == null) audioSource = FindObjectOfType<AudioSource>();
            if (emotion == null) emotion = FindObjectOfType<OpenekoEmotion>();
            if (gaze == null) gaze = FindObjectOfType<OpenekoGaze>();
            if (motion == null) motion = FindObjectOfType<OpenekoMotion>();
            if (subtitle == null) subtitle = FindObjectOfType<OpenekoSubtitle>();
            if (playReact == null) playReact = FindObjectOfType<OpenekoPlayReact>();
            Application.runInBackground = true;             // Unityの窓を触っていなくても受信を続ける
            running = true;
            thread = new Thread(Listen) { IsBackground = true };
            thread.Start();
        }

        void OnDestroy()
        {
            running = false;
            try { listener?.Stop(); } catch { }
        }

        // ---------- 受信(別スレッド) ----------
        void Listen()
        {
            try
            {
                listener = new TcpListener(IPAddress.Any, port);
                listener.Start();
                Debug.Log("Openeko: ポート " + port + " で声を待っています。");
            }
            catch (Exception e)
            {
                Debug.LogError("Openeko: ポート " + port + " を開けません(3D版のVoiceReceiverが動いていませんか?): " + e.Message);
                return;
            }
            while (running)
            {
                try
                {
                    var client = listener.AcceptTcpClient();
                    new Thread(() => Handle(client)) { IsBackground = true }.Start();
                }
                catch (Exception e) { if (running) Debug.LogError("Openeko: 受信待ちのエラー: " + e.Message); }
            }
        }

        static void ReadExact(NetworkStream s, byte[] buf, int size)
        {
            int off = 0;
            while (off < size)
            {
                int r = s.Read(buf, off, size - off);
                if (r == 0) throw new IOException("接続が途中で切れました");
                off += r;
            }
        }

        static int ReadInt(NetworkStream s)
        {
            var b = new byte[4]; ReadExact(s, b, 4);
            return (b[0] << 24) | (b[1] << 16) | (b[2] << 8) | b[3];     // ネットワーク順(ビッグエンディアン)
        }

        void Handle(TcpClient client)
        {
            try
            {
                using (client)
                using (var s = client.GetStream())
                {
                    int hs = ReadInt(s);
                    var hb = new byte[hs]; ReadExact(s, hb, hs);
                    var h = JsonUtility.FromJson<OpenekoVoiceHeader>(System.Text.Encoding.UTF8.GetString(hb));
                    int asz = ReadInt(s);
                    var audio = new byte[Mathf.Max(0, asz)]; ReadExact(s, audio, audio.Length);
                    inbox.Enqueue(new Raw { h = h, audio = audio });
                }
            }
            catch (Exception e) { Debug.LogError("Openeko: パケット処理のエラー: " + e.Message); }
        }

        // ---------- 反映(メインスレッド) ----------
        void Update()
        {
            while (inbox.TryDequeue(out var raw)) Receive(raw);

            waitingChunks = buffer.Count;
            if (audioSource == null) return;

            if (buffer.TryGetValue(nextIndex, out var p))
            {
                if (p.clip != null && audioSource.isPlaying) return;      // 前の声が終わるのを待つ
                buffer.Remove(nextIndex);
                nextIndex++;
                Present(p);
            }

            if (!audioSource.isPlaying && buffer.Count == 0)
            {
                silence += Time.deltaTime;
                if (!gazeResetDone && silence >= gazeResetSeconds)
                {
                    if (gaze != null) gaze.SetGazeByName("camera");
                    gazeResetDone = true;
                }
                if (!faceReset && silence >= emotionResetSeconds)
                {
                    if (emotion != null) emotion.SetEmotion(neutralEmotion);
                    lastEmotion = neutralEmotion;
                    faceReset = true;
                }
            }
        }

        void Receive(Raw r)
        {
            var h = r.h;
            if (h == null) return;
            if (h.index == -200) { PlayGesture(h.emoTag); return; }       // ジェスチャーだけ

            if (h.index < 0)
            {
                if (h.index == -100)
                {
                    nextIndex = 0; buffer.Clear();
                    if (audioSource != null && audioSource.isPlaying) audioSource.Stop();
                    SetSubtitle("");
                }
                else if (h.index == -50) SetSubtitle("");
                if (gaze != null && !string.IsNullOrEmpty(h.gaze_target)) gaze.SetGazeByName(h.gaze_target);
                if (emotion != null && !string.IsNullOrEmpty(h.emoTag)) { emotion.SetEmotion(h.emoTag); lastEmotion = h.emoTag; }
                return;
            }

            var p = new Packet { emoTag = h.emoTag, gaze = h.gaze_target, text = h.text, gesture = h.gesture };
            if (r.audio != null && r.audio.Length >= 44) p.clip = WavToClip(r.audio, "chunk_" + h.index);
            buffer[h.index] = p;
        }

        void Present(Packet p)
        {
            SetSubtitle(p.text);
            if (gaze != null && !string.IsNullOrEmpty(p.gaze)) gaze.SetGazeByName(p.gaze);
            if (emotion != null && !string.IsNullOrEmpty(p.emoTag)) { emotion.SetEmotion(p.emoTag); lastEmotion = p.emoTag; }
            if (!string.IsNullOrEmpty(p.gesture)) PlayGesture(p.gesture);
            silence = 0f; faceReset = false; gazeResetDone = false;
            if (p.clip != null) { audioSource.clip = p.clip; audioSource.Play(); }
        }

        void SetSubtitle(string t)
        {
            if (subtitle == null) return;
            if (removeSpeakerName && !string.IsNullOrEmpty(t))
            {
                int i = t.IndexOfAny(new[] { ':', '：' });
                if (i > 0 && i <= 8) t = t.Substring(i + 1).TrimStart();
            }
            subtitle.SetLine(t);
        }

        // ---------- ジェスチャー ----------
        public void PlayGesture(string name)
        {
            if (string.IsNullOrEmpty(name)) return;
            if (playReact != null) playReact.Play(name);        // lean_in / flinch / worry / cheer / relief / slump / think / play_on / play_off
            if (motion == null) return;
            switch (name.Trim().ToLowerInvariant())
            {
                case "nod": motion.Nod(gestureNodStrength, 1); break;
                case "nod2": case "nodnod": motion.Nod(gestureNodStrength, 2); break;
                case "tilt": case "tilt_l": motion.Tilt(gestureTiltDeg, 2.5f); break;
                case "tilt_r": motion.Tilt(-gestureTiltDeg, 2.5f); break;
                case "shake": StartCoroutine(Shake()); break;
            }
        }

        IEnumerator Shake()
        {
            float d = gestureTiltDeg * 0.8f;
            for (int i = 0; i < 4; i++)
            {
                motion.Tilt(i % 2 == 0 ? d : -d, 0.3f);
                yield return new WaitForSeconds(0.28f);
            }
        }

        // ---------- WAV → AudioClip (16bit PCM。chunkを順に読むので44バイト固定ではない) ----------
        static AudioClip WavToClip(byte[] w, string name)
        {
            try
            {
                int ch = 1, rate = 44100, bits = 16, dataPos = -1, dataLen = 0;
                int pos = 12;
                while (pos + 8 <= w.Length)
                {
                    string id = System.Text.Encoding.ASCII.GetString(w, pos, 4);
                    int len = BitConverter.ToInt32(w, pos + 4);
                    if (id == "fmt ")
                    {
                        ch = BitConverter.ToUInt16(w, pos + 10);
                        rate = BitConverter.ToInt32(w, pos + 12);
                        bits = BitConverter.ToUInt16(w, pos + 22);
                    }
                    else if (id == "data")
                    {
                        dataPos = pos + 8;
                        dataLen = (len <= 0 || dataPos + len > w.Length) ? w.Length - dataPos : len;   // ストリーム出力は長さが不正なことがある
                        break;
                    }
                    pos += 8 + len + (len & 1);
                }
                if (dataPos < 0 || bits != 16 || ch < 1) { Debug.LogError("Openeko: 対応していないWAVです(16bit PCMのみ)"); return null; }
                int n = dataLen / 2;
                var f = new float[n];
                for (int i = 0; i < n; i++) f[i] = BitConverter.ToInt16(w, dataPos + i * 2) / 32768f;
                var clip = AudioClip.Create(name, n / ch, ch, rate, false);
                clip.SetData(f, 0);
                return clip;
            }
            catch (Exception e) { Debug.LogError("Openeko: WAVの読み込みに失敗: " + e.Message); return null; }
        }
    }
}
