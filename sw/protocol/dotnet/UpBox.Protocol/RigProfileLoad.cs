// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

/// <summary>What became of the load of a Rig Profile. The box takes the whole profile or keeps the one it had.</summary>
/// <param name="Outcome">
/// Done: the box runs with the profile and has stored it. Refused and NotSent: it keeps the one it had. Unknown: the end
/// of the load was sent, but no answer came. Then it has the old one or the whole new one, and
/// <see cref="BoxQueries.ReadActiveProfileAsync"/> tells which.
/// </param>
/// <param name="KeyAtFault">The setting to correct, null if it is not about one.</param>
/// <param name="Message">What went wrong, as a sentence for the user. Empty for a load that is done.</param>
public sealed record RigProfileLoad(CommandOutcome Outcome, int ErrorCode, string? KeyAtFault, string Message)
{
    public bool IsDone => Outcome == CommandOutcome.Done;
}

public static class RigProfileLoading
{
    internal const int Refused = 20;

    /// <summary>
    /// Loads a profile completely or not at all (PROTOCOL section 4). Settings that the box does not know are left out:
    /// ask the user before, see <see cref="RigProfile.Check"/>. While it runs, the box puts every changed setting into
    /// the load, so let no other command that changes one come in between.
    /// </summary>
    /// <param name="known">The settings of this box, from <see cref="BoxSettings.ListAsync"/>.</param>
    public static async Task<RigProfileLoad> LoadProfileAsync(this BoxSession session, RigProfile profile, IReadOnlyList<SettingInfo> known)
    {
        if (WhyNotLoadable(profile, known) is { } not) return not;

        // Everything after the :54 is sent only while the box is the one identified before it. A restart ends the load,
        // and a setting would then change the running ones. The :54 itself needs nothing from before.
        CommandResult result;
        int identification;
        do
        {
            identification = session.Identification;
            result = await session.ExecuteAsync(Begin(profile), null, identification).ConfigureAwait(false);
        }
        while (result.Outcome == CommandOutcome.NotSent && session.Identification != identification);

        if (result.Outcome == CommandOutcome.Unknown) return await EndAsync(NotLoaded(result, null)).ConfigureAwait(false);
        if (!result.IsDone) return NotLoaded(result, null);

        foreach (SettingInfo setting in SettingsOf(profile, known))
        {
            result = await session.ExecuteAsync(Set(profile, setting), ":58#", identification).ConfigureAwait(false);
            if (!result.IsDone) return await EndAsync(NotLoaded(result, setting.Key)).ConfigureAwait(false);
        }

        result = await session.ExecuteAsync(Commit(profile, known), ":58#", identification).ConfigureAwait(false);
        return result.IsDone ? new(CommandOutcome.Done, 0, null, "") : await EndAsync(NotCommitted(result, result.Answer)).ConfigureAwait(false);

        // A load that stays open would swallow the next changed settings. A lost connection has closed it already.
        async Task<RigProfileLoad> EndAsync(RigProfileLoad load)
        {
            CommandResult closed = await session.DropProfileLoadAsync().ConfigureAwait(false);
            return closed.IsDone || !session.Snapshot.IsConnected ? load
                : load with { Message = load.Message + " The box may still wait for the rest of the profile. Disconnect and connect again before you change a setting." };
        }
    }

    // ---------------------------------------------------------------- the same for both ways to the box

    internal static RigProfileLoad? WhyNotLoadable(RigProfile profile, IReadOnlyList<SettingInfo> known)
    {
        RigProfileCheck check = profile.Check(known);
        return check.IsLoadable ? null : new(CommandOutcome.NotSent, 0, check.Problems[0].Key, string.Join(" ", check.Problems.Select(p => p.Message)));
    }

    /// <summary>Those to send. For the others the box has begun with the defaults.</summary>
    internal static IEnumerable<SettingInfo> SettingsOf(RigProfile profile, IReadOnlyList<SettingInfo> known) =>
        known.Where(s => s.Scope == SettingScope.RigProfile && profile.Settings.ContainsKey(s.Key));

    internal static string Begin(RigProfile profile) => ":54," + profile.Name + "," + profile.Revision.ToString(CultureInfo.InvariantCulture) + "#";

    internal static string Set(RigProfile profile, SettingInfo setting) => ":52," + setting.Key + "," + profile.Settings[setting.Key] + "#";

    internal static string Commit(RigProfile profile, IReadOnlyList<SettingInfo> known) => ":55," + profile.Crc(known) + "#";

    /// <summary>Before the end of the load. An answer that is missing here only means that the load was not finished.</summary>
    /// <param name="key">The setting that was sent, null for the begin.</param>
    internal static RigProfileLoad NotLoaded(CommandResult result, string? key)
    {
        if (result.Outcome == CommandOutcome.Unknown) return new(CommandOutcome.NotSent, 0, null, "The box did not answer.");
        return key != null && result.ErrorCode is not (0 or BoxError.NotIdentified)
            ? new(result.Outcome, result.ErrorCode, key, key + ": " + result.Message) : new(result.Outcome, result.ErrorCode, null, result.Message);
    }

    /// <summary>At the end of the load.</summary>
    /// <param name="keyAtFault">What the box says to <c>:58</c>, or empty.</param>
    internal static RigProfileLoad NotCommitted(CommandResult result, string keyAtFault)
    {
        string? key = result.ErrorCode == Refused && keyAtFault != "" ? keyAtFault : null;
        return new(result.Outcome, result.ErrorCode, key, key != null ? key + ": this contradicts another setting of the profile."
            : result.ErrorCode == Refused ? "The box refused the settings without naming one. Perhaps it did not get them as they were sent. Try again." : result.Message);
    }
}
