// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using UpBox.Protocol;

namespace UpBox.ControlApp;

public enum StatusLevel
{
    Normal,
    Warning,
    Bad,
}

/// <summary>One line of the status page.</summary>
/// <param name="Value">Empty for a fault: its name says it all.</param>
/// <param name="Explanation">What it means and what to do, empty for none.</param>
public sealed record StatusRow(string Name, string Value, string Explanation = "", StatusLevel Level = StatusLevel.Normal)
{
    public bool IsWarning => Level == StatusLevel.Warning;

    public bool IsBad => Level == StatusLevel.Bad;
}

/// <summary>Everything the box says about itself, in words. It changes nothing in the box.</summary>
public sealed partial class StatusViewModel : Page
{
    private static readonly TimeSpan AskAgainAfter = TimeSpan.FromSeconds(2);

    /// <summary>The session asks once a second, so several answers are missing then.</summary>
    private static readonly TimeSpan OldAfter = TimeSpan.FromSeconds(5);

    private readonly BoxConnection connection;
    private readonly DispatcherTimer clock; // no event tells that an answer is missing, or of a restart that changed no value
    private bool isOpen;
    private BoxTarget? shown;
    private BoxIdentity? asked; // a new one after each identification, so also after a restart of the box
    private BoxIdentity? answered; // the identification that Reset or its refusal belongs to
    private bool isResetOld; // from before a loss of the connection or before the page was opened
    private bool isResetRefused;
    private int question; // counts those for the reset information; only the latest one goes on
    private int asking; // the one that goes on now, or 0

    public StatusViewModel(BoxConnection connection)
        : base("status", StatusTexts.Page)
    {
        this.connection = connection;
        connection.Changed += Refresh;
        clock = new(TimeSpan.FromSeconds(1), DispatcherPriority.Background, (_, _) => Refresh());
        clock.Stop(); // that constructor starts it
    }

    /// <summary>Why there are no values, or only old ones. Empty while they are current.</summary>
    [ObservableProperty]
    public partial string Message { get; private set; } = StatusTexts.NeedsABox;

    [ObservableProperty]
    public partial bool HasValues { get; private set; }

