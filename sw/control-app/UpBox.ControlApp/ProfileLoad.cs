// SPDX-License-Identifier: GPL-3.0-or-later

using System.Text.RegularExpressions;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>What a load would do, as the user saw it before the yes.</summary>
/// <param name="Known">The settings of the box.</param>
/// <param name="Before">What the box said about its profile before the load. Null for firmware that does not tell it.</param>
/// <param name="Motors">Those whose position cannot be trusted after the load, as the start of their keys: <c>mot.1.</c></param>
public sealed partial record ProfileLoadPlan(RigProfile Profile, IReadOnlyList<SettingInfo> Known, ActiveProfile? Before, IReadOnlyList<string> Motors)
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

    /// <summary>
    /// Whether the box took the profile when the end of the load had no answer. The name and revision tell, whatever was
    /// changed since. Only if the box had them before too, the settings must.
    /// </summary>
    /// <returns>Null if it cannot be told.</returns>
    public bool? IsTaken(ActiveProfile now)
    {
        if (!IsOfProfile(now)) return false;
        if (Before == null || !IsOfProfile(Before)) return true;
        string crc = Profile.Crc(Known);
        if (now.Crc == crc && !now.IsModified && (now.IsSaved || Before.Crc != crc)) return true;
        return now.Crc == Before.Crc ? false : null;
    }

    /// <summary>The box runs with exactly this profile and has stored it.</summary>
    public static bool IsActive(ActiveProfile now, RigProfile profile, IReadOnlyList<SettingInfo> known) =>
        now is { IsModified: false, IsSaved: true } && now.Name == profile.Name && now.Revision == profile.Revision && now.Crc == profile.Crc(known);

    private bool IsOfProfile(ActiveProfile active) => active.Name == Profile.Name && active.Revision == Profile.Revision;

    /// <summary>For the user, without those that are not connected with this profile.</summary>
    public IReadOnlyList<string> NamesOf(IEnumerable<string> motors) =>
        [.. motors.Where(m => Profile.Settings.GetValueOrDefault(m + "fitted") == "1").Order(StringComparer.Ordinal)
            .Select(m => ProfileTexts.Motor(SettingTexts.Group(m + "name").Title, Profile.Settings.GetValueOrDefault(m + "name", "")))];

    [GeneratedRegex(@"^(mot\.\d+\.)fitted$")]
    private static partial Regex Fitted();
}
