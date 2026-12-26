// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>The readings every session keeps in its snapshot, for <see cref="BoxSnapshot.Get{T}"/>.</summary>
public static partial class Polls
{
    public static readonly Poll<BoxStatus> Status = new(":33#", BoxStatus.Parse);

    public static readonly Poll<Housekeeping> Housekeeping = new(":40#", Protocol.Housekeeping.Parse);

    public static readonly Poll<PowerOutputs> PowerOutputs = new(":60#", Protocol.PowerOutputs.Parse);
}

/// <summary>What came back for a question. <see cref="Value"/> is null exactly if <see cref="Result"/> is not done.</summary>
public sealed record Answer<T>(T? Value, CommandResult Result)
    where T : class
{
    internal static Answer<T> Of(CommandResult result, Func<string, T?> parse)
    {
        if (!result.IsDone) return new(null, result);
        return parse(result.Answer) is { } value ? new(value, result) : new(null, result with
        {
            Outcome = CommandOutcome.Unknown, Message = BoxError.NotUnderstood(result.Answer),
        });
    }
}

/// <summary>The sticky error of the box, which stays until it is cleared. 0 is none.</summary>
public sealed record StickyError(int Code)
{
    public string Text => Code == 0 ? "" : BoxError.Describe(Code);

    internal static StickyError? Parse(string answer)
    {
        var f = new Fields(answer, "E", 1);
        var error = new StickyError(f.Required(1));
        return f.IsValid ? error : null;
    }
}

/// <summary>Questions that are asked when needed instead of polled.</summary>
public static class BoxQueries
{
    /// <summary>The status now. The one in the snapshot can be a second old.</summary>
    public static async Task<Answer<BoxStatus>> ReadStatusAsync(this IBoxSession session) =>
        Answer<BoxStatus>.Of(await session.ExecuteAsync(Polls.Status.Command).ConfigureAwait(false), BoxStatus.Parse);

    /// <summary>The Power Outputs now. Those in the snapshot can be a second old, and are these ones afterwards.</summary>
    public static Task<Answer<PowerOutputs>> ReadPowerOutputsAsync(this BoxSession session) => session.ReadPowerOutputsAsync(null);

    /// <param name="identification">Reads only while <see cref="BoxSession.Identification"/> has still this value.</param>
    internal static async Task<Answer<PowerOutputs>> ReadPowerOutputsAsync(this BoxSession session, int? identification) =>
        Answer<PowerOutputs>.Of(await session.PollNowAsync(Polls.PowerOutputs, identification).ConfigureAwait(false), PowerOutputs.Parse);

    public static async Task<Answer<StickyError>> ReadStickyErrorAsync(this IBoxSession session) =>
        Answer<StickyError>.Of(await session.ExecuteAsync(":34#").ConfigureAwait(false), StickyError.Parse);

    public static Task<CommandResult> ClearStickyErrorAsync(this IBoxSession session) => session.ExecuteAsync(":34,0#");

    public static async Task<Answer<ResetInfo>> ReadResetInfoAsync(this IBoxSession session) =>
        Answer<ResetInfo>.Of(await session.ExecuteAsync(":46#").ConfigureAwait(false), ResetInfo.Parse);

    public static async Task<Answer<ActiveProfile>> ReadActiveProfileAsync(this IBoxSession session) =>
        Answer<ActiveProfile>.Of(await session.ExecuteAsync(":57#").ConfigureAwait(false), ActiveProfile.Parse);
}
