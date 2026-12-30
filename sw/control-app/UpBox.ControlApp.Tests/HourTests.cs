// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Headless.XUnit;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The memory behind the chart (#380). Its clock is driven by the test.</summary>
public class HourTests
{
    private static readonly DateTimeOffset Start = new(2026, 12, 30, 20, 0, 0, TimeSpan.Zero);

    [Fact]
    public void It_has_the_last_hour_and_its_memory_does_not_grow()
    {
        var hour = new LastHour(HourRecorder.Columns);
        int reserved = hour.Bytes;
        Assert.InRange(reserved, 1, 300_000);
        var row = new float[HourRecorder.Columns];
        Fill(0, LastHour.Seconds + 1); // everything is compiled after this
        long before = GC.GetAllocatedBytesForCurrentThread();
        Fill(LastHour.Seconds + 1, 5 * LastHour.Seconds);
        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);

        Assert.Equal(reserved, hour.Bytes);
        Assert.Equal(LastHour.MaxRows, hour.Count);
        Assert.Equal(Start.AddSeconds(5 * LastHour.Seconds - 1), hour.TimeOf(hour.Count - 1));
        Assert.Equal(TimeSpan.FromHours(1), hour.TimeOf(hour.Count - 1) - hour.TimeOf(0));
        for (int i = 0; i < hour.Count; i++) Assert.Equal((hour.TimeOf(i) - Start).TotalSeconds, hour.Get(i, 17));

