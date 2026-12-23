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
            session.Add(Polls.PowerOutputs);
            return session;
        }, new FakeChosenBox());
    }

    private string[] Switching => [.. fake.Sent.Where(c => c.StartsWith(":61", StringComparison.Ordinal))];

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private ISwitchV3 Device(SharedBox? box = null)
    {
        devices.Add(new Switch(box ?? shared));
        return devices.Last();
    }

    private ISwitchV3 Connected()
    {
        ISwitchV3 device = Device();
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
        Assert.Empty(device.SupportedActions);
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
        Assert.Equal(3, device.MaxSwitch);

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

        Assert.All(fake.Sent, c => Assert.Matches(@"^:(25|32|60|51,po\.[1-4]\.(name|protect))#$", c));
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

        Assert.Equal(["Host Output", "Camera", "Power Output 3"], Enumerable.Range(0, device.MaxSwitch).Select(id => device.GetSwitchName((short)id)));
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

    [Theory]
    [InlineData(-1)]
    [InlineData(3)]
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
        ISwitchV3 device = Connected();

        Dictionary<string, object> state = ((System.Collections.IEnumerable)device.DeviceState).Cast<IStateValue>().ToDictionary(v => v.Name, v => v.Value);

        Assert.Equal(3 * 3 + 1, state.Count);
        Assert.Equal(true, state["GetSwitch0"]);
        Assert.Equal(0.0, state["GetSwitchValue2"]);
        Assert.Equal(true, state["StateChangeComplete1"]);
        Assert.InRange((DateTime)state["TimeStamp"], DateTime.UtcNow.AddMinutes(-1), DateTime.UtcNow.AddSeconds(1));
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
        Assert.Throws<MethodNotImplementedException>(() => device.CancelAsync(1));
    }

    [Theory]
    [InlineData(18, "protected")] // protected by another program a moment ago
    [InlineData(19, "12 V supply")]
    [InlineData(21, "clear the fault")]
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

    [Fact]
    public void There_is_no_way_to_send_raw_commands()
    {
        ISwitchV3 device = Connected();

        Assert.Throws<MethodNotImplementedException>(() => device.CommandString(":61,1,0,F#", true));
        Assert.Throws<MethodNotImplementedException>(() => device.CommandBlind(":31#", true));
        Assert.Throws<MethodNotImplementedException>(() => device.CommandBool(":31#", true));
        Assert.Throws<ActionNotImplementedException>(() => device.Action("Raw", ":31#"));
        Assert.Empty(Switching);
        Assert.DoesNotContain(":31#", fake.Sent);
    }

    // ---------------------------------------------------------------- the real protocol code of the firmware

    [SimulatorFact]
    public void The_simulator_switches_its_outputs()
    {
        using var simulator = new Simulator();
        ISwitchV3 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;

        Assert.Equal(3, device.MaxSwitch);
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
}
