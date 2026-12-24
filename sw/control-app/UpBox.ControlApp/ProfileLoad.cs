// SPDX-License-Identifier: GPL-3.0-or-later

using System.Text.RegularExpressions;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>What a load would do, as the user saw it before the yes.</summary>
/// <param name="Known">The settings of the box.</param>
/// <param name="BoxCrc">Of the settings in the table. Null for firmware that does not tell it.</param>
/// <param name="Motors">Those whose position cannot be trusted after the load, as the start of their keys: <c>mot.1.</c></param>
public sealed partial record ProfileLoadPlan(RigProfile Profile, IReadOnlyList<SettingInfo> Known, string? BoxCrc, IReadOnlyList<string> Motors)
{
    // FW-54: the role, scaling, direction, travel and home settings of a motor
    private static readonly string[] AxisSettings =
        ["role", "usteps", "step_size", "cdeg_per_rev", "steps_per_rev", "reverse", "max", "home", "home_dir", "home_pos"];

    /// <summary>
    /// The connected motors that the user must home or sync after a load: those that the box did not have before, and
    /// those that the firmware does not trust because the load changes their axis (FW-54).
    /// </summary>
    /// <param name="box">All settings that run in the box before the load.</param>
    public static IReadOnlyList<string> MotorsToHome(RigProfile box, RigProfile file, IReadOnlyList<SettingInfo> known)
    {
        Dictionary<string, string> after = known.Where(s => s.Scope == SettingScope.RigProfile)
            .ToDictionary(s => s.Key, s => file.Settings.GetValueOrDefault(s.Key, s.Default));
        HashSet<string> changed = [.. after.Where(s => box.Settings.GetValueOrDefault(s.Key) != s.Value).Select(s => s.Key)];
        return [.. after.Keys.Select(k => Fitted().Match(k)).Where(m => m.Success && after[m.Value] == "1").Select(m => m.Groups[1].Value)
            .Where(motor => changed.Contains(motor + "fitted") || AxisSettings.Any(s => changed.Contains(motor + s)))];
    }

    /// <summary>For the user, without those that are not connected with this profile.</summary>
    public IReadOnlyList<string> NamesOf(IEnumerable<string> motors) =>
        [.. motors.Where(m => Profile.Settings.GetValueOrDefault(m + "fitted") == "1").Order(StringComparer.Ordinal)
            .Select(m => ProfileTexts.Motor(SettingTexts.Group(m + "name").Title, Profile.Settings.GetValueOrDefault(m + "name", "")))];

    [GeneratedRegex(@"^(mot\.\d+\.)fitted$")]
    private static partial Regex Fitted();
}
