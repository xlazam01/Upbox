// SPDX-License-Identifier: GPL-3.0-or-later

using CommunityToolkit.Mvvm.ComponentModel;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>One file in the list of Rig Profiles, and the notes as the user edits them.</summary>
public sealed partial class ProfileEntry : ObservableObject
{
    public ProfileEntry(ProfileFile file)
    {
        File = file;
        Notes = SavedNotes;
    }

    public ProfileFile File { get; }

    public RigProfile? Profile => File.Profile;

    public bool IsDamaged => Profile == null;

    /// <summary>The name of the file for a damaged one.</summary>
    public string Name => Profile?.Name ?? File.FileName;

    /// <summary>Below the name in the list.</summary>
    public string Detail => Profile == null ? ProfileTexts.Damaged : ProfileTexts.Revision(Profile.Revision);

    /// <summary>What a screen reader says for the item of the list.</summary>
    public string SpokenName => Name + ", " + Detail;

    public string FileName => File.FileName;

    public string Problem => File.Problem;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsNotesChanged))]
    public partial string Notes { get; set; }

    public bool IsNotesChanged => Profile != null && PlainNotes != SavedNotes;

    /// <summary>With the line ends of the file format, whatever was pasted.</summary>
    internal string PlainNotes => Plain(Notes ?? "");

    internal void ForgetNotes() => Notes = SavedNotes;

    private string SavedNotes => Plain(Profile?.Notes ?? "");

    private static string Plain(string text) => text.Replace("\r\n", "\n").Replace('\r', '\n');
}

/// <summary>What to compare the selected profile with.</summary>
/// <param name="Entry">Null for the box.</param>
public sealed record ProfileOther(string Name, ProfileEntry? Entry)
{
    public override string ToString() => Name;
}

/// <summary>One setting that differs.</summary>
/// <param name="Group">The part of the box that it belongs to.</param>
public sealed record ProfileRow(string Key, string Group, string Name, string Left, string Right);

/// <summary>The table with the settings that differ between two profiles.</summary>
/// <param name="Update">What to write into the file after a yes of the user. Null if this is not about the file.</param>
/// <param name="Load">What to load into the box after a yes of the user. Null if this is not about the box.</param>
/// <param name="Missing">The settings that the file leaves out, in words. Empty for none.</param>
/// <param name="Unknown">The settings that the box does not have, in words. Empty for none.</param>
public sealed record ProfileComparison(string Title, string LeftTitle, string RightTitle, string Summary, IReadOnlyList<ProfileRow> Rows, RigProfile? Update = null,
    ProfileLoadPlan? Load = null, string Missing = "", string Unknown = "")
{
    public bool HasRows => Rows.Count > 0;

    public bool IsUpdate => Update != null;

    public string SaveText => Update == null ? "" : ProfileTexts.SaveRevision(Update.Revision);

    public bool IsLoad => Load != null;

    public string LoadText => Load == null ? "" : ProfileTexts.LoadRevision(Load.Profile.Revision, Unknown != "");

    public string CloseText => IsUpdate || IsLoad ? Texts.Cancel : ProfileTexts.Close;

    /// <param name="known">The settings of the box, or null without one. Then no default is known.</param>
    public static IReadOnlyList<ProfileRow> RowsOf(RigProfile left, RigProfile right, IReadOnlyList<SettingInfo>? known) =>
        [.. left.DifferencesTo(right, known)
            .OrderBy(d => SettingTexts.Group(d.Key).Order).ThenBy(d => SettingTexts.Order(d.Key)).ThenBy(d => d.Key, StringComparer.Ordinal)
            .Select(d => new ProfileRow(d.Key, SettingTexts.Group(d.Key).Title, SettingTexts.Find(d.Key)?.Name ?? d.Key, Cell(left, d.Key, d.Before), Cell(right, d.Key, d.After)))];

    private static string Cell(RigProfile profile, string key, string? value)
    {
        if (value == null) return ProfileTexts.NotThere;
        string shown = SettingTexts.Show(key, value);
        return profile.Settings.ContainsKey(key) ? shown : ProfileTexts.Default(shown);
    }
}
