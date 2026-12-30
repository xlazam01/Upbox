// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Text;
using ASCOM.DeviceInterface;
using UpBox.ControlApp;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>
/// The other end of the contract (#418): the session of the Control App, with the real devices of the driver and a fake
/// box behind them. Only COM is missing.
/// </summary>
public sealed class DriverSessionTests : IDisposable
{
    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private static readonly SettingInfo[] Known =
    [
        new("dew.1.offset", SettingScope.RigProfile, SettingType.Integer, 0, 200, "30"),
        new("po.2.name", SettingScope.RigProfile, SettingType.Text, 0, 15, ""),
    ];

    private static readonly RigProfile Profile = RigProfile.Parse(Encoding.UTF8.GetBytes(
        "{\"format\": \"upbox-profile\", \"format_version\": 1, \"name\": \"Esprit 100\", \"revision\": 3, \"notes\": \"\", \"settings\": {\"po.2.name\": \"Camera\", \"dew.1.offset\": 45}, \"host\": {}}"));

    private static readonly string Commit = ":55," + Profile.Crc(Known) + "#";

    private readonly FakeBox fake = new();
    private readonly List<IDisposable> open = [];
    private readonly ConcurrentQueue<Traffic> traffic = new();
    private SharedBox shared;
    private readonly ConcurrentQueue<string> raw = new(); // what the app has asked with UpBox:Raw
    private volatile bool isDriverGone, isOldDriver;
    private volatile int looks;
    private volatile Action<string, string> onAction = (_, _) => { }; // before the driver gets it
    private int changedElsewhere, devicesMade;

    public DriverSessionTests()
    {
        fake.Answers[":40#"] = "H,250,3300,,,0,0,,,0,0,0";
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        fake.Answers[":46#"] = "R,1,0,0";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = n == 1 ? "1" : "0";
        }

