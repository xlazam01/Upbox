// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from DeviceBase.cs of the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard

using System.Collections;
using System.Diagnostics;
using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>What all ASCOM devices of the box share: what they are, and their use of the one connection.</summary>
[ComVisible(true)]
[ClassInterface(ClassInterfaceType.None)]
public abstract class DeviceBase : IDisposable
{
    /// <summary>One use of the shared box, from connecting to disconnecting.</summary>
    private sealed class Use(BoxSession session)
    {
        public readonly BoxSession Session = session;
        public Task Ready = Task.CompletedTask;
        public IDisposable? Client; // watches the program that connected
    }

    private readonly SharedBox box;
    private readonly object gate = new(); // use, connectError, disposed
    private Use? use;
    private DriverException? connectError;
    private bool disposed;

    private protected DeviceBase(SharedBox box)
    {
        this.box = box;
        Server.ObjectCreated();
    }

    ~DeviceBase() => LetGo();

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

    public abstract string Name { get; }

    public abstract string Description { get; }

    public abstract short InterfaceVersion { get; }

    public abstract IStateValueCollection DeviceState { get; }

    /// <summary>In local time: programs take a time without a zone as that, and COM does not hand on that it is UTC.</summary>
    private protected static StateValue TimeStamp(DateTimeOffset time) => new("TimeStamp", time.LocalDateTime);

    public string DriverInfo => "UpBox ASCOM Driver " + DriverVersion + ". Open source, https://github.com/xlazam01/Upbox";

    public string DriverVersion => typeof(DeviceBase).Assembly.GetName().Version.ToString(2);

    public void SetupDialog() => SetupForm.ShowFor("UpBox ASCOM Driver " + DriverVersion, box, DriverSettings.SimulatorAddress);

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
            use.Client?.Dispose();
            use = null;
            box.Release();
        }
    }

    /// <summary>Whether everything that the device needs from the snapshot of a connected box has been read.</summary>
    private protected virtual bool IsRead(BoxSnapshot now) => true;

    /// <summary>
    /// Null if the device can be used with this box, otherwise why not. Then connecting fails with that reason, so that
    /// a device never looks usable when it is not. It may wait for the box.
    /// </summary>
    private protected abstract string? WhyUnusable(BoxSession session, BoxSnapshot now);

    /// <summary>The reason of a device whose function is not in this driver yet.</summary>
    private protected static string NotBuilt(string what) => "This version of the driver cannot " + what + " yet.";

    private protected static NotConnectedException NotConnected() => new("The UpBox is not connected.");

    /// <exception cref="NotConnectedException">Never connected, or the connection is lost at the moment.</exception>
    private protected (BoxSession Session, BoxSnapshot Now) ConnectedBox()
    {
        BoxSession session;
        lock (gate)
        {
            if (use is not { Ready.IsCompleted: true }) throw NotConnected();
            session = use.Session;
        }

        BoxSnapshot now = session.Snapshot;
        if (!now.IsConnected) throw Lost(now);
        return (session, now);
    }

    private protected static NotConnectedException Lost(BoxSnapshot now) => new("The connection to the UpBox is lost. " + now.Problem);

    private Task StartConnecting()
    {
        lock (gate)
        {
            if (disposed) throw new DriverException("This object was disposed.");
            if (use is { } current)
            {
                // During a loss the program waits for the box again, and still counts as one user of it.
                if (!current.Ready.IsCompleted || current.Session.Snapshot.IsConnected) return current.Ready;
                current.Session.Connect(); // if it had given up
                return current.Ready = OnOwnThread(() => Connect(current));
            }

            connectError = null;
            Use mine;
            try { mine = new Use(box.Acquire()); }
            catch (Exception e) when (e is not DriverException) { throw new DriverException("Cannot connect to the UpBox: " + e.Message, e); }

            use = mine;
            WatchClient(ClientProcess.OfThisCall());
            return mine.Ready = OnOwnThread(() => Connect(mine));
        }
    }

    /// <summary>For work that waits. It would keep a pool thread all the time, and on a small PC those are few.</summary>
    private static Task OnOwnThread(Action work) =>
        Task.Factory.StartNew(work, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);

    /// <summary>Disposes the device when the program that has connected it ends without disconnecting.</summary>
    internal void WatchClient(int processId)
    {
        lock (gate)
        {
            if (processId == 0 || use is not { } watched) return;

            // Weak, because an object that its program has released must still be finalized.
            var self = new WeakReference<DeviceBase>(this);
            watched.Client?.Dispose();
            watched.Client = ClientProcess.WhenEnded(processId, () =>
            {
                if (self.TryGetTarget(out DeviceBase device)) device.ClientEnded(watched);
            });
        }
    }

    private void ClientEnded(Use watched)
    {
        lock (gate)
        {
            if (use != watched) return;
            Log.Write("The program that used the " + Name + " ended without disconnecting");
            Dispose(); // nobody else has this object, and it must not keep the driver process either
        }
    }

    private void Connect(Use mine)
    {
        DriverException error;
        try
        {
            BoxSnapshot now = WaitForBox(mine);
            string? problem = WhyUnusable(mine.Session, now);
            if (problem == null)
            {
                box.Remember(mine.Session, now);
                return;
            }

            error = new DriverException("Cannot connect the " + Name + ": " + problem);
        }
        catch (DriverException e) { error = e; }
        catch (Exception e) { error = new DriverException("Cannot connect to the UpBox: " + e.Message, e); }

        Log.Write(error.Message);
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

    private BoxSnapshot WaitForBox(Use mine)
    {
        var waited = Stopwatch.StartNew();
        while (true)
        {
            lock (gate)
            {
                if (use != mine) throw new DriverException("Disconnected while connecting.");
            }

            BoxSnapshot now = mine.Session.Snapshot;
            if (now.IsConnected && IsRead(now)) return now;
            if (waited.ElapsedMilliseconds > box.ConnectTimeoutMs)
            {
                string chosen = box.ChosenSerial;
                throw new DriverException("Cannot connect to the UpBox: " + (now.Problem ?? "The box does not answer.") +
                    (chosen == "" ? "" : " The driver only uses the box " + chosen + ". To use another one, open the setup of this device."));
            }

            Thread.Sleep(20);
        }
    }

    // ---------------------------------------------------------------- actions and raw commands

    /// <summary>The contract with the Control App, see the README.</summary>
    public ArrayList SupportedActions => new(Actions.Names);

    public string Action(string actionName, string actionParameters) =>
        Actions.Run(box, () => ConnectedBox().Session, DriverVersion, actionName, actionParameters ?? "");

    public void CommandBlind(string command, bool raw) => throw new MethodNotImplementedException(nameof(CommandBlind));

    public bool CommandBool(string command, bool raw) => throw new MethodNotImplementedException(nameof(CommandBool));

    /// <summary>Sends one command, for example <c>:33#</c>, and returns the answer of the box without its <c>#</c>.</summary>
    /// <param name="raw">Makes no difference: a command is always complete.</param>
    public string CommandString(string command, bool raw)
    {
        BoxSession session = ConnectedBox().Session;
        command ??= "";
        if (Actions.WhyNotACommand(command) is { } malformed) throw new InvalidValueException(malformed);
        if (Actions.WhyRefusedAlone(command) is { } why) throw new ASCOM.InvalidOperationException(why);
        CommandResult result = Actions.Raw(box, session, command);
        return result.IsDone ? result.Answer : throw Errors.Of(result, command + " " + result.Message);
    }
}
