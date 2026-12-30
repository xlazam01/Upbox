// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using Avalonia.Threading;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>Which box to use: one on USB by its serial number (HS-03), or a simulator by its address (HS-15).</summary>
public sealed record BoxTarget
{
    private BoxTarget(string key, bool isSimulator) => (Key, IsSimulator) = (key, isSimulator);

    /// <summary>The serial number in capitals, or the address of the simulator.</summary>
    public string Key { get; }

    public bool IsSimulator { get; }

    public static BoxTarget Usb(string serial) => new(serial.Trim().ToUpperInvariant(), false);

    public static BoxTarget Simulator(string address) => new(address, true);

    /// <summary>Without the ASCOM driver. See <see cref="Route"/> for the usual way.</summary>
    public IBoxSession Open() => IsSimulator ? BoxSession.ForSimulator(Key) : BoxSession.ForSerial(Key);
}

/// <summary>
/// The box the user chose and the session with it. Use it on the UI thread only. No call waits for the box: closing a
/// session can take seconds when the box is silent, so that happens in the background, and the next session starts
/// after it because both can need the same port.
/// </summary>
public sealed class BoxConnection
{
    /// <summary>For the port to get free, which can take 5 s, and for the box to answer.</summary>
    private static readonly TimeSpan DirectWithin = TimeSpan.FromSeconds(15);

    private readonly Func<BoxTarget, IBoxSession> open, openDirectly;
    private readonly Log log;
    private readonly Dispatcher ui = Dispatcher.UIThread; // of the thread that made this, also for a late call from a session
    private readonly SemaphoreSlim settingChanges = new(1, 1); // while a load is open, the box puts every changed setting into it
    private Task closing = Task.CompletedTask;
    private string logged = "";

    /// <param name="open">The usual way to a box.</param>
    /// <param name="openDirectly">The way without the ASCOM driver. Null for <see cref="BoxTarget.Open"/>.</param>
    public BoxConnection(Func<BoxTarget, IBoxSession> open, Log log, Func<BoxTarget, IBoxSession>? openDirectly = null)
    {
        (this.open, this.log, this.openDirectly) = (open, log, openDirectly ?? (t => t.Open()));
        Settings = new(this);
    }

    /// <summary>Raised on the UI thread after a change of the target or of the snapshot.</summary>
    public event Action? Changed;

    /// <summary>Raised on the UI thread with the key of a setting that this app has changed in the box.</summary>
    public event Action<string>? SettingChanged;

    /// <summary>Raised on the UI thread when another program may have changed settings in the box.</summary>
    public event Action? SettingsChangedElsewhere;

    /// <summary>Raised on the UI thread when the box may have taken a Rig Profile: every setting of it can be another one now.</summary>
    public event Action? ProfileLoaded;

    /// <summary>Raised on the UI thread after <see cref="ProfileLoaded"/>, once it is certain that the box has stored it.</summary>
    public event Action? ProfileStored;

    /// <summary>Every command that went to a box, with its answer. Raised on the thread of the session: return at once.</summary>
    public event Action<Traffic>? Exchanged;

    public BoxTarget? Target { get; private set; }

    /// <summary>For the pages. Null if no box is chosen.</summary>
    public IBoxSession? Session { get; private set; }

    public BoxSnapshot? Snapshot => Session?.Snapshot;

    /// <summary>What the pages know about the settings in the box. It reads them by itself.</summary>
    public SettingsReadout Settings { get; }

    /// <summary>False also after the session gave up, for example because another box answers.</summary>
    public bool IsWanted => Snapshot is { } s && (s.Connection != ConnectionState.Disconnected || s.Problem == null);

    /// <summary>Another program is connected to the box too, through the ASCOM driver: ask the user before a setting is changed.</summary>
    public bool IsShared => Snapshot?.Driver is { OtherDevices: > 0 };

    public void Connect(BoxTarget target) => Connect(target, open);

    private void Connect(BoxTarget target, Func<BoxTarget, IBoxSession> way)
    {
        IBoxSession next = way(target);
        LetGo();
        (Target, Session) = (target, next);
        next.Changed += _ => ui.Post(() =>
        {
            if (Session == next) Tell();
        });
        next.Exchanged += traffic =>
        {
            Settings.Hear(traffic);
            Exchanged?.Invoke(traffic);
        };
        next.SettingsChangedElsewhere += () => ui.Post(() =>
        {
            if (Session != next) return;
            Settings.ReadAgainWithPauses();
            SettingsChangedElsewhere?.Invoke();
        });
        foreach (Poll poll in new Poll[] { Polls.Input, Polls.DewChannels, Polls.AmbientAir, Polls.Fan }) next.Add(poll);
        closing = Then(closing, next.Connect);
        Tell();
    }

    /// <summary>Lets go of the box. Changes nothing in it (HS-09). The task ends when the port is free.</summary>
    public Task Disconnect()
    {
        LetGo();
        Tell();
        return closing;
    }

