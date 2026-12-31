// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>What is visible on every page: the box, its connection, 12 V, Stop all motion, the theme and the pages.</summary>
public sealed partial class ShellViewModel : ObservableObject
{
    private readonly BoxConnection connection;
    private readonly Preferences preferences;
    private readonly Action<Theme> applyTheme;
    private readonly SettingsViewModel[] settings;
    private readonly StatusViewModel status;
    private readonly ConsoleViewModel console;
    private readonly UpdateViewModel update;
    private readonly ObservableCollection<Page> pages;
    private BoxTarget? shown;
    private int stops; // how often Stop all motion was pressed
    private string offer = ""; // the last notice in the row: any other one comes before it

    /// <param name="profileFolder">The folder for Rig Profiles until the user chooses another one.</param>
    public ShellViewModel(BoxConnection connection, Log log, Preferences preferences, Action<Theme> applyTheme, Desktop desktop, string profileFolder,
        IFlasher flasher, UpdateTiming? updateTiming = null)
    {
        this.connection = connection;
        this.preferences = preferences;
        this.applyTheme = applyTheme;
        Boxes = new(connection, preferences);
        settings = [SettingsViewModel.ForRigProfile(connection), SettingsViewModel.ForBox(connection)];
        status = new(connection);
        console = new(connection);
        update = new(connection, log, preferences, flasher, desktop.AskForFirmware, updateTiming ?? UpdateTiming.Usual);
        pages = [Boxes, new PowerViewModel(connection), new DewViewModel(connection), new ChartViewModel(connection, log, desktop.AskForFile), .. settings, new ProfilesViewModel(connection, log, preferences, desktop, profileFolder), status, update, new LogViewModel(connection, log, desktop.AskForFile)];
        IsAdvanced = preferences.Advanced;
        SelectedPage = Boxes;
        Theme = preferences.Theme;
        applyTheme(Theme);
        connection.Changed += Refresh;
        update.Offered += isThere =>
        {
            if (Notice == offer) Notice = "";
            offer = isThere ? RecoveryTexts.Notice : "";
            if (Notice == "") Tell(offer, bad: false);
        };
        connection.Settings.Answered += key =>
        {
            if (key == SettingsReadout.BoxNameKey) KeepName();
        };
        Refresh();
    }

    public BoxesViewModel Boxes { get; }

    /// <summary>How far the settings are read, on every page.</summary>
    public SettingsReadout Settings => connection.Settings;

    public UpdateViewModel Update => update;

    /// <summary>Those for everyone, and with <see cref="IsAdvanced"/> also the console (#314).</summary>
    public IReadOnlyList<Page> Pages => pages;

    public IReadOnlyList<Theme> AllThemes { get; } = Enum.GetValues<Theme>();

    [ObservableProperty]
    public partial Page SelectedPage { get; set; }

    [ObservableProperty]
    public partial Theme Theme { get; set; }

    /// <summary>Shows also what most users never need (#317, Q67).</summary>
    [ObservableProperty]
    public partial bool IsAdvanced { get; set; }

    [ObservableProperty]
    public partial string BoxName { get; private set; } = Texts.UnnamedBox;

    [ObservableProperty]
    public partial string Connection { get; private set; } = "";

