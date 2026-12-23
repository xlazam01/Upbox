// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.Text;

namespace UpBox.Protocol.Tests;

/// <summary>A link without a box. The test says what comes back for each command, when, and what breaks.</summary>
public sealed class FakeLink(string name = "FAKE1") : ILink
{
    private readonly object gate = new();
    private readonly List<(long At, byte[] Data)> incoming = [];
    private readonly Stopwatch clock = Stopwatch.StartNew();
    private readonly ManualResetEventSlim unblocked = new();
    private readonly List<string> sent = [];
    private volatile bool unplugged;

    /// <summary>What the box does with a command; use <see cref="Send"/> in it to answer.</summary>
    public Action<string> OnCommand { get; set; } = _ => { };

    public LinkException? OpenError { get; set; }

    /// <summary>The call that never returns until <see cref="Unblock"/>: "open", "write", "read" or "close".</summary>
    public string? BlockedCall { get; set; }

    public bool IsOpen { get; private set; }

    public string Name => name;

    public string[] Sent
    {
        get { lock (gate) return [.. sent]; }
    }

    /// <summary>Bytes from the box, as they are, after a delay.</summary>
    public void Send(string text, int afterMs = 0)
    {
        lock (gate) incoming.Add((clock.ElapsedMilliseconds + afterMs, Encoding.GetEncoding(28591).GetBytes(text)));
    }

    public void Unplug() => unplugged = true;

    public void Unblock() => unblocked.Set();

    public void Open()
    {
        BlockIn("open");
        if (OpenError != null) throw OpenError;
        IsOpen = true;
    }

    public void Write(byte[] data)
    {
        BlockIn("write");
        ThrowIfGone();
        string command = Encoding.ASCII.GetString(data);
        lock (gate) sent.Add(command);
        OnCommand(command);
    }

    public int Read(byte[] buffer, int timeoutMs)
    {
        BlockIn("read");
        long end = clock.ElapsedMilliseconds + timeoutMs;
        while (true)
        {
            ThrowIfGone();
            lock (gate)
            {
                int i = incoming.FindIndex(x => x.At <= clock.ElapsedMilliseconds);
                if (i >= 0)
                {
                    byte[] data = incoming[i].Data;
                    incoming.RemoveAt(i);
                    data.CopyTo(buffer, 0);
                    return data.Length;
                }
            }

            if (clock.ElapsedMilliseconds >= end) return 0;
            Thread.Sleep(1);
        }
    }

    public void Dispose()
    {
        BlockIn("close");
        IsOpen = false;
    }

    private void BlockIn(string call)
    {
        if (BlockedCall == call) unblocked.Wait();
    }

    private void ThrowIfGone()
    {
        if (unplugged || !IsOpen) throw new LinkException(LinkFault.Broken, name + " is gone.");
    }
}
