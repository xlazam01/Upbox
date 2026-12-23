// SPDX-License-Identifier: GPL-3.0-or-later
//
// The connection handling is adapted from DeviceBase.cs of the AstroUniBoard ASCOM driver (GPL-3.0),
// https://github.com/xlazam01/AstroUniBoard

using System.Collections;
using System.Diagnostics;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The ASCOM Switch device: one on/off switch per Power Output, switch 0 being Power Output 1. The numbers never
/// change, because NINA sequences store a switch by its number. A protected output is read-only.
/// </summary>
[ComVisible(true)]
[Guid(Clsid)]
[ProgId(ProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(ISwitchV3))]
public sealed class Switch : ISwitchV3, IDisposable
{
    // Programs store these. They never change.
    internal const string ProgId = "ASCOM.UpBox.Switch";
    internal const string Clsid = "b50afeb6-22f0-4f5d-a148-e8c30afaddc1";

    private const int ConnectTimeoutMs = 10000;
    private const int ReadBackTimeoutMs = 3000;

    /// <summary>One use of the shared box, from connecting to disconnecting.</summary>
    private sealed class Use(BoxSession session)
    {
        public readonly BoxSession Session = session;
        public Task Ready = Task.CompletedTask;
    }

    private readonly SharedBox box;
    private readonly object gate = new(); // use, connectError, disposed
    private Use? use;
    private DriverException? connectError;
    private bool disposed;

    private readonly Dictionary<int, Task> changes = []; // the last asynchronous one of each output; also its lock

    internal Switch(SharedBox box)
    {
        this.box = box;
        Server.ObjectCreated();
    }

    ~Switch() => LetGo();

    public void Dispose()
    {
        LetGo();
        GC.SuppressFinalize(this);
    }

    private void LetGo()
    {
        lock (gate)
        {
            if (disposed) return;
            disposed = true;
        }

        Disconnect();
        Server.ObjectGone();
    }

    // ---------------------------------------------------------------- what it is

    public string Name => "UpBox Switch";

    public string Description => "UpBox Power Outputs";

    public string DriverInfo => "UpBox ASCOM Driver " + DriverVersion + ". Open source, https://github.com/xlazam01/Upbox";

    public string DriverVersion => typeof(Switch).Assembly.GetName().Version.ToString(2);

    public short InterfaceVersion => 3;

    public void SetupDialog() => Server.ShowAbout(DriverInfo);

    // ---------------------------------------------------------------- connection

    public bool Connected
    {
        get
        {
            lock (gate) return use is { Ready.IsCompleted: true } && use.Session.Snapshot.IsConnected;
        }

        set
        {
            if (!value) Disconnect();
            else StartConnecting().GetAwaiter().GetResult();
        }
    }

    public bool Connecting
    {
        get
        {
            lock (gate)
            {
                if (connectError != null) throw connectError;
                return use is { Ready.IsCompleted: false };
            }
        }
    }

    public void Connect() => StartConnecting();

    public void Disconnect()
    {
        lock (gate)
        {
            connectError = null;
            if (use == null) return;
            use = null;
            box.Release();
        }
    }

    private Task StartConnecting()
    {
        lock (gate)
        {
            if (disposed) throw new DriverException("This object was disposed.");
            if (use != null) return use.Ready;
            connectError = null;
            Use mine;
            try { mine = new Use(box.Acquire()); }
            catch (Exception e) when (e is not DriverException) { throw new DriverException("Cannot connect to the UpBox: " + e.Message, e); }

            use = mine;
            return mine.Ready = Task.Run(() => WaitForBox(mine));
        }
    }

