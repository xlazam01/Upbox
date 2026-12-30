// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Threading;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// Keeps the last hour of the box in memory (#380), whichever page is open. It asks the box for nothing: it looks at the
/// answers that the session has anyway. After a connection loss it keeps what it has, until the box is back or another
/// one is chosen.
/// </summary>
public sealed class HourRecorder
{
    // columns
    public const int MaxChannels = 4; // of each kind in the protocol
    public const int Input = 0, Output = 1, Air = 5, DewPoint = 6, Probe = 7, Inside = 11, Mcu = 12, DewLevel = 13, FanLevel = 17, Columns = 18;

    private readonly BoxConnection connection;
    private readonly DispatcherTimer timer;
    private BoxTarget? of;
    private BoxIdentity? identity;
    private bool isAgain; // still to be noted

    public HourRecorder(BoxConnection connection)
    {
        this.connection = connection;
        // twice a second, so that a late one leaves out no second
        timer = new(TimeSpan.FromMilliseconds(500), DispatcherPriority.Background, (_, _) => Record());
        timer.Stop(); // that constructor starts it
        connection.Changed += () =>
        {
            Record();
            timer.IsEnabled = connection.Session != null;
        };
    }

    /// <summary>There is a new row, or all are gone.</summary>
    public event Action? Changed;

    public LastHour Hour { get; } = new(Columns);

    /// <summary>How many the box has had since the first row.</summary>
    public int Outputs { get; private set; }

    /// <inheritdoc cref="Outputs"/>
    public int DewChannels { get; private set; }

    /// <summary>The box has reported a fan since the first row.</summary>
    public bool HasFan { get; private set; }

    /// <summary>Only a test gives one of its own.</summary>
    public Func<DateTimeOffset> Clock { get; set; } = () => DateTimeOffset.UtcNow;

    /// <summary>The timer calls it. In a second that has a row already it does nothing.</summary>
    public void Record()
    {
        if (connection.Target is { } target && target != of)
        {
            (of, identity, isAgain) = (target, null, false);
            (Outputs, DewChannels, HasFan) = (0, 0, false);
            Hour.Clear();
            Changed?.Invoke();
        }

        if (connection.Snapshot is not { IsConnected: true } now)
        {
            Hour.Break(RowNote.NotConnected);
            return;
        }

        if (!ReferenceEquals(now.Identity, identity))
        {
            isAgain |= identity != null;
            identity = now.Identity;
        }

        DateTimeOffset at = Clock();
        Span<float> row = stackalloc float[Columns];
        Read(now, at, row);
        if (!Hour.Add(at, row, isAgain ? RowNote.ConnectedAgain : RowNote.None)) return;
        isAgain = false;
        Changed?.Invoke();
    }

    private void Read(BoxSnapshot now, DateTimeOffset at, Span<float> row)
    {
        row.Fill(float.NaN);
        row[Input] = Amperes(Current(Polls.Input)?.Current);
        if (Current(Polls.PowerOutputs) is { } outputs)
        {
            int count = Math.Min(outputs.Outputs.Count, MaxChannels);
            Outputs = Math.Max(Outputs, count);
            for (int i = 0; i < count; i++) row[Output + i] = Amperes(outputs.Outputs[i].Current);
        }

        if (Current(Polls.AmbientAir) is { } air) (row[Air], row[DewPoint]) = (Celsius(air.Temperature), Celsius(air.DewPoint));
        if (Current(Polls.Housekeeping) is { } box) (row[Inside], row[Mcu]) = (Celsius(box.InsideTemperature), Celsius(box.McuTemperature));
        if (Current(Polls.DewChannels) is { } dew)
        {
            int count = Math.Min(dew.Channels.Count, MaxChannels);
            DewChannels = Math.Max(DewChannels, count);
            for (int i = 0; i < count; i++) (row[Probe + i], row[DewLevel + i]) = (Celsius(dew.Channels[i].Probe), dew.Channels[i].Duty);
        }

        if (Current(Polls.Fan) is { State: not FanState.NotFitted } fan) (row[FanLevel], HasFan) = (fan.Duty, true);

        // as on the other pages: not one that the box has not answered for some seconds
        T? Current<T>(Poll<T> poll)
            where T : class
            => StatusViewModel.ProblemOf(now, poll, at) == "" ? now.Get(poll)!.Value : null;

        static float Amperes(int? milliamperes) => milliamperes / 1000f ?? float.NaN;
        static float Celsius(double? value) => (float?)value ?? float.NaN;
    }
}
