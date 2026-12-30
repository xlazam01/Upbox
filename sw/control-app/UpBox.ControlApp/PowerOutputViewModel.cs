// SPDX-License-Identifier: GPL-3.0-or-later

using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The settings of a Power Output that its card shows. Null for what is not read.</summary>
/// <param name="Retry">The box tries again by itself after an overcurrent.</param>
public sealed record PowerOutputSettings(string? Name = null, bool? Protect = null, bool? Retry = null);

/// <summary>What a Power Output depends on besides its own state.</summary>
/// <param name="IsCurrent">Connected, and the state is not an old one. With slow answers it can be old while the box is there.</param>
/// <param name="IsInputLatched">The input is switched off. In safe mode the state of the Host Output does not show that.</param>
/// <param name="HasFault">The status has the bit of this output. It counts only without 12 V, where the state does not tell.</param>
/// <param name="StatusTime">When the status was read, which is not when the state was.</param>
/// <param name="IsShared">Another program uses the box too.</param>
/// <param name="Box">Another object after each identification.</param>
public sealed record PowerSurroundings(bool IsConnected, bool IsCurrent, bool IsSafeMode, bool IsInputLatched, bool HasFault, DateTimeOffset StatusTime, bool IsShared, BoxIdentity? Box);

/// <summary>
/// One Power Output. It shows what the box reports. The button that the user has just clicked stays marked until there is
/// a reading from after the command, and no command is repeated (HS-07).
/// </summary>
public sealed partial class PowerOutputViewModel : ObservableObject
{
    private readonly BoxConnection connection;
    private readonly Action refresh;
    private readonly int number;
    private PowerOutputSettings settings = new();
    private bool? chosen; // by the user, until a reading from after the command
    private bool? taken; // what the box has taken since the last such reading
    private DateTimeOffset doneAt; // the last answer to a command. A reading from before it does not have its effect.
    private int onTheWay; // commands that switch
    private int wishes; // counts the clicks on On and Off; only the last one may still ask something
    private bool isClearing;
    private DateTimeOffset clearedAt; // in the far future while the command is on its way
    private bool isHeldOff; // switched off here without 12 V
    private BoxIdentity? heldBy; // and since then not started again
    private bool hasPower = true, isSafeMode; // of the last readings
    private CommandResult? failed; // what Problem tells
    private DateTimeOffset failedAt; // when
    private bool isRefusedAsProtected; // so it is, whatever was read before
    private (bool? IsOn, bool HasPower, bool IsLatched, BoxIdentity? Box, bool? Protect) asked; // what the question was about

    /// <param name="refresh">Shows the last readings again.</param>
    public PowerOutputViewModel(BoxConnection connection, int number, Action refresh)
    {
        (this.connection, this.number, this.refresh) = (connection, number, refresh);
        Name = Place = PowerTexts.PlaceOf(number);
    }

    /// <summary>What is printed on the box, and the number.</summary>
    public string Place { get; }

    /// <summary>From the user, or the place.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsNamed), nameof(OnName), nameof(OffName), nameof(ClearName), nameof(SwitchOffName), nameof(CancelName))]
    public partial string Name { get; private set; }

    public bool IsNamed => Name != Place;

    // for a screen reader, which reads one button without its card
    public string OnName => Spoken(PowerTexts.On);

    public string OffName => Spoken(PowerTexts.Off);

    public string ClearName => Spoken(PowerTexts.ClearFault);

    public string SwitchOffName => Spoken(PowerTexts.SwitchOff);

    public string CancelName => Spoken(Texts.Cancel);

    /// <summary>Null while the box does not tell, and without 12 V, where it does not tell what comes back.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsOn), nameof(IsOff))]
    private partial bool? Switched { get; set; }

    public bool IsOn => Switched == true;

    public bool IsOff => Switched == false;

    [ObservableProperty]
    public partial bool IsProtected { get; private set; }

    [ObservableProperty]
    public partial string Current { get; private set; } = "";

    /// <summary>Why the output has no 12 V, or a state that this app does not know. Empty for nothing to say.</summary>
    [ObservableProperty]
    public partial string Note { get; private set; } = "";

    /// <summary>Why the output is latched off. Empty if it is not.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsLatched))]
    public partial string Fault { get; private set; } = "";

