// SPDX-License-Identifier: MIT

using System.Text;

namespace UpBox.Protocol.Tests;

/// <summary>
/// A halt wins over every move that was asked for before it (#514, decision 12 in #367). What counts is what reaches the
/// box, and the moment of the call.
/// </summary>
public sealed class HaltTests : IDisposable
{
    private const string Halt = ":30#", On = ":61,2,1#", OtherOn = ":61,3,1#", Move = ":71,1,5000#", Jog = ":72,1,-100#";

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox box = new();
    private readonly ManualResetEventSlim arrived = new(), release = new();
    private readonly BoxSession session;
    private UsbPort[] ports = [Port];

    public HaltTests()
    {
        foreach (string command in new[] { Halt, On, OtherOn, Move, Jog }) box.Answers[command] = "OK";
        session = new BoxSession(null, null, () => Volatile.Read(ref ports), box.Open, new(CommandMs: 300, SlowCommandMs: 300, RetryMs: 50, MaxRetryMs: 100, PollMs: 50, QueueMs: Waiting.LimitMs));
        session.Add(Polls.Status);
        session.Connect();
        Waiting.Until(() => session.Snapshot.IsConnected);
    }

    public void Dispose()
    {
        release.Set();
        session.Dispose();
    }

    /// <summary>All but the polls.</summary>
    private string[] Sent => [.. box.Sent.SkipWhile(c => c != ":33#").Where(c => c != ":33#")];

    /// <summary>The box has got this command, and does not answer before <see cref="release"/>.</summary>
    private void HoldAt(string command)
    {
        int held = 0;
        box.OnCommand = c =>
        {
            if (c != command || Interlocked.Exchange(ref held, 1) != 0) return;
            arrived.Set();
            release.Wait(Waiting.LimitMs);
        };
    }

    private Task<CommandResult> OnItsWay(string command)
    {
        HoldAt(command);
        Task<CommandResult> task = session.ExecuteAsync(command);
        arrived.Wait();
        return task;
    }

    private static void AssertStopped(CommandResult result)
    {
        Assert.Equal((CommandOutcome.NotSent, "", 0, false), (result.Outcome, result.Answer, result.ErrorCode, result.IsConnectionLost));
        Assert.Contains("all motion was stopped after", result.Message);
    }

    // ---------------------------------------------------------------- which commands

    [Theory]
    [InlineData(":71,1,5000#", true)]
    [InlineData(":71 1,5000#", true)]
    [InlineData(":72,2,-10#", true)]
    [InlineData(":75,1#", true)]
    [InlineData(":81,0#", true)]
    [InlineData(":84,1#", true)] // the servo pulls to where it holds
    [InlineData(":84,0#", false)] // lets go
    [InlineData(":84 0#", false)]
    [InlineData(":78,1,200#", true)] // moves a motor in the bench image: not known, so it can be a move
    [InlineData(":79,1,2#", true)] // puts current into one
    [InlineData(":55,1A2B#", false)] // a profile load moves nothing (FW-53)
    [InlineData(":76,1#", false)] // coils stay off until the next move
    [InlineData(":22#", false)]
    [InlineData(":26#", true)]
    [InlineData(":61,2,1#", false)]
    [InlineData(":66,1,2#", false)]
    [InlineData(":83,100#", false)]
    [InlineData(":87,100#", false)]
    [InlineData(":74,1,0#", false)]
    [InlineData(":73,1#", false)]
    [InlineData(":82#", false)]
    [InlineData(":30#", false)]
    [InlineData(":52,mot.1.hold_ma,240#", false)]
    [InlineData("nonsense", false)]
    public void What_can_move_something_is_known(string command, bool canMove) => Assert.Equal(canMove, CommandInfo.CanMove(command));

    /// <summary>A command that is new in PROTOCOL must be looked at here: can it move something?</summary>
    [Fact]
    public void Each_command_of_the_protocol_was_looked_at()
    {
        Assert.Equal([71, 72, 75, 81, 84], CommandInfo.All.Where(c => CommandInfo.CanMove(":" + c.Number + "#")).Select(c => c.Number));
        Assert.Equal(47, CommandInfo.All.Count);
    }

