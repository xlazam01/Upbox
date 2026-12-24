// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The last commands to the box with their answers, for the Control App. Polling is kept apart, or it would push out
/// everything else within minutes.
/// </summary>
internal sealed class TrafficLog
{
    /// <summary>Of polling, and again of everything else.</summary>
    public const int Capacity = 1000;

    private readonly Queue<(long, Traffic)> polls = new(), others = new(); // also the lock
    private long last;

    /// <summary>Called on the thread that talks to the box.</summary>
    public void Add(Traffic traffic)
    {
        lock (polls)
        {
            Queue<(long, Traffic)> queue = traffic.Source == TrafficSource.Poll ? polls : others;
            if (queue.Count == Capacity) queue.Dequeue();
            queue.Enqueue((++last, traffic));
        }
    }

    /// <summary>Those with a higher number, in their order. The first one ever has number 1.</summary>
    public IReadOnlyList<(long Number, Traffic Traffic)> After(long number)
    {
        lock (polls) return [.. polls.Concat(others).Where(t => t.Item1 > number).OrderBy(t => t.Item1)];
    }
}
