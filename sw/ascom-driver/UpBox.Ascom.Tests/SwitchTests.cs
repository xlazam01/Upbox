// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>The device without COM and without a registration, against a fake box and the simulator.</summary>
public sealed class SwitchTests : IDisposable
{
    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly List<Switch> devices = [];
    private readonly SharedBox shared;
    private int opened;

    public SwitchTests()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = n == 1 ? "1" : "0";
        }

        fake.Answers[":51,dew.1.name#"] = fake.Answers[":51,dew.2.name#"] = "";
        fake.OnCommand = command =>
        {
            if (command.StartsWith(":61,2,", StringComparison.Ordinal) && fake.Answers.TryGetValue(command, out string? answer) && answer == "OK")
                fake.Answers[":60#"] = "P,3,1,," + command[6] + ",,0,";
        };
        fake.Answers[":61,2,1#"] = fake.Answers[":61,2,0#"] = "OK";

        shared = new SharedBox(_ =>
        {
            opened++;
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: 50));
            session.Add(Polls.Status);
            session.Add(Polls.PowerOutputs);
            session.Add(Polls.Housekeeping);
            return session;
        }, new FakeChosenBox());
    }

    private string[] Switching => [.. fake.Sent.Where(c => c.StartsWith(":61", StringComparison.Ordinal))];

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private ISwitchV3 Device(SharedBox? box = null, Func<long>? clock = null)
    {
        devices.Add(new Switch(box ?? shared, clock));
        return devices.Last();
    }

    private ISwitchV3 Connected(Func<long>? clock = null)
    {
        ISwitchV3 device = Device(clock: clock);
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 5000));

    // ---------------------------------------------------------------- connection

    [Fact]
    public void Not_connected_it_says_what_it_is_and_nothing_else()
    {
        ISwitchV3 device = Device();

        Assert.Equal(3, device.InterfaceVersion);
        Assert.Equal("UpBox Switch", device.Name);
        Assert.Matches(@"^\d+\.\d+$", device.DriverVersion);
        Assert.Contains(device.DriverVersion, device.DriverInfo);
        Assert.NotEmpty(device.Description);
        Assert.False(device.Connected);
        Assert.False(device.Connecting);
        Assert.NotEmpty(device.SupportedActions);
        Assert.Throws<NotConnectedException>(() => device.MaxSwitch);
        Assert.Throws<NotConnectedException>(() => device.GetSwitch(0));
        Assert.Throws<NotConnectedException>(() => device.CanWrite(0));
        Assert.Throws<NotConnectedException>(() => device.SetSwitch(1, true));
        Assert.Throws<NotConnectedException>(() => device.DeviceState);
        Assert.Equal(0, opened);
    }

    [Fact]
    public void Connect_returns_at_once_and_Connecting_tells_when_it_is_done()
    {
        using var hold = new ManualResetEventSlim();
        fake.OnCommand = _ => hold.Wait(200);
        ISwitchV3 device = Device();

        device.Connect();
        Assert.True(device.Connecting);
        Assert.False(device.Connected);
        Assert.Throws<NotConnectedException>(() => device.MaxSwitch);

        hold.Set();
        Eventually(() => !device.Connecting);
        Assert.True(device.Connected);
        Assert.Equal(23, device.MaxSwitch);

        device.Disconnect();
        Assert.False(device.Connected);
        Assert.False(device.Connecting);
    }

    [Fact]
    public void A_failed_connection_is_reported_both_ways_and_lets_go_of_the_box()
    {
        fake.Answers[":60#"] = "ERR,10"; // older firmware
        ISwitchV3 device = Device();

        Assert.Contains("Update the firmware", Assert.Throws<DriverException>(() => device.Connected = true).Message);
        Assert.False(device.Connected);

        device.Connect();
        Eventually(() => Record.Exception(() => device.Connecting) is DriverException);
        Assert.Equal(2, opened);

        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        device.Connected = true;
        Assert.False(device.Connecting);
        Assert.True(device.Connected);
    }

    [Fact]
    public void Two_programs_share_one_connection()
    {
        ISwitchV3 first = Connected(), second = Connected();
        Assert.Equal(1, opened);

        first.Connected = false;
        Assert.False(first.Connected);
        second.SetSwitch(1, true);
        Assert.True(second.GetSwitch(1));

        second.Dispose();
        ISwitchV3 third = Connected();
        Assert.Equal(2, opened);
        Assert.True(third.Connected);
    }

    [Fact]
    public void Connecting_and_disconnecting_switches_nothing()
    {
        Connected().Connected = false;

        Assert.All(fake.Sent, c => Assert.Matches(@"^:(25|32|33|40|60|63|65|90|51,po\.[1-4]\.(name|protect)|51,dew\.[12]\.name|51,dew\.pwm_hz)#$", c));
    }

    [Fact]
    public void A_lost_box_is_reported_and_comes_back()
    {
        ISwitchV3 device = Connected();
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
        fake.Unplug();

        Eventually(() => !device.Connected);
        Assert.Throws<NotConnectedException>(() => device.GetSwitch(0));
        Assert.Throws<NotConnectedException>(() => device.SetSwitch(1, true));

        fake.OpenError = null;
        Eventually(() => device.Connected);
        Assert.True(device.GetSwitch(0));
        Assert.Empty(Switching);
    }

    // ---------------------------------------------------------------- reading

    [Fact]
    public void Each_power_output_is_a_switch_with_its_name_from_the_box()
    {
        fake.Answers[":51,po.2.name#"] = "Camera";
        ISwitchV3 device = Connected();

        Assert.Equal(["Host Output", "Camera", "Power Output 3"], Enumerable.Range(0, 3).Select(id => device.GetSwitchName((short)id)));
        Assert.Contains("Power Output 2", device.GetSwitchDescription(1));
        for (short id = 0; id < 3; id++)
        {
            Assert.Equal(0, device.MinSwitchValue(id));
            Assert.Equal(1, device.MaxSwitchValue(id));
            Assert.Equal(1, device.SwitchStep(id));
        }

        Assert.Throws<MethodNotImplementedException>(() => device.SetSwitchName(1, "Mount"));
    }

    [Theory]
    [InlineData(0, false)]
    [InlineData(1, true)]
    [InlineData(2, false)] // latched off
    [InlineData(3, false)]
    [InlineData(4, false)] // no 12 V
    [InlineData(9, false)] // of newer firmware
    public void A_switch_is_on_when_its_output_has_power(int state, bool on)
    {
        fake.Answers[":60#"] = "P,3,1,," + state + ",,0,";
        ISwitchV3 device = Connected();

        Assert.Equal(on, device.GetSwitch(1));
        Assert.Equal(on ? 1 : 0, device.GetSwitchValue(1));
    }

    /// <summary>
    /// Programs store these numbers. A row may get its real name with the issue that builds it, and new ones go to the
    /// end, but no number may ever get another meaning (#293).
    /// </summary>
    [Fact]
    public void A_switch_number_never_changes_its_meaning()
    {
        ISwitchV3 device = Connected();

        Assert.Equal(
            [
                "Host Output", "Power Output 2", "Power Output 3",
                "Dew 1", "Dew 2", "Dew 1 automatic", "Dew 2 automatic",
                "Input voltage", "Input current", "Input power",
                "Host Output current", "Power Output 2 current", "Power Output 3 current",
                "Dew 1 current", "Dew 2 current", "Dew Probe 1", "Dew Probe 2",
                "Inside temperature", "Latched faults", "Dew heating reduced (not in this version)",
                "Air temperature", "Humidity", "Dew point",
            ],
            Enumerable.Range(0, device.MaxSwitch).Select(id => device.GetSwitchName((short)id)));
    }

    [Theory]
    [InlineData("P,3,1,1500,1,803,1,20", 1.5, 0.8, 0.02)]
    [InlineData("P,3,1,4995,1,1525,1,4", 5, 1.53, 0)] // to 0.01 A
    [InlineData("P,3,1,0,0,0,2,0", 0, 0, 0)] // on without a load, off, latched
    [InlineData("P,3,4,,4,,3,0", 0, 0, 0)] // no 12 V, latched by the switch
    [InlineData("P,3,1,,0,,2,", -1, 0, 0)] // on, but not measured
    [InlineData("P,3,9,,9,120,1,100", -1, 0.12, 0.1)] // a state of newer firmware
    [InlineData("P,4,1,100,1,200,1,300,1,400", 0.1, 0.2, 0.3)] // the Extension Module has numbers of its own
    [InlineData("P,2,1,100,1,200", 0.1, 0.2, -1)] // one output less than there should be
    public void The_current_of_each_output_is_a_reading_in_A(string answer, double first, double second, double third)
    {
        fake.Answers[":60#"] = answer;
        ISwitchV3 device = Connected();

        Assert.Equal(23, device.MaxSwitch);
        Assert.Equal([first, second, third], new short[] { 10, 11, 12 }.Select(device.GetSwitchValue));
        Assert.Equal([first > 0, second > 0, third > 0], new short[] { 10, 11, 12 }.Select(device.GetSwitch));
    }

    [Fact]
    public void A_current_follows_its_output_while_connected()
    {
        fake.Answers[":60#"] = "P,3,1,1500,1,800,0,0";
        ISwitchV3 device = Connected();
        Assert.Equal(0.8, device.GetSwitchValue(11));

        fake.Answers[":60#"] = "P,3,1,1500,1,1250,0,0";
        Eventually(() => device.GetSwitchValue(11) == 1.25);
        fake.Answers[":60#"] = "P,3,1,1500,0,0,0,0";
        Eventually(() => device.GetSwitchValue(11) == 0);
    }

    [Fact]
    public void A_current_has_the_name_of_its_output_and_tells_its_unit()
    {
        fake.Answers[":51,po.2.name#"] = "Camera";
        ISwitchV3 device = Connected();

        Assert.Equal("Camera current", device.GetSwitchName(11));
        // NINA reads the description only when it connects, so it says what -1 means also while the current is known.
        Assert.Equal("Current of Power Output 2 in A. -1: not known", device.GetSwitchDescription(11));
        Assert.Equal(-1, device.MinSwitchValue(11));
        Assert.Equal(40, device.MaxSwitchValue(11));
        Assert.Equal(0.01, device.SwitchStep(11));

        fake.Answers[":51,po.2.name#"] = "USB hub";
        Eventually(() => device.GetSwitchName(11) == "USB hub current");
    }

    [Fact]
    public void A_number_kept_for_later_reads_0()
    {
        fake.Answers[":60#"] = "P,3,1,1500,1,800,1,300";
        ISwitchV3 device = Connected();

        fake.Answers[":33#"] = "S,1,0,5,0"; // also if a newer box reduces the dew heating
        Assert.Equal(0, device.GetSwitchValue(19));
        Assert.False(device.GetSwitch(19));
        Assert.Equal((0, 1, 1), (device.MinSwitchValue(19), device.MaxSwitchValue(19), device.SwitchStep(19)));
        Assert.Contains("not in this version", device.GetSwitchDescription(19));
    }

    private static void Reads(ISwitchV3 device, int first, params double[] values) =>
        Assert.Equal(values, values.Select((_, i) => device.GetSwitchValue((short)(first + i))));

    [Theory]
    [InlineData("I,1,12034,1250,", 12.03, 1.25, 15.0)] // 15.0425 W
    [InlineData("I,1,12600,11500,", 12.6, 11.5, 144.9)]
    [InlineData("I,1,40959,37200,", 40.96, 37.2, 1523.7)] // the most the box can report
    [InlineData("I,0,5,0,", 0.01, 0, 0)] // no 12 V, but measured
    [InlineData("I,1,,,", -1, -1, -1)] // the INA226 does not answer
    [InlineData("I,,,,", -1, -1, -1)] // safe mode
    [InlineData("I,1,12000,,", 12, -1, -1)]
    [InlineData("ERR,10", -1, -1, -1)] // older firmware
    public void The_input_is_read_in_V_A_and_W(string answer, double voltage, double current, double power)
    {
        fake.Answers[":63#"] = answer;
        Reads(Connected(), 7, voltage, current, power);
    }

    [Theory]
    [InlineData("D,2,1,1,40,1204,52,1,2,0,0,-13", 1.2, 0, 5.2, -1.3)]
    [InlineData("D,2,0,0,0,0,,4,1,0,,0", 0, 0, -100, 0)] // off without a probe, no 12 V
    [InlineData("D,2,1,1,40,,1250,2,0,0,,-400", -1, 0, 125, -40)] // not measured yet, latched
    [InlineData("D,1,1,1,40,500,52", 0.5, -1, 5.2, -100)] // one channel less than there should be
    [InlineData("D,4,1,1,40,500,52,0,0,0,0,53,1,1,40,900,54,1,1,40,900,55", 0.5, 0, 5.2, 5.3)] // the Extension Module has numbers of its own
    [InlineData("ERR,10", -1, -1, -100, -100)]
    public void Each_dew_channel_has_its_current_and_its_probe(string answer, double current1, double current2, double probe1, double probe2)
    {
        fake.Answers[":65#"] = answer;
        Reads(Connected(), 13, current1, current2, probe1, probe2);
    }

    [Theory]
    [InlineData("H,350,3300,,,,0,284,412,,,", 28.4)]
    [InlineData("H,350,3300,,,,0,-55,412,,,", -5.5)]
    [InlineData("H,350,3300,,,,0,,,,,", -100)]
    [InlineData("ERR,10", -100)]
    public void The_inside_temperature_is_that_of_the_air_and_not_of_the_MCU(string answer, double temperature)
    {
        fake.Answers[":40#"] = answer;
        Reads(Connected(), 17, temperature);
    }

    [Theory]
    [InlineData("0", 0)]
    [InlineData("2", 1)]
    [InlineData("1012", 3)]
    [InlineData("80000001", 2)] // one of newer firmware
    public void Latched_faults_are_counted(string faults, double count)
    {
        fake.Answers[":33#"] = "S,1,0,1," + faults;
        Reads(Connected(), 18, count);
    }

    [Theory]
    [InlineData("W,2,83,931,72", 8.3, 93.1, 7.2)]
    [InlineData("W,2,-152,1000,-152", -15.2, 100, -15.2)]
    [InlineData("ERR,14", -100, -1, -100)] // no sensor
    [InlineData("ERR,10", -100, -1, -100)]
    public void The_ambient_sensor_gives_air_temperature_humidity_and_dew_point(string answer, double temperature, double humidity, double dewPoint)
    {
        fake.Answers[":90#"] = answer;
        Reads(Connected(), 20, temperature, humidity, dewPoint);
    }

    [Fact]
    public void A_sensor_that_is_unplugged_or_not_understood_leaves_no_old_value()
    {
        fake.Answers[":90#"] = "W,2,83,931,72";
        fake.Answers[":65#"] = "D,2,0,0,0,0,52,0,0,0,0,53";
        ISwitchV3 device = Connected();
        Reads(device, 15, 5.2, 5.3);
        Reads(device, 20, 8.3, 93.1, 7.2);

        fake.Answers[":90#"] = "ERR,14";
        fake.Answers[":65#"] = "D,2,0,0,0,0,,0,0,0,0,53";
        Eventually(() => device.GetSwitchValue(20) == -100 && device.GetSwitchValue(15) == -100);
        Reads(device, 21, -1, -100);
        Reads(device, 16, 5.3);

        fake.Answers[":90#"] = "W,2,84,931,73";
        Eventually(() => device.GetSwitchValue(20) == 8.4);
        fake.Answers[":90#"] = "W,garbage";
        Eventually(() => device.GetSwitchValue(20) == -100);
        Assert.True(device.Connected);
    }

    [Fact]
    public void Each_reading_tells_its_unit_and_what_an_unknown_value_reads()
    {
        ISwitchV3 device = Connected();
        (int Id, string Unit, double Min, double Max, double Step)[] expected =
        [
            (7, "in V.", -1, 50, 0.01), (8, "in A.", -1, 40, 0.01), (9, "in W.", -1, 2000, 0.1),
            (13, "Dew Channel 1 in A", -1, 40, 0.01), (14, "Dew Channel 2 in A", -1, 40, 0.01),
            (15, "in °C.", -100, 150, 0.1), (16, "in °C.", -100, 150, 0.1), (17, "in °C.", -100, 150, 0.1),
            (18, "Number of faults", -1, 32, 1),
            (20, "in °C.", -100, 150, 0.1), (21, "in %.", -1, 100, 0.1), (22, "in °C.", -100, 150, 0.1),
        ];
        foreach (var (number, unit, min, max, step) in expected)
        {
            short id = (short)number;
            Assert.Contains(unit, device.GetSwitchDescription(id));
            Assert.Contains(min + ": ", device.GetSwitchDescription(id));
            Assert.Equal((min, max, step), (device.MinSwitchValue(id), device.MaxSwitchValue(id), device.SwitchStep(id)));
        }
    }

    [Fact]
    public void GetSwitch_of_a_temperature_tells_whether_it_is_known()
    {
        fake.Answers[":90#"] = "W,2,-152,400,-200";
        fake.Answers[":65#"] = "D,2,0,0,0,0,0,0,0,0,0,";
        fake.Answers[":63#"] = "I,1,12000,0,";
        ISwitchV3 device = Connected();

        Assert.Equal([true, false, false, true, false, false, false, true, true, true],
            new short[] { 7, 8, 9, 15, 16, 17, 18, 20, 21, 22 }.Select(device.GetSwitch));
    }

    [Fact]
    public void A_dew_current_has_the_name_of_its_channel()
    {
        fake.Answers[":51,dew.2.name#"] = "Esprit dew";
        ISwitchV3 device = Connected();
        Assert.Equal("Dew 1 current", device.GetSwitchName(13));
        Assert.Equal("Esprit dew current", device.GetSwitchName(14));

        fake.Answers[":51,dew.1.name#"] = "Guide dew";
        Eventually(() => device.GetSwitchName(13) == "Guide dew current");
    }

    [Fact]
    public void Only_the_outputs_and_the_dew_channels_can_be_written()
    {
        fake.Answers[":51,po.1.protect#"] = "0";
        ISwitchV3 device = Connected();

        Assert.Equal([0, 1, 2, 3, 4, 5, 6], Enumerable.Range(0, device.MaxSwitch).Where(id => device.CanWrite((short)id)));
        for (short i = 7; i < device.MaxSwitch; i++)
        {
            short id = i;
            Assert.False(device.CanAsync(id));
            Assert.True(device.StateChangeComplete(id));
            Action[] calls =
            [
                () => device.SetSwitch(id, true), () => device.SetSwitchValue(id, 0), () => device.SetSwitchName(id, "x"),
                () => device.SetAsync(id, false), () => device.SetAsyncValue(id, 0),
            ];
            Assert.All(calls, call => Assert.Throws<MethodNotImplementedException>(call));
            device.CancelAsync(id); // ASCOM does not allow an error here
            Assert.True(device.StateChangeComplete(id));
        }

        Assert.Empty(Switching);
    }

    [Theory]
    [InlineData(-1)]
    [InlineData(23)]
    [InlineData(30)] // the Extension Module, #293
    public void A_switch_that_does_not_exist_is_an_invalid_value(short id)
    {
        ISwitchV3 device = Connected();

        Action[] calls =
        [
            () => device.GetSwitchName(id), () => device.GetSwitchDescription(id), () => device.CanWrite(id), () => device.CanAsync(id),
            () => device.GetSwitch(id), () => device.GetSwitchValue(id), () => device.MinSwitchValue(id), () => device.MaxSwitchValue(id),
            () => device.SwitchStep(id), () => device.SetSwitch(id, true), () => device.SetSwitchValue(id, 1), () => device.SetSwitchName(id, "x"),
            () => device.SetAsync(id, true), () => device.SetAsyncValue(id, 1), () => device.StateChangeComplete(id), () => device.CancelAsync(id),
        ];
        Assert.All(calls, call => Assert.Throws<InvalidValueException>(call));
        Assert.Empty(Switching);
    }

    [Fact]
    public void DeviceState_has_all_switches_and_the_time()
    {
        fake.Answers[":60#"] = "P,3,1,1500,0,0,0,0";
        ISwitchV3 device = Connected();

        Dictionary<string, object> state = ((System.Collections.IEnumerable)device.DeviceState).Cast<IStateValue>().ToDictionary(v => v.Name, v => v.Value);

        Assert.Equal(23 * 3 + 1, state.Count);
        Assert.Equal(1.5, state["GetSwitchValue10"]);
        Assert.Equal(true, state["GetSwitch10"]);
        Assert.Equal(0.0, state["GetSwitchValue3"]);
        Assert.Equal(true, state["StateChangeComplete12"]);
        Assert.Equal(true, state["GetSwitch0"]);
        Assert.Equal(0.0, state["GetSwitchValue2"]);
        Assert.Equal(true, state["StateChangeComplete1"]);
        Assert.InRange((DateTime)state["TimeStamp"], DateTime.Now.AddMinutes(-1), DateTime.Now.AddSeconds(1));
    }

    // ---------------------------------------------------------------- switching

    [Fact]
    public void A_switched_output_reads_back_at_once()
    {
        ISwitchV3 device = Connected();
        Assert.True(device.CanWrite(1));

        device.SetSwitch(1, true);
        Assert.True(device.GetSwitch(1));
        device.SetSwitch(1, false);
        Assert.False(device.GetSwitch(1));
        device.SetSwitchValue(1, 1);
        Assert.Equal(1, device.GetSwitchValue(1));

        Assert.Equal([":61,2,1#", ":61,2,0#", ":61,2,1#"], Switching);
    }

    [Theory]
    [InlineData(-0.1)]
    [InlineData(1.1)]
    [InlineData(double.NaN)]
    public void A_value_outside_the_limits_is_refused(double value)
    {
        ISwitchV3 device = Connected();

        Assert.Throws<InvalidValueException>(() => device.SetSwitchValue(1, value));
        Assert.Throws<InvalidValueException>(() => device.SetAsyncValue(1, value));
        Assert.Empty(Switching);
    }

    [Fact]
    public void Asynchronous_switching_is_complete_when_the_state_has_changed()
    {
        ISwitchV3 device = Connected();
        Assert.True(device.CanAsync(1));
        Assert.True(device.StateChangeComplete(1));
        using var hold = new ManualResetEventSlim();
        Action<string> switching = fake.OnCommand;
        fake.OnCommand = command =>
        {
            if (command == ":61,2,1#") hold.Wait(250);
            switching(command);
        };

        device.SetAsync(1, true);
        Assert.False(device.StateChangeComplete(1));
        hold.Set();
        Eventually(() => device.StateChangeComplete(1));
        Assert.True(device.GetSwitch(1));

        device.SetAsyncValue(1, 0);
        Eventually(() => device.StateChangeComplete(1));
        Assert.False(device.GetSwitch(1));
        device.CancelAsync(1); // too late, so it changes nothing
        Assert.True(device.StateChangeComplete(1));
    }

    // ---------------------------------------------------------------- canceling

    /// <summary>Decision 11 of #367: canceling ends the waiting, not the change.</summary>
    [Theory]
    [InlineData("OK", true)]
    [InlineData("ERR,19", false)] // the program does not hear of an error any more
    public void After_a_cancel_the_box_still_does_what_it_was_told(string answer, bool isOn)
    {
        fake.Answers[":61,2,1#"] = answer;
        ISwitchV3 device = Connected();
        using var hold = new ManualResetEventSlim();
        Action<string> switching = fake.OnCommand;
        fake.OnCommand = command =>
        {
            if (command == ":61,2,1#") hold.Wait(250);
            switching(command);
        };

        device.SetAsync(1, true);
        device.CancelAsync(1);
        AssertCanceled(device);
        device.CancelAsync(1); // again: nothing is running
        hold.Set();
        Eventually(() => Switching.Length == 1 && device.GetSwitch(1) == isOn);
        int asked = fake.Sent.Count(c => c == ":60#");
        Eventually(() => fake.Sent.Count(c => c == ":60#") > asked + 5); // the change has ended by now
        AssertCanceled(device);
        Assert.Equal(isOn, device.GetSwitch(1));
        Assert.True(device.StateChangeComplete(2)); // another switch
        Assert.Contains(((System.Collections.IEnumerable)device.DeviceState).Cast<IStateValue>(), v => v.Name == "StateChangeComplete1" && (bool)v.Value);

        fake.Answers[":61,2,0#"] = "OK";
        device.SetAsync(1, false);
        Eventually(() => device.StateChangeComplete(1));
        Assert.False(device.GetSwitch(1));
    }

    private static void AssertCanceled(ISwitchV3 device)
    {
        for (int i = 0; i < 2; i++) Assert.Throws<ASCOM.OperationCancelledException>(() => device.StateChangeComplete(1));
    }

    [Fact]
    public void A_cancel_after_the_end_keeps_the_error_of_the_change()
    {
        fake.Answers[":61,2,1#"] = "ERR,19";
        ISwitchV3 device = Connected();
        device.SetAsync(1, true);
        Eventually(() => Record.Exception(() => device.StateChangeComplete(1)) is ASCOM.InvalidOperationException);
        device.CancelAsync(1);
        Assert.Throws<ASCOM.InvalidOperationException>(() => device.StateChangeComplete(1));
    }

    /// <summary>The cancel comes at the moment in which the change ends, a little earlier or later each time.</summary>
    [Fact]
    public void A_cancel_that_meets_the_end_gives_one_of_both_and_it_stays()
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 200)); // switching on ends after a few readings
        for (int i = 0; i < 60; i++)
        {
            bool on = i % 2 == 0;
            int before = fake.Sent.Length;
            device.SetAsync(1, on);
            if (i % 3 != 0) SpinWait.SpinUntil(() => fake.Sent.Length > before + i % 5, 100);
            device.CancelAsync(1);
            Exception? first = Record.Exception(() => Assert.True(device.StateChangeComplete(1)));
            Assert.True(first is null or ASCOM.OperationCancelledException, first?.ToString());
            Eventually(() => device.GetSwitch(1) == on); // the box did it in any case
            Assert.Equal(first?.GetType(), Record.Exception(() => device.StateChangeComplete(1))?.GetType());
        }

        Assert.Equal(60, Switching.Length);
    }

    // ---------------------------------------------------------------- the order of the changes

    /// <summary>A raw command waits with a thread and the switches without one. Both must be in one queue.</summary>
    [Theory]
    [InlineData(1, 1, ":61,2,0#")]
    [InlineData(3, 40, ":66,1,0,0#")]
    public void Off_never_passes_an_earlier_on_while_a_raw_command_waits(short id, double value, string off)
    {
        fake.Answers[":66,1,1,40#"] = fake.Answers[":66,1,0,0#"] = "OK";
        fake.Answers[":65#"] = "D,2,1,1,40,1200,,0,0,0,0,"; // it reads on, so that "on" ends too
        ISwitchV3 device = Connected(), other = Connected();
        for (int i = 0; i < 50; i++)
        {
            int before = fake.Sent.Length;
            shared.Turn.Wait();
            Task raw = Task.Factory.StartNew(() => other.Action("UpBox:Raw", ":46#"), TaskCreationOptions.LongRunning);
            Thread.Sleep(5); // it waits by now, or the test shows less
            device.SetAsyncValue(id, value);
            shared.Turn.Release();
            device.SetAsyncValue(id, 0);
            Eventually(() => device.StateChangeComplete(id));
            raw.Wait();
            Eventually(() => Sent().Length == 2);
            Assert.Equal(off, Sent()[1]);

            string[] Sent() => [.. fake.Sent.Skip(before).Where(c => c.StartsWith(":61", StringComparison.Ordinal) || c.StartsWith(":66", StringComparison.Ordinal))];
        }
    }

    /// <summary>The box restarts during a poll. "On" is then not sent and tried again, while "off" waits.</summary>
    [Fact]
    public void Off_never_passes_an_on_that_is_repeated_after_a_restart()
    {
        ISwitchV3 device = Connected();
        using var polled = new AutoResetEvent(false);
        using var go = new AutoResetEvent(false);
        int armed = 0;
        Action<string> switching = fake.OnCommand;
        fake.OnCommand = command =>
        {
            if (command == ":60#" && Interlocked.Exchange(ref armed, 0) == 1)
            {
                fake.Restart();
                polled.Set();
                go.WaitOne(250);
            }

            switching(command);
        };
        for (int i = 0; i < 10; i++)
        {
            int before = Switching.Length;
            armed = 1;
            Assert.True(polled.WaitOne(5000));
            device.SetAsync(1, true);
            device.SetAsync(1, false);
            go.Set();
            Eventually(() => device.StateChangeComplete(1));
            Eventually(() => Switching.Length == before + 2);
            Assert.Equal([":61,2,1#", ":61,2,0#"], Switching.Skip(before));
        }
    }

    [Fact]
    public async Task The_turn_goes_round_in_the_order_of_coming()
    {
        var turn = new Turn();
        var order = new List<int>();
        turn.Wait();
        Task[] all = [.. Enumerable.Range(0, 100).Select(Act)]; // each takes its place at once
        turn.Release();
        await Task.WhenAll(all);
        Assert.Equal(Enumerable.Range(0, 100), order);

        async Task Act(int i)
        {
            await turn.WaitAsync();
            order.Add(i); // no lock: only one acts at a time
            await Task.Yield();
            turn.Release();
        }
    }

    /// <summary>The first change goes on after the cancel. It must not clear the fault and switch on after the second one.</summary>
    [Fact]
    public void Off_right_after_a_canceled_on_stays_off()
    {
        ISwitchV3 device = Connected();
        bool latched = false;
        Action<string> switching = fake.OnCommand;
        fake.OnCommand = command =>
        {
            if (command == ":62,2#") (latched, fake.Answers[command]) = (false, "OK");
            fake.Answers[":61,2,1#"] = latched ? "ERR,21" : "OK";
            fake.Answers[":33#"] = "S,1,0,1," + (latched ? "2" : "0");
            switching(command);
        };
        for (int i = 0; i < 20; i++)
        {
            latched = true;
            device.SetAsync(1, true);
            device.CancelAsync(1);
            device.SetAsync(1, false);
            Eventually(() => device.StateChangeComplete(1)); // of the second one
            Assert.Equal(":61,2,0#", Switching.Last());
            Assert.False(device.GetSwitch(1));
        }
    }

    [Theory]
    [InlineData(18, "protected")] // protected by another program a moment ago
    [InlineData(19, "12 V supply")]
    public void What_the_box_refuses_is_an_invalid_operation_with_the_reason(int code, string reason)
    {
        fake.Answers[":61,2,1#"] = "ERR," + code;
        ISwitchV3 device = Connected();

        Assert.Contains(reason, Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message);

        device.SetAsync(1, true);
        Eventually(() => Record.Exception(() => device.StateChangeComplete(1)) is ASCOM.InvalidOperationException);
        Assert.False(device.GetSwitch(1));
    }

    [Fact]
    public void Without_an_answer_the_command_is_reported_and_not_repeated()
    {
        fake.Answers[":61,2,1#"] = null;
        ISwitchV3 device = Connected();

        Assert.Contains("did not answer", Assert.Throws<DriverException>(() => device.SetSwitch(1, true)).Message);
        Assert.Single(Switching);
    }

    // ---------------------------------------------------------------- latched by a fault

    /// <summary>Power Output 2 as the firmware latches it: state 2 or 3, its bit in the faults, off until it is cleared.</summary>
    private void Latch(int state)
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        fake.Answers[":61,2,1#"] = "OK";
        fake.Answers[":62,2#"] = "OK";
        Action<string> switching = fake.OnCommand;
        Trip();
        fake.OnCommand = command =>
        {
            if (command == ":62,2#")
            {
                fake.Answers[":60#"] = "P,3,1,,0,,0,";
                fake.Answers[":33#"] = "S,1,0,1,0";
                fake.Answers[":61,2,1#"] = "OK";
            }
            else if (command != ":61,2,0#") switching(command);
        };

        void Trip()
        {
            fake.Answers[":60#"] = "P,3,1,," + state + ",0,0,";
            fake.Answers[":33#"] = "S,1,0,1,2";
            fake.Answers[":61,2,1#"] = "ERR,21";
        }
    }

    private string[] SwitchingAndClearing => [.. fake.Sent.Where(c => c.StartsWith(":61", StringComparison.Ordinal) || c.StartsWith(":62", StringComparison.Ordinal))];

    [Theory]
    [InlineData(2, "too much current", false)]
    [InlineData(2, "too much current", true)]
    [InlineData(3, "too hot", false)]
    [InlineData(3, "too hot", true)]
    public void A_latched_output_reads_off_with_the_reason_and_switching_it_on_clears_it(int state, string reason, bool asynchronous)
    {
        Latch(state);
        ISwitchV3 device = Connected();
        Assert.False(device.GetSwitch(1));
        Assert.Contains(reason, device.GetSwitchDescription(1));
        Assert.DoesNotContain("switched off", device.GetSwitchDescription(2));

        if (!asynchronous) device.SetSwitch(1, true); // the only thing that the switch page of NINA can send
        else
        {
            device.SetAsync(1, true);
            Eventually(() => device.StateChangeComplete(1));
        }

        Assert.True(device.GetSwitch(1));
        Eventually(() => !device.GetSwitchDescription(1).Contains("switched off"));
        Assert.Equal([":61,2,1#", ":62,2#", ":61,2,1#"], SwitchingAndClearing);
    }

    [Theory]
    [InlineData(true)] // the box takes the command and trips
    [InlineData(false)] // it is latched again before the command
    public void A_cause_that_is_still_there_fails_the_switching_on_and_nothing_is_tried_again(bool taken)
    {
        Latch(3);
        fake.OnCommand = command =>
        {
            if (command == ":62,2#" && taken) fake.Answers[":61,2,1#"] = "OK"; // it still reads as latched
        };
        ISwitchV3 device = Connected();

        string message = Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message;
        Assert.Contains("Power Output 2", message);
        Assert.Contains("too hot", message);
        Assert.Contains("switch it on again", message);
        Assert.False(device.GetSwitch(1));

        Thread.Sleep(500);
        Assert.Equal([":61,2,1#", ":62,2#", ":61,2,1#"], SwitchingAndClearing);
    }

    [Fact]
    public void Switching_on_ends_with_a_clear_that_is_refused()
    {
        Latch(3);
        fake.Answers[":62,2#"] = "ERR,19";
        fake.OnCommand = _ => { };

        Assert.Contains("12 V supply", Assert.Throws<ASCOM.InvalidOperationException>(() => Connected().SetSwitch(1, true)).Message);
        Assert.Equal([":61,2,1#", ":62,2#"], SwitchingAndClearing);
    }

    [Theory]
    [InlineData(18)]
    [InlineData(19)]
    public void Switching_on_clears_nothing_when_it_is_refused_for_another_reason(int code)
    {
        fake.Answers[":61,2,1#"] = "ERR," + code;
        fake.Answers[":33#"] = "S,1,0,0,2"; // without 12 V the box says ERR,19 also for a latched output

        Assert.Throws<ASCOM.InvalidOperationException>(() => Connected().SetSwitch(1, true));
        Assert.Equal([":61,2,1#"], SwitchingAndClearing);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Switching_a_latched_output_off_clears_it_and_then_it_can_be_switched_on(bool asynchronous)
    {
        Latch(3);
        ISwitchV3 device = Connected();

        Set(false);
        Assert.False(device.GetSwitch(1));
        Eventually(() => !device.GetSwitchDescription(1).Contains("switched off"));
        Set(true);
        Assert.True(device.GetSwitch(1));

        // Off comes first: a retry of the box could switch the output on just before the clear.
        Assert.Equal([":61,2,0#", ":62,2#", ":61,2,1#"], SwitchingAndClearing);

        void Set(bool on)
        {
            if (!asynchronous) device.SetSwitch(1, on);
            else
            {
                device.SetAsync(1, on);
                Eventually(() => device.StateChangeComplete(1));
            }
        }
    }

    [Fact]
    public void Switching_an_output_off_that_has_no_fault_clears_nothing()
    {
        fake.Answers[":33#"] = "S,1,0,1,15"; // Power Outputs 1 and 3, Dew Channel 1
        ISwitchV3 device = Connected();
        device.SetSwitch(1, true);
        device.SetSwitch(1, false);

        Assert.Equal([":61,2,1#", ":61,2,0#"], SwitchingAndClearing);
    }

    [Fact]
    public void A_clear_that_fails_is_reported()
    {
        Latch(2);
        fake.Answers[":62,2#"] = "ERR,19";
        fake.OnCommand = _ => { };
        ISwitchV3 device = Connected();

        Assert.Contains("12 V supply", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, false)).Message);
    }

    [Fact]
    public void An_output_that_trips_as_it_is_switched_on_fails_with_the_reason()
    {
        ISwitchV3 device = Connected();
        fake.OnCommand = command =>
        {
            if (command == ":61,2,1#") fake.Answers[":60#"] = "P,3,1,,3,0,0,"; // the box has said OK
        };

        Assert.Contains("too hot", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message);
        Assert.False(device.GetSwitch(1));
    }

    /// <summary>What <c>:60#</c> tells of Power Output 2 at a time, in ms after it was switched on with an OK.</summary>
    /// <param name="clock">The time in ms, the real one if it is left out.</param>
    private void AfterSwitchingOn(Func<long, int> state, Func<long>? clock = null)
    {
        var running = System.Diagnostics.Stopwatch.StartNew();
        clock ??= () => running.ElapsedMilliseconds;
        long? on = null;
        fake.OnCommand = command =>
        {
            if (command == ":61,2,1#") on = clock();
            else if (command == ":60#" && on != null)
            {
                int now = state(clock() - on.Value);
                fake.Answers[":60#"] = now == 4 ? "P,3,4,,4,,4," : "P,3,1,0," + now + ",0,0,0";
            }
        };
    }

    private static int Flicker(long ms) => ms % 40 < 20 ? 4 : 1;

    /// <summary>A short that takes 12 V down (PROTOCOL section 5), with the times of #469.</summary>
    public static TheoryData<string, Func<long, int>> Shorts => new()
    {
        { "in turns", ms => ms < 140 ? Flicker(ms) : 2 },
        { "on at first", ms => ms < 143 ? 1 : 2 },
        { "a long loss first", ms => ms < 424 ? 4 : ms < 520 ? Flicker(ms) : 2 },
        { "a second long loss", ms => ms < 424 ? 4 : ms < 1100 ? Flicker(ms) : ms < 1525 ? 4 : ms < 2710 ? Flicker(ms) : 2 },
        { "seldom flickering", ms => ms < 424 ? 4 : ms < 2700 ? (ms % 600 < 30 ? 4 : 1) : 2 },
    };

    /// <summary>
    /// The time goes on by 5 ms whenever the driver looks at its clock, and not in between. So the driver reads the state
    /// every 10 to 15 ms of it, however busy the PC is. By the real clock one late reading can miss a loss of 30 ms, and
    /// "seldom flickering" is then on for longer than the driver asks for (#484).
    /// </summary>
    [Theory]
    [MemberData(nameof(Shorts), DisableDiscoveryEnumeration = true)]
    public void Switching_on_into_a_short_fails_with_the_reason_whenever_it_latches(string what, Func<long, int> state)
    {
        long time = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, 5));
        AfterSwitchingOn(state, () => Interlocked.Read(ref time));

        string message = Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message;
        Assert.True(message.Contains("too much current"), what + ": " + message);
        Assert.False(device.GetSwitch(1));
        Assert.Equal([":61,2,1#"], SwitchingAndClearing);
    }

    [Fact]
    public void A_loss_of_12_V_that_ends_is_not_an_error()
    {
        ISwitchV3 device = Connected();
        AfterSwitchingOn(ms => ms < 424 ? 4 : 1);

        device.SetSwitch(1, true);
        Assert.True(device.GetSwitch(1));
    }

    /// <summary>
    /// The time stands still while the other program works, so the switching cannot end before it: what it asks for comes
    /// back only if it does not wait for that. A limit in real time failed on a busy PC.
    /// </summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void Without_steady_12_V_switching_on_fails_and_the_others_do_not_wait(bool stays)
    {
        fake.Answers[":30#"] = "OK";
        long time = 0, step = 0;
        ISwitchV3 device = Connected(() => Interlocked.Add(ref time, Interlocked.Read(ref step))), other = Connected();
        AfterSwitchingOn(ms => stays ? 4 : Flicker(ms), () => Interlocked.Read(ref time));

        device.SetAsync(1, true);
        for (int i = 0; i < 20; i++)
        {
            other.GetSwitch(1);
            Assert.False(device.StateChangeComplete(1));
            Assert.Contains("Done", other.Action("UpBox:HaltAll", ""));
        }

        Interlocked.Exchange(ref step, 5);
        Exception? error = null;
        Assert.True(SpinWait.SpinUntil(() => (error = Record.Exception(() => device.StateChangeComplete(1))) != null, 60000));
        Assert.Contains("12 V is not steady", Assert.IsType<ASCOM.InvalidOperationException>(error).Message);
        Assert.Equal([":61,2,1#"], SwitchingAndClearing);
    }

    [Fact]
    public void Switching_on_ends_when_another_program_switches_it_off()
    {
        ISwitchV3 device = Connected();
        AfterSwitchingOn(ms => ms < 50 ? 4 : 0);
        device.SetSwitch(1, true);
        Assert.False(device.GetSwitch(1));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void Switching_on_is_not_done_when_the_box_is_lost_or_restarts_meanwhile(bool lost)
    {
        ISwitchV3 device = Connected();
        bool back = false;
        AfterSwitchingOn(_ => Volatile.Read(ref back) ? 1 : 4);
        device.SetAsync(1, true);
        Thread.Sleep(100);
        if (lost)
        {
            fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 is gone.");
            fake.Unplug();
            Eventually(() => !device.Connected);
        }

        // From now on the output reads on: that is the state after the loss, and says nothing about this command.
        Volatile.Write(ref back, true);
        if (!lost) fake.Restart();
        fake.OpenError = null;
        Eventually(() => device.Connected);

        Exception? error = null;
        bool done = false;
        Eventually(() => (error = Record.Exception(() => done = device.StateChangeComplete(1))) != null || done);
        Assert.IsType<NotConnectedException>(error);
        Assert.Equal([":61,2,1#"], SwitchingAndClearing);
    }

    [Fact]
    public void Without_12_V_the_description_still_tells_of_the_fault()
    {
        fake.Answers[":60#"] = "P,3,4,,4,,4,"; // hides that Power Output 2 is latched
        fake.Answers[":33#"] = "S,1,0,0,2";
        ISwitchV3 device = Connected();

        Assert.Contains("switched off by a fault", device.GetSwitchDescription(1));
        Assert.Equal("Power Output 3", device.GetSwitchDescription(2));

        fake.Answers[":33#"] = "S,1,0,0,0";
        Eventually(() => device.GetSwitchDescription(1) == "Power Output 2");
    }

    // ---------------------------------------------------------------- protection

    [Fact]
    public void A_protected_output_is_read_only()
    {
        ISwitchV3 device = Connected();

        Assert.False(device.CanWrite(0));
        Assert.False(device.CanAsync(0));
        Assert.True(device.GetSwitch(0));
        Assert.Contains("protected", device.GetSwitchDescription(0));
        foreach (bool on in new[] { false, true })
        {
            Assert.Contains("protected", Assert.Throws<MethodNotImplementedException>(() => device.SetSwitch(0, on)).Message);
            Assert.Throws<MethodNotImplementedException>(() => device.SetSwitchValue(0, on ? 1 : 0));
            Assert.Throws<MethodNotImplementedException>(() => device.SetAsync(0, on));
            Assert.Throws<MethodNotImplementedException>(() => device.SetAsyncValue(0, on ? 1 : 0));
        }

        Assert.Empty(Switching);
    }

    [Fact]
    public void A_changed_protection_or_name_shows_up_while_connected()
    {
        ISwitchV3 device = Connected();
        Assert.True(device.CanWrite(1));

        fake.Answers[":51,po.2.protect#"] = "1";
        fake.Answers[":51,po.2.name#"] = "USB hub";

        Eventually(() => !device.CanWrite(1) && device.GetSwitchName(1) == "USB hub");
        Assert.Throws<MethodNotImplementedException>(() => device.SetSwitch(1, false));
        Assert.Empty(Switching);
    }

    [Fact]
    public void An_output_whose_protection_is_not_known_is_read_only()
    {
        fake.Answers[":51,po.2.protect#"] = "ERR,7";

        Assert.False(Connected().CanWrite(1));
    }

    // ---------------------------------------------------------------- the real protocol code of the firmware

    [SimulatorFact]
    public void A_short_in_the_simulator_latches_an_output_until_it_is_switched_again()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        device.SetSwitch(1, true);
        device.SetSwitch(2, true);

        simulator.Tell("short 2");
        Eventually(() => !device.GetSwitch(1));
        Assert.Contains("short circuit", device.GetSwitchDescription(1));
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message);

        // While the short is there, a cleared output trips again as soon as it is switched on.
        device.SetSwitch(1, false);
        Thread.Sleep(150); // the 100 ms of the clear, after which the switch comes on at once
        Assert.Contains("short circuit", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true)).Message);
        Assert.False(device.GetSwitch(1));

        simulator.Tell("load 2 800");
        Thread.Sleep(100); // until the simulator has read the line
        Assert.False(device.GetSwitch(1)); // still latched
        device.SetSwitch(1, true);
        Assert.True(device.GetSwitch(1));
        Thread.Sleep(1500); // a later reading
        Assert.True(device.GetSwitch(1));
        Assert.DoesNotContain("switched off", device.GetSwitchDescription(1));
        Assert.True(device.GetSwitch(0) && device.GetSwitch(2)); // the others never noticed
    }

    [SimulatorFact]
    public void A_short_in_the_simulator_that_takes_12_V_down_fails_the_switching_on()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        Thread.Sleep(1200); // 12 V has to be there for 1 s before a short is found this way

        device.SetAsync(1, true);
        Eventually(() => device.GetSwitch(1));
        // Each line acts for 1 ms: a loss of 0.4 s and then short ones, as in #469 (fw/sim/README.md).
        string[] losses = [.. Enumerable.Repeat("12v 0", 400), "12v 12000", .. Enumerable.Repeat(new[] { "12v 0", "12v 12000" }, 5).SelectMany(l => l)];
        simulator.Tell(string.Join("\n", ["load 2 15000", .. losses, "load 2 800"]));

        Exception? error = null;
        Eventually(() => (error = Record.Exception(() => device.StateChangeComplete(1))) != null);
        Assert.Contains("too much current", Assert.IsType<ASCOM.InvalidOperationException>(error).Message);
        Assert.False(device.GetSwitch(1));
        Assert.True(device.GetSwitch(0));

        device.SetSwitch(1, false);
        device.SetSwitch(1, true);
        Assert.True(device.GetSwitch(1));
    }

    [SimulatorFact]
    public void One_program_clears_in_the_simulator_while_another_one_switches_on()
    {
        using var simulator = new Simulator();
        var box = new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox());
        ISwitchV3 first = Device(box), second = Device(box);
        first.Connected = second.Connected = true;
        for (int i = 0; i < 10; i++)
        {
            first.SetSwitch(1, true);
            simulator.Tell("short 2");
            Eventually(() => !first.GetSwitch(1));
            simulator.Tell("load 2 800");
            Thread.Sleep(100);

            first.SetAsync(1, true);
            Assert.Contains("Done", second.Action("UpBox:ClearFaults", ""));
            Eventually(() => first.StateChangeComplete(1));
            Assert.True(first.GetSwitch(1) && second.GetSwitch(1));
        }
    }

    [SimulatorFact]
    public void Switching_on_into_a_short_fails_soon_every_time()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        simulator.Tell("short 2");
        var times = new List<long>();
        for (int i = 0; i < 20; i++)
        {
            device.SetSwitch(1, false); // on again within the 100 ms of the clear
            var call = System.Diagnostics.Stopwatch.StartNew();
            Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true));
            times.Add(call.ElapsedMilliseconds);
            Assert.False(device.GetSwitch(1));
        }

        // Not at the next regular poll, a second later. Most of them, because on a busy PC a single call can wait for a thread.
        Assert.True(times.OrderBy(t => t).ElementAt(times.Count / 2) < 500, string.Join(", ", times));
    }

    [SimulatorFact]
    public void An_overload_in_the_simulator_latches_an_output_until_it_is_switched_again()
    {
        using var simulator = new Simulator("--port 0 --speed 5"); // the inrush time and the 2 s of the slow stage
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        device.SetSwitch(2, true);

        simulator.Tell("load 3 6000");
        Eventually(() => !device.GetSwitch(2));
        Assert.Contains("too much current", device.GetSwitchDescription(2));
        Assert.Contains("too much current", Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(2, true)).Message);

        simulator.Tell("load 3 300");
        device.SetSwitch(2, false);
        device.SetSwitch(2, true);
        Assert.True(device.GetSwitch(2));
        Assert.True(device.GetSwitch(0));
    }

    [SimulatorFact]
    public void The_simulator_switches_its_outputs()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;

        Assert.Equal(23, device.MaxSwitch);
        Assert.Equal("Host Output", device.GetSwitchName(0));
        Assert.True(device.GetSwitch(0));
        Assert.False(device.CanWrite(0));
        Assert.Throws<MethodNotImplementedException>(() => device.SetSwitch(0, false));

        foreach (short id in new short[] { 1, 2 })
        {
            Assert.True(device.CanWrite(id));
            device.SetSwitch(id, true);
            Assert.True(device.GetSwitch(id));
            device.SetSwitch(id, false);
            Assert.False(device.GetSwitch(id));
        }

        Assert.True(device.GetSwitch(0));
    }

    [SimulatorFact]
    public void The_simulator_shows_the_current_of_an_output_while_it_is_on()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        Eventually(() => device.GetSwitchValue(10) is > 1.4 and < 1.6); // the loads of fw/sim/README.md
        Assert.Equal(0, device.GetSwitchValue(11));

        device.SetSwitch(1, true);
        Eventually(() => device.GetSwitchValue(11) is > 0.75 and < 0.85);
        simulator.Tell("load 2 2000");
        Eventually(() => device.GetSwitchValue(11) is > 1.9 and < 2.1);

        device.SetSwitch(1, false);
        Assert.Equal(0, device.GetSwitchValue(11));
    }

    /// <summary>All values against a direct query, with numbers that differ from each other.</summary>
    [SimulatorFact]
    public void The_readings_agree_with_a_direct_query_of_the_simulator()
    {
        using var simulator = new Simulator("--port 0 --speed 10"); // the sensors take 5 s
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        Assert.Equal([-100, -100, -100, -1, -100], new short[] { 15, 16, 20, 21, 22 }.Select(device.GetSwitchValue)); // nothing is plugged in at the start

        simulator.Tell("12v 12340\nprobe 1 5.2\nprobe 2 -3.4\nambient 8 93\ninside 21.5 40\nload 1 2345");
        device.CommandString(":66,1,1,100#", true);
        Eventually(() => device.GetSwitchValue(20) == 8 && device.GetSwitchValue(17) == 21.5 && device.GetSwitchValue(13) > 1 && device.GetSwitchValue(8) > 3);
        double[] direct = [], shown = [];
        SpinWait.SpinUntil(() => (direct = Direct()).SequenceEqual(shown = [.. new short[] { 7, 8, 9, 13, 14, 15, 16, 17, 18, 20, 21, 22 }.Select(device.GetSwitchValue)]), 5000);
        Assert.Equal(direct, shown);
        Reads(device, 15, 5.2, -3.4);

        simulator.Tell("probe 1 none\nambient none\nshort 1\ndewshort 1");
        Eventually(() => device.GetSwitchValue(15) == -100 && device.GetSwitchValue(20) == -100 && device.GetSwitchValue(18) == 2);
        Assert.Equal(2, Faults());
        Reads(device, 21, -1, -100);
        Reads(device, 16, -3.4);

        double Faults() => Convert.ToString(Convert.ToUInt32(device.CommandString(":33#", true).Split(',')[4], 16), 2).Count(bit => bit == '1');

        double[] Direct()
        {
            double[] input = Ask(":63#"), dew = Ask(":65#"), inside = Ask(":40#"), air = Ask(":90#");
            return
            [
                Math.Round(input[2] / 1000, 2), Math.Round(input[3] / 1000, 2), Math.Round(input[2] * input[3] / 1e6, 1),
                Math.Round(dew[5] / 1000, 2), Math.Round(dew[10] / 1000, 2), dew[6] / 10, dew[11] / 10,
                inside[7] / 10, Faults(), air[2] / 10, air[3] / 10, air[4] / 10,
            ];
        }

        double[] Ask(string command) =>
            [.. device.CommandString(command, true).Split(',').Select(f => double.TryParse(f, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double n) ? n : double.NaN)];
    }
}
