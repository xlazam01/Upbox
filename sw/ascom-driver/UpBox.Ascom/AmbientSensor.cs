// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>One of the three values that the Ambient Sensor gives.</summary>
/// <param name="Property">The property of ASCOM.</param>
/// <param name="What">For the user.</param>
/// <param name="Of">Null if the box has no valid reading of it.</param>
internal sealed record AirValue(string Property, string What, string Unit, Func<AmbientAir, double?> Of)
{
    public static readonly AirValue Temperature = new("Temperature", "air temperature", "°C", air => air.Temperature);
    public static readonly AirValue Humidity = new("Humidity", "relative humidity", "%", air => air.Humidity);
    public static readonly AirValue DewPoint = new("DewPoint", "dew point", "°C", air => air.DewPoint);

    public static readonly IReadOnlyList<AirValue> All = [Temperature, Humidity, DewPoint];
}

/// <summary>
/// When the box gave each value last. The snapshot does not tell that any more once the sensor is unplugged, and it does
/// not matter whether a program looks. A clock that the PC sets in between changes nothing.
/// </summary>
/// <param name="clock">The time in ms. Only a test gives one of its own.</param>
internal sealed class AirHistory(Func<long>? clock = null)
{
    private static readonly double MsPerTick = 1000.0 / Stopwatch.Frequency;

    private readonly Func<long> clock = clock ?? (() => (long)(Stopwatch.GetTimestamp() * MsPerTick));
    private readonly Dictionary<AirValue, long> last = []; // also its lock

    /// <summary>Called for each command, on the thread that talks to the box.</summary>
    public void Add(Traffic traffic)
    {
        // A raw command of a program does not get into the snapshot, so the value that is shown is not newer after it.
        if (traffic.Source != TrafficSource.Poll || traffic.Command != Polls.AmbientAir.Command) return;
        if (traffic.Reply.Kind != ReplyKind.Value || AmbientAir.Parse(traffic.Reply.Text) is not { } air) return;
        lock (last)
        {
            foreach (AirValue value in AirValue.All.Where(v => v.Of(air) != null)) last[value] = clock();
        }
    }

    /// <summary>Seconds since the last valid value, or -1 if there was none.</summary>
    /// <param name="value">Null for the newest of all.</param>
    public double Age(AirValue? value)
    {
        lock (last)
        {
            long[] times = [.. last.Where(l => value == null || l.Key == value).Select(l => l.Value)];
            return times.Length == 0 ? -1 : (clock() - times.Max()) / 1000.0;
        }
    }
}
