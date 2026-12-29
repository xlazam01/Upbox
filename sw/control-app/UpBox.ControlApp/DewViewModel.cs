// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The Dew Channels, the air outside and inside the box, and the fan (#379). The input and the Power Outputs are to join them (#378).</summary>
public sealed partial class DewViewModel : Page
{
    private readonly BoxConnection connection;
    private readonly DispatcherTimer clock; // no event tells that an answer is missing
    private bool isOpen;
    private BoxTarget? shown;

    public DewViewModel(BoxConnection connection)
        : base("dew", DewTexts.Page)
    {
        this.connection = connection;
        connection.Changed += Refresh;
        connection.Settings.Answered += key =>
        {
            if (key.StartsWith("dew.", StringComparison.Ordinal)) Refresh();
        };
        clock = new(TimeSpan.FromSeconds(1), DispatcherPriority.Background, (_, _) => Refresh());
        clock.Stop(); // that constructor starts it
    }

    /// <summary>Why there are no values, or only old ones. Empty while there is a connection.</summary>
    [ObservableProperty]
    public partial string Message { get; private set; } = DewTexts.NeedsABox;

    [ObservableProperty]
    public partial bool HasValues { get; private set; }

    [ObservableProperty]
    public partial IReadOnlyList<DewChannelViewModel> Channels { get; private set; } = [];

    /// <summary>Why <see cref="Channels"/> is empty or old.</summary>
    [ObservableProperty]
    public partial string DewProblem { get; private set; } = "";

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> Air { get; private set; } = [];

    /// <summary>Why <see cref="Air"/> is empty or old, or that the sensor is missing.</summary>
    [ObservableProperty]
    public partial string AirProblem { get; private set; } = "";

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> Inside { get; private set; } = [];

    [ObservableProperty]
    public partial string InsideProblem { get; private set; } = "";

    [ObservableProperty]
    public partial IReadOnlyList<StatusRow> FanRows { get; private set; } = [];

    [ObservableProperty]
    public partial string FanProblem { get; private set; } = "";

    /// <summary>The box no longer tries to start the fan.</summary>
    [ObservableProperty]
    public partial bool HasFanFailed { get; private set; }

