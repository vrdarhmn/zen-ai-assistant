using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;

namespace Zen
{
    /// <summary>
    /// The connection to Zen's Python core (bridge.py) on this laptop.
    /// A background thread connects, reads one JSON message per line and
    /// queues it for the main thread; it reconnects by itself if the core restarts.
    /// </summary>
    public sealed class ZenLink : IDisposable
    {
        public const int DefaultPort = 47800;

        public readonly ConcurrentQueue<Dictionary<string, object>> Incoming =
            new ConcurrentQueue<Dictionary<string, object>>();

        public bool Connected => connected;
        public int Port { get; }

        readonly object writeLock = new object();
        readonly Thread thread;
        volatile bool running = true;
        volatile bool connected;
        TcpClient client;
        NetworkStream stream;

        public ZenLink(int port = 0)
        {
            Port = port > 0 ? port : PortFromEnvironment();
            thread = new Thread(Loop) { IsBackground = true, Name = "ZenLink" };
            thread.Start();
        }

        static int PortFromEnvironment()
        {
            var env = Environment.GetEnvironmentVariable("ZEN_BRIDGE_PORT");
            return int.TryParse(env, out int p) && p > 0 ? p : DefaultPort;
        }

        void Loop()
        {
            while (running)
            {
                try
                {
                    using (var c = new TcpClient())
                    {
                        c.NoDelay = true;
                        c.Connect("127.0.0.1", Port);
                        client = c;
                        stream = c.GetStream();
                        connected = true;
                        var reader = new StreamReader(stream, new UTF8Encoding(false));
                        string line;
                        while (running && (line = reader.ReadLine()) != null)
                        {
                            if (MiniJson.Parse(line) is Dictionary<string, object> msg)
                                Incoming.Enqueue(msg);
                        }
                    }
                }
                catch (Exception)
                {
                    // core not running yet, or it went away: try again shortly
                }
                connected = false;
                stream = null;
                client = null;
                if (running) Thread.Sleep(700);
            }
        }

        public void Send(string type, string text = null)
        {
            var msg = new Dictionary<string, object> { ["type"] = type };
            if (text != null) msg["text"] = text;
            SendRaw(MiniJson.Write(msg));
        }

        /// <summary>Send one message that is already JSON.</summary>
        public void SendRaw(string json)
        {
            var s = stream;
            if (s == null) return;
            byte[] bytes = Encoding.UTF8.GetBytes(json + "\n");
            try
            {
                lock (writeLock) s.Write(bytes, 0, bytes.Length);
            }
            catch (Exception)
            {
                // the reader thread notices the broken connection and reconnects
            }
        }

        public void Dispose()
        {
            running = false;
            try { client?.Close(); } catch (Exception) { }
        }
    }
}
