// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum TrafficSource
{
    /// <summary>A command of the client, or a question of this library on its behalf.</summary>
    Command,

    /// <summary>A repeated query, see <see cref="Poll"/>.</summary>
    Poll,

    /// <summary>Finding and identifying the box.</summary>
    Connection,
}

/// <summary>One command that went to the box, and what came back.</summary>
/// <param name="Time">When it was sent.</param>
/// <param name="Milliseconds">Until the answer was complete, or until the wait for it ended.</param>
public sealed record Traffic(DateTimeOffset Time, TrafficSource Source, string Command, Reply Reply, int Milliseconds)
{
    /// <summary>
    /// The box does not know its Host any more, or the port was opened again. The identification after it is then not one
    /// after a missed answer, which can also hide a restart.
    /// </summary>
    public bool IsAfterRestart => Reply.ErrorCode == BoxError.NotIdentified || (Source == TrafficSource.Connection && Command == ":25#");
}
