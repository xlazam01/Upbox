// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The 12 V input and the Power Outputs (#378).</summary>
public sealed partial class PowerViewModel : Page
{
    private readonly BoxConnection connection;
    private readonly DispatcherTimer clock; // no event tells that an answer is missing
    private bool isOpen;
    private BoxTarget? shown;
    private DateTimeOffset releasedAt; // in the far future while the command is on its way

    public PowerViewModel(BoxConnection connection)
        : base("power", PowerTexts.Page)
    {
        this.connection = connection;
        connection.Changed += Refresh;
        connection.Settings.Answered += key =>
        {
            if (key.StartsWith("po.", StringComparison.Ordinal) || key.StartsWith("in.", StringComparison.Ordinal)) Refresh();
        };
        clock = new(TimeSpan.FromSeconds(1), DispatcherPriority.Background, (_, _) => Refresh());
        clock.Stop(); // that constructor starts it
    }

    /// <summary>Why there are no values, or only old ones. Empty while there is a connection.</summary>
    [ObservableProperty]
    public partial string Message { get; private set; } = DewTexts.NeedsABox;

    [ObservableProperty]
    public partial bool HasValues { get; private set; }

    /// <summary>The time by which a reading gets old. Only a test gives one of its own.</summary>
    public Func<DateTimeOffset> Clock { get; set; } = () => DateTimeOffset.UtcNow;

    // ---------------------------------------------------------------- input

    /// <summary>Why there are no values of the input, or only old ones.</summary>
    [ObservableProperty]
    public partial string InputProblem { get; private set; } = "";

    [ObservableProperty]
    public partial bool HasInput { get; private set; }

