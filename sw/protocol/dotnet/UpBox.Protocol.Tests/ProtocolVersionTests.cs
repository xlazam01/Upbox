// SPDX-License-Identifier: MIT

namespace UpBox.Protocol.Tests;

public class ProtocolVersionTests
{
    [Fact]
    public void Same_major_is_supported()
    {
        Assert.True(ProtocolVersion.IsSupported(ProtocolVersion.Major));
    }

    [Fact]
    public void Different_major_is_refused()
    {
        Assert.False(ProtocolVersion.IsSupported(ProtocolVersion.Major + 1));
    }
}
