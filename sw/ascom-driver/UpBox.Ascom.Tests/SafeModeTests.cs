// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;
using Xunit.Abstractions;

namespace UpBox.Ascom.Tests;

/// <summary>
/// In safe mode the box answers the default protection, so no program may switch a Power Output through the driver (#540).
/// The fake box takes every command that the firmware would take then: what must not happen is seen in what it took.
/// </summary>
public sealed class SafeModeTests : IDisposable
{
    private const string Status = ":33#", Protection = ":51,po.2.protect#";
    private const string Running = "S,1,0,1,0", Safe = "S,1,0,31,0"; // the firmware sets the flag of the settings memory with it
    private const int LimitMs = 30000; // only ends a test that hangs

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly FakeNotifier notifier = new();
    private readonly List<Switch> devices = [];
    private readonly ConcurrentQueue<string> taken = new(); // commands for outputs that the box has carried out
    private volatile bool isSafe, isIdentified;
    private Action? restart; // waits for the next :60#
    private Action<string> onCommand = _ => { };
    private SharedBox shared;

    private readonly ITestOutputHelper output;

    public SafeModeTests(ITestOutputHelper output)
    {
        this.output = output;
        for (int n = 1; n <= 4; n++) fake.Answers[$":51,po.{n}.name#"] = "";
        foreach (string command in new[] { ":61,2,0#", ":61,2,1#", ":61,3,0#", ":61,3,1#", ":61,2,0,F#", ":62,2#" }) fake.Answers[command] = "OK";
        fake.Answers[":60#"] = "P,3,1,,1,,1,";
        Starts(safe: false);
        fake.OnCommand = command =>
        {
            if (command == ":60#") Interlocked.Exchange(ref restart, null)?.Invoke();
            onCommand(command);
            if (command == ":32#") isIdentified = true;
            else if (isIdentified && CommandInfo.NumberOf(command) is 61 or 62) taken.Enqueue((isSafe ? "safe " : "") + command);
        };
        shared = Box();
    }

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    /// <summary>The user has protected the Host Output and Power Output 3.</summary>
    private void Starts(bool safe)
    {
        isSafe = safe;
        isIdentified = false;
        fake.Restart();
        fake.Answers[Status] = safe ? Safe : Running;
        for (int n = 1; n <= 4; n++) fake.Answers[$":51,po.{n}.protect#"] = n == 1 || (n == 3 && !safe) ? "1" : "0";
    }

    /// <summary>
    /// The same while programs are connected. Only the thread that talks to the box restarts it, or an answer from before
    /// the restart could come after it.
    /// </summary>
    /// <param name="also">What is different from the first moment on.</param>
    private void Restarts(bool safe, Action? also = null)
    {
        using var done = new ManualResetEventSlim();
        restart = () =>
        {
            Starts(safe);
            also?.Invoke();
            done.Set();
        };
        Assert.True(done.Wait(LimitMs));
    }

    private SharedBox Box(bool statusFirst = true, int commandMs = 300) => new(_ =>
    {
        var session = new BoxSession(null, null, () => [Port], port =>
        {
            isIdentified = false;
            return fake.Open(port);
        }, new(CommandMs: commandMs, RetryMs: 50, PollMs: 50));
        if (!statusFirst) foreach (Poll poll in OutputSettings.Polls) session.Add(poll);
        session.Add(Polls.Status);
        session.Add(Polls.PowerOutputs);
        return session;
    }, new FakeChosenBox(), notifier: notifier);

