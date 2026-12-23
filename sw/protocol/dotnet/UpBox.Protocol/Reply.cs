// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

public enum ReplyKind
{
    /// <summary>The result of a query, possibly empty.</summary>
    Value,

    /// <summary><c>OK#</c></summary>
    Ok,

    /// <summary><c>ERR,code#</c>: the box refused.</summary>
    Error,

    /// <summary>Nothing came in time. Whether the box carried the command out is not known.</summary>
    NoAnswer,

    /// <summary>Something came that is not an answer: noise, too long, or without its <c>#</c>.</summary>
    Garbage,
}

/// <summary>What came back for one command (PROTOCOL section 2). <see cref="Text"/> is without the <c>#</c>.</summary>
public sealed record Reply(ReplyKind Kind, string Text, int ErrorCode = 0)
{
    private const string ErrorPrefix = "ERR,";

    /// <summary>The box answered, even if it refused.</summary>
    public bool IsAnswer => Kind is ReplyKind.Value or ReplyKind.Ok or ReplyKind.Error;

    internal static Reply Parse(string text)
    {
        if (text == "OK") return new(ReplyKind.Ok, text);
        if (text.Any(c => c is < ' ' or > '~')) return new(ReplyKind.Garbage, text);
        if (!text.StartsWith(ErrorPrefix, StringComparison.Ordinal)) return new(ReplyKind.Value, text);
        return int.TryParse(text.Substring(ErrorPrefix.Length), NumberStyles.None, CultureInfo.InvariantCulture, out int code)
            ? new(ReplyKind.Error, text, code)
            : new(ReplyKind.Garbage, text);
    }
}
