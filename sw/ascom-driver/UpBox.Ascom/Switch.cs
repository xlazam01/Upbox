// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The ASCOM Switch device: one on/off switch per Power Output, switch 0 being Power Output 1, and their currents as
/// readings. The numbers never change, because NINA sequences store a switch by its number. A protected output is
/// read-only. An output that a fault has latched reads off, and is cleared by switching it on or off.
/// </summary>
[ComVisible(true)]
[Guid(Devices.SwitchClsid)]
[ProgId(Devices.SwitchProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(ISwitchV3))]
public sealed class Switch : DeviceBase, ISwitchV3
{
    // The numbers of #293. ASCOM allows no gap, so those of later versions are listed as readings that are always 0.
    // The Extension Module gets 30 to 39: a fourth Power Output must not become switch 3.
    private const int OutputCount = 3;
    private static readonly string[] Later =
        ["Dew 1", "Dew 2", "Dew 1 automatic", "Dew 2 automatic", "Input voltage", "Input current", "Input power"];
    private static readonly int FirstCurrent = OutputCount + Later.Length; // 10
    private static readonly int SwitchCount = FirstCurrent + OutputCount;

    // In A. More than the box can report: 23.7 A, where it takes the signal for a fault, with the highest gain setting.
    private const double MaxCurrent = 40, CurrentStep = 0.01, UnknownCurrent = -1;

    // How long an output has to stay on before switching it on counts as done. On the bench a short latched 51 to 143 ms
    // after the first loss of 12 V, and the box can wait 100 ms after a clear before it switches the output on.
    private const int SteadyMs = 250;

    // The same once 12 V was lost, which a short can do for 0.42 s at a time, with short losses before and after it.
    private const int SteadyAfterLossMs = 1000;

    // The slowest short on the bench latched after 2.7 s, on a 5 A power brick (#469).
    private const int WatchMs = 5000;

    private const string ClearBySwitching = "Remove the cause, then switch it on again, which clears the fault.";

    private readonly Dictionary<int, Task> changes = []; // the last asynchronous one of each switch; also its lock

    private readonly Func<long> clock;

    /// <param name="clock">The time in ms by which switching on is watched. Only a test gives one of its own.</param>
    internal Switch(SharedBox box, Func<long>? clock = null)
        : base(box)
    {
        var running = Stopwatch.StartNew();
        this.clock = clock ?? (() => running.ElapsedMilliseconds);
    }

    public override string Name => "UpBox Switch";

    public override string Description => "UpBox Power Outputs and their currents";

    public override short InterfaceVersion => 3;

    // ---------------------------------------------------------------- connection

    private protected override bool IsRead(BoxSnapshot now) => now.Get(Polls.PowerOutputs) != null && OutputSettings.AreRead(now);

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        now.Get(Polls.PowerOutputs) is { Value: null } refused ? BoxError.Describe(refused.ErrorCode) : null;

    /// <exception cref="NotConnectedException">Never connected, or the connection is lost at the moment.</exception>
    private (BoxSession Session, BoxSnapshot Now, IReadOnlyList<PowerOutput> Outputs) Box()
    {
        var (session, now) = ConnectedBox();
        return now.Get(Polls.PowerOutputs)?.Value is { } outputs ? (session, now, outputs.Outputs) : throw Lost(now);
    }

    // ---------------------------------------------------------------- reading

    public short MaxSwitch
    {
        get
        {
            Box();
            return (short)SwitchCount;
        }
    }

    public string GetSwitchName(short id)
    {
        BoxSnapshot now = Checked(id).Now;
        if (IsOutput(id)) return OutputSettings.Name(now, id + 1);
        return IsCurrent(id) ? OutputSettings.Name(now, CurrentOf(id)) + " current" : LaterName(id);
    }

    /// <summary>NINA reads it only when it connects, and shows no unit of its own.</summary>
    public string GetSwitchDescription(short id)
    {
        var (_, now, outputs) = Checked(id);
        if (IsCurrent(id)) return "Current of Power Output " + CurrentOf(id) + " in A. -1: not known";
        if (!IsOutput(id)) return LaterName(id) + ". Always 0";

        int output = id + 1;
        PowerOutputState state = Get(outputs, output).State;
        string? fault = BoxText.DescribeFault(state);

        // Without 12 V the state does not show a fault, and the status does not tell which one it is.
        if (state == PowerOutputState.NotAvailable && now.Get(Polls.Status)?.Value?.Faults.HasFlag(BoxStatus.FaultOf(output)) == true)
            fault = "switched off by a fault";
        return "Power Output " + output + (fault == null ? "" : ", " + fault) +
            (OutputSettings.IsProtected(now, output) ? ", protected: it can only be switched in the Control App" : "");
    }

    public bool CanWrite(short id)
    {
        BoxSnapshot now = Checked(id).Now;
        return IsOutput(id) && !OutputSettings.IsProtected(now, id + 1);
    }