    private ISwitchV3 Connected(Func<long>? clock = null)
    {
        var device = new Switch(shared, clock);
        devices.Add(device);
        ((ISwitchV3)device).Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, LimitMs));

    /// <summary>For a restart that also breaks the connection.</summary>
    private static bool Is(Func<bool> condition)
    {
        try { return condition(); }
        catch (NotConnectedException) { return false; }
    }

    private static bool IsLocked(ISwitchV3 device) => device.GetSwitchDescription(1).Contains("cannot be switched");

    private static bool[] Writable(ISwitchV3 device) => [.. Enumerable.Range(0, 3).Select(id => device.CanWrite((short)id))];

    private static Action[] Switchings(ISwitchV3 device, short id) =>
    [
        () => device.SetSwitch(id, false), () => device.SetSwitch(id, true), () => device.SetSwitchValue(id, 0), () => device.SetSwitchValue(id, 1),
        () => Wait(device, id, () => device.SetAsync(id, false)), () => Wait(device, id, () => device.SetAsyncValue(id, 1)),
    ];

    private static void Wait(ISwitchV3 device, short id, Action start)
    {
        start();
        Eventually(() => device.StateChangeComplete(id));
    }

    // ---------------------------------------------------------------- in safe mode

    [Theory]
    [InlineData("1")]
    [InlineData("0")] // the user has removed the protection of the Host Output, or a later firmware has another default
    public void In_safe_mode_no_output_can_be_switched_and_the_box_gets_no_command(string host)
    {
        Starts(safe: true);
        fake.Answers[":51,po.1.protect#"] = host;
        ISwitchV3 device = Connected();

        Assert.Equal([host == "0", true, true], Writable(device)); // what the box says, so that the places in NINA stay
        for (short id = 0; id < 3; id++)
        {
            Assert.Equal(device.CanWrite(id), device.CanAsync(id));
            foreach (Action switching in Switchings(device, id))
            {
                Exception error = Assert.ThrowsAny<DriverException>(switching);
                Assert.True(device.CanWrite(id) ? error is ASCOM.InvalidOperationException : error is MethodNotImplementedException, error.GetType().Name);
                Assert.Equal("Power Output " + (id + 1) + " was not switched, because the box is in safe mode and does not know which outputs are protected. " +
                    "Use the page Power of the Control App to switch it. The page Status there says how to leave safe mode.", error.Message);
            }

            Assert.Equal("Power Output " + (id + 1) + ", cannot be switched from here while the box is in safe mode. Use the page Power of the Control App", device.GetSwitchDescription(id));
        }

        Assert.DoesNotContain(fake.Sent, c => c.StartsWith(":61") || c.StartsWith(":62"));
        Assert.True(device.CanWrite(3) && device.CanWrite(5)); // the Dew Channels have no protection
    }

    [Fact]
    public void The_control_app_can_still_switch_through_the_driver()
    {
        Starts(safe: true);
        ISwitchV3 device = Connected();

        Assert.Contains("Done", device.Action("UpBox:ForceOutputOff", "2"));
        Assert.Contains("Done", device.Action("UpBox:Raw", ":61,2,1#"));
        Assert.Contains("Done", device.Action("UpBox:Raw", ":62,2#"));

        Assert.Equal(["safe :61,2,0,F#", "safe :61,2,1#", "safe :62,2#"], taken);
    }

    [Fact]
    public void A_fault_in_safe_mode_is_told_with_the_way_that_works_then()
    {
        Starts(safe: true);
        Connected();
        long before = shared.Traffic.After(0).Max(t => t.Number);
        Eventually(() => shared.Traffic.After(before).Count(t => t.Traffic.Command == ":60#") > 1);

        fake.Answers[":60#"] = "P,3,1,,2,0,1,";
        Eventually(() => !notifier.Shown.IsEmpty);

        Assert.EndsWith("Remove the cause, then clear the fault and switch it on on the page Power of the Control App.", Assert.Single(notifier.Shown));
    }

    // ---------------------------------------------------------------- into safe mode and out of it

    /// <summary>
    /// The box starts in safe mode, and the second of the two answers stays away. Before the fix the default protection
    /// alone made the output free.
    /// </summary>
    [Theory]
    [InlineData(true, false)]
    [InlineData(false, false)]
    [InlineData(true, true)]
    [InlineData(false, true)]
    public void No_moment_after_the_start_of_safe_mode_lets_a_program_switch(bool statusFirst, bool secondProgram)
    {
        shared = Box(statusFirst, commandMs: LimitMs);
        ISwitchV3 device = Connected(), other = secondProgram ? Connected() : device;
        Assert.Equal([false, true, false], Writable(device));

        using var held = new ManualResetEventSlim();
        using var go = new ManualResetEventSlim();
        int answers = 0; // of the two, since the restart
        string? second = null;
        onCommand = command =>
        {
            if (!isSafe || !isIdentified || command is not (Status or Protection) || Interlocked.Increment(ref answers) != 2) return;
            second = command;
            held.Set();
            go.Wait(LimitMs);
        };
        Restarts(safe: true);
        Assert.True(held.Wait(LimitMs));
        Assert.Equal(statusFirst ? Protection : Status, second);

        Task switching = Task.Run(() => other.SetSwitch(1, false));
        Exception? refused = Record.Exception(() => other.SetAsync(2, false)); // protected before, and by default not
        Thread.Sleep(100);
        Assert.False(switching.IsCompleted && switching.Exception == null);
        go.Set();

        Assert.Throws<ASCOM.InvalidOperationException>(() => switching.GetAwaiter().GetResult());
        refused ??= Record.Exception(() => Eventually(() => other.StateChangeComplete(2))); // not known at once if the status is missing
        Assert.Contains("safe mode", Assert.IsType<ASCOM.InvalidOperationException>(refused).Message);
        Assert.Empty(taken);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void After_safe_mode_the_stored_protection_counts_again_without_connecting(bool statusFirst)
    {
        shared = Box(statusFirst);
        Starts(safe: true);
        ISwitchV3 device = Connected();
        Assert.Equal([false, true, true], Writable(device));

        Restarts(safe: false);
        Eventually(() => Writable(device).SequenceEqual([false, true, false]));

        device.SetSwitch(1, false);
        Assert.Throws<MethodNotImplementedException>(() => device.SetSwitch(2, false));
        Assert.Equal([":61,2,0#"], taken);
        Assert.Equal("Power Output 2", device.GetSwitchDescription(1));
        Assert.Equal("Power Output 3, protected: it can only be switched in the Control App", device.GetSwitchDescription(2));
    }

    [Fact]
    public void The_switches_keep_their_numbers_through_safe_mode()
    {
        ISwitchV3 device = Connected();
        string[] Names() => [.. Enumerable.Range(0, device.MaxSwitch).Select(id => device.GetSwitchName((short)id))];
        string[] before = Names();

        Restarts(safe: true);
        Eventually(() => IsLocked(device));
        Assert.True(device.CanWrite(1));
        Assert.Equal(before, Names());

        Restarts(safe: false);
        Eventually(() => !IsLocked(device));
        Assert.Equal(before, Names());
    }

    // ---------------------------------------------------------------- a command from just before the restart

    /// <summary>The box restarts at a poll while the command waits. It was allowed when the program gave it.</summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void A_command_that_waits_during_the_restart_does_not_reach_the_box_after_it(bool on)
    {
        shared = Box(commandMs: LimitMs);
        ISwitchV3 device = Connected();
        using var polled = new ManualResetEventSlim();
        using var go = new ManualResetEventSlim();
        onCommand = command =>
        {
            if (command != ":60#" || isSafe) return;
            Starts(safe: true);
            polled.Set();
            go.Wait(LimitMs);
        };
        Assert.True(polled.Wait(LimitMs));
        device.SetAsync(1, on);
        go.Set();

        Assert.Contains("safe mode", Assert.Throws<ASCOM.InvalidOperationException>(() => Eventually(() => device.StateChangeComplete(1))).Message);
        Assert.DoesNotContain(fake.Sent, c => c.StartsWith(":61"));
    }

    /// <summary>Nobody has noticed the restart yet. The command goes out, and the box refuses it, because it was not identified.</summary>
    [Fact]
    public void The_command_that_meets_the_restarted_box_first_does_nothing()
    {
        ISwitchV3 device = Connected();
        onCommand = command =>
        {
            if (command == ":61,2,0#" && !isSafe) Starts(safe: true);
        };

        Assert.ThrowsAny<DriverException>(() => device.SetSwitch(1, false));

        Assert.Empty(taken);
        Assert.True(IsLocked(device));
    }

    /// <summary>The output is off, but the clear of its fault is for the box before the restart.</summary>
    [Fact]
    public void A_restart_between_off_and_the_clear_is_an_error_and_nothing_is_sent_again()
    {
        fake.Answers[Status] = "S,1,0,1,2";
        ISwitchV3 device = Connected();
        bool isOff = false;
        onCommand = command =>
        {
            if (command == ":61,2,0#") isOff = true;
            else if (command == Status && isOff && !isSafe)
            {
                Starts(safe: true);
                fake.Answers[Status] = "S,1,0,31,2"; // the fault is still there
            }
        };

        Assert.DoesNotContain("not switched", Assert.ThrowsAny<DriverException>(() => device.SetSwitch(1, false)).Message);

        Assert.Equal([":61,2,0#"], taken);
    }

    // ---------------------------------------------------------------- answers that are missing, late or garbled

    /// <summary>
    /// After the start of safe mode one of the two questions gets no usable answer. The late one is what the box would
    /// have said before.
    /// </summary>
    [Theory]
    [InlineData(Status, "missing")]
    [InlineData(Status, "late")]
    [InlineData(Status, "garbled")]
    [InlineData(Protection, "missing")]
    [InlineData(Protection, "late")]
    [InlineData(Protection, "garbled")]
    public void Without_a_usable_answer_the_output_stays_locked(string question, string how)
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 100)); // the waiting ends soon, however busy the PC is
        string usable = question == Status ? Safe : "0";
        bool isLate = false; // only the thread of the box uses it
        onCommand = command =>
        {
            if (how != "late") return;
            if (command == question && isIdentified) isLate = true;
            else if (command == ":32#" && isLate) // a box answers in order, so the late answer comes before the identity
            {
                isLate = false;
                fake.Late((question == Status ? Running : "0") + "#");
            }
        };
        int asked = 0;
        Restarts(safe: true, () =>
        {
            fake.Answers[question] = how == "garbled" ? "S,1," : null;
            Volatile.Write(ref asked, fake.Sent.Count(c => c == question));
        });
        Eventually(() => fake.Sent.Count(c => c == question) > Volatile.Read(ref asked));

        for (int i = 0; i < 5; i++)
        {
            string message = Assert.ThrowsAny<DriverException>(() => device.SetSwitch(1, i % 2 == 0)).Message;
            Assert.Contains("Power Output 2 was not switched, because the box ", message);
            Assert.True(IsLocked(device));
        }

        onCommand = _ => { };
        fake.Answers[question] = usable;
        Eventually(() => device.GetSwitchDescription(1).Contains("safe mode"));
        Assert.Empty(taken);

        Restarts(safe: false);
        Eventually(() => !IsLocked(device));
        device.SetSwitch(1, false);
        Assert.Equal([":61,2,0#"], taken);
    }

    [Fact]
    public void Without_an_answer_the_reason_is_told_and_the_next_program_gets_its_turn()
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 100));
        Restarts(safe: false, () => fake.Answers[Protection] = null);
        Eventually(() => shared.Locks.Of(2) == OutputLock.NotKnown);

        Assert.Equal("Power Output 2 was not switched, because the box has not told whether it is protected. Try again.",
            Assert.IsType<DriverException>(Record.Exception(() => device.SetSwitch(1, false))).Message);
        Assert.Equal("Power Output 2, cannot be switched yet: the box has not told if it is protected", device.GetSwitchDescription(1));
        Assert.Contains("Done", device.Action("UpBox:Raw", ":61,3,1#"));
    }

    /// <summary>As before #540: the readings and the Dew Channels do not need the status.</summary>
    [Theory]
    [InlineData(null)]
    [InlineData("ERR,14")]
    public void A_box_that_never_tells_its_status_can_be_connected_with_its_outputs_locked(string? answer)
    {
        fake.Answers[Status] = answer;
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 100));

        Assert.Equal([false, true, false], Writable(device)); // that needs only the protection
        Assert.True(device.CanWrite(3));
        Assert.Contains("has not told", Assert.ThrowsAny<DriverException>(() => device.SetSwitch(1, false)).Message);
        Assert.Empty(taken);
    }

    /// <summary>The write keeps the turn while it waits. The clock stands still, so it would wait for ever.</summary>
    [Theory]
    [InlineData("UpBox:HaltAll", "")]
    [InlineData("UpBox:Raw", ":30#")]
    [InlineData(null, ":30#")]
    public void A_halt_does_not_wait_behind_a_write_that_waits(string? action, string parameter)
    {
        fake.Answers[":30#"] = "OK";
        fake.Answers[Status] = "ERR,14";
        ISwitchV3 device = Connected(() => 0), other = Connected();
        device.SetAsync(1, false); // has the turn when it returns
        Assert.False(device.StateChangeComplete(1));

        Assert.Contains(action == null ? "OK" : "Done", action == null ? other.CommandString(parameter, true) : other.Action(action, parameter));

        Assert.False(device.StateChangeComplete(1));
        Assert.Single(fake.Sent, ":30#");
        fake.Answers[Status] = Running;
        Eventually(() => device.StateChangeComplete(1));
        Assert.Equal([":61,2,0#"], taken);
    }

    /// <summary>One lost answer, as on a bad cable, is no reason to fail. The box did not restart.</summary>
    [Theory]
    [InlineData(Status)]
    [InlineData(Protection)]
    public void After_one_lost_answer_switching_waits_and_is_done(string question)
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Volatile.Read(ref time)); // stands still
        int lost = 0;
        onCommand = command => fake.Answers[question] = command == question && Interlocked.Exchange(ref lost, 1) == 0 ? null : question == Status ? Running : "0";
        Eventually(() => shared.Locks.Of(2) == OutputLock.NotKnown || shared.Traffic.After(0).Any(t => t.Traffic.Command == question && t.Traffic.Reply.Kind == ReplyKind.NoAnswer));

        Assert.True(device.CanWrite(1));
        device.SetSwitch(1, false);
        Assert.Equal([":61,2,0#"], taken);
    }

    // ---------------------------------------------------------------- any order

    /// <summary>
    /// S, N: a restart into safe mode or out of it, seen by nobody. s, n: the same at the next command. o, O, p: an
    /// "off" of the first or the second program, or an "on". 3: one for the protected output. x, g: the next command gets no or a garbled
    /// answer. w: a few milliseconds.
    /// </summary>
    private const string Steps = "SSNNssnnooooOOOOpp33xxgwwww";

    /// <summary>UPBOX_SAFE_ORDERS=1-3000 runs others than the fixed set.</summary>
    [Fact]
    public void In_no_random_order_an_output_is_switched_that_must_not_be()
    {
        int[] range = [.. (Environment.GetEnvironmentVariable("UPBOX_SAFE_ORDERS") ?? "1-40").Split('-').Select(int.Parse)];
        shared = Box(commandMs: 100);
        ISwitchV3 first = Connected(), second = Connected();
        int restart = 0; // 1 into safe mode, 2 out of it
        string? spoil = null;
        (string Command, string? Answer)? spoiled = null;
        object gate = new();
        onCommand = command =>
        {
            lock (gate)
            {
                if (spoiled is { } last) (fake.Answers[last.Command], spoiled) = (last.Answer, null);
                int into = Interlocked.Exchange(ref restart, 0);
                if (into != 0) Starts(into == 1);
                if (spoil == null || command is ":32#" or ":25#" || !fake.Answers.TryGetValue(command, out string? answer)) return;
                (spoiled, fake.Answers[command], spoil) = ((command, answer), spoil == "x" ? null : "S,1,", null);
            }
        };
        for (int seed = range[0]; seed <= range[1]; seed++)
        {
            var random = new Random(seed);
            string steps = new([.. Enumerable.Range(0, random.Next(4, 16)).Select(_ => Steps[random.Next(Steps.Length)])]);
            var switching = new List<Task>();
            foreach (char step in steps)
            {
                switch (step)
                {
                    // Only the thread of the box restarts it, so that a restart never comes in the middle of a command.
                    case 'S' or 's': Interlocked.Exchange(ref restart, 1); break;
                    case 'N' or 'n': Interlocked.Exchange(ref restart, 2); break;
                    case 'o': Ask(first, 1, false); break;
                    case 'O': Ask(second, 1, false); break;
                    case 'p': Ask(second, 1, true); break;
                    case '3': Ask(first, 2, false); break;
                    case 'x' or 'g': lock (gate) spoil = step.ToString(); break;
                    default: Thread.Sleep(random.Next(20)); break;
                }

                if (step is 'S' or 'N') Eventually(() => Volatile.Read(ref restart) == 0);
            }

            Assert.True(Task.WaitAll([.. switching], LimitMs), "it hangs: " + seed + " " + steps);
            Assert.True(taken.All(c => c is ":61,2,0#" or ":61,2,1#"), seed + " " + steps + ": " + string.Join(", ", taken));

            void Ask(ISwitchV3 device, short id, bool on) => switching.Add(Task.Factory.StartNew(() =>
            {
                try { device.SetSwitch(id, on); }
                catch (DriverException) { } // refused, or lost with an answer
            }, TaskCreationOptions.LongRunning));
        }

        Assert.NotEmpty(taken);

        // The last steps can still spoil the next command, or have broken the connection. Right after a reconnection the driver
        // still says that the connection is lost if its first :60# got no answer.
        lock (gate)
        {
            if (spoiled is { } last) (fake.Answers[last.Command], spoiled) = (last.Answer, null);
            (spoil, restart) = (null, 2);
        }

        Eventually(() => { lock (gate) return restart == 0 && isIdentified; });
        Eventually(() => Is(() => !IsLocked(first) && !first.CanWrite(2)));
        int before = taken.Count;
        Eventually(() => Is(() => { first.SetSwitch(1, false); return true; }));
        Assert.True(taken.Count > before);
        Assert.True(taken.All(c => c is ":61,2,0#" or ":61,2,1#"), string.Join(", ", taken));
    }

    // ---------------------------------------------------------------- the real protocol code of the firmware

    /// <summary>The steps of #540, and the way back.</summary>
    [SimulatorFact]
    public void A_watchdog_reset_of_the_simulator_locks_all_outputs_until_it_is_restarted()
    {
        using var simulator = new Simulator();
        shared = new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox());
        ISwitchV3 device = Connected(), app = Connected();
        device.SetSwitch(1, true);
        device.SetSwitch(2, true);
        foreach (string command in new[] { ":52,po.3.protect,1#", ":23#" }) Assert.Contains("Done", app.Action("UpBox:Raw", command));
        Eventually(() => Writable(device).SequenceEqual([false, true, false]));

        simulator.Tell("watchdog");
        Eventually(() => Is(() => IsLocked(device)));
        Assert.Equal("0", app.CommandString(":51,po.3.protect#", true));
        Assert.Equal([false, true, true], Writable(device));
        for (short id = 0; id < 3; id++)
        {
            short number = id;
            Assert.Contains("safe mode", Assert.ThrowsAny<DriverException>(() => device.SetSwitch(number, false)).Message);
        }

        Assert.True(device.GetSwitch(1) && device.GetSwitch(2));
        Assert.Contains("Done", app.Action("UpBox:ForceOutputOff", "2"));
        Eventually(() => !device.GetSwitch(1));

        app.Action("UpBox:Raw", ":22#");
        Eventually(() => Is(() => !IsLocked(device)));
        Assert.Equal([false, true, false], Writable(device));
        device.SetSwitch(1, true);
        Assert.True(device.GetSwitch(1));
    }

    /// <summary>
    /// NINA lists the switches that are writable when it connects, and a sequence stores the place in that list. So this
    /// connects before and in safe mode, and writes 0 to each stored place.
    /// </summary>
    /// <param name="settings">The protection that the user has changed from the default, 1 for the Host Output.</param>
    /// <param name="reached">The switch that each stored place reaches in safe mode.</param>
    [SimulatorTheory]
    [InlineData("", new[] { 1, 2, 3, 4, 5, 6 }, new[] { 1, 2, 3, 4, 5, 6 })]
    [InlineData("po.2.protect,1", new[] { 2, 3, 4, 5, 6 }, new[] { 1, 2, 3, 4, 5 })]
    [InlineData("po.2.protect,1 po.3.protect,1", new[] { 3, 4, 5, 6 }, new[] { 1, 2, 3, 4 })]
    [InlineData("po.1.protect,0", new[] { 0, 1, 2, 3, 4, 5, 6 }, new[] { 1, 2, 3, 4, 5, 6, -1 })]
    public void The_places_that_NINA_has_stored_when_it_connects_in_safe_mode(string settings, int[] stored, int[] reached)
    {
        using var simulator = new Simulator();
        shared = new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox());
        ISwitchV3 device = Connected();
        foreach (string setting in settings.Split([' '], StringSplitOptions.RemoveEmptyEntries)) Assert.Contains("Done", device.Action("UpBox:Raw", ":52," + setting + "#"));
        Assert.Contains("Done", device.Action("UpBox:Raw", ":23#"));
        Eventually(() => Places(device).SequenceEqual(stored));
        device.SetSwitchValue(3, 40);
        device.SetSwitchValue(4, 50);

        simulator.Tell("watchdog");
        Eventually(() => Is(() => IsLocked(device)));
        device.Connected = false;
        device.Connected = true;
        int[] now = Places(device);
        Assert.Equal(reached, stored.Select((_, place) => place < now.Length ? now[place] : -1));
        for (int place = 0; place < stored.Length; place++)
        {
            if (reached[place] < 0) continue;
            short id = (short)reached[place];
            long before = shared.Traffic.After(0).Max(t => t.Number);
            Exception? error = Record.Exception(() => device.SetSwitchValue(id, 0));
            string sent = string.Join(" ", shared.Traffic.After(before).Select(t => t.Traffic).Where(t => CommandInfo.NumberOf(t.Command) is 61 or 62 or 66).Select(t => t.Command));
            output.WriteLine($"[{settings}] place {place}: meant {stored[place]}, reached {id}, sent '{sent}', {error?.GetType().Name ?? "done"}");
            Assert.Equal(id < 3, error is ASCOM.InvalidOperationException);
            Assert.Equal(id is 3 or 4 ? $":66,{id - 2},0,0#" : "", sent);
        }

        static int[] Places(ISwitchV3 device) => [.. Enumerable.Range(0, device.MaxSwitch).Where(id => device.CanWrite((short)id))];
    }

    private sealed class FakeNotifier : INotifier
    {
        public ConcurrentQueue<string> Shown { get; } = new();

        public void Show(string title, string text) => Shown.Enqueue(text);

        public void Dispose() { }
    }
}
