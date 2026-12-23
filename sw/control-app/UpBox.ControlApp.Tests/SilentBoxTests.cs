// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using Avalonia.Headless.XUnit;
using Avalonia.Threading;

namespace UpBox.ControlApp.Tests;

/// <summary>The window must never freeze, whatever the box does not do (#374).</summary>
public class SilentBoxTests
{
    /// <summary>Far below what a wait for the box takes (1 s for one answer), and enough for a busy test runner.</summary>
    private const int LongestPauseMs = 500;

    [AvaloniaFact]
    public async Task A_box_that_never_answers()
    {
        using var box = new ScriptedBox { Silent = true };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        using var watch = new Responsiveness();

        await Rig.Until(() => rig.Shell.Connection.Contains("does not answer"), "the reason");
        Assert.StartsWith(Texts.Connecting, rig.Shell.Connection);
        Assert.True(rig.Shell.IsConnectionBad);

        // choose again and again while each session still waits for its answer
        for (int i = 0; i < 3; i++)
        {
            rig.Click(Texts.Disconnect);
            rig.Link.Connect(BoxTarget.Simulator(box.Address));
            await Task.Delay(300);
        }

        rig.Click(Texts.Disconnect);
        await Task.Delay(100);
        watch.AssertNoPause();
    }

    [AvaloniaFact]
    public async Task A_box_that_stops_answering()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name of the box");
        using var watch = new Responsiveness();

        box.Silent = true;
        rig.Click(Texts.StopAll);
        Assert.Equal(Texts.StopSending, rig.Shell.Notice);
        rig.Shell.Theme = Theme.Light; // something else works meanwhile
        await Rig.Until(() => rig.Shell.Notice != Texts.StopSending, "the result of the stop");
        Assert.StartsWith("The stop is not confirmed.", rig.Shell.Notice);
        Assert.True(rig.Shell.IsNoticeBad);

        await Rig.Until(() => rig.Shell.Connection.StartsWith(Texts.Lost), "the loss");
        Assert.Equal("Garden rig", rig.Shell.BoxName);
        Assert.Equal("", rig.Shell.Power); // no old value as if it were live
        Assert.True(box.Received.Count(c => c == ":30#") <= 1, "the stop was repeated (HS-07)");

        box.Silent = false;
        await Rig.Until(() => rig.Shell.IsConnected, "connected again", 20000);
        watch.AssertNoPause();
    }

    /// <summary>Asks the UI thread for a sign of life every 20 ms, from another thread, and keeps the longest wait.</summary>
    private sealed class Responsiveness : IDisposable
    {
        private readonly CancellationTokenSource stop = new();
        private readonly Task task;
        private long longest;

        public Responsiveness() => task = Task.Run(async () =>
        {
            while (!stop.IsCancellationRequested)
            {
                var asked = Stopwatch.StartNew();
                await Dispatcher.UIThread.InvokeAsync(() => { }, DispatcherPriority.Input);
                Interlocked.Exchange(ref longest, Math.Max(longest, asked.ElapsedMilliseconds));
                await Task.Delay(20);
            }
        });

        public void AssertNoPause() => Assert.InRange(Interlocked.Read(ref longest), 0, LongestPauseMs);

        public void Dispose() => stop.Cancel();
    }
}