    /// <summary>Whether the output has power: false too after a fault or without 12 V. For a reading, whether it is above 0.</summary>
    public bool GetSwitch(short id) => GetSwitchValue(id) > 0;

    public double GetSwitchValue(short id) => Value(Checked(id).Outputs, id);

    public double MinSwitchValue(short id) => Constant(id, UnknownCurrent, 0);

    public double MaxSwitchValue(short id) => Constant(id, MaxCurrent, 1);

    public double SwitchStep(short id) => Constant(id, CurrentStep, 1);

    public override IStateValueCollection DeviceState
    {
        get
        {
            var (_, now, outputs) = Box();
            var values = new List<IStateValue>();
            for (short id = 0; id < SwitchCount; id++)
            {
                double value = Value(outputs, id);
                values.Add(new StateValue("GetSwitch" + id, value > 0));
                values.Add(new StateValue("GetSwitchValue" + id, value));
                values.Add(new StateValue("StateChangeComplete" + id, IsComplete(id)));
            }

            values.Add(new StateValue("TimeStamp", now.Get(Polls.PowerOutputs)!.Time.UtcDateTime));
            return new StateValueCollection(values);
        }
    }

    private static bool IsOutput(short id) => id < OutputCount;

    private static bool IsCurrent(short id) => id >= FirstCurrent;

    /// <summary>The Power Output that a current belongs to, counted from 1 as in the protocol and on the box.</summary>
    private static int CurrentOf(short id) => id - FirstCurrent + 1;

    private static string LaterName(short id) => Later[id - OutputCount] + " (not in this version)";

    private static double Value(IReadOnlyList<PowerOutput> outputs, short id)
    {
        if (IsOutput(id)) return Get(outputs, id + 1).State == PowerOutputState.On ? 1 : 0;
        return IsCurrent(id) ? Current(Get(outputs, CurrentOf(id))) : 0;
    }

    private static double Current(PowerOutput output) =>
        output.State == PowerOutputState.NotAvailable ? 0 // the box sends no current without 12 V
        : output.Current is { } milliamps ? (double)Math.Round(milliamps / 1000m, 2, MidpointRounding.AwayFromZero)
        : output.State is PowerOutputState.Off or PowerOutputState.Overcurrent or PowerOutputState.SwitchFault ? 0
        : UnknownCurrent;

    /// <summary>An output that the box does not report has a state that says nothing.</summary>
    private static PowerOutput Get(IReadOnlyList<PowerOutput> outputs, int output) =>
        output <= outputs.Count ? outputs[output - 1] : new((PowerOutputState)(-1), null);

    /// <exception cref="InvalidValueException">There is no such switch.</exception>
    private (BoxSession Session, BoxSnapshot Now, IReadOnlyList<PowerOutput> Outputs) Checked(short id)
    {
        var box = Box();
        if (id < 0 || id >= SwitchCount)
            throw new InvalidValueException("Switch number", id.ToString(), "0 to " + (SwitchCount - 1));
        return box;
    }

    private double Constant(short id, double current, double other)
    {
        Checked(id);
        return IsCurrent(id) ? current : other;
    }

    // ---------------------------------------------------------------- switching

    public void SetSwitch(short id, bool state) => Change(nameof(SetSwitch), id, state).GetAwaiter().GetResult();

    public void SetSwitchValue(short id, double value) => Change(nameof(SetSwitchValue), id, value).GetAwaiter().GetResult();

    /// <summary>The names belong to the Rig Profile, which is edited in the Control App.</summary>
    public void SetSwitchName(short id, string name)
    {
        Checked(id);
        throw new MethodNotImplementedException(nameof(SetSwitchName));
    }

    public bool CanAsync(short id) => CanWrite(id);

    public void SetAsync(short id, bool state) => Start(id, () => Change(nameof(SetAsync), id, state));

    public void SetAsyncValue(short id, double value) => Start(id, () => Change(nameof(SetAsyncValue), id, value));

    public bool StateChangeComplete(short id)
    {
        Task? change;
        Checked(id);
        lock (changes) changes.TryGetValue(id, out change);
        if (change is not { IsCompleted: true }) return change == null;
        change.GetAwaiter().GetResult(); // throws what went wrong
        return true;
    }

    /// <summary>A command on its way to the box cannot be called back.</summary>
    public void CancelAsync(short id)
    {
        Checked(id);
        throw new MethodNotImplementedException(nameof(CancelAsync));
    }

    private bool IsComplete(short id)
    {
        lock (changes) return !changes.TryGetValue(id, out Task change) || change.IsCompleted;
    }

    private void Start(short id, Func<Task> change)
    {
        lock (changes) changes[id] = change();
    }

    private Task Change(string method, short id, double value)
    {
        CheckWritable(method, id);
        if (!(value >= 0 && value <= 1)) throw new InvalidValueException(method, value.ToString(), "0 to 1"); // also for NaN
        return Change(method, id, value >= 0.5);
    }

    private Task Change(string method, short id, bool on)
    {
        CheckWritable(method, id);
        return SwitchAsync(Box().Session, id + 1, on);
    }

