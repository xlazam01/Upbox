// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol.Tests;

public class DewAndSensorTests
{
    [Fact]
    public void Dew_Channels_are_read_with_their_missing_values()
    {
        DewChannels dew = DewChannels.Parse("D,2,1,2,46,580,-15,0,0,0,,")!;
        Assert.Equal([new(PowerOutputState.On, DewMode.Automatic, 46, 580, -1.5), new(PowerOutputState.Off, DewMode.Off, 0, null, null)], dew.Channels);
        Assert.NotEqual(dew, DewChannels.Parse("D,2,1,2,46,580,-15,0,0,0,,0")); // 0 °C is not "no probe"
        Assert.Equal((DewMode)7, DewChannels.Parse("D,1,9,7,0,,")!.Channels[0].Mode);
    }

    /// <summary>The level that was set, beside the duty that is applied now (#345). Firmware from before does not send it.</summary>
    [Fact]
    public void The_manual_levels_follow_after_the_last_channel()
    {
        DewChannels dew = DewChannels.Parse("D,2,1,1,30,580,-15,0,0,0,,,80,0")!;
        Assert.Equal([new(PowerOutputState.On, DewMode.Manual, 30, 580, -1.5, 80), new(PowerOutputState.Off, DewMode.Off, 0, null, null, 0)], dew.Channels);
        Assert.Equal(dew, DewChannels.Parse("D,2,1,1,30,580,-15,0,0,0,,,80,0,new,fields"));
        Assert.NotEqual(dew, DewChannels.Parse("D,2,1,1,30,580,-15,0,0,0,,,81,0")); // or a new level would not show
        Assert.Equal([null, 0], DewChannels.Parse("D,2,1,1,30,580,-15,0,0,0,,,,0")!.Channels.Select(c => c.Manual));
        Assert.All(DewChannels.Parse("D,2,1,1,30,580,-15,0,0,0,,")!.Channels, c => Assert.Null(c.Manual));
    }

    [Theory]
    [InlineData("D,2,1,1,30,580,-15,0,0,0,,,80")]
    [InlineData("D,2,1,1,30,580,-15,0,0,0,,,8x,0")]
    [InlineData("D,2,1,2,46,580,-15,0,0,0,")]
    [InlineData("D,0")]
    [InlineData("D,1,1,2,,580,1")]
    [InlineData("D,1,1,2,46,x,1")]
    [InlineData("D,2147483647,1")]
    [InlineData("P,1,1,2,46,580,1")]
    [InlineData("")]
    public void What_is_not_an_answer_about_Dew_Channels_is_not_read(string answer) => Assert.Null(DewChannels.Parse(answer));

    [Fact]
    public void The_air_and_the_fan_are_read()
    {
        Assert.Equal(new AmbientAir(-4.8, 87.5, -6.5), AmbientAir.Parse("W,2,-48,875,-65"));
        Assert.Equal(new AmbientAir(0, null, null), AmbientAir.Parse("W,2,0,,,new"));
        Assert.Null(AmbientAir.Parse("W,2,48,875"));
        Assert.Null(AmbientAir.Parse("OK"));

        Assert.Equal(new Fan(FanState.Running, 100, null), Fan.Parse("A,2,100,"));
        Assert.Equal(new Fan((FanState)9, 0, 0), Fan.Parse("A,9,0,0,new"));
        Assert.Null(Fan.Parse("A,2,,900"));
    }

    [Fact]
    public void The_commands_are_those_of_the_protocol()
    {
        CultureInfo before = CultureInfo.CurrentCulture;
        CultureInfo.CurrentCulture = new("ar-SA");
        try
        {
            Assert.Equal((":66,2,0#", ":66,1,1,45#", ":66,1,2#", ":67,1#", ":89#"), (DewCommands.Set(2, DewMode.Off), DewCommands.Set(1, DewMode.Manual, 45),
                DewCommands.Set(1, DewMode.Automatic), DewCommands.Clear(1), FanCommands.Clear));
        }
        finally { CultureInfo.CurrentCulture = before; }
    }

    [SimulatorFact]
    public async Task The_simulator_gives_all_of_them()
    {
        using var simulator = new Simulator("--port 0 --speed 20"); // unplugging shows after 15 s
        simulator.Tell("ambient 8 93");
        simulator.Tell("probe 1 6.5");
        using BoxSession session = Waiting.Session(simulator.Address);
        session.Add(Polls.Status);
        session.Add(Polls.DewChannels);
        session.Add(Polls.AmbientAir);
        session.Add(Polls.Fan);
        session.Connect();
        Waiting.Until(() => session.Snapshot.IsConnected, () => session.Snapshot.Problem);
        Waiting.Until(() => session.Snapshot.Get(Polls.AmbientAir)?.Value is { Temperature: 8, Humidity: 93 });
        Waiting.Until(() => session.Snapshot.Get(Polls.DewChannels)?.Value?.Channels is { Count: 2 } c && c[0] is { Mode: DewMode.Off, Probe: > 6.3 and < 6.7 } && c[1].Probe == null);
        Assert.Equal(new Fan(FanState.NotFitted, 0, 0), session.Snapshot.Get(Polls.Fan)!.Value);

        Assert.True((await session.ExecuteAsync(DewCommands.Set(1, DewMode.Manual, 45))).IsDone);
        Waiting.Until(() => session.Snapshot.Get(Polls.DewChannels)?.Value?.Channels[0] is { State: PowerOutputState.On, Mode: DewMode.Manual, Duty: 45, Current: > 1000 });
        Assert.Equal([45, 0], session.Snapshot.Get(Polls.DewChannels)!.Value!.Channels.Select(c => c.Manual));
        Assert.True((await session.ExecuteAsync(":52,in.warn_ma,1000#")).IsDone); // the Power Outputs are off, so the strap alone is not above it
        Assert.True((await session.ExecuteAsync(":61,2,1#")).IsDone);
        Waiting.Until(() => session.Snapshot.Get(Polls.DewChannels)?.Value?.Channels[0] is { Duty: > 0 and < 45, Manual: 45 } &&
            session.Snapshot.Get(Polls.Status)?.Value?.Flags.HasFlag(BoxFlags.DewReduced) == true);
        simulator.Tell("ambient none");
        Waiting.Until(() => session.Snapshot.Get(Polls.AmbientAir) is { Value: null, ErrorCode: BoxError.NoSensor });
    }
}