    // ---------------------------------------------------------------- the order

    [Fact]
    public async Task What_waited_moves_nothing_and_what_is_asked_for_later_does()
    {
        Task<CommandResult> first = OnItsWay(On), move = session.ExecuteAsync(Move), other = session.ExecuteAsync(OtherOn), unknown = session.ExecuteAsync(":79,1#");
        Task<CommandResult> halt = session.ExecuteAsync(Halt), later = session.ExecuteAsync(Jog);

        AssertStopped(await move); // at once, while the box still works on the first command
        AssertStopped(await unknown);
        Assert.False(first.IsCompleted);
        release.Set();
        Assert.All(await Task.WhenAll(first, halt, other, later), r => Assert.True(r.IsDone, r.Message));
        Assert.Equal([On, Halt, OtherOn, Jog], Sent); // an output is no motion: its command stays
    }

    [Fact]
    public async Task The_halt_comes_right_after_a_move_that_is_on_its_way()
    {
        Task<CommandResult> move = OnItsWay(Move);
        Thread.Sleep(100); // a poll is due now
        Task<CommandResult> halt = session.ExecuteAsync(Halt);
        release.Set();
        Assert.True((await move).IsDone);
        Assert.True((await halt).IsDone);
        Assert.Equal(Halt, box.Sent.SkipWhile(c => c != Move).ElementAt(1)); // not even a poll in between
    }

    [Fact]
    public async Task A_halt_comes_before_the_question_why_something_was_refused()
    {
        box.Answers[":52,a,1#"] = "ERR,7";
        box.Answers[":58#"] = "a";
        HoldAt(":52,a,1#");
        Task<SettingResult> set = session.Settings.SetAsync("a", "1");
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(Halt);
        release.Set();
        Assert.Equal((CommandOutcome.Refused, "a"), ((await set).Outcome, (await set).KeyAtFault));
        Assert.True((await halt).IsDone);
        Assert.Equal([":52,a,1#", Halt, ":58#"], Sent);
    }

    [Fact]
    public async Task Many_halts_become_one_while_the_box_is_busy()
    {
        Task<CommandResult> first = OnItsWay(On);
        var all = new List<Task<CommandResult>>();
        var moves = new List<Task<CommandResult>>();
        for (int i = 0; i < 50; i++)
        {
            moves.Add(session.ExecuteAsync(Move));
            all.Add(session.ExecuteAsync(Halt));
        }

        release.Set();
        Assert.All(await Task.WhenAll(all), r => Assert.True(r.IsDone));
        Assert.All(await Task.WhenAll(moves), AssertStopped);
        Assert.True((await first).IsDone);
        Assert.Equal([On, Halt], Sent);

        Assert.True((await session.ExecuteAsync(Halt)).IsDone); // and again at any time
        Assert.Equal([On, Halt, Halt], Sent);
    }

    /// <summary>A program that waits before it hands a move on says when it was asked for, as the ASCOM driver does.</summary>
    [Fact]
    public async Task A_move_that_is_handed_on_late_counts_from_when_it_was_asked_for()
    {
        int before = session.Halts;
        Assert.True((await session.ExecuteAsync(Halt)).IsDone);
        AssertStopped(await session.ExecuteAsync(Move, null, null, before));
        Assert.True((await session.ExecuteAsync(On, null, null, before)).IsDone);
        Assert.True((await session.ExecuteAsync(Move, null, null, session.Halts)).IsDone);
        Assert.Equal([Halt, On, Move], Sent);
    }

