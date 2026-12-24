// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>One reading of the box. It has no value if the box refused it, for example without a sensor.</summary>
/// <param name="ErrorCode">Why there is no value, or 0.</param>
/// <param name="Time">When the box gave this answer.</param>
public abstract record Reading(int ErrorCode, DateTimeOffset Time)
{
    /// <summary>What the box answered, without its <c>#</c>, to hand it on to another program.</summary>
    public string Answer { get; init; } = "";
}

/// <inheritdoc cref="Reading"/>
public sealed record Reading<T>(T? Value, int ErrorCode, DateTimeOffset Time) : Reading(ErrorCode, Time)
    where T : class;

/// <summary>A query that a session repeats once a second, and four times a second while something moves (HS-05).</summary>
public abstract class Poll
{
    private protected Poll(string command) => Command = command;

    public string Command { get; }

    internal abstract bool Understands(string answer);

    internal abstract Reading Read(Reply answer, DateTimeOffset time);

    internal abstract bool IsMoving(Reading reading);
}

/// <param name="parse">Turns the answer into a record with value equality, or null if it is not one.</param>
/// <param name="moving">Whether a reading shows a part in motion.</param>
public sealed class Poll<T>(string command, Func<string, T?> parse, Func<T, bool>? moving = null) : Poll(command)
    where T : class
{
    internal override bool Understands(string answer) => parse(answer) != null;

    internal override Reading Read(Reply answer, DateTimeOffset time) =>
        new Reading<T>(answer.Kind == ReplyKind.Value ? parse(answer.Text) : null, answer.ErrorCode, time) { Answer = answer.Text };

    internal override bool IsMoving(Reading reading) => moving != null && ((Reading<T>)reading).Value is { } value && moving(value);
}
