// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>Switches 3 to 6: level and automatic mode of the Dew Channels. No level that nobody meant may ever get to the box.</summary>
public sealed class DewSwitchTests : IDisposable
{
    private const short Level1 = 3, Level2 = 4, Automatic1 = 5, Automatic2 = 6, Reduced = 19;

    /// <summary>One Dew Channel as the firmware runs it (<c>dew_channels.cpp</c>).</summary>
    private sealed class FakeChannel
    {
        public volatile int Mode, Manual, Automatic = 35, Max = 100, Share = 100, Latched;
        public volatile bool Paused, Shorted, IsMeasured = true;

        public int Duty => Paused || Latched != 0 || Mode == 0 ? 0 : Math.Min(Share, Wanted);

        public int Wanted => Mode == 0 ? 0 : Math.Min(Max, Mode == 1 ? Manual : Automatic);

        public string Read(bool powered) => !powered ? "4," + Mode + ",0,,52"
            : (Latched != 0 ? Latched : Mode == 0 ? 0 : 1) + "," + Mode + "," + Duty + "," + (Duty == 0 ? "0" : IsMeasured ? "1204" : "") + ",52";
    }

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly FakeChannel[] channels = [new(), new()];
    private readonly List<Switch> devices = [];
    private readonly SharedBox shared;
    private volatile bool powered = true, safeMode, tellsLevel; // of :65#, which older firmware does not tell