    [Fact]
    public async Task Nothing_old_comes_after_a_halt_whoever_calls_when()
    {
        int number = 0, stop = 0;
        var asked = new System.Collections.Concurrent.ConcurrentDictionary<int, int>(); // move -> every halt after this many was asked for later than it
        int halts = 0;
        box.Answers.Clear();
        foreach (string c in new[] { ":25#", Halt }) box.Answers[c] = "OK";
        box.Answers[":33#"] = "S,1,0,1,0";
        async Task Client()
        {
            while (Volatile.Read(ref stop) == 0)
            {
                int n = Interlocked.Increment(ref number);
                Task<CommandResult> move = session.ExecuteAsync(":72,1," + n + "#");
                asked[n] = Volatile.Read(ref halts);
                await move;
            }
        }

        Task[] clients = [.. Enumerable.Range(0, 6).Select(_ => Task.Run(Client))];
        for (int i = 0; i < 40; i++)
        {
            await Task.Delay(5);
            Interlocked.Increment(ref halts);
            Assert.True((await session.ExecuteAsync(Halt)).IsDone);
        }

        Volatile.Write(ref stop, 1);
        await Task.WhenAll(clients);
        int seen = 0;
        foreach (string command in Sent)
        {
            if (command == Halt) seen++;
            else if (command.StartsWith(":72")) Assert.True(asked[int.Parse(command.Split(',')[2].TrimEnd('#'))] >= seen, command + " after halt " + seen);
        }

        Assert.Equal(40, seen);
    }

    // ---------------------------------------------------------------- missed answers, a restart, a lost connection

    /// <summary>The answer to the halt can be the late one to the command before, so it counts only after an identification.</summary>
    [Theory]
    [InlineData("OK", CommandOutcome.Done)]
    [InlineData("ERR,10", CommandOutcome.Refused)]
    public async Task After_a_missed_answer_the_halt_goes_first_and_a_late_OK_is_not_taken_for_its_own(string answer, CommandOutcome outcome)
    {
        box.Answers[Move] = null;
        box.Answers[Halt] = answer;
        Task<CommandResult> move = OnItsWay(Move), halt = session.ExecuteAsync(Halt);
        box.OnCommand = c =>
        {
            if (c != Halt) return;
            box.OnCommand = _ => { };
            box.Late("OK#"); // of the move
        };
        release.Set();
        Assert.Equal(CommandOutcome.Unknown, (await move).Outcome);
        Assert.Equal(outcome, (await halt).Outcome);
        Assert.Equal([Move, Halt, ":32#", Halt], box.Sent.SkipWhile(c => c != Move).Take(4));
    }

    /// <summary>The move has left the queue already, and waits only until it is clear that the box is in step.</summary>
    [Fact]
    public async Task A_halt_during_an_identification_stops_the_move_that_waits_for_it()
    {
        using var quiet = new BoxSession(null, null, () => [Port], box.Open, new(CommandMs: 300, RetryMs: 50)); // no polls: one would wait for the identification instead
        session.Disconnect();
        Waiting.Until(() => session.Snapshot.Connection == ConnectionState.Disconnected);
        quiet.Connect();
        Waiting.Until(() => quiet.Snapshot.IsConnected);
        int before = box.Sent.Length, identifications = 0;
        box.Answers[On] = null;
        box.OnCommand = c =>
        {
            if (c != ":32#") return;
            if (++identifications == 1)
            {
                box.Answers[":32#"] = null; // this one is not answered
                arrived.Set();
                release.Wait(Waiting.LimitMs);
            }
            else box.Answers.TryRemove(":32#", out _);
        };
        Task<CommandResult> missed = quiet.ExecuteAsync(On), move = quiet.ExecuteAsync(Move);
        arrived.Wait();
        Assert.False(move.IsCompleted);
        Task<CommandResult> halt = quiet.ExecuteAsync(Halt);
        release.Set();
        AssertStopped(await move);
        Assert.True((await halt).IsDone);
        Assert.Equal(CommandOutcome.Unknown, (await missed).Outcome);
        Assert.Equal([On, ":32#", Halt, ":32#", Halt], box.Sent.Skip(before));
    }

