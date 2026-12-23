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
            session.Add(new Poll<string>(":33#", a => a));
        }

        using (session)
        {
            Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Connection == ConnectionState.Reconnecting, 5000));
            Assert.True(SpinWait.SpinUntil(() => session.Snapshot.Problem?.Contains("Nothing answers") == true, 10000), session.Snapshot.Problem);
        }
    }
}
