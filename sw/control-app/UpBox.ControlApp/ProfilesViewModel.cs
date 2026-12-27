// SPDX-License-Identifier: GPL-3.0-or-later

using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The library of Rig Profiles: a folder with one file per Rig (#383). It changes the box only by a load (#384) and a
/// file only by an update, each after the user has seen the changes and said yes (#317, Q66). The disk is used in the background, because a network
/// folder can take long and <i>Stop all motion</i> must work meanwhile.
/// </summary>
public sealed partial class ProfilesViewModel : Page
{
    private enum Question
    {
        None,
        SaveNew,
        Rename,
        Duplicate,
    }

    /// <summary>The settings that run in a box now, as a profile.</summary>
    private sealed record Running(RigProfile Profile, IReadOnlyList<SettingInfo> Known, ActiveProfile? Active);

    /// <summary>A load without an answer: the box has the old profile or the whole new one.</summary>
    /// <param name="WasAsked">The box was asked and did not tell which.</param>
    /// <param name="IsWaiting">The next question is not due yet.</param>
    private sealed record UnsureLoad(BoxTarget Target, ProfileLoadPlan Plan, bool WasAsked = false, bool IsWaiting = false);

    private static readonly TimeSpan AskAgainAfter = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan ListWithin = TimeSpan.FromSeconds(10); // with an older driver it takes 5 s

    private static readonly ProfileOther Box = new(ProfileTexts.TheBox, null);

    private readonly BoxConnection connection;
    private readonly Log log;
    private readonly Preferences preferences;
    private readonly Desktop desktop;
    private readonly string usualFolder;
    private readonly Dictionary<string, string> typedNotes = []; // not saved, by path, of files that are not in the list as they were
    private ProfileLibrary library;
    private BoxTarget? target, motorsOf;
    private UnsureLoad? unsure;
    private string[] toHome = []; // the motors behind Motors
    private ActiveProfile? active;
    private ProfileEntry? comparedWith; // null also for the box
    private bool isOpen, mustRead, isShowing, wasConnected, wasModified;
    private string? select; // the path of the file to select when the list was read
    private int activeQuestions;

    /// <param name="usualFolder">The library until the user chooses another folder.</param>
    public ProfilesViewModel(BoxConnection connection, Log log, Preferences preferences, Desktop desktop, string usualFolder)
        : base("profiles", ProfileTexts.Page)
    {
        this.connection = connection;
        this.log = log;
        this.preferences = preferences;
        this.desktop = desktop;
        this.usualFolder = usualFolder;
        library = MakeLibrary();
        Folder = library.Folder;
        connection.Changed += Refresh;
        connection.SettingChanged += _ => AskActive();
        connection.ProfileLoaded += AskActive;
        connection.SettingsChangedElsewhere += AskActive;
        Refresh();
    }

    [ObservableProperty]
    public partial string Folder { get; private set; }

    [ObservableProperty]
    public partial IReadOnlyList<ProfileEntry> Entries { get; private set; } = [];

    /// <summary>Why <see cref="Entries"/> is empty, if it is.</summary>
    [ObservableProperty]
    public partial string EmptyText { get; private set; } = ProfileTexts.Reading;

    [ObservableProperty]
    public partial bool IsFolderBad { get; private set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(LoadCommand), nameof(UpdateCommand), nameof(RenameCommand), nameof(DuplicateCommand), nameof(SaveNotesCommand), nameof(CompareCommand))]
    public partial ProfileEntry? Selected { get; set; }

    /// <summary>Reads the folder in the background. A test can make it slow, as a network folder is.</summary>
    public Func<ProfileLibrary, Task<IReadOnlyList<ProfileFile>>> ListFolder { get; set; } = library => Task.Run(library.List);

    /// <summary>Which profile the box runs with.</summary>
    [ObservableProperty]
    public partial string ActiveText { get; private set; } = "";

    /// <summary>What the last action did, or why it failed.</summary>
    [ObservableProperty]
    public partial string Result { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsResultBad { get; private set; }

    /// <summary>The box, and all other profiles that can be read.</summary>
    [ObservableProperty]
    public partial IReadOnlyList<ProfileOther> Others { get; private set; } = [Box];

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(CompareCommand))]
    public partial ProfileOther? Other { get; set; } = Box;

    /// <summary>Null while there is none to show.</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SaveUpdateCommand), nameof(ConfirmLoadCommand))]
    [NotifyPropertyChangedFor(nameof(LoadWarning))]
    public partial ProfileComparison? Comparison { get; private set; }

    /// <summary>What to know before a load, because another program uses the box. Empty for nothing.</summary>
    public string LoadWarning => Comparison is { IsLoad: true } && connection.IsShared ? Texts.SharedChange : "";

    /// <summary>The motors to home or sync after the last load, until the user has read them. Empty for none.</summary>
    [ObservableProperty]
    public partial IReadOnlyList<string> Motors { get; private set; } = [];

    /// <summary>What the name is for. Empty while no name is asked for.</summary>
    [ObservableProperty]
    public partial string NameTitle { get; private set; } = "";

    [ObservableProperty]
    public partial string NewName { get; set; } = "";

    /// <summary>Why the name is not possible.</summary>
    [ObservableProperty]
    public partial string NameProblem { get; private set; } = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ConfirmNameCommand))]
    private partial Question Asked { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SaveNewCommand), nameof(UpdateCommand), nameof(SaveUpdateCommand), nameof(RenameCommand), nameof(DuplicateCommand),
        nameof(SaveNotesCommand), nameof(CompareCommand), nameof(ConfirmNameCommand), nameof(ReadAgainCommand), nameof(ChooseFolderCommand), nameof(ShowFolderCommand),
        nameof(CancelNameCommand), nameof(CloseComparisonCommand), nameof(LoadCommand), nameof(ConfirmLoadCommand))]
    private partial bool IsBusy { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SaveNewCommand), nameof(UpdateCommand), nameof(CompareCommand), nameof(ConfirmNameCommand), nameof(LoadCommand), nameof(ConfirmLoadCommand))]
    private partial bool IsConnected { get; set; }

    private bool IsIdle => !IsBusy;

    private bool CanSaveNew => IsIdle && IsConnected;

    private bool CanEdit => IsIdle && Selected is { IsDamaged: false };

    private bool CanUpdate => CanEdit && IsConnected;

    private bool CanSaveUpdate => CanEdit && Comparison is { IsUpdate: true };

    private bool CanConfirmLoad => CanUpdate && Comparison is { IsLoad: true };

    private bool CanSaveNotes => CanEdit && Selected!.IsNotesChanged;

    private bool CanCompare => CanEdit && (Other?.Entry != null || IsConnected);

    private bool CanConfirmName => IsIdle && Asked != Question.None && (Asked != Question.SaveNew || IsConnected);

    /// <summary>The files can have changed since the page was open last.</summary>
    public override void Opened()
    {
        isOpen = mustRead = true;
        AskActive();
        _ = ReadAndSettleAsync();
    }

    public override void Closed() => isOpen = false;

    private ProfileLibrary MakeLibrary() => string.IsNullOrWhiteSpace(preferences.ProfileFolder) ? new(usualFolder, isUsual: true) : new(preferences.ProfileFolder, isUsual: false);

    // ---------------------------------------------------------------- the box

    private void Refresh()
    {
        if (target != connection.Target)
        {
            target = connection.Target;
            if (Comparison != null) Comparison = null; // it can be with the box before
            if (Asked == Question.SaveNew) CancelName();
            if (target != null && target != motorsOf) CloseMotors(); // they are not at this box
        }

        BoxSnapshot? now = connection.Snapshot;
        IsConnected = now is { IsConnected: true };
        OnPropertyChanged(nameof(LoadWarning));
        bool modified = IsConnected && now!.Get(Polls.Status)?.Value is { } status && status.Flags.HasFlag(BoxFlags.ProfileChanged);
        if (IsConnected != wasConnected || modified != wasModified || !IsConnected) AskActive();
        (wasConnected, wasModified) = (IsConnected, modified);
        _ = SettleLoadAsync();
    }

    private void AskActive() => _ = AskActiveAsync();

    private async Task AskActiveAsync()
    {
        int question = ++activeQuestions;
        if (!IsConnected)
        {
            (active, ActiveText) = (null, ProfileTexts.NeedsBox);
            return;
        }

        if (!isOpen) return; // asked when the page is opened
        Answer<ActiveProfile> answer = await connection.Session!.ReadActiveProfileAsync();
        if (question != activeQuestions) return; // a newer one is on its way
        ShowActive(answer);
    }

    private void ShowActive(Answer<ActiveProfile> answer)
    {
        active = answer.Value;
        ActiveText = answer switch
        {
            { Value: { } profile } => ProfileTexts.Active(profile),
            { Result.ErrorCode: BoxError.UnknownCommand } => ProfileTexts.NotInFirmware,
            _ => ProfileTexts.CannotAskActive(answer.Result.Message),
        };
    }

    /// <summary>
    /// The settings from the readout of all pages. The CRC of the box tells whether they belong together and are still
    /// right: another program can change one meanwhile. If not, they are read again.
    /// </summary>
    private async Task<Running> ReadBoxAsync()
    {
        const int Tries = 4; // the first one with what is known already
        IBoxSession session = connection.Session ?? throw new ProfileLibraryException(ProfileTexts.BoxGone);

        // the box runs with the defaults then, and a profile of them could replace a good one
        if (session.Snapshot.Get(Polls.Status)?.Value is { } status && status.Flags.HasFlag(BoxFlags.SafeMode)) throw new ProfileLibraryException(ProfileTexts.SafeMode);

        SettingsReadout readout = connection.Settings;
        for (int i = 0; i < Tries; i++)
        {
            bool isRead = i == 0 ? await readout.FinishAsync() : await readout.ReadAgainAsync();
            if (connection.Session != session) break;
            if (!isRead) throw new ProfileLibraryException(Texts.CannotRead(readout.Problem != "" ? readout.Problem : session.Snapshot.Problem ?? ""));
            IReadOnlyList<SettingInfo> known = readout.List!;
            var values = known.Where(s => s.Scope == SettingScope.RigProfile).ToDictionary(s => s.Key, s => readout.Last(s.Key)!);
            RigProfile profile = RigProfile.Create("box", known, values);
            Answer<ActiveProfile> now = await session.ReadActiveProfileAsync();
            if (connection.Session != session) break;
            if (now.Result.ErrorCode == BoxError.UnknownCommand) // older firmware, which cannot tell that the first ones are right
            {
                if (i == 0) continue;
                return new(profile, known, null);
            }

            if (Value(now, ProfileTexts.CannotAskActive).Crc == profile.Crc(known)) return new(profile, known, now.Value);
        }

        throw new ProfileLibraryException(connection.Session == session ? ProfileTexts.SettingsKeepChanging : ProfileTexts.BoxGone);

        T Value<T>(Answer<T> answer, Func<string, string> problem)
            where T : class
        {
            if (connection.Session != session) throw new ProfileLibraryException(ProfileTexts.BoxGone);
            return answer.Value ?? throw new ProfileLibraryException(problem(answer.Result.Message));
        }
    }

    // ---------------------------------------------------------------- the list

    [RelayCommand(CanExecute = nameof(IsIdle))]
    private Task ReadAgainAsync()
    {
        (Result, IsResultBad, mustRead) = ("", false, true);
        return ReadAndSettleAsync();
    }

    /// <summary>The question about a load can have been due while the folder was read.</summary>
    private async Task ReadAndSettleAsync()
    {
        await ReadAsync();
        await SettleLoadAsync(isAfterAction: true);
    }

    private async Task ReadAsync()
    {
        while (mustRead && isOpen && IsIdle)
        {
            mustRead = false;
            IsBusy = true;
            try { Show(await ListFolder(library)); }
            catch (Exception e) // no such folder, or no right to see it
            {
                Selected = null;
                Show([]);
                (EmptyText, IsFolderBad) = (ProfileTexts.CannotReadFolder(e.Message), true);
            }
            finally { IsBusy = false; }
        }
    }

    /// <summary>
    /// A file that is as it was keeps its entry, so nothing on the page changes. Notes that are not saved yet are kept
    /// while the app runs, also while their file is damaged, away or in a folder that is not shown. A table or question
    /// ends only if one of its files is another one now, and then the user is told why.
    /// </summary>
    private void Show(IReadOnlyList<ProfileFile> files)
    {
        ProfileEntry? before = Selected;
        string? path = select ?? before?.File.Path;
        select = null;
        foreach (ProfileEntry entry in Entries.Where(e => e.IsNotesChanged)) typedNotes[entry.File.Path] = entry.Notes;
        List<ProfileEntry> entries = [];
        foreach (ProfileFile file in files)
        {
            string? notes = null;
            if (file.Profile != null) typedNotes.Remove(file.Path, out notes); // the entry has them now
            ProfileEntry entry = Entries.FirstOrDefault(e => e.File.HasContentOf(file)) ?? new(file);
            if (notes != null) entry.Notes = notes;
            entries.Add(entry);
        }

        isShowing = true; // the list box selects nothing for a moment when it gets other entries
        try
        {
            if (!entries.SequenceEqual(Entries)) Entries = entries;
            Selected = Entries.FirstOrDefault(e => e.File.Path == path) ?? Entries.FirstOrDefault();
        }
        finally { isShowing = false; }

        (EmptyText, IsFolderBad) = (ProfileTexts.Empty, false);
        ProfileEntry? gone = before != null && before != Selected ? before
            : Comparison != null && comparedWith != null && !Entries.Contains(comparedWith) ? comparedWith : null;
        if (gone != null)
        {
            bool isWaitedFor = Comparison != null || Asked is Question.Rename or Question.Duplicate;
            EndSelected();
            if (isWaitedFor && Result == "") (Result, IsResultBad) = (ProfileTexts.ChangedMeanwhile(gone.FileName), true);
        }

        ShowOthers();
    }

    /// <summary>What was shown or asked about the selected profile.</summary>
    private void EndSelected()
    {
        Comparison = null;
        if (Asked != Question.SaveNew) CancelName();
    }

    private void ShowOthers()
    {
        string? path = Other?.Entry?.File.Path;
        List<ProfileOther> others = [Box, .. Entries.Where(e => e != Selected && !e.IsDamaged).Select(e => new ProfileOther(e.Name, e))];
        if (!others.SequenceEqual(Others)) Others = others;
        Other = Others.FirstOrDefault(o => o.Entry?.File.Path == path) ?? Box;
    }

    partial void OnSelectedChanged(ProfileEntry? oldValue, ProfileEntry? newValue)
    {
        if (oldValue != null) oldValue.PropertyChanged -= OnSelectedNotes;
        if (newValue != null) newValue.PropertyChanged += OnSelectedNotes;
        if (isShowing) return; // Show does the rest
        EndSelected();
        ShowOthers();
    }

    private void OnSelectedNotes(object? sender, EventArgs e) => SaveNotesCommand.NotifyCanExecuteChanged();

    // ---------------------------------------------------------------- the folder

    [RelayCommand(CanExecute = nameof(IsIdle))]
    private Task ChooseFolderAsync() => DoAsync("choose folder", async () =>
    {
        string? chosen;
        try { chosen = await desktop.AskForFolder(library.Folder); }
        catch (Exception e) when (e is not ProfileLibraryException) { throw new InvalidOperationException(ProfileTexts.NoFolderDialog, e); }
        if (chosen == null) return;
        preferences.ProfileFolder = chosen;
        preferences.Save();
        library = MakeLibrary();
        Folder = library.Folder;
        Selected = null;
    });

    [RelayCommand(CanExecute = nameof(IsIdle))]
    private Task ShowFolderAsync() => DoAsync("show folder", async () =>
    {
        await Task.Run(library.MakeFolder);
        bool shown;
        try { shown = await desktop.ShowFolder(library.Folder); }
        catch (Exception e) { throw new InvalidOperationException(ProfileTexts.CannotShowFolder, e); }
        if (!shown) throw new ProfileLibraryException(ProfileTexts.CannotShowFolder);
    });

    /// <summary>
    /// Runs an action of the user and says why it failed, whatever happened: nothing around a file may end the app. The
    /// log gets no path and no message, because they can have the name of the user and the log goes into reports.
    /// </summary>
    private async Task DoAsync(string what, Func<Task> action)
    {
        IsBusy = true;
        (Result, IsResultBad) = ("", false);
        try { await action(); }
        catch (Exception e)
        {
            log.Write("Rig Profiles, " + what + ": " + (e.InnerException ?? e).GetType().Name);
            (Result, IsResultBad) = (ProfileTexts.Failed(e.Message), true);
        }
        finally { IsBusy = false; }

        mustRead = true; // also after a failure, which can come from a change of the file
        await ReadAndSettleAsync();
    }

    private void Done(string result, string forLog)
    {
        Result = result;
        log.Write("Rig Profiles, " + forLog);
    }

    // ---------------------------------------------------------------- questions for a name

    [RelayCommand(CanExecute = nameof(CanSaveNew))]
    private void SaveNew() => Ask(Question.SaveNew, ProfileTexts.NameTitleNew, active?.Name ?? "");

    [RelayCommand(CanExecute = nameof(CanEdit))]
    private void Rename() => Ask(Question.Rename, ProfileTexts.NameTitleRename, Selected!.Name);

    [RelayCommand(CanExecute = nameof(CanEdit))]
    private void Duplicate() => Ask(Question.Duplicate, ProfileTexts.NameTitleDuplicate, Selected!.Name);

    private void Ask(Question question, string title, string name)
    {
        Comparison = null;
        (Result, IsResultBad) = ("", false);
        (NewName, NameProblem, NameTitle, Asked) = (name, "", title, question);
    }

    /// <summary>Not while the answer is carried out: the file would be written all the same.</summary>
    [RelayCommand(CanExecute = nameof(IsIdle))]
    private void CancelName() => (NameTitle, NameProblem, Asked) = ("", "", Question.None);

    [RelayCommand(CanExecute = nameof(CanConfirmName))]
    private Task ConfirmNameAsync()
    {
        string name = (NewName ?? "").Trim();
        Question question = Asked;
        ProfileEntry? entry = Selected;
        ProfileLibrary into = library;
        NameProblem = "";
        return DoAsync(question.ToString(), async () =>
        {
            try
            {
                switch (question)
                {
                    case Question.SaveNew:
                        RigProfile.Create(name, [], new Dictionary<string, string>()); // a wrong name is told before the box is read
                        await Task.Run(() => into.CheckIsFree(name));
                        Running box = await ReadBoxAsync();

                        // a copy of the profile in the box keeps its revision, as with upbox.py
                        int revision = box.Active is { Revision: { } loaded } now && now.Name == name ? checked(loaded + (now.IsModified ? 1 : 0)) : 1;
                        await AddAsync(RigProfile.Create(name, box.Known, box.Profile.Settings, revision));
                        break;
                    case Question.Duplicate:
                        await AddAsync(entry!.Profile!.WithName(name));
                        break;
                    default:
                        if (name == entry!.Name) break;
                        select = await Task.Run(() => into.Rename(entry.File, name));
                        if (entry.IsNotesChanged) typedNotes[select] = entry.Notes;
                        entry.ForgetNotes(); // they go with the profile, not with the old name of the file
                        Done(ProfileTexts.Renamed(name, Path.GetFileName(select)), "renamed");
                        break;
                }

                CancelName();
            }
            catch (RigProfileException e) when (e.Key == "name") { NameProblem = ProfileTexts.BadName; }
            catch (ProfileLibraryException e) when (e.IsAboutName) { NameProblem = e.Message; }
        });

        async Task AddAsync(RigProfile profile)
        {
            select = await Task.Run(() => into.Add(profile));
            Done(ProfileTexts.Saved(name, profile.Revision, Path.GetFileName(select)), "saved a new file, revision " + profile.Revision);
        }
    }

    // ---------------------------------------------------------------- one profile

    [RelayCommand(CanExecute = nameof(CanSaveNotes))]
    private Task SaveNotesAsync()
    {
        ProfileEntry entry = Selected!;
        return DoAsync("save notes", async () =>
        {
            RigProfile changed = entry.Profile!.WithNotes(entry.PlainNotes);
            await Task.Run(() => ProfileLibrary.Update(entry.File, changed));
            Done(ProfileTexts.NotesSaved(entry.Name), "saved notes");
        });
    }

    [RelayCommand(CanExecute = nameof(CanCompare))]
    private Task CompareAsync()
    {
        ProfileEntry entry = Selected!;
        ProfileOther other = Other ?? Box;
        Clear();
        return DoAsync("compare", async () =>
        {
            RigProfile right;
            IReadOnlyList<SettingInfo>? known;
            if (other.Entry == null)
            {
                Running box = await ReadBoxAsync();
                (right, known) = (box.Profile, box.Known);
            }
            else
            {
                right = other.Entry.Profile!;
                known = await connection.Settings.ListAsync(ListWithin); // without it only the defaults are missing
            }

            if (Selected != entry) return; // the user went on
            comparedWith = other.Entry;
            IReadOnlyList<ProfileRow> rows = ProfileComparison.RowsOf(entry.Profile!, right, known);
            Comparison = new(ProfileTexts.ComparisonTitle(entry.Name, other.Name), other.Entry == null ? ProfileTexts.InFile : entry.Name,
                other.Entry == null ? ProfileTexts.InBox : other.Name, ProfileTexts.Differences(rows.Count), rows);
        });
    }

    /// <summary>Shows what <see cref="SaveUpdateCommand"/> would change.</summary>
    [RelayCommand(CanExecute = nameof(CanUpdate))]
    private Task UpdateAsync()
    {
        ProfileEntry entry = Selected!;
        Clear();
        return DoAsync("update", async () =>
        {
            Running box = await ReadBoxAsync();
            if (Selected != entry) return;
            RigProfile file = entry.Profile!, updated = file.WithSettings(box.Known, box.Profile.Settings);
            if (updated.ToBytes().AsSpan().SequenceEqual(file.ToBytes()))
            {
                Result = ProfileTexts.AlreadySaved;
                return;
            }

            comparedWith = null;
            IReadOnlyList<ProfileRow> rows = ProfileComparison.RowsOf(file, updated, box.Known);
            Comparison = new(ProfileTexts.UpdateTitle(entry.Name), ProfileTexts.InFile, ProfileTexts.InBox,
                ProfileTexts.Differences(rows.Count) + ProfileTexts.Added(updated.Settings.Count - file.Settings.Count), rows, updated);
        });
    }

    /// <summary>Writes exactly what the table shows, also if the box has changed since.</summary>
    [RelayCommand(CanExecute = nameof(CanSaveUpdate))]
    private Task SaveUpdateAsync()
    {
        ProfileEntry entry = Selected!;
        RigProfile updated = Comparison!.Update!;
        return DoAsync("save", async () =>
        {
            await Task.Run(() => ProfileLibrary.Update(entry.File, updated));
            Comparison = null;
            Done(ProfileTexts.Saved(updated.Name, updated.Revision, entry.FileName), "saved revision " + updated.Revision);
        });
    }

    [RelayCommand(CanExecute = nameof(IsIdle))]
    private void CloseComparison() => Comparison = null;

    // ---------------------------------------------------------------- into the box

    /// <summary>Only reads. Shows what <see cref="ConfirmLoadCommand"/> would change, or why the box cannot take the profile.</summary>
    [RelayCommand(CanExecute = nameof(CanUpdate))]
    private Task LoadAsync()
    {
        ProfileEntry entry = Selected!;
        Clear();
        return DoAsync("compare for a load", async () =>
        {
            Running box = await ReadBoxAsync();
            if (Selected != entry) return;
            RigProfile file = entry.Profile!;
            RigProfileCheck check = file.Check(box.Known);
            if (!check.IsLoadable)
            {
                (Result, IsResultBad) = (ProfileTexts.CannotLoad(check.Problems.Select(p => p.Message)), true);
                return;
            }

            if (box.Active is { } now && ProfileLoadPlan.IsActive(now, file, box.Known))
            {
                Result = ProfileTexts.AlreadyLoaded;
                return;
            }

            comparedWith = null;
            IReadOnlyList<ProfileRow> rows = [.. ProfileComparison.RowsOf(box.Profile, file, box.Known).Where(r => !check.UnknownKeys.Contains(r.Key))];
            Comparison = new(ProfileTexts.LoadTitle(entry.Name), ProfileTexts.InBox, ProfileTexts.InFile, ProfileTexts.Differences(rows.Count) + " " + ProfileTexts.LoadHint, rows,
                Load: new(file, box.Known, box.Active, ProfileLoadPlan.MotorsToHome(box.Profile, file, box.Known)),
                Missing: ProfileTexts.Missing(check.MissingKeys.Count, SettingTexts.ByGroup(check.MissingKeys)), Unknown: ProfileTexts.Unknown(check.UnknownKeys));
        });
    }

    /// <summary>Loads exactly what the table shows, also if the file has changed since.</summary>
    [RelayCommand(CanExecute = nameof(CanConfirmLoad))]
    private Task ConfirmLoadAsync()
    {
        ProfileLoadPlan plan = Comparison!.Load!;
        return DoAsync("load", async () =>
        {
            Comparison = null;
            IBoxSession session = connection.Session ?? throw new ProfileLibraryException(ProfileTexts.BoxGone);
            BoxTarget into = connection.Target!;
            if (plan.Before != null)
            {
                Answer<ActiveProfile> now = await session.ReadActiveProfileAsync();
                if (now.Value == null) throw new ProfileLibraryException(now.Result.Message);
                if (now.Value.Crc != plan.Before.Crc) throw new ProfileLibraryException(ProfileTexts.BoxChangedMeanwhile);
                plan = plan with { Before = now.Value };
            }

            if (connection.Session != session) throw new ProfileLibraryException(ProfileTexts.BoxGone);
            (Result, unsure) = (ProfileTexts.Loading(plan.Profile.Name), null);
            RigProfileLoad load = await connection.LoadProfileAsync(plan.Profile, plan.Known);
            if (load.IsDone) ShowLoaded(plan, into);
            else if (load.Outcome == CommandOutcome.Unknown) (unsure, Result, IsResultBad) = (new(into, plan), ProfileTexts.LoadUnsure, true);
            else (Result, IsResultBad) = (ProfileTexts.NotLoaded(load.Message), true);
        });
    }

    [RelayCommand]
    private void CloseMotors() => (Motors, toHome) = ([], []);

    private void ShowLoaded(ProfileLoadPlan plan, BoxTarget into)
    {
        (Result, IsResultBad) = (ProfileTexts.Loaded(plan.Profile.Name, plan.Profile.Revision), false);
        ShowMotors(plan, into);
    }

    private void ShowMotors(ProfileLoadPlan plan, BoxTarget into)
    {
        if (connection.Target is { } other && other != into) return;
        toHome = [.. (motorsOf == into ? toHome : []).Union(plan.Motors)]; // those of an earlier load still wait
        (Motors, motorsOf) = (plan.NamesOf(toHome), into);
    }

    /// <summary>
    /// Asks a box that is back whether it has taken the profile (PROTOCOL section 4), until it tells. A new value of the
    /// box waits for the next question to be due; an action of the user does not.
    /// </summary>
    private async Task SettleLoadAsync(bool isAfterAction = false)
    {
        if (unsure is not { } load || !IsConnected || !IsIdle || connection.Target != load.Target) return;
        if (load.IsWaiting && !isAfterAction) return;
        unsure = null;
        Answer<ActiveProfile> now = await connection.Session!.ReadActiveProfileAsync();
        if (unsure != null) return; // of a newer load
        if (connection.Target != load.Target)
        {
            unsure = load with { IsWaiting = false }; // the pages show no box or another one now, so it is asked again when this one is back
            return;
        }

        if (now.Value is { } active)
        {
            if (IsConnected) ShowActive(now); // the line above the list can have failed too
            bool? isTaken = load.Plan.IsTaken(active);
            log.Write("Rig Profiles, the load without an answer " + isTaken switch { true => "was carried out", false => "was not carried out", _ => "cannot be settled" });
            if (isTaken == true)
            {
                connection.ConfirmLoad();
                ShowLoaded(load.Plan, load.Target);
                if (active.IsModified) Result += ProfileTexts.ChangedSince;
            }
            else if (isTaken == null)
            {
                ShowMotors(load.Plan, load.Target); // to be safe
                (Result, IsResultBad) = (ProfileTexts.CannotTell, true);
            }
            else (Result, IsResultBad) = (ProfileTexts.NotLoaded(""), true);
        }
        else if (now.Result.ErrorCode == BoxError.UnknownCommand) (Result, IsResultBad) = (ProfileTexts.CannotAskActive(now.Result.Message), true); // it never will
        else if (connection.Snapshot is { IsConnected: true })
        {
            unsure = load with { WasAsked = true, IsWaiting = true };
            _ = AskAgainAsync(unsure);
            if (!load.WasAsked || Result == "") (Result, IsResultBad) = (ProfileTexts.LoadNotTold, true); // later there can be the result of another action
        }
        else unsure = load with { IsWaiting = false }; // gone again
    }

    /// <summary>No event tells that the box answers again. A box that is away then is asked when it is back.</summary>
    private async Task AskAgainAsync(UnsureLoad load)
    {
        await Task.Delay(AskAgainAfter);
        if (!ReferenceEquals(unsure, load)) return; // asked meanwhile, or another load has begun
        unsure = load with { IsWaiting = false };
        await SettleLoadAsync();
    }

    private void Clear()
    {
        Comparison = null;
        CancelName();
    }
}
