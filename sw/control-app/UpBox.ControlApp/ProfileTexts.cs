// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The texts of the page with the Rig Profiles. A part of <see cref="Texts"/> in a file of its own.</summary>
public static class ProfileTexts
{
    public const string Page = "Rig Profiles";
    public const string Introduction = "A Rig Profile holds all settings of one rig in a file. Nothing on this page changes the box.";
    public const string Folder = "Folder";
    public const string ChooseFolder = "Choose folder";
    public const string ShowFolder = "Show folder";
    public const string List = "Rig Profiles in the folder";
    public const string Reading = "Reading the folder.";
    public const string Empty = "There is no Rig Profile in this folder yet. Connect to your box and choose \"" + SaveNew + "\".";
    public const string NothingSelected = "Select a Rig Profile to see it.";
    public const string Damaged = "This file cannot be used";
    public const string DamagedHint = "Nothing was changed in it. Correct it in a text editor or delete it, then choose \"" + Texts.ReadAgain + "\".";

    public const string SaveNew = "Save box as new profile";
    public const string SaveOver = "Update from box";
    public const string SaveOverTip = "Puts the settings that the box runs with now into this file. It shows the changes first.";
    public const string Rename = "Rename";
    public const string Duplicate = "Duplicate";
    public const string Notes = "Notes";
    public const string SaveNotes = "Save notes";
    public const string CompareWith = "Compare with";
    public const string Compare = "Compare";
    public const string TheBox = "the box";

    public const string Name = "Name of the Rig Profile";
    public const string NameTitleNew = "Name of the new Rig Profile, for example of the telescope";
    public const string NameTitleRename = "New name. The file is renamed too";
    public const string NameTitleDuplicate = "Name of the copy";
    public const string Ok = "OK";
    public const string BadName = "Use 1 to 24 plain ASCII characters without , # : and |.";

    public const string Close = "Close";
    public const string InFile = "In the file";
    public const string InBox = "In the box";
    public const string EmptyValue = "(empty)";
    public const string NotThere = "not there";
    public const string Same = "No setting differs.";
    public const string AlreadySaved = "The file already has the settings of the box. It was left as it is.";
    public const string SettingsKeepChanging = "The settings changed while they were read. Try again.";
    public const string BoxGone = "The box was disconnected or changed meanwhile.";
    public const string SafeMode = "The box is in safe mode and does not run with your settings. See the page " + StatusTexts.Page + ".";

    public const string NeedsBox = "Connect to a box to save its settings or to compare with them.";
    public const string NoneLoaded = "No Rig Profile was loaded into this box yet.";
    public const string NotInFirmware = "The firmware of this box does not tell which Rig Profile it runs.";
    public const string NoFolderDialog = "The folder could not be chosen.";
    public const string CannotShowFolder = "The folder could not be shown.";
    public const string FolderWithoutPath = "This place cannot be used, because it has no path on this computer.";
    public const string TooLarge = "It is too large for a Rig Profile.";

    public static string Revision(int revision) => "Revision " + revision.ToString(CultureInfo.InvariantCulture);

    public static string Active(ActiveProfile active) => active.Name == null ? NoneLoaded
        : "The box runs with " + active.Name + ", revision " + active.Revision?.ToString(CultureInfo.InvariantCulture) + "." +
          (active.IsModified ? " Its settings were changed since it was loaded." : "");

    public static string CannotAskActive(string why) => "The box did not tell its Rig Profile. " + why;

    public static string CannotReadFolder(string why) => "The folder cannot be read. " + why;

    public static string Failed(string why) => "Not done. " + why;

    public static string NameTaken(string fileName) => "There is already a file " + fileName + ". Choose another name.";

    public static string ChangedMeanwhile(string fileName) => "Another program has changed " + fileName + ". It was read again. Check it and try again.";

    public static string Saved(string name, int revision, string fileName) => "Saved " + name + ", revision " + revision.ToString(CultureInfo.InvariantCulture) + ", as " + fileName + ".";

    public static string Renamed(string name, string fileName) => "The Rig Profile is now " + name + ", in " + fileName + ".";

    public static string NotesSaved(string name) => "Saved the notes of " + name + ".";

    public static string ComparisonTitle(string left, string right) => left + " and " + right;

    public static string UpdateTitle(string name) => "Changes to the file of " + name;

    public static string Differences(int count) => count switch
    {
        0 => Same, 1 => "1 setting differs.", _ => count.ToString(CultureInfo.InvariantCulture) + " settings differ.",
    };

    public static string Added(int count) => count switch
    {
        0 => "", 1 => " 1 setting that the file left out is added.",
        _ => " " + count.ToString(CultureInfo.InvariantCulture) + " settings that the file left out are added.",
    };

    public static string SaveRevision(int revision) => "Save revision " + revision.ToString(CultureInfo.InvariantCulture);

    public static string Default(string value) => value + " (default, not in the file)";
}
