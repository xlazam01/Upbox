// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>Currents, temperatures and levels of the last hour (#380). <see cref="HourRecorder"/> collects them, also while this page is not open.</summary>
public sealed partial class ChartViewModel : Page
{
    private readonly BoxConnection connection;
    private readonly Log log;
    private readonly Func<string, Task<ChosenFile?>> askForFile;
    private readonly ChartLine[] all;
    private readonly Dictionary<string, string> names = []; // the last ones of this box, also after a disconnect
    private BoxTarget? of;
    private bool isOpen;
    private double? pointed; // the place and not the time, because the chart goes on under the mouse

    /// <param name="askForFile">See <see cref="LogViewModel"/>.</param>
    public ChartViewModel(BoxConnection connection, Log log, Func<string, Task<ChosenFile?>> askForFile)
        : base("chart", ChartTexts.Page)
    {
        (this.connection, this.log, this.askForFile) = (connection, log, askForFile);
        Recorder = new(connection);
        LastHour hour = Recorder.Hour;
        ChartGroup current = new(ChartTexts.Current, "A", "0.00", "0.000", hour) { Least = (0, 0.5) },
            temperature = new(ChartTexts.Temperature, "°C", "0.0", "0.0", hour) { LeastSpan = 5 },
            level = new(ChartTexts.Level, "%", "0", "0", hour) { Least = (0, 100) };
        Groups = [current, temperature, level];
        int[] channels = [.. Enumerable.Range(0, HourRecorder.MaxChannels)];
        all =
        [
            new(current, HourRecorder.Input, 0, ChartTexts.Input),
            .. channels.Select(i => new ChartLine(current, HourRecorder.Output + i, 1 + i, ChartTexts.Named(OutputKey(i), null), PowerTexts.CodeOf(i + 1))),
            new(temperature, HourRecorder.Air, 0, ChartTexts.Air),
            new(temperature, HourRecorder.DewPoint, 1, ChartTexts.DewPoint),
            .. channels.Select(i => new ChartLine(temperature, HourRecorder.Probe + i, 2 + i, ChartTexts.Probe(i + 1))),
            // much warmer than the others, which would become flat
            new(temperature, HourRecorder.Inside, 6, ChartTexts.Inside) { IsShown = false },
            new(temperature, HourRecorder.Mcu, 7, ChartTexts.Processor) { IsShown = false },
            // a channel has the colour of its probe
            .. channels.Select(i => new ChartLine(level, HourRecorder.DewLevel + i, 2 + i, ChartTexts.Named(DewKey(i), null))),
            new(level, HourRecorder.FanLevel, 0, ChartTexts.Fan),
        ];
        foreach (ChartGroup group in Groups) group.Pointing += Point;
        Recorder.Changed += Refresh;
        connection.Changed += Refresh;
        connection.Settings.Answered += key =>
        {
            if (key.EndsWith(".name", StringComparison.Ordinal)) Refresh();
        };
    }

    public HourRecorder Recorder { get; }

    public IReadOnlyList<ChartGroup> Groups { get; }

