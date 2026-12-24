// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;

namespace UpBox.ControlApp;

/// <summary>The texts of the log page and of the report file.</summary>
public static class ReportTexts
{
    public const string Page = "Log";
    public const string Filter = "Filter";
    public const string FilterHint = "Show only lines with this text";
    public const string LogList = "Lines of the log";
    public const string NothingFound = "No line contains this text.";
    public const string Empty = "Nothing happened yet.";

    public const string Save = "Save report";
    public const string DialogTitle = "Save the report";
    public const string Purpose = "The report is one text file for a bug report, with the settings and the status of the box and this log.";

    /// <summary>On the page and in the file itself.</summary>
    public const string PersonalData =
        "It contains personal data, as far as the box could be read: the serial number of the box, the names you gave (to the box, its outputs, Dew Channels and motors, and to your rig), " +
        "and when you used the app. The log can also name other boxes that you connected. Read it before you publish it.";

    public const string Reading = "Reading the box.";

    public const string Title = "UpBox report";
    public const string IdentitySection = "Box";
    public const string ProfileSection = "Active Rig Profile";
    public const string StatusSection = "Status";
    public const string SettingSection = "Settings";
    public const string LogSection = "Log";
    public const string Connection = "Connection";
    public const string Capabilities = "Capabilities";
    public const string NoBox = "No box is connected.";
    public const string NotConnected = "Not read, because the box is not connected.";
    public const string NotAnswered = "Not read, because the box did not answer.";
    public const string SettingsAsStored = "The values in use, as the box writes them. docs/PROFILES.md of the UpBox project explains them.";

    public static string SavedBy(DateTime time, string version, string system) =>
        "Saved " + time.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture) + " by " + Texts.AppName + " " + version + " on " + system + ".";

    public static string RestNotRead(int count) => "The connection was lost. Not read: " + count + " more.";

    public static string LogLines(int count) => "The last lines, at most " + count + ".";

    public static string SavedAs(string file) => "Saved as " + file + ".";

    public static string SaveFailed(string file) => "The report could not be saved as " + file + ". Choose another folder, or check that the disk is not full.";

    public const string NoDialog = "The window to choose a file could not be opened.";
}