    public DewSwitchTests()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = n == 1 ? "1" : "0";
        }

        fake.Answers[":51,dew.1.name#"] = fake.Answers[":51,dew.2.name#"] = "";
        fake.Answers[":51,dew.pwm_hz#"] = "10";
        fake.OnCommand = Answer;
        shared = new SharedBox(_ =>
        {
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: 50));
            session.Add(Polls.Status);
            session.Add(Polls.PowerOutputs);
            session.Add(Polls.Housekeeping);
            return session;
        }, new FakeChosenBox());
    }

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private void Answer(string command)
    {
        if (command.StartsWith(":66,", StringComparison.Ordinal))
        {
            string[] p = command.TrimEnd('#').Split(',');
            FakeChannel channel = channels[int.Parse(p[1]) - 1];
            int mode = int.Parse(p[2]);
            fake.Answers[command] = mode != 0 && !powered ? "ERR,19" : mode != 0 && channel.Latched != 0 ? "ERR,21" : "OK";
            if (fake.Answers[command] != "OK") return;
            if (p.Length > 3) channel.Manual = int.Parse(p[3]);
            channel.Mode = mode;
            if (mode != 0 && channel.Shorted) (channel.Mode, channel.Latched) = (0, 3);
        }
        else if (command.StartsWith(":67,", StringComparison.Ordinal))
        {
            channels[command[4] - '1'].Latched = 0;
            fake.Answers[command] = "OK";
        }

        fake.Answers[":65#"] = "D,2," + string.Join(",", channels.Select(c => c.Read(powered))) + (tellsLevel ? "," + channels[0].Manual + "," + channels[1].Manual : "");
        fake.Answers[":33#"] = "S,1,0," + ((safeMode ? 0x21 : 1) + (channels.Any(c => c.Share < c.Wanted) ? 4 : 0)).ToString("X") + "," + ((channels[0].Latched != 0 ? 0x10 : 0) + (channels[1].Latched != 0 ? 0x20 : 0)).ToString("X");
    }

    private ISwitchV3 Connected(Func<long>? clock = null)
    {
        devices.Add(new Switch(shared, clock));
        ISwitchV3 device = devices.Last();
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 30000));

    /// <summary>The snapshot is from after this call.</summary>
    private void NextReading()
    {
        int before = Readings();
        Eventually(() => Readings() >= before + 2);

        int Readings() => fake.Sent.Count(c => c == ":65#");
    }

    /// <summary>Everything that changes a Dew Channel.</summary>
    private string[] Commands => [.. fake.Sent.Where(c => c.StartsWith(":66", StringComparison.Ordinal) || c.StartsWith(":67", StringComparison.Ordinal))];

    // ---------------------------------------------------------------- numbers and places

    /// <summary>
    /// NINA's Set Switch Value stores the place in the list of writable switches. Those of Power Output 2 and 3 are as
    /// before the Dew Channels came, and a program that knows nothing of them sends nothing to them.
    /// </summary>
    [Theory]
    [InlineData("1", new[] { "Power Output 2", "Power Output 3", "Dew 1", "Dew 2", "Dew 1 automatic", "Dew 2 automatic" })]
    [InlineData("0", new[] { "Host Output", "Power Output 2", "Power Output 3", "Dew 1", "Dew 2", "Dew 1 automatic", "Dew 2 automatic" })]
    public void The_places_in_the_list_of_NINA_are_fixed(string isHostProtected, string[] places)
    {
        fake.Answers[":51,po.1.protect#"] = isHostProtected;
        ISwitchV3 device = Connected();

        Assert.Equal(places, Writable().Select(device.GetSwitchName));

        // Nothing that happens to a Dew Channel moves a place.
        powered = false;
        channels[0].Latched = 2;
        NextReading();
        Assert.Equal(places, Writable().Select(device.GetSwitchName));

        IEnumerable<short> Writable() => Enumerable.Range(0, device.MaxSwitch).Select(id => (short)id).Where(device.CanWrite);
    }

    [Fact]
    public void Name_range_and_description()
    {
        fake.Answers[":51,dew.2.name#"] = "Esprit dew";
        ISwitchV3 device = Connected();

        Assert.Equal(["Dew 1", "Esprit dew", "Dew 1 automatic", "Esprit dew automatic"], new[] { Level1, Level2, Automatic1, Automatic2 }.Select(device.GetSwitchName));
        foreach (short id in new[] { Level1, Level2, Automatic1, Automatic2 })
        {
            Assert.Equal((0, id < Automatic1 ? 100 : 1, 1), (device.MinSwitchValue(id), device.MaxSwitchValue(id), device.SwitchStep(id)));
            Assert.True(device.CanWrite(id) && device.CanAsync(id) && device.StateChangeComplete(id));
            Assert.Contains("Dew Channel " + (id % 2 == 1 ? 1 : 2) + ":", device.GetSwitchDescription(id));
            Assert.Throws<MethodNotImplementedException>(() => device.SetSwitchName(id, "x"));
            device.CancelAsync(id); // nothing is running
            Assert.True(device.StateChangeComplete(id));
        }

        Assert.Contains("in %", device.GetSwitchDescription(Level1));
    }

    // ---------------------------------------------------------------- setting

    [Fact]
    public void A_sequence_sets_40_percent_and_then_automatic()
    {
        ISwitchV3 device = Connected();

        device.SetSwitchValue(Level1, 40);
        Assert.Equal((40, 0), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
        device.SetSwitchValue(Automatic1, 1);
        Assert.Equal((35, 1), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1))); // the level of the control
        Assert.Equal((0, 0), (device.GetSwitchValue(Level2), device.GetSwitchValue(Automatic2)));

        Assert.Equal([":66,1,1,40#", ":66,1,2#"], Commands);
    }

    [Fact]
    public void A_level_ends_automatic_mode_and_0_switches_off()
    {
        channels[1].Mode = 2;
        ISwitchV3 device = Connected();
        Assert.True(device.GetSwitch(Automatic2));

        device.SetAsyncValue(Level2, 55);
        Eventually(() => device.StateChangeComplete(Level2));
        Assert.Equal((55, 0), (device.GetSwitchValue(Level2), device.GetSwitchValue(Automatic2)));

        device.SetSwitchValue(Level2, 0);
        Assert.False(device.GetSwitch(Level2));
        Assert.Equal((0, 0), (channels[1].Mode, channels[1].Duty));
        Assert.Equal([":66,2,1,55#", ":66,2,0,0#"], Commands);
    }

    [Theory]
    [InlineData(39.5, ":66,1,1,40#")]
    [InlineData(40.4, ":66,1,1,40#")]
    [InlineData(0.4, ":66,1,0,0#")]
    [InlineData(100, ":66,1,1,100#")]
    public void A_value_between_two_steps_goes_to_the_nearest(double value, string command)
    {
        Connected().SetSwitchValue(Level1, value);
        Assert.Equal([command], Commands);
    }

    [Theory]
    [InlineData(-1)]
    [InlineData(100.5)]
    [InlineData(double.NaN)]
    public void A_level_outside_the_range_is_refused(double value)
    {
        ISwitchV3 device = Connected();
        Assert.Throws<InvalidValueException>(() => device.SetSwitchValue(Level1, value));
        Assert.Throws<InvalidValueException>(() => device.SetAsyncValue(Level1, value));
        Assert.Throws<InvalidValueException>(() => device.SetSwitchValue(Automatic1, 40)); // meant for the level
        Assert.Empty(Commands);
    }

    /// <summary>ASCOM: "A call to SetSwitch() True must set the value to MaxSwitchValue()". NINA never calls it for them.</summary>
    [Fact]
    public void SetSwitch_of_a_level_sets_100_or_0()
    {
        ISwitchV3 device = Connected();
        device.SetSwitch(Level1, true);
        Assert.Equal(100, device.GetSwitchValue(Level1));
        device.SetSwitch(Level1, false);
        Assert.Equal(0, device.GetSwitchValue(Level1));
    }

    // ---------------------------------------------------------------- canceling

    [Fact]
    public void After_a_cancel_the_channel_heats_and_the_next_change_counts()
    {
        channels[0].Paused = true; // so that the first change waits
        ISwitchV3 device = Connected();
        device.SetAsyncValue(Level1, 40);
        Assert.False(device.StateChangeComplete(Level1));
        device.CancelAsync(Level1);
        Assert.Throws<ASCOM.OperationCancelledException>(() => device.StateChangeComplete(Level1));
        Eventually(() => device.GetSwitchValue(Level1) == 40);

        device.SetAsyncValue(Level1, 70);
        Assert.False(device.StateChangeComplete(Level1));
        channels[0].Paused = false;
        Eventually(() => device.StateChangeComplete(Level1));
        Assert.Equal((70, 70), (device.GetSwitchValue(Level1), channels[0].Duty));
        Assert.Equal([":66,1,1,40#", ":66,1,1,70#"], Commands);
    }

    /// <summary>The first change goes on after the cancel, and here clears a fault. The second one must still be the last.</summary>
    [Theory]
    [InlineData(Level1, 40)]
    [InlineData(Automatic1, 1)]
    public void Level_0_right_after_a_canceled_change_stays_off(short id, double value)
    {
        ISwitchV3 device = Connected();
        for (int i = 0; i < 20; i++)
        {
            channels[0].Latched = 3;
            device.SetAsyncValue(id, value);
            device.CancelAsync(id);
            device.SetAsyncValue(Level1, 0);
            Eventually(() => device.StateChangeComplete(Level1));
            Assert.Equal((0, 0), (channels[0].Mode, channels[0].Latched));
            Assert.Equal(":66,1,0,0#", Commands.Last());
        }
    }

    // ---------------------------------------------------------------- the manual level

    /// <summary>The box knows it best. The driver names no level, so it cannot take 0 % of a pause or one of the control for it.</summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)] // in a pause, where the box applies 0 %
    public void Automatic_off_returns_to_the_level_that_the_box_kept(bool isPaused)
    {
        (channels[0].Mode, channels[0].Manual, channels[0].Paused) = (2, 45, isPaused); // the driver has never seen the 45
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 50));
        Assert.Equal(isPaused ? 0 : 35, device.GetSwitchValue(Level1));

        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal([":66,1,1#"], Commands);
        channels[0].Paused = false;
        Eventually(() => device.GetSwitchValue(Level1) == 45);
        Assert.False(device.GetSwitch(Automatic1));
    }

    [Theory]
    [InlineData(":66,1,2,20#")] // sets the manual level without leaving automatic mode
    [InlineData(":66,1,1,20#|:66,1,2#")]
    public void Automatic_off_returns_to_a_level_that_another_program_set(string commands)
    {
        ISwitchV3 nina = Connected(), app = Connected();
        nina.SetSwitchValue(Level1, 40);
        nina.SetSwitchValue(Automatic1, 1);
        foreach (string command in commands.Split('|')) Assert.Contains("Done", app.Action("UpBox:Raw", command));

        nina.SetSwitchValue(Automatic1, 0);
        Assert.Equal((20, 20), (channels[0].Duty, nina.GetSwitchValue(Level1)));
    }

    [Fact]
    public void After_0_percent_automatic_off_heats_with_nothing()
    {
        long time = 0;
        ISwitchV3 device = Connected(() => time >= 0 ? Interlocked.Add(ref time, 50) : throw new Xunit.Sdk.XunitException("It waits for the heating"));
        foreach (double level in new[] { 70, 0 }) device.SetSwitchValue(Level1, level);
        device.SetSwitchValue(Automatic1, 1);
        time = long.MinValue; // the clock now fails the test
        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal((0, 0, 0), (channels[0].Duty, device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
    }

    /// <summary>The channel begins to heat with the manual level, so a short shows now.</summary>
    [Fact]
    public void Automatic_off_into_a_short_fails_with_the_reason()
    {
        channels[0].Automatic = 0; // as from off
        ISwitchV3 device = Connected();
        device.Action("UpBox:Raw", ":66,1,2,60#");
        channels[0].Shorted = true;
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Automatic1, 0)).Message);
        Assert.Equal((0, 0), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
        Assert.Equal([":66,1,2,60#", ":66,1,1#"], Commands);
    }

    /// <summary>The latch comes some time after the command, as on the bench.</summary>
    [Fact]
    public void Automatic_off_waits_until_the_channel_has_heated()
    {
        (channels[0].Mode, channels[0].Manual) = (2, 60);
        ISwitchV3 device = Connected();
        int readings = 0;
        fake.OnCommand = command =>
        {
            if (command == ":65#" && Commands.Length > 0 && ++readings == 3) (channels[0].Mode, channels[0].Latched) = (0, 3);
            Answer(command);
        };
        Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Automatic1, 0));
    }

    /// <summary>Until the next on-time the box tells the current from before the command, and does not see the short yet.</summary>
    [Theory]
    [InlineData(1, Level1, 50)]
    [InlineData(1, Automatic1, 0)]
    [InlineData(1, Automatic1, 1)]
    [InlineData(3, Level1, 50)]
    [InlineData(10, Level1, 50)]
    public void A_short_shows_only_with_the_next_pulse(int hz, short id, double value)
    {
        fake.Answers[":51,dew.pwm_hz#"] = hz.ToString();
        (channels[0].Mode, channels[0].Manual) = (id == Automatic1 && value == 0 ? 2 : 1, 60);
        long time = 0, sent = -1;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 10));
        fake.OnCommand = command =>
        {
            Answer(command);
            if (command.StartsWith(":66", StringComparison.Ordinal)) sent = Interlocked.Read(ref time);
            if (command != ":65#" || sent < 0 || Interlocked.Read(ref time) - sent < 1000 / hz + 10) return;
            (channels[0].Mode, channels[0].Latched) = (0, 3);
            Answer(command);
        };
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(id, value)).Message);
    }

    [Fact]
    public void Automatic_off_fails_if_the_known_level_does_not_heat()
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 50));
        device.SetSwitchValue(Level1, 40);
        device.SetSwitchValue(Automatic1, 1);
        channels[0].Paused = true;
        string message = Assert.Throws<DriverException>(() => device.SetSwitchValue(Automatic1, 0)).Message;
        Assert.Contains("did not heat steadily within 5 s", message);
        Assert.DoesNotContain("safe mode", message); // the driver does not know the cause
    }

    /// <summary>The driver learns of a restart only from the answer to its next command.</summary>
    [Fact]
    public void Automatic_off_right_after_a_restart_looks_at_the_mode_again()
    {
        (channels[0].Mode, channels[0].Manual) = (2, 60);
        ISwitchV3 device = Connected();
        for (int i = 0; i < 10; i++)
        {
            channels[0].Mode = 2;
            fake.Restart();
            device.SetSwitchValue(Automatic1, 0);
            Assert.Equal(1, channels[0].Mode);
        }
    }

    [Fact]
    public void Automatic_off_says_that_nothing_was_changed_if_the_mode_is_not_known()
    {
        (channels[0].Mode, channels[0].Manual) = (2, 60);
        ISwitchV3 device = Connected();
        fake.OnCommand = command =>
        {
            Answer(command);
            if (command == ":65#") fake.Answers[command] = null; // so the box is identified again after each of them
        };
        Task change = Task.Factory.StartNew(() => device.SetSwitchValue(Automatic1, 0), TaskCreationOptions.LongRunning);
        Assert.True(((IAsyncResult)change).AsyncWaitHandle.WaitOne(60000), "It never ends, and keeps the turn");
        string message = Assert.ThrowsAny<DriverException>(() => change.GetAwaiter().GetResult()).Message;
        Assert.Contains("Nothing was changed", message);
        Assert.DoesNotContain("carried out", message);
        Assert.Empty(Commands);
    }

    /// <summary>The box would switch on a channel that is off, with a level from long ago.</summary>
    [Theory]
    [InlineData(0, 0)]
    [InlineData(1, 0)]
    [InlineData(0, 2)] // latched
    public void Automatic_off_changes_nothing_when_the_mode_is_another_one(int mode, int latched)
    {
        (channels[0].Mode, channels[0].Manual, channels[0].Latched) = (mode, 60, latched);
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Automatic1, 0);
        device.SetSwitch(Automatic1, false);
        Assert.Empty(Commands);
        Assert.Equal((mode, latched), (channels[0].Mode, channels[0].Latched));
    }

    /// <summary>The last poll showed automatic mode, but another program has switched the channel off since.</summary>
    [Fact]
    public void Automatic_off_looks_at_the_mode_of_now()
    {
        (channels[0].Mode, channels[0].Manual) = (2, 60);
        ISwitchV3 device = Connected();
        fake.OnCommand = command =>
        {
            if (command == ":65#" && channels[0].Mode == 2) channels[0].Mode = 0;
            Answer(command);
        };
        device.SetSwitchValue(Automatic1, 0);
        Assert.Empty(Commands);
    }

    /// <summary>Off from another program must not get between the look at the mode and the command, which would switch it on again.</summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Off_from_another_program_stays_off(bool raw)
    {
        (channels[0].Mode, channels[0].Manual) = (2, 60);
        ISwitchV3 device = Connected(), other = Connected();
        for (int i = 0; i < 20; i++)
        {
            channels[0].Mode = 2;
            channels[0].Manual = 60;
            Task off = Task.Factory.StartNew(() =>
            {
                if (raw) other.Action("UpBox:Raw", ":66,1,0#");
                else other.SetSwitchValue(Level1, 0);
            }, TaskCreationOptions.LongRunning);
            device.SetSwitchValue(Automatic1, 0);
            await off;
            Assert.Equal(0, channels[0].Mode);
        }
    }

    // ---------------------------------------------------------------- what the level shows

    /// <summary>NINA waits until it reads what it has set, and shows an error after some seconds if it does not.</summary>
    [Fact]
    public void A_limited_level_reads_as_it_was_set()
    {
        channels[0].Max = 60;
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 80);
        Assert.Equal((80, 60), (device.GetSwitchValue(Level1), channels[0].Duty));
        NextReading();
        Assert.Equal(80, device.GetSwitchValue(Level1));

        device.SetSwitchValue(Automatic1, 1);
        Assert.Equal(35, device.GetSwitchValue(Level1));
        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal(80, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void In_a_pause_the_level_stays()
    {
        (channels[0].Mode, channels[0].Manual) = (1, 45); // set before the driver started
        ISwitchV3 device = Connected();
        Assert.Equal(45, device.GetSwitchValue(Level1));
        channels[0].Paused = true;
        NextReading();
        Assert.Equal(45, device.GetSwitchValue(Level1));
        Assert.True(device.GetSwitch(Level1));
    }

    [Fact]
    public void A_level_that_is_not_known_yet_shows_what_is_applied()
    {
        (channels[0].Mode, channels[0].Manual, channels[0].Paused) = (1, 45, true);
        ISwitchV3 device = Connected();
        Assert.Equal(0, device.GetSwitchValue(Level1));
        channels[0].Paused = false;
        Eventually(() => device.GetSwitchValue(Level1) == 45);
        Assert.Empty(Commands);
    }

    [Theory]
    [InlineData(":66,1,1,20#", 20)]
    [InlineData(":66,1,1,90#", 90)]
    [InlineData(":66,1,1,0#", 0)]
    [InlineData(":66,1,0#", 0)]
    [InlineData(":66,1,2#", 35)]
    public void A_change_by_another_program_shows(string command, double level)
    {
        ISwitchV3 nina = Connected(), app = Connected();
        nina.SetSwitchValue(Level1, 40);
        app.Action("UpBox:Raw", command);
        Eventually(() => nina.GetSwitchValue(Level1) == level);
        NextReading();
        Assert.Equal(level, nina.GetSwitchValue(Level1));
    }

    [Fact]
    public void After_a_restart_the_level_is_that_of_the_box_and_nothing_is_sent_again()
    {
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 80);
        channels[0].Manual = 30; // dew.1.manual, after a power-on
        fake.Restart();
        Eventually(() => device.GetSwitchValue(Level1) == 30);
        Assert.Equal([":66,1,1,80#"], Commands);
    }

    [Fact]
    public void Without_12_V_the_level_is_0_and_the_mode_stays()
    {
        channels[1].Mode = 2;
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 40);
        powered = false;
        Eventually(() => device.GetSwitchValue(Level1) == 0);
        Assert.Equal((0, 1), (device.GetSwitchValue(Level2), device.GetSwitchValue(Automatic2)));

        Assert.Contains("12 V supply", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Level1, 50)).Message);
        Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Automatic1, 1));
        device.SetSwitchValue(Level1, 0); // off works, also for the time when 12 V is back
        Assert.Equal(0, channels[0].Mode);

        powered = true;
        Eventually(() => device.GetSwitchValue(Level2) == 35);
        Assert.Equal(0, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void In_safe_mode_the_level_is_the_applied_one()
    {
        safeMode = true;
        channels[0].Max = 25; // the level it had before
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 80);
        Assert.Equal(25, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void A_level_that_never_heats_fails()
    {
        safeMode = true;
        channels[0].Max = 0;
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 50));
        Assert.Contains("did not heat steadily within 5 s", Assert.Throws<DriverException>(() => device.SetSwitchValue(Level1, 80)).Message);
        Assert.Equal(0, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void A_channel_whose_current_is_not_measured_can_be_set()
    {
        channels[0].IsMeasured = false;
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 50));
        device.SetSwitchValue(Level1, 40);
        Assert.Equal(40, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void Firmware_without_dew_channels_reads_off_and_says_what_to_do()
    {
        fake.OnCommand = command =>
        {
            if (command.StartsWith(":65", StringComparison.Ordinal) || command.StartsWith(":66", StringComparison.Ordinal)) fake.Answers[command] = "ERR,10";
        };
        ISwitchV3 device = Connected();
        Assert.Equal([0, 0, 0, 0], new[] { Level1, Level2, Automatic1, Automatic2 }.Select(device.GetSwitchValue));
        Assert.Contains("Update the firmware", Assert.Throws<DriverException>(() => device.SetSwitchValue(Level1, 40)).Message);
        Assert.Contains("Update the firmware", Assert.Throws<DriverException>(() => device.SetSwitchValue(Automatic1, 0)).Message);
    }

    [Fact]
    public void Without_an_answer_the_command_is_reported_and_not_repeated()
    {
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 40);
        fake.OnCommand = command =>
        {
            Answer(command);
            if (command == ":66,1,1,90#") (fake.Answers[command], channels[0].Manual) = (null, 40); // it was not done
        };
        Assert.Contains("did not answer", Assert.Throws<DriverException>(() => device.SetSwitchValue(Level1, 90)).Message);
        Eventually(() => device.GetSwitchValue(Level1) == 40);
        Assert.Equal([":66,1,1,40#", ":66,1,1,90#"], Commands);
    }

    // ---------------------------------------------------------------- reduced to protect the input (#345)

    [Fact]
    public void While_the_heating_is_reduced_the_level_reads_as_it_was_set()
    {
        tellsLevel = true;
        (channels[0].Mode, channels[0].Manual, channels[0].Share) = (1, 80, 30); // before the driver started
        (channels[1].Mode, channels[1].Share) = (2, 10);
        ISwitchV3 device = Connected();
        Assert.Equal((80, 0, 1), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1), device.GetSwitchValue(Reduced)));
        Assert.Equal((10, 1), (device.GetSwitchValue(Level2), device.GetSwitchValue(Automatic2))); // the level that automatic mode applies
        Assert.True(device.GetSwitch(Reduced));

        channels[0].Share = channels[1].Share = 100;
        Eventually(() => device.GetSwitchValue(Reduced) == 0 && device.GetSwitchValue(Level2) == 35);
        Assert.Equal((80, false), (device.GetSwitchValue(Level1), device.GetSwitch(Reduced)));
        Assert.Empty(Commands);
    }

    /// <summary>Neither waits for a duty that does not come: the clock goes on only a little with each look at it.</summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void A_write_while_the_heating_is_reduced_is_done(bool isMeasured)
    {
        tellsLevel = true;
        (channels[0].Mode, channels[0].Manual, channels[0].Share, channels[0].IsMeasured) = (1, 80, 1, isMeasured);
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 10));
        foreach (double level in new double[] { 60, 100 })
        {
            device.SetSwitchValue(Level1, level);
            Assert.Equal((level, 1), (device.GetSwitchValue(Level1), channels[0].Duty));
            device.SetAsyncValue(Level1, level - 1);
            Eventually(() => device.StateChangeComplete(Level1));
            Assert.Equal(level - 1, device.GetSwitchValue(Level1));
        }

        device.SetSwitchValue(Automatic1, 1);
        Assert.Equal((1, 1), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal((99, 0), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
        Assert.Equal([":66,1,1,60#", ":66,1,1,59#", ":66,1,1,100#", ":66,1,1,99#", ":66,1,2#", ":66,1,1#"], Commands);
    }

    /// <summary>The set level is known at once, so also in a pause and after a restart, and another program can lower it.</summary>
    [Fact]
    public void The_level_that_the_box_tells_counts()
    {
        tellsLevel = true;
        (channels[0].Mode, channels[0].Manual, channels[0].Paused) = (1, 45, true);
        ISwitchV3 device = Connected();
        Assert.Equal(45, device.GetSwitchValue(Level1));
        (channels[0].Paused, channels[0].Share) = (false, 20);
        foreach (int level in new[] { 90, 25, 10 })
        {
            channels[0].Manual = level;
            Eventually(() => device.GetSwitchValue(Level1) == level);
        }

        fake.Restart();
        channels[0].Manual = 70;
        Eventually(() => device.GetSwitchValue(Level1) == 70);
        Assert.Empty(Commands);
    }

    /// <summary>The box does not go back to the set level before it is restarted, so the applied one is shown as before.</summary>
    [Fact]
    public void In_safe_mode_a_reduced_level_reads_as_it_is_applied()
    {
        tellsLevel = safeMode = true;
        (channels[0].Mode, channels[0].Manual, channels[0].Share) = (1, 80, 30);
        ISwitchV3 device = Connected();
        Assert.Equal((30, 1), (device.GetSwitchValue(Level1), device.GetSwitchValue(Reduced)));
        device.SetSwitchValue(Level1, 90);
        Assert.Equal(30, device.GetSwitchValue(Level1));
    }

    /// <summary>0 would say that the heating is not reduced.</summary>
    [Fact]
    public void Without_a_readable_status_it_is_not_known_whether_the_heating_is_reduced()
    {
        ISwitchV3 device = Connected();
        Assert.Equal((0, -1, 1, 1), (device.GetSwitchValue(Reduced), device.MinSwitchValue(Reduced), device.MaxSwitchValue(Reduced), device.SwitchStep(Reduced)));
        Assert.False(device.CanWrite(Reduced));
        Assert.Contains("-1: not known", device.GetSwitchDescription(Reduced));
        fake.OnCommand = command =>
        {
            Answer(command);
            fake.Answers[":33#"] = "S,x";
        };
        Eventually(() => device.GetSwitchValue(Reduced) == -1);
        Assert.False(device.GetSwitch(Reduced));
    }

    [Theory]
    [InlineData(false)] // no 12 V, or the input is latched off
    [InlineData(true)]
    public void A_reduced_channel_that_cannot_heat_reads_off(bool isLatched)
    {
        tellsLevel = true;
        (channels[0].Mode, channels[0].Manual, channels[0].Share) = (1, 80, 30);
        if (isLatched) (channels[0].Mode, channels[0].Latched) = (0, 2);
        else powered = false;
        ISwitchV3 device = Connected();
        Assert.Equal((0, false), (device.GetSwitchValue(Level1), device.GetSwitch(Level1)));
        Assert.Equal(isLatched ? 0 : 1, device.GetSwitchValue(Reduced));
    }

    // ---------------------------------------------------------------- latched by a fault

    [Theory]
    [InlineData(Level1, 40, ":66,1,1,40#")]
    [InlineData(Automatic1, 1, ":66,1,2#")]
    public void A_latched_channel_reads_off_with_the_reason_and_setting_it_clears_it(short id, double value, string command)
    {
        channels[0].Latched = 2;
        ISwitchV3 device = Connected();
        Assert.Equal((0, 0), (device.GetSwitchValue(Level1), device.GetSwitchValue(Automatic1)));
        Assert.Contains("too much current", device.GetSwitchDescription(Level1));
        Assert.Contains("too much current", device.GetSwitchDescription(Automatic1));
        Assert.DoesNotContain("switched off", device.GetSwitchDescription(Level2));

        device.SetSwitchValue(id, value);
        Assert.Equal(value, device.GetSwitchValue(id));
        Assert.Equal([command, ":67,1#", command], Commands);
    }

    [Fact]
    public void Level_0_clears_a_fault_and_leaves_the_channel_off()
    {
        channels[0].Latched = 3;
        ISwitchV3 device = Connected();
        device.SetSwitchValue(Level1, 0);
        Assert.Equal((0, 0), (channels[0].Latched, channels[0].Mode));
        Assert.Equal([":66,1,0,0#", ":67,1#"], Commands);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void While_the_strap_is_shorted_setting_fails_with_the_reason_and_is_not_tried_again(bool latchedBefore)
    {
        channels[0].Shorted = true;
        channels[0].Latched = latchedBefore ? 3 : 0;
        ISwitchV3 device = Connected();
        string message = Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Level1, 40)).Message;
        Assert.Contains("Dew Channel 1", message);
        Assert.Contains("short circuit", message);
        NextReading();
        Assert.Equal(latchedBefore ? 3 : 1, Commands.Length);
        Assert.Equal(0, device.GetSwitchValue(Level1));
    }

    [Fact]
    public void Without_12_V_the_description_still_tells_of_the_fault()
    {
        channels[0].Latched = 2;
        powered = false;
        Assert.Contains("switched off by a fault", Connected().GetSwitchDescription(Level1));
    }

    // ---------------------------------------------------------------- the real control code of the firmware

    private ISwitchV3 OfSimulator(Simulator simulator, ISwitchV3? before = null)
    {
        before?.Dispose(); // the simulator takes one Host at a time
        devices.Add(new Switch(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox())));
        ISwitchV3 device = devices.Last();
        device.Connected = true;
        return device;
    }

    private static string[] Dew(ISwitchV3 device, int channel) => [.. device.CommandString(":65#", true).Split(',').Skip(5 * channel - 3).Take(3)];

    [SimulatorFact]
    public void The_simulator_heats_with_40_percent_and_then_by_itself()
    {
        using var simulator = new Simulator("--port 0 --speed 20"); // the fallback comes after a minute without a sensor
        ISwitchV3 device = OfSimulator(simulator);
        device.SetSwitchValue(Level1, 40); // also in the first second, in which the box does not heat yet
        Assert.Equal(40, device.GetSwitchValue(Level1));
        Assert.Equal(["1", "1", "40"], Dew(device, 1));

        device.SetSwitchValue(Automatic1, 1); // no sensor is plugged in: dew.1.fallback
        Assert.Equal("2", Dew(device, 1)[1]);
        Eventually(() => device.GetSwitchValue(Level1) == 30);
        Assert.Equal(1, device.GetSwitchValue(Automatic1));

        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal(["1", "1", "40"], Dew(device, 1));
        Assert.Equal(40, device.GetSwitchValue(Level1));

        device.SetSwitchValue(Level1, 0);
        device.SetSwitchValue(Automatic1, 0);
        Assert.Equal(["0", "0", "0"], Dew(device, 1));
        Assert.Equal(["0", "0", "0"], Dew(device, 2));
    }

    [SimulatorFact]
    public void In_a_pause_of_the_simulator_automatic_off_returns_to_the_manual_level()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = OfSimulator(simulator);
        device.SetSwitchValue(Level1, 100); // always on, because a loss of 12 V in an off-time makes no pause
        device.SetSwitchValue(Automatic1, 1); // goes on with 100 % for the first minute without a sensor

        simulator.Tell("hold\n12v 0\n12v 12000"); // the pause lasts 200 ms of the box, whose time now stands still
        Eventually(() => Dew(device, 1).SequenceEqual(["1", "2", "0"]));
        device.SetAsyncValue(Automatic1, 0);
        Eventually(() => Dew(device, 1).SequenceEqual(["1", "1", "0"]));
        Assert.False(device.StateChangeComplete(Automatic1)); // it waits for the heating
        simulator.Tell("hold off");
        Eventually(() => device.StateChangeComplete(Automatic1));
        Assert.Equal("100", Dew(device, 1)[2]);
        Assert.Equal(100, device.GetSwitchValue(Level1));
    }

    [SimulatorFact]
    public void A_shorted_strap_in_the_simulator_fails_and_works_again_without_the_short()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = OfSimulator(simulator);
        device.SetSwitchValue(Level2, 25);
        simulator.Tell("dewshort 1");
        foreach (double level in new[] { 40, 5 })
            Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Level1, level)).Message);
        Assert.Equal(0, device.GetSwitchValue(Level1));

        simulator.Tell("dewload 1 1200");
        Assert.Equal("0", Dew(device, 1)[2]); // and stays off until it is set
        device.SetSwitchValue(Level1, 40);
        Assert.Equal(["1", "1", "40"], Dew(device, 1));
        Assert.Equal(["1", "1", "25"], Dew(device, 2));
    }

    [SimulatorFact]
    public void Automatic_off_into_a_short_in_the_simulator_fails()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = OfSimulator(simulator);
        simulator.Tell("dewshort 1");
        Assert.Equal("OK", device.CommandString(":66,1,2,60#", true));
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Automatic1, 0)).Message);
        Assert.Equal(["3", "0", "0"], Dew(device, 1));
    }

    /// <summary>The channel has heated before, so the box has a current from then.</summary>
    [SimulatorFact]
    public void At_1_Hz_a_short_in_the_simulator_fails()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = OfSimulator(simulator);
        simulator.Tell("ambient 20 10\nprobe 1 30"); // nothing to heat in automatic mode
        Assert.Equal("OK", device.CommandString(":52,dew.pwm_hz,1#", true));
        device.SetSwitchValue(Level1, 40);
        device.SetSwitchValue(Automatic1, 1);
        Eventually(() => Dew(device, 1).SequenceEqual(["1", "2", "0"]));
        simulator.Tell("dewshort 1");
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitchValue(Automatic1, 0)).Message);
    }

    /// <summary>From off, automatic mode begins at 0 %. Here it heats after a minute without a sensor, with dew.1.fallback.</summary>
    [SimulatorFact]
    public void A_short_in_automatic_mode_shows_when_the_channel_heats()
    {
        using var simulator = new Simulator("--port 0 --speed 20");
        ISwitchV3 device = OfSimulator(simulator);
        simulator.Tell("dewshort 1");
        device.SetSwitchValue(Automatic1, 1);

        Eventually(() => device.GetSwitchValue(Automatic1) == 0);
        Assert.Equal(0, device.GetSwitchValue(Level1));
        Assert.Contains("short circuit", device.GetSwitchDescription(Automatic1));
        Assert.Contains("short circuit", device.GetSwitchDescription(Level1));
    }

    /// <summary>A strap of 1.2 A beside a load of 0.8 A, with the warning at 1 A: nearly nothing is left for the strap.</summary>
    [SimulatorFact]
    public void The_simulator_reduces_the_heating_and_the_switches_keep_what_was_set()
    {
        using var simulator = new Simulator("--port 0 --speed 20"); // the heat comes back by 1 % per second
        ISwitchV3 device = OfSimulator(simulator);
        device.CommandString(":52,in.warn_ma,1000#", true);
        device.SetSwitchValue(Level1, 60);
        Assert.Equal(0, device.GetSwitchValue(Reduced));
        device.CommandString(":61,2,1#", true);
        Eventually(() => device.GetSwitchValue(Reduced) == 1 && IsReduced());
        Assert.Equal(60, device.GetSwitchValue(Level1));

        device.SetSwitchValue(Level1, 90); // done, although the box applies much less
        Assert.Equal(90, device.GetSwitchValue(Level1));
        Assert.True(IsReduced());
        ISwitchV3 later = OfSimulator(simulator, device); // a program that comes in the middle of it
        Assert.Equal(90, later.GetSwitchValue(Level1));

        later.CommandString(":61,2,0#", true);
        later.CommandString(":52,in.warn_ma,5000#", true);
        Eventually(() => later.GetSwitchValue(Reduced) == 0 && Dew(later, 1)[2] == "90");
        Assert.Equal(90, later.GetSwitchValue(Level1));

        bool IsReduced() => int.Parse(Dew(device, 1)[2]) is > 0 and < 40;
    }

    [SimulatorFact]
    public void The_limit_and_the_level_after_a_restart_in_the_simulator()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = OfSimulator(simulator);
        device.CommandString(":52,dew.1.max,60#", true);
        device.CommandString(":52,dew.2.manual,15#", true);
        device.CommandString(":23#", true);
        device.SetSwitchValue(Level1, 80);
        device.SetSwitchValue(Level2, 50);
        device.SetSwitchValue(Automatic2, 1);
        Assert.Equal(80, device.GetSwitchValue(Level1));
        Assert.Equal("60", Dew(device, 1)[2]);

        Assert.Equal("OK", device.CommandString(":22#", true));
        Eventually(() => Record.Exception(() => device.GetSwitchValue(Level1)) == null && device.GetSwitchValue(Level1) == 60);
        Assert.Equal(1, device.GetSwitchValue(Automatic2)); // the mode is kept, the manual level is dew.2.manual again
        device.SetSwitchValue(Automatic2, 0);
        Eventually(() => device.GetSwitchValue(Level2) == 15);
    }
}
