// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Text;
using ASCOM.DeviceInterface;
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
    private volatile bool isDriverGone;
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

        public string Action(string name, string parameters) => Call(() => device.Action(name, parameters));

        public void Dispose() => device.Dispose();

        private T Call<T>(Func<T> call)
        {
            if (test.isDriverGone) throw DriverCallException.Of(new System.Runtime.InteropServices.COMException("", unchecked((int)0x800706BA)));
            try { return call(); }
            catch (Exception e) { throw DriverCallException.Of(e); }
        }
    }

    private DriverSession Session(string? serial = FakeBox.Serial, bool connect = true)
    {
        var session = new DriverSession(() =>
        {
            if (isDriverGone) throw new DriverCallException("The driver does not start.", DriverFailure.Lost);
            devicesMade++;
            return new InProcess(this, new Switch(shared));
        }, serial, new(PollMs: 30, RetryMs: 50));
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
        using var goOn = new ManualResetEventSlim();
        shared.Turn.Wait(); // another program loads a Rig Profile
        Task<CommandResult> waiting;
        try
        {
            waiting = session.ExecuteAsync(":61,2,1#");
            Task<CommandResult> stopped = session.ExecuteAsync(":30#");
            Assert.True((await stopped).IsDone);
            Assert.False(waiting.IsCompleted);
        }
        finally { shared.Turn.Release(); }

        Assert.True((await waiting).IsDone);
        Assert.Equal([":30#", ":61,2,1#"], Changes(fake.Sent));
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

    [Fact]
    public async Task A_driver_that_ends_is_started_again()
    {
        DriverSession session = Session();
        isDriverGone = true;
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
