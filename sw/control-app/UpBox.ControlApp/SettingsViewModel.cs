// SPDX-License-Identifier: GPL-3.0-or-later

using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The settings of one part of the box, for example of one Power Output.</summary>
public sealed partial class SettingGroup(string title, IReadOnlyList<SettingEntry> all) : ObservableObject
{
    public string Title { get; } = title;

    public IReadOnlyList<SettingEntry> All { get; } = all;

    [ObservableProperty]
    public partial IReadOnlyList<SettingEntry> Shown { get; internal set; } = [];

    /// <summary>What waits in this group, because only one group is visible at a time.</summary>
    [ObservableProperty]
    public partial string Mark { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsBad { get; private set; }

    internal void Count()
    {
        int changed = Shown.Count(s => s.IsChanged);
        IsBad = Shown.Any(s => s.Error != "");
        Mark = IsBad ? Texts.NotAccepted : changed > 0 ? Texts.Changed(changed) : Shown.Any(s => s.IsUnsaved) ? Texts.NotSaved : "";
    }
}

/// <summary>
/// The editor for the settings that the box itself lists (<c>:53</c>). There are two pages of it: one for the Rig
/// Profile and one for the Box Settings. A change waits in its field until <i>Apply</i>, then it works at once, and it
/// is kept over a power-off only after <i>Save to box</i> (#317, Q65).
/// </summary>
public sealed partial class SettingsViewModel : Page
{
    private const int Conflict = 22;

    private readonly BoxConnection connection;
    private readonly bool boxSettings;
    private IReadOnlyList<SettingInfo>? list;
    private List<SettingEntry> entries = [];
    private List<SettingGroup> groups = [];
    private List<SettingEntry> loadedOver = []; // not saved before the last load, and not changed since
    private BoxTarget? target;
    private bool isOpen, wasConnected, wasUnsaved, mustRead, cannotRead;

    private SettingsViewModel(BoxConnection connection, bool boxSettings)
        : base(boxSettings ? "box-settings" : "settings", boxSettings ? Texts.BoxSettingsPage : Texts.SettingsPage)
    {
        this.connection = connection;
        this.boxSettings = boxSettings;
        connection.Changed += Refresh;
        connection.SettingsChangedElsewhere += () =>
        {
            mustRead = true;
            _ = ReadAsync();
        };
        connection.ProfileLoaded += () =>
        {
            loadedOver = [.. entries.Where(e => e.IsUnsaved)];
            mustRead = true;
            _ = ReadAsync();
        };

        // the load stores the Rig Profile only, and the one mark of the box stays while a Box Setting is not saved
        if (!boxSettings) connection.ProfileStored += () =>
        {
            foreach (SettingEntry entry in loadedOver) entry.IsUnsaved = false;
            loadedOver = [];
        };
        Refresh();
    }

    public static SettingsViewModel ForRigProfile(BoxConnection connection) => new(connection, false);

    public static SettingsViewModel ForBox(BoxConnection connection) => new(connection, true);

    public string Introduction => boxSettings ? Texts.BoxSettingsIntroduction : Texts.SettingsIntroduction;

    public IEnumerable<SettingEntry> Entries => entries;

    /// <summary>Those with something to show.</summary>
    [ObservableProperty]
    public partial IReadOnlyList<SettingGroup> Groups { get; private set; } = [];

    [ObservableProperty]
    public partial SettingGroup? SelectedGroup { get; set; }

    /// <summary>Set by the window for all pages.</summary>
    [ObservableProperty]
    public partial bool IsAdvanced { get; set; }

    /// <summary>All values were read from this box at least once.</summary>
    [ObservableProperty]
    public partial bool IsReady { get; private set; }

    /// <summary>Why there is nothing to edit.</summary>
    [ObservableProperty]
    public partial string Waiting { get; private set; } = "";