    private void WaitForBox(Use mine)
    {
        var waited = Stopwatch.StartNew();
        string? problem = null;
        while (true)
        {
            lock (gate)
            {
                if (use != mine) throw new DriverException("Disconnected while connecting.");
            }

            BoxSnapshot now = mine.Session.Snapshot;
            Reading<PowerOutputs>? outputs = now.Get(Polls.PowerOutputs);
            if (now.IsConnected && outputs != null && OutputSettings.AreRead(now))
            {
                if (outputs.Value != null) return;
                problem = BoxError.Describe(outputs.ErrorCode);
                break;
            }

            if (waited.ElapsedMilliseconds > ConnectTimeoutMs)
            {
                problem = now.Problem ?? "The box does not answer.";
                break;
            }

            Thread.Sleep(20);
        }

        var error = new DriverException("Cannot connect to the UpBox: " + problem);
        lock (gate)
        {
            if (use == mine)
            {
                Disconnect();
                connectError = error;
            }
        }

        throw error;
    }

    /// <exception cref="NotConnectedException">Never connected, or the connection is lost at the moment.</exception>
    private (BoxSession Session, BoxSnapshot Now, IReadOnlyList<PowerOutput> Outputs) Box()
    {
        BoxSession session;
        lock (gate)
        {
            if (use is not { Ready.IsCompleted: true }) throw new NotConnectedException("The UpBox is not connected.");
            session = use.Session;
        }

        BoxSnapshot now = session.Snapshot;
        if (!now.IsConnected || now.Get(Polls.PowerOutputs)?.Value is not { } outputs)
            throw new NotConnectedException("The connection to the UpBox is lost. " + now.Problem);
        return (session, now, outputs.Outputs);
    }

    // ---------------------------------------------------------------- reading

    public short MaxSwitch => (short)Box().Outputs.Count;

    public string GetSwitchName(short id) => OutputSettings.Name(Box().Now, Output(id));

    public string GetSwitchDescription(short id) =>
        "Power Output " + Output(id) + (CanWrite(id) ? "" : ", protected: it can only be switched in the Control App");

    public bool CanWrite(short id) => !OutputSettings.IsProtected(Box().Now, Output(id));

    /// <summary>Whether the output has power: false too after a fault or without 12 V.</summary>
    public bool GetSwitch(short id) => Box().Outputs[Output(id) - 1].State == PowerOutputState.On;

    public double GetSwitchValue(short id) => GetSwitch(id) ? 1 : 0;

    public double MinSwitchValue(short id) => Constant(id, 0);

    public double MaxSwitchValue(short id) => Constant(id, 1);

    public double SwitchStep(short id) => Constant(id, 1);

    public IStateValueCollection DeviceState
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
        CommandResult result = await session.SwitchPowerOutputAsync(output, on).ConfigureAwait(false);
        DateTimeOffset done = DateTimeOffset.UtcNow;
        string what = "Power Output " + output + (on ? " on" : " off");
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));
        if (!result.IsDone)
        {
            string problem = what + ": " + result.Message;
            throw result.ErrorCode switch
            {
                BoxError.Protected or 19 or 21 => new ASCOM.InvalidOperationException(problem), // not available, latched fault
                _ when !session.Snapshot.IsConnected => new NotConnectedException(problem),
                _ => new DriverException(problem),
            };
        }

        // Until the next reading the snapshot still shows the state before the command. An output can also trip at once.
        var waited = Stopwatch.StartNew();
        while (waited.ElapsedMilliseconds < ReadBackTimeoutMs && session.Snapshot.Get(Polls.PowerOutputs) is { } reading &&
               reading.Time <= done && reading.Value?.Outputs[output - 1].State == PowerOutputState.On != on)
            await Task.Delay(10).ConfigureAwait(false);
    }

    // ---------------------------------------------------------------- actions and raw commands: #417

    public ArrayList SupportedActions => [];

    public string Action(string actionName, string actionParameters) => throw new ActionNotImplementedException(actionName);

    public void CommandBlind(string command, bool raw) => throw new MethodNotImplementedException(nameof(CommandBlind));

    public bool CommandBool(string command, bool raw) => throw new MethodNotImplementedException(nameof(CommandBool));

    public string CommandString(string command, bool raw) => throw new MethodNotImplementedException(nameof(CommandString));
}
