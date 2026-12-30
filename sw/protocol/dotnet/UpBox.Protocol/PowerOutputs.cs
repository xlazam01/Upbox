// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

public enum PowerOutputState
{
    Off = 0,
    On = 1,

    /// <summary>Latched off by overcurrent.</summary>
    Overcurrent = 2,

    /// <summary>Latched off by the switch itself: a short circuit or overtemperature.</summary>
    SwitchFault = 3,

    /// <summary>No 12 V. The output keeps its setting and returns to it with 12 V.</summary>
    NotAvailable = 4,
}

/// <param name="State">A state that this library does not know keeps its number.</param>
/// <param name="Current">mA, null while the firmware does not measure it.</param>
public sealed record PowerOutput(PowerOutputState State, int? Current);

/// <summary>The answer to <c>:60#</c>.</summary>
/// <param name="Outputs">Power Output 1 (the Host Output) comes first, so output n is at index n - 1.</param>
public sealed record PowerOutputs(IReadOnlyList<PowerOutput> Outputs)
{
    // A list compares by reference, and then every poll would look like a change.
    public bool Equals(PowerOutputs? other) => other != null && Outputs.SequenceEqual(other.Outputs);

    public override int GetHashCode() => Outputs.Aggregate(0, (hash, output) => unchecked(hash * 31 + output.GetHashCode()));

    internal static PowerOutputs? Parse(string answer)
    {
        int count = new Fields(answer, "P", 1).Required(1);
        if (count < 1 || count > answer.Length) return null; // also keeps the next line from overflowing

        var f = new Fields(answer, "P", 1 + 2 * count);
        var outputs = new PowerOutput[count];
        for (int i = 0; i < count; i++) outputs[i] = new((PowerOutputState)f.Required(2 + 2 * i), f.Number(3 + 2 * i));
        return f.IsValid ? new(Array.AsReadOnly(outputs)) : null;
    }
}

/// <summary>The commands of the Power Outputs and of the 12 V input. Output 1 is the Host Output.</summary>
public static class PowerCommands
{
    /// <summary>
    /// Switches the input on again after an overcurrent. <see cref="BoxError.NotAccepted"/> says that its voltage is not good
    /// enough for it, or not measured.
    /// </summary>
    public const string Release = ":64#";

    /// <summary>Off is refused with <see cref="BoxError.Protected"/> for a protected output.</summary>
    public static string Switch(int output, bool on) => ":61," + Text(output) + (on ? ",1#" : ",0#");

    /// <summary>
    /// Off even if the output is protected. It stays off through a reboot, until it is switched on or the next power-on.
    /// On the Host Output this can cut the connection to the box itself.
    /// </summary>
    public static string ForceOff(int output) => ":61," + Text(output) + ",0,F#";

    /// <summary>Clears the latched fault. The output stays off.</summary>
    public static string Clear(int output) => ":62," + Text(output) + "#";

    private static string Text(int number) => number.ToString(CultureInfo.InvariantCulture);
}

/// <summary>Switching Power Outputs. The state that follows is in the snapshot, at <see cref="Polls.PowerOutputs"/>.</summary>
public static class PowerOutputCommands
{
    /// <summary>
    /// Switches one output. Switching a protected output off is refused with <see cref="BoxError.Protected"/>, and
    /// this method never forces it.
    /// </summary>
    /// <param name="output">1 is the Host Output.</param>
    public static Task<CommandResult> SwitchPowerOutputAsync(this BoxSession session, int output, bool on) =>
        session.SwitchPowerOutputAsync(output, on, null);

    /// <param name="identification">Switches only while <see cref="BoxSession.Identification"/> has still this value.</param>
    internal static Task<CommandResult> SwitchPowerOutputAsync(this BoxSession session, int output, bool on, int? identification) =>
        session.ExecuteAsync(PowerCommands.Switch(output, on), null, identification);

    /// <summary>
    /// Switches one output off, and clears its fault if it is latched, so that it can be switched on again. It asks the
    /// box for the fault, because the last reading can be older, and does not show it without 12 V.
    /// </summary>
    /// <remarks>
    /// Off comes first, because a retry of the box could switch the output on just before the clear. An output without a
    /// fault is not cleared: that would give it three new retries, which only a clear by the user may do (FW-12).
    /// </remarks>
    /// <returns>The first result that is not done, otherwise the last one.</returns>
    public static async Task<CommandResult> SwitchPowerOutputOffAndClearAsync(this BoxSession session, int output)
    {
        CommandResult off = await session.SwitchPowerOutputAsync(output, false).ConfigureAwait(false);
        if (!off.IsDone) return off;
        Answer<BoxStatus> status = await session.ReadStatusAsync().ConfigureAwait(false);
        if (status.Value == null) return status.Result;
        return status.Value.Faults.HasFlag(BoxStatus.FaultOf(output))
            ? await session.ExecuteAsync(PowerCommands.Clear(output)).ConfigureAwait(false) : off;
    }

    /// <summary>
    /// Switches one output on, and clears its fault first if it is latched. Once: if the output is latched again by then,
    /// the result is <see cref="BoxError.LatchedFault"/>. The box says itself whether the output is latched, so that a
    /// healthy one is never cleared, which would give it new retries (FW-12).
    /// </summary>
    /// <param name="identification">Sends only while <see cref="BoxSession.Identification"/> has still this value.</param>
    /// <returns>The first result that is not done, other than that the output was latched, or else the last one.</returns>
    internal static async Task<CommandResult> SwitchPowerOutputOnAndClearAsync(this BoxSession session, int output, int? identification)
    {
        CommandResult on = await session.SwitchPowerOutputAsync(output, true, identification).ConfigureAwait(false);
        if (on.ErrorCode != BoxError.LatchedFault) return on;
        CommandResult cleared = await session.ExecuteAsync(PowerCommands.Clear(output), null, identification).ConfigureAwait(false);
        return cleared.IsDone ? await session.SwitchPowerOutputAsync(output, true, identification).ConfigureAwait(false) : cleared;
    }

    /// <summary>
    /// Switches one output off even if it is protected. It stays off through a reboot, until it is switched on or the
    /// next power-on. On output 1, the Host Output, this can cut the connection to the box itself.
    /// </summary>
    public static Task<CommandResult> ForceProtectedPowerOutputOffAsync(this BoxSession session, int output) =>
        session.ExecuteAsync(PowerCommands.ForceOff(output));
}
