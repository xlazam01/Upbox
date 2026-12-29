// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The settings of the connected box, read once for all pages (#511). It starts by itself after each connection and each
/// restart of the box, and again when settings may have changed. One question is on its way at a time, so that nothing
/// else waits behind more than one of them. Use it on the UI thread only.
/// <para>
/// It reads in rounds. A setting without an answer does not hold up the others: it is asked for again after them, with
/// ever longer pauses, and each round ends whatever the box does.
/// </para>
/// <para>
/// The box is also identified again after a missed answer, which can hide a restart. Then the values stay, and the next
/// status tells: only settings that were not saved change with a restart. It cannot tell while the box may run without its
/// stored settings, so then all are read again.
/// </para>
/// </summary>
public sealed partial class SettingsReadout : ObservableObject
{
    public const string BoxNameKey = "box.name";

    private const int MaxFailuresInRow = 3, MaxStartsInRound = 6;
    private const BoxFlags FlagsOfDefaults = BoxFlags.SafeMode | BoxFlags.EepromFault; // the box may run without its stored settings

    private static readonly TimeSpan FirstPause = TimeSpan.FromSeconds(1), LongestPause = TimeSpan.FromSeconds(15);
    private static readonly TimeSpan DoubtShowsAfter = TimeSpan.FromSeconds(3); // the status comes once a second

    private readonly BoxConnection connection;
    private readonly Dispatcher ui = Dispatcher.UIThread; // of the thread that made this, also for a late answer on another thread
    private readonly Dictionary<string, string> values = [], refused = []; // by key; the reasons
    private readonly HashSet<string> current = []; // answered since all or this one may have changed
    private readonly HashSet<string> old = []; // from before a loss or a restart
    private readonly HashSet<string> described = []; // while the list is read
    private readonly List<string> first = [BoxNameKey]; // before the list and all others
    private readonly HashSet<string> bad = []; // no answer the last time: after the others, and not without a pause
    private readonly HashSet<string> tried = []; // without an answer in this round
    private readonly DispatcherTimer retry, doubt;
    private readonly object hearing = new(); // the next four are written by the thread of the session
    private bool hasForgotten;
    private int restarts;
    private DateTimeOffset identifiedAt, changedAt; // the last command of any program that can have changed settings
    private int seenRestarts;
    private Reading<BoxStatus>? before; // the last status before the identification
    private long doubtSince, lastRestart = long.MinValue / 2;
    private string lostAt = ""; // the setting that was asked for at the last loss
    private BoxTarget? target;
    private IBoxSession? session;
    private BoxIdentity? box, identity; // whose values these are, and since when: another object after each identification
    private string? asking; // null also if its answer is no longer good
    private bool isListed, isListRefused, isListTried, isWhole, isBadDue;
    private int starts, failuresInRow; // in this round
    private string failure = ""; // the first of this round
    private TimeSpan pause = FirstPause;
    private int listCount;
    private Task running = Task.CompletedTask;

    internal SettingsReadout(BoxConnection connection)
    {
        this.connection = connection;
        retry = new(FirstPause, DispatcherPriority.Background, (_, _) =>
        {
            isBadDue = true;
            Start();
        });
        retry.Stop(); // that constructor starts it
        doubt = new(TimeSpan.FromMilliseconds(200), DispatcherPriority.Background, (_, _) => Refresh());
        doubt.Stop();
    }

    /// <summary>Raised after a change of anything but a single value.</summary>
    public event Action? Changed;

    /// <summary>Raised with the key of a setting after the box was asked for it. It can have refused.</summary>
    public event Action<string>? Answered;

    /// <summary>What the box says about its settings. Null until the list is complete.</summary>
    public IReadOnlyList<SettingInfo>? List { get; private set; }

    /// <summary>How far it is, for the user. Empty while not all settings are being read.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsReading))]
    public partial string Progress { get; private set; } = "";

    public bool IsReading => Progress != "";

    /// <summary>The same from 0 to 1.</summary>
    [ObservableProperty]
    public partial double Part { get; private set; }

    /// <summary>Why settings are missing. Empty if none is.</summary>
    public string Problem { get; private set; } = "";

