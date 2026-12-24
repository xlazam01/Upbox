// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.ObjectModel;
using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace UpBox.ControlApp;

/// <summary>Where the user wants a file.</summary>
/// <param name="Name">For the user: the path, or only the name in a place without one, such as a network folder on Linux.</param>
/// <param name="Open">Makes the file empty, to write it.</param>
public sealed record ChosenFile(string Name, Func<Task<Stream>> Open);

/// <summary>The log of the app with a filter, and the report file.</summary>
public sealed partial class LogViewModel : Page
{
    private readonly BoxConnection connection;
    private readonly Log log;
    private readonly Func<string, Task<ChosenFile?>> askForFile;
    private readonly Queue<string> all;

    /// <param name="askForFile">Gets a file name to propose and gives what the user chose, or null after a cancel.</param>
    public LogViewModel(BoxConnection connection, Log log, Func<string, Task<ChosenFile?>> askForFile)
        : base("log", ReportTexts.Page)
    {
        this.connection = connection;
        this.log = log;
        this.askForFile = askForFile;
        all = new(log.Lines);
        Lines = [.. all];
        Dispatcher ui = Dispatcher.UIThread;
        log.Written += line => ui.Post(() => Add(line));
    }

    [ObservableProperty]
    public partial string Filter { get; set; } = "";

    /// <summary>Those that contain <see cref="Filter"/>, the newest at the end.</summary>
    [ObservableProperty]
    public partial ObservableCollection<string> Lines { get; private set; }

    /// <summary>Why <see cref="Lines"/> is empty, if it is.</summary>
    public string EmptyText => all.Count == 0 ? ReportTexts.Empty : ReportTexts.NothingFound;

    /// <summary>What became of the report. Empty before the first one.</summary>
    [ObservableProperty]
    public partial string Result { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsResultBad { get; private set; }

    partial void OnFilterChanged(string value)
    {
        Lines = [.. all.Where(IsShown)];
        OnPropertyChanged(nameof(EmptyText));
    }

    private void Add(string line)
    {
        all.Enqueue(line);
        if (IsShown(line)) Lines.Add(line);
        if (all.Count > Log.MaxLines && IsShown(all.Dequeue())) Lines.RemoveAt(0);
        OnPropertyChanged(nameof(EmptyText));
    }

    private bool IsShown(string line) => line.Contains((Filter ?? "").Trim(), StringComparison.OrdinalIgnoreCase);

    [RelayCommand]
    private async Task SaveReportAsync()
    {
        (Result, IsResultBad) = ("", false);
        ChosenFile? file;
        try { file = await askForFile("UpBox-report-" + DateTime.Now.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture) + ".txt"); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or NotSupportedException)
        {
            Fail(ReportTexts.NoDialog, e); // a Linux desktop without one
            return;
        }

        if (file == null) return;
        Result = ReportTexts.Reading;
        string text = await Report.MakeAsync(connection, log);
        try
        {
            await using (var writer = new StreamWriter(await file.Open())) await writer.WriteAsync(text);
            Result = ReportTexts.SavedAs(file.Name);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or NotSupportedException)
        {
            Fail(ReportTexts.SaveFailed(file.Name), e);
        }
    }

    /// <summary>Without the path in the log, because it can have the name of the user and the log goes into the next report.</summary>
    private void Fail(string text, Exception e)
    {
        (Result, IsResultBad) = (text, true);
        log.Write("Report not saved: " + e.GetType().Name);
    }
}
