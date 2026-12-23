// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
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

    private readonly BoxConnection connection;
    private bool isOpen;
    private BoxTarget? shown;
    private BoxIdentity? asked; // a new one after each identification, so also after a restart of the box
    private int question; // counts those for the reset information; only the latest one goes on

    public StatusViewModel(BoxConnection connection)
        : base("status", StatusTexts.Page)
    {
        this.connection = connection;
        connection.Changed += Refresh;
    }

    /// <summary>Why there are no values, or only old ones. Empty while the box is connected.</summary>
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

    /// <summary>Why <see cref="Housekeeping"/> is empty.</summary>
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
        asked = null;
        Refresh();
    }

    public override void Closed()
    {
        isOpen = false;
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
            (Reset, ResetProblem) = ([], "");
        }

        BoxSnapshot? now = connection.Snapshot;
        Reading<BoxStatus>? reading = now?.Get(Polls.Status);
        HasValues = reading?.Value != null;
        Message = now is not { IsConnected: true }
            ? HasValues ? StatusTexts.LastValues(reading!.Time.ToLocalTime().ToString("HH:mm:ss", CultureInfo.InvariantCulture)) : StatusTexts.NeedsABox
            : HasValues ? "" : WhyNoValue(now, Polls.Status, reading);
        if (reading?.Value is { } status)
        {
            IsSafeMode = status.Flags.HasFlag(BoxFlags.SafeMode);
            State = Changed(State, StateRows(status, now!.Identity));
            Faults = Changed(Faults, FaultRows(status.Faults, now.Get(Polls.PowerOutputs)?.Value));
            Flags = Changed(Flags, FlagRows(status.Flags));

            Reading<Housekeeping>? values = now.Get(Polls.Housekeeping);
            Housekeeping = Changed(Housekeeping, values?.Value is { } h ? HousekeepingRows(h) : []);
            HousekeepingProblem = values switch
            {
                { Value: not null } => "",
                { ErrorCode: BoxError.UnknownCommand } => StatusTexts.NoHousekeeping,
                _ => WhyNoValue(now, Polls.Housekeeping, values),
            };
        }

        if (now is { IsConnected: true } && !ReferenceEquals(asked, now.Identity)) _ = ReadResetInfoAsync(now.Identity);
    }

    private static string WhyNoValue(BoxSnapshot now, Poll poll, Reading? reading) =>
        now.NotUnderstood(poll) is { } answer ? BoxError.NotUnderstood(answer) : reading == null ? StatusTexts.Waiting : BoxError.Describe(reading.ErrorCode);

    /// <summary>Asks until the box has answered or refused. After a loss of the connection <see cref="Refresh"/> starts anew.</summary>
    private async Task ReadResetInfoAsync(BoxIdentity? identity)
    {
        asked = identity;
        int mine = ++question;
        while (connection.Session is { Snapshot.IsConnected: true } session)
        {
            Answer<ResetInfo> answer = await session.ReadResetInfoAsync();
            if (mine != question) return; // the page was closed, or another box or start is asked about
            Reset = answer.Value == null ? [] : ResetRows(answer.Value);
            bool isLost = answer.Value == null && answer.Result.Outcome != CommandOutcome.Refused;
            ResetProblem = answer.Value != null ? "" : isLost && answer.Result.Answer == "" ? StatusTexts.AsksAgain : answer.Result.Message;
            if (!isLost) return;
            await Task.Delay(AskAgainAfter);
            if (mine != question) return;
        }
    }

    /// <summary>The list that is there if nothing changed, because a new one is drawn from scratch.</summary>
    private static IReadOnlyList<StatusRow> Changed(IReadOnlyList<StatusRow> before, IReadOnlyList<StatusRow> now) => before.SequenceEqual(now) ? before : now;

    private static List<StatusRow> StateRows(BoxStatus status, BoxIdentity? box)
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

    private static List<StatusRow> FaultRows(BoxFaults faults, PowerOutputs? outputs)
    {
        var rows = new List<StatusRow>();
        for (int bit = 0; bit < 32; bit++)
        {
            var fault = (BoxFaults)(1u << bit);
            if (!faults.HasFlag(fault)) continue;
            PowerOutputState? output = fault <= BoxFaults.PowerOutput4 && bit < outputs?.Outputs.Count ? outputs.Outputs[bit].State : null; // bit 0 is output 1
            rows.Add(new(BoxText.Describe(fault)[0], "", StatusTexts.Explain(fault, output) ?? "", StatusLevel.Bad));
        }

        return rows;
    }

    /// <summary>Every flag that the app knows, set or not, and those that are set but unknown.</summary>
    private static List<StatusRow> FlagRows(BoxFlags flags)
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

    private static List<StatusRow> HousekeepingRows(Housekeeping h) =>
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

    private static List<StatusRow> ResetRows(ResetInfo info)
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