    /// <summary>All settings of the list are read, and none may have changed since.</summary>
    public bool IsComplete => identity != null && isListed && List!.All(s => current.Contains(s.Key) && values.ContainsKey(s.Key));

    /// <summary>The box may have restarted a while ago, and its status does not tell. The values can be from before.</summary>
    public bool IsInDoubt { get; private set; }

    /// <summary>A setting still waits for its answer.</summary>
    internal bool HasWork => first.Exists(IsOutdated) || (!isListRefused && (!isListed || List!.Any(s => IsOutdated(s.Key))));

    /// <summary>The last value that was read from this box, as the box writes it. Look at <see cref="IsOutdated"/> too.</summary>
    public string? Last(string key) => values.GetValueOrDefault(key);

    /// <summary>Why the box does not give this setting, or null.</summary>
    public string? Refusal(string key) => refused.GetValueOrDefault(key);

    /// <summary>The setting may have changed since it was read.</summary>
    public bool IsOutdated(string key) => !current.Contains(key);

    /// <summary>Null also for a value from before a restart. While there is no connection it is the last one.</summary>
    public string? Get(string key) => identity != null && old.Contains(key) ? null : Last(key);

    /// <summary>These are read before all others, now and after each connection.</summary>
    public void Prefer(IEnumerable<string> keys)
    {
        string[] added = [.. keys.Except(first)];
        first.AddRange(added);
        if (added.Any(IsOutdated)) Start();
    }

    /// <summary>All settings may have changed. The last values stay until the new ones are there.</summary>
    public void ReadAgain()
    {
        Expire();
        Begin();
    }

    /// <summary>
    /// The same after news from the ASCOM driver, which also comes after each restart of the box. Nobody has asked for it
    /// here, so a setting without an answer keeps its pause.
    /// </summary>
    internal void ReadAgainWithPauses()
    {
        Expire();
        Problem = "";
        Tell();
        Start();
    }

    /// <summary>Reads all settings again and waits for it. False if not all could be read.</summary>
    public Task<bool> ReadAgainAsync()
    {
        ReadAgain();
        return FinishAsync();
    }

    /// <summary>Waits for what is not read yet. False if not all could be read.</summary>
    public async Task<bool> FinishAsync()
    {
        if (HasWork) Begin();
        while (!running.IsCompleted) await running;
        return IsComplete;
    }

    /// <summary>The list, also while it is being read. Null without a connection, or if it does not come in time.</summary>
    public async Task<IReadOnlyList<SettingInfo>?> ListAsync(TimeSpan within)
    {
        long start = Environment.TickCount64;
        while (identity != null && List == null && Problem == "" && Environment.TickCount64 - start < within.TotalMilliseconds) await Task.Delay(50);
        return identity == null ? null : List;
    }

    /// <summary>One setting may have changed.</summary>
    internal void ReadAgain(string key)
    {
        current.Remove(key);
        if (asking == key) asking = null;
        Start();
    }

    /// <summary>Called on the thread of the session with all that goes over the wire, before the snapshot has it.</summary>
    internal void Hear(Traffic traffic)
    {
        lock (hearing)
        {
            hasForgotten |= traffic.IsAfterRestart;
            if (CommandInfo.ChangesSettings(traffic.Command)) changedAt = traffic.Time;
            if (traffic is not { Source: TrafficSource.Connection, Command: ":32#", Reply.Kind: ReplyKind.Value }) return;
            identifiedAt = traffic.Time;
            if (hasForgotten) restarts++;
            hasForgotten = false;
        }
    }

    /// <summary>Looks at the connection.</summary>
    internal void Refresh()
    {
        if (Look() && !retry.IsEnabled) Start();
    }

    private void Expire()
    {
        current.Clear();
        refused.Clear();
        asking = null;
        starts++;
        (isWhole, isListRefused) = (true, false);
    }

    private void Begin()
    {
        (Problem, isBadDue, pause) = ("", true, FirstPause);
        Tell();
        Start();
    }

    private void Start()
    {
        retry.Stop();
        if (running.IsCompleted && HasWork) running = ReadAsync();
    }

