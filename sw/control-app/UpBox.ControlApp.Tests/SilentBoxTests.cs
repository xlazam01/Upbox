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

        box.Swallows = c => box.Silent |= c == ":30#"; // not before: the app could notice the loss first and send no stop (#500)
        rig.Click(Texts.StopAll);
        Assert.Equal(Texts.StopSending, rig.Shell.Notice);
        rig.Shell.Theme = Theme.Light; // something else works meanwhile
        await Rig.Until(() => rig.Shell.Notice != Texts.StopSending, "the result of the stop");
        Assert.StartsWith("The stop is not confirmed.", rig.Shell.Notice);
        Assert.True(rig.Shell.IsNoticeBad);

        await Rig.Until(() => rig.Shell.Connection.StartsWith(Texts.Lost), "the loss");
        Assert.Equal("Garden rig", rig.Shell.BoxName);
        Assert.Equal("", rig.Shell.Power); // no old value as if it were live
        Assert.Single(box.Received, ":30#"); // not repeated (HS-07)

        box.Silent = false;
        await Rig.Until(() => rig.Shell.IsConnected, "connected again");
        watch.AssertNoPause();
    }

    /// <summary>
    /// Asks the UI thread for a sign of life every 20 ms and keeps the longest wait. It has a thread of its own and the
    /// time is taken on the UI thread, so that a thread pool without a free thread does not look like a frozen window.
    /// </summary>
    private sealed class Responsiveness : IDisposable
    {
        private readonly Dispatcher ui = Dispatcher.UIThread;
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private readonly ManualResetEventSlim stop = new();
        private readonly Thread thread;
        private long longest, longestAt;

        public Responsiveness()
        {
            thread = new Thread(Ask) { IsBackground = true };
            thread.Start();
        }

        public void AssertNoPause()
        {
            long ms = Interlocked.Read(ref longest);
            Assert.True(ms <= LongestPauseMs, "the UI thread did not answer for " + ms + " ms, " + Interlocked.Read(ref longestAt) + " ms after the start");
        }

        public void Dispose()
        {
            stop.Set();
            thread.Join();
        }

        private void Ask()
        {
            while (!stop.Wait(20))
            {
                long asked = clock.ElapsedMilliseconds;
                ui.Post(() =>
                {
                    long waited = clock.ElapsedMilliseconds - asked;
                    if (waited <= Interlocked.Read(ref longest)) return;
                    Interlocked.Exchange(ref longest, waited);
                    Interlocked.Exchange(ref longestAt, asked);
                }, DispatcherPriority.Input);
            }
        }
    }
}
