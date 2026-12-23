// SPDX-License-Identifier: MIT

using System.Collections.Concurrent;
using System.Runtime.ExceptionServices;

namespace UpBox.Protocol;

/// <summary>
/// Runs every call of another link on a thread of its own and gives up when one does not return. A driver can
/// block in open, write or close for as long as it likes, for example when a box is unplugged at the wrong moment.
/// </summary>
internal sealed class BoundedLink(ILink inner, int openLimitMs = 5000, int callLimitMs = 1000) : ILink
{
    private sealed class Call(Action run)
    {
        public readonly Action Run = run;
        public readonly ManualResetEventSlim Done = new();
        public ExceptionDispatchInfo? Error;
    }

    // Ports with a call that never came back. Without this, every new attempt would leave one more thread behind.
    private static readonly ConcurrentDictionary<string, BoundedLink> Stuck = new(StringComparer.OrdinalIgnoreCase);

    private readonly BlockingCollection<Call> calls = new();
    private readonly object gate = new();
    private Thread? thread;
    private bool finished;
    private bool disposed;

    public string Name => inner.Name;

    public void Open()
    {
        if (Stuck.ContainsKey(Name)) throw Blocked();
        thread = new Thread(Work) { IsBackground = true, Name = "UpBox link " + Name };
        thread.Start();
        Run(inner.Open, openLimitMs);
    }

    public void Write(byte[] data) => Run(() => inner.Write(data), callLimitMs);

    public int Read(byte[] buffer, int timeoutMs)
    {
        // A read that comes back after we gave up must not write into the caller's buffer.
        byte[] own = new byte[buffer.Length];
        int n = 0;
        Run(() => n = inner.Read(own, timeoutMs), timeoutMs + callLimitMs);
        Array.Copy(own, buffer, n);
        return n;
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        calls.CompleteAdding();
        if (thread == null) inner.Dispose();
        else if (!thread.Join(callLimitMs)) MarkStuck();
    }

    private void Run(Action action, int limitMs)
    {
        if (disposed || thread == null) throw new LinkException(LinkFault.Broken, Name + " is not open.");
        if (calls.IsAddingCompleted) throw Blocked();
        var call = new Call(action);
        calls.Add(call);
        if (!call.Done.Wait(limitMs))
        {
            MarkStuck();
            calls.CompleteAdding();
            throw Blocked();
        }

        call.Error?.Throw();
    }

    private void Work()
    {
        foreach (Call call in calls.GetConsumingEnumerable())
        {
            try { call.Run(); }
            catch (Exception e) { call.Error = ExceptionDispatchInfo.Capture(e); }
            call.Done.Set();
        }

        try { inner.Dispose(); }
        catch (Exception) { /* it is gone either way */ }
        lock (gate)
        {
            finished = true;
            if (Stuck.TryGetValue(Name, out BoundedLink? stuck) && stuck == this) Stuck.TryRemove(Name, out _);
        }
    }

    private void MarkStuck()
    {
        lock (gate)
        {
            if (!finished) Stuck[Name] = this;
        }
    }

    private LinkException Blocked() =>
        new(LinkFault.Blocked, Name + " does not respond. Unplug the box and plug it in again.");
}