        foreach (string command in new[] { ":30#", ":31#", ":61,1,0,F#", ":61,2,1#", ":62,2#", ":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":52,po.2.name,Camera#", Commit, ":56#", ":24#" })
            fake.Answers[command] = "OK";

        shared = NewSharedBox();
    }

    private SharedBox NewSharedBox(int connectTimeoutMs = 10000) => new(_ =>
    {
        var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, SlowCommandMs: 300, RetryMs: 50, PollMs: 50));
        foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) session.Add(poll);
        return session;
    }, new FakeChosenBox(), connectTimeoutMs);

    public void Dispose()
    {
        foreach (IDisposable o in open) o.Dispose();
    }

    /// <summary>What the Control App does over COM.</summary>
    private sealed class InProcess(DriverSessionTests test, Switch device) : IDriverDevice
    {
        public bool Connecting => Call(() => device.Connecting);

        public void Connect() => Call(() =>
        {
            device.Connect();
            return true;
        });

        public void Disconnect() => Call(() =>
        {
            device.Disconnect();
            return true;
        });

        public string Action(string name, string parameters)
        {
            string command = name == "UpBox:Raw" ? parameters.Split('\n')[0] : parameters; // without the count of the halts
            if (name == "UpBox:Raw") test.raw.Enqueue(command);
            if (test.isOldDriver && command != parameters) throw DriverCallException.Of(new ASCOM.InvalidValueException("one command only"));
            test.onAction(name, command);
            string answer = Call(() => device.Action(name, parameters));
            if (test.isOldDriver) answer = System.Text.RegularExpressions.Regex.Replace(answer, ",\\s*\"halts\": \\d+", ""); // from before #514
            if (name == "UpBox:Log" && test.isOldDriver) // see below: nor does its log
                return System.Text.RegularExpressions.Regex.Replace(answer, "(\"source\": \"Poll\",\\s+\"command\": \")(:65#|:90#)", "$1:0#");
            if (name != "UpBox:Snapshot") return answer;
            test.looks++;
            if (!test.isOldDriver) return answer;

            // a driver from before #368 does not repeat these, so its snapshot does not have them
            Assert.Contains("\"readings\"", answer);
            return answer.Replace("\":65#\"", "\"left out 65\"").Replace("\":90#\"", "\"left out 90\"");
        }

        public void Dispose() => device.Dispose();

        private T Call<T>(Func<T> call)
        {
            if (test.isDriverGone) throw DriverCallException.Of(new System.Runtime.InteropServices.COMException("", unchecked((int)0x800706BA)));
            try { return call(); }
            catch (Exception e) { throw DriverCallException.Of(e); }
        }
    }

    private DriverSession Session(string? serial = FakeBox.Serial, bool connect = true, int pollMs = 30)
    {
        var session = new DriverSession(() =>
        {
            if (isDriverGone) throw new DriverCallException("The driver does not start.", DriverFailure.Lost);
            devicesMade++;
            return new InProcess(this, new Switch(shared));
        }, serial, new(PollMs: pollMs, RetryMs: 50));
        open.Insert(0, session);
        session.Exchanged += traffic.Enqueue;
        session.SettingsChangedElsewhere += () => Interlocked.Increment(ref changedElsewhere);
        session.Connect();
        if (connect) Eventually(() => session.Snapshot.IsConnected);
        return session;
    }

    private ISwitchV3 Nina()
    {
        var device = new Switch(shared);
        open.Add(device);
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 5000));

    private static string[] Changes(IEnumerable<string> commands) => [.. commands.Where(c => !CommandInfo.IsQuestion(c))];

    [Fact]
    public void The_box_and_its_readings_are_those_of_a_direct_connection()
    {
        fake.Answers[":33#"] = "S,1,8,1,2";
        fake.Answers[":40#"] = "ERR,14";
        ISwitchV3 nina = Nina();
        DriverSession session = Session();

        BoxSnapshot now = session.Snapshot;
        Assert.Equal(("COM5", FakeBox.Serial, "FW0.1.0", null), (now.Address, now.Identity!.Serial, now.Identity.Firmware, now.Problem));
        Assert.Equal((BoxFaults)2, now.Get(Polls.Status)!.Value!.Faults);
        Assert.Equal((null, 14), (now.Get(Polls.Housekeeping)!.Value, now.Get(Polls.Housekeeping)!.ErrorCode));
        Assert.Equal(PowerOutputState.On, now.Get(Polls.PowerOutputs)!.Value!.Outputs[0].State);
        Assert.InRange(DateTimeOffset.UtcNow - now.Get(Polls.Status)!.Time, TimeSpan.Zero, TimeSpan.FromSeconds(5));
        Assert.Equal(new DriverUse(1, false), now.Driver);
        Assert.Equal(1, fake.Openings);

        fake.Answers[":33#"] = "S,1,0,1,0";
        Eventually(() => session.Snapshot.Get(Polls.Status)!.Value!.Faults == 0);
        Assert.Same(now.Identity, session.Snapshot.Identity); // it has not started again
        nina.Connected = false;
        Eventually(() => session.Snapshot.Driver!.OtherDevices == 0);
        Assert.True(session.Snapshot.IsConnected);
    }

    [Fact]
    public async Task A_fault_is_cleared_while_another_program_uses_the_box()
    {
        ISwitchV3 nina = Nina();
        DriverSession session = Session();
        Assert.Equal(new(CommandOutcome.Done, "OK", 0, ""), await session.ExecuteAsync(":62,2#"));
        Assert.Contains(traffic, t => t is { Command: ":62,2#", Source: TrafficSource.Command, Reply.Kind: ReplyKind.Ok }); // before the result
        Assert.True(nina.Connected);
        Assert.Equal((CommandOutcome.Refused, 10), ((await session.ExecuteAsync(":99#")).Outcome, (await session.ExecuteAsync(":99#")).ErrorCode));
        Assert.Equal(CommandOutcome.NotSent, (await session.ExecuteAsync("nonsense")).Outcome);
    }

    [Fact]
    public async Task What_the_driver_does_not_take_raw_goes_its_own_way()
    {
        DriverSession session = Session();
        Assert.True((await session.ExecuteAsync(":30#")).IsDone);
        Assert.True((await session.ExecuteAsync(":61,1,0,F#")).IsDone);
        Assert.Equal(CommandOutcome.NotSent, (await session.ExecuteAsync(":61,7,0,F#")).Outcome);
        CommandResult update = await session.ExecuteAsync(":31#");
        Assert.Equal((CommandOutcome.NotSent, false), (update.Outcome, update.IsConnectionLost));
        Assert.Equal([":30#", ":61,1,0,F#"], Changes(fake.Sent));
        Assert.True(session.Snapshot.IsConnected);
    }

    [Fact]
    public async Task A_stop_does_not_wait_for_the_commands_before_it()
    {
        DriverSession session = Session();
        shared.Turn.Wait(); // another program loads a Rig Profile
        Task<CommandResult> waiting, stopped;
        try
        {
            waiting = session.ExecuteAsync(":61,2,1#");
            Eventually(() => shared.Turn.Waiting == 1);
            stopped = session.ExecuteAsync(":30#");
            Assert.True((await stopped).IsDone); // also its result does not wait
            Assert.Equal([":30#"], Changes(fake.Sent));
            Assert.False(waiting.IsCompleted);
        }
        finally { shared.Turn.Release(); }

        Assert.True((await waiting).IsDone);
        Assert.Equal([":30#", ":61,2,1#"], Changes(fake.Sent)); // an output is no motion
    }

    // ---------------------------------------------------------------- a halt and the moves before it (#514)

    private const string Move = ":71,1,5000#", Jog = ":72,1,-100#";

    private const int HoldMs = 60000; // long after the release; it only ends a test that hangs

    private static void AssertStopped(CommandResult result, string why = "all motion was stopped after")
    {
        Assert.Equal((CommandOutcome.NotSent, ""), (result.Outcome, result.Answer));
        Assert.Contains(why, result.Message);
    }

    /// <summary>In the queue of the app, and in that of the driver.</summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task A_move_that_waits_is_not_sent_after_a_halt_but_a_later_one_is(bool inTheApp)
    {
        fake.Answers[Move] = fake.Answers[Jog] = "OK";
        DriverSession session = Session();
        shared.Turn.Wait();
        Task<CommandResult>? on = inTheApp ? session.ExecuteAsync(":61,2,1#") : null;
        if (inTheApp) Eventually(() => shared.Turn.Waiting == 1);
        Task<CommandResult> move = session.ExecuteAsync(Move);
        if (!inTheApp) Eventually(() => shared.Turn.Waiting == 1);
        Task<CommandResult> halt = session.ExecuteAsync(":30#"), later = session.ExecuteAsync(Jog);
        if (inTheApp)
        {
            if (await Task.WhenAny(move, Task.Delay(HoldMs)) != move) shared.Turn.Release();
            AssertStopped(await move); // at once
        }
        Task ended = await Task.WhenAny(halt, Task.Delay(HoldMs)); // it does not wait for the turn either
        Assert.Equal([":30#"], Changes(fake.Sent));
        shared.Turn.Release();
        Assert.Same(halt, ended);

        AssertStopped(await move);
        Assert.True((await halt).IsDone);
        Assert.True((await later).IsDone);
        if (on != null) Assert.True((await on).IsDone);
        Assert.Equal(inTheApp ? [":30#", ":61,2,1#", Jog] : [":30#", Jog], Changes(fake.Sent));
    }

    /// <summary>The driver does not know the move yet when the other program halts.</summary>
    [Theory]
    [InlineData("UpBox:HaltAll")]
    [InlineData("UpBox:Raw")]
    [InlineData("CommandString")]
    public async Task A_move_that_waits_in_the_app_is_not_sent_after_the_halt_of_another_program(string way)
    {
        fake.Answers[Move] = fake.Answers[Jog] = "OK";
        DriverSession session = Session();
        ISwitchV3 nina = Nina();
        shared.Turn.Wait();
        Task<CommandResult> on = session.ExecuteAsync(":61,2,1#"), move = session.ExecuteAsync(Move);
        Eventually(() => shared.Turn.Waiting == 1);
        if (way == "CommandString") Assert.Equal("OK", nina.CommandString(":30#", true));
        else nina.Action(way, way == "UpBox:Raw" ? ":30#" : "");
        shared.Turn.Release();

        Assert.True((await on).IsDone);
        AssertStopped(await move);
        Assert.True((await session.ExecuteAsync(Jog)).IsDone); // asked for after the app has seen the halt
        Assert.Equal([":30#", ":61,2,1#", Jog], Changes(fake.Sent));
    }

    /// <summary>The app and the driver can be of different versions.</summary>
    [Fact]
    public async Task With_a_driver_that_does_not_count_the_halts_a_move_still_goes_to_the_box()
    {
        fake.Answers[Move] = "OK";
        isOldDriver = true;
        DriverSession session = Session();
        Assert.True((await session.ExecuteAsync(":30#")).IsDone);
        Assert.True((await session.ExecuteAsync(Move)).IsDone);
        Assert.Equal([":30#", Move], Changes(fake.Sent));
    }

    /// <summary>
    /// The driver gets the halt before the move, although the user asked for the move first. An old driver does not know
    /// that, so it gets the halt again.
    /// </summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_halt_wins_over_a_move_that_it_overtakes_on_the_way_to_the_driver(bool isOld)
    {
        isOldDriver = isOld;
        fake.Answers[Move] = fake.Answers[Jog] = "OK";
        using ManualResetEventSlim arrived = new(), release = new();
        onAction = (_, parameters) =>
        {
            if (parameters != Move) return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Task<CommandResult> move = session.ExecuteAsync(Move);
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(":30#"), later = session.ExecuteAsync(Jog);
        Eventually(() => Changes(fake.Sent).SequenceEqual([":30#"]));
        await Task.Delay(100);
        if (isOld) Assert.False(halt.IsCompleted); // the move can still come
        else Assert.True((await halt).IsDone);
        release.Set();

        if (isOld) Assert.True((await move).IsDone);
        else AssertStopped(await move);
        Assert.True((await halt).IsDone);
        Assert.True((await later).IsDone);
        Assert.Equal(isOld ? [":30#", Move, ":30#", Jog] : [":30#", Jog], Changes(fake.Sent));
    }

    /// <summary>A second one could stop a move that another program has started meanwhile.</summary>
    [Fact]
    public async Task A_move_that_the_box_works_on_needs_only_one_halt()
    {
        fake.Answers[Move] = "OK";
        using ManualResetEventSlim arrived = new(), release = new();
        fake.OnCommand = c =>
        {
            if (c != Move) return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Task<CommandResult> move = session.ExecuteAsync(Move);
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(":30#");
        release.Set();
        Assert.True((await move).IsDone);
        Assert.True((await halt).IsDone);
        Assert.Equal([Move, ":30#"], Changes(fake.Sent));
    }

    [Theory]
    [InlineData("ERR,19", CommandOutcome.Refused, "It was done at once, but not again after a move")]
    [InlineData(null, CommandOutcome.Unknown, "It was done at once, but not again after a move")]
    public async Task With_an_old_driver_the_halt_is_not_done_if_the_second_one_fails(string? second, CommandOutcome outcome, string message)
    {
        fake.Answers[Move] = "OK";
        isOldDriver = true;
        using ManualResetEventSlim arrived = new(), release = new();
        onAction = (_, parameters) =>
        {
            if (parameters != Move) return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Task<CommandResult> move = session.ExecuteAsync(Move);
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(":30#");
        Eventually(() => Changes(fake.Sent).SequenceEqual([":30#"]));
        Eventually(() => traffic.Any(t => t.Command == ":30#")); // its answer has come
        fake.Answers[":30#"] = second;
        release.Set();
        CommandResult result = await halt;
        Assert.Equal(outcome, result.Outcome);
        Assert.StartsWith(message, result.Message);
        Assert.True((await move).IsDone);
    }

    /// <summary>A move that is asked for after the click must not be stopped by a halt that comes to the driver late.</summary>
    [Fact]
    public async Task A_later_move_waits_until_the_driver_has_the_halt()
    {
        fake.Answers[Move] = "OK";
        using var release = new ManualResetEventSlim();
        onAction = (name, _) =>
        {
            if (name == "UpBox:HaltAll") release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Task<CommandResult> halt = session.ExecuteAsync(":30#"), move = session.ExecuteAsync(Move);
        await Task.Delay(200);
        Assert.Empty(Changes(fake.Sent));
        release.Set();
        Assert.True((await halt).IsDone);
        Assert.True((await move).IsDone);
        Assert.Equal([":30#", Move], Changes(fake.Sent));
    }

    [Fact]
    public async Task Many_halts_need_two_calls_of_the_driver()
    {
        using ManualResetEventSlim arrived = new(), release = new();
        int calls = 0;
        onAction = (name, _) =>
        {
            if (name != "UpBox:HaltAll") return;
            Interlocked.Increment(ref calls);
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        List<Task<CommandResult>> halts = [session.ExecuteAsync(":30#")];
        arrived.Wait();
        for (int i = 0; i < 50; i++) halts.Add(session.ExecuteAsync(":30#"));
        release.Set();
        Assert.All(await Task.WhenAll(halts), r => Assert.True(r.IsDone));
        Assert.Equal(2, calls);
        Assert.Equal([":30#", ":30#"], Changes(fake.Sent));
        Assert.True((await session.ExecuteAsync(":30#")).IsDone);
        Assert.Equal(3, calls);
    }

    [Fact]
    public async Task A_halt_acts_during_a_Rig_Profile_load_as_often_as_it_is_asked_for()
    {
        fake.Answers[Move] = "OK";
        using ManualResetEventSlim arrived = new(), release = new();
        fake.OnCommand = c =>
        {
            if (c != ":52,dew.1.offset,45#") return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Task<RigProfileLoad> load = session.LoadProfileAsync(Profile, Known);
        arrived.Wait();
        int before = shared.Halts;
        Task<CommandResult> move = session.ExecuteAsync(Move), halt = session.ExecuteAsync(":30#");
        AssertStopped(await move);
        Eventually(() => shared.Halts > before); // the driver has it while the box still works on the setting
        release.Set();
        Assert.True((await halt).IsDone);
        Assert.True((await load).IsDone);
        Assert.Equal([":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":30#", ":52,po.2.name,Camera#", Commit], Changes(fake.Sent));
    }

    [Theory]
    [InlineData(false)] // the driver loses the box
    [InlineData(true)] // the app loses the driver
    public async Task After_a_lost_connection_no_old_move_comes_and_a_halt_meanwhile_is_no_success(bool driverToo)
    {
        fake.Answers[Move] = "OK";
        DriverSession session = Session();
        using ManualResetEventSlim arrived = new(), release = new();
        onAction = (_, parameters) =>
        {
            if (parameters != ":61,2,1#") return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        Task<CommandResult> on = session.ExecuteAsync(":61,2,1#"), move = session.ExecuteAsync(Move);
        arrived.Wait();
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
        isDriverGone = driverToo;
        fake.Unplug();
        Eventually(() => !session.Snapshot.IsConnected);
        AssertStopped(await move, "connection to the box was lost after");
        CommandResult halt = await session.ExecuteAsync(":30#");
        Assert.Equal((CommandOutcome.NotSent, true), (halt.Outcome, halt.IsConnectionLost));
        Task<CommandResult> meanwhile = session.ExecuteAsync(Move);
        Assert.True(meanwhile.IsCompleted); // it must not wait for the reconnection
        Assert.Equal((CommandOutcome.NotSent, true), ((await meanwhile).Outcome, (await meanwhile).IsConnectionLost));

        fake.OpenError = null;
        isDriverGone = false;
        Eventually(() => session.Snapshot.IsConnected);
        release.Set();
        await on;
        await Task.Delay(200);
        Assert.DoesNotContain(Changes(fake.Sent), c => c is Move or ":30#");
    }

    /// <summary>Nobody knows then whether the driver has counted it. That must not stop later moves for good.</summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_halt_that_failed_on_the_way_moves_still_go(bool hasArrived)
    {
        fake.Answers[Move] = fake.Answers[Jog] = "OK";
        DriverSession session = Session();
        ISwitchV3 nina = Nina();
        Assert.True((await session.ExecuteAsync(":30#")).IsDone);
        onAction = (name, _) =>
        {
            if (name != "UpBox:HaltAll") return;
            onAction = (_, _) => { };
            if (hasArrived) nina.Action("UpBox:HaltAll", "");
            throw new DriverCallException("The call broke.", DriverFailure.Lost);
        };
        Assert.Equal(CommandOutcome.Unknown, (await session.ExecuteAsync(":30#")).Outcome);
        Assert.True((await session.ExecuteAsync(Move)).IsDone);
        Assert.True((await session.ExecuteAsync(":30#")).IsDone);
        Assert.True((await session.ExecuteAsync(Jog)).IsDone);
    }

    /// <summary>With an old driver this is also the second one, after the move that was on its way.</summary>
    [Fact]
    public async Task With_an_old_driver_the_second_halt_is_sent_before_the_box_is_let_go_of()
    {
        isOldDriver = true;
        fake.Answers[Move] = "OK";
        using ManualResetEventSlim arrived = new(), release = new();
        onAction = (_, parameters) =>
        {
            if (parameters != Move) return;
            arrived.Set();
            release.Wait(HoldMs);
        };
        DriverSession session = Session();
        Nina();
        Task<CommandResult> move = session.ExecuteAsync(Move);
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(":30#");
        Eventually(() => Changes(fake.Sent).SequenceEqual([":30#"]));
        session.Disconnect();
        await Task.Delay(100);
        release.Set();
        Assert.True((await move).IsDone);
        Assert.True((await halt).IsDone);
        Assert.Equal([":30#", Move, ":30#"], Changes(fake.Sent));
    }

    /// <summary>The app waits at most 6 s for this when it is closed.</summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task A_halt_that_gets_no_answer_does_not_hold_up_the_end_for_long(bool driverHangs)
    {
        using var release = new ManualResetEventSlim();
        DriverSession session = Session();
        fake.Answers[":30#"] = null;
        if (driverHangs) onAction = (name, _) =>
        {
            if (name == "UpBox:HaltAll") release.Wait(HoldMs);
        };
        Task<CommandResult>[] halts = [session.ExecuteAsync(":30#"), session.ExecuteAsync(":30#")];
        var watch = System.Diagnostics.Stopwatch.StartNew();
        session.Disconnect();
        session.Dispose();
        long took = watch.ElapsedMilliseconds;
        ConnectionState at = session.Snapshot.Connection;
        release.Set();
        Assert.Equal(ConnectionState.Disconnected, at); // it has let go of the driver by then
        Assert.InRange(took, driverHangs ? 4900 : 0, 9000); // 7 s, and some time for a busy PC
        Assert.All(await Task.WhenAll(halts), h => Assert.False(h.IsDone));
    }

    [Fact]
    public async Task Closing_in_the_middle_ends_every_task()
    {
        fake.Answers[Move] = "OK";
        DriverSession session = Session();
        shared.Turn.Wait();
        Task<CommandResult>[] all = [session.ExecuteAsync(":61,2,1#"), session.ExecuteAsync(Move), session.ExecuteAsync(":30#"), session.ExecuteAsync(Move), session.ExecuteAsync(":30#"), session.ExecuteAsync(Jog)];
        session.Dispose();
        shared.Turn.Release();
        Task ended = Task.WhenAll(all);
        Assert.Same(ended, await Task.WhenAny(ended, Task.Delay(20000)));
        Assert.DoesNotContain(Changes(fake.Sent), c => c is Move);
        Assert.Equal(CommandOutcome.NotSent, (await session.ExecuteAsync(Move)).Outcome);
    }

    // ---------------------------------------------------------------- settings

    [Theory]
    [InlineData("OK", "", CommandOutcome.Done, 0, null)]
    [InlineData("ERR,7", "po.2.name", CommandOutcome.Refused, 7, "po.2.name")]
    [InlineData("ERR,22", "dew.1.offset", CommandOutcome.Refused, 22, "dew.1.offset")]
    public async Task A_setting_gets_the_same_result_as_without_the_driver(string answer, string atFault, CommandOutcome outcome, int code, string? key)
    {
        fake.Answers[":52,po.2.name,Mount#"] = answer;
        fake.Answers[":58#"] = atFault;
        DriverSession session = Session();
        SettingResult result = await session.Settings.SetAsync("po.2.name", "Mount");
        Assert.Equal((outcome, code, key), (result.Outcome, result.ErrorCode, result.KeyAtFault));

        using var direct = new BoxSession(null, null, () => [Port], new FakeBox { Answers = { [":52,po.2.name,Mount#"] = answer, [":58#"] = atFault } }.Open, new());
        direct.Connect();
        Eventually(() => direct.Snapshot.IsConnected);
        Assert.Equal(await direct.Settings.SetAsync("po.2.name", "Mount"), result);
        Assert.Equal(0, changedElsewhere); // it was this program
    }

    [Theory]
    [InlineData(":52,po.2.name,Mount#", true)]
    [InlineData(":24#", true)]
    [InlineData(":61,2,1#", false)]
    public async Task Only_changed_settings_of_another_program_are_news(string command, bool isNews)
    {
        fake.Answers[":52,po.2.name,Mount#"] = "OK";
        ISwitchV3 nina = Nina();
        DriverSession session = Session();
        nina.CommandString(command, true);
        Eventually(() => traffic.Any(t => t.Command == command));

        // The news comes after the traffic of the same look at the log. A command ends after that look, and after one of its own.
        Assert.True((await session.ExecuteAsync(":33#")).IsDone);
        Assert.Equal(isNews ? 1 : 0, changedElsewhere);
        Assert.True((await session.ExecuteAsync(command)).IsDone);
        Assert.Equal(isNews ? 1 : 0, changedElsewhere);
    }

    // ---------------------------------------------------------------- Rig Profile

    [Fact]
    public async Task A_profile_is_loaded_in_one_sequence()
    {
        Nina();
        DriverSession session = Session();
        Assert.Equal(new(CommandOutcome.Done, 0, null, ""), await session.LoadProfileAsync(Profile, Known));
        Assert.Equal([":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":52,po.2.name,Camera#", Commit], Changes(fake.Sent));
        Assert.Equal(0, changedElsewhere);
    }

    [Theory]
    [InlineData(":54,Esprit 100,3#", "ERR,8", "")]
    [InlineData(":52,dew.1.offset,45#", "ERR,7", "dew.1.offset")]
    [InlineData(":52,po.2.name,Camera#", null, "")]
    [InlineData("commit", "ERR,20", "po.2.name")]
    [InlineData("commit", "ERR,20", "")]
    [InlineData("commit", null, "")]
    [InlineData(":52,po.2.name,Camera#", null, "", false)]
    [InlineData(":52,dew.1.offset,45#", "ERR,7", "dew.1.offset", false)]
    [InlineData("commit", "ERR,20", "po.2.name", false)]
    [InlineData("commit", "ERR,20", "", false)]
    [InlineData("commit", null, "", false)]
    public async Task A_load_that_fails_ends_as_without_the_driver(string at, string? answer, string atFault, bool closes = true)
    {
        FakeBox other = new();
        foreach (FakeBox box in new[] { fake, other })
        {
            foreach (KeyValuePair<string, string?> a in fake.Answers) box.Answers[a.Key] = a.Value;
            box.Answers[at == "commit" ? Commit : at] = answer;
            box.Answers[":58#"] = atFault;
            box.Answers[":56#"] = closes ? "OK" : "ERR,3";
        }

        RigProfileLoad through = await Session().LoadProfileAsync(Profile, Known);
        using var direct = new BoxSession(null, null, () => [Port], other.Open, new(CommandMs: 300, SlowCommandMs: 300));
        direct.Connect();
        Eventually(() => direct.Snapshot.IsConnected);
        Assert.False(through.IsDone);
        RigProfileLoad expected = await direct.LoadProfileAsync(Profile, Known);
        if (!closes)
        {
            // until it is closed, the box takes every changed setting into the load, so the user must hear of it, with what helps here
            const string directly = " The box may still wait for the rest of the profile. Disconnect and connect again before you change a setting.";
            Assert.EndsWith(directly, expected.Message);
            expected = expected with { Message = expected.Message.Replace(directly, " The load of the Rig Profile may still be open: send :56#.") };
        }

        Assert.Equal(expected, through);
        Assert.Equal(Changes(other.Sent), Changes(fake.Sent)); // both have tried to close the load
    }

    // ---------------------------------------------------------------- polls that the driver may not repeat

    /// <summary>As the Control App asks for the page with the Dew Channels.</summary>
    private DriverSession DewSession(int pollMs = 30)
    {
        fake.Answers.TryAdd(":65#", "D,1,1,2,46,580,64");
        fake.Answers.TryAdd(":90#", "W,2,48,871,28");
        fake.Answers.TryAdd(":88#", "A,2,35,1230");
        DriverSession session = Session(connect: false, pollMs: pollMs);
        foreach (Poll poll in new Poll[] { Polls.DewChannels, Polls.AmbientAir, Polls.Fan }) session.Add(poll);
        return session;
    }

    private static int? Duty(DriverSession session) => session.Snapshot.Get(Polls.DewChannels)?.Value?.Channels[0].Duty;

    private int Asked(string command) => raw.Count(c => c == command);

    /// <summary>The fan is not repeated by any driver so far, so its question shows that the app has looked again.</summary>
    private void AfterMoreQuestions(int count = 3)
    {
        int before = Asked(":88#");
        Eventually(() => Asked(":88#") >= before + count);
    }

    [Fact]
    public void The_app_asks_only_what_the_driver_does_not_repeat()
    {
        isOldDriver = true;
        DriverSession session = DewSession();
        Eventually(() => Duty(session) == 46 && session.Snapshot.Get(Polls.AmbientAir)?.Value?.DewPoint == 2.8 && session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 1230);
        Assert.True(Asked(":65#") > 0 && Asked(":90#") > 0);

        // the driver is updated while the app runs
        isDriverGone = true;
        Eventually(() => session.Snapshot.Connection == ConnectionState.Reconnecting);
        isOldDriver = false;
        isDriverGone = false;
        Eventually(() => session.Snapshot.IsConnected && Duty(session) == 46);
        AfterMoreQuestions(); // one that was waiting at the change can still have come
        int dew = Asked(":65#"), air = Asked(":90#");
        fake.Answers[":65#"] = "D,1,1,2,77,580,64";
        fake.Answers[":90#"] = "ERR,14";
        Eventually(() => Duty(session) == 77 && session.Snapshot.Get(Polls.AmbientAir) is { Value: null, ErrorCode: BoxError.NoSensor });
        AfterMoreQuestions();
        Assert.Equal((dew, air), (Asked(":65#"), Asked(":90#")));
        Assert.Contains(traffic, t => t is { Command: ":88#", Source: TrafficSource.Poll });
        Assert.DoesNotContain(traffic, t => t.Source == TrafficSource.Command);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void An_answer_that_cannot_be_read_leaves_the_last_value(bool isOld)
    {
        isOldDriver = isOld;
        DriverSession session = DewSession();
        Eventually(() => Duty(session) == 46 && session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 1230);
        var seen = new ConcurrentQueue<BoxSnapshot>();
        session.Changed += seen.Enqueue;
        fake.Answers[":65#"] = "D,1,1";
        fake.Answers[":88#"] = "A,x";
        Eventually(() => session.Snapshot.NotUnderstood(Polls.Fan) == "A,x" && (!isOld || session.Snapshot.NotUnderstood(Polls.DewChannels) == "D,1,1"));
        Assert.Equal((46, 1230), (Duty(session), session.Snapshot.Get(Polls.Fan)?.Value?.Speed));

        fake.Answers[":65#"] = "D,1,1,2,77,580,64";
        fake.Answers[":88#"] = "A,2,35,900";
        Eventually(() => Duty(session) == 77 && session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 900);
        Assert.Null(session.Snapshot.NotUnderstood(Polls.Fan));
        Assert.Null(session.Snapshot.NotUnderstood(Polls.DewChannels));
        Assert.All(seen, s => Assert.True(s.Get(Polls.DewChannels)?.Value != null && s.Get(Polls.Fan)?.Value != null));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void What_the_firmware_did_not_know_is_asked_again_after_a_new_start(bool isDriverNew)
    {
        fake.Answers[":88#"] = "ERR,10";
        DriverSession session = DewSession();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.ErrorCode == BoxError.UnknownCommand);
        fake.Answers[":88#"] = "A,2,35,1230"; // newer firmware
        int before = looks;
        Eventually(() => looks > before + 6);
        Assert.Equal(1, Asked(":88#"));

        if (isDriverNew)
        {
            isDriverGone = true;
            Eventually(() => session.Snapshot.Connection == ConnectionState.Reconnecting);
            isDriverGone = false;
        }
        else fake.Restart();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 1230);
    }

    /// <summary>The driver has identified the box again meanwhile, and the app does not see that in the log any more.</summary>
    [Fact]
    public void What_the_firmware_did_not_know_is_asked_again_after_the_app_was_away()
    {
        fake.Answers[":88#"] = "ERR,10";
        Nina(); // keeps the driver and its connection
        DriverSession session = DewSession();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.ErrorCode == BoxError.UnknownCommand);
        session.Disconnect();
        Eventually(() => session.Snapshot.Connection == ConnectionState.Disconnected);

        fake.Answers[":88#"] = "A,2,35,1230"; // newer firmware
        int before = fake.Sent.Count(c => c == ":32#");
        fake.Restart();
        Eventually(() => fake.Sent.Count(c => c == ":32#") > before && shared.Snapshot!.IsConnected);
        session.Connect();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 1230);
    }

    [Fact]
    public void A_refusal_because_of_a_new_start_is_no_reading()
    {
        DriverSession session = DewSession();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value != null);
        var seen = new ConcurrentQueue<BoxSnapshot>();
        session.Changed += seen.Enqueue;
        int restarts = 0;
        fake.OnCommand = command =>
        {
            if (command != ":88#" || restarts == 3) return;
            restarts++;
            fake.Restart(); // just before it answers
        };
        Eventually(() => restarts == 3);
        fake.Answers[":88#"] = "A,2,35,900";
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 900);
        Assert.All(seen, s => Assert.NotNull(s.Get(Polls.Fan)?.Value));
    }

    /// <summary>The next look of the app would come only after 20 s.</summary>
    [Fact]
    public async Task After_a_command_the_app_asks_at_once()
    {
        DriverSession session = DewSession(pollMs: 20000);
        Eventually(() =>
        {
            session.Connect(); // looks at once
            Thread.Sleep(20);
            return session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 1230;
        });
        Thread.Sleep(300); // the last of these looks is over
        fake.OnCommand = command =>
        {
            if (command == ":62,2#") fake.Answers[":88#"] = "A,2,35,900";
        };
        Assert.True((await session.ExecuteAsync(":62,2#")).IsDone);
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value?.Speed == 900);
    }

    [Fact]
    public async Task Questions_do_not_pile_up_while_another_program_has_its_turn()
    {
        DriverSession session = DewSession();
        Eventually(() => session.Snapshot.Get(Polls.Fan)?.Value != null);
        shared.Turn.Wait(); // it loads a Rig Profile
        Task<CommandResult> last;
        int before;
        try
        {
            before = Asked(":88#");
            int at = looks;
            Eventually(() => looks > at + 20);
            last = session.ExecuteAsync(":62,2#"); // behind all that has piled up
        }
        finally { shared.Turn.Release(); }

        Assert.True((await last).IsDone);
        Assert.InRange(raw.TakeWhile(c => c != ":62,2#").Count(c => c == ":88#") - before, 0, 2); // the one on its way and one that waits
    }

    // ---------------------------------------------------------------- the manual level, as the page of the app finds it

    /// <summary>Looks at the session again and again, as the page does: a reading with the same values raises no event.</summary>
    /// <param name="condition">Gets the level, and the channel unless its reading can be from before a restart.</param>
    private static void Until(DriverSession session, ManualLevel level, Func<int?, DewChannel?, bool> condition) => Assert.True(SpinWait.SpinUntil(() =>
    {
        BoxSnapshot now = session.Snapshot;
        if (now is not { IsConnected: true } || now.Get(Polls.DewChannels) is not { Value: { } dew } reading) return false;
        bool isTold = level.See(dew.Channels[0], reading.Time, now.Identity, true);
        return condition(level.Value, isTold ? dew.Channels[0] : null);
    }, 60000));

    [Fact]
    public void After_a_restart_behind_the_driver_the_level_is_not_known()
    {
        DriverSession session = DewSession();
        var level = new ManualLevel();
        fake.Answers[":65#"] = "D,1,1,1,45,580,64";
        Until(session, level, (value, _) => value == 45);
        fake.Answers[":65#"] = "D,1,0,0,0,0,64";
        fake.Restart();
        Until(session, level, (value, channel) => value == null && channel is { Mode: DewMode.Off });
    }

    /// <summary>Then nothing tells the app that the box was identified again.</summary>
    [Fact]
    public void After_the_driver_was_gone_the_box_counts_as_started_again()
    {
        Nina(); // keeps the driver and its connection
        DriverSession session = DewSession();
        Eventually(() => session.Snapshot.Get(Polls.DewChannels) != null);
        BoxIdentity before = session.Snapshot.Identity!;
        isDriverGone = true;
        Eventually(() => session.Snapshot.Connection == ConnectionState.Reconnecting);
        isDriverGone = false;
        Eventually(() => session.Snapshot.IsConnected);
        Assert.NotSame(before, session.Snapshot.Identity);
    }

    /// <summary>The firmware behind the real driver: a reboot, 0 % from another program, a power cut and a pause.</summary>
    [SimulatorFact]
    public async Task The_manual_level_follows_the_simulator()
    {
        using var simulator = new Simulator();
        shared = new SharedBox(_ =>
        {
            var box = BoxSession.ForSimulator(simulator.Address);
            foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs, Polls.DewChannels }) box.Add(poll);
            return box;
        }, new FakeChosenBox());
        ISwitchV3 nina = Nina();
        DriverSession session = Session(serial: null, connect: false, pollMs: 500);
        session.Add(Polls.DewChannels);
        var level = new ManualLevel();
        Until(session, level, (_, channel) => channel is { State: PowerOutputState.Off });
        Assert.Equal("OK", nina.CommandString(":66,1,1,45#", true));
        Until(session, level, (value, _) => value == 45);

        BoxIdentity before = session.Snapshot.Identity!;
        Assert.True((await session.ExecuteAsync(":22#")).IsDone);
        Until(session, level, (value, channel) => !ReferenceEquals(before, session.Snapshot.Identity) && value == 45 && channel is { Mode: DewMode.Manual, Duty: 45 });

        Assert.Equal("OK", nina.CommandString(":66,1,1,0#", true));
        Until(session, level, (_, channel) => channel is { Mode: DewMode.Manual, Duty: 0 });
        Assert.Equal(0, level.Value); // the box tells that it is no pause

        Assert.Equal("OK", nina.CommandString(":66,1,1,45#", true));
        Until(session, level, (value, _) => value == 45);
        simulator.Tell("powercut");
        Until(session, level, (value, channel) => value == 0 && channel is { Mode: DewMode.Off, State: PowerOutputState.Off });
    }

    // ---------------------------------------------------------------- losses

    [Fact]
    public async Task An_unplugged_box_comes_back_by_itself()
    {
        DriverSession session = Session();
        BoxIdentity before = session.Snapshot.Identity!;
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        fake.Unplug();
        Eventually(() => session.Snapshot is { Connection: ConnectionState.Reconnecting, Problem: not null });
        Assert.NotNull(session.Snapshot.Get(Polls.Status)); // the last one, with its time
        CommandResult result = await session.ExecuteAsync(":62,2#");
        Assert.Equal((CommandOutcome.NotSent, true), (result.Outcome, result.IsConnectionLost));

        fake.OpenError = null;
        Eventually(() => session.Snapshot.IsConnected);
        Assert.NotSame(before, session.Snapshot.Identity); // it may have started again, so the reset information is asked again
        Assert.Equal(1, devicesMade);
    }

    [Fact]
    public void A_restart_behind_a_connection_that_stays_is_noticed()
    {
        DriverSession session = Session();
        BoxIdentity before = session.Snapshot.Identity!;
        fake.Restart();
        Eventually(() => !ReferenceEquals(before, session.Snapshot.Identity));
        Eventually(() => changedElsewhere == 1); // what was not saved is lost
    }

    /// <summary>The driver asks for the status itself. Without an answer it has no reading, so its snapshot does not say so.</summary>
    [Fact]
    public async Task What_the_driver_asks_in_vain_is_not_asked_by_this_session_too()
    {
        fake.Answers[":33#"] = null;
        Session();
        Eventually(() => traffic.Any(t => t is { Command: ":33#", Source: TrafficSource.Poll }));
        int before = raw.Count(c => c == ":33#"), seenBefore = traffic.Count;
        await Task.Delay(1500);
        Assert.Contains(traffic.Skip(seenBefore), t => t.Command == ":33#");
        Assert.Equal(before, raw.Count(c => c == ":33#"));
    }

    /// <summary>A poll that the driver does not repeat leaves room for the commands, also if it is never answered.</summary>
    [Fact]
    public async Task An_own_poll_without_an_answer_comes_again_only_after_a_pause()
    {
        fake.Answers[":88#"] = null;
        DriverSession session = Session(pollMs: 500);
        session.Add(Polls.Fan);
        for (int i = 0; i < 2; i++)
        {
            int asked = raw.Count(c => c == ":88#");
            Eventually(() => raw.Count(c => c == ":88#") > asked);
        }

        DateTimeOffset[] times() => [.. traffic.Where(t => t.Command == ":88#").Select(t => t.Time)];
        Eventually(() => times().Length >= 2);
        Assert.True(times()[1] - times()[0] > TimeSpan.FromMilliseconds(1200)); // 300 ms without an answer, then 1 s
        Assert.True((await session.ExecuteAsync(":62,2#")).IsDone); // a change asks for the other polls at once
    }

    [Fact]
    public async Task A_missed_answer_is_no_news_about_the_settings_but_a_restart_after_it_is()
    {
        DriverSession session = Session();
        BoxIdentity before = session.Snapshot.Identity!;
        fake.Answers[":88#"] = null;
        Assert.Equal(CommandOutcome.Unknown, (await session.ExecuteAsync(":88#")).Outcome);
        Eventually(() => session.Snapshot.Identity is { } now && !ReferenceEquals(before, now));
        Assert.True((await session.ExecuteAsync(":33#")).IsDone); // ends after a look at the log
        Assert.Equal(0, changedElsewhere);

        fake.Restart();
        Eventually(() => changedElsewhere == 1);
    }

    [Fact]
    public async Task A_driver_that_ends_is_started_again()
    {
        DriverSession session = Session();
        onAction = (_, parameters) => isDriverGone |= parameters == ":62,2#"; // not before: the session could notice the loss first and send nothing
        CommandResult result = await session.ExecuteAsync(":62,2#");
        Assert.Equal((CommandOutcome.Unknown, true), (result.Outcome, result.IsConnectionLost));
        Assert.Equal(ConnectionState.Reconnecting, session.Snapshot.Connection); // already when the result is there
        Eventually(() => session.Snapshot.Problem == "The driver does not start.");
        isDriverGone = false;
        Eventually(() => session.Snapshot.IsConnected);
        Assert.Equal(2, devicesMade);
    }

    [Fact]
    public void A_box_that_is_not_there_is_told_and_found_later()
    {
        shared = NewSharedBox(connectTimeoutMs: 1000); // too short for the others: a busy PC can need longer to connect
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        DriverSession session = Session(connect: false);
        Eventually(() => session.Snapshot.Problem?.Contains("COM5 does not exist.") == true);
        Assert.Equal(ConnectionState.Connecting, session.Snapshot.Connection);
        Eventually(() => devicesMade > 1); // the driver gives up after a time, the app does not
        fake.OpenError = null;
        Eventually(() => session.Snapshot.IsConnected);
    }

    [Fact]
    public void Another_box_than_the_wanted_one_is_not_used()
    {
        DriverSession session = Session("51AB00000099", connect: false);
        Eventually(() => session.Snapshot is { Connection: ConnectionState.Disconnected, Problem: not null });
        Assert.Contains("uses the UpBox " + FakeBox.Serial, session.Snapshot.Problem);
        Eventually(() => shared.Users == 0);
    }

    [Fact]
    public async Task Letting_go_frees_the_port_only_if_nobody_else_uses_the_box()
    {
        ISwitchV3 nina = Nina();
        DriverSession session = Session();
        session.Disconnect();
        Eventually(() => session.Snapshot.Connection == ConnectionState.Disconnected);
        Assert.Null(session.Snapshot.Problem);
        Assert.True(nina.Connected);
        Assert.Equal(CommandOutcome.NotSent, (await session.ExecuteAsync(":62,2#")).Outcome);

        session.Connect();
        Eventually(() => session.Snapshot.IsConnected);
        nina.Connected = false;
        session.Dispose();
        Assert.Equal((0, null), (shared.Users, shared.Snapshot));
        Assert.Equal(CommandOutcome.NotSent, (await session.ExecuteAsync(":62,2#")).Outcome);
        Assert.Empty(Changes(fake.Sent));
    }

    [Fact]
    public void An_answer_of_another_version_is_a_problem_and_no_crash()
    {
        var device = new Foreign();
        using var session = new DriverSession(() => device, null, new(30, 50));
        session.Connect();
        Eventually(() => session.Snapshot.Problem?.Contains("Install the same version of both") == true);
        Assert.False(session.Snapshot.IsConnected);
    }

    private sealed class Foreign : IDriverDevice
    {
        public bool Connecting => false;

        public void Connect()
        {
        }

        public void Disconnect()
        {
        }

        public string Action(string name, string parameters) => name == "UpBox:Log" ? "[]" : "{\"connection\": \"Dreaming\", \"devices\": 1, \"setupOpen\": false, \"problem\": null}";

        public void Dispose()
        {
        }
    }
}