    /// <summary>False without a connection. Notices another box, and what a loss or a restart has made old.</summary>
    private bool Look()
    {
        bool isChanged = false;
        if (connection.Target is { } chosen && chosen != target)
        {
            target = chosen;
            Forget();
            isChanged = true;
        }

        BoxSnapshot? now = connection.Snapshot;
        if (now is not { IsConnected: true })
        {
            isChanged |= identity != null;
            identity = null;
            before = null;
            EndDoubt();
            retry.Stop();
            if (isChanged) Outdate();
        }
        else if (session != connection.Session || !ReferenceEquals(identity, now.Identity))
        {
            int heard;
            lock (hearing) heard = restarts;
            if (session == connection.Session && identity != null && identity == now.Identity && heard == seenRestarts)
            {
                identity = box = now.Identity;
                if (!doubt.IsEnabled) doubtSince = Environment.TickCount64;
                doubt.Start();
            }
            else
            {
                isChanged = true;
                if (box != null && box != now.Identity) Forget(); // another box, or another firmware in it
                (session, identity, box, seenRestarts) = (connection.Session, now.Identity, now.Identity, heard);
                StartOver();
            }
        }

        if (identity != null && doubt.IsEnabled) isChanged |= Settle(now!);
        if (identity != null && !doubt.IsEnabled) before = now!.Get(Polls.Status);

        if (isChanged) Tell();
        return identity != null;
    }

    /// <summary>Whether the box has restarted unseen, with other settings since. True if something changed for the pages.</summary>
    private bool Settle(BoxSnapshot now)
    {
        DateTimeOffset since, changed;
        lock (hearing) (since, changed) = (identifiedAt, changedAt);
        if (now.Get(Polls.Status) is { Value: { } after } status && status.Time > since)
        {
            bool wasDoubtful = IsInDoubt;
            EndDoubt();
            // A change since the last status may have been lost, or have set the flag again after the restart.
            // A failed write sets the flag of an EEPROM fault too: the box has its stored settings then until it restarts.
            if (before is { Value: { } last } && changed < before.Time && ((last.Flags | after.Flags) & FlagsOfDefaults) == 0 &&
                (!last.Flags.HasFlag(BoxFlags.SettingsNotSaved) || after.Flags.HasFlag(BoxFlags.SettingsNotSaved))) return wasDoubtful;
            StartOver();
            return true;
        }

        if (IsInDoubt || Environment.TickCount64 - doubtSince < DoubtShowsAfter.TotalMilliseconds) return false;
        return IsInDoubt = true;
    }

    private void EndDoubt()
    {
        doubt.Stop();
        IsInDoubt = false;
    }

    /// <summary>
    /// All is read again: at once, but not if the box makes that necessary again and again. Only a setting without an
    /// answer keeps its pause.
    /// </summary>
    private void StartOver()
    {
        EndDoubt();
        long time = Environment.TickCount64;
        if (time - lastRestart >= retry.Interval.TotalMilliseconds) retry.Stop();
        if (bad.Count == 0 && time - lastRestart > LongestPause.TotalMilliseconds * 2) pause = FirstPause;

        lastRestart = time;
        starts++;
        (isListed, isListRefused, isWhole) = (false, false, true);
        Outdate();
    }

    private void Forget()
    {
        bad.Clear();
        lastRestart = long.MinValue / 2;
        values.Clear();
        List = null;
        (isListed, box) = (false, null);
        Outdate();
    }

    private void Outdate()
    {
        foreach (string key in values.Keys) old.Add(key);
        current.Clear();
        refused.Clear();
        described.Clear();
        listCount = 0;
        asking = null;
        Problem = "";
    }

    private void Tell()
    {
        Count();
        Changed?.Invoke();
    }

    private void Count()
    {
        int count = isListed ? List!.Count : listCount;
        int done = isListed ? List!.Count(s => current.Contains(s.Key)) : described.Count(current.Contains);
        Part = count == 0 ? 0 : (double)done / count;
        Progress = identity == null || !isWhole || Problem != "" ? "" : count == 0 ? Texts.ReadingSettings : Texts.ReadingSettingsAt(done, count);
    }

    // ---------------------------------------------------------------- one question after the other

