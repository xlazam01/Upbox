// SPDX-License-Identifier: MIT

using System.Collections.Concurrent;
using System.Globalization;

namespace UpBox.Protocol;

public enum SettingScope
{
    /// <summary>A scope of newer firmware.</summary>
    Unknown,
    RigProfile,
    Box,
}

public enum SettingType
{
    /// <summary>A type of newer firmware. Treat the value as text.</summary>
    Unknown,
    Integer,

    /// <summary>0 or 1.</summary>
    Switch,

    /// <summary>The limits are lengths.</summary>
    Text,
}

/// <summary>What the box says about one of its settings (<c>:53</c>).</summary>
/// <param name="Default">Empty for a text.</param>
public sealed record SettingInfo(string Key, SettingScope Scope, SettingType Type, int? Min, int? Max, string Default)
{
    internal static SettingInfo? Parse(string answer)
    {
        string[] f = answer.Split(',');
        if (f.Length < 6 || f[0] == "") return null;
        return new(f[0], f[1] switch { "P" => SettingScope.RigProfile, "B" => SettingScope.Box, _ => SettingScope.Unknown },
            f[2] switch { "i" => SettingType.Integer, "b" => SettingType.Switch, "t" => SettingType.Text, _ => SettingType.Unknown },
            Number(f[3]), Number(f[4]), f[5]);

        static int? Number(string s) => int.TryParse(s, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n) ? n : null;
    }
}

/// <summary>What became of a changed setting.</summary>
/// <param name="KeyAtFault">
/// For a refused value the setting to correct, null otherwise. In a conflict it is the other setting.
/// </param>
/// <param name="Message">What went wrong, with the key, as a sentence for the user. Empty if it was accepted.</param>
public sealed record SettingResult(CommandOutcome Outcome, int ErrorCode, string? KeyAtFault, string Message)
{
    public bool IsDone => Outcome == CommandOutcome.Done;
}

/// <summary>
/// The settings of a box (PROTOCOL section 4). Which ones there are, and their limits, comes from the box: this
/// library knows no keys, so it also works with settings that are newer than itself.
/// </summary>
public sealed class BoxSettings(IBoxSession session)
{
    private sealed record Summary(int Count, int Schema)
    {
        public static Summary? Parse(string answer)
        {
            var f = new Fields(answer, "N", 2);
            var summary = new Summary(f.Required(1), f.Required(2));
            return f.IsValid && summary.Count >= 0 ? summary : null;
        }
    }

    private const int BadValue = 7, Conflict = 22, MaxFailures = 3;

    private ((string Model, string Firmware, Summary)? Firmware, SettingInfo?[] Settings) begun; // a list with gaps; one call of ListAsync at a time

    // The list is the same for every box with the same firmware, and reading it takes about a hundred commands.
    private static readonly ConcurrentDictionary<(string Model, string Firmware, Summary), IReadOnlyList<SettingInfo>> Known = new();

    /// <summary>All settings in ascending order of their keys, read once per firmware version while the program runs.</summary>
    /// <param name="each">
    /// Called for each setting that the box has described, with how many there are, also if the list then fails. The box is
    /// asked for the next one when the task ends. Not called if the list was known.
    /// </param>
    public async Task<Answer<IReadOnlyList<SettingInfo>>> ListAsync(Func<SettingInfo, int, Task>? each = null)
    {
        BoxIdentity? box = session.Snapshot.Identity;
        Answer<Summary> summary = Answer<Summary>.Of(await session.ExecuteAsync(":50#").ConfigureAwait(false), Summary.Parse);
        if (summary.Value == null || box == null) return new(null, summary.Result);

        var firmware = (box.Model, box.Firmware, summary.Value);
        if (!Known.TryGetValue(firmware, out IReadOnlyList<SettingInfo>? list))
        {
            // What came before a missed answer is kept, so that the next call asks only for the rest.
            if (begun.Firmware != firmware) begun = (firmware, new SettingInfo?[summary.Value.Count]);
            SettingInfo?[] settings = begun.Settings;
            CommandResult? failure = null;
            int failuresInRow = 0;
            for (int i = 0; i < settings.Length; i++)
            {
                if (settings[i] == null)
                {
                    CommandResult line = await session.ExecuteAsync(":53," + i.ToString(CultureInfo.InvariantCulture) + "#").ConfigureAwait(false);
                    Answer<SettingInfo> answer = Answer<SettingInfo>.Of(line, SettingInfo.Parse);
                    if (answer.Value == null)
                    {
                        failure ??= answer.Result;
                        if (++failuresInRow == MaxFailures || answer.Result.IsConnectionLost) return new(null, failure);
                        continue;
                    }

                    failuresInRow = 0;
                    settings[i] = answer.Value;
                }

                if (each != null) await each(settings[i]!, settings.Length).ConfigureAwait(false);
            }

            if (failure != null) return new(null, failure);

            // one list must not be put together from two firmware versions
            if (session.Snapshot.Identity != box)
            {
                begun = default;
                return new(null, new(CommandOutcome.NotSent, "", 0, "The box was replaced or updated meanwhile. Read the settings again."));
            }

            Known[firmware] = list = Array.AsReadOnly(settings)!;
            begun = default;
        }

        return new(list, summary.Result);
    }

    /// <summary>The running value, as the box writes it.</summary>
    public async Task<Answer<string>> GetAsync(string key)
    {
        if (WhyNotText(key) is { } why) return new(null, new(CommandOutcome.NotSent, "", 0, key + ": " + why));
        CommandResult result = await session.ExecuteAsync(":51," + key + "#").ConfigureAwait(false);
        return new(result.IsDone ? result.Answer : null, result.IsDone ? result : result with { Message = key + ": " + result.Message });
    }

    /// <summary>
    /// Changes the running value at once. It is lost when the box loses power, unless the user saves it (HS-11).
    /// </summary>
    public async Task<SettingResult> SetAsync(string key, string value)
    {
        if ((WhyNotText(key) ?? WhyNotText(value)) is { } why) return new(CommandOutcome.NotSent, 0, key, key + ": " + why);
        return await session.SetSettingAsync(key, value).ConfigureAwait(false);
    }

    internal static async Task<SettingResult> SetAsync(BoxSession session, string key, string value)
    {
        // The box remembers the key at fault only until the next change, so the question goes with the command.
        CommandResult result = await session.ExecuteAsync(":52," + key + "," + value + "#", ":58#").ConfigureAwait(false);
        if (result.IsDone) return new(result.Outcome, 0, null, "");

        string? fault = result.ErrorCode is not (BadValue or Conflict) ? null : result.Answer == "" ? key : result.Answer;
        string message = key + ": " + result.Message + (fault == null || fault == key ? "" : " It is " + fault + ".");
        return new(result.Outcome, result.ErrorCode, fault, message);
    }

    internal static string? WhyNotText(string text) =>
        text.Any(c => c is < ' ' or > '~' or ',' or '#' or ':' or '|') ? "Only plain ASCII characters without , # : | are possible." : null;
}
