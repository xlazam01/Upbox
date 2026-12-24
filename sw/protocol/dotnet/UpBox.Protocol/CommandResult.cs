// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum CommandOutcome
{
    /// <summary>The box answered <c>OK</c> or gave a value. A move has started, not finished.</summary>
    Done,

    /// <summary>The box refused; <see cref="CommandResult.ErrorCode"/> says why.</summary>
    Refused,

    /// <summary>The command did not leave this PC.</summary>
    NotSent,

    /// <summary>It was sent, but no answer came. The state is read again; the command is not repeated (HS-07).</summary>
    Unknown,
}

/// <param name="Answer">The answer of the box without its <c>#</c>, empty if there is none.</param>
/// <param name="Message">What went wrong, as a sentence for the user. Empty for <see cref="CommandOutcome.Done"/>.</param>
public sealed record CommandResult(CommandOutcome Outcome, string Answer, int ErrorCode, string Message)
{
    public bool IsDone => Outcome == CommandOutcome.Done;

    /// <summary>
    /// There was no connection for the command, or it broke before the answer. It stays so when the box is back, so ask
    /// this and not the snapshot.
    /// </summary>
    public bool IsConnectionLost { get; init; }
}
