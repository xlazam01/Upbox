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

    /// <summary>
    /// A session like that of <see cref="BoxSession.ForSimulator"/>, which also waits that long for each answer. So a
    /// busy PC cannot turn an answer that comes late into one that is missing.
    /// </summary>
    /// <param name="address">Only <c>tcp://</c>: the link knows no other.</param>
    /// <param name="commandMs">Shorter for a test in which a command gets no answer.</param>
    /// <param name="slowCommandMs">The same for the commands that write the flash, such as <c>:55</c>.</param>
    public static BoxSession Session(string address, int commandMs = LimitMs, int slowCommandMs = LimitMs)
    {
        var session = new BoxSession(address, null, () => [], a => new BoundedLink(new TcpLink(a), LimitMs, LimitMs),
            new(CommandMs: commandMs, SlowCommandMs: slowCommandMs, QueueMs: LimitMs));
        foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) session.Add(poll);
        return session;
    }

    public static BoxSession Connected(Simulator simulator)
    {
        BoxSession session = Session(simulator.Address);
        session.Connect();
        Until(() => session.Snapshot.IsConnected, () => session.Snapshot.Problem);
        return session;
    }
}