    public bool IsLatched => Fault != "";

    /// <summary>That the box may switch the output on by itself. Empty if it does not.</summary>
    [ObservableProperty]
    public partial string Retry { get; private set; } = "";

    /// <summary>Before the output is switched off. Empty while nothing is asked.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsAsking))]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    public partial string Question { get; private set; } = "";

    public bool IsAsking => Question != "";

    /// <summary>Why the last command was not carried out. Empty if it was.</summary>
    [ObservableProperty]
    public partial string Problem { get; private set; } = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SwitchOnCommand))]
    private partial bool CanSwitchOn { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SwitchOffCommand))]
    private partial bool CanSwitchOff { get; set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ClearCommand))]
    private partial bool CanClear { get; set; }

    public void Show(PowerOutput now, DateTimeOffset time, PowerOutputSettings settings, PowerSurroundings around)
    {
        this.settings = settings;
        bool isSettled = onTheWay == 0 && time > doneAt;
        if (isSettled) taken = null;
        if (isSettled || !around.IsConnected) chosen = null; // old values are shown as they were

        Name = string.IsNullOrEmpty(settings.Name) ? Place : settings.Name;
        IsProtected = settings.Protect == true;
        isSafeMode = around.IsSafeMode;
        Current = PowerTexts.Amperes(now.Current);
        hasPower = now.State != PowerOutputState.NotAvailable && !(around is { IsSafeMode: true, IsInputLatched: true } && now.State == PowerOutputState.On);

        string? why = BoxText.DescribeFault(now.State);
        if (time > clearedAt && (hasPower || around.StatusTime > clearedAt)) isClearing = false; // both answers can tell of the fault
        Fault = why != null ? PowerTexts.Fault(why) : now.State == PowerOutputState.NotAvailable && around.HasFault ? PowerTexts.HiddenFault : "";
        Retry = now.State == PowerOutputState.Overcurrent && settings.Retry == true && !around.IsSafeMode ? PowerTexts.Retries : "";

        Switched = !hasPower ? (onTheWay > 0 ? chosen : null) : chosen ?? now.State switch
        {
            PowerOutputState.On => true,
            PowerOutputState.Off or PowerOutputState.Overcurrent or PowerOutputState.SwitchFault => false,
            _ => null,
        };

        if (!ReferenceEquals(heldBy, around.Box) || (isSettled && hasPower)) isHeldOff = false;
        Note = !hasPower ? PowerTexts.NoPower + (isHeldOff ? " " + PowerTexts.StaysOff : "")
            : Enum.IsDefined(now.State) ? "" : DewTexts.Unknown((int)now.State);

        CanSwitchOn = around.IsCurrent && hasPower && !IsLatched;
        CanSwitchOff = around.IsCurrent && !IsLatched;
        CanClear = around.IsCurrent && IsLatched && !isClearing;
        if (failed != null && time > failedAt && around.IsCurrent && IsCauseGone(failed)) (failed, Problem) = (null, "");
        if (IsAsking) CheckQuestion(around);
    }

    /// <summary>Not for a command whose result is not known: that stays true.</summary>
    private bool IsCauseGone(CommandResult result) => result.ErrorCode switch
    {
        BoxError.NotAvailable => hasPower,
        BoxError.LatchedFault => !IsLatched,
        _ => result is { Outcome: CommandOutcome.NotSent, IsConnectionLost: true },
    };

    private string Spoken(string button) => button + ", " + Name;

    // ---------------------------------------------------------------- the question

    /// <summary>The Host Output always, because it can cut this computer off. In safe mode nobody knows which others are protected.</summary>
    private bool MustAsk => number == 1 || IsProtected || isSafeMode;

    private void Ask(BoxIdentity? box, bool isShared)
    {
        asked = (Switched, hasPower, IsLatched, box, isRefusedAsProtected ? null : settings.Protect);
        ShowQuestion(isShared);
    }

    private void ShowQuestion(bool isShared) =>
        Question = PowerTexts.Question(number, IsNamed ? Name : null, hasPower, isSafeMode, isShared);

    /// <summary>What the user reads must be true when the answer comes, so any change of the output ends the question.</summary>
    private void CheckQuestion(PowerSurroundings around)
    {
        if (settings.Protect == true) asked.Protect = true;
        bool isRestarted = !ReferenceEquals(asked.Box, around.Box);
        bool isUnprotected = number != 1 && !isSafeMode && hasPower && settings.Protect == false && asked.Protect == true;
        if (!isRestarted && !isUnprotected && around.IsCurrent && asked.IsOn == Switched && asked.HasPower == hasPower && asked.IsLatched == IsLatched)
        {
            ShowQuestion(around.IsShared);
            return;
        }

        Question = "";
        if (isRestarted && around.IsCurrent) (failed, Problem) = (null, PowerTexts.Dropped);
    }

    [RelayCommand]
    private void CancelQuestion() => Question = "";

    // ---------------------------------------------------------------- the user

    [RelayCommand(CanExecute = nameof(CanSwitchOn), AllowConcurrentExecutions = true)]
    private Task SwitchOnAsync()
    {
        Question = "";
        return SwitchAsync(true, PowerCommands.Switch(number, true));
    }

    [RelayCommand(CanExecute = nameof(CanSwitchOff), AllowConcurrentExecutions = true)]
    private Task SwitchOffAsync()
    {
        refresh(); // the settings and the connection of this moment
        if (!CanSwitchOff || IsAsking) return Task.CompletedTask;
        if (!MustAsk) return SwitchAsync(false, PowerCommands.Switch(number, false));
        if (IsOff || isHeldOff) return Task.CompletedTask; // there is nothing to switch off
        wishes++;
        (failed, Problem, isRefusedAsProtected) = (null, "", false);
        Ask(connection.Snapshot?.Identity, connection.IsShared);
        return Task.CompletedTask;
    }

    /// <summary>The answer Switch off. Only this one sends the force parameter.</summary>
    [RelayCommand(CanExecute = nameof(IsAsking), AllowConcurrentExecutions = true)]
    private Task ConfirmAsync()
    {
        refresh();
        if (!IsAsking) return Task.CompletedTask;
        Question = "";
        return SwitchAsync(false, PowerCommands.ForceOff(number));
    }

    private async Task SwitchAsync(bool on, string command)
    {
        IBoxSession? session = connection.Session;
        BoxIdentity? box = connection.Snapshot?.Identity;
        bool isWithoutPower = !hasPower;
        int wish = ++wishes;
        (failed, Problem) = (null, "");
        chosen = Switched = on;
        onTheWay++;
        CommandResult result = await connection.ExecuteAsync(command);
        onTheWay--;
        if (connection.Session != session) return;
        if (result.Outcome is CommandOutcome.Done or CommandOutcome.Unknown) (taken, doneAt) = (on, DateTimeOffset.UtcNow);
        else if (wish == wishes) chosen = taken; // what the commands before it have done
        if (result.IsDone) (isHeldOff, heldBy) = (!on && isWithoutPower, box);
        refresh();
        if (wish != wishes) return; // the later click tells its own result
        if (result.ErrorCode == BoxError.Protected && !on && CanSwitchOff && !IsOff && !IsAsking)
        {
            isRefusedAsProtected = true; // since the setting was read, or it is not read yet
            Ask(connection.Snapshot?.Identity, connection.IsShared);
        }
        else if (!result.IsDone) (failed, failedAt, Problem) = (result, DateTimeOffset.UtcNow, result.Message);
    }

    /// <summary>Without a question, also for a protected output: it never switches one on or off.</summary>
    [RelayCommand(CanExecute = nameof(CanClear))]
    private async Task ClearAsync()
    {
        IBoxSession? session = connection.Session;
        (failed, Problem) = (null, "");
        (isClearing, clearedAt, CanClear) = (true, DateTimeOffset.MaxValue, false);
        CommandResult result = await connection.ExecuteAsync(PowerCommands.Clear(number));
        if (connection.Session != session) return;
        isClearing = result.IsDone;
        clearedAt = DateTimeOffset.UtcNow;
        if (!result.IsDone) (failed, failedAt, Problem) = (result, clearedAt, result.Message);
        refresh();
    }

    /// <summary>The page is left, or another box is chosen: a question of before must not be there later.</summary>
    internal void Leave()
    {
        wishes++;
        Question = "";
    }
}
