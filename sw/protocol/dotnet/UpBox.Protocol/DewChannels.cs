// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

public enum DewMode
{
    Off = 0,
    Manual = 1,
    Automatic = 2,
}

/// <param name="State">The states of a Power Output. One that this library does not know keeps its number.</param>
/// <param name="Mode">A mode that this library does not know keeps its number.</param>
/// <param name="Duty">% that is applied now: 0 while a channel that is on does not heat, for example without 12 V.</param>
/// <param name="Current">mA, null until it is measured.</param>
/// <param name="Probe">°C at the Dew Probe, null without a valid reading.</param>
/// <param name="Manual">
/// The manual level that was set, in %, in every mode: before <c>dew.n.max</c> and before any reduction (<see cref="BoxFlags.DewReduced"/>).
/// Null with firmware that does not tell it.
/// </param>
public sealed record DewChannel(PowerOutputState State, DewMode Mode, int Duty, int? Current, double? Probe, int? Manual = null);

/// <summary>The answer to <c>:65#</c>.</summary>
/// <param name="Channels">Dew Channel n is at index n - 1.</param>
public sealed record DewChannels(IReadOnlyList<DewChannel> Channels)
{
    // A list compares by reference, and then every poll would look like a change.
    public bool Equals(DewChannels? other) => other != null && Channels.SequenceEqual(other.Channels);

    public override int GetHashCode() => Channels.Aggregate(0, (hash, channel) => unchecked(hash * 31 + channel.GetHashCode()));

    internal static DewChannels? Parse(string answer)
    {
        int count = new Fields(answer, "D", 1).Required(1);
        if (count < 1 || count > answer.Length) return null; // also keeps the next line from overflowing

        int manual = 2 + 5 * count; // the first field after the channels, which older firmware does not have
        bool hasManual = answer.Count(c => c == ',') >= manual;
        var f = new Fields(answer, "D", hasManual ? 1 + 6 * count : 1 + 5 * count);
        var channels = new DewChannel[count];
        for (int i = 0; i < count; i++)
        {
            int at = 2 + 5 * i;
            channels[i] = new((PowerOutputState)f.Required(at), (DewMode)f.Required(at + 1), f.Required(at + 2), f.Number(at + 3), f.Tenths(at + 4),
                hasManual ? f.Number(manual + i) : null);
        }

        return f.IsValid ? new(Array.AsReadOnly(channels)) : null;
    }
}

/// <summary>The commands for a Dew Channel, 1 to 4.</summary>
public static class DewCommands
{
    /// <param name="duty">%. Null keeps the manual duty that the box has.</param>
    public static string Set(int channel, DewMode mode, int? duty = null) =>
        ":66," + Text(channel) + "," + Text((int)mode) + (duty is { } d ? "," + Text(d) : "") + "#";

    /// <summary>Clears the latched fault. The channel stays off.</summary>
    public static string Clear(int channel) => ":67," + Text(channel) + "#";

    private static string Text(int number) => number.ToString(CultureInfo.InvariantCulture);
}

public static partial class Polls
{
    public static readonly Poll<DewChannels> DewChannels = new(":65#", Protocol.DewChannels.Parse);
}
