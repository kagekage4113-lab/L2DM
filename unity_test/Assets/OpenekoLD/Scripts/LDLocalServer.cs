// このパソコンの中だけで使う、小さな Web サーバー(LDCameraLink・LDTalk 用)。
//   127.0.0.1 だけで待つので、ほかの機械からはつながらない。ほかのサイトのページから勝手に呼ばれないように、Host と Origin も確かめる。
//   配る物は1つのフォルダの中のファイルだけ。命令の中身は、使う側(Answer)が決める。
//   LocalPages を入れると、このパソコンの中で開いているほかのページ(http://localhost:5173 など)と、ページではないプログラムからも受ける。外のサイトは、どちらでも断る。
using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

namespace Openeko
{
    public sealed class LDLocalServer : IDisposable
    {
        /// <summary>道筋と本文を受け取り、返す JSON を返す。null なら「無い」。別のスレッドから呼ばれる。post: 画面から送られた物か。</summary>
        public Func<bool, string, string, string> Answer;
        public int Port { get; private set; }
        public string Error { get; private set; } = "";
        /// <summary>1回に受け取る大きさの上限(声を受ける LDTalk だけが大きくする)。</summary>
        public int MaxBody = 65536;
        /// <summary>このパソコンの中のほかのページ(番号違い)と、Origin を付けないプログラムからも受ける。</summary>
        public bool LocalPages;
        readonly string root; TcpListener listener; volatile bool running; readonly List<TcpClient> clients = new List<TcpClient>();
        const int MaxHead = 16384, MaxClients = 32;

        static readonly Dictionary<string, string> Types = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            { ".html", "text/html; charset=utf-8" }, { ".js", "text/javascript; charset=utf-8" }, { ".cjs", "text/javascript; charset=utf-8" }, { ".css", "text/css; charset=utf-8" }, { ".wasm", "application/wasm" },
            { ".task", "application/octet-stream" }, { ".json", "application/json; charset=utf-8" }, { ".png", "image/png" }, { ".svg", "image/svg+xml" }, { ".md", "text/plain; charset=utf-8" }, { "", "text/plain; charset=utf-8" }, { ".txt", "text/plain; charset=utf-8" }
        };

        /// <summary>folder: 配るフォルダ。null なら、ファイルは配らない。</summary>
        public LDLocalServer(string folder) { if (folder == null) return; root = Path.GetFullPath(folder); if (!root.EndsWith(Path.DirectorySeparatorChar.ToString())) root += Path.DirectorySeparatorChar; }

        /// <summary>port から順に、空いている番号で待ち始める。</summary>
        public bool Start(int port, int tries = 10)
        {
            for (int i = 0; i < tries; i++)
            {
                // Windows で、ほかのプログラムが使っている番号に重ねて待たないようにする
                try { var l = new TcpListener(IPAddress.Loopback, port + i); l.ExclusiveAddressUse = true; l.Start(); listener = l; Port = port + i; break; } catch (SocketException e) { Error = e.Message; }
            }
            if (listener == null) return false; Error = ""; running = true; new Thread(Loop) { IsBackground = true, Name = "LD カメラ" }.Start(); return true;
        }

        public void Dispose()
        {
            running = false; try { if (listener != null) listener.Stop(); } catch { }
            lock (clients) { foreach (var c in clients) try { c.Close(); } catch { } clients.Clear(); }
        }

        void Loop()
        {
            while (running)
            {
                TcpClient c; try { c = listener.AcceptTcpClient(); } catch { if (!running) return; Thread.Sleep(50); continue; }
                bool full; lock (clients) { full = clients.Count >= MaxClients; if (!full) clients.Add(c); } if (full) { c.Close(); continue; }
                new Thread(() => { try { Serve(c); } catch { } finally { lock (clients) clients.Remove(c); try { c.Close(); } catch { } } }) { IsBackground = true, Name = "LD カメラ" }.Start();
            }
        }

