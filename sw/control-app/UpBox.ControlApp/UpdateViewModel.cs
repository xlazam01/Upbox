// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>A file to read.</summary>
public sealed record SourceFile(string Name, Func<Task<Stream>> Open);

/// <param name="Bootloader">For the box to appear as a bootloader. Windows can take a while with a new device.</param>
/// <param name="Back">For the new firmware to answer. After that the page goes on looking, but says so.</param>
/// <param name="Watch">For new firmware to run without a hang, after the page has said that the update is done.</param>
/// <param name="Pause">Between two looks.</param>
public sealed record UpdateTiming(TimeSpan Bootloader, TimeSpan Back, TimeSpan Watch, TimeSpan Pause)
{
    public static readonly UpdateTiming Usual = new(TimeSpan.FromSeconds(15), TimeSpan.FromSeconds(30), TimeSpan.FromSeconds(10), TimeSpan.FromMilliseconds(500));
}

/// <summary>
/// Updates the firmware of the connected box: check the file, ask, start the bootloader, write, and check what the box
/// says about itself afterwards (#302).
/// </summary>
public sealed partial class UpdateViewModel : Page
{
    /// <param name="Target">Its key is the serial number of the box.</param>
    /// <param name="Before">The firmware version.</param>
    /// <param name="IsThroughDriver">The box was connected through the ASCOM driver, which others may want to use again.</param>
    private sealed record Job(BoxTarget Target, string Before, byte[] Firmware, bool IsThroughDriver)
    {
        /// <summary>The box waited in its bootloader, and only the user knows what it is.</summary>
        public bool IsRecovery { get; init; }

        /// <summary>The old firmware can be gone.</summary>
        public bool IsBegun { get; set; }

        /// <summary>The new firmware is in the box, but the box has not answered with it.</summary>
        public bool IsWritten { get; set; }

        /// <summary>As <see cref="IsWritten"/>, but a later try can have failed. If the box answers nevertheless, it runs the new firmware.</summary>
        public bool WasWritten { get; set; }
    }

    private readonly BoxConnection connection;
    private readonly Log log;
    private readonly Preferences preferences;
    private readonly IFlasher flasher;
    private readonly Func<Task<SourceFile?>> askForFile;
    private readonly UpdateTiming timing;
    private byte[]? content;
    private string? checkedFor; // the model that content was checked for
    private Job? asked;
    private Job? current; // the last one that was begun
    private Job? unfinished; // its box waits in the bootloader. It stays until the update has ended or the box runs, also when the user disconnects
    private string failure = ""; // why it is unfinished
    private bool isRunsShown; // its box answers after all
    private BoxIdentity? old; // from before the box went into its bootloader. Null if the box did not get there
    private int round; // only the latest one may still tell its result

    public UpdateViewModel(BoxConnection connection, Log log, Preferences preferences, IFlasher flasher, Func<Task<SourceFile?>> askForFile, UpdateTiming timing)
        : base("firmware", UpdateTexts.Page)
    {
        (this.connection, this.log, this.preferences, this.flasher, this.askForFile, this.timing) = (connection, log, preferences, flasher, askForFile, timing);
        connection.Changed += Refresh;
        Refresh();
    }

    /// <summary>The box and its version, or why there can be no update.</summary>
    [ObservableProperty]
    public partial string BoxText { get; private set; } = "";

    [ObservableProperty]
    public partial string FileName { get; private set; } = UpdateTexts.NoFile;