        void Fill(int from, int to)
        {
            for (int s = from; s < to; s++)
            {
                Array.Fill(row, s);
                hour.Add(Start.AddSeconds(s), row);
            }
        }
    }

    [Fact]
    public void A_second_has_one_row()
    {
        var hour = new LastHour(1);
        Assert.True(hour.Add(Start, [1]));
        Assert.False(hour.Add(Start.AddMilliseconds(900), [2]));
        Assert.True(hour.Add(Start.AddMilliseconds(1000), [3]));
        Assert.Equal((2, 1f, 3f), (hour.Count, hour.Get(0, 0), hour.Get(1, 0)));
    }

    [Fact]
    public void A_break_has_one_empty_row()
    {
        var hour = new LastHour(1);
        hour.Break(RowNote.NotConnected);
        Assert.Equal(0, hour.Count);
        hour.Add(Start, [1]);
        hour.Break(RowNote.NotConnected);
        hour.Break(RowNote.NotConnected);
        hour.Add(Start.AddMinutes(10), [2], RowNote.ConnectedAgain);
        Assert.Equal([RowNote.None, RowNote.NotConnected, RowNote.ConnectedAgain], Notes(hour));
        Assert.True(float.IsNaN(hour.Get(1, 0)));
    }

    [Fact]
    public void A_sleep_of_the_computer_is_a_gap_and_a_slow_second_is_not()
    {
        var hour = new LastHour(1);
        hour.Add(Start, [1]);
        hour.Add(Start.AddSeconds(5), [2]);
        Assert.Equal(2, hour.Count);
        hour.Add(Start.AddSeconds(65), [3]);
        Assert.Equal([RowNote.None, RowNote.None, RowNote.NotRecorded, RowNote.None], Notes(hour));

        hour.Add(Start.AddHours(9), [4]);
        Assert.Equal((1, 4f), (hour.Count, hour.Get(0, 0)));
    }

    [Fact]
    public void A_clock_that_is_set_back_loses_nothing()
    {
        var hour = new LastHour(1);
        for (int s = 0; s < LastHour.MaxRows; s++) hour.Add(Start.AddSeconds(s), [s]);
        DateTimeOffset last = hour.TimeOf(hour.Count - 1);
        Assert.False(hour.Add(last.AddSeconds(-2), [-1])); // it goes on as soon as the time is reached again
        Assert.True(hour.Add(last.AddHours(-2), [9999]));
        Assert.Equal((LastHour.MaxRows, 1f, 9999f), (hour.Count, hour.Get(0, 0), hour.Get(hour.Count - 1, 0)));
        for (int i = 1; i < hour.Count; i++) Assert.Equal(1, (hour.TimeOf(i) - hour.TimeOf(i - 1)).TotalSeconds);
    }

    [Fact]
    public void Any_order_of_events_keeps_the_rows_in_order_and_within_the_hour()
    {
        for (int seed = 0; seed < 200; seed++)
        {
            var random = new Random(seed);
            var hour = new LastHour(1);
            DateTimeOffset time = Start;
            for (int i = 0; i < 3000; i++)
            {
                time = time.AddSeconds(random.Next(40) switch { 0 => random.Next(5000), 1 => -random.Next(5000), 2 => -random.NextDouble(), _ => random.NextDouble() * 4 });
                if (random.Next(20) == 0) hour.Break(RowNote.NotConnected);
                hour.Add(time, [i]);
                Assert.InRange(hour.Count, 1, LastHour.MaxRows);
            }

            for (int i = 1; i < hour.Count; i++) Assert.True(hour.TimeOf(i) > hour.TimeOf(i - 1), "seed " + seed);
            Assert.True(hour.TimeOf(hour.Count - 1) - hour.TimeOf(0) <= TimeSpan.FromHours(1), "seed " + seed);
        }
    }

    // ---------------------------------------------------------------- from the box

    [AvaloniaFact]
    public void Each_value_has_its_column()
    {
        var box = new Recorded();
        box.Say(Polls.Input, "I,1,12080,3420,");
        box.Say(Polls.PowerOutputs, "P,3,1,1250,1,900,0,0");
        box.Say(Polls.DewChannels, "D,2,1,2,14,1500,81,1,1,45,1450,-12,0,45");
        box.Say(Polls.AmbientAir, "W,2,65,910,51");
        box.Say(Polls.Housekeeping, "H,412,3301,,,0,0,312,405,0,0,0");
        box.Say(Polls.Fan, "A,2,30,1500");
        box.Tick();
        Assert.Equal((3, 2, true), (box.Recorder.Outputs, box.Recorder.DewChannels, box.Recorder.HasFan));
        const float none = float.NaN;
        Assert.Equal([3.42f, 1.25f, 0.9f, 0, none, 6.5f, 5.1f, 8.1f, -1.2f, none, none, 31.2f, 41.2f, 14, 45, none, none, 30], box.LastRow);
    }

    [AvaloniaFact]
    public void What_the_box_does_not_tell_is_missing_and_never_0()
    {
        var box = new Recorded();
        box.Say(Polls.Input, "I,,,,");
        box.Say(Polls.PowerOutputs, "P,3,4,,4,,4,");
        box.Say(Polls.DewChannels, "D,2,4,1,0,0,,4,1,0,0,,45,45");
        box.Refuse(Polls.AmbientAir, BoxError.NoSensor);
        box.Say(Polls.Housekeeping, "H,412,3301,,,0,0,,,0,0,0");
        box.Say(Polls.Fan, "A,0,0,0");
        box.Tick();
        float[] row = box.LastRow;
        Assert.Equal(0, row[HourRecorder.DewLevel]);
        Assert.Equal(41.2f, row[HourRecorder.Mcu]);
        Assert.All([HourRecorder.Input, HourRecorder.Output, HourRecorder.Air, HourRecorder.DewPoint, HourRecorder.Probe, HourRecorder.Inside, HourRecorder.FanLevel],
            c => Assert.True(float.IsNaN(row[c]), "column " + c));
        Assert.False(box.Recorder.HasFan);
    }

    /// <summary>The answers are those of the simulator to a short on output 2, a clear and On, in safe mode too.</summary>
    [AvaloniaTheory]
    [InlineData("P,3,1,900,1,,0,0", float.NaN)] // the switch signals the fault, or the output comes on after a clear
    [InlineData("P,3,1,900,3,0,0,0", 0)] // latched by the switch
    [InlineData("P,3,1,900,2,0,0,0", 0)] // latched by overcurrent
    [InlineData("P,3,1,900,0,0,0,0", 0)] // cleared
    [InlineData("P,3,4,,4,,4,", float.NaN)] // no 12 V
    public void An_output_with_a_fault_has_the_current_that_the_box_tells(string answer, float current)
    {
        var box = new Recorded();
        box.Say(Polls.PowerOutputs, answer);
        box.Tick();
        Assert.Equal(current, box.LastRow[HourRecorder.Output + 1]);
    }

    [AvaloniaFact]
    public void A_question_without_an_answer_for_more_than_5_s_leaves_a_gap()
    {
        var box = new Recorded();
        box.Say(Polls.Input, "I,1,12080,3420,");
        for (int s = 0; s < 10; s++) box.Tick();
        Assert.Equal(10, box.Hour.Count);
        Assert.Equal(6, Enumerable.Range(0, 10).Count(i => box.Hour.Get(i, 0) == 3.42f));
        Assert.True(float.IsNaN(box.LastRow[0]));
    }

    [AvaloniaFact]
    public void After_a_loss_the_hour_stays_until_the_box_is_back()
    {
        var box = new Recorded();
        box.Say(Polls.Input, "I,1,12080,3420,");
        box.Tick();
        box.Lose();
        for (int s = 0; s < 1800; s++) box.Tick();
        Assert.Equal([RowNote.None, RowNote.NotConnected], Notes(box.Hour));
        box.Identify();
        box.Tick();
        box.Tick();
        Assert.Equal([RowNote.None, RowNote.NotConnected, RowNote.ConnectedAgain, RowNote.None], Notes(box.Hour));
    }

    [AvaloniaFact]
    public void A_restart_that_was_too_short_for_a_gap_is_noted()
    {
        var box = new Recorded();
        box.Tick();
        box.Identify();
        box.Tick();
        box.Tick();
        Assert.Equal([RowNote.None, RowNote.ConnectedAgain, RowNote.None], Notes(box.Hour));
    }

    [AvaloniaFact]
    public void Another_box_starts_anew_and_the_same_one_goes_on()
    {
        var box = new Recorded();
        box.Say(Polls.PowerOutputs, "P,3,1,1250,1,900,0,0");
        box.Tick();
        _ = box.Link.Disconnect();
        box.Tick();
        Assert.Equal([RowNote.None, RowNote.NotConnected], Notes(box.Hour));
        box.Identify();
        box.Link.Connect(Recorded.Box);
        box.Tick();
        Assert.Equal(RowNote.ConnectedAgain, Notes(box.Hour)[^1]);

        box.Forget();
        box.Link.Connect(BoxTarget.Usb("51AB00000099"));
        Assert.Equal((0, 0), (box.Hour.Count, box.Recorder.Outputs));
        box.Identify();
        box.Tick();
        Assert.Equal([RowNote.None], Notes(box.Hour)); // the first connection with that one
    }

    private static List<RowNote> Notes(LastHour hour) => [.. Enumerable.Range(0, hour.Count).Select(hour.NoteOf)];

    /// <summary>A recorder on a box whose answers and clock the test makes. No session of its own runs, so nothing happens by itself.</summary>
    private sealed class Recorded : IBoxSession
    {
        public static readonly BoxTarget Box = BoxTarget.Usb("51AB00000002");
        private readonly Dictionary<string, Reading> readings = [];
        private DateTimeOffset now = Start;
        private BoxIdentity? identity;

        public Recorded()
        {
            Link = new(_ => this, new Log(null));
            Recorder = new(Link) { Clock = () => now };
            Identify();
            Link.Connect(Box); // the first row
            Recorder.Hour.Clear();
        }

        public BoxConnection Link { get; }

        public HourRecorder Recorder { get; }

        public LastHour Hour => Recorder.Hour;

        public float[] LastRow => [.. Enumerable.Range(0, HourRecorder.Columns).Select(c => Hour.Get(Hour.Count - 1, c))];

        public BoxSnapshot Snapshot { get; private set; } = null!;

        public BoxSettings Settings => new(this);

        public void Tick()
        {
            now = now.AddSeconds(1);
            Recorder.Record();
        }

        public void Say<T>(Poll<T> poll, string answer)
            where T : class => Put(poll, Reply.Parse(answer));

        public void Refuse(Poll poll, int error) => Put(poll, new(ReplyKind.Error, "ERR," + error) { ErrorCode = error });

        public void Identify() => Publish(ConnectionState.Connected, identity = new("BASE1", "FW0.1.0", "51AB00000002", default));

        public void Lose() => Publish(ConnectionState.Reconnecting, identity);

        public void Forget()
        {
            readings.Clear();
            Publish(ConnectionState.Connecting, null);
        }

        private void Put(Poll poll, Reply reply)
        {
            readings[poll.Command] = poll.Read(reply, now.AddSeconds(1));
            Publish(Snapshot.Connection, identity);
        }

        private void Publish(ConnectionState state, BoxIdentity? box) => Snapshot = new(state, "COM1", box, null, new Dictionary<string, Reading>(readings));

        public event Action<BoxSnapshot>? Changed { add { } remove { } }

        public event Action<Traffic>? Exchanged { add { } remove { } }

        public event Action? SettingsChangedElsewhere { add { } remove { } }

        public void Add(Poll poll)
        {
        }

        public void Connect()
        {
        }

        public void Disconnect()
        {
        }

        public void Dispose()
        {
        }

        public Task<CommandResult> ExecuteAsync(string command) => Task.FromResult(new CommandResult(CommandOutcome.NotSent, "", 0, "") { IsConnectionLost = true });

        public Task<SettingResult> SetSettingAsync(string key, string value) => throw new NotSupportedException();

        public Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known) => throw new NotSupportedException();
    }
}
