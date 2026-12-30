// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The settings of a Dew Channel that its card shows. Null for what is not read.</summary>
/// <param name="Offset">0.1 °C</param>
public sealed record DewChannelSettings(string? Name = null, int? Offset = null, int? Fallback = null, int? Max = null);

/// <summary>What a Dew Channel depends on besides its own state.</summary>
/// <param name="IsCurrent">Connected, and the state is not an old one.</param>
/// <param name="IsReduced">The box heats less than wanted on at least one channel, to protect its input.</param>
/// <param name="DewPoint">°C, null if it is missing or not known.</param>
/// <param name="IsAirMissing">The box says that there is no Ambient Sensor.</param>
/// <param name="Box">Another object after each identification.</param>
public sealed record DewSurroundings(bool IsCurrent, bool IsSafeMode, bool IsReduced, double? DewPoint, bool IsAirMissing, BoxIdentity? Box);

/// <summary>
/// One Dew Channel. It shows what the box reports. What the user has just chosen stays visible until the box has
/// reported its state after the command, and no command is repeated (HS-07).
/// </summary>
public sealed partial class DewChannelViewModel : ObservableObject
{
    /// <summary>A slider that is moved gives many values. The box gets the one at which it rests.</summary>
    public static readonly TimeSpan RestsAfter = TimeSpan.FromMilliseconds(300);

    private readonly BoxConnection connection;
    private readonly Action refresh;
    private readonly int number;
    private readonly DispatcherTimer rest;
    private DewChannel? channel;
    private DewMode? chosen; // by the user, until the box has reported its state after the command
    private DateTimeOffset shown, sentAfter; // times of readings; one of sentAfter is from before the last command was done
    private int onTheWay; // commands
    private int wishes; // counts the modes and levels that the user has chosen, and the levels dropped while they ask; only the latest level goes out
    private bool isLevelOnTheWay;
    private bool isAsking; // before a level goes out
    private bool isInDoubt; // identified again in the manual mode, and nothing shows yet whether that was a restart
    private readonly ManualLevel manual = new();
    private CommandResult? failed; // what Problem tells
    private DateTimeOffset failedAt; // the time of the last reading then
    private bool isShowing; // the values change because of the box, not because of the user

    /// <param name="refresh">Shows the last reading again, after a command.</param>
    public DewChannelViewModel(BoxConnection connection, int number, Action refresh)
    {
        (this.connection, this.number, this.refresh) = (connection, number, refresh);
        Title = Name = SettingTexts.Group("dew." + number + ".name").Title;
        rest = new(RestsAfter, DispatcherPriority.Background, (_, _) => SendLevel());
        rest.Stop(); // that constructor starts it
    }

