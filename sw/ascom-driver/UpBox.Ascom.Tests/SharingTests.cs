// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Runtime.CompilerServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>Several programs, each with a device object of its own, use one box through one connection (#361).</summary>
public sealed class SharingTests : IDisposable
{
    private const int PortFreeMs = 5000;

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly List<Switch> devices = [];
    private volatile FakeLink? link;
    private BoxSession.Timing timing = new(CommandMs: 300, RetryMs: 50, PollMs: 50);

    public SharingTests()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        fake.Answers[":61,2,1#"] = fake.Answers[":61,3,1#"] = "OK";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = "0";
        }
    }

    private string[] Switching => [.. fake.Sent.Where(c => c.StartsWith(":61", StringComparison.Ordinal))];

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private SharedBox NewProcess(int connectTimeoutMs = 10000) => new(_ =>
    {
        var session = new BoxSession(null, null, () => [Port], port =>
        {
            ILink opened = fake.Open(port);
            link = (FakeLink)opened;
            return opened;
        }, timing);
        session.Add(Polls.PowerOutputs);
        return session;
    }, new FakeChosenBox(), connectTimeoutMs);

    private ISwitchV3 Program(SharedBox shared)
    {
        devices.Add(new Switch(shared));
        return devices.Last();
    }

    private ISwitchV3[] TwoConnected(SharedBox shared)
    {
        ISwitchV3[] programs = [Program(shared), Program(shared)];
        foreach (ISwitchV3 program in programs) program.Connected = true;
        return programs;
    }

    private void Unplug()
    {
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        fake.Unplug();
    }

    private void UnplugAt(string command) => fake.OnCommand = c =>
    {
        if (c == command) Unplug();
    };

    private void Replug()
    {
        fake.OnCommand = _ => { };
        fake.OpenError = null;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 5000));

    // ---------------------------------------------------------------- the port

    [Fact]
    public void The_port_stays_open_until_the_last_program_disconnects_and_is_free_then()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());

        programs[0].Disconnect();
        Assert.True(link!.IsOpen);
        Assert.True(programs[1].Connected);

        programs[1].Disconnect();
        Assert.False(link.IsOpen);
        Assert.Equal(1, fake.Openings);
    }

    [Fact]
    public void Disconnecting_twice_does_not_take_the_box_from_another_program()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());

        programs[0].Disconnect();
        programs[0].Connected = false;
        devices[0].Dispose();

        Assert.True(programs[1].Connected);
        Assert.True(link!.IsOpen);
    }

    [Theory]
    [InlineData(":25#")] // while it connects
    [InlineData(":60#")] // while it is in use
    public void The_port_is_free_in_time_even_when_the_box_has_stopped_answering(string from)
    {
        timing = new(); // the real one
        ISwitchV3 program = Program(NewProcess());
        using var silent = new ManualResetEventSlim();
        if (from == ":60#") program.Connected = true;
        fake.OnCommand = _ => silent.Set();
        foreach (string command in fake.Answers.Keys.Concat([":32#"])) fake.Answers[command] = null;
        if (from == ":25#") program.Connect();
        Assert.True(silent.Wait(5000));

        var waited = Stopwatch.StartNew();
        program.Disconnect();

        Assert.False(link!.IsOpen);
        Assert.InRange(waited.ElapsedMilliseconds, 0, PortFreeMs);
    }

    [Fact]
    public void A_program_that_ended_without_disconnecting_does_not_keep_the_port()
    {
        SharedBox shared = NewProcess();
        ConnectAndForget(shared);
        Assert.True(link!.IsOpen);

        // What the server does all the time, after COM has released the object of the program.
        Eventually(() =>
        {
            GC.Collect();
            GC.WaitForPendingFinalizers();
            return !link.IsOpen;
        });
    }

    [Fact]
    public void A_program_that_crashes_is_disconnected_and_the_others_are_not()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());
        using Process crashing = Process.Start(new ProcessStartInfo("ping.exe", "-n 60 127.0.0.1") { UseShellExecute = false, CreateNoWindow = true });
        devices[0].WatchClient(crashing.Id);

        crashing.Kill();
        Eventually(() => !programs[0].Connected);
        Assert.True(programs[1].Connected);
        Assert.True(link!.IsOpen);

        programs[1].Disconnect();
        Assert.False(link.IsOpen);
    }

    [Fact]
    public void A_program_that_ends_after_disconnecting_changes_nothing()
    {
        ISwitchV3 device = Program(NewProcess());
        device.Connected = true;
        using Process ending = Process.Start(new ProcessStartInfo("ping.exe", "-n 60 127.0.0.1") { UseShellExecute = false, CreateNoWindow = true });
        devices[0].WatchClient(ending.Id);
        device.Connected = false;
        device.Connected = true; // by another program, say

        ending.Kill();
        ending.WaitForExit();
        Thread.Sleep(200);
        Assert.True(device.Connected);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void ConnectAndForget(SharedBox shared) => new Switch(shared).Connected = true;

    // ---------------------------------------------------------------- a USB loss

    [Fact]
    public void A_loss_is_reported_to_all_programs_and_all_are_restored()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());

        Unplug();
        Eventually(() => programs.All(p => !p.Connected));
        Assert.All(programs, p => Assert.Throws<NotConnectedException>(() => p.GetSwitch(0)));
        Assert.All(programs, p => Assert.Throws<NotConnectedException>(() => p.SetSwitch(1, true)));

        Replug();
        Eventually(() => programs.All(p => p.Connected));
        Assert.All(programs, p => Assert.True(p.GetSwitch(0)));
        Assert.Empty(Switching);
    }

    [Fact]
    public void A_command_interrupted_by_a_loss_is_an_error_and_is_not_repeated()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());
        UnplugAt(":61,2,1#");

        Assert.Contains("may or may not", Assert.Throws<NotConnectedException>(() => programs[0].SetSwitch(1, true)).Message);

        Replug();
        Eventually(() => programs.All(p => p.Connected));
        programs[1].SetSwitch(2, true); // goes through after the restored connection
        Assert.Equal([":61,2,1#", ":61,3,1#"], Switching);
    }

    [Fact]
    public void Commands_that_waited_during_a_loss_are_errors_and_are_never_sent()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());
        using var queued = new ManualResetEventSlim();
        fake.OnCommand = c =>
        {
            if (c != ":61,2,1#") return;
            queued.Wait(250);
            Unplug();
        };

        programs[0].SetAsync(1, true);
        Eventually(() => Switching.Length == 1);
        programs[1].SetAsync(2, true);
        queued.Set();
        Eventually(() => programs.All(p => !p.Connected));

        Replug();
        Eventually(() => programs.All(p => p.Connected));
        Assert.IsType<NotConnectedException>(EndOf(programs[0], 1));
        Assert.IsType<NotConnectedException>(EndOf(programs[1], 2));
        Assert.Equal([":61,2,1#"], Switching);

        // The box can be back before the commands have ended. Null if one ends well.
        static Exception? EndOf(ISwitchV3 program, short id)
        {
            Exception? error = null;
            bool done = false;
            Eventually(() => (error = Record.Exception(() => done = program.StateChangeComplete(id))) != null || done);
            return error;
        }
    }

    /// <summary>Notes on what kind of thread it was asked last, which is the one that connects when that fails.</summary>
    private sealed class ThreadProbe : IChosenBox
    {
        public volatile bool AskedOnPoolThread = true;

        public string Serial
        {
            get
            {
                AskedOnPoolThread = Thread.CurrentThread.IsThreadPoolThread;
                return "";
            }
            set { }
        }
    }

    /// <summary>It would keep the thread for its whole time-out, and a small PC has few: others would get their error late.</summary>
    [Fact]
    public void Waiting_for_the_box_keeps_no_pool_thread()
    {
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        var probe = new ThreadProbe();
        ISwitchV3 program = Program(new SharedBox(_ => new BoxSession(null, null, () => [Port], fake.Open, timing), probe, 200));

        Assert.Throws<DriverException>(() => program.Connected = true);
        Assert.False(probe.AskedOnPoolThread);
    }

    [Fact]
    public void Connecting_again_during_a_loss_waits_for_the_box()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess());
        Unplug();
        Eventually(() => programs.All(p => !p.Connected));

        programs[0].Connect();
        Assert.True(programs[0].Connecting);
        Assert.False(programs[0].Connected);

        Replug();
        programs[1].Connected = true;
        Assert.True(programs[1].Connected);
        Eventually(() => !programs[0].Connecting);
        Assert.True(programs[0].Connected);

        // Each still counts once.
        programs[0].Disconnect();
        Assert.True(link!.IsOpen);
        programs[1].Disconnect();
        Assert.False(link.IsOpen);
    }

    [Fact]
    public void Connecting_again_during_a_loss_fails_if_the_box_stays_away()
    {
        ISwitchV3[] programs = TwoConnected(NewProcess(connectTimeoutMs: 300));
        Unplug();
        Eventually(() => programs.All(p => !p.Connected));

        Assert.Throws<DriverException>(() => programs[0].Connected = true);

        Replug();
        Eventually(() => programs[1].Connected); // the other program did not give up
        Assert.False(programs[0].Connected);
    }
}
