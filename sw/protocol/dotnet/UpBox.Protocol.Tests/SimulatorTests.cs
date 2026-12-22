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
}