    /// <summary>Why there is no chart, or only an old one. Empty while there is a connection.</summary>
    [ObservableProperty]
    public partial string Message { get; private set; } = DewTexts.NeedsABox;

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SaveCommand))]
    public partial bool HasValues { get; private set; }

    /// <summary>For the values of the legend, while the mouse is on a chart. Otherwise empty.</summary>
    [ObservableProperty]
    public partial string Time { get; private set; } = "";

    /// <summary>A dashed upright line is in the charts.</summary>
    [ObservableProperty]
    public partial bool HasMark { get; private set; }

    /// <summary>What became of the file. Empty before the first one.</summary>
    [ObservableProperty]
    public partial string Result { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsResultBad { get; private set; }

    public override void Opened()
    {
        isOpen = true;
        Refresh();
    }

    public override void Closed() => (isOpen, pointed) = (false, null);

    private static string OutputKey(int i) => "po." + (i + 1).ToString(CultureInfo.InvariantCulture) + ".name";

    private static string DewKey(int i) => "dew." + (i + 1).ToString(CultureInfo.InvariantCulture) + ".name";

    private void Point(double? part)
    {
        pointed = part;
        ShowValues();
    }

    private void Refresh()
    {
        if (connection.Target is { } target && target != of)
        {
            of = target;
            names.Clear();
            (Result, IsResultBad, pointed) = ("", false, null);
        }

        if (!isOpen) return;
        LastHour hour = Recorder.Hour;
        HasValues = hour.Count > 0;
        BoxSnapshot? now = connection.Snapshot;
        Message = now is { IsConnected: true } ? HasValues ? "" : DewTexts.Waiting
            : HasValues ? StatusTexts.LastValues(now?.Connection == ConnectionState.Reconnecting ? StatusTexts.ConnectionLost : ChartTexts.NotConnected,
                hour.TimeOf(Latest(hour)).ToLocalTime().ToString("HH:mm:ss", CultureInfo.InvariantCulture))
            : now != null && connection.IsWanted ? DewTexts.Waiting : DewTexts.NeedsABox;
        ShowLines();
        bool hasMark = false;
        for (int row = 0; row < hour.Count && !hasMark; row++) hasMark = hour.NoteOf(row) == RowNote.ConnectedAgain;
        HasMark = hasMark;
        ShowValues();
    }

    /// <summary>The last row with values: a break is an empty one.</summary>
    private static int Latest(LastHour hour) => hour.NoteOf(hour.Count - 1) is RowNote.NotConnected or RowNote.NotRecorded && hour.Count > 1 ? hour.Count - 2 : hour.Count - 1;

    private void ShowLines()
    {
        for (int i = 0; i < HourRecorder.MaxChannels; i++)
        {
            Name(HourRecorder.Output + i, OutputKey(i));
            Name(HourRecorder.DewLevel + i, DewKey(i));
        }

        foreach (ChartGroup group in Groups)
        {
            ChartLine[] lines = [.. all.Where(l => l.Group == group && IsThere(l.Column))];
            if (lines.SequenceEqual(group.Lines)) continue;
            group.Lines = lines; // a new list is drawn from scratch
            connection.Settings.Prefer([.. Enumerable.Range(0, Recorder.Outputs).Select(OutputKey), .. Enumerable.Range(0, Recorder.DewChannels).Select(DewKey)]);
        }

        void Name(int column, string key)
        {
            if (connection.Settings.Last(key) is { } name) names[key] = name;
            all[column].Name = ChartTexts.Named(key, names.GetValueOrDefault(key));
        }
    }

    private bool IsThere(int column) => column switch
    {
        >= HourRecorder.Output and < HourRecorder.Air => column - HourRecorder.Output < Recorder.Outputs,
        >= HourRecorder.Probe and < HourRecorder.Inside => column - HourRecorder.Probe < Recorder.DewChannels,
        >= HourRecorder.DewLevel and < HourRecorder.FanLevel => column - HourRecorder.DewLevel < Recorder.DewChannels,
        HourRecorder.FanLevel => Recorder.HasFan,
        _ => true,
    };

    private void ShowValues()
    {
        LastHour hour = Recorder.Hour;
        DateTimeOffset? time = null;
        if (pointed is { } part && hour.Count > 0)
        {
            (long from, long to) = TimeChart.Range(hour);
            time = DateTimeOffset.FromUnixTimeSeconds(from + (long)Math.Round(part * (to - from)));
        }

        int row = hour.Count == 0 ? -1 : time is { } at ? hour.RowAt(at) : Latest(hour);
        Time = time is { } shown ? ChartTexts.At(shown) : "";
        foreach (ChartLine line in all) line.Show(row < 0 ? float.NaN : hour.Get(row, line.Column));
        foreach (ChartGroup group in Groups) group.Show(time);
    }

    [RelayCommand(CanExecute = nameof(HasValues))]
    private async Task SaveAsync()
    {
        (Result, IsResultBad) = ("", false);
        // before the question for the file, so that it is what the user sees now
        string table = HourTable.Write(Recorder.Hour, [.. Groups.SelectMany(g => g.Lines)], CultureInfo.CurrentCulture);
        ChosenFile? file;
        try { file = await askForFile("UpBox-chart-" + DateTime.Now.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture) + ".csv"); }
        catch (Exception e) // of the desktop, as in LogViewModel
        {
            Fail(ReportTexts.NoDialog, e);
            return;
        }

        if (file == null) return;
        try
        {
            await using (var writer = new StreamWriter(await file.Open(), HourTable.Encoding)) await writer.WriteAsync(table);
            Result = ReportTexts.SavedAs(file.Name);
        }
        catch (Exception e) { Fail(ChartTexts.SaveFailed(file.Name), e); }
    }

    /// <summary>Without the path in the log, as in <see cref="LogViewModel"/>.</summary>
    private void Fail(string text, Exception e)
    {
        (Result, IsResultBad) = (text, true);
        log.Write("Chart not saved: " + e.GetType().Name);
    }
}
