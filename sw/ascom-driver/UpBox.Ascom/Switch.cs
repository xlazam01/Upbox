// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The ASCOM Switch device: one on/off switch per Power Output, switch 0 being Power Output 1, level and automatic mode of
/// the Dew Channels, and then the readings of <see cref="SwitchReading"/>. The numbers never change, because programs store
/// them. NINA stores the place in the list of writable switches, so only the protection of an output may make a switch
/// read-only, and not safe mode. What a fault has latched reads off, and is cleared by switching it on or off.
/// </summary>
[ComVisible(true)]
[Guid(Devices.SwitchClsid)]
[ProgId(Devices.SwitchProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(ISwitchV3))]
public sealed class Switch : DeviceBase, ISwitchV3
{
    // The first numbers of #293. A fourth Power Output, on the Extension Module, must not become switch 3.
    private const int OutputCount = 3, DewCount = 2;
    private const int FirstLevel = OutputCount, FirstAutomatic = FirstLevel + DewCount, FirstReading = FirstAutomatic + DewCount;
    private const int MaxLevel = 100; // %
    private static readonly int SwitchCount = FirstReading + SwitchReading.All.Length;

    // How long an output has to stay on before switching it on counts as done. On the bench a short latched 51 to 143 ms
    // after the first loss of 12 V, and the box can wait 100 ms after a clear before it switches the output on.
    private const int SteadyMs = 250;

    // The time after the begin of an on-time in which a shorted strap surely latches.
    private const int DewPulseMs = 100;

    // The same as SteadyMs once 12 V was lost, which a short can do for 0.42 s at a time, with short losses before and after it.
    private const int SteadyAfterLossMs = 1000;

    // The slowest short on the bench latched after 2.7 s, on a 5 A power brick (#469).
    private const int WatchMs = 5000;

    // How often a change is sent again when the box was identified again just before. A box that never answers one of the
    // polls is identified again after each of them, and the turn must not be kept for ever.
    private const int MaxTries = 3;

    // How long a call waits until the box has told what counts since it was identified again. A question that was lost is
    // asked again after 1 s, and the answer can take 1 s.
    private const int LockMs = 3000;

    private const string ClearBySwitching = "Remove the cause, then switch it on again, which clears the fault.";
    private const string ClearDew = "Remove the cause, then set its level or automatic mode again, which clears the fault.";

    private const string NoState = "the box does not tell its state. Read it before you switch again.";

    private readonly Dictionary<int, Task> changes = []; // the last asynchronous one of each switch; also its lock

    private readonly SharedBox box;
    private readonly Func<long> clock;

    /// <param name="clock">The time in ms by which switching on is watched. Only a test gives one of its own.</param>
    internal Switch(SharedBox box, Func<long>? clock = null)
        : base(box)
    {
        this.box = box;
        var running = Stopwatch.StartNew();
        this.clock = clock ?? (() => running.ElapsedMilliseconds);
    }

    public override string Name => "UpBox Switch";

