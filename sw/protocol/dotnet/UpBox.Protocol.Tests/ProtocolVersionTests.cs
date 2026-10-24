// SPDX-License-Identifier: MIT

namespace UpBox.Protocol.Tests;

public class ProtocolVersionTests
{
    [Fact]
    public void Same_major_is_supported_whatever_the_minor()
    {
        Assert.True(ProtocolVersion.IsSupported(ProtocolVersion.Major, ProtocolVersion.Minor + 5));
    }

    [Fact]
    public void Different_major_is_refused()
    {
        Assert.False(ProtocolVersion.IsSupported(ProtocolVersion.Major + 1, 0));
    }
}