    /// <summary>
    /// The box answers late, but all and in order: the first identity when it is asked for the second time, and only then
    /// the OK to the halt between the two. That OK must not be taken for the answer to the next command.
    /// </summary>
    [Fact]
    public async Task A_late_OK_of_a_halt_between_two_identifications_is_not_the_answer_to_the_next_command()
    {
        using var quiet = new BoxSession(null, null, () => [Port], box.Open, new(CommandMs: 300, RetryMs: 50));
        session.Disconnect();
        Waiting.Until(() => session.Snapshot.Connection == ConnectionState.Disconnected);
        quiet.Connect();
        Waiting.Until(() => quiet.Snapshot.IsConnected);
        int identifications = 0;
        foreach (string c in new[] { On, OtherOn, Halt, ":32#" }) box.Answers[c] = null; // all answers come from here
        box.OnCommand = c =>
        {
            if (c == Halt) box.Late("OK#", identifications == 1 ? 0 : 150); // at first that of the first command
            if (c == OtherOn) box.Late("ERR,19#", 150);
            if (c != ":32#") return;
            if (++identifications == 1)
            {
                arrived.Set();
                release.Wait(Waiting.LimitMs);
            }
            else if (identifications == 2)
            {
                box.Late(box.Identity + "#");
                box.Late("OK#", 100);
                box.Late(box.Identity + "#", 101);
            }
            else box.Answers.TryRemove(":32#", out _);
        };
        Task<CommandResult> missed = quiet.ExecuteAsync(On), refused = quiet.ExecuteAsync(OtherOn);
        arrived.Wait();
        Task<CommandResult> halt = quiet.ExecuteAsync(Halt);
        release.Set();
        Assert.Equal((CommandOutcome.Refused, 19), ((await refused).Outcome, (await refused).ErrorCode));
        Assert.True((await halt).IsDone);
        Assert.Equal(CommandOutcome.Unknown, (await missed).Outcome);
    }

    /// <summary>It went to the box, so nobody may say that it was not sent.</summary>
    [Fact]
    public async Task A_halt_that_is_lost_during_an_identification_has_an_unknown_result()
    {
        using var quiet = new BoxSession(null, null, () => [Port], box.Open, new(CommandMs: 300, RetryMs: 50));
        session.Disconnect();
        Waiting.Until(() => session.Snapshot.Connection == ConnectionState.Disconnected);
        quiet.Connect();
        Waiting.Until(() => quiet.Snapshot.IsConnected);
        int before = box.Sent.Length;
        foreach (string c in new[] { On, Halt, ":25#", ":32#" }) box.Answers[c] = null;
        HoldAt(":32#");
        Task<CommandResult> missed = quiet.ExecuteAsync(On), move = quiet.ExecuteAsync(Move);
        arrived.Wait();
        Task<CommandResult> halt = quiet.ExecuteAsync(Halt);
        release.Set();
        Assert.Equal((CommandOutcome.Unknown, true), ((await halt).Outcome, (await halt).IsConnectionLost));
        Assert.Equal(CommandOutcome.NotSent, (await move).Outcome);
        Assert.Equal(CommandOutcome.Unknown, (await missed).Outcome);
        Assert.Contains(Halt, box.Sent.Skip(before));
        Assert.DoesNotContain(Move, box.Sent);
    }

    [Fact]
    public async Task A_restart_right_before_the_halt_does_not_leave_it_undone()
    {
        Task<CommandResult> on = OnItsWay(On), move = session.ExecuteAsync(Move), halt = session.ExecuteAsync(Halt);
        box.OnCommand = c =>
        {
            if (c != Halt) return;
            box.OnCommand = _ => { };
            box.Restart();
        };
        release.Set();
        Assert.True((await on).IsDone);
        Assert.True((await halt).IsDone);
        AssertStopped(await move);
        Assert.Equal([On, Halt, ":32#", Halt], Sent);
    }