    /// <summary>What the check of the file says. Empty without a file.</summary>
    [ObservableProperty]
    public partial string FileText { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsFileBad { get; private set; }

    /// <summary>Empty when nothing waits for an answer of the user.</summary>
    [ObservableProperty]
    public partial string Question { get; private set; } = "";

    /// <summary>Empty if nothing gets lost.</summary>
    [ObservableProperty]
    public partial string UnsavedWarning { get; private set; } = "";

    /// <summary>The user says that no hub of this box is in between. The app cannot see that.</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    public partial bool IsDirect { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(UpdateCommand), nameof(TryAgainCommand), nameof(ChooseFileCommand))]
    public partial bool IsRunning { get; private set; }

    /// <summary>From the start of the bootloader to the last byte. The window must not be closed.</summary>
    [ObservableProperty]
    public partial bool IsWriting { get; private set; }

    [ObservableProperty]
    public partial string Step { get; private set; } = "";

    [ObservableProperty]
    public partial int Percent { get; private set; }

    /// <summary>How the update ended. Empty before.</summary>
    [ObservableProperty]
    public partial string Result { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsResultBad { get; private set; }

    /// <summary>What the box says about its last start.</summary>
    [ObservableProperty]
    public partial string LastStart { get; private set; } = "";

    public bool CanTryAgain => !IsRunning && IsUnfinished;

    /// <summary>"Try again" writes the same file to the same box, so nothing else can be chosen until then.</summary>
    private bool CanChoose => !IsRunning && !IsUnfinished;

    /// <summary>A recovery is no such one: the box is offered again as long as it waits, and the user can take another file for it.</summary>
    private bool IsUnfinished => unfinished is { IsRecovery: false } && !IsAnswering(unfinished);

    private bool CanUpdate => !IsRunning && !IsUnfinished && content != null && FileText != "" && !IsFileBad && Question == "" && connection is { Target.IsSimulator: false, Snapshot.IsConnected: true };

    private bool CanConfirm => !IsRunning && !IsUnfinished && IsDirect && (IsMine || MineText == "");

    public override void Closed() => Cancel();

    /// <summary>The box runs a firmware. The loss of the box is noticed late, so what was known before its bootloader does not count.</summary>
    private bool IsAnswering(Job job) =>
        connection.Target == job.Target && connection.Snapshot is { IsConnected: true, Identity: { } identity } && !ReferenceEquals(identity, old);

    private void Refresh()
    {
        TellUnfinished();
        BoxIdentity? box = connection.Snapshot is { IsConnected: true } now ? now.Identity : null;
        bool isAway = IsRunning || (unfinished != null && (connection.Target == null || (connection.Target == unfinished.Target && !IsAnswering(unfinished))));
        BoxText = isAway ? UpdateTexts.Updating(current!.Target.Key, current.Before) : connection.Target is { IsSimulator: true } ? UpdateTexts.NotASimulator : box != null ? Texts.Serial(box.Serial) + ". " + Texts.Firmware(box) + "."
            : current != null && current.Target == connection.Target ? UpdateTexts.Updating(current.Target.Key, current.Before) : UpdateTexts.NeedsABox;
        if (Question != "" && !asked!.IsRecovery && (box == null || connection.Target != asked.Target)) Cancel(); // it was about another box
        if (content != null && !IsRunning && checkedFor != box?.Model) Check(box?.Model);
        Tell();
    }

    /// <summary>Keeps the text and the buttons in step when the box answers after all, or is lost again.</summary>
    private void TellUnfinished()
    {
        if (IsRunning || unfinished is not { } job) return;
        if (IsAnswering(job) && job.WasWritten) _ = CheckLateAsync(job);
        else if (IsAnswering(job))
        {
            string text = UpdateTexts.Runs(job.Target.Key, connection.Snapshot!.Identity!.Firmware);
            if (Result != text) Show(text, bad: true);
            isRunsShown = true;
        }
        else if (isRunsShown)
        {
            isRunsShown = false;
            if (connection.Target != job.Target) unfinished = null; // the user has left a box that runs
            Show(unfinished == null ? "" : failure, bad: true);
        }
    }

    private void Tell()
    {
        ChooseFileCommand.NotifyCanExecuteChanged();
        OnPropertyChanged(nameof(CanTryAgain));
        UpdateCommand.NotifyCanExecuteChanged();
        TryAgainCommand.NotifyCanExecuteChanged();
        ConfirmCommand.NotifyCanExecuteChanged();
        RefreshOffers();
    }

    private string NameOf(BoxTarget target) => preferences.BoxNames.GetValueOrDefault(target.Key) is { Length: > 0 } name ? name : Texts.UnnamedBox;

    private void Check(string? model)
    {
        checkedFor = model;
        string? problem = FirmwareFile.Check(content!, model).Problem;
        (FileText, IsFileBad) = (problem ?? (model == null ? UpdateTexts.FileNotChecked : UpdateTexts.FileFits), problem != null);
    }

    [RelayCommand(CanExecute = nameof(CanChoose))]
    private async Task ChooseFileAsync()
    {
        SourceFile? file;
        try { file = await askForFile(); }
        catch (Exception e) // the desktop can throw anything
        {
            log.Write("No file dialog: " + e);
            (FileText, IsFileBad) = (UpdateTexts.NoDialog, content == null || IsFileBad);
            return;
        }

        if (file == null || !CanChoose) return;
        Cancel();
        (content, FileName) = (null, file.Name);
        try
        {
            await using Stream from = await file.Open();
            var bytes = new byte[FirmwareFile.MaxSize + 1]; // one more shows that the file is too big
            int size = await from.ReadAtLeastAsync(bytes, bytes.Length, throwOnEndOfStream: false);
            content = bytes[..size];
        }
        catch (Exception e)
        {
            log.Write("Firmware file not read: " + e);
            (FileText, IsFileBad) = (UpdateTexts.CannotRead, true);
            Tell();
            return;
        }

        Check(connection.Snapshot is { IsConnected: true } now ? now.Identity?.Model : null);
        log.Write("Firmware file " + file.Name + ", " + content.Length + " bytes: " + FileText);
        Tell();
    }

    [RelayCommand(CanExecute = nameof(CanUpdate))]
    private void Update()
    {
        BoxSnapshot now = connection.Snapshot!;
        (unfinished, isRunsShown) = (null, false); // the box runs
        Show("", bad: false);
        if (connection.IsShared || now.Driver is { IsSetupOpen: true })
        {
            Show(connection.IsShared ? Texts.DisconnectOthers : Texts.CloseSetup, bad: true);
            return;
        }

        asked = new(connection.Target!, now.Identity!.Firmware, content!, now.Driver != null);
        IsDirect = false;
        (Explanation, MineText) = (UpdateTexts.WhatHappens, "");
        UnsavedWarning = now.Get(Polls.Status)?.Value is { } status && status.Flags.HasFlag(BoxFlags.SettingsNotSaved) ? UpdateTexts.Unsaved : "";
        Question = UpdateTexts.Question(NameOf(asked.Target), asked.Target.Key, asked.Before, FileName);
        Tell();
    }

    [RelayCommand]
    private void Cancel()
    {
        (Question, asked, IsDirect) = ("", null, false);
        Tell();
    }

    [RelayCommand(CanExecute = nameof(CanConfirm))]
    private async Task ConfirmAsync()
    {
        if (asked is not { } job) return;
        Cancel();
        await RunAsync(job, isWaiting: job.IsRecovery);
    }

    [RelayCommand(CanExecute = nameof(CanTryAgain))]
    private async Task TryAgainAsync()
    {
        if (unfinished is not { } job) return;
        if (connection.Target != job.Target || !connection.IsWanted) connection.Connect(job.Target); // for the check at the end
        await RunAsync(job, isWaiting: true);
    }

    /// <param name="isWaiting">The box is in its bootloader already.</param>
    private async Task RunAsync(Job job, bool isWaiting)
    {
        Cancel(); // a question about another device
        using IDisposable? reserved = await ReserveAsync();
        if (reserved == null)
        {
            if (unfinished == null || job.IsRecovery) Show(RecoveryTexts.OtherWindow, bad: true);
            else Fail(AfterThat(RecoveryTexts.OtherWindow, job));
            Refresh();
            return;
        }

        int mine = ++round;
        (IsRunning, IsWriting, Percent, current, unfinished) = (true, true, 0, job, null);
        if (!isWaiting) old = null;
        Show("", bad: false);
        Refresh();
        try
        {
            if (await WriteAsync(job, isWaiting))
            {
                waiting = [.. waiting.Where(s => !IsSame(s, job.Target.Key))]; // the next look on USB tells whether it is still there
                if (job.IsRecovery && (connection.Target != job.Target || !connection.IsWanted)) connection.Connect(job.Target);
                await CheckBoxAsync(job, mine);
            }
        }
        catch (FlasherException e)
        {
            Fail(job.IsRecovery ? e.Message + " " + RecoveryTexts.NothingWritten : unfinished == null ? e.Message : AfterThat(e.Message, job));
        }
        finally
        {
            reserved.Dispose(); // before IsRunning ends, or the next look takes it for the one of another window
            if (mine == round) (IsRunning, IsWriting, Step) = (false, false, "");
            Refresh();
        }
    }

    private static string AfterThat(string problem, Job job) => problem + " " + (job.IsWritten ? UpdateTexts.NotBack(job.Target.Key) : UpdateTexts.AfterThat(job.Target.Key));

    /// <summary>False if there is no new firmware in the box; the user knows why then.</summary>
    private async Task<bool> WriteAsync(Job job, bool isWaiting)
    {
        if (!isWaiting)
        {
            Step = UpdateTexts.Starting;
            await flasher.ListAsync(); // if dfu-util does not start, the box must not go into its bootloader
            if (connection.Target != job.Target)
            {
                Show(UpdateTexts.NeedsABox, bad: true);
                return false;
            }

            CommandResult started = await connection.ExecuteAsync(":31#");
            if (started.Outcome is CommandOutcome.Refused or CommandOutcome.NotSent)
            {
                Show(started.ErrorCode == BoxError.Busy ? UpdateTexts.Moves : started.Message, bad: true);
                return false;
            }

            // Without an answer the box may have started its bootloader or not. Looking for it tells.
        }

        unfinished = job.IsRecovery ? null : job;
        Step = UpdateTexts.Looking;
        (string? serial, string others) = await FindAsync(job.Target.Key, isWaiting);
        if (serial == null)
        {
            if (job.IsWritten) return true; // it may have started since then
            Fail((job.IsRecovery ? RecoveryTexts.NotFound(job.Target.Key) : job.IsBegun ? UpdateTexts.NoBootloaderAgain(job.Target.Key) : UpdateTexts.NoBootloader(job.Target.Key)) + others);
            return false;
        }

        old = connection.Target == job.Target ? connection.Snapshot?.Identity : null;
        Step = UpdateTexts.Writing;
        bool isWritten = await flasher.WriteAsync(serial, job.Firmware, new Progress<int>(p => Percent = Math.Max(Percent, p))); // throws if it has not begun
        (job.IsBegun, job.IsWritten) = (true, isWritten);
        job.WasWritten |= isWritten;
        if (!isWritten) Fail(job.IsRecovery ? RecoveryTexts.NotWritten(job.Target.Key) : UpdateTexts.NotWritten(job.Target.Key));
        return isWritten;
    }

    /// <summary>The serial number as the bootloader spells it. Null if it did not appear, and then what is wrong with other devices.</summary>
    /// <param name="isWaiting">It is there already. Otherwise Windows may still be looking for its driver.</param>
    /// <exception cref="FlasherException">Also if it is there, but cannot be used.</exception>
    private async Task<(string? Serial, string Others)> FindAsync(string wanted, bool isWaiting)
    {
        var waited = Stopwatch.StartNew();
        while (true)
        {
            Bootloaders there = await flasher.ListAsync();
            if (there.Serials.FirstOrDefault(s => IsSame(s, wanted)) is { } found) return (found, "");
            bool isLate = waited.Elapsed > timing.Bootloader;
            bool isThere = (there.Present ?? waiting).Any(s => IsSame(s, wanted));
            if (isThere && there.Problems.Count > 0 && (isWaiting || isLate)) throw new FlasherException(RecoveryTexts.OneOf(there.Problems));
            if (isLate) return (null, there.Problems.Count == 0 ? "" : " " + RecoveryTexts.AnotherDevice(there.Problems));
            await Task.Delay(timing.Pause);
        }
    }

    private async Task CheckBoxAsync(Job job, int mine)
    {
        (IsWriting, Step, unfinished) = (false, UpdateTexts.Waiting, null);
        var waited = Stopwatch.StartNew();
        while (!IsAnswering(job)) // the box was in its bootloader since then, so whoever answers is the new firmware
        {
            if (connection.Target != job.Target)
            {
                Show(UpdateTexts.Left, bad: true);
                return;
            }

            if (waited.Elapsed > timing.Back)
            {
                unfinished = job; // it may still be in its bootloader. If it answers later, TellUnfinished has it checked
                Fail(job.IsRecovery ? RecoveryTexts.NotBack(job.Target.Key) : UpdateTexts.NotBack(job.Target.Key));
                return;
            }

            await Task.Delay(timing.Pause);
        }

        await CheckAsync(job, mine);
    }

    /// <summary>For a box that answers after the page had given it up, also when the user has disconnected and connected again.</summary>
    private async Task CheckLateAsync(Job job)
    {
        int mine = ++round;
        IsRunning = true;
        Show("", bad: false);
        await CheckAsync(job, mine);
        if (mine == round) (IsRunning, Step) = (false, "");
        Refresh();
    }

    private async Task CheckAsync(Job job, int mine)
    {
        BoxIdentity box = connection.Snapshot!.Identity!;
        (Step, unfinished) = (UpdateTexts.Checking, null);
        Refresh();
        ResetInfo? info = null;
        BoxStatus? status = null;
        for (int i = 0; i < 3 && (info == null || status == null) && connection is { Session: { } session, Snapshot.IsConnected: true }; i++)
        {
            info ??= (await session.ReadResetInfoAsync()).Value;
            status ??= (await session.ReadStatusAsync()).Value; // the snapshot has none yet when the box has just come back
        }

        if (mine != round) return;
        bool? isSafeMode = status?.Flags.HasFlag(BoxFlags.SafeMode) == true ? true : info?.SafeMode;
        LastStart = info == null ? "" : UpdateTexts.LastStart(info);
        Show(isSafeMode switch
        {
            false => UpdateTexts.Done(job.Before, box.Firmware),
            true => UpdateTexts.SafeMode(job.Before, box.Firmware),
            null => UpdateTexts.NotChecked(job.Before, box.Firmware),
        }, bad: isSafeMode != false);
        if (job.IsThroughDriver && connection.Target == job.Target) connection.Connect(job.Target); // for the update the app had left it
        if (isSafeMode != true) _ = WatchAsync(job, box.Firmware, mine); // not awaited: the page can be used meanwhile
    }

    /// <summary>
    /// New firmware can hang a little later: the watchdog then restarts the box into safe mode, and the update has failed
    /// after all. A box that is away at the end gets the time to come back.
    /// </summary>
    private async Task WatchAsync(Job job, string firmware, int mine)
    {
        var watched = Stopwatch.StartNew();
        while (mine == round && connection.Target == job.Target)
        {
            BoxStatus? status = connection.Snapshot is { IsConnected: true } now ? now.Get(Polls.Status)?.Value : null;
            if (status?.Flags.HasFlag(BoxFlags.SafeMode) == true)
            {
                ResetInfo? info = connection.Session is { } session ? (await session.ReadResetInfoAsync()).Value : null;
                if (mine != round) return;
                LastStart = info == null ? "" : UpdateTexts.LastStart(info);
                Show(UpdateTexts.SafeMode(job.Before, firmware), bad: true);
                return;
            }

            if (watched.Elapsed > (status != null ? timing.Watch : timing.Watch + timing.Back)) return;
            await Task.Delay(timing.Pause);
        }
    }

    private void Fail(string text)
    {
        failure = text;
        Show(text, bad: true);
    }

    private void Show(string text, bool bad)
    {
        if (text == "") LastStart = "";
        else log.Write("Firmware update: " + text);
        (Result, IsResultBad) = (text, bad);
    }
}
