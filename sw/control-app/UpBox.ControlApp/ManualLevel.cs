// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The manual level of a Dew Channel. The box tells it, but older firmware reports only what it applies now, which is 0 %
/// also in a pause. For that one this remembers the level and finds out whether 0 % is the level itself.
/// </summary>
public sealed class ManualLevel
{
    /// <summary>
    /// With 12 V, a channel that is on pauses for 1 s after a start of the box, for 0.1 s after a clear, and after a loss
    /// of 12 V for 0.2 s and then up to 1 s more, until the other channel has shown that 12 V holds. Losses that follow
    /// each other make it longer, so this leaves room.
    /// </summary>
    public static readonly TimeSpan LongerThanAPause = TimeSpan.FromSeconds(5);

    /// <summary>Readings that are further apart do not show what was between them.</summary>
    private static readonly TimeSpan Gap = TimeSpan.FromSeconds(2.5);

    private BoxIdentity? identity;
    private DateTimeOffset beforeStart; // the time of a reading that can be from before a restart
    private DateTimeOffset? zeroSince;
    private DateTimeOffset lastZero;

    /// <summary>%, null if it is not known.</summary>
    public int? Value { get; private set; }

    /// <summary>The box has taken this level.</summary>
    public void Set(int level) => (Value, zeroSince) = (level, null);

    /// <summary>A command is on its way, so the next readings can show another level.</summary>
    public void Interrupt() => zeroSince = null;

    /// <summary>
    /// Forgets the level after a new identification of the box. That happens after a restart, but also after a missed
    /// answer. The box does not tell which it was, and after a restart the level can be another one.
    /// </summary>
    /// <param name="by">The box. Another object after each identification.</param>
    /// <param name="time">Of the last reading. It can be from before the restart.</param>
    /// <returns>True if it was identified again.</returns>
    public bool Meet(BoxIdentity? by, DateTimeOffset time)
    {
        if (IsOf(by)) return false;
        bool isAgain = identity != null;
        if (isAgain) (Value, zeroSince, beforeStart) = (null, null, time);
        identity = by;
        return isAgain;
    }

    /// <summary>The box was not identified again since the last look at it.</summary>
    public bool IsOf(BoxIdentity? box) => ReferenceEquals(box, identity);

    /// <summary>Looks at a reading, also more than once at the same.</summary>
    /// <param name="by">As for <see cref="Meet"/>.</param>
    /// <param name="isCurrent">Not an old reading.</param>
    /// <returns>False if the reading can be from before a restart. Then it says nothing about the level.</returns>
    public bool See(DewChannel now, DateTimeOffset time, BoxIdentity? by, bool isCurrent)
    {
        Meet(by, time);
        if (time == beforeStart) return false;
        if (now.Manual is { } told)
        {
            if (isCurrent) Set(told);
            return true;
        }

        bool isManual = isCurrent && now.Mode == DewMode.Manual && now.State != PowerOutputState.NotAvailable;
        if (isManual && now.Duty > 0) Value = now.Duty;
        if (!isManual || now.Duty > 0) zeroSince = null;
        else
        {
            if (zeroSince == null || (time - lastZero).Duration() > Gap) zeroSince = time;
            lastZero = time;
            if (time - zeroSince >= LongerThanAPause) Value = 0;
        }

        return true;
    }
}