    private void CheckWritable(string method, short id)
    {
        if (!CanWrite(id))
            throw new MethodNotImplementedException(method + (IsOutput(id) ? " for the protected Power Output " + (id + 1) : " for switch " + id + ", which is read-only"));
    }

    private async Task SwitchAsync(BoxSession session, int output, bool on)
    {
        CommandResult result;
        int identification;
        do
        {
            // Read before, or a loss right after the command could be missed. If the box was identified again in between,
            // the command was not sent. One that a loss has dropped stays an error.
            identification = session.Identification;
            result = await (on ? session.SwitchPowerOutputOnAndClearAsync(output, identification) : session.SwitchPowerOutputOffAndClearAsync(output)).ConfigureAwait(false);
        }
        while (on && result.Outcome == CommandOutcome.NotSent && !result.IsConnectionLost && session.Identification != identification);

        string what = "Power Output " + output + (on ? " on" : " off");
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));

        // The snapshot still shows the state before the command. This reads the new one into it.
        if (result.IsDone && on) await WatchSwitchedOn(session, output, identification).ConfigureAwait(false);
        else if (result.IsDone || result.ErrorCode == BoxError.LatchedFault)
        {
            PowerOutputState? now = StateOf(output, await session.ReadPowerOutputsAsync().ConfigureAwait(false));
            if (!result.IsDone) ThrowIfLatched(output, now);
        }

        if (!result.IsDone) throw Errors.Of(result, what + ": " + result.Message);
    }

    /// <summary>
    /// Ends when the output has stayed on for a while, and fails if it latches. A short can take 12 V down many times
    /// before the box latches the output, so its state then changes between "no 12 V" and "on" (PROTOCOL section 5).
    /// Only the state is asked for, so other programs and commands get their turn in between.
    /// </summary>
    /// <param name="identification">The one that the command belongs to. After a loss or a restart the state says nothing
    /// about it any more, also if the box is back before this method notices.</param>
    private async Task WatchSwitchedOn(BoxSession session, int output, int identification)
    {
        await Task.Yield(); // SetAsync returns now, also if the answers come at once
        long began = clock();
        long? onSince = null;
        bool powerLost = false;
        while (clock() - began < WatchMs)
        {
            long asked = clock();
            Answer<PowerOutputs> answer = await session.ReadPowerOutputsAsync(identification).ConfigureAwait(false);
            if (answer.Result.Outcome == CommandOutcome.NotSent)
            {
                string unknown = "Power Output " + output + " was switched on, but then ";
                bool interrupted = answer.Result.IsConnectionLost || session.Identification != identification;
                unknown += interrupted ? "the connection was lost or the box restarted. Read its state before you switch again." : "its state is not known: " + answer.Result.Message;
                Log.Write(unknown);
                throw interrupted ? new NotConnectedException(unknown) : new DriverException(unknown);
            }

            PowerOutputState? now = StateOf(output, answer);
            ThrowIfLatched(output, now);
            switch (now)
            {
                case null:
                    onSince = null;
                    break;
                case PowerOutputState.NotAvailable:
                    powerLost = true;
                    onSince = null;
                    break;
                case PowerOutputState.On:
                    onSince ??= clock();
                    if (asked - onSince >= (powerLost ? SteadyAfterLossMs : SteadyMs)) return;
                    break;
                default:
                    return; // another program has switched it off
            }
        }

        string problem = "Power Output " + output + " was switched on, but " + (powerLost
            ? "12 V is not steady. Check the output for a short circuit, and the 12 V supply. The output has power whenever 12 V is there."
            : "the box does not tell its state. Read it before you switch again.");
        Log.Write(problem);
        throw powerLost ? new ASCOM.InvalidOperationException(problem) : new DriverException(problem);
    }

    private static PowerOutputState? StateOf(int output, Answer<PowerOutputs> answer) =>
        answer.Value?.Outputs.Count >= output ? answer.Value.Outputs[output - 1].State : null;

    private static void ThrowIfLatched(int output, PowerOutputState? state)
    {
        if (state is not { } known || BoxText.DescribeFault(known) is not { } fault) return;
        string problem = "Power Output " + output + " was " + fault + ". " + ClearBySwitching;
        Log.Write(problem);
        throw new ASCOM.InvalidOperationException(problem);
    }

    /// <summary>What the user reads when a fault has switched an output off, also one that is no switch of this device.</summary>
    internal static string DescribeTrip(BoxSnapshot now, int output, string fault)
    {
        string number = "Power Output " + output, name = OutputSettings.Name(now, output);
        bool isWritable = output <= OutputCount && !OutputSettings.IsProtected(now, output);
        return number + (name == number ? "" : " (" + name + ")") + " was " + fault + ". " + (isWritable ? ClearBySwitching
            : "Remove the cause, then clear the fault with :62," + output + "# and switch it on with :61," + output + ",1# in the console of the Control App.");
    }
}
