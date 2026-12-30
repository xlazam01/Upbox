// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>The contract with the Control App and raw commands (#417). README, "Actions and raw commands", describes it.</summary>
public sealed class ActionsTests : IDisposable
{
    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly List<Switch> devices = [];
    private readonly SharedBox shared;
    private int pollMs = 50;
    private Func<long>? clock; // of the session, instead of the real one

    public ActionsTests()
    {
        fake.Answers[":40#"] = "H,250,3300,,,0,0,,,0,0,0";
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = n == 1 ? "1" : "0";
        }

        // Would the driver let it through, the box would do it.
        foreach (string command in new[] { ":31#", ":61,1,0,F#", ":61,2,0,F#", ":61,2,1#", ":30#", ":34,0#", ":62,2#", ":67,1#" }) fake.Answers[command] = "OK";

        shared = new SharedBox(_ =>
        {
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: pollMs), clock);
            session.Add(Polls.Status);
            session.Add(Polls.PowerOutputs);
            return session;
        }, new FakeChosenBox());
    }

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private ISwitchV3 Device(SharedBox? box = null)
    {
        devices.Add(new Switch(box ?? shared));
        return devices.Last();
    }

    private ISwitchV3 Connected(SharedBox? box = null)
    {
        ISwitchV3 device = Device(box);
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 5000));

    private static JsonObject Run(ISwitchV3 device, string action, string parameters = "") => (JsonObject)Json.Parse(device.Action(action, parameters));

    private static object? Get(object json, string name)
    {
        object value = ((JsonObject)json).Single(m => m.Key == name).Value;
        return value is JsonToken token ? token.Text == "null" ? null : token.Text : value;
    }

    private static void AssertResult(object json, string outcome, string answer = "", string errorCode = "0", string message = "")
    {
        Assert.Equal((outcome, answer, errorCode), (Get(json, "outcome"), Get(json, "answer"), Get(json, "errorCode")));
        if (message == "") Assert.Equal("", Get(json, "message"));
        else Assert.Contains(message, (string)Get(json, "message")!);
    }

    private string[] SentByPrograms => [.. fake.Sent.Where(c => !c.StartsWith(":51,po.", StringComparison.Ordinal) && !c.StartsWith(":51,dew.", StringComparison.Ordinal) && c is not (":25#" or ":32#" or ":33#" or ":40#" or ":60#" or ":63#" or ":65#" or ":90#"))];

    // ---------------------------------------------------------------- the list

    [Fact]
    public void Every_device_lists_the_same_actions_and_knows_them_in_any_case()
    {
        string[] expected =
        [
            "UpBox:Snapshot", "UpBox:Log", "UpBox:HaltAll", "UpBox:ClearFaults", "UpBox:SetSetting", "UpBox:Raw", "UpBox:RawSequence", "UpBox:ForceOutputOff",
        ];
        foreach (Device entry in Devices.All)
        {
            using DeviceBase device = entry.Create(shared);
            Assert.Equal(expected, device.SupportedActions.Cast<string>());
        }

        AssertResult(Run(Connected(), "upbox:haltall"), "Done", "OK");
        string unknown = Assert.ThrowsAny<ActionNotImplementedException>(() => Device().Action("UpBox:FirmwareUpdate", "")).Message;
        Assert.Equal("Action UpBox:FirmwareUpdate is not implemented in this driver.", unknown);
        Assert.ThrowsAny<ActionNotImplementedException>(() => Device().Action(null!, null!));
    }

    [Fact]
    public void Without_a_connection_only_the_snapshot_and_the_log_work_and_open_no_port()
    {
        ISwitchV3 device = Device();

        JsonObject snapshot = Run(device, "UpBox:Snapshot");
        Assert.Equal("Disconnected", Get(snapshot, "connection"));
        Assert.Equal("0", Get(snapshot, "devices"));
        Assert.Null(Get(snapshot, "identity"));
        Assert.Empty((JsonObject)Get(snapshot, "readings")!);
        Assert.Equal("[]", device.Action("UpBox:Log", "").Trim());
        foreach (string action in device.SupportedActions.Cast<string>().Except(["UpBox:Snapshot", "UpBox:Log"]))
            Assert.Throws<NotConnectedException>(() => device.Action(action, ""));
        Assert.Throws<NotConnectedException>(() => device.CommandString(":33#", true));
        Assert.Equal(0, fake.Openings);
    }

    // ---------------------------------------------------------------- snapshot and log

    [Fact]
    public void The_snapshot_has_the_box_its_answers_and_who_uses_it()
    {
        fake.Answers[":51,po.2.name#"] = "Camera";
        fake.Answers[":40#"] = "ERR,14";
        ISwitchV3 device = Connected(), other = Connected();

        JsonObject snapshot = Run(device, "UpBox:Snapshot");

        Assert.Equal("Connected", Get(snapshot, "connection"));
        Assert.Equal("COM5", Get(snapshot, "address"));
        Assert.Null(Get(snapshot, "problem"));
        Assert.Equal(device.DriverVersion, Get(snapshot, "driverVersion"));
        Assert.Equal("2", Get(snapshot, "devices"));
        Assert.Equal("false", Get(snapshot, "setupOpen"));
        object identity = Get(snapshot, "identity")!;
        Assert.Equal(("BASE1", "FW0.1.0", FakeBox.Serial, "31"),
            (Get(identity, "model"), Get(identity, "firmware"), Get(identity, "serial"), Get(identity, "capabilities")));
        object readings = Get(snapshot, "readings")!;
        Assert.Equal("S,1,0,1,0", Get(Get(readings, ":33#")!, "answer"));
        Assert.Equal("P,3,1,,0,,0,", Get(Get(readings, ":60#")!, "answer"));
        Assert.Equal("Camera", Get(Get(readings, ":51,po.2.name#")!, "answer"));
        var time = DateTimeOffset.Parse((string)Get(Get(readings, ":33#")!, "time")!);
        Assert.InRange(time, DateTimeOffset.UtcNow.AddMinutes(-1), DateTimeOffset.UtcNow.AddSeconds(1));

        other.Disconnect();
        using (new Setup(shared, () => [], ""))
        {
            snapshot = Run(device, "UpBox:Snapshot");
            Assert.Equal(("1", "true"), (Get(snapshot, "devices"), Get(snapshot, "setupOpen")));
        }
    }

    [Fact]
    public void The_snapshot_shows_a_refused_reading_as_the_box_sent_it()
    {
        fake.Answers[":33#"] = "ERR,14";

        object readings = Get(Run(Connected(), "UpBox:Snapshot"), "readings")!;

        Assert.Equal("ERR,14", Get(Get(readings, ":33#")!, "answer"));
    }

    [Fact]
    public void The_snapshot_tells_why_the_connection_is_lost()
    {
        ISwitchV3 device = Connected();
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
        fake.Unplug();
        Eventually(() => !device.Connected);

        JsonObject snapshot = Run(device, "UpBox:Snapshot");

        Assert.Equal("Reconnecting", Get(snapshot, "connection"));
        Assert.Contains("COM5", (string)Get(snapshot, "problem")!);
        Assert.Throws<NotConnectedException>(() => device.CommandString(":33#", true));
        Assert.Throws<NotConnectedException>(() => device.Action("UpBox:Raw", ":33#"));
    }

    [Fact]
    public void The_log_has_the_traffic_of_all_programs_after_a_number()
    {
        ISwitchV3 app = Connected(), nina = Connected();
        nina.CommandString(":61,2,1#", true);

        var all = (List<object>)Json.Parse(app.Action("UpBox:Log", ""));

        List<long> numbers = [.. all.Select(e => long.Parse((string)Get(e, "seq")!))];
        Assert.Equal(numbers.OrderBy(n => n).Distinct(), numbers);
        Assert.Contains(all, e => (string)Get(e, "source")! == "Connection" && (string)Get(e, "command")! == ":32#");
        Assert.Contains(all, e => (string)Get(e, "source")! == "Poll" && (string)Get(e, "command")! == ":33#");
        object switched = all.Single(e => (string)Get(e, "source")! == "Command");
        Assert.Equal((":61,2,1#", "Ok", "OK"), (Get(switched, "command"), Get(switched, "kind"), Get(switched, "answer")));
        Assert.True(int.Parse((string)Get(switched, "milliseconds")!) >= 0);
        DateTimeOffset.Parse((string)Get(switched, "time")!);

        string last = (string)Get(switched, "seq")!;
        app.CommandString(":30#", true);
        var later = (List<object>)Json.Parse(app.Action("UpBox:Log", last));
        Assert.All(later, e => Assert.True(long.Parse((string)Get(e, "seq")!) > long.Parse(last)));
        Assert.Equal(":30#", Get(later.Single(e => (string)Get(e, "source")! == "Command"), "command"));

        Assert.Throws<InvalidValueException>(() => app.Action("UpBox:Log", "yesterday"));
    }

    [Fact]
    public void Polling_does_not_push_the_commands_out_of_the_log()
    {
        var log = new TrafficLog();
        void Add(TrafficSource source, string command) => log.Add(new(DateTimeOffset.UtcNow, source, command, new(ReplyKind.Ok, "OK"), 1));

        Add(TrafficSource.Command, ":30#");
        for (int i = 0; i < 3000; i++) Add(TrafficSource.Poll, ":33#");
        Assert.Equal(1 + TrafficLog.Capacity, log.After(0).Count);
        Assert.Equal((1L, ":30#"), (log.After(0)[0].Number, log.After(0)[0].Traffic.Command));
        Assert.Equal(3001, log.After(3000).Single().Number);

        for (int i = 0; i < 3000; i++) Add(TrafficSource.Command, ":25#");
        Assert.Equal(2 * TrafficLog.Capacity, log.After(0).Count);
    }

    // ---------------------------------------------------------------- raw commands

    [Fact]
    public void CommandString_gives_the_answer_of_the_box()
    {
        ISwitchV3 device = Connected();

        Assert.Equal("S,1,0,1,0", device.CommandString(":33#", true));
        Assert.Equal("OK", device.CommandString(":61,2,1#", false));
        Assert.Equal(new MethodNotImplementedException("CommandBlind").Message,
            Assert.Throws<MethodNotImplementedException>(() => device.CommandBlind(":30#", true)).Message);
        Assert.Equal(new MethodNotImplementedException("CommandBool").Message,
            Assert.Throws<MethodNotImplementedException>(() => device.CommandBool(":30#", true)).Message);
        Assert.DoesNotContain(":30#", fake.Sent);
    }

    [Theory] // the mapping of #292
    [InlineData(7, typeof(InvalidValueException))]
    [InlineData(8, typeof(ASCOM.InvalidOperationException))]
    [InlineData(9, typeof(ASCOM.InvalidOperationException))]
    [InlineData(12, typeof(ASCOM.InvalidOperationException))]
    [InlineData(14, typeof(ValueNotSetException))]
    [InlineData(17, typeof(ASCOM.InvalidOperationException))]
    [InlineData(18, typeof(ASCOM.InvalidOperationException))]
    [InlineData(19, typeof(ASCOM.InvalidOperationException))]
    [InlineData(21, typeof(ASCOM.InvalidOperationException))]
    [InlineData(22, typeof(DriverException))]
    [InlineData(23, typeof(ASCOM.InvalidOperationException))]
    public void What_the_box_refuses_is_an_error_with_the_reason(int code, Type error)
    {
        fake.Answers[":71,1,500#"] = "ERR," + code;
        ISwitchV3 device = Connected();

        Exception thrown = Assert.Throws(error, () => device.CommandString(":71,1,500#", true));

        Assert.Contains(BoxError.Describe(code), thrown.Message);
        AssertResult(Run(device, "UpBox:Raw", ":71,1,500#"), "Refused", "ERR," + code, code.ToString(), BoxError.Describe(code));
    }

    [Fact]
    public void A_raw_command_without_an_answer_is_unknown_and_not_repeated()
    {
        fake.Answers[":61,2,1#"] = null;
        ISwitchV3 device = Connected();

        Assert.Contains("may or may not", Assert.Throws<DriverException>(() => device.CommandString(":61,2,1#", true)).Message);
        Assert.Single(SentByPrograms);
        AssertResult(Run(device, "UpBox:Raw", ":61,2,1#"), "Unknown", message: "may or may not");
    }

    [Theory]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("33")]
    [InlineData(":33#:31#")]
    [InlineData(":33#\n")]
    public void What_is_not_one_command_is_not_sent(string? command)
    {
        ISwitchV3 device = Connected();

        Assert.Throws<InvalidValueException>(() => device.CommandString(command!, true));
        AssertResult(Run(device, "UpBox:Raw", command!), "NotSent", message: "command");
        Assert.Empty(SentByPrograms);
    }

    /// <summary>Also in spellings that this firmware does not take, because another one could.</summary>
    [Theory]
    [InlineData(":31#", "firmware update")]
    [InlineData(":31,1#", "firmware update")]
    [InlineData(":31 #", "firmware update")]
    [InlineData(":61,1,0,F#", "protected")]
    [InlineData(":61 1,0,F#", "protected")]
    [InlineData(":611,0,F#", "protected")]
    [InlineData(":61,1,0,f#", "protected")]
    [InlineData(":61,1, 0, F #", "protected")]
    [InlineData(":61,2,0,F#", "protected")] // the protection can change until the command arrives
    public void The_two_refused_commands_never_reach_the_box(string command, string reason)
    {
        ISwitchV3 device = Connected();

        Assert.Contains(reason, Assert.Throws<ASCOM.InvalidOperationException>(() => device.CommandString(command, true)).Message);
        Assert.Contains(reason, Assert.Throws<ASCOM.InvalidOperationException>(() => device.CommandString(command, false)).Message);
        AssertResult(Run(device, "UpBox:Raw", command), "NotSent", message: reason);
        var sequence = (List<object>)Json.Parse(device.Action("UpBox:RawSequence", ":30#\n" + command));
        AssertResult(sequence.Single(), "NotSent", message: reason);

        Assert.Equal("OK", device.CommandString(":61,2,1#", true)); // the box still listens
        Assert.Equal([":61,2,1#"], SentByPrograms);
    }

    /// <summary>The settings of all other programs would go into the open load and be lost.</summary>
    [Theory]
    [InlineData(":54,Esprit,1#")]
    [InlineData(":54 Esprit,1#")]
    [InlineData(":54Esprit,1#")]
    [InlineData(":54#")]
    public void A_profile_load_begins_only_in_a_sequence(string begin)
    {
        fake.Answers[begin] = fake.Answers[":56#"] = "OK";
        ISwitchV3 device = Connected();

        Assert.Contains("UpBox:RawSequence", Assert.Throws<ASCOM.InvalidOperationException>(() => device.CommandString(begin, true)).Message);
        Assert.Contains("UpBox:RawSequence", Assert.Throws<ASCOM.InvalidOperationException>(() => device.CommandString(begin, false)).Message);
        AssertResult(Run(device, "UpBox:Raw", begin), "NotSent", message: "UpBox:RawSequence");
        Assert.Empty(SentByPrograms);

        var sequence = (List<object>)Json.Parse(device.Action("UpBox:RawSequence", begin + "\n:56#"));
        Assert.All(sequence, r => Assert.Equal("Done", Get(r, "outcome")));
        Assert.Equal([begin, ":56#"], SentByPrograms);
    }

    [Fact]
    public void A_single_begin_of_a_profile_load_is_in_the_log_file_once()
    {
        const string begin = ":54,Log417,1#";
        ISwitchV3 device = Connected();

        Assert.Contains("UpBox:RawSequence", Assert.Single(Logged(begin, () => Assert.ThrowsAny<Exception>(() => device.CommandString(begin, true)))));
        Assert.Contains("UpBox:RawSequence", Assert.Single(Logged(begin, () => device.Action("UpBox:Raw", begin))));
    }

    [Fact]
    public void A_protected_output_goes_off_only_with_the_action_for_it()
    {
        ISwitchV3 device = Connected();

        foreach (string output in new[] { "", "0", "5", "1,0", "x", "+1" })
            Assert.Throws<InvalidValueException>(() => device.Action("UpBox:ForceOutputOff", output));
        Assert.Empty(SentByPrograms);

        AssertResult(Run(device, "UpBox:ForceOutputOff", "1"), "Done", "OK");
        Assert.Equal([":61,1,0,F#"], SentByPrograms);
    }

    // ---------------------------------------------------------------- what wins over all that waits (decision 12 in #367)

    private static Task<T> Start<T>(Func<T> call) => Task.Factory.StartNew(call, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);

    /// <summary>Starts a call that waits for its turn behind all others, and returns when it has its place.</summary>
    private Task<string> Waits(Func<string> call)
    {
        int before = shared.Turn.Waiting;
        Task<string> task = Start(call);
        Eventually(() => shared.Turn.Waiting == before + 1);
        return task;
    }

    [Theory]
    [InlineData("UpBox:ForceOutputOff", "1", ":61,1,0,F#", ":61,1,1#")] // protected
    [InlineData("UpBox:ForceOutputOff", "2", ":61,2,0,F#", ":61,2,1#")]
    public async Task It_goes_at_once_and_again_after_what_was_waiting(string action, string parameters, string stop, string start)
    {
        fake.Answers[start] = "OK";
        int waiting = -1; // when the first command comes
        fake.OnCommand = command =>
        {
            if (command == stop && waiting < 0) waiting = shared.Turn.Waiting;
        };
        ISwitchV3 device = Connected(), other = Connected();
        shared.Turn.Wait();
        Task<string> earlier = Waits(() => other.CommandString(start, true));
        Task<string> stopping = Waits(() => device.Action(action, parameters));
        Eventually(() => SentByPrograms.SequenceEqual([stop])); // while the turn is still taken
        Eventually(() => waiting == 2); // it had its place before, so nothing that comes after it can pass
        Task<string> later = Waits(() => other.CommandString(start, true));
        Assert.False(stopping.IsCompleted);

        shared.Turn.Release();
        await Task.WhenAll(earlier, stopping, later);
        Assert.Equal([stop, start, stop, start], SentByPrograms);
        AssertResult(Json.Parse(await stopping), "Done", "OK");
    }

    [Fact]
    public async Task An_output_that_was_forced_off_stays_off_when_its_switch_was_waiting()
    {
        ISwitchV3 device = Connected(), other = Connected();
        shared.Turn.Wait();
        other.SetAsync(1, true);
        Task<string> forced = Waits(() => device.Action("UpBox:ForceOutputOff", "2"));
        Eventually(() => SentByPrograms.Length == 1);
        shared.Turn.Release();
        await forced;
        Assert.Equal([":61,2,0,F#", ":61,2,1#", ":61,2,0,F#"], SentByPrograms);
    }

    /// <summary>It never waits, in whichever way a program asks for it. What waited moves nothing afterwards (#514).</summary>
    [Theory]
    [InlineData("UpBox:HaltAll")]
    [InlineData("UpBox:Raw")]
    [InlineData("CommandString")]
    public async Task A_halt_goes_at_once_and_no_move_that_was_waiting_comes_after_it(string way)
    {
        string[] moves = [":71,1,5000#", ":81,1#"];
        foreach (string command in moves) fake.Answers[command] = "OK";
        ISwitchV3 device = Connected(), other = Connected();
        void Halt()
        {
            if (way == "CommandString") Assert.Equal("OK", device.CommandString(":30#", true));
            else AssertResult(Run(device, way, way == "UpBox:Raw" ? ":30#" : ""), "Done", "OK");
        }

        shared.Turn.Wait();
        Task<string> move = Waits(() => other.Action("UpBox:Raw", moves[0])), on = Waits(() => other.CommandString(":61,2,1#", true));
        Task<string> sequence = Waits(() => other.Action("UpBox:RawSequence", ":34,0#\n" + moves[1] + "\n:62,2#"));
        Task<string> text = Waits(() => Assert.Throws<ASCOM.DriverException>(() => other.CommandString(moves[1], true)).Message);
        Task<string> own = Waits(() => device.Action("UpBox:Raw", moves[1])); // of the program that halts
        Task halts = Task.Run(() =>
        {
            Halt();
            Halt();
        });
        bool areAtOnce = await Task.WhenAny(halts, Task.Delay(60000)) == halts; // while the turn is still taken
        if (!areAtOnce) shared.Turn.Release();
        await halts;
        Assert.True(areAtOnce);
        Task<string> later = Waits(() => other.CommandString(moves[0], true));
        Assert.Equal([":30#", ":30#"], SentByPrograms);

        shared.Turn.Release();
        await Task.WhenAll(move, on, sequence, text, own, later);
        Assert.Contains("all motion was stopped after", await text);
        AssertResult(Json.Parse(await own), "NotSent", message: "all motion was stopped after");
        Assert.Equal([":30#", ":30#", ":61,2,1#", ":34,0#", moves[0]], SentByPrograms);
        AssertResult(Json.Parse(await move), "NotSent", message: "all motion was stopped after");
        var results = (List<object>)Json.Parse(await sequence);
        Assert.Equal(2, results.Count);
        AssertResult(results[1], "NotSent", message: "all motion was stopped after");
    }

    /// <summary>For a program that lets its moves wait in a queue of its own.</summary>
    [Fact]
    public void A_move_can_say_how_many_halts_its_program_knew()
    {
        string move = ":71,1,5000#";
        fake.Answers[move] = "OK";
        ISwitchV3 device = Connected(), other = Connected();
        string Known() => (string)Get(Run(device, "UpBox:Snapshot"), "halts")!;
        string before = Known();
        string after = (string)Get(Run(other, "UpBox:HaltAll"), "halts")!;
        Assert.Equal(after, Known());
        AssertResult(Run(device, "UpBox:Raw", move + "\n" + before), "NotSent", message: "all motion was stopped after");
        AssertResult(Run(device, "UpBox:Raw", ":61,2,1#\n" + before), "Done", "OK"); // an output is no motion
        AssertResult(Run(device, "UpBox:Raw", move + "\n" + after), "Done", "OK");
        AssertResult(Run(device, "UpBox:Raw", move + "\n:71,2,5#"), "NotSent", message: "plain ASCII"); // still one command only
        Assert.Equal([":30#", ":61,2,1#", move], SentByPrograms);
    }

    [Fact]
    public void A_halt_in_a_sequence_does_not_stop_the_moves_after_it()
    {
        fake.Answers[":71,1,5000#"] = "OK";
        ISwitchV3 device = Connected();
        var results = (List<object>)Json.Parse(device.Action("UpBox:RawSequence", ":71,1,5000#\n:30#\n:71,1,5000#"));
        Assert.All(results, r => AssertResult(r, "Done", "OK"));
        Assert.Equal([":71,1,5000#", ":30#", ":71,1,5000#"], SentByPrograms);
    }

    [Fact]
    public void A_halt_without_an_answer_is_not_reported_as_done()
    {
        fake.Answers[":30#"] = null;
        AssertResult(Run(Connected(), "UpBox:HaltAll"), "Unknown", message: "did not answer");
    }

    /// <summary>The sequence switches on and moves. It ends at the first move after the halt.</summary>
    [Fact]
    public async Task Nothing_of_a_sequence_moves_after_a_halt_or_switches_on_after_the_second_force_off()
    {
        string[] sequence = [":61,2,1#", ":61,2,1#", ":71,1,5000#", ":61,2,1#"];
        fake.Answers[":71,1,5000#"] = "OK";
        using var started = new ManualResetEventSlim();
        ISwitchV3 device = Connected(), other = Connected();
        int before = shared.Halts;
        bool areWaiting = false;
        fake.OnCommand = command =>
        {
            if (command != ":61,2,1#" || started.IsSet) return;
            started.Set();
            areWaiting = SpinWait.SpinUntil(() => shared.Halts > before && shared.Turn.Waiting == 1, Waiting.LimitMs);
            Thread.Sleep(500); // the halt waits for the box, the force off has its place, and now it has sent its command too
        };
        Task<string> running = Start(() => other.Action("UpBox:RawSequence", string.Join("\n", sequence)));
        Assert.True(started.Wait(5000));
        Task<string> halt = Start(() => device.Action("UpBox:HaltAll", "")), off = Start(() => device.Action("UpBox:ForceOutputOff", "2"));
        await Task.WhenAll(running, halt, off);
        Assert.True(areWaiting, "the halt and the force off did not come during the first command");

        Assert.Equal([":61,2,1#", ":30#"], SentByPrograms.Take(2));
        Assert.Equal([":61,2,1#", ":61,2,0,F#", ":61,2,1#", ":61,2,0,F#"], SentByPrograms.Where(c => c != ":30#"));
    }

    /// <param name="second">The answer to the second command. Null is silence, and "lost" a connection that is lost before.</param>
    [Theory]
    [InlineData("OK", "OK", "Done", "0", "")]
    [InlineData("OK", "ERR,19", "Refused", "19", "It was done at once, but not again")]
    [InlineData("OK", null, "Unknown", "0", "It was done at once, but not again")]
    [InlineData("OK", "lost", "Unknown", "0", "It was done at once, but not again")]
    [InlineData("ERR,19", "OK", "Done", "0", "")] // the second one has the last word
    [InlineData("ERR,19", "lost", "Refused", "19", "12 V")]
    public async Task The_result_is_that_of_the_second_command(string first, string? second, string outcome, string errorCode, string message)
    {
        const string stop = ":61,1,0,F#";
        fake.Answers[stop] = first;
        ISwitchV3 device = Connected();
        shared.Turn.Wait();
        Task<string> stopping = Waits(() => device.Action("UpBox:ForceOutputOff", "1"));
        Eventually(() => SentByPrograms.Length == 1);
        Eventually(() => device.Action("UpBox:Log", "").Contains(stop)); // the answer has come
        if (second == "lost")
        {
            fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
            fake.Unplug();
            Eventually(() => !device.Connected || !shared.Snapshot!.IsConnected);
        }
        else fake.Answers[stop] = second;

        shared.Turn.Release();
        await stopping;
        AssertResult(Json.Parse(await stopping), outcome, second == "OK" ? "OK" : errorCode == "19" ? "ERR,19" : "", errorCode, message);
        Assert.Equal(Enumerable.Repeat(stop, second == "lost" ? 1 : 2), SentByPrograms);
        Task free = shared.Turn.WaitAsync();
        Assert.True(free.IsCompleted);
        shared.Turn.Release();
    }

    // ---------------------------------------------------------------- the log file

    /// <summary>What goes to the log file about a command. The other tests write at the same time.</summary>
    private static string[] Logged(string about, Action act)
    {
        var lines = new System.Collections.Concurrent.ConcurrentQueue<string>();
        void Add(string line)
        {
            if (line.Contains(about)) lines.Enqueue(line);
        }

        Log.Written += Add;
        try { act(); }
        finally { Log.Written -= Add; }
        return [.. lines];
    }

    [Theory]
    [InlineData(":31,417#", "firmware update")]
    [InlineData(":61,417,0,F#", "protected")]
    [InlineData(":417", "looks like")]
    public void A_command_that_the_driver_does_not_send_is_in_the_log_file_once(string command, string reason)
    {
        ISwitchV3 device = Connected();
        Action[] ways =
        [
            () => Assert.ThrowsAny<Exception>(() => device.CommandString(command, true)),
            () => device.Action("UpBox:Raw", command),
            () => device.Action("UpBox:RawSequence", ":25#\n" + command),
        ];

        Assert.All(ways, way => Assert.Contains(reason, Assert.Single(Logged(command, way))));
    }

    [Fact]
    public void A_question_is_in_the_log_file_when_it_is_refused_but_not_every_second()
    {
        const string question = ":51,log.417#";
        ISwitchV3 device = Connected();
        void Ask(string? answer, int times = 1)
        {
            fake.Answers[question] = answer;
            for (int i = 0; i < times; i++) device.Action("UpBox:Raw", question);
        }

        Assert.Empty(Logged(question, () => Ask("1", 2)));
        Assert.Contains(BoxError.Describe(7), Assert.Single(Logged(question, () => Ask("ERR,7", 3)))); // a program can repeat it like a poll
        Assert.Contains(BoxError.Describe(19), Assert.Single(Logged(question, () => Ask("ERR,19"))));
        Assert.Contains("did not answer", Assert.Single(Logged(question, () => Ask(null))));
        Assert.Empty(Logged(question, () => Ask("1")));
        Assert.Single(Logged(question, () => Ask("ERR,7")));
        Assert.Single(Logged(question, () => Assert.ThrowsAny<Exception>(() => { Ask("ERR,14", 0); device.CommandString(question, true); })));
    }

    // ---------------------------------------------------------------- settings and Rig Profiles

    [Fact]
    public void A_setting_changed_as_a_raw_command_shows_up_in_all_programs()
    {
        fake.OnCommand = command =>
        {
            if (command == ":52,po.2.name,Camera#") fake.Answers[":51,po.2.name#"] = "Camera";
            if (command == ":52,po.2.protect,1#") fake.Answers[":51,po.2.protect#"] = "1";
        };
        fake.Answers[":52,po.2.name,Camera#"] = fake.Answers[":52,po.2.protect,1#"] = "OK";
        ISwitchV3 nina = Connected(), polaris = Connected(), app = Connected();
        ISwitchV3[] all = [nina, polaris, app];

        nina.CommandString(":52,po.2.name,Camera#", true);
        nina.CommandString(":52,po.2.protect,1#", true);

        Eventually(() => all.All(p => p.GetSwitchName(1) == "Camera" && !p.CanWrite(1)));
        Assert.Equal("Camera", Get(Get(Get(Run(app, "UpBox:Snapshot"), "readings")!, ":51,po.2.name#")!, "answer"));
        var log = (List<object>)Json.Parse(app.Action("UpBox:Log", ""));
        Assert.Contains(log, e => (string)Get(e, "command")! == ":52,po.2.name,Camera#"); // so the app knows what to read again
    }

    [Fact]
    public void SetSetting_names_the_setting_at_fault()
    {
        fake.Answers[":52,mot.1.hold_ma,900#"] = "ERR,22";
        fake.Answers[":58#"] = "mot.1.run_ma";
        fake.Answers[":52,box.name,#"] = "OK";
        ISwitchV3 device = Connected();

        JsonObject refused = Run(device, "UpBox:SetSetting", "mot.1.hold_ma,900");
        Assert.Equal(("Refused", "22", "mot.1.run_ma"), (Get(refused, "outcome"), Get(refused, "errorCode"), Get(refused, "keyAtFault")));
        Assert.Contains("mot.1.run_ma", (string)Get(refused, "message")!);

        JsonObject done = Run(device, "UpBox:SetSetting", "box.name,"); // an empty text
        Assert.Equal(("Done", "0", null, ""), (Get(done, "outcome"), Get(done, "errorCode"), Get(done, "keyAtFault"), Get(done, "message")));

        Assert.Throws<InvalidValueException>(() => device.Action("UpBox:SetSetting", "box.name"));
        Assert.Equal("NotSent", Get(Run(device, "UpBox:SetSetting", "box.name,a#:31#"), "outcome"));
        Assert.Equal([":52,mot.1.hold_ma,900#", ":58#", ":52,box.name,#"], SentByPrograms);
    }

    [Fact]
    public void A_sequence_stops_at_the_first_command_that_is_not_done()
    {
        fake.Answers[":54,Esprit,1#"] = fake.Answers[":52,po.2.name,Camera#"] = "OK";
        fake.Answers[":52,po.9.name,x#"] = "ERR,7";
        ISwitchV3 device = Connected();

        var results = (List<object>)Json.Parse(device.Action("UpBox:RawSequence", ":54,Esprit,1#\r\n:52,po.2.name,Camera#\n:52,po.9.name,x#\n:55,00000000#\n"));

        Assert.Equal(3, results.Count);
        AssertResult(results[1], "Done", "OK");
        AssertResult(results[2], "Refused", "ERR,7", "7", BoxError.Describe(7));
        Assert.DoesNotContain(":55,00000000#", fake.Sent);
        Assert.Throws<InvalidValueException>(() => device.Action("UpBox:RawSequence", " \n"));
    }

    /// <summary>While a Rig Profile is loaded, every :52 goes into it (PROTOCOL section 4), also one of another program.</summary>
    [Fact]
    public async Task Nothing_of_another_program_gets_into_a_sequence_except_a_halt()
    {
        using var started = new ManualResetEventSlim();
        foreach (string command in new[] { ":54,Esprit,1#", ":52,po.2.name,A#", ":52,po.3.name,B#", ":55,00000000#", ":52,po.2.retry,1#", ":52,po.3.retry,1#" })
            fake.Answers[command] = "OK";
        ISwitchV3 app = Connected(), nina = Connected();
        int before = shared.Halts;
        bool areWaiting = false;
        fake.OnCommand = command =>
        {
            if (command != ":54,Esprit,1#") return;
            started.Set();
            areWaiting = SpinWait.SpinUntil(() => shared.Halts > before && shared.Turn.Waiting == 2, Waiting.LimitMs); // the driver has all the others now
        };

        Task load = Task.Run(() => app.Action("UpBox:RawSequence", ":54,Esprit,1#\n:52,po.2.name,A#\n:52,po.3.name,B#\n:55,00000000#"));
        Assert.True(started.Wait(5000));
        Task raw = Task.Run(() => nina.CommandString(":52,po.2.retry,1#", true));
        Task setting = Task.Run(() => nina.Action("UpBox:SetSetting", "po.3.retry,1"));
        Task halt = Task.Run(() => nina.Action("UpBox:HaltAll", ""));
        await Task.WhenAll(load, raw, setting, halt);
        Assert.True(areWaiting, "the other commands did not come during the load");

        List<string> sent = [.. SentByPrograms];
        Assert.InRange(sent.IndexOf(":30#"), 1, 3);
        Assert.Equal(1, sent.RemoveAll(c => c == ":30#"));
        Assert.Equal([":54,Esprit,1#", ":52,po.2.name,A#", ":52,po.3.name,B#", ":55,00000000#"], sent.Take(4));
        Assert.Equal(6, sent.Count);
    }

    /// <summary>Otherwise the box answers OK to the other program, and its setting is lost with the load.</summary>
    [Fact]
    public async Task A_load_that_fails_is_closed_before_another_program_gets_its_turn()
    {
        using var failing = new ManualResetEventSlim();
        fake.OnCommand = command =>
        {
            if (command != ":52,po.9.name,x#") return;
            failing.Set();
            Thread.Sleep(200); // time for the other one to wait for its turn
        };
        fake.Answers[":54,Esprit,1#"] = fake.Answers[":56#"] = fake.Answers[":52,po.2.name,Nina#"] = "OK";
        fake.Answers[":52,po.9.name,x#"] = "ERR,7";
        ISwitchV3 app = Connected(), nina = Connected();

        Task<string> load = Task.Run(() => app.Action("UpBox:RawSequence", ":54,Esprit,1#\n:52,po.9.name,x#\n:55,00000000#"));
        Assert.True(failing.Wait(5000));
        Task<string> raw = Task.Run(() => nina.CommandString(":52,po.2.name,Nina#", true));

        var results = (List<object>)Json.Parse(await load);
        Assert.Equal("OK", await raw);
        Assert.Equal([":54,Esprit,1#", ":52,po.9.name,x#", ":56#", ":52,po.2.name,Nina#"], SentByPrograms);
        Assert.Equal(2, results.Count);
        AssertResult(results[1], "Refused", "ERR,7", "7", BoxError.Describe(7));
    }

    [Theory]
    [InlineData(":54,A,1#|:55,00000000#", "OK", "OK", false)]
    [InlineData(":54,A,1#|:55,00000000#", "OK", "ERR,20", true)]
    [InlineData(":54,A,1#|:55,00000000#", "ERR,19", "OK", false)] // the box has dropped it itself
    [InlineData(":54,A,1#|:55,00000000#", null, "OK", true)] // it may be open
    [InlineData(":54,A,1#|:30#", "OK", "OK", true)]
    [InlineData(":54,A,1#|:56#", "OK", "OK", false)]
    [InlineData(":30#|:61,2,1#", "OK", "OK", false)]
    public void A_sequence_leaves_no_load_open(string commands, string? begin, string commit, bool closed)
    {
        fake.Answers[":54,A,1#"] = begin;
        fake.Answers[":55,00000000#"] = commit;
        fake.Answers[":56#"] = "OK";

        Connected().Action("UpBox:RawSequence", commands.Replace('|', '\n'));

        string[] expected = [.. commands.Split('|').Take(begin == "OK" ? 2 : 1)];
        Assert.Equal(closed ? [.. expected, ":56#"] : expected, SentByPrograms);
    }

    /// <summary>The restart has closed the load, so what follows would change the settings that run now.</summary>
    [Theory]
    [InlineData(true)] // the next poll is refused, and the box is identified again
    [InlineData(false)] // the answer to the poll is missing: the box is identified again before the next command
    public void A_load_ends_when_the_box_may_have_restarted_behind_an_open_port(bool refused)
    {
        fake.Answers[":54,A,1#"] = fake.Answers[":52,po.2.name,B#"] = fake.Answers[":52,po.3.name,C#"] = fake.Answers[":55,00000000#"] = fake.Answers[":56#"] = "OK";
        bool armed = false;
        fake.OnCommand = command =>
        {
            if (command == ":52,po.2.name,B#") armed = true;
            else if (command == ":32#") fake.Answers[":33#"] = "S,1,0,1,0";
            else if (command == ":33#" && armed)
            {
                armed = false;
                if (!refused) fake.Answers[":33#"] = null;
                fake.Restart();
            }
        };
        ISwitchV3 device = Connected();

        var results = (List<object>)Json.Parse(device.Action("UpBox:RawSequence", ":54,A,1#\n:52,po.2.name,B#\n:52,po.3.name,C#\n:55,00000000#"));

        Assert.Equal(3, results.Count);
        AssertResult(results[2], "NotSent", message: "restarted");
        Assert.Equal([":54,A,1#", ":52,po.2.name,B#", ":56#"], SentByPrograms);
        Assert.Equal(1, fake.Openings);
        Assert.Equal("OK", device.CommandString(":52,po.3.name,C#", true)); // only the load has ended
    }

    /// <summary>The box is identified again before the :54, but nothing that was begun before it is needed after it.</summary>
    [Theory]
    [InlineData(":52,po.2.name,B#|:54,B,1#|:55,00000000#", false)]
    [InlineData(":54,A,1#|:52,po.2.name,B#|:54,B,1#", true)]
    public void A_missed_answer_to_a_poll_does_not_stop_a_load_from_beginning(string commands, bool closed)
    {
        foreach (string command in commands.Split('|')) fake.Answers[command] = "OK";
        fake.Answers[":56#"] = "OK";
        bool armed = false;
        fake.OnCommand = command =>
        {
            if (command == ":52,po.2.name,B#") armed = true;
            else if (command == ":32#") fake.Answers[":33#"] = "S,1,0,1,0";
            else if (command == ":33#" && armed)
            {
                armed = false;
                fake.Answers[":33#"] = null;
            }
        };

        var results = (List<object>)Json.Parse(Connected().Action("UpBox:RawSequence", commands.Replace('|', '\n')));

        Assert.Equal(["Done", "Done", "Done"], results.Select(r => Get(r, "outcome")));
        Assert.Equal(closed ? [.. commands.Split('|'), ":56#"] : commands.Split('|'), SentByPrograms);
        Assert.Equal(2, fake.Sent.Count(c => c == ":32#"));
    }

    [Fact]
    public void A_load_is_closed_when_the_next_one_in_the_sequence_was_not_sent()
    {
        fake.Answers[":54,A,1#"] = fake.Answers[":52,po.2.name,B#"] = fake.Answers[":54,B,1#"] = fake.Answers[":56#"] = "OK";

        // Time stands still, so nothing waits too long on a busy PC. Only when this thread queues the second :54 does it
        // jump, right after the :54 has got its time.
        int me = Environment.CurrentManagedThreadId;
        long now = 0;
        clock = () =>
        {
            long read = Volatile.Read(ref now);
            if (read == 0 && Environment.CurrentManagedThreadId == me && fake.Sent.Contains(":52,po.2.name,B#"))
                Volatile.Write(ref now, new BoxSession.Timing().QueueMs + 1);
            return read;
        };

        var results = (List<object>)Json.Parse(Connected().Action("UpBox:RawSequence", ":54,A,1#\n:52,po.2.name,B#\n:54,B,1#"));

        AssertResult(results[2], "NotSent", message: "busy");
        Assert.Equal([":54,A,1#", ":52,po.2.name,B#", ":56#"], SentByPrograms);
    }

    [Fact]
    public void A_connection_lost_during_a_load_is_reported_as_such()
    {
        fake.Answers[":54,A,1#"] = fake.Answers[":56#"] = "OK";
        fake.OnCommand = command =>
        {
            if (command != ":52,po.2.name,B#") return;
            fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
            fake.Unplug();
        };

        var results = (List<object>)Json.Parse(Connected().Action("UpBox:RawSequence", ":54,A,1#\n:52,po.2.name,B#\n:55,00000000#"));

        Assert.Equal(2, results.Count);
        AssertResult(results[1], "Unknown", message: "may or may not");
        Assert.DoesNotContain("load", (string)Get(results[1], "message")!);
        Assert.DoesNotContain(":56#", fake.Sent); // closing the port drops the load
    }

    [Fact]
    public void A_load_that_may_still_be_open_is_added_to_the_error()
    {
        fake.Answers[":54,A,1#"] = "OK";
        fake.Answers[":52,po.2.name,B#"] = "ERR,7";
        fake.Answers[":56#"] = null;

        var results = (List<object>)Json.Parse(Connected().Action("UpBox:RawSequence", ":54,A,1#\n:52,po.2.name,B#"));

        AssertResult(results[1], "Refused", "ERR,7", "7", BoxError.Describe(7));
        Assert.Contains(":56#", (string)Get(results[1], "message")!);
    }

    // ---------------------------------------------------------------- faults

    [Fact]
    public void ClearFaults_clears_what_the_box_reports_and_switches_nothing_on()
    {
        fake.Answers[":33#"] = "S,1,5,1,2012"; // sticky error 5, Power Output 2, Dew Channel 1, input
        ISwitchV3 device = Connected();

        AssertResult(Run(device, "UpBox:ClearFaults"), "Done", "OK");

        Assert.Equal([":34,0#", ":62,2#", ":67,1#"], SentByPrograms);
    }

    [Fact]
    public void ClearFaults_reports_the_first_one_that_fails()
    {
        fake.Answers[":33#"] = "S,1,0,0,2";
        fake.Answers[":62,2#"] = "ERR,19";
        ISwitchV3 device = Connected();

        AssertResult(Run(device, "UpBox:ClearFaults"), "Refused", "ERR,19", "19", BoxError.Describe(19));
    }

    [Fact]
    public void ClearFaults_knows_a_fault_that_is_newer_than_the_last_poll()
    {
        pollMs = 60000;
        ISwitchV3 device = Connected();
        fake.Answers[":33#"] = "S,1,0,1,4";
        fake.Answers[":62,3#"] = "OK";

        AssertResult(Run(device, "UpBox:ClearFaults"), "Done", "OK");

        Assert.Equal([":34,0#", ":62,3#"], SentByPrograms);
    }

    [Fact]
    public void ClearFaults_is_not_done_when_the_box_does_not_tell_its_faults()
    {
        pollMs = 60000;
        ISwitchV3 device = Connected();
        fake.Answers[":33#"] = null;

        AssertResult(Run(device, "UpBox:ClearFaults"), "Unknown", message: "did not answer");
        Assert.Empty(SentByPrograms);
    }

    // ---------------------------------------------------------------- the real protocol code of the firmware

    [SimulatorFact]
    public void Two_programs_work_with_the_simulator_through_the_contract()
    {
        using var simulator = new Simulator();
        var box = new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox());
        ISwitchV3 app = Connected(box), nina = Connected(box);

        Assert.StartsWith("UPBOX,", nina.CommandString(":32#", true));
        Assert.Throws<ASCOM.InvalidOperationException>(() => nina.CommandString(":61,1,0,F#", true));
        Assert.Throws<ASCOM.InvalidOperationException>(() => nina.CommandString(":31#", true));
        Assert.Throws<ASCOM.InvalidOperationException>(() => nina.CommandString(":54,Esprit,1#", true));
        Assert.True(nina.GetSwitch(0));

        nina.CommandString(":52,po.2.name,Camera#", true);
        Eventually(() => app.GetSwitchName(1) == "Camera" && nina.GetSwitchName(1) == "Camera");

        // A whole Rig Profile in one sequence, with the values that the box has now.
        var settings = new BoxSettingsOver(app);
        IReadOnlyList<SettingInfo> known = settings.List();
        RigProfile profile = RigProfile.Create("Esprit", known, settings.Values(known));
        string load = string.Join("\n", new[] { ":54,Esprit,1#" }.Concat(profile.Settings.Select(s => ":52," + s.Key + "," + s.Value + "#"))
            .Concat([":55," + profile.Crc(known) + "#"]));
        var results = (List<object>)Json.Parse(app.Action("UpBox:RawSequence", load));
        Assert.All(results, r => Assert.Equal("Done", Get(r, "outcome")));
        Assert.Equal("F,Esprit,1," + profile.Crc(known) + ",0,1", nina.CommandString(":57#", true));

        AssertResult(Run(app, "UpBox:ForceOutputOff", "1"), "Done", "OK");
        Eventually(() => !nina.GetSwitch(0));
        Assert.Equal("OK", nina.CommandString(":61,1,1#", true));
        Eventually(() => app.GetSwitch(0));
    }

    /// <summary>Reads the settings as #418 can, with sequences only.</summary>
    private sealed class BoxSettingsOver(ISwitchV3 device)
    {
        private List<string> Ask(IEnumerable<string> commands) =>
            [.. ((List<object>)Json.Parse(device.Action("UpBox:RawSequence", string.Join("\n", commands)))).Select(r => (string)Get(r, "answer")!)];

        public IReadOnlyList<SettingInfo> List()
        {
            int count = int.Parse(device.CommandString(":50#", true).Split(',')[1]);
            return [.. Ask(Enumerable.Range(0, count).Select(i => ":53," + i + "#")).Select(a => SettingInfo.Parse(a)!)];
        }

        public IReadOnlyDictionary<string, string> Values(IReadOnlyList<SettingInfo> known) =>
            known.Zip(Ask(known.Select(s => ":51," + s.Key + "#")), (s, v) => (s.Key, v)).ToDictionary(p => p.Key, p => p.v);
    }
}
