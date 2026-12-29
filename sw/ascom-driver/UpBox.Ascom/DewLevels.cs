// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The manual level of each Dew Channel, for display, and to tell whether a channel should heat. <c>:65#</c> tells only the
/// duty that is applied now, which is 0 in a pause, never more than <c>dew.n.max</c>, and less while the box protects its
/// input, and beside it the manual level. Older firmware does not tell that one: all programs reach the box through this
/// driver, so their commands tell the rest.
/// Nothing is ever sent because of it: the box itself keeps the level that automatic mode returns to.
/// </summary>
internal sealed class DewLevels
{
    private const int SetChannel = 66, Identify = 32;

    private readonly Dictionary<int, int> known = []; // by channel, 1 being the first; also its lock

    /// <summary>Called for each command, in their order, on the thread that talks to the box.</summary>
    public void Add(Traffic traffic)
    {
        lock (known)
        {
            if (traffic.Command == Polls.DewChannels.Command)
            {
                if (traffic.Reply.Kind == ReplyKind.Value && DewChannels.Parse(traffic.Reply.Text) is { } now) Learn(now.Channels);
                return;
            }

            switch (CommandInfo.NumberOf(traffic.Command))
            {
                case Identify: // perhaps after a restart, which can change the level
                    known.Clear();
                    break;
                case SetChannel when traffic.Reply.Kind != ReplyKind.Error:
                    Follow(CommandInfo.ParametersOf(traffic.Command).Split(','), traffic.Reply.Kind == ReplyKind.Ok);
                    break;
            }
        }
    }

    /// <summary>What the switch of the level shows, in %.</summary>
    /// <param name="isSafeMode">The box then allows no more than the level it had before, so only the applied one is true.</param>
    public int Level(int channel, DewChannel now, bool isSafeMode)
    {
        if (now is not { State: PowerOutputState.On, Mode: DewMode.Manual } || isSafeMode) return now.Duty;
        return Manual(channel) ?? now.Manual ?? now.Duty;
    }

    /// <summary>The manual level, or null while the driver has not seen it.</summary>
    public int? Manual(int channel)
    {
        lock (known) return known.TryGetValue(channel, out int level) ? level : null;
    }

    /// <summary>What the box tells counts. With older firmware, a channel that heats in manual mode has at least the level that it applies.</summary>
    private void Learn(IReadOnlyList<DewChannel> channels)
    {
        for (int channel = 1; channel <= channels.Count; channel++)
        {
            DewChannel now = channels[channel - 1];
            if (now.Manual is { } told) known[channel] = told;
            else if (now.Mode == DewMode.Manual && now.Duty > 0 && (!known.TryGetValue(channel, out int level) || level < now.Duty)) known[channel] = now.Duty;
        }
    }

    /// <param name="parameters">Channel, mode and perhaps the manual level, which the box takes in every mode.</param>
    private void Follow(string[] parameters, bool isDone)
    {
        if (!int.TryParse(parameters[0], out int channel) || parameters.Length < 3) return;
        if (isDone && int.TryParse(parameters[2], NumberStyles.None, CultureInfo.InvariantCulture, out int level)) known[channel] = level;
        else known.Remove(channel); // no answer: it may have been done or not
    }
}
