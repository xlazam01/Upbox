// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The names of the Dew Channels and the frequency of their PWM, polled as the settings of the Power Outputs are.</summary>
internal static class DewSettings
{
    private static readonly Poll<string>[] Names = [new(":51,dew.1.name#", text => text), new(":51,dew.2.name#", text => text)];

    private static readonly Poll<string> Frequency = new(":51,dew.pwm_hz#", text => PeriodOf(text) != null ? text : null);

    public static IEnumerable<Poll> Polls => [.. Names, Frequency];

    /// <summary>The time in ms after which every channel that heats has begun a new on-time. The longest one if it is not known.</summary>
    public static int PeriodMs(BoxSnapshot box) => PeriodOf(box.Get(Frequency)?.Value) ?? 1000;

    public static string Name(BoxSnapshot box, int channel)
    {
        string? name = box.Get(Names[channel - 1])?.Value;
        return !string.IsNullOrWhiteSpace(name) ? name! : "Dew " + channel;
    }

    private static int? PeriodOf(string? hz) => int.TryParse(hz, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n > 0 ? 1000 / n : null;
}
