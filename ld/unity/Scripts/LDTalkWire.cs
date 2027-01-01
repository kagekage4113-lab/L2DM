// 前からの VoiceReceiver(3D版・OpenekoVoiceReceiver)と同じ形で、声を受ける口(LDTalk 用)。今までの Python を変えずに、そのままつなげる。
//   1回のつなぎで1つ: 4バイトの長さ + 文字(JSON) + 4バイトの長さ + WAV。長さは、上の桁から並べる。
//   JSON: index(順番) / emoTag(感情) / gaze_target(視線) / text(字幕) / gesture(身ぶり)。index -100 = 会話をやり直す、-50 = 字幕を消す、-200 = 身ぶりだけ
using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

namespace Openeko
{
    public sealed class LDTalkWire : IDisposable
    {
        /// <summary>文字(JSON)と WAV を受け取る。別のスレッドから呼ばれる。</summary>
        public Action<string, byte[]> Got;
        public int Port { get; private set; } public string Error { get; private set; } = "";
        const int MaxText = 1 << 20, MaxVoice = 64 << 20, MaxClients = 16; TcpListener listener; volatile bool running; int clients;

        /// <summary>待ち始める。others が false なら、このパソコンの中からだけ受ける。</summary>
        public bool Start(int port, bool others)
        {
            try { var l = new TcpListener(others ? IPAddress.Any : IPAddress.Loopback, port); l.ExclusiveAddressUse = true; l.Start(); listener = l; Port = port; } catch (SocketException e) { Error = e.Message; return false; }
            running = true; new Thread(Loop) { IsBackground = true, Name = "LD 会話" }.Start(); return true;
        }
        public void Dispose() { running = false; try { if (listener != null) listener.Stop(); } catch { } }

        void Loop()
        {
            while (running)
            {
                TcpClient c; try { c = listener.AcceptTcpClient(); } catch { if (!running) return; Thread.Sleep(50); continue; }
                if (Interlocked.Increment(ref clients) > MaxClients) { Interlocked.Decrement(ref clients); c.Close(); continue; }
                new Thread(() => { try { Serve(c); } catch { } finally { Interlocked.Decrement(ref clients); try { c.Close(); } catch { } } }) { IsBackground = true, Name = "LD 会話" }.Start();
            }
        }
        void Serve(TcpClient c)
        {
            c.ReceiveTimeout = 20000; var s = c.GetStream(); int n = Size(s, MaxText); if (n <= 0) return; string text = Encoding.UTF8.GetString(Read(s, n)); if (text.Length == 0 || text[0] != '{') return;
            int m = Size(s, MaxVoice); if (m < 0) return; var got = Got; if (got != null) got(text, m > 0 ? Read(s, m) : null);
        }
        // 決まりの形でない物(ブラウザなど)は、最初の4バイトがとても大きな数になるので、ここで断る
        static int Size(Stream s, int max) { var b = Read(s, 4); long n = (long)b[0] << 24 | (long)b[1] << 16 | (long)b[2] << 8 | b[3]; return n > max ? -1 : (int)n; }
        static byte[] Read(Stream s, int n) { var b = new byte[n]; for (int i = 0; i < n;) { int r = s.Read(b, i, n - i); if (r <= 0) throw new IOException(); i += r; } return b; }
    }
}
