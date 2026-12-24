// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The ASCOM Switch device: one on/off switch per Power Output, switch 0 being Power Output 1. The numbers never
/// change, because NINA sequences store a switch by its number. A protected output is read-only. An output that a fault
/// has latched reads off, cannot be switched on, and is cleared by switching it off.
/// </summary>
[ComVisible(true)]
[Guid(Devices.SwitchClsid)]
[ProgId(Devices.SwitchProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(ISwitchV3))]
public sealed class Switch : DeviceBase, ISwitchV3
{
    private const int ReadBackTimeoutMs = 3000;

    // The firmware judges an output from 3 ms after switching it on, so a short is known a little after its OK.
    private const int TripMs = 30;

    private readonly Dictionary<int, Task> changes = []; // the last asynchronous one of each output; also its lock

    internal Switch(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Switch";

    public override string Description => "UpBox Power Outputs";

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

    public short MaxSwitch => (short)Box().Outputs.Count;

    public string GetSwitchName(short id) => OutputSettings.Name(Box().Now, Output(id));

    public string GetSwitchDescription(short id) =>
        "Power Output " + Output(id) + (BoxText.DescribeFault(Box().Outputs[id].State) is { } fault ? ", " + fault : "") +
        (CanWrite(id) ? "" : ", protected: it can only be switched in the Control App");

    public bool CanWrite(short id) => !OutputSettings.IsProtected(Box().Now, Output(id));

    /// <summary>Whether the output has power: false too after a fault or without 12 V.</summary>
    public bool GetSwitch(short id) => Box().Outputs[Output(id) - 1].State == PowerOutputState.On;

    public double GetSwitchValue(short id) => GetSwitch(id) ? 1 : 0;

    public double MinSwitchValue(short id) => Constant(id, 0);

    public double MaxSwitchValue(short id) => Constant(id, 1);

    public double SwitchStep(short id) => Constant(id, 1);

    public override IStateValueCollection DeviceState
    {
        get
        {
            var (_, now, outputs) = Box();
            var values = new List<IStateValue>();
            for (short id = 0; id < outputs.Count; id++)
            {
                bool on = outputs[id].State == PowerOutputState.On;
                values.Add(new StateValue("GetSwitch" + id, on));
                values.Add(new StateValue("GetSwitchValue" + id, on ? 1.0 : 0.0));
                values.Add(new StateValue("StateChangeComplete" + id, IsComplete(id + 1)));
            }

            values.Add(new StateValue("TimeStamp", now.Get(Polls.PowerOutputs)!.Time.UtcDateTime));
            return new StateValueCollection(values);
        }
    }

    /// <summary>The Power Output behind a switch, counted from 1 as in the protocol and on the box.</summary>
    private int Output(short id)
    {
        int count = Box().Outputs.Count;
        if (id < 0 || id >= count)
            throw new InvalidValueException("Switch number", id.ToString(), "0 to " + (count - 1));
        return id + 1;
    }

    private double Constant(short id, double value)
    {
        Output(id);
        return value;
    }

    // ---------------------------------------------------------------- switching

    public void SetSwitch(short id, bool state) => Change(nameof(SetSwitch), id, state).GetAwaiter().GetResult();

    public void SetSwitchValue(short id, double value) => Change(nameof(SetSwitchValue), id, value).GetAwaiter().GetResult();

    /// <summary>The names belong to the Rig Profile, which is edited in the Control App.</summary>
    public void SetSwitchName(short id, string name)
    {
        Output(id);
        throw new MethodNotImplementedException(nameof(SetSwitchName));
    }

    public bool CanAsync(short id) => CanWrite(id);

    public void SetAsync(short id, bool state) => Start(id, () => Change(nameof(SetAsync), id, state));

    public void SetAsyncValue(short id, double value) => Start(id, () => Change(nameof(SetAsyncValue), id, value));

    public bool StateChangeComplete(short id)
    {
        Task? change;
        int output = Output(id);
        lock (changes) changes.TryGetValue(output, out change);
        if (change is not { IsCompleted: true }) return change == null;
        change.GetAwaiter().GetResult(); // throws what went wrong
        return true;
    }

    /// <summary>A command on its way to the box cannot be called back.</summary>
    public void CancelAsync(short id)
    {
        Output(id);
        throw new MethodNotImplementedException(nameof(CancelAsync));
    }

    private bool IsComplete(int output)
    {
        lock (changes) return !changes.TryGetValue(output, out Task change) || change.IsCompleted;
    }

    private void Start(short id, Func<Task> change)
    {
        lock (changes) changes[Output(id)] = change();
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
        if (!CanWrite(id)) throw new MethodNotImplementedException(method + " for the protected Power Output " + (id + 1));
    }

    private static async Task SwitchAsync(BoxSession session, int output, bool on)
    {
        CommandResult result = await (on ? session.SwitchPowerOutputAsync(output, true) : session.SwitchPowerOutputOffAndClearAsync(output)).ConfigureAwait(false);
        if (on && (result.IsDone || result.ErrorCode == BoxError.LatchedFault) &&
            await WhyLatched(session, output, result.IsDone).ConfigureAwait(false) is { } fault)
        {
            string problem = "Power Output " + output + " was " + fault + ". Remove the cause, switch the output off to clear the fault, then on again.";
            Log.Write(problem);
            await ReadBack(session, output, false).ConfigureAwait(false);
            throw new ASCOM.InvalidOperationException(problem);
        }

        string what = "Power Output " + output + (on ? " on" : " off");
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));
        if (!result.IsDone) throw Errors.Of(session, result, what + ": " + result.Message);

        await ReadBack(session, output, on).ConfigureAwait(false);
    }

    /// <summary>Asks the box why an output is latched off. Null if it is not, or if the box does not tell.</summary>
    /// <param name="justSwitchedOn">Gives a short the time to show.</param>
    private static async Task<string?> WhyLatched(BoxSession session, int output, bool justSwitchedOn)
    {
        if (justSwitchedOn) await Task.Delay(TripMs).ConfigureAwait(false);
        PowerOutputs? now = (await session.ReadPowerOutputsAsync().ConfigureAwait(false)).Value;
        return now?.Outputs.Count >= output ? BoxText.DescribeFault(now.Outputs[output - 1].State) : null;
    }

    /// <summary>Until the next reading the snapshot still shows the state before the command. It can also be another one by then.</summary>
    private static async Task ReadBack(BoxSession session, int output, bool on)
    {
        DateTimeOffset done = DateTimeOffset.UtcNow;
        var waited = Stopwatch.StartNew();
        while (waited.ElapsedMilliseconds < ReadBackTimeoutMs && session.Snapshot.Get(Polls.PowerOutputs) is { } reading &&
               reading.Time <= done && reading.Value?.Outputs[output - 1].State == PowerOutputState.On != on)
            await Task.Delay(10).ConfigureAwait(false);
    }
}