    /// <summary>What the last action did, or why the settings could not be read.</summary>
    [ObservableProperty]
    public partial string Result { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsResultBad { get; private set; }

    /// <summary>The changes that are not applied yet. Empty for none.</summary>
    [ObservableProperty]
    public partial string Pending { get; private set; } = "";

    /// <summary>What to know before the changes are applied, because another program uses the box. Empty while nothing is asked.</summary>
    [ObservableProperty]
    public partial string Question { get; private set; } = "";

    [ObservableProperty]
    public partial string ApplyText { get; private set; } = Texts.Apply(0);

    /// <summary>The box runs with settings that it would lose at power-off.</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SaveCommand))]
    public partial bool IsUnsaved { get; private set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ApplyCommand), nameof(ApplyNowCommand), nameof(DiscardCommand))]
    private partial int ChangedCount { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ApplyCommand), nameof(ApplyNowCommand), nameof(DiscardCommand), nameof(SaveCommand), nameof(ReadAgainCommand))]
    private partial bool IsBusy { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ApplyCommand), nameof(ApplyNowCommand), nameof(SaveCommand), nameof(ReadAgainCommand))]
    private partial bool IsConnected { get; set; }

    private bool CanApply => IsConnected && !IsBusy && ChangedCount > 0;

    private bool CanDiscard => !IsBusy && ChangedCount > 0;

    private bool CanSave => IsConnected && !IsBusy && IsUnsaved;

    private bool CanRead => IsConnected && !IsBusy;

    /// <summary>The values can have changed elsewhere since the page was open last, so they are read again.</summary>
    public override void Opened()
    {
        isOpen = mustRead = true;
        _ = ReadAsync();
    }

    public override void Closed() => isOpen = false;

    partial void OnIsAdvancedChanged(bool value) => ShowGroups();

    private void Refresh()
    {
        if (connection.Target is { } now && now != target)
        {
            target = now;
            Show(null);
            (Result, IsResultBad, wasUnsaved) = ("", false, false);
        }

        if (!connection.IsShared) Question = "";

        BoxSnapshot? snapshot = connection.Snapshot;
        IsConnected = snapshot is { IsConnected: true };
        if (IsConnected && !wasConnected) mustRead = true;
        wasConnected = IsConnected;

        if (IsConnected && snapshot!.Get(Polls.Status)?.Value is { } status)
        {
            // The box keeps one mark for all its settings. When it goes, everything is saved, or lost by a restart.
            bool unsaved = status.Flags.HasFlag(BoxFlags.SettingsNotSaved);
            if (wasUnsaved && !unsaved) ForgetUnsaved();
            IsUnsaved = wasUnsaved = unsaved;
        }

        if (connection.Target == null) IsReady = false;
        Waiting = IsReady ? "" : IsConnected ? Texts.ReadingSettings : Texts.SettingsNeedABox;
        _ = ReadAsync();
    }

    // ---------------------------------------------------------------- reading

    [RelayCommand(CanExecute = nameof(CanRead))]
    private Task ReadAgainAsync()
    {
        mustRead = true;
        return ReadAsync();
    }

    private async Task ReadAsync()
    {
        while (mustRead && isOpen && CanRead)
        {
            mustRead = false;
            IsBusy = true;
            try { await ReadOnceAsync(connection.Session!); }
            finally { IsBusy = false; }
        }
    }

    /// <summary>One question after the other, so that a stop of the user never waits behind more than one of them.</summary>
    private async Task ReadOnceAsync(IBoxSession session)
    {
        Answer<IReadOnlyList<SettingInfo>> answer = await session.Settings.ListAsync();
        if (connection.Session != session) return;
        if (answer.Value == null)
        {
            CannotRead(answer.Result.Message);
            return;
        }

        if (!ReferenceEquals(answer.Value, list)) Show(answer.Value);
        List<SettingEntry> reading = entries;
        foreach (SettingEntry entry in reading)
        {
            Answer<string> value = await session.Settings.GetAsync(entry.Key);
            if (connection.Session != session) return;
            if (value.Value == null)
            {
                CannotRead(value.Result.Message);
                return;
            }

            entry.Read(value.Value);
        }

        if (cannotRead) (Result, IsResultBad, cannotRead) = ("", false, false);
        IsReady = true;
        Waiting = "";
        Count();
    }

    private void CannotRead(string why)
    {
        if (!IsConnected) return; // the head of the window says so, and it is tried again after the connection
        (Result, IsResultBad, cannotRead) = (Texts.CannotRead(why), true, true);
        if (!IsReady) Waiting = Texts.CannotRead(why);
    }

    private void Show(IReadOnlyList<SettingInfo>? settings)
    {
        list = settings;
        IsReady = false;
        entries = [.. (settings ?? []).Where(s => s.Scope == SettingScope.Box == boxSettings).Select(s => new SettingEntry(s))];
        groups = [.. entries.GroupBy(e => SettingTexts.Group(e.Key)).OrderBy(g => g.Key.Order)
            .Select(g => new SettingGroup(g.Key.Title, [.. g.OrderBy(e => e.Order).ThenBy(e => e.Key, StringComparer.Ordinal)]))];
        foreach (SettingEntry entry in entries)
        {
            entry.PropertyChanged += (_, e) =>
            {
                if (IsReady && e.PropertyName is nameof(SettingEntry.IsChanged) or nameof(SettingEntry.Error) or nameof(SettingEntry.IsUnsaved)) Count();
            };
        }

        ShowGroups();
    }

    private void ShowGroups()
    {
        SettingGroup? selected = SelectedGroup;
        foreach (SettingGroup group in groups) group.Shown = IsAdvanced ? group.All : [.. group.All.Where(s => !s.IsAdvanced)];
        Groups = [.. groups.Where(g => g.Shown.Count > 0)];
        SelectedGroup = selected != null && Groups.Contains(selected) ? selected : Groups.FirstOrDefault();
        Count();
    }

    private void Count()
    {
        foreach (SettingGroup group in groups) group.Count();
        ChangedCount = entries.Count(e => e.IsChanged);
        ApplyText = Texts.Apply(ChangedCount);
        Pending = Texts.Pending(ChangedCount, IsAdvanced ? 0 : entries.Count(e => e.IsChanged && e.IsAdvanced));
    }

    // ---------------------------------------------------------------- changing

    [RelayCommand(CanExecute = nameof(CanApply))]
    private async Task ApplyAsync()
    {
        if (connection.IsShared) Question = Texts.SharedChange;
        else await ApplyNowAsync();
    }

    [RelayCommand]
    private void CancelApply() => Question = "";

    [RelayCommand(CanExecute = nameof(CanApply))]
    private async Task ApplyNowAsync()
    {
        Question = "";
        IBoxSession session = connection.Session!;
        IsBusy = true;
        int applied = 0;
        string problem = "";
        var others = new Dictionary<SettingEntry, SettingEntry>(); // the box names the other setting of a conflict
        foreach (SettingEntry entry in entries.Where(e => !e.IsChanged)) entry.Refuse(""); // of the last conflict
        try
        {
            // A setting can wait for another one of the same list, for example a lower running current for a lower
            // holding current. So those in conflict are sent again after the others, as long as that changes something.
            List<SettingEntry> todo = [.. entries.Where(e => e is { IsChanged: true, Value: not null })];
            for (bool progress = true; progress && todo.Count > 0 && problem == "";)
            {
                progress = false;
                var again = new List<SettingEntry>();
                foreach (SettingEntry entry in todo)
                {
                    string value = entry.Value ?? ""; // of now: it may have been typed on
                    if (!entry.IsChanged || entry.Value == null) continue;
                    SettingResult result = await connection.SetAsync(entry.Key, value);
                    if (connection.Session != session) return;
                    if (result.IsDone)
                    {
                        progress = true;
                        applied++;
                        entry.Read(value);
                        entry.IsUnsaved = IsUnsaved = true;
                        loadedOver.Remove(entry);
                        continue;
                    }

                    SettingEntry? other = null;
                    if (result.ErrorCode == Conflict)
                    {
                        again.Add(entry);
                        other = entries.FirstOrDefault(e => e != entry && e.Key == result.KeyAtFault);
                    }

                    if (other != null) others[entry] = other;
                    entry.Refuse(other == null ? Reason(entry, result) : ConflictOf(entry, other));
                    if (result.Outcome != CommandOutcome.Unknown && IsConnected) continue;
                    problem = entry.Name + ": " + Reason(entry, result);
                    mustRead = true; // what the box has now is not known
                    break;
                }

                todo = again;
            }

            foreach (SettingEntry entry in todo)
            {
                if (others.TryGetValue(entry, out SettingEntry? other) && other.Error == "") other.Refuse(Texts.InTheWayOf(entry.Name));
            }

            int refused = entries.Count(e => e.IsChanged && e.Error != "");
            (Result, IsResultBad) = (Texts.Applied(applied, refused, problem), refused > 0 || problem != "");
        }
        finally
        {
            IsBusy = false;
            Count();
        }

        await ReadAsync();
    }

    private string ConflictOf(SettingEntry entry, SettingEntry other)
    {
        SettingGroup group = groups.First(g => g.All.Contains(other));
        return Texts.ConflictWith(other.Name, other.InBox, group.All.Contains(entry) ? null : group.Title, other.IsAdvanced && !IsAdvanced);
    }

    /// <summary>The library puts the key in front, which the field does not need.</summary>
    private static string Reason(SettingEntry entry, SettingResult result) =>
        result.Message.StartsWith(entry.Key + ": ", StringComparison.Ordinal) ? result.Message[(entry.Key.Length + 2)..] : result.Message;

    [RelayCommand(CanExecute = nameof(CanDiscard))]
    private void Discard()
    {
        Question = "";
        foreach (SettingEntry entry in entries) entry.Undo();
        (Result, IsResultBad) = ("", false);
    }

    /// <summary>Only after a click of the user (HS-11).</summary>
    [RelayCommand(CanExecute = nameof(CanSave))]
    private async Task SaveAsync()
    {
        IBoxSession session = connection.Session!;
        IsBusy = true;
        try
        {
            CommandResult result = await connection.ExecuteAsync(":23#");
            if (connection.Session != session) return;
            (Result, IsResultBad) = result.IsDone ? (Texts.Saved, false) : (Texts.SaveFailed(result.Message), true);
            if (!result.IsDone) return;
            ForgetUnsaved();
            IsUnsaved = false; // until the box says otherwise
        }
        finally
        {
            IsBusy = false;
        }

        await ReadAsync();
    }

    private void ForgetUnsaved()
    {
        foreach (SettingEntry entry in entries) entry.IsUnsaved = false;
    }
}
