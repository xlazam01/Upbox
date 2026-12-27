// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The settings of the connected box, read once for all pages (#511). It starts by itself after each connection and each
/// restart of the box, and again when settings may have changed. One question is on its way at a time, so that nothing
/// else waits behind more than one of them. Use it on the UI thread only.
/// </summary>
public sealed partial class SettingsReadout : ObservableObject
{
    public const string BoxNameKey = "box.name";

    private static readonly TimeSpan FirstPause = TimeSpan.FromSeconds(1), LongestPause = TimeSpan.FromSeconds(15);

    private readonly BoxConnection connection;
    private readonly Dictionary<string, string> values = [], refused = []; // by key; the reasons
    private readonly HashSet<string> current = []; // answered since all or this one may have changed
    private readonly HashSet<string> old = []; // from before a loss or a restart
    private readonly HashSet<string> described = []; // while the list is read
    private readonly List<string> first = [BoxNameKey]; // before the list and all others
    private readonly DispatcherTimer retry;
    private BoxTarget? target;
    private IBoxSession? session;
    private BoxIdentity? box, identity; // whose values these are, and since when: another object after each identification
    private string? asking; // null also if its answer is no longer good
    private bool isListed, isListRefused, isWhole, isStuck;
    private TimeSpan pause = FirstPause;
    private int listCount;
    private Task running = Task.CompletedTask;

    internal SettingsReadout(BoxConnection connection)
    {
        this.connection = connection;
        retry = new(FirstPause, DispatcherPriority.Background, (_, _) => Start());
        retry.Stop(); // that constructor starts it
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
        current.Clear();
        refused.Clear();
        asking = null;
        (isWhole, isListRefused) = (true, false);
        Begin();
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

    /// <summary>One setting may have changed.</summary>
    internal void ReadAgain(string key)
    {
        current.Remove(key);
        if (asking == key) asking = null;
        Start();
    }

    /// <summary>Looks at the connection.</summary>
    internal void Refresh()
    {
        if (Look() && !retry.IsEnabled) Start();
    }

    private void Begin()
    {
        (Problem, isStuck, pause) = ("", false, FirstPause);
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
            retry.Stop();
            if (isChanged) Outdate();
        }
        else if (session != connection.Session || !ReferenceEquals(identity, now.Identity))
        {
            isChanged = true;
            if (box != null && box != now.Identity) Forget(); // another box, or another firmware in it
            (session, identity, box) = (connection.Session, now.Identity, now.Identity);
            (isListed, isListRefused, isWhole, pause) = (false, false, true, FirstPause);
            retry.Stop();
            Outdate();
        }

        if (isChanged) Tell();
        return identity != null;
    }

    private void Forget()
    {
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
        (Problem, isStuck) = ("", false);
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

    private async Task ReadAsync()
    {
        await Task.Yield(); // so that running is this task before anything else happens
        while (Look())
        {
            string? failure = null;
            if (first.Find(IsOutdated) is { } preferred) failure = await AskAsync(preferred);
            else if (isListRefused) return;
            else if (!isListed) failure = await ListAsync();
            else if (List!.FirstOrDefault(s => IsOutdated(s.Key)) is { } next) failure = await AskAsync(next.Key);
            else
            {
                (isWhole, pause) = (false, FirstPause);
                Problem = List!.Select(s => Refusal(s.Key)).FirstOrDefault(r => r != null) ?? "";
                Tell();
                if (HasWork) continue; // a page wants more now
                return;
            }

            if (failure == null)
            {
                if (!isStuck) continue;
                (Problem, isStuck) = ("", false);
                Tell();
                continue;
            }

            Problem = failure;
            Tell();
            if (isListRefused) continue; // asking again would change nothing

            // a question may be repeated: HS-07 is about commands that do something
            (isStuck, retry.Interval) = (true, pause);
            pause = pause * 2 < LongestPause ? pause * 2 : LongestPause;
            retry.Start();
            return;
        }
    }

    /// <summary>Null if there is an answer, or if the question has lost its meaning. Otherwise what went wrong.</summary>
    private async Task<string?> AskAsync(string key)
    {
        (IBoxSession from, BoxIdentity? since) = (session!, identity);
        asking = key;
        Answer<string> answer = await from.Settings.GetAsync(key);
        if (!Look() || session != from || !ReferenceEquals(identity, since) || asking != key) return null; // the loop goes on with what is needed now
        asking = null;
        if (answer.Value != null)
        {
            values[key] = answer.Value;
            refused.Remove(key);
        }
        else if (answer.Result is { Outcome: CommandOutcome.Refused, ErrorCode: not BoxError.NotIdentified })
        {
            values.Remove(key);
            refused[key] = answer.Result.Message;
        }
        else return answer.Result.Message;

        current.Add(key);
        old.Remove(key);
        Count();
        Answered?.Invoke(key);
        return null;
    }

    /// <summary>As <see cref="AskAsync"/>. The value of each setting is read right after its description.</summary>
    private async Task<string?> ListAsync()
    {
        (IBoxSession from, BoxIdentity? of) = (session!, box);
        Answer<IReadOnlyList<SettingInfo>> answer = await from.Settings.ListAsync((setting, count) => Dispatcher.UIThread.InvokeAsync(() => AskListedAsync(from, setting.Key, count)));
        if (!Look() || session != from || box != of) return null;
        if (answer.Value != null)
        {
            List = answer.Value;
            isListed = true;
            Tell();
            return null;
        }

        isListRefused = answer.Result is { Outcome: CommandOutcome.Refused, ErrorCode: not BoxError.NotIdentified };
        return answer.Result.Message;
    }

    private async Task AskListedAsync(IBoxSession from, string key, int count)
    {
        if (!Look() || session != from) return;
        listCount = count;
        while (first.Find(IsOutdated) is { } preferred)
        {
            if (await AskAsync(preferred) != null || !Look() || session != from) return; // the loop asks again
        }

        if (IsOutdated(key) && await AskAsync(key) != null) return;
        described.Add(key);
        Count();
    }
}