    public override string Description => "UpBox Power Outputs, Dew Channels and readings";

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
        return IsOutput(id) ? OutputSettings.Name(now, id + 1)
            : IsDew(id) ? DewSettings.Name(now, ChannelOf(id)) + (IsLevel(id) ? "" : " automatic")
            : ReadingOf(id).Name(now);
    }

    /// <summary>
    /// NINA reads it only when it connects, and shows no unit of its own. So the text for safe mode has to stay true after
    /// safe mode has ended.
    /// </summary>
    public string GetSwitchDescription(short id)
    {
        var (_, now, outputs) = Checked(id);
        if (IsDew(id)) return DescribeDew(now, id);
        if (!IsOutput(id)) return ReadingOf(id).Description;

        int output = id + 1;
        PowerOutputState state = Get(outputs, output).State;
        string? fault = BoxText.DescribeFault(state);

        // Without 12 V the state does not show a fault, and the status does not tell which one it is.
        if (state == PowerOutputState.NotAvailable && now.Get(Polls.Status)?.Value?.Faults.HasFlag(BoxStatus.FaultOf(output)) == true)
            fault = "switched off by a fault";
        return "Power Output " + output + (fault == null ? "" : ", " + fault) +
            WaitFor(() => LockOf(output)) switch
            {
                OutputLock.None => "",
                OutputLock.Protected => ", protected: it can only be switched in the Control App",
                OutputLock.SafeMode => ", cannot be switched from here while the box is in safe mode. Use the page Power of the Control App",
                _ => ", cannot be switched from here at the moment, because the box has not told whether it is protected",
            };
    }

    private static string DescribeDew(BoxSnapshot now, short id)
    {
        int channel = ChannelOf(id);
        string? fault = BoxText.DescribeFault(Dew(now, channel).State);
        if (fault == null && now.Get(Polls.Status)?.Value?.Faults.HasFlag(FaultOfDew(channel)) == true) fault = "switched off by a fault";
        return "Dew Channel " + channel + (fault == null ? "" : ", " + fault) + (IsLevel(id)
            ? ": heating level in %. 0 switches it off, any other level heats with it and ends automatic mode. In automatic mode it is the level that the box applies now"
            : ": automatic mode, in which the box controls the level. Switching it off returns to the last manual level");
    }

    /// <summary>
    /// NINA counts the writable switches by it when it connects, and a sequence stores the place. So it stays the same in
    /// safe mode, in which every write is refused: a refused command is better than one that reaches another switch.
    /// </summary>
    public bool CanWrite(short id)
    {
        Checked(id);
        return IsDew(id) || IsOutput(id) && WaitFor(() => box.Locks.IsProtected(id + 1)) == false;
    }

    private OutputLock? LockOf(int output) => box.Locks.Of(output) is var now && now == OutputLock.NotKnown ? null : now;

    private T? WaitFor<T>(Func<T?> known)
        where T : struct
        => WaitForAsync(Box().Session, known, clock()).GetAwaiter().GetResult();

    /// <summary>
    /// What is known about an output. If the box was identified again just now, it waits for the answers of the regular
    /// polls, and asks nothing itself.
    /// </summary>
    /// <param name="known">Null: not told yet.</param>
    /// <param name="began">By <see cref="clock"/>, when the waiting began.</param>
    /// <exception cref="NotConnectedException">The connection was lost meanwhile.</exception>
    private async Task<T?> WaitForAsync<T>(BoxSession session, Func<T?> known, long began)
        where T : struct
    {
        T? now;
        while ((now = known()) == null && clock() - began < LockMs)
        {
            if (session.Snapshot is { IsConnected: false } lost) throw Lost(lost);
            await Task.Delay(10).ConfigureAwait(false);
        }

        return now;
    }

    /// <summary>Whether the output has power: false too after a fault or without 12 V. For a reading, see <see cref="SwitchReading.IsOn"/>.</summary>
    public bool GetSwitch(short id) => IsOn(id, GetSwitchValue(id));

    public double GetSwitchValue(short id)
    {
        var (_, now, outputs) = Checked(id);
        return Value(now, outputs, id);
    }

    public double MinSwitchValue(short id) => Limit(id, reading => reading.Min, 0);

    public double MaxSwitchValue(short id) => Limit(id, reading => reading.Max, IsLevel(id) ? MaxLevel : 1);

    public double SwitchStep(short id) => Limit(id, reading => reading.Step, 1);

    public override IStateValueCollection DeviceState
    {
        get
        {
            var (_, now, outputs) = Box();
            var values = new List<IStateValue>();
            for (short id = 0; id < SwitchCount; id++)
            {
                double value = Value(now, outputs, id);
                values.Add(new StateValue("GetSwitch" + id, IsOn(id, value)));
                values.Add(new StateValue("GetSwitchValue" + id, value));
                values.Add(new StateValue("StateChangeComplete" + id, IsComplete(id)));
            }

            values.Add(TimeStamp(now.Get(Polls.PowerOutputs)!.Time));
            return new StateValueCollection(values);
        }
    }

    private static bool IsOutput(short id) => id < OutputCount;

    private static bool IsLevel(short id) => id is >= FirstLevel and < FirstAutomatic;

    private static bool IsDew(short id) => id is >= FirstLevel and < FirstReading;

    /// <summary>The Dew Channel of a level or of an automatic mode, 1 being the first.</summary>
    private static int ChannelOf(short id) => (id - FirstLevel) % DewCount + 1;

    private static SwitchReading ReadingOf(short id) => SwitchReading.All[id - FirstReading];

    private static bool IsOn(short id, double value) => id < FirstReading ? value > 0 : ReadingOf(id).IsOn(value);

    private double Value(BoxSnapshot now, IReadOnlyList<PowerOutput> outputs, short id)
    {
        if (IsOutput(id)) return Get(outputs, id + 1).State == PowerOutputState.On ? 1 : 0;
        if (!IsDew(id)) return ReadingOf(id).Value(now);
        DewChannel dew = Dew(now, ChannelOf(id));
        return !IsLevel(id) ? (dew.Mode == DewMode.Automatic ? 1 : 0)
            : box.Dew.Level(ChannelOf(id), dew, now.Get(Polls.Status)?.Value?.Flags.HasFlag(BoxFlags.SafeMode) == true);
    }

    /// <summary>The last answer that could be read. A channel that the box does not report is off.</summary>
    private static DewChannel Dew(BoxSnapshot now, int channel) => Get(now.Get(Polls.DewChannels)?.Value, channel) ?? new(PowerOutputState.Off, DewMode.Off, 0, null, null);

    private static DewChannel? Get(DewChannels? dew, int channel) => dew?.Channels.Count >= channel ? dew.Channels[channel - 1] : null;

    private static BoxFaults FaultOfDew(int channel) => (BoxFaults)((uint)BoxFaults.DewChannel1 << (channel - 1));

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

    private double Limit(short id, Func<SwitchReading, double> ofReading, double ofWritable)
    {
        Checked(id);
        return id < FirstReading ? ofWritable : ofReading(ReadingOf(id));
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

    /// <summary>
    /// Ends the waiting, not the change: the box still carries out what it was told. The log file has its end. Without a
    /// change that is running, also for a read-only switch, it does nothing, as ASCOM demands.
    /// </summary>
    public void CancelAsync(short id)
    {
        Checked(id);
        lock (changes)
        {
            if (changes.TryGetValue(id, out Task change) && !change.IsCompleted) changes[id] = Task.FromException(new OperationCancelledException(
                "The waiting for the change of switch " + id + " was canceled. The box still carries out what it was told."));
        }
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
        int max = IsLevel(id) ? MaxLevel : 1;
        if (!(value >= 0 && value <= max)) throw new InvalidValueException(method, value.ToString(), "0 to " + max); // also for NaN
        return IsLevel(id) ? SetLevelAsync(Box().Session, ChannelOf(id), (int)Math.Round(value, MidpointRounding.AwayFromZero)) : Change(method, id, value >= 0.5);
    }

    private Task Change(string method, short id, bool on)
    {
        CheckWritable(method, id);
        BoxSession session = Box().Session;
        return IsOutput(id) ? SwitchAsync(method, session, id + 1, on)
            : IsLevel(id) ? SetLevelAsync(session, ChannelOf(id), on ? MaxLevel : 0) // ASCOM wants the maximum for "on"
            : on ? StartAutomaticAsync(session, ChannelOf(id)) : EndAutomaticAsync(session, ChannelOf(id));
    }

    private void CheckWritable(string method, short id)
    {
        Checked(id);
        if (IsOutput(id))
        {
            // What is not known yet is waited for in SwitchAsync, because SetAsync has to return at once.
            OutputLock now = box.Locks.Of(id + 1);
            if (now != OutputLock.NotKnown) ThrowIfLocked(method, id + 1, now);
        }
        else if (!IsDew(id)) throw new MethodNotImplementedException(method + " for switch " + id + ", which is read-only");
    }

    private void ThrowIfLocked(string method, int output, OutputLock now)
    {
        if (now == OutputLock.None) return;
        if (now == OutputLock.Protected) throw new MethodNotImplementedException(method + " for the protected Power Output " + output);
        string problem = "Power Output " + output + " was not switched, because " + (now == OutputLock.SafeMode
            ? "the box is in safe mode and does not know which outputs are protected. Use the page Power of the Control App to switch it. The page Status there says how to leave safe mode."
            : "the box has not told whether it is protected. Try again.");
        Log.Write(problem);
        throw now == OutputLock.NotKnown ? new DriverException(problem)
            : box.Locks.IsProtected(output) == true ? new LockedOutputException(method, problem) : new ASCOM.InvalidOperationException(problem);
    }

    private async Task SwitchAsync(string method, BoxSession session, int output, bool on)
    {
        int identification = 0;

        // All in one turn, or an "off" that came later could get in before the last "on", and the output would stay on.
        CommandResult result = await InTurn(async () =>
        {
            CommandResult sent;
            int tries = 0;
            bool isOff = false; // done, and only the clear is missing
            long began = clock();
            do
            {
                // Read before, or a loss right after the command could be missed. If the box was identified again in between,
                // the command was not sent. One that a loss has dropped stays an error.
                // It is also read before the lock: what the box allowed before a restart must not reach it afterwards, when
                // it may be in safe mode and take the command.
                identification = session.Identification;
                ThrowIfLocked(method, output, await WaitForAsync(session, () => LockOf(output), began).ConfigureAwait(false) ?? OutputLock.NotKnown);
                if (on) sent = await session.SwitchPowerOutputOnAndClearAsync(output, identification).ConfigureAwait(false);
                else (isOff, sent) = await SwitchOffAndClearAsync(session, output, identification).ConfigureAwait(false);
            }
            while (!isOff && sent.Outcome == CommandOutcome.NotSent && !sent.IsConnectionLost && session.Identification != identification && ++tries < MaxTries);
            return sent;
        }).ConfigureAwait(false);

        string name = "Power Output " + output, what = name + (on ? " on" : " off");
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));

        // The snapshot still shows the state before the command. This reads the new one into it.
        if (result.IsDone && on) await WatchSwitchedOn(session, name, identification, ClearBySwitching, async () =>
        {
            Answer<PowerOutputs> answer = await session.ReadPowerOutputsAsync(identification).ConfigureAwait(false);
            return (answer.Result, StateOf(output, answer));
        }).ConfigureAwait(false);
        else if (result.IsDone || result.ErrorCode == BoxError.LatchedFault)
        {
            PowerOutputState? now = StateOf(output, await session.ReadPowerOutputsAsync().ConfigureAwait(false));
            if (!result.IsDone) ThrowIfLatched(name, now, ClearBySwitching);
        }

        if (!result.IsDone) throw Errors.Of(result, what + ": " + result.Message);
    }

    /// <summary>
    /// As <see cref="PowerOutputCommands.SwitchPowerOutputOffAndClearAsync"/>, but sends only while the box is not
    /// identified again.
    /// </summary>
    /// <returns>Whether the output is off, and the first result that is not done, otherwise the last one.</returns>
    private static async Task<(bool IsOff, CommandResult Result)> SwitchOffAndClearAsync(BoxSession session, int output, int identification)
    {
        CommandResult off = await session.SwitchPowerOutputAsync(output, false, identification).ConfigureAwait(false);
        if (!off.IsDone) return (false, off);
        Answer<BoxStatus> status = await session.ReadStatusAsync().ConfigureAwait(false);
        if (status.Value == null) return (true, status.Result);
        return (true, status.Value.Faults.HasFlag(BoxStatus.FaultOf(output))
            ? await session.ExecuteAsync(PowerCommands.Clear(output), null, identification).ConfigureAwait(false) : off);
    }

    /// <summary>
    /// Ends when the output has stayed on for a while, and fails if it latches. A short can take 12 V down many times
    /// before the box latches the output, so its state then changes between "no 12 V" and "on" (PROTOCOL section 5).
    /// Only the state is asked for, so other programs and commands get their turn in between.
    /// </summary>
    /// <param name="identification">The one that the command belongs to. After a loss or a restart the state says nothing
    /// about it any more, also if the box is back before this method notices.</param>
    /// <param name="whatToDo">The advice after a fault.</param>
    /// <param name="read">Asks for the state now. No state: not known, or on but not to be counted as on yet.</param>
    /// <param name="steadyMs">How long it has to stay on.</param>
    /// <param name="whyNotOn">Why there was no such state all the time, or null if that is good enough.</param>
    private async Task WatchSwitchedOn(BoxSession session, string what, int identification, string whatToDo,
        Func<Task<(CommandResult Result, PowerOutputState? State)>> read, int steadyMs = SteadyMs, Func<string?>? whyNotOn = null)
    {
        await Task.Yield(); // SetAsync returns now, also if the answers come at once
        long began = clock();
        long? onSince = null;
        bool powerLost = false;
        while (clock() - began < WatchMs)
        {
            long asked = clock();
            var (answer, now) = await read().ConfigureAwait(false);
            if (answer.Outcome == CommandOutcome.NotSent)
            {
                string unknown = what + " was switched on, but then ";
                bool interrupted = answer.IsConnectionLost || session.Identification != identification;
                unknown += interrupted ? "the connection was lost or the box restarted. Read its state before you switch again." : "its state is not known: " + answer.Message;
                Log.Write(unknown);
                throw interrupted ? new NotConnectedException(unknown) : new DriverException(unknown);
            }

            ThrowIfLatched(what, now, whatToDo);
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
                    if (asked - onSince >= (powerLost ? Math.Max(SteadyAfterLossMs, steadyMs) : steadyMs)) return;
                    break;
                default:
                    return; // another program has switched it off
            }
        }

        string? why = powerLost ? "12 V is not steady. Check it for a short circuit, and the 12 V supply. It stays switched on, and has power whenever 12 V is there."
            : whyNotOn == null ? NoState : whyNotOn();
        if (why == null) return;
        string problem = what + " was switched on, but " + why;
        Log.Write(problem);
        throw powerLost ? new ASCOM.InvalidOperationException(problem) : new DriverException(problem);
    }

    private static PowerOutputState? StateOf(int output, Answer<PowerOutputs> answer) =>
        answer.Value?.Outputs.Count >= output ? answer.Value.Outputs[output - 1].State : null;

    private static void ThrowIfLatched(string what, PowerOutputState? state, string whatToDo)
    {
        if (state is not { } known || BoxText.DescribeFault(known) is not { } fault) return;
        string problem = what + " was " + fault + ". " + whatToDo;
        Log.Write(problem);
        throw new ASCOM.InvalidOperationException(problem);
    }

    // ---------------------------------------------------------------- dew

    /// <param name="percent">0 switches the channel off.</param>
    private Task SetLevelAsync(BoxSession session, int channel, int percent) =>
        percent == 0 ? SwitchDewOffAsync(session, channel) : SwitchDewOnAsync(session, channel, DewMode.Manual, percent);

    private Task StartAutomaticAsync(BoxSession session, int channel) => SwitchDewOnAsync(session, channel, DewMode.Automatic, null);

    /// <summary>
    /// Off, with the manual level 0: automatic mode must not return later to a level from before. Then clears the fault,
    /// if there is one.
    /// </summary>
    private async Task SwitchDewOffAsync(BoxSession session, int channel)
    {
        CommandResult result = await InTurn(async () =>
        {
            CommandResult off = await session.ExecuteAsync(DewCommands.Set(channel, DewMode.Off, 0)).ConfigureAwait(false);
            if (!off.IsDone) return off;
            Answer<BoxStatus> status = await session.ReadStatusAsync().ConfigureAwait(false);
            if (status.Value == null) return status.Result;
            return status.Value.Faults.HasFlag(FaultOfDew(channel)) ? await session.ExecuteAsync(DewCommands.Clear(channel)).ConfigureAwait(false) : off;
        }).ConfigureAwait(false);
        await FinishDew(session, channel, "off", result).ConfigureAwait(false);
    }

    /// <summary>Clears the fault first if the channel is latched. Once, as for a Power Output.</summary>
    private async Task SwitchDewOnAsync(BoxSession session, int channel, DewMode mode, int? percent)
    {
        string command = DewCommands.Set(channel, mode, percent);
        int identification = 0;
        CommandResult result = await InTurn(async () =>
        {
            CommandResult on;
            int tries = 0;
            do
            {
                identification = session.Identification; // see SwitchAsync
                on = await session.ExecuteAsync(command, null, identification).ConfigureAwait(false);
                if (on.ErrorCode != BoxError.LatchedFault) continue;
                on = await session.ExecuteAsync(DewCommands.Clear(channel), null, identification).ConfigureAwait(false);
                if (on.IsDone) on = await session.ExecuteAsync(command, null, identification).ConfigureAwait(false);
            }
            while (on.Outcome == CommandOutcome.NotSent && !on.IsConnectionLost && session.Identification != identification && ++tries < MaxTries);
            return on;
        }).ConfigureAwait(false);

        string what = percent == null ? "automatic" : percent + " %";
        if (!result.IsDone)
        {
            await FinishDew(session, channel, what, result).ConfigureAwait(false);
            return;
        }

        Log.Write("Dew Channel " + channel + " " + what + ": OK");
        DewChannel? last = await WatchDew(session, channel, identification).ConfigureAwait(false);
        if (last is { Mode: DewMode.Manual } && last.Duty < percent) Log.Write("Dew Channel " + channel + ": the box limits it to " + last.Duty + " %");
    }

    /// <summary>Ends when the channel has heated for a while, see <see cref="WatchSwitchedOn"/>. Gives the last state.</summary>
    private async Task<DewChannel?> WatchDew(BoxSession session, int channel, int identification)
    {
        // The box can still give the current from before the command, until the next on-time.
        int steadyMs = Math.Max(SteadyMs, DewSettings.PeriodMs(session.Snapshot) + DewPulseMs);
        DewChannel? last = null;
        await WatchSwitchedOn(session, "Dew Channel " + channel, identification, ClearDew, async () =>
        {
            Answer<DewChannels> answer = await ReadDewAsync(session, identification).ConfigureAwait(false);
            last = Get(answer.Value, channel);
            // A pause shows as on with 0 %, and a short only with the first current. Automatic mode can want 0 %.
            bool counts = last is not { State: PowerOutputState.On } || (last.Duty > 0 ? last.Current != null : last.Mode == DewMode.Automatic);
            return (answer.Result, counts ? last?.State : null);
        }, steadyMs, () => last == null ? NoState
            : last.Duty > 0 || box.Dew.Manual(channel) is null or 0 ? null // a level that is not known can be 0
            : "it did not heat steadily within " + WatchMs / 1000 + " s. Its setting stays. Look at its state in the Control App.").ConfigureAwait(false);
        return last;
    }

    /// <summary>
    /// Returns to the manual level that the box has kept, whoever set it. A channel that is not in automatic mode stays as
    /// it is: the command would switch on one that is off. The channel can heat then, so this waits as for a level.
    /// </summary>
    private async Task EndAutomaticAsync(BoxSession session, int channel)
    {
        int identification = 0;
        bool isSent = false;
        CommandResult result = await InTurn(async () =>
        {
            for (int tries = 1; ; tries++)
            {
                identification = session.Identification; // after a restart the mode can be another one
                Answer<DewChannels> now = await ReadDewAsync(session, identification).ConfigureAwait(false);
                CommandResult answer = now.Result;
                if (Get(now.Value, channel) is { Mode: DewMode.Automatic })
                {
                    answer = await session.ExecuteAsync(DewCommands.Set(channel, DewMode.Manual), null, identification).ConfigureAwait(false);
                    isSent = answer.Outcome != CommandOutcome.NotSent;
                }

                bool isIdentifiedAgain = session.Identification != identification;
                if (isSent || answer.IsDone) return answer;
                if (answer.IsConnectionLost || !isIdentifiedAgain || tries == MaxTries)
                    return answer.Outcome == CommandOutcome.Unknown || isIdentifiedAgain ? answer with { Message = "The box did not answer as it should. Nothing was changed." } : answer;
            }
        }).ConfigureAwait(false);
        await FinishDew(session, channel, "automatic mode off", result).ConfigureAwait(false);
        if (isSent && box.Dew.Manual(channel) != 0) await WatchDew(session, channel, identification).ConfigureAwait(false);
    }

    /// <summary>Reads the new state into the snapshot, and throws if the command was not done.</summary>
    private static async Task FinishDew(BoxSession session, int channel, string what, CommandResult result)
    {
        string name = "Dew Channel " + channel;
        what = name + " " + what;
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));
        Answer<DewChannels> now = await ReadDewAsync(session, null).ConfigureAwait(false);
        if (result.IsDone) return;
        if (result.ErrorCode == BoxError.LatchedFault) ThrowIfLatched(name, Get(now.Value, channel)?.State, ClearDew);
        throw Errors.Of(result, what + ": " + result.Message);
    }

    private static async Task<Answer<DewChannels>> ReadDewAsync(BoxSession session, int? identification) =>
        Answer<DewChannels>.Of(await session.PollNowAsync(Polls.DewChannels, identification).ConfigureAwait(false), DewChannels.Parse);

    /// <summary>So that no command of another program gets between those that belong together.</summary>
    private async Task<CommandResult> InTurn(Func<Task<CommandResult>> act)
    {
        await box.Turn.WaitAsync().ConfigureAwait(false);
        try { return await act().ConfigureAwait(false); }
        finally { box.Turn.Release(); }
    }

    // ---------------------------------------------------------------- notifications

    /// <summary>What the user reads when a fault has switched an output off, also one that is no switch of this device.</summary>
    internal static string DescribeTrip(BoxSnapshot now, OutputLocks locks, int output, string fault)
    {
        string number = "Power Output " + output, name = OutputSettings.Name(now, output);
        bool isWritable = output <= OutputCount && locks.Of(output) == OutputLock.None;
        return number + (name == number ? "" : " (" + name + ")") + " was " + fault + ". " + (isWritable ? ClearBySwitching
            : "Remove the cause, then clear the fault and switch it on on the page Power of the Control App.");
    }
}
