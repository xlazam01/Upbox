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
    private const int Refused = 20;

    /// <summary>
    /// Loads a profile completely or not at all (PROTOCOL section 4). Settings that the box does not know are left out:
    /// ask the user before, see <see cref="RigProfile.Check"/>. While it runs, the box puts every changed setting into
    /// the load, so let no other command that changes one come in between.
    /// </summary>
    /// <param name="known">The settings of this box, from <see cref="BoxSettings.ListAsync"/>.</param>
    public static async Task<RigProfileLoad> LoadProfileAsync(this BoxSession session, RigProfile profile, IReadOnlyList<SettingInfo> known)
    {
        RigProfileCheck check = profile.Check(known);
        if (!check.IsLoadable) return new(CommandOutcome.NotSent, 0, check.Problems[0].Key, string.Join(" ", check.Problems.Select(p => p.Message)));

        // Everything after the :54 is sent only while the box is the one identified before it. A restart ends the load,
        // and a setting would then change the running ones. The :54 itself needs nothing from before.
        CommandResult result;
        int identification;
        do
        {
            identification = session.Identification;
            result = await session.ExecuteAsync(":54," + profile.Name + "," + profile.Revision.ToString(CultureInfo.InvariantCulture) + "#", null, identification).ConfigureAwait(false);
        }
        while (result.Outcome == CommandOutcome.NotSent && session.Identification != identification);

        if (result.Outcome == CommandOutcome.Unknown) return await EndAsync(NotLoaded(result)).ConfigureAwait(false);
        if (!result.IsDone) return NotLoaded(result);

        foreach (SettingInfo setting in known.Where(s => s.Scope == SettingScope.RigProfile))
        {
            if (!profile.Settings.TryGetValue(setting.Key, out string? value)) continue; // the box has begun with the defaults
            result = await session.ExecuteAsync(":52," + setting.Key + "," + value + "#", ":58#", identification).ConfigureAwait(false);
            if (result.IsDone) continue;
            RigProfileLoad failed = NotLoaded(result);
            bool isAboutKey = result.ErrorCode is not (0 or BoxError.NotIdentified);
            return await EndAsync(isAboutKey ? failed with { KeyAtFault = setting.Key, Message = setting.Key + ": " + failed.Message } : failed).ConfigureAwait(false);
        }

        result = await session.ExecuteAsync(":55," + profile.Crc(known) + "#", ":58#", identification).ConfigureAwait(false);
        if (result.IsDone) return new(CommandOutcome.Done, 0, null, "");
        string? key = result.ErrorCode == Refused && result.Answer != "" ? result.Answer : null;
        return await EndAsync(new(result.Outcome, result.ErrorCode, key, key != null ? key + ": this contradicts another setting of the profile."
            : result.ErrorCode == Refused ? "The box refused the settings without naming one. Perhaps it did not get them as they were sent. Try again." : result.Message)).ConfigureAwait(false);

        // An answer that is missing here only means that the load was not finished.
        static RigProfileLoad NotLoaded(CommandResult result) => result.Outcome == CommandOutcome.Unknown
            ? new(CommandOutcome.NotSent, 0, null, "The box did not answer.")
            : new(result.Outcome, result.ErrorCode, null, result.Message);

        // A load that stays open would swallow the next changed settings. A lost connection has closed it already.
        async Task<RigProfileLoad> EndAsync(RigProfileLoad load)
        {
            CommandResult closed = await session.DropProfileLoadAsync().ConfigureAwait(false);
            return closed.IsDone || !session.Snapshot.IsConnected ? load
                : load with { Message = load.Message + " The box may still wait for the rest of the profile. Disconnect and connect again before you change a setting." };
        }
    }
}