    /// <summary>
    /// A command of the user, for the log too (HS-14). The start of a firmware update needs the port, so the app lets go
    /// of the ASCOM driver for it. After it the app stays on USB until the next <see cref="Connect(BoxTarget)"/>.
    /// </summary>
    public async Task<CommandResult> ExecuteAsync(string command)
    {
        if (CommandInfo.RiskOf(command) != CommandRisk.Bootloader || Snapshot?.Driver == null) return await SendAsync(command);
        BoxTarget target = Target!;
        if (await OpenDirectlyAsync() is { } why)
        {
            log.Write(command + " " + CommandOutcome.NotSent + " " + why);
            return new(CommandOutcome.NotSent, "", 0, why);
        }

        IBoxSession direct = Session!;
        CommandResult result = await SendAsync(command);
        if (result.Outcome is CommandOutcome.Refused or CommandOutcome.NotSent && Session == direct) Connect(target); // no update, so back to the others
        return result;
    }

    /// <summary>Takes the port from the ASCOM driver. Null, or why not; then the connection is as it was.</summary>
    private async Task<string?> OpenDirectlyAsync()
    {
        if (Snapshot is not { Driver: { } use } || Target is not { } target) return null;
        if (use.OtherDevices > 0) return Texts.DisconnectOthers;
        if (use.IsSetupOpen) return Texts.CloseSetup;
        Connect(target, openDirectly);
        IBoxSession direct = Session!;
        var waited = Stopwatch.StartNew();
        while (Session == direct && !direct.Snapshot.IsConnected && waited.Elapsed < DirectWithin) await Task.Delay(50);
        if (Session != direct) return Texts.NoBoxChosen + ".";
        if (direct.Snapshot.IsConnected) return null;
        string problem = direct.Snapshot.Problem ?? "";
        Connect(target);
        return Texts.NotDirectly(problem);
    }

    private async Task<CommandResult> SendAsync(string command)
    {
        IBoxSession? session = Session;
        bool isForLoad = CommandInfo.Find(command)?.Number is 52 or 54 or 55 or 56;
        if (isForLoad) await settingChanges.WaitAsync();
        CommandResult result;
        try
        {
            result = session != null
                ? await session.ExecuteAsync(command)
                : new(CommandOutcome.NotSent, "", 0, Texts.NoBoxChosen + ".");
        }
        finally
        {
            if (isForLoad) settingChanges.Release();
        }

        log.Write(command + " " + result.Outcome + " " + result.Answer + " " + result.Message);
        if (Session == session && result.Outcome is CommandOutcome.Done or CommandOutcome.Unknown && CommandInfo.ChangesSettings(command))
        {
            string key = CommandInfo.ParametersOf(command).Split(',')[0];
            bool isOne = CommandInfo.Find(command)?.Number == 52;
            if (isOne) Settings.ReadAgain(key);
            else Settings.ReadAgain();
            if (isOne && result.IsDone) SettingChanged?.Invoke(key);
        }

        return result;
    }

    /// <summary>A setting changed by the user, for the log too (HS-14). It works at once and is not saved.</summary>
    public async Task<SettingResult> SetAsync(string key, string value)
    {
        IBoxSession? session = Session;
        SettingResult result;
        await settingChanges.WaitAsync();
        try
        {
            result = session != null
                ? await session.Settings.SetAsync(key, value)
                : new(CommandOutcome.NotSent, 0, null, Texts.NoBoxChosen + ".");
        }
        finally { settingChanges.Release(); }

        log.Write(":52," + key + "," + value + "# " + result.Outcome + " " + result.Message);
        if (Session != session) return result;
        if (result.Outcome is CommandOutcome.Done or CommandOutcome.Unknown) Settings.ReadAgain(key);
        if (result.IsDone) SettingChanged?.Invoke(key);
        return result;
    }

    /// <summary>
    /// Loads a Rig Profile, for the log too (HS-14). Settings that the app changes meanwhile wait until it has ended.
    /// </summary>
    public async Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known)
    {
        IBoxSession? session = Session;
        RigProfileLoad load;
        await settingChanges.WaitAsync();
        try
        {
            load = session != null
                ? await session.LoadProfileAsync(profile, known)
                : new(CommandOutcome.NotSent, 0, null, Texts.NoBoxChosen + ".");
        }
        finally { settingChanges.Release(); }

        log.Write("Load a Rig Profile, revision " + profile.Revision + ": " + load.Outcome + " " + load.Message);
        if (load.Outcome is CommandOutcome.Done or CommandOutcome.Unknown && Session == session)
        {
            Settings.ReadAgain();
            ProfileLoaded?.Invoke();
        }

        if (load.IsDone && Session == session) ProfileStored?.Invoke();
        return load;
    }

    /// <summary>For a load without an answer that turned out to be done.</summary>
    public void ConfirmLoad() => ProfileStored?.Invoke();

    private static async Task Then(Task before, Action action)
    {
        await before.ConfigureAwait(false);
        await Task.Run(action).ConfigureAwait(false);
    }

    private void LetGo()
    {
        if (Session is not { } old) return;
        old.Disconnect();
        closing = Then(closing, old.Dispose);
        (Target, Session) = (null, null);
    }

    /// <summary>
    /// Writes the state of the connection into the log if it is a new one. For whoever reads the log next: the news
    /// from the session comes to the UI thread later than <see cref="Snapshot"/> has it.
    /// </summary>
    public void LogState()
    {
        string state = Target == null ? "No box chosen" : Target.Key + ": " + Snapshot!.Connection + " " + Snapshot.Address + (Snapshot.Driver == null ? "" : " (ASCOM driver)") + " " + Snapshot.Problem;
        if (state != logged) log.Write(logged = state);
    }

    private void Tell()
    {
        LogState();
        Settings.Refresh(); // first, so that the pages see no value of the box before
        Changed?.Invoke();
    }
}