    [ObservableProperty]
    public partial bool IsSafeMode { get; private set; }

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasFaults))]
    public partial IReadOnlyList<StatusRow> Faults { get; private set; } = [];

    public bool HasFaults => Faults.Count > 0;

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> State { get; private set; } = [];

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> Flags { get; private set; } = [];

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> Housekeeping { get; private set; } = [];

    /// <summary>Why <see cref="Housekeeping"/> is empty or old.</summary>
    [ObservableProperty]
    public partial string HousekeepingProblem { get; private set; } = "";

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> Reset { get; private set; } = [];

    /// <summary>Why <see cref="Reset"/> is empty.</summary>
    [ObservableProperty]
    public partial string ResetProblem { get; private set; } = "";

    public override void Opened()
    {
        isOpen = true;
        clock.Start();
        asked = null;
        isResetOld = true;
        Refresh();
    }

    public override void Closed()
    {
        isOpen = false;
        clock.Stop();
        question++;
    }

    private void Refresh()
    {
        if (!isOpen) return;
        if (shown != connection.Target)
        {
            shown = connection.Target;
            asked = null;
            question++;
            (Reset, ResetProblem, isResetRefused) = ([], "", false);
        }

        BoxSnapshot? now = connection.Snapshot;
        Reading<BoxStatus>? reading = now?.Get(Polls.Status);
        HasValues = reading?.Value != null;
        Message = now is { IsConnected: true } ? ProblemOf(now, Polls.Status, DateTimeOffset.UtcNow)
            : HasValues ? StatusTexts.LastValues(StatusTexts.ConnectionLost, TimeOf(reading!))
            : now != null && connection.IsWanted ? StatusTexts.Waiting : StatusTexts.NeedsABox;
        if (reading?.Value is { } status)
        {
            // after a loss the values are as old as the status, and Message tells its time
            DateTimeOffset at = now!.IsConnected ? DateTimeOffset.UtcNow : reading.Time;
            IsSafeMode = status.Flags.HasFlag(BoxFlags.SafeMode);
            State = Changed(State, StateRows(status, now.Identity));
            Faults = Changed(Faults, FaultRows(status.Faults,
                ProblemOf(now, Polls.PowerOutputs, at) == "" ? now.Get(Polls.PowerOutputs)!.Value : null)); // an old state is no reason
            Flags = Changed(Flags, FlagRows(status.Flags));

            Reading<Housekeeping>? values = now.Get(Polls.Housekeeping);
            Housekeeping = Changed(Housekeeping, values?.Value is { } h ? HousekeepingRows(h) : []);
            HousekeepingProblem = HousekeepingProblemOf(now, at);
        }

        if (now is not { IsConnected: true })
        {
            isResetOld = true;
            if (!ReferenceEquals(answered, now?.Identity)) (Reset, isResetRefused) = ([], false); // the box has restarted since
            if (Reset.Count == 0 && !isResetRefused) ResetProblem = StatusTexts.NotRead;
        }
        else if (!ReferenceEquals(asked, now.Identity))
        {
            // A question on its way is not dropped: if the box leaves out one answer again and again, it is identified
            // each time, and no question would ever get its answer.
            if (asking == question && !isResetOld) asked = now.Identity;
            else _ = ReadResetInfoAsync();
        }
    }

    /// <summary>Why the last answer to a poll has no value, or a value that is not current. Empty if it is.</summary>
    /// <param name="at">When it should be current.</param>
    internal static string ProblemOf<T>(BoxSnapshot now, Poll<T> poll, DateTimeOffset at)
        where T : class
    {
        Reading<T>? reading = now.Get(poll);
        string why = now.NotUnderstood(poll) is { } answer ? BoxError.NotUnderstood(answer) + "."
            : reading == null ? now.IsConnected ? StatusTexts.Waiting : StatusTexts.NotRead
            : at - reading.Time > OldAfter && reading.ErrorCode != BoxError.UnknownCommand ? StatusTexts.NoLongerAnswered // that one is not asked again
            : reading.Value == null ? BoxError.Describe(reading.ErrorCode) : "";
        return why != "" && reading?.Value != null ? StatusTexts.LastValues(why, TimeOf(reading)) : why;
    }

    internal static string HousekeepingProblemOf(BoxSnapshot now, DateTimeOffset at) =>
        now.Get(Polls.Housekeeping) is { ErrorCode: BoxError.UnknownCommand } ? StatusTexts.NoHousekeeping : ProblemOf(now, Polls.Housekeeping, at);

    internal static string TimeOf(Reading reading) => reading.Time.ToLocalTime().ToString("HH:mm:ss", CultureInfo.InvariantCulture);

    /// <summary>Asks until the box has answered or refused, and once more if it was identified meanwhile. After a loss of the connection <see cref="Refresh"/> starts anew.</summary>
    private async Task ReadResetInfoAsync()
    {
        int mine = asking = ++question;
        if (isResetOld) (Reset, ResetProblem, isResetOld) = ([], StatusTexts.Waiting, false);
        while (connection.Session is { Snapshot.IsConnected: true } session)
        {
            BoxIdentity? of = asked = session.Snapshot.Identity; // before the question: a later one would claim an answer from before a restart
            Answer<ResetInfo> answer = await session.ReadResetInfoAsync();
            if (mine != question) return; // the page was closed, or another box or start is asked about
            answered = of;
            Reset = answer.Value == null ? [] : ResetRows(answer.Value);
            isResetRefused = answer.Result.Outcome == CommandOutcome.Refused && answer.Result.ErrorCode != BoxError.NotIdentified;
            bool isSpoiled = answer.Value == null && answer.Result is { Outcome: CommandOutcome.Unknown, Answer: not "" };
            ResetProblem = answer.Value != null ? "" : isResetRefused || isSpoiled ? answer.Result.Message : StatusTexts.AsksAgain;
            if (answer.Value != null || isResetRefused)
            {
                if (ReferenceEquals(asked, of)) break;
                continue;
            }

            await Task.Delay(AskAgainAfter);
            if (mine != question) return;
        }

        if (asking == mine) asking = 0;
    }

    /// <summary>The list that is there if nothing changed, because a new one is drawn from scratch.</summary>
    private static IReadOnlyList<StatusRow> Changed(IReadOnlyList<StatusRow> before, IReadOnlyList<StatusRow> now) => before.SequenceEqual(now) ? before : now;

    internal static List<StatusRow> StateRows(BoxStatus status, BoxIdentity? box)
    {
        var rows = new List<StatusRow>
        {
            new(StatusTexts.State, StatusTexts.OfState(status.State)),
            status.Error == 0
                ? new(StatusTexts.StickyError, StatusTexts.None)
                : new(StatusTexts.StickyError, status.Error.ToString(CultureInfo.InvariantCulture),
                    BoxError.Describe(status.Error) + " " + StatusTexts.ErrorStays, StatusLevel.Bad),
        };
        if (box != null) rows.AddRange([new(StatusTexts.Firmware, box.Firmware), new(StatusTexts.Model, box.Model), new(StatusTexts.SerialNumber, box.Serial)]);
        return rows;
    }

    internal static List<StatusRow> FaultRows(BoxFaults faults, PowerOutputs? outputs)
    {
        var rows = new List<StatusRow>();
        for (int bit = 0; bit < 32; bit++)
        {
            var fault = (BoxFaults)(1u << bit);
            if (!faults.HasFlag(fault) || (fault == BoxFaults.MotorFedBack && faults.HasFlag(BoxFaults.MotorSupplyBase))) continue;
            PowerOutputState? output = fault <= BoxFaults.PowerOutput4 && bit < outputs?.Outputs.Count ? outputs.Outputs[bit].State : null; // bit 0 is output 1
            // the reason of that fault, not another one
            BoxFaults reason = fault == BoxFaults.MotorSupplyBase && faults.HasFlag(BoxFaults.MotorFedBack) ? BoxFaults.MotorFedBack : fault;
            rows.Add(new(BoxText.Describe(fault)[0], "", StatusTexts.Explain(reason, output) ?? "", StatusLevel.Bad));
        }

        return rows;
    }

    /// <summary>Every flag that the app knows, set or not, and those that are set but unknown.</summary>
    internal static List<StatusRow> FlagRows(BoxFlags flags)
    {
        bool safeMode = flags.HasFlag(BoxFlags.SafeMode);
        var rows = new List<StatusRow>();
        for (int bit = 0; bit < 32; bit++)
        {
            var flag = (BoxFlags)(1u << bit);
            bool set = flags.HasFlag(flag);
            if (!set && !Enum.IsDefined(flag)) continue;
            string name = BoxText.Describe(flag)[0];
            if (flag == BoxFlags.PowerPresent && !set)
                rows.Add(new(name, safeMode ? StatusTexts.NotKnown : StatusTexts.No, StatusTexts.NoPower(safeMode), StatusLevel.Warning));
            else if (!set) rows.Add(new(name, StatusTexts.No));
            else if (flag == BoxFlags.DewReduced && !safeMode && !flags.HasFlag(BoxFlags.PowerPresent))
                rows.Add(new(name, StatusTexts.Yes, StatusTexts.ReducedWithoutPower, StatusLevel.Warning));
            else rows.Add(new(name, StatusTexts.Yes, StatusTexts.Explain(flag, safeMode) ?? "", LevelOf(flag, safeMode)));
        }

        return rows;
    }

    private static StatusLevel LevelOf(BoxFlags flag, bool safeMode) => flag switch
    {
        BoxFlags.PowerPresent or BoxFlags.ExtensionFitted or BoxFlags.ProfileChanged => StatusLevel.Normal,
        BoxFlags.EepromFault when !safeMode => StatusLevel.Bad,
        _ => StatusLevel.Warning,
    };

    internal static List<StatusRow> HousekeepingRows(Housekeeping h) =>
    [
        new(StatusTexts.InsideTemperature, Tenths(h.InsideTemperature, "°C")),
        new(StatusTexts.InsideHumidity, Tenths(h.InsideHumidity, "%")),
        new(StatusTexts.McuTemperature, Tenths(h.McuTemperature, "°C")),
        new(StatusTexts.McuSupply, h.McuSupply is { } mv ? (mv / 1000.0).ToString("0.00", CultureInfo.InvariantCulture) + " V" : StatusTexts.NotAvailable),
        new(StatusTexts.HottestDriver, Driver(h.DriverTemperature)),
        new(StatusTexts.Driver(1), Driver(h.Driver1)),
        new(StatusTexts.Driver(2), Driver(h.Driver2)),
        new(StatusTexts.Driver(3), Driver(h.Driver3)),
        h.Warnings == 0
            ? new(StatusTexts.Warnings, StatusTexts.None)
            : new(StatusTexts.Warnings, string.Join("; ", BoxText.Describe(h.Warnings)), "", StatusLevel.Warning),
    ];

    internal static List<StatusRow> ResetRows(ResetInfo info)
    {
        bool watchdog = (info.Causes & (ResetCauses.Watchdog | ResetCauses.WindowWatchdog)) != 0;
        return
        [
            new(StatusTexts.Cause, info.Causes == 0 ? StatusTexts.NotKnown : string.Join("; ", BoxText.Describe(info.Causes)),
                watchdog ? StatusTexts.WatchdogStart : "", watchdog ? StatusLevel.Warning : StatusLevel.Normal),
            new(StatusTexts.StoppedIn, BoxText.Describe(info.LastStage)),
            new(BoxText.Describe(BoxFlags.SafeMode)[0], info.SafeMode ? StatusTexts.Yes : StatusTexts.No, "", info.SafeMode ? StatusLevel.Warning : StatusLevel.Normal),
        ];
    }

    private static string Tenths(double? value, string unit) =>
        value is { } v ? v.ToString("0.0", CultureInfo.InvariantCulture) + " " + unit : StatusTexts.NotAvailable;

    private static string Driver(int? temperature) => temperature is { } t ? BoxText.DescribeDriver(t) : StatusTexts.NotAvailable;
}
