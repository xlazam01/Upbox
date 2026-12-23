// SPDX-License-Identifier: MIT

using System.Diagnostics;

namespace UpBox.Protocol;

/// <summary>
/// Reports ports that may be an UpBox as they come and go, by looking twice a second. It never opens one, so a
/// reported port can still belong to an OpenWheel or an AstroUniBoard.
/// </summary>
public sealed class BoxWatcher : IDisposable
{
    private readonly Func<IReadOnlyList<UsbPort>> list;
    private readonly TimeSpan pause;
    private readonly ManualResetEventSlim stop = new();
    private Thread? thread;
    private volatile IReadOnlyList<UsbPort> current = [];

    public BoxWatcher()
        : this(UsbPort.List, TimeSpan.FromMilliseconds(500))
    {
    }

    internal BoxWatcher(Func<IReadOnlyList<UsbPort>> list, TimeSpan pause)
    {
        this.list = list;
        this.pause = pause;
    }

    /// <summary>Raised on the watcher's thread, also for the ports that are there at the start.</summary>
    public event Action<UsbPort>? Appeared;

    /// <summary>Raised on the watcher's thread.</summary>
    public event Action<UsbPort>? Disappeared;

    /// <summary>The ports there now. Reading it never waits.</summary>
    public IReadOnlyList<UsbPort> Current => current;

    /// <summary>Starts watching. Subscribe first.</summary>
    public void Start()
    {
        if (thread != null) return;
        thread = new Thread(Watch) { IsBackground = true, Name = "UpBox USB watcher" };
        thread.Start();
    }

    /// <summary>Stops watching. Do not call it from an event handler.</summary>
    public void Dispose()
    {
        stop.Set();
        thread?.Join();
    }

    private void Watch()
    {
        do
        {
            IReadOnlyList<UsbPort> before = current, now;
            try { now = list().Where(p => p.MayBeUpBox).ToList(); }
            catch (Exception e)
            {
                Trace.TraceWarning("UpBox: the USB ports were not listed: " + e.Message);
                continue; // no list is not an empty list
            }

            current = now;
            foreach (UsbPort port in before.Except(now)) Handlers.Raise(Disappeared, port);
            foreach (UsbPort port in now.Except(before)) Handlers.Raise(Appeared, port);
        }
        while (!stop.Wait(pause));
    }
}
