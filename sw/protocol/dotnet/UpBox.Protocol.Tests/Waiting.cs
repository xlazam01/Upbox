// SPDX-License-Identifier: MIT

namespace UpBox.Protocol.Tests;

/// <summary>
/// Waits for what has to come, however long a busy PC takes for it (#494). The limit only ends a test that hangs. It
/// says nothing about the library: on one busy core a connection to the simulator took 23 s.
/// </summary>
internal static class Waiting
{
    public const int LimitMs = 120000;

    /// <param name="condition">Something that stays true. What is true for a moment only can be missed.</param>
    public static void Until(Func<bool> condition, Func<string?>? state = null)
    {
        if (!SpinWait.SpinUntil(condition, LimitMs)) Assert.Fail("not within " + LimitMs + " ms" + (state == null ? "" : ": " + state()));
    }

    /// <summary>A session like that of <see cref="BoxSession.ForSimulator"/>, which also waits that long for each answer.</summary>
    public static BoxSession Connected(Simulator simulator)
    {
        var session = new BoxSession(simulator.Address, null, () => [], Link.To, new(CommandMs: LimitMs, SlowCommandMs: LimitMs, QueueMs: LimitMs));
        foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) session.Add(poll);
        session.Connect();
        Until(() => session.Snapshot.IsConnected, () => session.Snapshot.Problem);
        return session;
    }
}
