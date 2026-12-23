// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Threading;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>Which box to use: one on USB by its serial number (HS-03), or a simulator by its address (HS-15).</summary>
public sealed record BoxTarget
{
    private BoxTarget(string key, bool isSimulator) => (Key, IsSimulator) = (key, isSimulator);

    /// <summary>The serial number in capitals, or the address of the simulator.</summary>
    public string Key { get; }

    public bool IsSimulator { get; }

    public static BoxTarget Usb(string serial) => new(serial.Trim().ToUpperInvariant(), false);

    public static BoxTarget Simulator(string address) => new(address, true);

    public BoxSession Open() => IsSimulator ? BoxSession.ForSimulator(Key) : BoxSession.ForSerial(Key);
}

/// <summary>
/// The box the user chose and the session with it. Use it on the UI thread only. No call waits for the box: closing a
/// session can take seconds when the box is silent, so that happens in the background, and the next session starts
/// after it because both can need the same port.
/// </summary>
public sealed class BoxConnection(Func<BoxTarget, BoxSession> open, Log log)
{
    private readonly Dispatcher ui = Dispatcher.UIThread; // of the thread that made this, also for a late call from a session
    private Task closing = Task.CompletedTask;
    private string logged = "";

    /// <summary>Raised on the UI thread after a change of the target or of the snapshot.</summary>
    public event Action? Changed;

    public BoxTarget? Target { get; private set; }

    /// <summary>For the pages. Null if no box is chosen.</summary>
    public BoxSession? Session { get; private set; }

    public BoxSnapshot? Snapshot => Session?.Snapshot;

    /// <summary>False also after the session gave up, for example because another box answers.</summary>
    public bool IsWanted => Snapshot is { } s && (s.Connection != ConnectionState.Disconnected || s.Problem == null);

    public void Connect(BoxTarget target)
    {
        BoxSession next = open(target);
        LetGo();
        (Target, Session) = (target, next);
        next.Changed += _ => ui.Post(() =>
        {
            if (Session == next) Tell();
        });
        closing = Then(closing, next.Connect);
        Tell();
    }

    /// <summary>Lets go of the box. Changes nothing in it (HS-09). The task ends when the port is free.</summary>
    public Task Disconnect()
    {
        LetGo();
        Tell();
        return closing;
    }

    /// <summary>A command of the user, for the log too (HS-14).</summary>
    public async Task<CommandResult> ExecuteAsync(string command)
    {
        CommandResult result = Session is { } session
            ? await session.ExecuteAsync(command)
            : new(CommandOutcome.NotSent, "", 0, Texts.NoBoxChosen + ".");
        log.Write(command + " " + result.Outcome + " " + result.Answer + " " + result.Message);
        return result;
    }

    private static async Task Then(Task before, Action action)
    {
        await before.ConfigureAwait(false);
        await Task.Run(action).ConfigureAwait(false);
    }

    private void LetGo()
    {
        if (Session is not { } old) return;
        old.Disconnect();
        closing = Then(closing, old.Dispose);
        (Target, Session) = (null, null);
    }

    private void Tell()
    {
        string state = Target == null ? "No box chosen" : Target.Key + ": " + Snapshot!.Connection + " " + Snapshot.Address + " " + Snapshot.Problem;
        if (state != logged) log.Write(logged = state);
        Changed?.Invoke();
    }
}
