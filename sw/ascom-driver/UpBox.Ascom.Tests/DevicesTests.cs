// SPDX-License-Identifier: GPL-3.0-or-later

using System.Reflection;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>The identities of all devices, and why those without a function refuse to connect.</summary>
public sealed class DevicesTests : IDisposable
{
    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly SharedBox shared;
    private DeviceBase? device;

    public DevicesTests()
    {
        Set("fp.fitted", 0);
        for (int n = 1; n <= 3; n++) Set($"mot.{n}.fitted", 0);
        Set("mot.2.role", 0);

        shared = new SharedBox(_ =>
        {
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: 50));
            session.Add(Polls.Status);
            return session;
        }, new FakeChosenBox());
    }

    public void Dispose() => device?.Dispose();

    private void Set(string key, int value) => fake.Answers[":51," + key + "#"] = value.ToString();

    private string Refusal(string progId)
    {
        device = Devices.All.Single(d => d.ProgId == progId).Create(shared);
        string message = Assert.Throws<DriverException>(() => device.Connected = true).Message;
        Assert.False(device.Connected);

        device.Connect();
        Assert.True(SpinWait.SpinUntil(() => Record.Exception(() => device.Connecting) is DriverException e && e.Message == message, 5000));
        Assert.False(device.Connected);
        Assert.All(fake.Sent, c => Assert.Matches("^:(25|32|33|63|65|90|51,[a-z0-9.]+)#$", c)); // it only asks
        return message;
    }

    // ---------------------------------------------------------------- identities

    /// <summary>Programs and Windows store these. A change here breaks every installation: never edit a line.</summary>
    [Theory]
    [InlineData("ASCOM.UpBox.Switch", "b50afeb6-22f0-4f5d-a148-e8c30afaddc1", "Switch", typeof(ISwitchV3), 3)]
    [InlineData("ASCOM.UpBox.ObservingConditions", "3fe34c69-25d7-483f-9983-4c80cb294f32", "ObservingConditions", typeof(IObservingConditionsV2), 2)]
    [InlineData("ASCOM.UpBox.Focuser", "c4966dc2-9878-485d-9c7c-5552b3c1cc5e", "Focuser", typeof(IFocuserV4), 4)]
    [InlineData("ASCOM.UpBox.Focuser2", "af179f8a-3007-40dc-be7e-1edc2d52a640", "Focuser", typeof(IFocuserV4), 4)]
    [InlineData("ASCOM.UpBox.Rotator", "8b911407-c1fa-4a93-88a0-646c81161773", "Rotator", typeof(IRotatorV4), 4)]
    [InlineData("ASCOM.UpBox.CoverCalibrator", "cdf4110e-2f18-4364-bc49-b2a07d68b433", "CoverCalibrator", typeof(ICoverCalibratorV2), 2)]
    public void Identities_never_change(string progId, string clsid, string type, Type @interface, int version)
    {
        Device entry = Devices.All.Single(d => d.ProgId == progId);
        Assert.Equal((clsid, type), (entry.Clsid, entry.Type));

        device = entry.Create(shared);
        Type actual = device.GetType();
        Assert.Equal(new Guid(clsid), actual.GUID);
        Assert.Equal(progId, actual.GetCustomAttribute<ProgIdAttribute>()!.Value);
        Assert.Equal(@interface, actual.GetCustomAttribute<ComDefaultInterfaceAttribute>()!.Value);
        Assert.IsAssignableFrom(@interface, device);
        Assert.Equal(version, device.InterfaceVersion);
        Assert.Equal(entry.Name, device.Name);
    }

    [Fact]
    public void There_are_six_devices_and_no_two_share_an_identity()
    {
        Assert.Equal(6, Devices.All.Count);
        Assert.Equal(6, Devices.All.Select(d => d.ProgId).Distinct().Count());
        Assert.Equal(6, Devices.All.Select(d => d.Clsid).Distinct().Count());
        Assert.Equal(6, Devices.All.Select(d => d.Name).Distinct().Count());
    }

    // ---------------------------------------------------------------- not fitted

    [Theory]
    [InlineData(Devices.FocuserProgId, "no motor on Stepper Channel 1 (mot.1.fitted = 0)")]
    [InlineData(Devices.Focuser2ProgId, "no motor on Stepper Channel 2 (mot.2.fitted = 0)")]
    [InlineData(Devices.RotatorProgId, "no motor on Stepper Channel 2 (mot.2.fitted = 0)")]
    [InlineData(Devices.CoverCalibratorProgId, "no Flat Panel Cover (fp.fitted = 0)")]
    public void What_is_not_fitted_is_refused_with_the_setting(string progId, string reason) => Assert.Contains(reason, Refusal(progId));

    [Fact]
    public void Channel_2_is_a_focuser_or_a_rotator()
    {
        Set("mot.2.fitted", 1);
        Assert.Contains("set as Focuser 2 (mot.2.role = 0)", Refusal(Devices.RotatorProgId));

        Set("mot.2.role", 1);
        Assert.Contains("set as a rotator (mot.2.role = 1)", Refusal(Devices.Focuser2ProgId));
    }

    [Fact]
    public void A_rotator_on_channel_3_needs_the_extension_module()
    {
        Set("mot.3.fitted", 1);
        Assert.Contains("no Extension Module", Refusal(Devices.RotatorProgId));

        fake.Answers[":33#"] = "S,1,0,9,0";
        Assert.Contains("cannot move a rotator yet", Refusal(Devices.RotatorProgId));
    }

    [Fact]
    public void A_box_that_does_not_tell_is_not_taken_as_fitted()
    {
        fake.Answers[":51,fp.fitted#"] = "ERR,7";

        string message = Refusal(Devices.CoverCalibratorProgId);

        Assert.Contains("does not tell", message);
        Assert.Contains("fp.fitted", message);
    }

    // ---------------------------------------------------------------- fitted, but not in this driver yet

    [Theory]
    [InlineData(Devices.ObservingConditionsProgId, "read the Ambient Sensor")]
    [InlineData(Devices.FocuserProgId, "move a focuser")]
    [InlineData(Devices.Focuser2ProgId, "move a focuser")]
    [InlineData(Devices.RotatorProgId, "move a rotator")]
    [InlineData(Devices.CoverCalibratorProgId, "use a Flat Panel Cover")]
    public void A_fitted_function_that_the_driver_does_not_have_never_looks_connected(string progId, string what)
    {
        Set("fp.fitted", 1);
        Set("mot.1.fitted", 1);
        Set("mot.2.fitted", 1);
        Set("mot.2.role", progId == Devices.RotatorProgId ? 1 : 0);

        Assert.Contains("cannot " + what + " yet", Refusal(progId));

        // Whatever a program tries then, nothing pretends to work.
        Type[] interfaces = [typeof(IFocuserV4), typeof(IRotatorV4), typeof(ICoverCalibratorV2), typeof(IObservingConditionsV2)];
        string[] general =
        [
            "Connect", "Disconnect", "Dispose", "SetupDialog", "Action", "CommandBlind", "CommandBool", "CommandString", "get_Connected", "set_Connected",
            "get_Link", "set_Link", "get_Connecting", "get_Name", "get_Description", "get_DriverInfo", "get_DriverVersion", "get_InterfaceVersion",
            "get_SupportedActions",
        ];
        MethodInfo[] calls = [.. interfaces.Single(i => i.IsInstanceOfType(device)).GetMethods().Where(m => !general.Contains(m.Name))];
        Assert.True(calls.Length >= 10);
        foreach (MethodInfo call in calls)
        {
            object?[] arguments = [.. call.GetParameters().Select(p => p.ParameterType.IsValueType ? Activator.CreateInstance(p.ParameterType) : null)];
            var thrown = Assert.Throws<TargetInvocationException>(() => call.Invoke(device, arguments));
            Assert.IsType<NotConnectedException>(thrown.InnerException);
        }
    }

    [Fact]
    public void A_refused_device_does_not_disturb_one_that_works()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            Set($"po.{n}.protect", 0);
        }

        var box = new SharedBox(_ =>
        {
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: 50));
            session.Add(Polls.PowerOutputs);
            return session;
        }, new FakeChosenBox());
        using var works = new Switch(box);
        works.Connected = true;
        using var refused = new Focuser(box);

        Assert.Throws<DriverException>(() => refused.Connected = true);

        Assert.True(works.Connected);
        Assert.True(works.GetSwitch(0));
        Assert.Equal(1, fake.Openings);
    }

    [SimulatorFact]
    public void The_simulator_has_nothing_fitted_until_its_settings_say_so()
    {
        using var simulator = new Simulator();
        var box = new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox());
        using var cover = new CoverCalibrator(box);
        Assert.Contains("fp.fitted = 0", Assert.Throws<DriverException>(() => cover.Connected = true).Message);

        using (BoxSession other = BoxSession.ForSimulator(simulator.Address))
        {
            other.Connect();
            Assert.True(SpinWait.SpinUntil(() => other.Snapshot.IsConnected, 5000));
            Assert.True(other.Settings.SetAsync("fp.fitted", "1").GetAwaiter().GetResult().IsDone);
        }

        Assert.Contains("yet", Assert.Throws<DriverException>(() => cover.Connected = true).Message);
    }
}