    [Theory]
    [InlineData(true)] // the box does not answer any more
    [InlineData(false)] // the cable is pulled
    public async Task A_halt_that_is_lost_is_no_success_and_nothing_old_comes_later(bool silent)
    {
        Task<CommandResult> on = OnItsWay(On), move = session.ExecuteAsync(Move), halt = session.ExecuteAsync(Halt);
        if (silent)
        {
            foreach (string c in new[] { On, Halt, ":25#", ":32#", ":33#" }) box.Answers[c] = null;
        }
        else
        {
            Volatile.Write(ref ports, []);
            box.Unplug();
        }

        release.Set();
        CommandResult result = await halt;
        Assert.Equal((silent ? CommandOutcome.Unknown : CommandOutcome.NotSent, true), (result.Outcome, result.IsConnectionLost));
        AssertStopped(await move);
        await on;
        CommandResult meanwhile = await session.ExecuteAsync(Halt);
        Assert.Equal((CommandOutcome.NotSent, true), (meanwhile.Outcome, meanwhile.IsConnectionLost));

        int before = box.Sent.Length;
        box.Answers.TryRemove(":32#", out _);
        foreach (string c in new[] { On, Halt, ":25#" }) box.Answers[c] = "OK";
        box.Answers[":33#"] = "S,1,0,1,0";
        Volatile.Write(ref ports, [Port]);
        Waiting.Until(() => session.Snapshot.IsConnected);
        Thread.Sleep(200);
        Assert.DoesNotContain(box.Sent.Skip(before), c => c is Move or Halt or On);
    }

    [Fact]
    public async Task A_move_from_before_a_lost_connection_is_not_sent_after_it()
    {
        int before = session.Halts;
        box.Unplug();
        Waiting.Until(() => session.Snapshot.IsConnected && box.Openings == 2);
        CommandResult result = await session.ExecuteAsync(Move, null, null, before);
        Assert.Equal(CommandOutcome.NotSent, result.Outcome);
        Assert.Contains("connection to the box was lost after", result.Message);
        Assert.DoesNotContain(Move, box.Sent);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task A_halt_right_before_the_program_ends_is_still_sent(bool dispose)
    {
        Task<CommandResult> on = OnItsWay(On), other = session.ExecuteAsync(OtherOn), halt = session.ExecuteAsync(Halt);
        session.Disconnect();
        Task ending = dispose ? Task.Run(session.Dispose) : Task.CompletedTask;
        Thread.Sleep(50);
        release.Set();
        await ending;
        Assert.True((await halt).IsDone);
        Assert.True((await on).IsDone);
        Assert.Equal(CommandOutcome.NotSent, (await other).Outcome);
        Assert.Equal([On, Halt], Sent);
    }

    [Fact]
    public async Task A_halt_during_a_poll_is_still_sent_when_the_program_ends()
    {
        HoldAt(":33#");
        arrived.Wait();
        Task<CommandResult> halt = session.ExecuteAsync(Halt);
        session.Disconnect();
        release.Set();
        Assert.True((await halt).IsDone);
        Assert.Equal([Halt], Sent);
    }

    // ---------------------------------------------------------------- a Rig Profile load

    [Fact]
    public async Task A_halt_goes_into_the_middle_of_a_load_which_goes_on()
    {
        SettingInfo[] known = [new("a.a", SettingScope.RigProfile, SettingType.Integer, 0, 9, "1"), new("a.b", SettingScope.RigProfile, SettingType.Integer, 0, 9, "1")];
        RigProfile profile = RigProfile.Parse(Encoding.UTF8.GetBytes(
            "{\"format\": \"upbox-profile\", \"format_version\": 1, \"name\": \"E\", \"revision\": 3, \"notes\": \"\", \"settings\": {\"a.a\": 2, \"a.b\": 3}, \"host\": {}}"));
        string commit = ":55," + profile.Crc(known) + "#";
        foreach (string c in new[] { ":54,E,3#", ":52,a.a,2#", ":52,a.b,3#", commit }) box.Answers[c] = "OK";
        HoldAt(":52,a.a,2#");
        Task<RigProfileLoad> load = session.LoadProfileAsync(profile, known);
        arrived.Wait();
        Task<CommandResult> move = session.ExecuteAsync(Move), halt = session.ExecuteAsync(Halt);
        release.Set();
        Assert.True((await load).IsDone);
        Assert.True((await halt).IsDone);
        AssertStopped(await move);
        Assert.Equal([":54,E,3#", ":52,a.a,2#", Halt, ":52,a.b,3#", commit], Sent);
    }
}
