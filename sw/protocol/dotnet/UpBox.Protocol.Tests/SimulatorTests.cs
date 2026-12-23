// SPDX-License-Identifier: MIT

namespace UpBox.Protocol.Tests;

public class SimulatorTests
{
    [SimulatorFact]
    public void The_firmware_answers_over_tcp()
    {
        using var simulator = new Simulator();
        using var channel = new Channel(Link.To(simulator.Address));
        channel.Open();

        Assert.Equal(16, channel.Exchange(":33#", 1000).ErrorCode);
        Assert.StartsWith("UPBOX,BASE1,", channel.Exchange(":32#", 1000).Text);
        Assert.StartsWith("S,1,0,", channel.Exchange(":33#", 1000).Text);
        // the longest command there is: the frame is accepted (not ERR,11), the text is too long for the setting
        Assert.Equal(7, channel.Exchange(":52,box.name," + new string('x', 50) + "#", 1000).ErrorCode);
    }

    [SimulatorFact]
    public async Task A_session_survives_a_restart_of_the_box()
    {
        using var simulator = new Simulator();
        using BoxSession session = BoxSession.ForSimulator(simulator.Address);
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);
        Assert.Equal("51AB00000001", session.Snapshot.Identity!.Serial);
        Assert.True((await session.ExecuteAsync(":52,box.name,Shed 1#")).IsDone);

        Assert.True((await session.ExecuteAsync(":22#")).IsDone);
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Connection == ConnectionState.Reconnecting, 5000));
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 10000), session.Snapshot.Problem);

        Assert.Equal("", (await session.ExecuteAsync(":51,box.name#")).Answer); // it was not saved, and nobody saved it
        session.Disconnect();
    }

    [SimulatorFact]
    public void A_box_that_loses_power_is_waited_for()
    {
        BoxSession session;
        using (var simulator = new Simulator())
        {
            session = BoxSession.ForSimulator(simulator.Address);
            session.Connect();
            Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);
        }

        using (session)
        {
            Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Connection == ConnectionState.Reconnecting, 5000));
            Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Problem?.Contains("Nothing answers") == true, 10000), session.Snapshot.Problem);
        }
    }

    [SimulatorFact]
    public async Task Power_outputs_are_switched_and_their_states_come_back()
    {
        using var simulator = new Simulator();
        using BoxSession session = BoxSession.ForSimulator(simulator.Address);
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);
        Expect(PowerOutputState.On, PowerOutputState.Off, PowerOutputState.Off);

        Assert.True((await session.SwitchPowerOutputAsync(3, true)).IsDone);
        Expect(PowerOutputState.On, PowerOutputState.Off, PowerOutputState.On);
        Assert.True((await session.SwitchPowerOutputAsync(3, false)).IsDone);
        Expect(PowerOutputState.On, PowerOutputState.Off, PowerOutputState.Off);

        Assert.Equal(BoxError.Protected, (await session.SwitchPowerOutputAsync(1, false)).ErrorCode);
        Assert.Equal(19, (await session.SwitchPowerOutputAsync(4, true)).ErrorCode); // no Extension Module
        Assert.True((await session.SwitchPowerOutputAsync(2, true)).IsDone); // brings a new reading
        Expect(PowerOutputState.On, PowerOutputState.On, PowerOutputState.Off);

        Assert.True((await session.ForceProtectedPowerOutputOffAsync(1)).IsDone);
        Expect(PowerOutputState.Off, PowerOutputState.On, PowerOutputState.Off);

        void Expect(params PowerOutputState[] states) => Assert.True(SpinWait.SpinUntil(
            () => session.Snapshot.Get(Polls.PowerOutputs)?.Value?.Outputs.Select(o => o.State).SequenceEqual(states) == true, 3000),
            string.Join(",", states) + " expected, got " + session.Snapshot.Get(Polls.PowerOutputs));
    }

    [SimulatorFact]
    public async Task Status_reset_information_and_every_setting_are_read_from_the_firmware()
    {
        using var simulator = new Simulator();
        using BoxSession session = BoxSession.ForSimulator(simulator.Address);
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);

        Assert.Equal(new BoxStatus(BoxState.Idle, 0, BoxFlags.PowerPresent, BoxFaults.None), session.Snapshot.Get(Polls.Status)!.Value);
        Assert.Equal(new ResetInfo(ResetCauses.PowerOn | ResetCauses.ResetPin, FirmwareStage.None, false), (await session.ReadResetInfoAsync()).Value);
        Assert.Equal(new StickyError(0), (await session.ReadStickyErrorAsync()).Value);
        Assert.True((await session.ClearStickyErrorAsync()).IsDone);

        IReadOnlyList<SettingInfo> list = (await session.Settings.ListAsync()).Value!;
        Assert.True(list.Count > 50);
        Assert.DoesNotContain(list, s => s.Scope == SettingScope.Unknown || s.Type == SettingType.Unknown || s.Min == null || s.Max == null);
        Assert.Contains(new SettingInfo("box.name", SettingScope.Box, SettingType.Text, 0, 15, ""), list);
        foreach (SettingInfo s in list) // every one can be read, and written back
        {
            string value = (await session.Settings.GetAsync(s.Key)).Value!;
            Assert.Equal(s.Default, value);
            Assert.Equal(new SettingResult(CommandOutcome.Done, 0, null, ""), await session.Settings.SetAsync(s.Key, value));
        }

        SettingResult refused = await session.Settings.SetAsync("in.trip_ma", "99999");
        Assert.Equal((7, "in.trip_ma"), (refused.ErrorCode, refused.KeyAtFault));
        refused = await session.Settings.SetAsync("mot.1.hold_ma", "330");
        Assert.True(refused.IsDone);
        refused = await session.Settings.SetAsync("mot.1.run_ma", "100");
        Assert.Equal((22, "mot.1.hold_ma"), (refused.ErrorCode, refused.KeyAtFault));
        refused = await session.Settings.SetAsync("no.such.key", "1");
        Assert.Equal((7, "no.such.key"), (refused.ErrorCode, refused.KeyAtFault));

        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SettingsNotSaved), 3000));
    }
}
