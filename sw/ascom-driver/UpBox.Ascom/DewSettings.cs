// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The names of the Dew Channels, polled as those of the Power Outputs are.</summary>
internal static class DewSettings
{
    private static readonly Poll<string>[] Names = [new(":51,dew.1.name#", text => text), new(":51,dew.2.name#", text => text)];

    public static IEnumerable<Poll> Polls => Names;

    public static string Name(BoxSnapshot box, int channel)
    {
        string? name = box.Get(Names[channel - 1])?.Value;
        return !string.IsNullOrWhiteSpace(name) ? name! : "Dew " + channel;
    }
}
