// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

public sealed class PowerOutputTests : IDisposable
{
    private readonly FakeBox box = new();
    private BoxSession? session;

    public PowerOutputTests() => box.Answers[":60#"] = "P,3,1,,0,,0,";

    public void Dispose() => session?.Dispose();

    private BoxSession Connected(int pollMs = 50)
    {
        UsbPort port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);
        session = new BoxSession(null, null, () => [port], box.Open, new(CommandMs: 300, RetryMs: 50, PollMs: pollMs));
        session.Add(Polls.PowerOutputs);
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);
        return session;
    }

    private string[] Switching => [.. box.Sent.Where(c => c.StartsWith(":61", StringComparison.Ordinal))];

    private static PowerOutputs Three(PowerOutput first, PowerOutput second, PowerOutput third) => new([first, second, third]);

    // ---------------------------------------------------------------- :60

    [Theory]
    [InlineData(0, PowerOutputState.Off)]
    [InlineData(1, PowerOutputState.On)]
    [InlineData(2, PowerOutputState.Overcurrent)]
    [InlineData(3, PowerOutputState.SwitchFault)]
    [InlineData(4, PowerOutputState.NotAvailable)]
    [InlineData(9, (PowerOutputState)9)] // of newer firmware
    public void Every_state_is_in_the_snapshot(int sent, PowerOutputState state)
    {
        box.Answers[":60#"] = "P,3,1,1250," + sent + ",,0,0";

        Assert.Equal(Three(new(PowerOutputState.On, 1250), new(state, null), new(PowerOutputState.Off, 0)),
            Connected().Snapshot.Get(Polls.PowerOutputs)!.Value);
    }

    [Fact]
    public void The_states_are_those_of_the_protocol()
    {
        string line = Assert.Single(ProtocolDocument.Section("5. Power and dew (60–69)").Split('\n'),
            l => l.StartsWith("- `state` of an output", StringComparison.Ordinal));
        int[] documented = [.. Regex.Matches(line.Split('.')[0], @"[:,] (\d+) ").Cast<Match>().Select(m => int.Parse(m.Groups[1].Value))];

        Assert.Equal(documented.Select(n => (PowerOutputState)n), Enum.GetValues(typeof(PowerOutputState)).Cast<PowerOutputState>());
    }

    [Fact]
    public void Extra_fields_at_the_end_are_ignored()
    {
        PowerOutputs expected = Three(new(PowerOutputState.On, null), new(PowerOutputState.Off, null), new(PowerOutputState.On, 300));

        Assert.Equal(expected, PowerOutputs.Parse("P,3,1,,0,,1,300"));
        Assert.Equal(expected, PowerOutputs.Parse("P,3,1,,0,,1,300,7"));
        Assert.Equal(expected, PowerOutputs.Parse("P,3,1,,0,,1,300,new,,fields"));
    }

    [Fact]
    public void An_extension_module_adds_an_output() => Assert.Equal(4, PowerOutputs.Parse("P,4,1,,0,,0,,1,")!.Outputs.Count);

    [Theory]
    [InlineData("P,3,1,,0,,0")] // cut off
    [InlineData("P,3,1,,,,0,")] // a state is never empty
    [InlineData("P,3,1,,0,x,0,")]
    [InlineData("P,,1,")]
    [InlineData("P,0")]
    [InlineData("P,-1,1,")]
    [InlineData("P,2147483647,1,")]
    [InlineData("S,1,0,1,0")]
    [InlineData("")]
    public void What_is_not_a_list_of_outputs_is_not_read(string answer) => Assert.Null(PowerOutputs.Parse(answer));

    [Fact]
    public void The_same_outputs_are_not_a_change()
    {
        PowerOutputs a = PowerOutputs.Parse("P,3,1,,0,,0,")!, b = PowerOutputs.Parse("P,3,1,,0,,0,")!;

        Assert.Equal(a, b);
        Assert.Equal(a.GetHashCode(), b.GetHashCode());
        Assert.NotEqual(a, PowerOutputs.Parse("P,3,1,,0,,1,"));
        Assert.NotEqual(a, PowerOutputs.Parse("P,2,1,,0,"));
    }

    [Fact]
    public async Task Reading_them_now_is_a_poll_and_brings_the_snapshot_up_to_date()
    {
        BoxSession s = Connected(pollMs: 60000);
        var sources = new System.Collections.Concurrent.ConcurrentQueue<TrafficSource>();
        s.Exchanged += t => { if (t.Command == ":60#") sources.Enqueue(t.Source); };

        box.Answers[":60#"] = "P,3,4,,4,,4,";
        PowerOutputs? now = (await s.ReadPowerOutputsAsync()).Value;
        Assert.Equal(PowerOutputState.NotAvailable, now!.Outputs[1].State);
        Assert.Equal(now, s.Snapshot.Get(Polls.PowerOutputs)!.Value);

        box.Answers[":60#"] = "ERR,10";
        Assert.Equal((CommandOutcome.Refused, 10), ((await s.ReadPowerOutputsAsync()).Result is var r ? (r.Outcome, r.ErrorCode) : default));
        box.Answers[":60#"] = null;
        Assert.Equal(CommandOutcome.Unknown, (await s.ReadPowerOutputsAsync()).Result.Outcome);
        Assert.Equal([TrafficSource.Poll, TrafficSource.Poll, TrafficSource.Poll], sources);

        s.Disconnect();
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.Connection == ConnectionState.Disconnected, 3000));
        Assert.Equal(CommandOutcome.NotSent, (await s.ReadPowerOutputsAsync()).Result.Outcome);
    }

    [Fact]
    public async Task A_reading_that_belongs_to_the_connection_before_is_not_made()
    {
        BoxSession s = Connected();
        int before = s.Identification;
        Assert.NotNull((await s.ReadPowerOutputsAsync(before)).Value);

        box.Unplug();
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.IsConnected && s.Identification != before, 5000));

        Assert.Equal(CommandOutcome.NotSent, (await s.ReadPowerOutputsAsync(before)).Result.Outcome);
        Assert.NotNull((await s.ReadPowerOutputsAsync(s.Identification)).Value);
    }

    // ---------------------------------------------------------------- :61

    [Theory]
    [InlineData(2, true, ":61,2,1#")]
    [InlineData(3, false, ":61,3,0#")]
    public async Task Switching_brings_the_new_state(int output, bool on, string command)
    {
        BoxSession s = Connected(pollMs: 60000);
        box.Answers[command] = "OK";
        box.OnCommand = c => { if (c == command) box.Answers[":60#"] = "P,3,1,,1,,1,"; };

        Assert.True((await s.SwitchPowerOutputAsync(output, on)).IsDone);

        Assert.Equal([command], Switching);
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.Get(Polls.PowerOutputs)!.Value!.Outputs[2].State == PowerOutputState.On, 3000));
    }

    [Fact]
    public async Task Every_error_of_the_protocol_is_returned_and_nothing_is_repeated_or_forced()
    {
        string row = Assert.Single(ProtocolDocument.Section("5. Power and dew (60–69)").Split('\n'), l => l.StartsWith("| 61 |", StringComparison.Ordinal));
        int[] codes = [.. Regex.Matches(row, @"ERR,(\d+)").Cast<Match>().Select(m => int.Parse(m.Groups[1].Value))];
        Assert.Equal([18, 19, 21], codes);
        BoxSession s = Connected();
        var expected = new List<string>();

        foreach (int code in codes)
        {
            var refused = new CommandResult(CommandOutcome.Refused, "ERR," + code, code, BoxError.Describe(code));
            foreach (string command in new[] { ":61,1,0#", ":61,1,1#", ":61,1,0,F#" }) box.Answers[command] = "ERR," + code;

            Assert.Equal(refused, await s.SwitchPowerOutputAsync(1, false));
            Assert.Equal(refused, await s.SwitchPowerOutputAsync(1, true));
            Assert.Equal(refused, await s.ForceProtectedPowerOutputOffAsync(1));
            expected.AddRange([":61,1,0#", ":61,1,1#", ":61,1,0,F#"]);
        }

        Thread.Sleep(200);
        Assert.Equal(expected, Switching);
    }

    [Fact]
    public async Task A_result_tells_of_a_lost_connection_also_when_the_box_is_back()
    {
        BoxSession s = Connected();
        box.Answers[":61,2,1#"] = null;
        CommandResult silent = await s.SwitchPowerOutputAsync(2, true);
        Assert.Equal((CommandOutcome.Unknown, false), (silent.Outcome, silent.IsConnectionLost));

        using var queued = new ManualResetEventSlim();
        box.OnCommand = c =>
        {
            if (c != ":61,2,1#") return;
            queued.Wait(1000);
            box.Unplug();
        };
        Task<CommandResult> interrupted = s.SwitchPowerOutputAsync(2, true), waiting = s.SwitchPowerOutputAsync(3, true);
        queued.Set();
        await Task.WhenAll(interrupted, waiting);
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.IsConnected, 5000));
        Assert.Equal((CommandOutcome.Unknown, true), (interrupted.Result.Outcome, interrupted.Result.IsConnectionLost));
        Assert.Equal((CommandOutcome.NotSent, true), (waiting.Result.Outcome, waiting.Result.IsConnectionLost));

        s.Disconnect();
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.Connection == ConnectionState.Disconnected, 3000));
        CommandResult none = await s.SwitchPowerOutputAsync(2, true);
        Assert.Equal((CommandOutcome.NotSent, true), (none.Outcome, none.IsConnectionLost));
    }

    [Theory]
    [InlineData("OK")]
    [InlineData("ERR,18")]
    [InlineData(null)] // silence
    public async Task Switching_off_never_forces(string? answer)
    {
        BoxSession s = Connected();
        for (int n = 1; n <= 4; n++)
        {
            box.Answers[":61," + n + ",0#"] = answer;
            await s.SwitchPowerOutputAsync(n, false);
        }

        Thread.Sleep(200);
        Assert.Equal([":61,1,0#", ":61,2,0#", ":61,3,0#", ":61,4,0#"], Switching);
    }

    [Theory]
    [InlineData("S,1,0,1,2", true)]
    [InlineData("S,1,0,0,2", true)] // without 12 V, when :60 does not show it
    [InlineData("S,1,0,1,15", false)] // others: clearing would give this output new retries (PROTOCOL section 5)
    [InlineData("S,1,0,1,0", false)]
    public async Task Switching_off_and_clearing_clears_only_a_latched_output(string status, bool clears)
    {
        BoxSession s = Connected();
        box.Answers[":61,2,0#"] = box.Answers[":62,2#"] = "OK";
        box.Answers[":33#"] = status;

        Assert.True((await s.SwitchPowerOutputOffAndClearAsync(2)).IsDone);

        string[] expected = clears ? [":61,2,0#", ":33#", ":62,2#"] : [":61,2,0#", ":33#"];
        Assert.Equal(expected, box.Sent.Where(c => c.StartsWith(":6", StringComparison.Ordinal) && c != ":60#" || c == ":33#"));
    }

    [Fact]
    public async Task Switching_off_and_clearing_ends_with_the_first_error()
    {
        BoxSession s = Connected();
        box.Answers[":33#"] = null;
        box.Answers[":61,2,0#"] = "ERR,18";
        Assert.Equal(BoxError.Protected, (await s.SwitchPowerOutputOffAndClearAsync(2)).ErrorCode);
        Assert.DoesNotContain(":33#", box.Sent);

        box.Answers[":61,2,0#"] = "OK";
        Assert.Equal(CommandOutcome.Unknown, (await s.SwitchPowerOutputOffAndClearAsync(2)).Outcome);
        Assert.DoesNotContain(":62,2#", box.Sent);
    }

    [Fact]
    public void Only_a_latched_state_is_a_fault()
    {
        PowerOutputState[] latched = [.. Enum.GetValues(typeof(PowerOutputState)).Cast<PowerOutputState>().Where(s => BoxText.DescribeFault(s) != null)];

        Assert.Equal([PowerOutputState.Overcurrent, PowerOutputState.SwitchFault], latched);
    }

    [Fact]
    public async Task Only_the_method_named_so_forces()
    {
        BoxSession s = Connected();
        box.Answers[":61,1,0,F#"] = "OK";

        Assert.True((await s.ForceProtectedPowerOutputOffAsync(1)).IsDone);
        Assert.Equal([":61,1,0,F#"], Switching);
    }
}
