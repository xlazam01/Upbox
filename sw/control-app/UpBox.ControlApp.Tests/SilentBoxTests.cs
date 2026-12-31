// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using Avalonia.Headless.XUnit;
using Avalonia.Threading;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// The window must never freeze, whatever the box does not do (#374). Two tests look at what the user reads, with the
/// usual time limits. The other two look for a frozen window. There the app waits <see cref="AnswerMs"/> for each
/// answer instead of 1 s: a UI thread that waits for the box stands still for that long, and one on a busy PC does not.
/// With the usual 1 s the two look the same: the first window of a test process alone takes the UI thread more than 0.1 s
/// of work, and 1 s when others want the processor too.
/// </summary>
public class SilentBoxTests
{
    private const int AnswerMs = 60_000;

    private const int LongestPauseMs = AnswerMs / 2;

    [AvaloniaFact]
    public async Task A_box_that_never_answers()
    {
        using var box = new ScriptedBox { Silent = true };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => rig.Shell.Connection.Contains("does not answer"), "the reason");
        Assert.StartsWith(Texts.Connecting, rig.Shell.Connection);
        Assert.True(rig.Shell.IsConnectionBad);
    }

    [AvaloniaFact]
    public async Task A_box_that_stops_answering()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name of the box");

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
    }

    [AvaloniaFact]
    public async Task The_window_does_not_wait_while_a_box_is_looked_for()
    {
        using var box = new ScriptedBox { Silent = true };
        await using var rig = new Rig(open: Patient);
        using var watch = new Responsiveness();

        rig.Link.Connect(BoxTarget.Simulator(box.Address));
        await Rig.Until(() => box.Received.Length == 1, "the first question"); // from now on the app waits for the answer
        for (int i = 0; i < 3; i++)
        {
            rig.Click(Texts.Disconnect);
            Assert.Equal(Texts.NoBoxChosen, rig.Shell.Connection);
            rig.Link.Connect(BoxTarget.Simulator(box.Address));
            Assert.Equal(Texts.Connecting, rig.Shell.Connection);
        }

        rig.Click(Texts.Disconnect);
        await watch.AssertNoPause();
        Assert.Single(box.Received); // it still waits, so all of this was during the wait
        EndTheWait(box);
    }

    [AvaloniaFact]
    public async Task The_window_does_not_wait_for_a_box_that_stops_answering()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(open: Patient);
        using var watch = new Responsiveness();
        rig.Link.Connect(BoxTarget.Simulator(box.Address));
        await rig.UntilConnected();
        await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name of the box");

        box.Swallows = c => box.Silent |= c == ":30#";
        rig.Click(Texts.StopAll);
        await Rig.Until(() => box.Silent, "the stop at the box"); // from now on the app waits for the answer
        rig.Shell.Theme = Theme.Light;
        foreach (Page page in rig.Shell.Pages)
        {
            rig.Shell.SelectedPage = page;
            rig.Window.UpdateLayout();
        }

        rig.Shell.SelectedPage = rig.Shell.Boxes;
        await watch.AssertNoPause();
        Assert.Equal(":30#", box.Received[^1]);
        Assert.Equal(Texts.StopSending, rig.Shell.Notice); // it still waits

        int before = box.Received.Length;
        box.HangUp();
        await Rig.Until(() => rig.Shell.Connection.StartsWith(Texts.Lost), "the loss");
        await Rig.Until(() => box.Received.Length > before, "the first question to the box that is back"); // and waits again
        rig.Click(Texts.Disconnect);
        await watch.AssertNoPause();
        Assert.Equal(before + 1, box.Received.Length);
        EndTheWait(box);
    }

    /// <summary>The real session, but it waits for so long that nothing else looks like it. It cannot open a serial port.</summary>
    private static BoxSession Patient(BoxTarget target)
    {
        var session = new BoxSession(target.Key, null, () => [], address => new BoundedLink(new TcpLink(address)), new(CommandMs: AnswerMs, SlowCommandMs: AnswerMs));
        session.Add(Polls.Status);
        return session;
    }

    /// <summary>Otherwise the end of the test would wait for the answer too: the port has to get free.</summary>
    private static void EndTheWait(ScriptedBox box)
    {
        box.HangsUp = _ => true; // for sessions that only start now
        box.HangUp();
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

        /// <summary>Also counts a pause that ends only now.</summary>
        public async Task AssertNoPause()
        {
            await ui.InvokeAsync(() => { }, DispatcherPriority.Background); // after all signs of life asked for so far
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