    /// <summary>A lost or failed connection, not one that is only starting.</summary>
    [ObservableProperty]
    public partial bool IsConnectionBad { get; private set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(StopAllCommand))]
    public partial bool IsConnected { get; private set; }

    /// <summary>Empty while the box does not tell.</summary>
    [ObservableProperty]
    public partial string Power { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsPowerMissing { get; private set; }

    /// <summary>The box would lose settings at power-off (#317, Q65).</summary>
    [ObservableProperty]
    public partial bool IsUnsaved { get; private set; }

    /// <summary>A message until it is dismissed or another box is chosen. Empty for none.</summary>
    [ObservableProperty]
    public partial string Notice { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsNoticeBad { get; private set; }

    public void Start(Options options)
    {
        if (options.Target != null) connection.Connect(options.Target);
        if (options.Problem != null) Tell(options.Problem, bad: true);
        if (options.Page == null) return;
        if (Pages.FirstOrDefault(p => p.Key.Equals(options.Page, StringComparison.OrdinalIgnoreCase)) is { } page) SelectedPage = page;
        else if (console.Key.Equals(options.Page, StringComparison.OrdinalIgnoreCase)) Tell(Texts.PageNeedsAdvanced(console.Title), bad: true);
        else Tell(Texts.UnknownPage(options.Page, Pages.Select(p => p.Key)), bad: true);
    }

    partial void OnSelectedPageChanged(Page oldValue, Page newValue)
    {
        oldValue?.Closed(); // null at the start
        newValue?.Opened(); // a list without a choice passes null
    }

    partial void OnIsAdvancedChanged(bool value)
    {
        foreach (SettingsViewModel page in settings) page.IsAdvanced = value;
        if (value) pages.Add(console);
        else
        {
            if (SelectedPage == console) SelectedPage = Boxes;
            pages.Remove(console);
        }

        if (preferences.Advanced == value) return;
        preferences.Advanced = value;
        preferences.Save();
    }

    partial void OnThemeChanged(Theme value)
    {
        if (preferences.Theme == value) return;
        applyTheme(value);
        preferences.Theme = value;
        preferences.Save();
    }

    private void Refresh()
    {
        BoxSnapshot? now = connection.Snapshot;
        if (shown != connection.Target)
        {
            shown = connection.Target;
            Tell(offer, bad: false);
        }

        IsConnected = now is { IsConnected: true };
        (Connection, IsConnectionBad) = Describe(now, connection.IsWanted);
        BoxName = Known(connection.Target) ?? Texts.UnnamedBox;

        BoxStatus? reported = IsConnected ? now!.Get(Polls.Status)?.Value : null;
        bool safeMode = reported != null && reported.Flags.HasFlag(BoxFlags.SafeMode); // the box cannot check for 12 V then
        bool power = reported != null && reported.Flags.HasFlag(BoxFlags.PowerPresent);
        Power = reported == null ? "" : power ? Texts.PowerOn : safeMode ? Texts.PowerUnknown : Texts.PowerOff;
        IsPowerMissing = reported != null && !power;
        IsUnsaved = reported != null && reported.Flags.HasFlag(BoxFlags.SettingsNotSaved);
    }

    private static (string Text, bool Bad) Describe(BoxSnapshot? now, bool wanted)
    {
        if (now == null) return (Texts.NoBoxChosen, false);
        if (now.IsConnected) return (Texts.ConnectedOn(now.Address, now.Driver), false);
        if (!wanted) return (now.Problem!, true);
        string text = now.Connection == ConnectionState.Reconnecting ? Texts.Lost : Texts.Connecting;
        return (now.Problem == null ? text : text + " " + now.Problem, now.Connection == ConnectionState.Reconnecting || now.Problem != null);
    }

    private string? Known(BoxTarget? target) =>
        target != null && preferences.BoxNames.GetValueOrDefault(target.Key) is { Length: > 0 } name ? name
        : target is { IsSimulator: true } ? Texts.Simulator : null;

    private void KeepName()
    {
        if (connection.Target is not { } target || Settings.Get(SettingsReadout.BoxNameKey) is not { } name || preferences.BoxNames.GetValueOrDefault(target.Key) == name) return;
        preferences.BoxNames[target.Key] = name;
        preferences.Save();
        Boxes.Refresh();
        Refresh();
    }

    /// <summary>It can be pressed again while an earlier one runs. The notice shows what became of the last one.</summary>
    [RelayCommand(CanExecute = nameof(IsConnected), AllowConcurrentExecutions = true)]
    private async Task StopAllAsync()
    {
        BoxTarget? target = connection.Target;
        int mine = ++stops;
        Tell(Texts.StopSending, bad: false);
        CommandResult result = await connection.ExecuteAsync(":30#");
        if (connection.Target != target || mine != stops) return;
        Tell(result switch
        {
            { IsDone: true } => Texts.StopAccepted,
            { ErrorCode: BoxError.UnknownCommand } => Texts.StopNotInFirmware,
            _ => Texts.StopFailed(result.Message),
        }, bad: !result.IsDone);
    }

    /// <summary>False while firmware is written; the user is then told why.</summary>
    public bool MayClose()
    {
        if (update.IsWriting) Tell(UpdateTexts.CannotClose, bad: true);
        return !update.IsWriting;
    }

    [RelayCommand]
    private void Dismiss()
    {
        if (Notice == offer) offer = "";
        Tell(offer, bad: false);
    }

    private void Tell(string text, bool bad) => (Notice, IsNoticeBad) = (text, bad);
}
