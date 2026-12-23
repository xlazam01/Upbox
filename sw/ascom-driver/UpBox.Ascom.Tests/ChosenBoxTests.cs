// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

internal sealed class FakeChosenBox : IChosenBox
{
    private string serial = "";

    /// <summary>What the ASCOM Profile fails with.</summary>
    public Exception? Error { get; set; }

    public string Serial
    {
        get => Error == null ? serial : throw Error;
        set => serial = value;
    }
}

/// <summary>The driver stays with one box, on whatever port and with whatever Rig Profile, and never takes another one.</summary>
public sealed class ChosenBoxTests : IDisposable
{
    private const string OtherSerial = "51AB00000002";

    private readonly FakeBox fake = new();
    private readonly FakeChosenBox chosen = new();
    private readonly List<DeviceBase> devices = [];
    private UsbPort[] ports = [Port("COM5", FakeBox.Serial)];

    public ChosenBoxTests()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = "0";
        }
    }

    public void Dispose()
    {
        foreach (DeviceBase device in devices) device.Dispose();
    }

    private static UsbPort Port(string name, string serial) => new(name, 0x1209, 0x0001, serial);

    /// <summary>What a new driver process has: nothing but the remembered serial.</summary>
    private SharedBox NewProcess() => new(serial =>
    {
        var session = new BoxSession(null, serial == "" ? null : serial, () => Volatile.Read(ref ports), fake.Open,
            new(CommandMs: 300, RetryMs: 50, PollMs: 50));
        session.Add(Polls.PowerOutputs);
        return session;
    }, chosen, connectTimeoutMs: 500);

    private Switch NewSwitch(SharedBox shared)
    {
        var device = new Switch(shared);
        devices.Add(device);
        return device;
    }

    private void OtherBoxOnly()
    {
        fake.Identity = "UPBOX,BASE1,FW0.1.0,1," + OtherSerial + ",1F";
        Volatile.Write(ref ports, [Port("COM5", OtherSerial)]);
    }

    [Fact]
    public void The_first_box_is_remembered()
    {
        Switch device = NewSwitch(NewProcess());
        Assert.Equal("", chosen.Serial);

        device.Connected = true;

        Assert.Equal(FakeBox.Serial, chosen.Serial);
    }

    [Fact]
    public void After_a_restart_it_is_found_on_another_port_with_another_rig_profile()
    {
        NewSwitch(NewProcess()).Connected = true;
        devices[0].Dispose();

        Volatile.Write(ref ports, [Port("COM3", OtherSerial), Port("COM9", FakeBox.Serial)]);
        fake.Answers[":51,po.2.name#"] = "Other rig";
        Switch device = NewSwitch(NewProcess());
        device.Connected = true;

        Assert.True(device.Connected);
        Assert.Equal("Other rig", device.GetSwitchName(1));
        Assert.Equal(2, fake.Openings); // COM3 was not even opened
        Assert.Equal(FakeBox.Serial, chosen.Serial);
    }

    [Fact]
    public void A_box_with_another_serial_is_refused_with_both_serials()
    {
        chosen.Serial = FakeBox.Serial;
        OtherBoxOnly();
        Switch device = NewSwitch(NewProcess());

        string message = Assert.Throws<DriverException>(() => device.Connected = true).Message;

        Assert.Contains(FakeBox.Serial, message);
        Assert.Contains(OtherSerial, message);
        Assert.Contains("open the setup", message);
        Assert.False(device.Connected);
        Assert.Equal(0, fake.Openings);
        Assert.Equal(FakeBox.Serial, chosen.Serial);
    }

    [Fact]
    public void A_box_that_answers_with_another_serial_than_its_port_is_refused_too()
    {
        chosen.Serial = FakeBox.Serial;
        fake.Identity = "UPBOX,BASE1,FW0.1.0,1," + OtherSerial + ",1F";
        Switch device = NewSwitch(NewProcess());

        string message = Assert.Throws<DriverException>(() => device.Connected = true).Message;

        Assert.Contains(FakeBox.Serial, message);
        Assert.Contains(OtherSerial, message);
        Assert.DoesNotContain("Connect again", message);
        Assert.DoesNotContain(fake.Sent, c => c != ":25#" && c != ":32#");
    }

    [Fact]
    public void A_box_swapped_while_connected_is_not_used_even_when_a_program_connects_again()
    {
        SharedBox shared = NewProcess();
        Switch first = NewSwitch(shared), second = NewSwitch(shared);
        first.Connected = true;
        OtherBoxOnly();
        fake.Restart();
        Assert.True(SpinWait.SpinUntil(() => !first.Connected, 5000));

        Assert.Contains(OtherSerial, Assert.Throws<DriverException>(() => second.Connected = true).Message);

        Assert.False(first.Connected);
        Assert.Equal(FakeBox.Serial, chosen.Serial);
    }

    [Fact]
    public void Another_box_is_used_after_the_first_one_was_forgotten_on_purpose()
    {
        SharedBox shared = NewProcess();
        Switch device = NewSwitch(shared);
        device.Connected = true;
        Assert.False(shared.Choose("")); // in use
        Assert.Equal(FakeBox.Serial, chosen.Serial);

        device.Connected = false;
        Assert.True(shared.Choose(""));
        Assert.Equal("", shared.ChosenSerial);
        OtherBoxOnly();
        device.Connected = true;

        Assert.True(device.Connected);
        Assert.Equal(OtherSerial, chosen.Serial);
    }

    [Fact]
    public void A_box_that_cannot_be_used_is_not_remembered()
    {
        fake.Answers[":60#"] = "ERR,10"; // older firmware

        Assert.Throws<DriverException>(() => NewSwitch(NewProcess()).Connected = true);

        Assert.Equal("", chosen.Serial);
    }

    [SimulatorFact]
    public void A_simulator_is_not_remembered()
    {
        using var simulator = new Simulator();
        chosen.Serial = "";
        Switch device = NewSwitch(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), chosen));

        device.Connected = true;

        Assert.True(device.Connected);
        Assert.Equal("", chosen.Serial);
    }
}
