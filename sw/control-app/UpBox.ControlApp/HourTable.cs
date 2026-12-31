// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using System.Text;

namespace UpBox.ControlApp;

/// <summary>The last hour as a CSV file (#380).</summary>
public static class HourTable
{
    /// <summary>A byte order mark, without which Excel does not read °C.</summary>
    public static readonly Encoding Encoding = new UTF8Encoding(encoderShouldEmitUTF8Identifier: true);

    /// <param name="culture">A spreadsheet program opens the file at once if its separators are those of the computer.</param>
    public static string Write(LastHour hour, IReadOnlyList<ChartLine> lines, CultureInfo culture)
    {
        // a language can have another sign for minus, which Excel takes for a text
        var numbers = new NumberFormatInfo { NumberDecimalSeparator = culture.NumberFormat.NumberDecimalSeparator };
        string separator = culture.TextInfo.ListSeparator.Trim();
        if (separator == "" || separator == numbers.NumberDecimalSeparator) separator = ";";

        var text = new StringBuilder();
        AddRow([ChartTexts.TimeColumn, .. lines.Select(l => l.Title + " [" + l.Group.Unit + "]"), ChartTexts.NoteColumn]);
        for (int row = 0; row < hour.Count; row++)
        {
            AddRow([
                hour.TimeOf(row).ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture),
                .. lines.Select(l => hour.Get(row, l.Column) is var value && float.IsNaN(value) ? "" : value.ToString(l.Group.FileFormat, numbers)),
                ChartTexts.OfNote(hour.NoteOf(row)),
            ]);
        }

        return text.ToString();

        void AddRow(IEnumerable<string> cells) => text.AppendJoin(separator, cells.Select(Cell)).Append("\r\n");

        string Cell(string value) => value.Contains(separator, StringComparison.Ordinal) || value.Contains('"') ? "\"" + value.Replace("\"", "\"\"") + "\"" : value;
    }
}