    /// <summary>One round. It ends when all is read or was tried, or when it makes no sense to go on.</summary>
    private async Task ReadAsync()
    {
        await Task.Yield(); // so that running is this task before anything else happens
        tried.Clear();
        (isListTried, starts, failuresInRow, failure) = (false, 0, 0, "");
        while (Look() && failuresInRow < MaxFailuresInRow)
        {
            if (starts > MaxStartsInRound)
            {
                failure = Texts.SettingsKeepChanging;
                break;
            }

            if (Next() is { } next) await AskAsync(next);
            else if (!isListed && !isListRefused && !isListTried) await ListAsync();
            else break;
        }

        bool wasBadDue = isBadDue;
        isBadDue = false;
        if (identity == null) return;
        if (!HasWork)
        {
            (isWhole, pause) = (false, FirstPause);
            bad.Clear();
            Problem = isListRefused ? failure : List!.Select(s => Refusal(s.Key)).FirstOrDefault(r => r != null) ?? "";
            Tell();
            return;
        }

        if (failure != "") Problem = failure; // otherwise only those are left that wait for their pause
        Tell();

        // a question may be repeated: HS-07 is about commands that do something
        retry.Interval = pause;
        if (wasBadDue || failure != "") pause = pause * 2 < LongestPause ? pause * 2 : LongestPause;
        retry.Start();
    }

    /// <summary>Those that did not answer the last time come after all others.</summary>
    private string? Next()
    {
        IEnumerable<string> known = isListed ? first.Concat(List!.Select(s => s.Key)) : first;
        if (known.FirstOrDefault(k => IsOutdated(k) && !tried.Contains(k) && !bad.Contains(k)) is { } key) return key;
        if (!isBadDue || (!isListed && !isListTried && !isListRefused)) return null;
        return known.Concat(described).FirstOrDefault(k => IsOutdated(k) && !tried.Contains(k));
    }

    private async Task AskAsync(string key)
    {
        IBoxSession from = session!;
        asking = key;
        Answer<string> answer = await from.Settings.GetAsync(key);
        if (!Look() || session != from)
        {
            if (answer.Result.IsConnectionLost && answer.Result.Outcome == CommandOutcome.Unknown)
            {
                if (lostAt == key) bad.Add(key); // the question itself may be what ends the connection
                lostAt = key;
            }

            return;
        }

        bool isWanted = asking == key; // not after a change or a restart meanwhile
        asking = null;
        if (answer.Value == null && answer.Result is not { Outcome: CommandOutcome.Refused, ErrorCode: not BoxError.NotIdentified })
        {
            tried.Add(key);
            bad.Add(key);
            failuresInRow++;
            if (failure == "") failure = answer.Result.Message;
            return;
        }

        failuresInRow = 0;
        if (!isWanted) return; // it is asked for again
        if (answer.Value != null)
        {
            values[key] = answer.Value;
            refused.Remove(key);
        }
        else
        {
            values.Remove(key);
            refused[key] = answer.Result.Message;
        }

        current.Add(key);
        old.Remove(key);
        bad.Remove(key);
        Count();
        Answered?.Invoke(key);
    }

    /// <summary>The value of each setting is read right after its description.</summary>
    private async Task ListAsync()
    {
        (IBoxSession from, BoxIdentity? of) = (session!, box);
        Answer<IReadOnlyList<SettingInfo>> answer = await from.Settings.ListAsync((setting, count) => ui.InvokeAsync(() => AskListedAsync(from, setting.Key, count)));
        if (!Look() || session != from || box != of) return;
        if (answer.Value != null)
        {
            List = answer.Value;
            isListed = true;
            Tell();
            return;
        }

        isListTried = true;
        isListRefused = answer.Result is { Outcome: CommandOutcome.Refused, ErrorCode: not BoxError.NotIdentified };
        if (failure == "" || isListRefused) failure = answer.Result.Message;
    }

    private async Task AskListedAsync(IBoxSession from, string key, int count)
    {
        if (!Look() || session != from) return;
        listCount = count;
        while (failuresInRow < MaxFailuresInRow && Next() is { } preferred)
        {
            await AskAsync(preferred);
            if (!Look() || session != from) return;
        }

        described.Add(key);
        if (failuresInRow < MaxFailuresInRow && IsOutdated(key) && !tried.Contains(key) && !bad.Contains(key)) await AskAsync(key);
        Count();
    }
}
