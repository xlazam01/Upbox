// SPDX-License-Identifier: MIT

using System.Diagnostics;

namespace UpBox.Protocol.Tests;

public sealed class BoxSessionTests : IDisposable
{
    private sealed record Text(string Value);

    private const string Switch = ":61,2,1#";

    private static readonly Poll<Text> Status = new(":33#", a => a.StartsWith("S,", StringComparison.Ordinal) ? new Text(a) : null,
        s => s.Value.StartsWith("S,2", StringComparison.Ordinal));

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);
    private static readonly BoxSession.Timing Fast = new(CommandMs: 300, SlowCommandMs: 900, RetryMs: 50, MaxRetryMs: 200, PollMs: 50, MovingPollMs: 10);

    private readonly FakeBox box = new();
    private UsbPort[] ports = [Port];
    private BoxSession? session;

    public void Dispose() => session?.Dispose();

    private BoxSession Start(string? serial = null, BoxSession.Timing? timing = null, Action<BoxSnapshot>? changed = null)
    {
        session = new BoxSession(null, serial, () => Volatile.Read(ref ports), box.Open, timing ?? Fast);
        session.Add(Status);
        session.Changed += changed;
        session.Connect();
        return session;
    }

    private BoxSession Connected(string? serial = null, BoxSession.Timing? timing = null)
    {
        Start(serial, timing);
        Until(s => s.IsConnected);
        return session!;
    }

    private void Until(Func<BoxSnapshot, bool> condition) =>
        Waiting.Until(() => condition(session!.Snapshot), () => "still " + session!.Snapshot.Connection + ": " + session.Snapshot.Problem);

    private int Count(string command) => box.Sent.Count(c => c == command);

    // ---------------------------------------------------------------- traffic

    [Fact]
    public async Task All_traffic_is_reported_with_its_origin()
    {
        var traffic = new System.Collections.Concurrent.ConcurrentQueue<Traffic>();
        session = new BoxSession(null, null, () => Volatile.Read(ref ports), box.Open, Fast);
        session.Add(Status);
        session.Exchanged += _ => throw new InvalidOperationException("a handler that fails does no harm");
        session.Exchanged += traffic.Enqueue;
        session.Connect();
        Until(s => s.IsConnected);
        box.Answers[Switch] = "ERR,19";
        await session.ExecuteAsync(Switch);
        box.Answers[Switch] = null;
        await session.ExecuteAsync(Switch);
        await session.ExecuteAsync("not a command");

        Traffic[] seen = [.. traffic];
        Assert.Equal([(TrafficSource.Connection, ":25#", "OK"), (TrafficSource.Connection, ":32#", box.Identity), (TrafficSource.Poll, ":33#", "S,1,0,1,0")],
            seen.Take(3).Select(t => (t.Source, t.Command, t.Reply.Text)));
        Assert.Equal([(ReplyKind.Error, "ERR,19"), (ReplyKind.NoAnswer, "")],
            seen.Where(t => t.Source == TrafficSource.Command).Select(t => (t.Reply.Kind, t.Reply.Text)));
        Assert.InRange(seen.Last(t => t.Source == TrafficSource.Command).Milliseconds, 250, 5000);
        Assert.All(seen, t => Assert.InRange(DateTimeOffset.UtcNow - t.Time, TimeSpan.Zero, TimeSpan.FromSeconds(30)));
        session.Dispose();
        Assert.Equal(box.Sent, traffic.Select(t => t.Command)); // nothing is missing
    }

    [Theory]
    [InlineData(":22 #")]
    [InlineData(":31,#")]
    public async Task A_restart_is_noticed_in_every_form_of_the_command(string command)
    {
        Connected();
        box.Answers[command] = "OK";
        ports = [];
        Assert.True((await session!.ExecuteAsync(command)).IsDone);
        Assert.False(session.Snapshot.IsConnected);
    }

    // ---------------------------------------------------------------- connecting

    [Fact]
    public void Connecting_identifies_first_and_brings_the_readings()
    {
        BoxSnapshot s = Connected().Snapshot;

        Assert.Equal([":25#", ":32#", ":33#"], box.Sent.Take(3));
        Assert.Equal(new BoxIdentity("BASE1", "FW0.1.0", FakeBox.Serial, (Capabilities)0x1F), s.Identity);
        Assert.Equal(("COM5", null), (s.Address, s.Problem));
        Assert.Equal("S,1,0,1,0", s.Get(Status)!.Value!.Value);
        Assert.InRange(DateTimeOffset.UtcNow - s.Get(Status)!.Time, TimeSpan.Zero, TimeSpan.FromSeconds(5));
    }

    [Fact]
    public void Nothing_is_opened_on_another_vid_or_pid()
    {
        ports = [Port with { ProductId = 0x2180 }, Port with { Name = "COM7", VendorId = 0x1A86 }];
        Start();
        Until(s => s.Problem != null);

        Thread.Sleep(200);
        Assert.Equal(0, box.Openings);
        Assert.Equal("No UpBox found on USB.", session!.Snapshot.Problem);
    }

    [Theory]
    [InlineData("OPENWHEEL,OW1,1.2.0,1,1122334455FF", "not an UpBox")]
    [InlineData("ASTROUNIBOARD,REV2,FW0.2.1,1,1122334455FF", "not an UpBox")]
    [InlineData("UPBOX,BRINGUP,FW0.0.1,1,51AB00000001,0", "bring-up firmware")]
    [InlineData("UPBOX,BASE1,FW9.0.0,2,51AB00000001,0", "Update the program")]
    public void An_unusable_device_is_identified_once_and_then_left_alone(string identity, string problem)
    {
        box.Identity = identity;
        Start();
        Until(s => s.Problem?.Contains(problem) == true);

        Thread.Sleep(300);
        Assert.Equal([":25#", ":32#"], box.Sent);
        Assert.Equal(1, box.Openings);
        Assert.Contains(problem, session!.Snapshot.Problem);

        // plugged in again, it gets another chance
        box.Identity = new FakeBox().Identity;
        Volatile.Write(ref ports, []);
        Thread.Sleep(200);
        Volatile.Write(ref ports, [Port]);
        Until(s => s.IsConnected);
    }

    [Fact]
    public void A_box_is_chosen_by_serial_and_not_by_port()
    {
        ports = [Port with { Name = "COM3", Serial = "FFFFFFFFFFFF" }, Port with { Name = "COM9" }];

        Assert.Equal("COM9", Connected(FakeBox.Serial.ToLowerInvariant()).Snapshot.Address);
        Assert.Equal(1, box.Openings);
    }

    [Fact]
    public void Another_box_is_named_and_not_opened()
    {
        ports = [Port with { Name = "COM3", Serial = "51AB00000002" }];
        Start(FakeBox.Serial);

        Until(s => s.Problem != null);
        Assert.Contains("serial number " + FakeBox.Serial + " is not on USB", session!.Snapshot.Problem);
        Assert.Contains("51AB00000002 (COM3)", session.Snapshot.Problem);
        Assert.Equal(0, box.Openings);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void A_session_that_stays_with_its_box_takes_no_other_one_when_it_connects_again(bool stays)
    {
        Connected();
        if (stays) session!.StayWith(FakeBox.Serial);
        box.Identity = "UPBOX,BASE1,FW0.1.0,1,51AB00000002,1F";
        Volatile.Write(ref ports, [Port with { Serial = "51AB00000002" }]);
        box.Restart();
        Until(s => s.Connection == ConnectionState.Disconnected);
        Assert.Equal(!stays, session!.Snapshot.Problem!.Contains("Connect again"));

        session.Connect();

        Until(s => stays ? s.Problem?.Contains("not on USB") == true : s.IsConnected);
        Assert.Equal(stays ? 1 : 2, box.Openings);
    }

    [Fact]
    public void Connecting_again_does_not_wait_for_the_next_attempt()
    {
        box.OpenError = new LinkException(LinkFault.InUse, "COM5 is used by another program.");
        Start(timing: Fast with { RetryMs = 60000 });
        Until(s => s.Problem == "COM5 is used by another program.");
        box.OpenError = null;

        session!.Connect();

        Until(s => s.IsConnected);
        session.Connect(); // changes nothing now
        Thread.Sleep(100);
        Assert.True(session.Snapshot.IsConnected);
        Assert.Equal(2, box.Openings);
    }

    [Fact]
    public void A_port_in_use_is_named_with_its_likely_users()
    {
        box.OpenError = new LinkException(LinkFault.InUse, "COM5 is used by another program.");
        Start();
        Until(s => s.Problem == "COM5 is used by another program.");
        Assert.Equal(ConnectionState.Connecting, session!.Snapshot.Connection);

        box.OpenError = null;
        Until(s => s.IsConnected);
    }

    [Fact]
    public void A_silent_device_does_not_connect()
    {
        box.Answers[":25#"] = null;
        Start(timing: Fast with { CommandMs = 50 });

        Until(s => s.Problem == "COM5: the device does not answer.");
        Assert.DoesNotContain(":32#", box.Sent);
    }

    [Fact]
    public void Disconnecting_sends_nothing()
    {
        Connected();
        session!.Disconnect();
        Until(s => s.Connection == ConnectionState.Disconnected);
        int before = box.Sent.Length;

        Thread.Sleep(200);
        Assert.Equal(before, box.Sent.Length);
        Assert.All(box.Sent, c => Assert.Contains(c, new[] { ":25#", ":32#", ":33#" }));
        Assert.Null(session.Snapshot.Problem);

        session.Connect();
        Until(s => s.IsConnected);
    }

    // ---------------------------------------------------------------- commands

    [Fact]
    public async Task A_command_is_done_or_refused()
    {
        BoxSession s = Connected();
        box.Answers[Switch] = "OK";
        box.Answers[":51,box.name#"] = "Shed 1";
        box.Answers[":71,1,500#"] = "ERR,17";

        Assert.Equal(new CommandResult(CommandOutcome.Done, "OK", 0, ""), await s.ExecuteAsync(Switch));
        Assert.Equal("Shed 1", (await s.ExecuteAsync(":51,box.name#")).Answer);
        Assert.Equal(new CommandResult(CommandOutcome.Refused, "ERR,17", 17, "Position not trusted. Home the motor or set its position."),
            await s.ExecuteAsync(":71,1,500#"));
        Assert.Equal(CommandOutcome.NotSent, (await s.ExecuteAsync("61")).Outcome);
    }

    [Fact]
    public async Task A_switching_command_without_an_answer_is_not_repeated_and_the_state_is_read_again()
    {
        BoxSession s = Connected(timing: Fast with { PollMs = 60000 });
        box.Answers[Switch] = null;
        int polls = Count(":33#");

        CommandResult result = await s.ExecuteAsync(Switch);

        Assert.Equal(CommandOutcome.Unknown, result.Outcome);
        Waiting.Until(() => Count(":33#") > polls);
        Thread.Sleep(200);
        Assert.Equal(1, Count(Switch));
        Assert.True(s.Snapshot.IsConnected);
    }

    [Fact]
    public async Task A_late_answer_is_not_taken_for_the_next_one()
    {
        BoxSession s = Connected();
        box.Answers[Switch] = null;
        await s.ExecuteAsync(Switch);

        // the lost OK comes only now, right before the answer to identify
        box.OnCommand = c => { if (c == ":32#") box.Late("OK#"); };
        box.Answers[":71,1,500#"] = "ERR,17";

        Assert.Equal(17, (await s.ExecuteAsync(":71,1,500#")).ErrorCode);
    }

    [Fact]
    public async Task A_command_lost_with_the_connection_is_not_repeated_after_the_reconnect()
    {
        BoxSession s = Connected();
        box.OnCommand = c => { if (c == Switch) box.Unplug(); };

        Task<CommandResult> first = s.ExecuteAsync(Switch), second = s.ExecuteAsync(":61,3,1#");
        Assert.Equal(CommandOutcome.Unknown, (await first).Outcome);
        Assert.Equal(CommandOutcome.NotSent, (await second).Outcome);

        Until(x => x.IsConnected && box.Openings == 2);
        Thread.Sleep(200);
        Assert.Equal((1, 0), (Count(Switch), Count(":61,3,1#")));
    }

    [Fact]
    public async Task A_box_that_restarted_in_mid_session_is_identified_once_and_the_command_is_not_repeated()
    {
        BoxSession s = Connected(timing: Fast with { PollMs = 60000 });
        int identified = Count(":32#");
        box.Answers[Switch] = "OK";
        box.Restart();

        CommandResult result = await s.ExecuteAsync(Switch);

        Assert.Equal((CommandOutcome.Refused, 16), (result.Outcome, result.ErrorCode));
        Assert.Equal(CommandOutcome.Done, (await s.ExecuteAsync(":25#")).Outcome);
        Assert.Equal((identified + 1, 1, 1), (Count(":32#"), Count(Switch), box.Openings));
    }

    /// <summary>Behind a USB hub the port can stay open while the box restarts, even with another firmware.</summary>
    [Fact]
    public void A_poll_that_finds_a_restarted_box_brings_its_new_identity()
    {
        Connected();
        box.Identity = "UPBOX,BASE1,FW0.2.0,1," + FakeBox.Serial + ",1F";
        box.Restart();
        Until(s => Count(":32#") == 2 && s.Identity!.Firmware == "FW0.2.0");
        int polls = Count(":33#");
        Until(s => Count(":33#") > polls + 2);
        Assert.Equal("FW0.2.0", session!.Snapshot.Identity!.Firmware);
    }

    /// <summary>Everything in the snapshot is as before, but what a program knows of the box can be wrong now.</summary>
    [Fact]
    public void A_restart_is_told_even_if_the_box_looks_the_same()
    {
        var identities = new System.Collections.Concurrent.ConcurrentQueue<BoxIdentity?>();
        Start(changed: s => identities.Enqueue(s.Identity));
        Until(s => s.IsConnected);
        BoxIdentity before = session!.Snapshot.Identity!;
        box.Restart();
        Waiting.Until(() => identities.LastOrDefault() is { } last && !ReferenceEquals(last, before));
        Assert.Equal(before, identities.Last());
        int count = identities.Count, polls = Count(":33#");
        Until(_ => Count(":33#") > polls + 2);
        Assert.Equal(count, identities.Count); // and once only
    }

    /// <summary>Each missed answer leads to an identification. The silent poll waits for its time, the others are due at once.</summary>
    [Theory]
    [InlineData(null)]
    [InlineData("WHAT,1,2")]
    public async Task A_poll_that_is_never_answered_does_not_hold_up_the_commands(string? answer)
    {
        box.Answers[":88#"] = answer;
        box.Answers[Switch] = "OK";
        session = new BoxSession(null, null, () => Volatile.Read(ref ports), box.Open, Fast with { PollMs = 600_000 });
        session.Add(Status);
        session.Add(new Poll<Text>(":88#", a => a.StartsWith("A,", StringComparison.Ordinal) ? new Text(a) : null));
        session.Connect();
        Until(s => s.IsConnected);
        for (int i = 0; i < 5; i++) Assert.True((await session.ExecuteAsync(Switch)).IsDone);
        Waiting.Until(() => Count(":33#") == 6); // once at the start, and after each command, to see what it did
        Assert.Equal((2, 1), (Count(":32#"), Count(":88#")));
    }

    [Fact]
    public void Another_serial_in_mid_session_ends_the_session()
    {
        Connected();
        box.Identity = "UPBOX,BASE1,FW0.1.0,1,51AB00000002,1F";
        box.Restart();

        Until(s => s.Connection == ConnectionState.Disconnected);
        Assert.Contains("51AB00000002", session!.Snapshot.Problem);
        Thread.Sleep(200);
        Assert.Equal(1, box.Openings);
    }

    [Fact]
    public void A_box_that_always_forgets_us_is_lost()
    {
        Connected();
        box.Answers[":33#"] = "ERR,16";

        Until(s => s.Connection == ConnectionState.Reconnecting && s.Problem == "The box keeps restarting.");
    }

    [Theory]
    [InlineData(":22#")]
    [InlineData(":31#")]
    public async Task After_a_restart_command_the_session_waits_for_the_same_box(string command)
    {
        BoxSession s = Connected();
        box.Answers[command] = "OK";

        Assert.True((await s.ExecuteAsync(command)).IsDone);
        Until(x => x.IsConnected && box.Openings == 2);
        Assert.Equal(1, Count(command));
    }

    // ---------------------------------------------------------------- losing the box

    [Theory]
    [InlineData(null)]
    [InlineData("\u00ff\u00fe")]
    public void Three_failed_answers_lose_the_connection(string? answer)
    {
        Connected(timing: Fast with { CommandMs = 60, RetryMs = 60000 }); // the next attempt would bring another problem
        var failed = new System.Collections.Concurrent.ConcurrentQueue<string>();
        box.OnCommand = failed.Enqueue;
        box.Answers[":32#"] = answer;
        box.Answers[":33#"] = answer;

        Until(s => s.Connection == ConnectionState.Reconnecting);
        Assert.Equal("The box stopped answering.", session!.Snapshot.Problem);
        Assert.Equal(FakeBox.Serial, session.Snapshot.Identity!.Serial);
        Assert.Equal([":33#", ":32#", ":32#"], failed.Take(3));

        box.Answers[":33#"] = "S,1,0,1,0";
        box.Answers.TryRemove(":32#", out _);
        session.Connect(); // at once
        Until(s => s.IsConnected);
    }

    [Fact]
    public void An_unplugged_box_is_found_again_on_another_port()
    {
        Connected();
        Volatile.Write(ref ports, []);
        box.Unplug();
        Until(s => s.Connection == ConnectionState.Reconnecting && s.Problem!.Contains("not on USB"));
        Assert.NotNull(session!.Snapshot.Get(Status)); // the last known state, with its time

        // another box does not take its place
        Volatile.Write(ref ports, [Port with { Name = "COM8", Serial = "51AB00000002" }]);
        Thread.Sleep(200);
        Assert.Equal(1, box.Openings);

        Volatile.Write(ref ports, [Port with { Name = "COM8", Serial = "51AB00000002" }, Port with { Name = "COM6" }]);
        Until(s => s.IsConnected);
        Assert.Equal("COM6", session.Snapshot.Address);
    }

    [Fact]
    public void Another_serial_after_a_reconnect_ends_the_session()
    {
        Connected();
        box.Identity = "UPBOX,BASE1,FW0.1.0,1,51AB00000002,1F";
        box.Unplug();

        Until(s => s.Connection == ConnectionState.Disconnected);
        Assert.Contains("Another UpBox answers", session!.Snapshot.Problem);
        Assert.Equal(2, box.Openings);
    }

    [Fact]
    public void Attempts_get_rarer()
    {
        box.OpenError = new LinkException(LinkFault.InUse, "in use");
        Start(timing: Fast with { RetryMs = 100, MaxRetryMs = 10000 });

        Thread.Sleep(1000); // at 0, 100, 300, 700, 1500 ms
        Assert.InRange(box.Openings, 2, 4);
    }

    // ---------------------------------------------------------------- polling and the snapshot

    [Fact]
    public async Task Polling_is_faster_while_something_moves()
    {
        Connected(timing: Fast with { PollMs = 60000, MovingPollMs = 20 });
        Thread.Sleep(200);
        Assert.Equal(1, Count(":33#"));

        box.Answers[":33#"] = "S,2,0,1,0";
        box.Answers[":71,1,500#"] = "OK";
        await session!.ExecuteAsync(":71,1,500#");
        Waiting.Until(() => Count(":33#") > 5);
    }

    [Fact]
    public void A_refused_poll_is_a_reading_without_a_value()
    {
        var ambient = new Poll<Text>(":90#", a => new Text(a));
        var unknown = new Poll<Text>(":99#", a => new Text(a));
        box.Answers[":90#"] = "ERR,14";
        Connected();
        session!.Add(ambient);
        session.Add(unknown);

        Until(s => s.Get(ambient) is { Value: null, ErrorCode: 14 } && s.Get(unknown) is { Value: null, ErrorCode: 10 });
        Thread.Sleep(200);
        Assert.Equal(1, Count(":99#")); // this firmware does not have it, so it is not asked again
        Assert.True(Count(":90#") > 1);
    }

    [Fact]
    public void A_poll_that_cannot_be_read_tells_its_answer_and_keeps_the_last_reading()
    {
        box.Answers[":40#"] = "H,abc";
        Connected();
        session!.Add(Polls.Housekeeping);
        Until(s => s.NotUnderstood(Polls.Housekeeping) == "H,abc");
        Assert.Null(session.Snapshot.Get(Polls.Housekeeping)); // as for an answer that is still missing

        box.Answers[":40#"] = "H,412,3301,,,0,0,200,455,0,0,0";
        Until(s => s.Get(Polls.Housekeeping)?.Value != null && s.NotUnderstood(Polls.Housekeeping) == null);

        box.Answers[":40#"] = "H,abc";
        Until(s => s.NotUnderstood(Polls.Housekeeping) != null);
        Assert.Equal(41.2, session.Snapshot.Get(Polls.Housekeeping)!.Value!.McuTemperature);
    }

    [Fact]
    public void Reading_the_snapshot_and_asking_for_things_never_wait_for_the_port()
    {
        Connected();
        using var blocked = new ManualResetEventSlim();
        using var reached = new ManualResetEventSlim();
        box.OnCommand = _ => { reached.Set(); blocked.Wait(); };
        Assert.True(reached.Wait(Waiting.LimitMs));

        try
        {
            var waited = Stopwatch.StartNew();
            for (int i = 0; i < 1000; i++) Assert.True(session!.Snapshot.IsConnected);
            Task<CommandResult> command = session!.ExecuteAsync(Switch);
            session.Disconnect();
            session.Connect();
            Assert.True(waited.ElapsedMilliseconds < 200, waited.Elapsed.ToString());
            Assert.False(command.IsCompleted);
        }
        finally
        {
            blocked.Set();
            session!.Dispose(); // the worker must be gone before the events it waits for are
        }
    }

    [Fact]
    public void Changed_tells_about_changes_and_not_about_polls()
    {
        int calls = 0;
        BoxSnapshot? last = null;
        Start(changed: s => { Interlocked.Increment(ref calls); Volatile.Write(ref last, s); });
        Waiting.Until(() => Volatile.Read(ref last)?.IsConnected == true);
        int before = Volatile.Read(ref calls);

        Thread.Sleep(300);
        Assert.Equal(before, Volatile.Read(ref calls));

        box.Answers[":33#"] = "S,1,4,1,0";
        Waiting.Until(() => Volatile.Read(ref last)?.Get(Status)!.Value!.Value == "S,1,4,1,0");
        Thread.Sleep(100);
        Assert.Equal(before + 1, Volatile.Read(ref calls));
    }

    // ---------------------------------------------------------------- mistakes of others

    [Fact]
    public async Task A_poll_that_throws_is_a_connection_problem_and_not_the_end_of_the_program()
    {
        BoxSession s = Connected();
        bool broken = true;
        box.Answers[":60#"] = "P,0";
        s.Add(new Poll<Text>(":60#", a => Volatile.Read(ref broken) ? throw new InvalidOperationException("chybný parser") : new Text(a)));

        Until(x => x.Connection == ConnectionState.Reconnecting && x.Problem == "Internal error, please report it: InvalidOperationException.");
        CommandResult result = await s.ExecuteAsync(Switch);
        Assert.Equal((CommandOutcome.NotSent, true), (result.Outcome, result.Message.Contains("InvalidOperationException")));

        Volatile.Write(ref broken, false);
        Until(x => x.IsConnected);
    }

    [Fact]
    public async Task A_link_that_throws_something_unexpected_answers_the_waiting_command()
    {
        BoxSession s = Connected();
        box.OnCommand = c => { if (c == Switch) throw new InvalidOperationException("driver"); };

        Assert.Equal(CommandOutcome.Unknown, (await s.ExecuteAsync(Switch)).Outcome);
        Until(x => x.IsConnected && box.Openings == 2);
        Assert.Equal(1, Count(Switch));
    }

    [Fact]
    public void A_port_list_that_throws_is_reported_and_asked_again()
    {
        bool broken = true;
        session = new BoxSession(null, null, () => Volatile.Read(ref broken) ? throw new InvalidOperationException("no list") : [Port], box.Open, Fast);
        session.Connect();
        Until(s => s.Connection == ConnectionState.Connecting && s.Problem == "Internal error, please report it: InvalidOperationException.");

        Volatile.Write(ref broken, false);
        Until(s => s.IsConnected);
    }

    [Fact]
    public void A_handler_that_throws_does_not_keep_the_others_from_hearing()
    {
        BoxSnapshot? last = null;
        Action<BoxSnapshot> handlers = _ => throw new InvalidOperationException("handler");
        handlers += s => Volatile.Write(ref last, s);
        Start(changed: handlers);

        Waiting.Until(() => Volatile.Read(ref last)?.IsConnected == true);
        box.Unplug();
        Waiting.Until(() => Volatile.Read(ref last)?.Connection == ConnectionState.Reconnecting || box.Openings == 2);
        Until(s => s.IsConnected);
    }
}