    /// <summary>The Dew Channel by its number.</summary>
    public string Title { get; }

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsNamed))]
    public partial string Name { get; private set; }

    public bool IsNamed => Name != Title;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsOff), nameof(IsManual), nameof(IsAutomatic))]
    public partial DewMode? Mode { get; private set; }

    public bool IsOff => Mode == DewMode.Off;

    public bool IsManual => Mode == DewMode.Manual;

    public bool IsAutomatic => Mode == DewMode.Automatic;

    /// <summary>What the box applies now.</summary>
    [ObservableProperty]
    public partial string Applied { get; private set; } = "";

    [ObservableProperty]
    public partial string Current { get; private set; } = "";

    [ObservableProperty]
    public partial string Probe { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsProbeMissing { get; private set; }

    /// <summary>The slider of the manual mode, in %.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(LevelText))]
    public partial double Level { get; set; }

    public string LevelText => HasLevel ? DewTexts.Percent((int)Math.Round(Level)) : DewTexts.NotKnown;

    /// <summary>The slider shows the manual level of the box or what the user has just chosen. Otherwise it is at 0 and works from there.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(LevelText))]
    public partial bool HasLevel { get; private set; }

    [ObservableProperty]
    public partial double HighestLevel { get; private set; } = 100;

    /// <summary>What the mode does now, or why it cannot do it. Empty for nothing to say.</summary>
    [ObservableProperty]
    public partial string Note { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsNoteWarning { get; private set; }

    /// <summary>That the box heats less to protect its input (#345). Empty if it does not.</summary>
    [ObservableProperty]
    public partial string Reduction { get; private set; } = "";

    /// <summary>Why the channel is latched off. Empty if it is not.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsLatched))]
    public partial string Fault { get; private set; } = "";

    public bool IsLatched => Fault != "";

    /// <summary>Why the last command was not carried out. Empty if it was.</summary>
    [ObservableProperty]
    public partial string Problem { get; private set; } = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SwitchOffCommand))]
    private partial bool CanSwitchOff { get; set; }

    /// <summary>Also the slider.</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SetManualCommand), nameof(SetAutomaticCommand))]
    public partial bool CanHeat { get; private set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ClearCommand))]
    private partial bool CanClear { get; set; }

    internal void Show(DewChannel now, DateTimeOffset time, DewChannelSettings settings, DewSurroundings around)
    {
        bool wasManual = Mode == DewMode.Manual;
        channel = now;
        shown = time;
        bool isSettled = onTheWay == 0 && time != sentAfter;
        if (isSettled) chosen = null;
        isShowing = true;
        try
        {
            Name = string.IsNullOrEmpty(settings.Name) ? Title : settings.Name;
            Mode = chosen ?? now.Mode;
            Applied = DewTexts.Percent(now.Duty);
            Current = DewTexts.Amperes(now.Current);
            (Probe, IsProbeMissing) = (DewTexts.Celsius(now.Probe), now.Probe == null);
            Fault = BoxText.DescribeFault(now.State) is { } why ? DewTexts.Fault(why) : "";

            bool hasPower = now.State != PowerOutputState.NotAvailable;
            int max = around.IsSafeMode ? 100 : settings.Max ?? 100; // in safe mode the setting is not read
            Level = Math.Min(Level, max); // before the limit, or the slider would do it and it would look like the user
            HighestLevel = max;
            if (manual.Meet(around.Box, time)) // also while a command is on its way
            {
                DropLevel(); // it was chosen on a slider that showed the level from before
                (isInDoubt, isLevelOnTheWay, isAsking) = (wasManual && chosen == null, false, false);
            }

            if (!isSettled) manual.Interrupt();
            bool isTold = isSettled && manual.See(now, time, around.Box, around.IsCurrent);
            if (isTold)
            {
                // It was only a missed answer. A step up from 0 was meant as one from the level.
                if (isInDoubt && manual.Value != null) DropLevel();
                isInDoubt = false;
            }

            bool isChoosing = rest.IsEnabled || isLevelOnTheWay;
            HasLevel = manual.Value != null || isChoosing;
            if ((isTold || manual.Value == null) && !isChoosing) Level = Math.Min(manual.Value ?? 0, max); // in each mode: a click on Manual shows it at once
            bool isUnsure = isTold && hasPower && now.Mode == DewMode.Manual && now.Duty == 0 && (manual.Value is not { } set || Math.Min(set, max) != 0);
            if (failed != null && time != failedAt && around.IsCurrent && IsCauseGone(failed, now)) (failed, Problem) = (null, "");

            CanSwitchOff = around.IsCurrent;
            CanHeat = around.IsCurrent && !IsLatched && hasPower;
            CanClear = around.IsCurrent && IsLatched;
            (Note, IsNoteWarning) = IsLatched ? ("", false)
                : !hasPower ? (now.Mode == DewMode.Off ? DewTexts.NoPower : DewTexts.WaitsForPower, true)
                : isUnsure && !around.IsSafeMode ? (manual.Value == null ? DewTexts.LevelNotKnown : DewTexts.LastLevel, false)
                : NoteOf(now, settings, around);
            Reduction = around.IsReduced && Mode == now.Mode ? ReductionOf(now, settings.Max, around.IsSafeMode) : "";
        }
        finally { isShowing = false; }
    }

    /// <summary>Not for a command whose result is not known, nor for one that the box has lost: that stays true.</summary>
    private static bool IsCauseGone(CommandResult result, DewChannel now) => result.ErrorCode switch
    {
        BoxError.NotAvailable => now.State != PowerOutputState.NotAvailable,
        BoxError.LatchedFault => BoxText.DescribeFault(now.State) == null,
        _ => result is { Outcome: CommandOutcome.NotSent, IsConnectionLost: true },
    };

    /// <summary>
    /// The box tells only that one of its channels gets less. That it is this one shows in manual mode, by the level that
    /// it would have without that. In safe mode the box has a lower limit of its own, which it does not tell.
    /// </summary>
    private string ReductionOf(DewChannel now, int? max, bool isSafeMode)
    {
        if (now.Duty == 0 || now.Mode is not (DewMode.Manual or DewMode.Automatic)) return "";
        if (now.Mode == DewMode.Automatic) return DewTexts.ReducedNow;
        if (now.Manual == null || manual.Value is not { } level || now.Duty >= Math.Min(level, max ?? 100)) return "";
        return isSafeMode || max == null ? DewTexts.ReducedNow : DewTexts.Reduced(now.Duty, level <= max);
    }

    private static (string Text, bool IsWarning) NoteOf(DewChannel now, DewChannelSettings settings, DewSurroundings around) => now.Mode switch
    {
        DewMode.Manual when around.IsSafeMode => (DewTexts.SafeModeManual, true),
        DewMode.Manual when settings.Max is < 100 and { } max => (DewTexts.HighestLevel(max), false),
        DewMode.Automatic when around.IsSafeMode => (DewTexts.SafeModeAutomatic, true),
        DewMode.Automatic when around.IsAirMissing =>
            (DewTexts.NoAmbientSensor(settings is { Fallback: { } level, Max: { } limit } ? Math.Min(level, limit) : null), true),
        DewMode.Automatic when now.Probe == null => (DewTexts.NoProbe, true),
        DewMode.Automatic when around.DewPoint is { } dewPoint && settings.Offset is { } offset => (DewTexts.Target(dewPoint, offset / 10.0), false),
        DewMode.Off or DewMode.Manual or DewMode.Automatic => ("", false),
        _ => (DewTexts.Unknown((int)now.Mode), true),
    };

    // ---------------------------------------------------------------- the user

    [RelayCommand(CanExecute = nameof(CanSwitchOff), AllowConcurrentExecutions = true)]
    private Task SwitchOffAsync() => SetAsync(DewMode.Off);

    /// <summary>With the manual level that the box has.</summary>
    [RelayCommand(CanExecute = nameof(CanHeat), AllowConcurrentExecutions = true)]
    private Task SetManualAsync() => SetAsync(DewMode.Manual);

    [RelayCommand(CanExecute = nameof(CanHeat), AllowConcurrentExecutions = true)]
    private Task SetAutomaticAsync() => SetAsync(DewMode.Automatic);

    [RelayCommand(CanExecute = nameof(CanClear))]
    private Task ClearAsync() => SendAsync(DewCommands.Clear(number));

    private Task SetAsync(DewMode mode)
    {
        rest.Stop(); // a level that waits would bring the manual mode back
        wishes++;
        (isInDoubt, isLevelOnTheWay, isAsking) = (false, false, false);
        if (Mode == mode && mode != DewMode.Off) return Task.CompletedTask; // Off goes out in any case: to be sure costs nothing
        Mode = chosen = mode;
        return SendAsync(DewCommands.Set(number, mode));
    }

    partial void OnLevelChanged(double value)
    {
        if (isShowing) return;
        rest.Stop();
        rest.Start();
        HasLevel = true;
    }

    /// <summary>
    /// The user is told, because the slider goes back. A level that still asks does not go out after that, whatever the
    /// answer is: it can have asked the box after a restart that the page did not know yet (#385).
    /// </summary>
    private void DropLevel()
    {
        if (!rest.IsEnabled && !isAsking) return;
        rest.Stop();
        if (isAsking)
        {
            wishes++;
            isLevelOnTheWay = isAsking = false;
        }

        (failed, Problem) = (null, DewTexts.LevelDropped);
    }

    private void SendLevel()
    {
        // The clock goes on: if in doubt, until the next reading decides, within about a second. And one level after the
        // other, so that they do not pile up in front of a slow driver.
        if ((isInDoubt || isLevelOnTheWay) && CanHeat) return;
        if (!CanSwitchOff) DropLevel(); // nothing current from the box
        rest.Stop();
        if (CanHeat && Mode == DewMode.Manual) _ = SendLevelAsync((int)Math.Round(Level));
    }

    /// <summary>
    /// Asks the box for its Dew Channels first. If it has restarted, that brings its new identification, also through a
    /// driver, and the level is not sent: it was chosen on a slider that showed the one from before.
    /// </summary>
    private async Task SendLevelAsync(int level)
    {
        IBoxSession session = connection.Session!;
        BoxIdentity? box = session.Snapshot.Identity;
        int wish = ++wishes;
        bool IsSame() => manual.IsOf(box) && ReferenceEquals(session.Snapshot.Identity, box);
        Problem = "";
        onTheWay++;
        isLevelOnTheWay = isAsking = true;
        try
        {
            CommandResult answer = await session.ExecuteAsync(Polls.DewChannels.Command);
            if (connection.Session != session || wish != wishes) return;
            isAsking = false;
            if (!answer.IsDone || !IsSame())
            {
                Problem = DewTexts.LevelDropped;
                return;
            }

            await SendAsync(DewCommands.Set(number, DewMode.Manual, level), () =>
            {
                if (IsSame()) manual.Set(level);
            });
        }
        finally
        {
            onTheWay--;
            if (wish == wishes) isLevelOnTheWay = isAsking = false;
            refresh();
        }
    }

    /// <param name="done">Only after the box has taken it.</param>
    private async Task SendAsync(string command, Action? done = null)
    {
        IBoxSession? session = connection.Session;
        Problem = "";
        onTheWay++;
        CommandResult result = await connection.ExecuteAsync(command);
        onTheWay--;
        if (connection.Session != session) return;
        if (!result.IsDone || Problem != DewTexts.LevelDropped) Problem = result.Message; // that one is about a later level
        if (result.IsDone) done?.Invoke();
        DateTimeOffset last = connection.Snapshot?.Get(Polls.DewChannels)?.Time ?? shown;
        (failed, failedAt) = (result.IsDone ? null : result, last);
        sentAfter = result.IsDone ? last : default; // a refused command changes nothing
        refresh();
    }

    /// <summary>Another box is chosen: nothing that waits may go to it.</summary>
    internal void Forget() => rest.Stop();
}