    [ObservableProperty]
    public partial string InputState { get; private set; } = "";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsInputWarning), nameof(IsInputBad))]
    private partial StatusLevel InputLevel { get; set; }

    public bool IsInputWarning => InputLevel == StatusLevel.Warning;

    public bool IsInputBad => InputLevel == StatusLevel.Bad;

    [ObservableProperty]
    public partial string Voltage { get; private set; } = "";

    [ObservableProperty]
    public partial string Current { get; private set; } = "";

    [ObservableProperty]
    public partial string Power { get; private set; } = "";

    /// <summary>From which current on the box warns and switches off. Empty until the settings are read.</summary>
    [ObservableProperty]
    public partial string Limits { get; private set; } = "";

    [ObservableProperty]
    public partial bool IsAboveWarning { get; private set; }

    /// <summary>A latch that is over. Empty for none.</summary>
    [ObservableProperty]
    public partial string LastLatch { get; private set; } = "";

    /// <summary>What Release does, or why it is not possible. Empty while the input is not latched.</summary>
    [ObservableProperty]
    public partial string ReleaseHint { get; private set; } = "";

    /// <summary>The button is there.</summary>
    [ObservableProperty]
    public partial bool IsReleaseOffered { get; private set; }

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ReleaseCommand))]
    private partial bool CanRelease { get; set; }

    /// <summary>Why the input was not released.</summary>
    [ObservableProperty]
    public partial string ReleaseProblem { get; private set; } = "";

    // ---------------------------------------------------------------- Power Outputs

    [ObservableProperty]
    public partial IReadOnlyList<PowerOutputViewModel> Outputs { get; private set; } = [];

    /// <summary>Why <see cref="Outputs"/> is empty or old.</summary>
    [ObservableProperty]
    public partial string OutputsProblem { get; private set; } = "";

    public override void Opened()
    {
        isOpen = true;
        clock.Start();
        Refresh();
    }

    public override void Closed()
    {
        isOpen = false;
        clock.Stop();
        foreach (PowerOutputViewModel output in Outputs) output.Leave();
    }

    /// <summary>Nothing is sent, as with Cancel.</summary>
    public void CancelQuestions()
    {
        foreach (PowerOutputViewModel output in Outputs) output.CancelQuestionCommand.Execute(null);
    }

    private void Refresh()
    {
        if (shown != connection.Target)
        {
            shown = connection.Target;
            foreach (PowerOutputViewModel output in Outputs) output.Leave();
            Outputs = [];
            (ReleaseProblem, releasedAt) = ("", default);
        }

        if (!isOpen) return;
        BoxSnapshot? now = connection.Snapshot;
        bool isConnected = now is { IsConnected: true };
        Reading<InputReading>? input = now?.Get(Polls.Input);
        Reading<PowerOutputs>? outputs = now?.Get(Polls.PowerOutputs);
        Reading? any = new Reading?[] { input, outputs }.Where(r => r != null).MaxBy(r => r!.Time);
        HasValues = isConnected || any != null;
        Message = isConnected ? "" : any != null ? StatusTexts.LastValues(StatusTexts.ConnectionLost, StatusViewModel.TimeOf(any))
            : now != null && connection.IsWanted ? DewTexts.Waiting : DewTexts.NeedsABox;
        if (!HasValues)
        {
            foreach (PowerOutputViewModel output in Outputs) output.Leave();
            return;
        }

        // after a loss all values are as old as Message says
        DateTimeOffset at = isConnected ? Clock() : any!.Time;
        Reading<BoxStatus>? status = now!.Get(Polls.Status);
        ShowInput(input, status?.Value?.Flags ?? BoxFlags.None, isConnected, ProblemOf(now, Polls.Input, at));

        OutputsProblem = ProblemOf(now, Polls.PowerOutputs, at);
        ShowOutputs(outputs, status, input?.Value?.State == Protocol.InputState.Overcurrent, isConnected, isConnected && OutputsProblem == "", now.Identity);
    }

    private void ShowInput(Reading<InputReading>? reading, BoxFlags flags, bool isConnected, string problem)
    {
        InputProblem = reading?.ErrorCode == BoxError.UnknownCommand ? PowerTexts.InputNotInFirmware : problem;
        HasInput = reading?.Value != null;
        bool isSafeMode = flags.HasFlag(BoxFlags.SafeMode), isLatched = reading?.Value?.State == Protocol.InputState.Overcurrent;
        ReleaseHint = !isLatched ? "" : isSafeMode ? PowerTexts.NoReleaseInSafeMode : PowerTexts.ReleaseHint;
        IsReleaseOffered = isLatched && !isSafeMode;
        CanRelease = IsReleaseOffered && isConnected && problem == "" && reading!.Time > releasedAt;
        if (!isLatched) ReleaseProblem = "";
        if (reading?.Value is not { } now) return;

        (InputState, InputLevel) = now.State switch
        {
            Protocol.InputState.On => (PowerTexts.InputOn, StatusLevel.Normal),
            Protocol.InputState.NoPower => (PowerTexts.InputNoPower, StatusLevel.Warning),
            Protocol.InputState.Overcurrent => (PowerTexts.Latched(now.LastTrip), StatusLevel.Bad),
            Protocol.InputState.VoltageOutside => (PowerTexts.InputHeld, StatusLevel.Warning),
            null => isSafeMode ? (PowerTexts.InputInSafeMode, StatusLevel.Warning) : (DewTexts.NotMeasured, StatusLevel.Normal),
            { } other => (DewTexts.Unknown((int)other), StatusLevel.Warning),
        };
        (Voltage, Current, Power) = (PowerTexts.Volts(now.Voltage), PowerTexts.Amperes(now.Current), PowerTexts.Watts(now.Voltage, now.Current));
        LastLatch = !isLatched && now.LastTrip is { } trip ? PowerTexts.LastLatch(trip) : "";

        // without a measurement, in safe mode, the box keeps no limit
        (int? warning, int? off) = isSafeMode ? (null, null) : (Number("in.warn_ma"), Number("in.trip_ma"));
        IsAboveWarning = warning != null && off != null && now.State == Protocol.InputState.On && flags.HasFlag(BoxFlags.InputWarning);
        Limits = warning is not { } w || off is not { } o ? "" : IsAboveWarning ? PowerTexts.AboveWarning(w, o) : PowerTexts.Limits(w, o);
    }

    private void ShowOutputs(Reading<PowerOutputs>? reading, Reading<BoxStatus>? status, bool isInputLatched, bool isConnected, bool isCurrent, BoxIdentity? box)
    {
        IReadOnlyList<PowerOutput> now = reading?.Value?.Outputs ?? [];
        if (Outputs.Count != now.Count)
        {
            foreach (PowerOutputViewModel output in Outputs) output.Leave();
            Outputs = [.. Enumerable.Range(1, now.Count).Select(n => new PowerOutputViewModel(connection, n, Refresh))];
            connection.Settings.Prefer(Enumerable.Range(1, now.Count).SelectMany(n => new[] { "protect", "name", "retry" }.Select(s => KeyOf(n, s)))
                .Concat(["in.warn_ma", "in.trip_ma"]));
        }

        BoxStatus? state = status?.Value;
        for (int i = 0; i < now.Count; i++)
        {
            bool hasFault = state?.Faults.HasFlag((BoxFaults)((uint)BoxFaults.PowerOutput1 << i)) == true && i < 4; // bit 4 is a Dew Channel
            Outputs[i].Show(now[i], reading!.Time, new(Value(KeyOf(i + 1, "name")), Switch(KeyOf(i + 1, "protect")), Switch(KeyOf(i + 1, "retry"))),
                new(isConnected, isCurrent, state?.Flags.HasFlag(BoxFlags.SafeMode) == true, isInputLatched, hasFault, status?.Time ?? default, connection.IsShared, box));
        }
    }

    private static string ProblemOf<T>(BoxSnapshot now, Poll<T> poll, DateTimeOffset at)
        where T : class
    {
        string why = StatusViewModel.ProblemOf(now, poll, at);
        return why == StatusTexts.Waiting ? DewTexts.Waiting : why;
    }

    [RelayCommand(CanExecute = nameof(CanRelease))]
    private async Task ReleaseAsync()
    {
        IBoxSession? session = connection.Session;
        (ReleaseProblem, releasedAt, CanRelease) = ("", DateTimeOffset.MaxValue, false);
        CommandResult result = await connection.ExecuteAsync(PowerCommands.Release);
        if (connection.Session != session) return;
        releasedAt = result.IsDone ? DateTimeOffset.UtcNow : default; // until a reading from after it
        ReleaseProblem = result.ErrorCode == BoxError.NotAccepted ? PowerTexts.NotReleased : result.Message;
        Refresh();
    }

    // ---------------------------------------------------------------- settings

    private static string KeyOf(int output, string setting) => "po." + output.ToString(CultureInfo.InvariantCulture) + "." + setting;

    /// <summary>
    /// They are read again at once after a restart, and also after a missed answer: the last values stay for that time.
    /// If the box does not give them, they go.
    /// </summary>
    private string? Value(string key) => connection.Settings.Problem == "" ? connection.Settings.Last(key) : connection.Settings.Get(key);

    private bool? Switch(string key) => Value(key) is { } value ? value == "1" : null;

    private int? Number(string key) => int.TryParse(Value(key), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n) ? n : null;
}
