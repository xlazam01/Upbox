// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// A box on 127.0.0.1 that says what the test wants, or nothing at all. It answers on a thread of its own: the app waits
/// 1 s for an answer, and on a busy PC a thread of the pool can come later than that (#494).
/// </summary>
public sealed class ScriptedBox : IDisposable
{
    private readonly TcpListener listener = new(IPAddress.Loopback, 0);
    private readonly ConcurrentQueue<string> received = new();
    private volatile Socket? connected;

    public ScriptedBox()
    {
        listener.Start();
        Address = "tcp://127.0.0.1:" + ((IPEndPoint)listener.LocalEndpoint).Port;
        new Thread(Serve) { IsBackground = true, Name = "Scripted box" }.Start();
    }

    public string Address { get; }

    /// <summary>The connection stays open but nothing is answered.</summary>
    public volatile bool Silent;

    /// <summary>True for a command that gets no answer.</summary>
    public volatile Func<string, bool> Swallows = _ => false;

    /// <summary>
    /// So many ms go by before the answer to this command. It is the one from before that time, and all commands after it
    /// wait too, as in a box that is busy. The app waits 1 s for most answers.
    /// </summary>
    public volatile Func<string, int> Delays = _ => 0;

    /// <summary>True for a command that is refused because the box has restarted.</summary>
    public volatile Func<string, bool> Forgets = _ => false;

    /// <summary>True for a command at which the cable is pulled.</summary>
    public volatile Func<string, bool> HangsUp = _ => false;

    public string[] Received => [.. received];

    /// <summary>Answers without their <c>#</c>. A missing one is <c>ERR,10</c>. A setting that is set with <c>OK</c> keeps its value.</summary>
    public ConcurrentDictionary<string, string> Answers { get; } = new()
    {
        [":25#"] = "OK", [":32#"] = "UPBOX,BASE1,FW0.1.0,1,51AB00000002,0", [":33#"] = "S,1,0,1,0", [":51,box.name#"] = "Garden rig",
    };

    /// <summary>Pulls the cable now, also while the app waits for an answer. The next connection works again.</summary>
    public void HangUp()
    {
        try { connected?.Shutdown(SocketShutdown.Both); }
        catch (Exception e) when (e is SocketException or ObjectDisposedException) { } // the app was faster
    }

    public void Dispose() => listener.Dispose();

    private void Serve()
    {
        try
        {
            while (true)
            {
                using TcpClient client = listener.AcceptTcpClient();
                connected = client.Client;
                try { Answer(client.GetStream()); }
                catch (IOException) { } // the app hung up
            }
        }
        catch (Exception e) when (e is SocketException or InvalidOperationException) { } // the end of the test
    }

    private void Answer(NetworkStream stream)
    {
        var command = new StringBuilder();
        var one = new byte[1];
        while (stream.Read(one) == 1)
        {
            command.Append((char)one[0]);
            if (one[0] != '#') continue;
            string text = command.ToString();
            command.Clear();
            received.Enqueue(text);
            if (HangsUp(text)) return;
            if (text.StartsWith(":52,", StringComparison.Ordinal) && !Forgets(text) && Answers.GetValueOrDefault(text) == "OK")
            {
                string[] parts = text.TrimEnd('#').Split(',', 3);
                Answers[":51," + parts[1] + "#"] = parts[2];
            }

            if (Silent || Swallows(text)) continue;
            string answer = (Forgets(text) ? "ERR,16" : Answers.GetValueOrDefault(text, "ERR,10")) + "#";
            if (Delays(text) is > 0 and var delay) Thread.Sleep(delay);
            stream.Write(Encoding.ASCII.GetBytes(answer));
        }
    }
}