    /// <summary>Why the fault of the fan was not cleared.</summary>
    [ObservableProperty]
    public partial string FanResult { get; private set; } = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ClearFanCommand))]
    private partial bool CanClearFan { get; set; }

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
    }

    private void Refresh()
    {
        if (shown != connection.Target)
        {
            shown = connection.Target;
            foreach (DewChannelViewModel channel in Channels) channel.Forget();
            Channels = [];
            FanResult = "";
        }

        if (!isOpen) return;
        BoxSnapshot? now = connection.Snapshot;
        bool isConnected = now is { IsConnected: true };
        Reading<DewChannels>? dew = now?.Get(Polls.DewChannels);
        Reading<AmbientAir>? air = now?.Get(Polls.AmbientAir);
        Reading<Housekeeping>? housekeeping = now?.Get(Polls.Housekeeping);
        Reading<Fan>? fan = now?.Get(Polls.Fan);
        Reading? any = new Reading?[] { dew, air, housekeeping, fan }.Where(r => r != null).MaxBy(r => r!.Time);
        HasValues = isConnected || any != null;
        Message = isConnected ? "" : any != null ? StatusTexts.LastValues(StatusTexts.ConnectionLost, StatusViewModel.TimeOf(any))
            : now != null && connection.IsWanted ? DewTexts.Waiting : DewTexts.NeedsABox;
        if (!HasValues) return;

        // after a loss all values are as old as Message says
        DateTimeOffset at = isConnected ? DateTimeOffset.UtcNow : any!.Time;
        BoxFlags flags = now!.Get(Polls.Status)?.Value?.Flags ?? BoxFlags.None;
        bool isSafeMode = flags.HasFlag(BoxFlags.SafeMode);
        bool isAirMissing = air?.ErrorCode == BoxError.NoSensor;

        AirProblem = ProblemOf(now, Polls.AmbientAir, at);
        bool isAirCurrent = isAirMissing || AirProblem == "";
        Air = Changed(Air, isAirMissing ? AirRows(new(null, null, null)) : air?.Value is { } a ? AirRows(a) : []);

        InsideProblem = StatusViewModel.HousekeepingProblemOf(now, at);
        if (InsideProblem == StatusTexts.Waiting) InsideProblem = DewTexts.Waiting;
        Inside = Changed(Inside, housekeeping?.Value is { } h ? InsideRows(h, isSafeMode) : []);

        DewProblem = ProblemOf(now, Polls.DewChannels, at);
        ShowChannels(dew, new(isConnected && DewProblem == "", isSafeMode, flags.HasFlag(BoxFlags.DewReduced), isAirCurrent ? air?.Value?.DewPoint : null, isAirMissing, now.Identity));

        FanProblem = ProblemOf(now, Polls.Fan, at);
        FanRows = Changed(FanRows, fan?.Value is { } f ? RowsOf(f, isSafeMode) : []);
        HasFanFailed = fan?.Value?.State == FanState.Failed;
        CanClearFan = isConnected && HasFanFailed;
        if (!HasFanFailed) FanResult = "";
    }

    private void ShowChannels(Reading<DewChannels>? reading, DewSurroundings around)
    {
        IReadOnlyList<DewChannel> now = reading?.Value?.Channels ?? [];
        if (Channels.Count != now.Count)
        {
            foreach (DewChannelViewModel channel in Channels) channel.Forget();
            Channels = [.. Enumerable.Range(1, now.Count).Select(n => new DewChannelViewModel(connection, n, Refresh))];
            connection.Settings.Prefer(Enumerable.Range(1, now.Count).SelectMany(n => new[] { "name", "offset", "fallback", "max" }.Select(s => KeyOf(n, s))));
        }

        for (int i = 0; i < now.Count; i++) Channels[i].Show(now[i], reading!.Time, SettingsOf(i + 1), around);
    }

    private static string ProblemOf<T>(BoxSnapshot now, Poll<T> poll, DateTimeOffset at)
        where T : class
    {
        string why = StatusViewModel.ProblemOf(now, poll, at);
        return why == StatusTexts.Waiting ? DewTexts.Waiting : why;
    }

    /// <summary>The list that is there if nothing changed, because a new one is drawn from scratch.</summary>
    private static IReadOnlyList<StatusRow> Changed(IReadOnlyList<StatusRow> before, IReadOnlyList<StatusRow> now) => before.SequenceEqual(now) ? before : now;

    private static List<StatusRow> AirRows(AmbientAir air) =>
    [
        Row(DewTexts.AirTemperature, DewTexts.Celsius(air.Temperature), air.Temperature == null),
        Row(DewTexts.AirHumidity, DewTexts.Humidity(air.Humidity), air.Humidity == null),
        Row(DewTexts.DewPoint, DewTexts.Celsius(air.DewPoint), air.DewPoint == null),
    ];

    private static List<StatusRow> InsideRows(Housekeeping h, bool isSafeMode)
    {
        bool isHot = h.Warnings.HasFlag(HousekeepingWarnings.InsideAirHot);
        return
        [
            isSafeMode && h.InsideTemperature == null ? new(StatusTexts.InsideTemperature, DewTexts.NotInSafeMode)
                : isHot ? new(StatusTexts.InsideTemperature, DewTexts.Celsius(h.InsideTemperature), DewTexts.InsideTooWarm, StatusLevel.Warning)
                : Row(StatusTexts.InsideTemperature, DewTexts.Celsius(h.InsideTemperature), h.InsideTemperature == null),
            isSafeMode && h.InsideHumidity == null ? new(StatusTexts.InsideHumidity, DewTexts.NotInSafeMode)
                : Row(StatusTexts.InsideHumidity, DewTexts.Humidity(h.InsideHumidity), h.InsideHumidity == null),
            Row(StatusTexts.McuTemperature, DewTexts.Celsius(h.McuTemperature), h.McuTemperature == null),
        ];
    }

    private static List<StatusRow> RowsOf(Fan fan, bool isSafeMode)
    {
        if (fan.State == FanState.NotFitted)
            return [isSafeMode ? new(DewTexts.FanStateRow, DewTexts.FanInSafeMode) : new(DewTexts.FanStateRow, DewTexts.FanNotFitted, DewTexts.FanNotFittedHint)];
        return
        [
            fan.State switch
            {
                FanState.Stalled => new(DewTexts.FanStateRow, DewTexts.OfFan(fan.State), DewTexts.FanStalled, StatusLevel.Bad),
                FanState.Failed => new(DewTexts.FanStateRow, DewTexts.OfFan(fan.State), DewTexts.FanFailed, StatusLevel.Bad),
                _ => new(DewTexts.FanStateRow, DewTexts.OfFan(fan.State), DewTexts.FanFollows),
            },
            new(DewTexts.FanLevel, DewTexts.Percent(fan.Duty)),
            new(DewTexts.FanSpeed, DewTexts.Rpm(fan.Speed)),
        ];
    }

    private static StatusRow Row(string name, string value, bool isMissing) => new(name, value, "", isMissing ? StatusLevel.Warning : StatusLevel.Normal);

    [RelayCommand(CanExecute = nameof(CanClearFan))]
    private async Task ClearFanAsync()
    {
        IBoxSession? session = connection.Session;
        FanResult = "";
        CommandResult result = await connection.ExecuteAsync(FanCommands.Clear);
        if (connection.Session == session) FanResult = result.Message;
    }

    // ---------------------------------------------------------------- settings

    private static string KeyOf(int channel, string setting) => "dew." + channel + "." + setting;

    private DewChannelSettings SettingsOf(int channel)
    {
        return new(Value("name"), Number("offset"), Number("fallback"), Number("max"));

        // They are read again at once after a restart, and also after a missed answer. Without the last values the
        // buttons would jump each time. If the box does not give them, they go.
        string? Value(string setting) => connection.Settings.Problem == "" ? connection.Settings.Last(KeyOf(channel, setting)) : connection.Settings.Get(KeyOf(channel, setting));

        int? Number(string setting) => int.TryParse(Value(setting), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n) ? n : null;
    }
}