        void Serve(TcpClient c)
        {
            c.NoDelay = true; c.ReceiveTimeout = 30000; c.SendTimeout = 10000; var s = new BufferedStream(c.GetStream(), 8192); var net = c.GetStream();
            while (running)
            {
                var head = ReadHead(s); if (head == null) return; var lines = head.Split(new[] { "\r\n" }, StringSplitOptions.None); var first = lines[0].Split(' '); if (first.Length < 3) return;
                var h = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase); for (int i = 1; i < lines.Length; i++) { int k = lines[i].IndexOf(':'); if (k > 0) h[lines[i].Substring(0, k).Trim()] = lines[i].Substring(k + 1).Trim(); }
                int size = 0; string v; if (h.TryGetValue("Content-Length", out v) && (!int.TryParse(v, out size) || size < 0 || size > MaxBody)) { Send(net, 413, "text/plain", new byte[0], false); return; }
                if (h.ContainsKey("Transfer-Encoding")) { Send(net, 411, "text/plain", new byte[0], false); return; }
                var body = new byte[size]; for (int got = 0; got < size;) { int r = s.Read(body, got, size - got); if (r <= 0) return; got += r; }
                bool keep = !(h.TryGetValue("Connection", out v) && v.IndexOf("close", StringComparison.OrdinalIgnoreCase) >= 0);
                Handle(net, first[0], first[1], h, Encoding.UTF8.GetString(body), keep); if (!keep) return;
            }
        }

        static string ReadHead(Stream s)
        {
            var b = new List<byte>(512); int m = 0;
            while (true)
            {
                int x = s.ReadByte(); if (x < 0) return null; b.Add((byte)x); m = x == (m % 2 == 0 ? '\r' : '\n') ? m + 1 : x == '\r' ? 1 : 0;
                if (m == 4) return Encoding.ASCII.GetString(b.ToArray(), 0, b.Count - 4); if (b.Count > MaxHead) return null;
            }
        }

        void Handle(Stream o, string method, string target, Dictionary<string, string> h, string body, bool keep)
        {
            string host, origin; h.TryGetValue("Host", out host); h.TryGetValue("Origin", out origin); string a = "127.0.0.1:" + Port, b = "localhost:" + Port; var none = new byte[0];
            bool page = LocalPages && origin != null && Near(origin); string from = page ? origin : null;
            if (host != a && host != b || (origin != null && origin != "http://" + host && !page)) { Send(o, 403, "text/plain", none, keep); return; }
            if (page && method == "OPTIONS") { Send(o, 204, "text/plain", none, keep, from); return; }
            int q = target.IndexOf('?'); string path = q < 0 ? target : target.Substring(0, q); bool post = method == "POST"; string type;
            if (post && (origin == null && !LocalPages || !h.TryGetValue("Content-Type", out type) || !type.StartsWith("application/json", StringComparison.OrdinalIgnoreCase))) { Send(o, 403, "text/plain", none, keep); return; }
            if (!post && method != "GET") { Send(o, 405, "text/plain", none, keep); return; }
            string json = null; try { if (Answer != null) json = Answer(post, path, body); } catch { json = null; }
            if (json != null) { Send(o, 200, Types[".json"], Encoding.UTF8.GetBytes(json), keep, from); return; }
            if (post || root == null) { Send(o, 404, "text/plain", none, keep); return; }
            string f; try { f = Path.GetFullPath(Path.Combine(root, Uri.UnescapeDataString(path).TrimStart('/').Replace('/', Path.DirectorySeparatorChar))); } catch { Send(o, 400, "text/plain", none, keep); return; }
            if (path == "/") f = root + "index.html"; if (!f.StartsWith(root, StringComparison.Ordinal) || f.EndsWith(".meta") || !File.Exists(f)) { Send(o, 404, "text/plain", none, keep); return; }
            string t; if (!Types.TryGetValue(Path.GetExtension(f), out t)) t = "application/octet-stream"; Send(o, 200, t, File.ReadAllBytes(f), keep);
        }

        // このパソコンの中のページか(http://localhost:番号・http://127.0.0.1:番号)
        static bool Near(string origin) { Uri u; return Uri.TryCreate(origin, UriKind.Absolute, out u) && (u.Scheme == "http" || u.Scheme == "https") && (u.Host == "localhost" || u.Host == "127.0.0.1" || u.Host == "[::1]") && u.PathAndQuery == "/" && origin.IndexOf('@') < 0; }

        static void Send(Stream o, int code, string type, byte[] body, bool keep, string page = null)
        {
            string word = code == 200 ? "OK" : code == 204 ? "No Content" : code == 404 ? "Not Found" : code == 403 ? "Forbidden" : "Error";
            // ページは、このサーバーの物だけを読み、外へは何も送れないようにする
            var head = Encoding.ASCII.GetBytes("HTTP/1.1 " + code + " " + word + "\r\nContent-Type: " + type + "\r\nContent-Length: " + body.Length + "\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n" +
                (page == null ? "" : "Access-Control-Allow-Origin: " + page + "\r\nVary: Origin\r\nAccess-Control-Allow-Methods: GET, POST\r\nAccess-Control-Allow-Headers: Content-Type\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Max-Age: 600\r\n") + "Referrer-Policy: no-referrer\r\n" +
                "Content-Security-Policy: default-src 'self' blob:; script-src 'self' blob: 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data:; img-src 'self' blob: data:; worker-src 'self' blob:; frame-ancestors 'none'\r\nConnection: " + (keep ? "keep-alive" : "close") + "\r\n\r\n");
            var all = new byte[head.Length + body.Length]; Buffer.BlockCopy(head, 0, all, 0, head.Length); Buffer.BlockCopy(body, 0, all, head.Length, body.Length); o.Write(all, 0, all.Length); o.Flush();
        }
    }
}
