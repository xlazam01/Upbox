// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;

namespace UpBox.ControlApp;

/// <summary>The texts of the page with the chart and of its CSV file. A part of <see cref="Texts"/> in a file of its own.</summary>
public static class ChartTexts
{
    public const string Page = "Chart";
    public const string Save = "Save as CSV";
    public const string FileType = "CSV table";
    public const string NotConnected = "The box is not connected.";
    public const string ConnectedAgain = "Connected again. The box may have restarted.";

    public const string Current = "Current";
    public const string Temperature = "Temperature";
    public const string Level = "Level";

    public const string Input = "Input";
    public const string Air = "Air";
    public const string DewPoint = "Dew point";
    public const string Inside = "Inside the box";
    public const string Processor = "Processor";
    public const string Fan = "Fan";

    // the file
    public const string TimeColumn = "Time";
    public const string NoteColumn = "Note";

    public static string Probe(int number) => "Dew Probe " + number.ToString(CultureInfo.InvariantCulture);

    /// <param name="key">Of the setting with the name.</param>
    /// <param name="name">From the user, null or empty for none.</param>
    public static string Named(string key, string? name)
    {
        string title = SettingTexts.Group(key).Title;
        return string.IsNullOrEmpty(name) ? title : title.Split(" (")[0] + " (" + name + ")";
    }

    public static string At(DateTimeOffset time) => "At " + time.ToLocalTime().ToString("HH:mm:ss", CultureInfo.InvariantCulture);

    public static string SaveFailed(string file) => "The table could not be saved as " + file +
        ". Close the file if another program has it open, choose another folder, or check that the disk is not full.";

    public static string OfNote(RowNote note) => note switch
    {
        RowNote.NotConnected => "not connected",
        RowNote.ConnectedAgain => "connected again, the box may have restarted",
        RowNote.NotRecorded => "not recorded",
        _ => "",
    };
}
