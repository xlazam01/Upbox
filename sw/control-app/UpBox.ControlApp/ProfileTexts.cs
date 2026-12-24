// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The texts of the page with the Rig Profiles. A part of <see cref="Texts"/> in a file of its own.</summary>
public static class ProfileTexts
{
    public const string Page = "Rig Profiles";
    public const string Introduction = "A Rig Profile holds all settings of one rig in a file. Only \"" + Load + "\" changes the box.";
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
    public const string Load = "Load into box";
    public const string LoadTip = "Makes the box run with this Rig Profile. It shows the changes first.";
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

    public const string AlreadyLoaded = "The box already runs with this Rig Profile. Nothing was loaded.";
    public const string LoadHint = "Loading switches nothing on or off and moves nothing. The states at power-up count from the next power-up.";
    public const string LoadUnsure = "The connection to the box ended in the last moment of the load. The box has either the Rig Profile it had or the whole new one. " +
        "This page tells which as soon as the box is connected again.";
    public const string LoadNotTold = "The box has either the Rig Profile it had or the whole new one. It did not tell which. This page asks again.";
    public const string CannotTell = "It cannot be told whether the box took the Rig Profile, because its settings were changed meanwhile. Choose \"" + Load + "\" to compare them.";
    public const string BoxChangedMeanwhile = "The settings of the box have changed since the table was made. Choose \"" + Load + "\" again to see the changes.";
    public const string Motors = "Home these motors or set their position before you use them. The box cannot know where they stand.";

    public const string NeedsBox = "Connect to a box to save its settings, to compare with them or to load a Rig Profile.";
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

    public static string LoadTitle(string name) => "What changes in the box when you load " + name;

    public static string LoadRevision(int revision, bool isWithoutSome) => "Load revision " + revision.ToString(CultureInfo.InvariantCulture) + (isWithoutSome ? " without the unknown settings" : "");

    public static string Loading(string name) => "Loading " + name + ". Leave the box connected.";

    public static string Loaded(string name, int revision) => "Loaded. The box runs with " + name + ", revision " + revision.ToString(CultureInfo.InvariantCulture) + ", and has stored it.";

    public const string ChangedSince = " A setting was changed since then.";

    public static string NotLoaded(string why) => ("Not loaded. The box keeps the Rig Profile it had. " + why).TrimEnd();

    public static string CannotLoad(IEnumerable<string> problems) => "This box cannot take the Rig Profile, so nothing was sent. Correct the file.\n" + string.Join("\n", problems);

    /// <param name="settings">One line for each part of the box.</param>
    public static string Missing(int count, IEnumerable<string> settings) => count == 0 ? "" :
        (count == 1 ? "1 setting is not in the file. It gets its default:\n" : count.ToString(CultureInfo.InvariantCulture) + " settings are not in the file. They get their defaults:\n") +
        string.Join("\n", settings);

    public static string Unknown(IReadOnlyList<string> keys) => keys.Count == 0 ? "" :
        "The firmware of this box does not know " + (keys.Count == 1 ? "this setting" : "these settings") + " of the file: " + string.Join(", ", keys) +
        ". You can load the Rig Profile without " + (keys.Count == 1 ? "it" : "them") + ", or cancel and update the firmware first.";

    public static string Motor(string channel, string name) => name == "" ? channel : channel + ": " + name;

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
