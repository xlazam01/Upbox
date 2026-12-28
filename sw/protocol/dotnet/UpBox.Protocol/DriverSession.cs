// SPDX-License-Identifier: MIT

using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;

namespace UpBox.Protocol;

/// <summary>
/// The connection to the box through the UpBox ASCOM Driver, so that NINA and others can use the box at the same time.
/// It speaks the contract in the README of the driver, "Actions and raw commands". One thread of its own looks at the
/// state and the log of the driver twice a second, another one sends the commands. Connecting, disconnecting and
/// disposing change nothing in the box (HS-09).
/// </summary>
public sealed class DriverSession : IBoxSession
{
    internal sealed record Timing(int PollMs = 500, int RetryMs = 1000, int HaltMs = 5000);

    /// <summary>What the driver adds to the last result of a sequence when it could not close the load (its README).</summary>
    private const string StillOpen = " The load of the Rig Profile may still be open: send :56#.";

    /// <param name="after">The last halt that was asked for before this move, which must not stop it.</param>
    /// <param name="others">See <see cref="DriverSession.others"/>, when this move was asked for.</param>
    private sealed class Move(Task? after, long? others)
    {
        public readonly long? Others = others;
        public readonly Task? After = after;
        public readonly TaskCompletionSource<CommandResult> Result = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public TaskCompletionSource<CommandResult?>? Halt; // with a driver that does not count: for the halts that came while it was on its way
    }

    private readonly Func<IDriverDevice> open;
    private readonly string? serial;
    private readonly Timing timing;
    private readonly AutoResetEvent wake = new(false);
    private readonly BlockingCollection<Action> commands = [];
    private readonly Thread watcher, sender;

    // Moves and halts. Never held while the driver is called.
    private readonly object gate = new();
    private readonly List<Move> moves = []; // asked for, and not on their way
    private Move? moving; // on its way
    private TaskCompletionSource<CommandResult>? nextHalt;
    private Task? lastHalt;
    private Task? unfinished; // the result of the last halt
    private bool isHalting;

    // The driver counts the halts of all programs, and sends a move only if it is told their number. Another program can
    // halt before a halt of this session that still waits, so its halts are kept apart. Here are at most as many as there
    // were: one too few only drops a move, one too many would let it pass a halt.
    private long? others; // null for a driver that does not count
    private long started, counted; // own ones: given to the driver, and certainly in its number
    private int countings; // goes up when all three start anew

    private volatile bool wanted, stop;
    private volatile Poll[] polls = [Polls.Status, Polls.Housekeeping, Polls.PowerOutputs];
    private volatile BoxSnapshot snapshot = new(ConnectionState.Disconnected, null, null, null, BoxSnapshot.NoReadings);

    // Held for the short questions about state and log, never while a command is on its way.
    private readonly object talking = new();
    private readonly List<string> mine = []; // settings that this session is changing, as the log will show them
    private readonly HashSet<string> repeated = []; // what the driver asks by itself
    private readonly Dictionary<string, int> asked = []; // the same from its log, also without an answer; the TickCount of the last time
    private readonly Dictionary<string, int> missed = []; // polls of this session without an answer; the TickCount of the last time
    private readonly HashSet<string> waiting = []; // polls of this session that are not sent yet
    private readonly Dictionary<string, Reply> own = []; // the last answers to those that the driver does not ask
    private readonly Dictionary<string, DateTimeOffset> ownTimes = [];
    private readonly Dictionary<string, Reading> understood = []; // by command, the last answer that could be read
    private string? polling; // the command of such a poll while it is on its way
    private volatile IDriverDevice? device;
    private bool isReady;
    private bool hasForgotten; // the box, which programs use it
    private long seen; // of the log
    private BoxIdentity? identity;

    /// <param name="open">Makes a device of the driver. It may take long, and throw a <see cref="DriverCallException"/>.</param>
    /// <param name="serial">The box to use, or null for whichever the driver has.</param>
    public DriverSession(Func<IDriverDevice> open, string? serial)
        : this(open, serial, new())
    {
    }

    internal DriverSession(Func<IDriverDevice> open, string? serial, Timing timing)
    {
        this.open = open;
        this.serial = serial;
        this.timing = timing;
        Settings = new BoxSettings(this);
        watcher = new Thread(Watch) { IsBackground = true, Name = "UpBox driver watcher" };
        sender = new Thread(SendAll) { IsBackground = true, Name = "UpBox driver sender" };
        watcher.Start();
        sender.Start();
    }

    public event Action<BoxSnapshot>? Changed;

    public event Action<Traffic>? Exchanged;

    public event Action? SettingsChangedElsewhere;

    public BoxSettings Settings { get; }

    public BoxSnapshot Snapshot => snapshot;

    public void Add(Poll poll)
    {
        lock (talking)
        {
            if (polls.All(p => p.Command != poll.Command)) polls = [.. polls, poll];
        }
    }

    public void Connect()
    {
        wanted = true;
        wake.Set();
    }

    public void Disconnect()
    {
        wanted = false;
        wake.Set();
    }

    /// <summary>Lets go of the box. If no other program uses it, the port is free then.</summary>
    public void Dispose()
    {
        stop = true;
        commands.CompleteAdding();
        wake.Set();
        watcher.Join(7000); // the driver needs up to 5 s for a box that has stopped answering
    }

    // ---------------------------------------------------------------- commands

    /// <summary>
    /// A halt does not wait for the commands before it, and what counts is the moment of this call, as in
    /// <see cref="BoxSession.ExecuteAsync(string)"/>: moves that were asked for before it are not sent, later ones are.
    /// </summary>
    public Task<CommandResult> ExecuteAsync(string command)
    {
        if (Channel.WhyNotACommand(command) is { } why) return Task.FromResult(new CommandResult(CommandOutcome.NotSent, "", 0, why));
        if (CommandInfo.HaltsAll(command)) return HaltAsync();
        if (CommandInfo.CanMove(command)) return MoveAsync(command);
        (string action, string parameters) = CommandInfo.RiskOf(command) == CommandRisk.ForcedOff
            ? ("UpBox:ForceOutputOff", CommandInfo.ParametersOf(command).Split(',')[0].Trim()) : ("UpBox:Raw", command);
        return Enqueue(() => Call(action, parameters, [command], ResultOf, r => r));
    }

    Task<SettingResult> IBoxSession.SetSettingAsync(string key, string value) =>
        Enqueue(() => Call("UpBox:SetSetting", key + "," + value, [":52," + key + "," + value + "#"],
            json => new SettingResult(OutcomeOf(json), (int)Number(json, "errorCode"), Text(json, "keyAtFault"), Text(json, "message") ?? ""),
            failed => new SettingResult(failed.Outcome, 0, null, key + ": " + failed.Message)));

    /// <summary>In one sequence, so that no setting of another program gets into the load.</summary>
    public async Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known)
    {
        if (RigProfileLoading.WhyNotLoadable(profile, known) is { } not) return not;
        List<SettingInfo> settings = [.. RigProfileLoading.SettingsOf(profile, known)];
        string[] lines = [RigProfileLoading.Begin(profile), .. settings.Select(s => RigProfileLoading.Set(profile, s)), RigProfileLoading.Commit(profile, known)];

        CommandResult? broken = null; // the call itself
        List<CommandResult> results = await Enqueue(() => Call("UpBox:RawSequence", string.Join("\n", lines), lines,
            json => ((List<object>)json).Select(ResultOf).ToList(), failed =>
            {
                broken = failed;
                return [];
            })).ConfigureAwait(false);

        if (broken != null) return new(broken.Outcome, 0, null, broken.Message);
        if (results.Count == 0) return new(CommandOutcome.Unknown, 0, null, NotUnderstood().Message);
        if (results.Count >= lines.Length && results[lines.Length - 1].IsDone) return new(CommandOutcome.Done, 0, null, "");

        CommandResult last = results[results.Count - 1];
        RigProfileLoad load;
        if (results.Count < lines.Length) load = RigProfileLoading.NotLoaded(last, results.Count is 1 ? null : settings[results.Count - 2].Key);
        else
        {
            string key = last.ErrorCode == RigProfileLoading.Refused ? (await ExecuteAsync(":58#").ConfigureAwait(false)) is { IsDone: true } at ? at.Answer : "" : "";
            load = RigProfileLoading.NotCommitted(last, key);
        }

        // An open load swallows every setting that is changed next, so this must not get lost with the text of the driver.
        return last.Message.EndsWith(StillOpen, StringComparison.Ordinal) && !load.Message.EndsWith(StillOpen, StringComparison.Ordinal)
            ? load with { Message = load.Message + StillOpen } : load;
    }

    private Task<T> Enqueue<T>(Func<T> call)
    {
        var result = new TaskCompletionSource<T>(TaskCreationOptions.RunContinuationsAsynchronously);
        Enqueue(() => result.SetResult(call()));
        return result.Task;
    }

    private void Enqueue(Action run)
    {
        try { commands.Add(run); }
        catch (InvalidOperationException) { run(); } // disposed: the call says that there is no connection
    }

    // ---------------------------------------------------------------- moves and halts

    private Task<CommandResult> MoveAsync(string command)
    {
        Move move;
        lock (gate)
        {
            if (!CanSend) return Task.FromResult(NotConnected());
            moves.Add(move = new(lastHalt, others));
        }

        Enqueue(() => Send(command, move));
        return move.Result.Task;
    }

    private void Send(string command, Move move)
    {
        if (!stop) move.After?.Wait();
        string parameters = command;
        lock (gate)
        {
            if (!moves.Remove(move)) return; // a halt or a lost connection has ended it
            moving = move;

            // Another program can have halted since, and only the driver knows. All own halts came before the move.
            if (move.Others is { } known) parameters += "\n" + (known + counted).ToString(CultureInfo.InvariantCulture);
        }

        CommandResult result = Call("UpBox:Raw", parameters, [command], ResultOf, r => r);
        TaskCompletionSource<CommandResult?>? halt;
        lock (gate) (halt, moving) = (move.Halt, null);
        move.Result.SetResult(result);

        // A driver that does not count the halts can have got the halt before this move. Later moves wait for the second one.
        halt?.SetResult(result.Outcome is CommandOutcome.NotSent or CommandOutcome.Refused ? null : Halt());
    }

    /// <summary>One call of the driver at a time. Halts that come meanwhile share the next one.</summary>
    private Task<CommandResult> HaltAsync()
    {
        lock (gate)
        {
            if (!CanSend) return Task.FromResult(NotConnected());
            EndMoves(BoxSession.Stopped);
            Task<CommandResult?>? again = moving is not { Others: null } ? null : (moving.Halt ??= new(TaskCreationOptions.RunContinuationsAsynchronously)).Task;
            nextHalt ??= new(TaskCreationOptions.RunContinuationsAsynchronously);
            lastHalt = nextHalt.Task;
            Task<CommandResult> result = WithSecond(nextHalt.Task, again);
            unfinished = result;
            if (!isHalting)
            {
                isHalting = true;
                Task.Factory.StartNew(HaltAll, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
            }

            return result;
        }
    }

    private void HaltAll()
    {
        while (true)
        {
            TaskCompletionSource<CommandResult> result;
            lock (gate)
            {
                if (nextHalt == null)
                {
                    isHalting = false;
                    return;
                }

                (result, nextHalt) = (nextHalt, null);
            }

            result.SetResult(Halt());
        }
    }

    private CommandResult Halt()
    {
        int counting;
        lock (gate) (counting, started) = (countings, started + 1);
        return Call("UpBox:HaltAll", "", [], json =>
        {
            CommandResult result = ResultOf(json);
            if (HaltsOf(json) is not { } count) return result;
            lock (gate)
            {
                if (counting == countings) // otherwise this number can be from the driver before
                {
                    counted++;
                    Learn(count);
                }
            }

            return result;
        }, failed =>
        {
            lock (gate)
            {
                if (others != null) CountAnew(0); // nobody knows whether the driver has counted it
            }

            return failed;
        }, isHalt: true);
    }

    /// <summary>Under the gate.</summary>
    /// <param name="count">What the driver has said. It can be older than the last halts.</param>
    private void Learn(long count) => others = Math.Max(others ?? 0, count - started);

    /// <summary>Under the gate.</summary>
    private void CountAnew(long? from) => (others, started, counted, countings) = (from, 0, 0, countings + 1);

    /// <summary>
    /// Before the box is let go of: a halt that was asked for still goes out. It takes long only if the box or the driver
    /// does not answer.
    /// </summary>
    private void FinishHalts()
    {
        Task? last;
        lock (gate) (last, unfinished) = (unfinished, null);
        last?.Wait(timing.HaltMs);
    }

    /// <param name="second">After a move that was on its way. Its result is null if that move did not start.</param>
    private static async Task<CommandResult> WithSecond(Task<CommandResult> first, Task<CommandResult?>? second)
    {
        CommandResult result = await first.ConfigureAwait(false);
        if (second == null || await second.ConfigureAwait(false) is not { } last) return result;
        if (last.IsDone || !result.IsDone) return last;
        return last with
        {
            Outcome = last.Outcome == CommandOutcome.NotSent ? CommandOutcome.Unknown : last.Outcome,
            Message = "It was done at once, but not again after a move that was on its way. " + last.Message,
        };
    }

    /// <summary>Under the gate.</summary>
    private void EndMoves(CommandResult why)
    {
        foreach (Move move in moves) move.Result.SetResult(why);
        moves.Clear();
    }

    private bool CanSend => wanted && !stop && snapshot.IsConnected;

    private CommandResult NotConnected() =>
        new(CommandOutcome.NotSent, "", 0, snapshot.Problem ?? "The box is not connected.") { IsConnectionLost = true };

    private void SendAll()
    {
        foreach (Action command in commands.GetConsumingEnumerable()) command();
    }

    /// <summary>
    /// Runs one action. Its traffic was raised and the snapshot is a later one when it returns, because whoever waits
    /// for the result looks at them next.
    /// </summary>
    /// <param name="lines">The commands that it sends.</param>
    /// <param name="failed">Makes the result of a call that the driver did not answer.</param>
    /// <param name="isHalt">It was asked for before the end of the session, and is still sent.</param>
    private T Call<T>(string action, string parameters, string[] lines, Func<object, T> read, Func<CommandResult, T> failed, bool isHalt = false)
    {
        IDriverDevice? through = device;
        if (through == null || !(isHalt ? snapshot.IsConnected : CanSend)) return failed(NotConnected());

        string[] changes = [.. lines.Where(CommandInfo.ChangesSettings)];
        if (changes.Length > 0) lock (talking) mine.AddRange(changes); // a halt must not wait for the watcher
        T result;
        try { result = Understand(() => read(Json.Parse(through.Action(action, parameters)))); }
        catch (DriverCallException e)
        {
            result = failed(e.Failure switch
            {
                DriverFailure.Refused => new(CommandOutcome.NotSent, "", 0, e.Message),
                DriverFailure.NotConnected => new(CommandOutcome.NotSent, "", 0, e.Message) { IsConnectionLost = true },
                _ => new(CommandOutcome.Unknown, "", 0, e.Message + " The command may or may not have been carried out: check the state before you repeat it.") { IsConnectionLost = true },
            });
        }

        lock (talking)
        {
            if (device == through) TryRead();
            foreach (string change in changes) mine.Remove(change); // those that never came to the box
        }

        if (!lines.All(CommandInfo.IsQuestion)) AskOwnPolls(); // see what it did

        return result;
    }

    // ---------------------------------------------------------------- polls that the driver does not repeat

    private void AskOwnPolls()
    {
        List<Poll> due = [];
        lock (talking)
        {
            if (!snapshot.IsConnected) return;
            foreach (Poll poll in polls)
            {
                bool isUnknown = own.TryGetValue(poll.Command, out Reply? last) && last.ErrorCode == BoxError.UnknownCommand; // until the box starts again
                // The box waits 1 s for each missed answer. Without a pause after it nobody else would get to the box.
                if (repeated.Contains(poll.Command) || IsWithin(asked, poll.Command, 10_000) || IsWithin(missed, poll.Command, 2 * timing.PollMs)) continue;
                if (!isUnknown && waiting.Add(poll.Command)) due.Add(poll);
            }
        }

        foreach (Poll poll in due) _ = Enqueue(() => AskOwn(poll.Command));
    }

    private static bool IsWithin(Dictionary<string, int> times, string command, int milliseconds) =>
        times.TryGetValue(command, out int time) && unchecked(Environment.TickCount - time) < milliseconds;

    private CommandResult AskOwn(string command)
    {
        lock (talking)
        {
            waiting.Remove(command);
            polling = command;
        }

        try
        {
            CommandResult result = Call("UpBox:Raw", command, [command], json => Keep(command, ResultOf(json)), failed => failed);
            if (result is { Outcome: CommandOutcome.Unknown, IsConnectionLost: false })
            {
                lock (talking) missed[command] = Environment.TickCount;
            }

            return result;
        }
        finally { lock (talking) polling = null; }
    }

    private CommandResult Keep(string command, CommandResult result)
    {
        if (result.Outcome is not (CommandOutcome.Done or CommandOutcome.Refused) || result.ErrorCode == BoxError.NotIdentified) return result;
        lock (talking) (own[command], ownTimes[command]) = (Reply.Parse(result.Answer), DateTimeOffset.UtcNow);
        return result;
    }

    // ---------------------------------------------------------------- watching

    private void Watch()
    {
        int looks = 0;
        while (!stop)
        {
            if (!wanted)
            {
                FinishHalts();
                if (wanted) continue;
                LetGo(null);
                wake.WaitOne();
                continue;
            }

            bool isFine;
            lock (talking) isFine = TryRead();
            if (looks++ % 2 == 0) AskOwnPolls(); // once a second
            if (wanted) wake.WaitOne(isFine ? timing.PollMs : timing.RetryMs);
        }

        FinishHalts();
        LetGo(null);
    }

    /// <summary>Nothing to do until someone calls. The problem that ended the session stays visible.</summary>
    private void LetGo(string? problem)
    {
        lock (talking)
        {
            CloseDevice();
            if (snapshot.Connection != ConnectionState.Disconnected) Publish(new(ConnectionState.Disconnected, null, null, problem, BoxSnapshot.NoReadings));
        }
    }

    private void CloseDevice()
    {
        if (device is not { } old) return;
        (device, isReady) = (null, false);
        own.Clear();
        asked.Clear();
        missed.Clear();
        understood.Clear();
        identity = null; // the box can start again without this session seeing it
        try { old.Disconnect(); }
        catch (DriverCallException) { } // it has ended
        old.Dispose();
    }

    /// <summary>False if the driver or its connection to the box has failed. Then it starts anew later.</summary>
    private bool TryRead()
    {
        try
        {
            Read();
            return true;
        }
        catch (DriverCallException e)
        {
            Publish(Waiting(e.Message, null));
            CloseDevice();
            return false;
        }
    }

    private void Read()
    {
        if (device == null)
        {
            if (snapshot.Connection == ConnectionState.Disconnected) Publish(Waiting(null, null));
            IDriverDevice opened = open();
            device = opened; // first, so that it is let go of when something fails
            seen = 0;
            ReadLog(isBefore: true);
            opened.Connect();
        }

        JsonObject state = Ask<JsonObject>("UpBox:Snapshot", "");
        if (!isReady)
        {
            if (device.Connecting)
            {
                Publish(Waiting(Text(state, "problem") ?? snapshot.Problem, UseOf(state)));
                return;
            }

            isReady = true;
            state = Ask<JsonObject>("UpBox:Snapshot", ""); // the one before can be from before the connection
        }

        ReadLog(isBefore: false);
        BoxSnapshot now = Understand(() => SnapshotOf(state));
        if (now.IsConnected && Understand(() => HaltsOf(state)) is { } count) lock (gate) Learn(count);
        if (now.Connection == ConnectionState.Disconnected) End(now.Problem ?? "The UpBox ASCOM Driver has disconnected the box.");
        else if (now.IsConnected && serial != null && !string.Equals(serial, now.Identity!.Serial, StringComparison.OrdinalIgnoreCase))
            End("The UpBox ASCOM Driver uses the UpBox " + now.Identity.Serial + ". To use another one, disconnect all programs and choose it in the setup of an UpBox device.");
        else Publish(now);
    }

    /// <summary>Does not go on by itself, as <see cref="BoxSession"/> after the same.</summary>
    private void End(string problem)
    {
        wanted = false;
        LetGo(problem);
    }

    /// <summary>Not connected yet, or not any more. Then the last readings stay.</summary>
    private BoxSnapshot Waiting(string? problem, DriverUse? use)
    {
        BoxSnapshot last = snapshot;
        return last.Connection is ConnectionState.Connected or ConnectionState.Reconnecting
            ? new(ConnectionState.Reconnecting, null, last.Identity, problem, last.Readings, last.Spoiled) { Driver = use }
            : new(ConnectionState.Connecting, null, null, problem, BoxSnapshot.NoReadings) { Driver = use };
    }

    /// <param name="isBefore">What is in the log before this session has connected is not news.</param>
    private void ReadLog(bool isBefore)
    {
        List<object> entries = Ask<List<object>>("UpBox:Log", seen.ToString(CultureInfo.InvariantCulture));
        bool changed = false;
        foreach (object entry in entries)
        {
            (long number, Traffic traffic) = Understand(() => (Number(entry, "seq"), TrafficOf(entry)));
            seen = Math.Max(seen, number);
            if (isBefore) continue;

            if (traffic.Source == TrafficSource.Poll) asked[traffic.Command] = Environment.TickCount;
            if (traffic.Source == TrafficSource.Command && traffic.Command == polling)
            {
                polling = null;
                traffic = traffic with { Source = TrafficSource.Poll };
            }

            Handlers.Raise(Exchanged, traffic);
            hasForgotten |= traffic.IsAfterRestart;
            if (traffic.Source == TrafficSource.Connection && traffic.Command == ":32#" && traffic.Reply.Kind == ReplyKind.Value)
            {
                changed |= hasForgotten && identity != null && snapshot.IsConnected; // a restart has dropped what was not saved
                hasForgotten = false;
                identity = null; // the next one is another object, which tells the pages about a restart

                // The driver also identifies the box again after a missed answer, so the readings stay until the next ones,
                // as those of the driver do. Only what the firmware did not know is asked for again: it can be another one.
                foreach (string unknown in own.Where(o => o.Value.ErrorCode == BoxError.UnknownCommand).Select(o => o.Key).ToArray()) own.Remove(unknown);
            }

            if (traffic.Source != TrafficSource.Command || !CommandInfo.ChangesSettings(traffic.Command)) continue;
            if (!mine.Remove(traffic.Command) && traffic.Reply.Kind is ReplyKind.Ok or ReplyKind.NoAnswer) changed = true;
        }

        if (changed) Handlers.Raise(_ => SettingsChangedElsewhere?.Invoke(), true);
    }

    private void Publish(BoxSnapshot now)
    {
        bool same = now.SameAs(snapshot);
        snapshot = now;
        if (!now.IsConnected)
        {
            lock (gate)
            {
                EndMoves(BoxSession.Outdated with { IsConnectionLost = true }); // none may come after the reconnection
                CountAnew(null); // as the next driver does
            }
        }

        if (!same) Handlers.Raise(Changed, now);
    }

    // ---------------------------------------------------------------- JSON of the driver

    private T Ask<T>(string action, string parameters)
    {
        string answer = device!.Action(action, parameters);
        return Understand(() => (T)Json.Parse(answer));
    }

    private static T Understand<T>(Func<T> read)
    {
        try { return read(); }
        catch (Exception e) when (e is RigProfileException or InvalidCastException or FormatException or OverflowException or ArgumentException or KeyNotFoundException)
        {
            Trace.TraceError("UpBox: " + e);
            throw NotUnderstood();
        }
    }

    private static DriverCallException NotUnderstood() =>
        new("The UpBox ASCOM Driver answers in a way this program does not understand. Install the same version of both.", DriverFailure.Lost);

    private BoxSnapshot SnapshotOf(JsonObject json)
    {
        ConnectionState state = Value<ConnectionState>(json, "connection");
        if (state == ConnectionState.Disconnected) return new(state, null, null, Text(json, "problem"), BoxSnapshot.NoReadings);
        if (state == ConnectionState.Connecting) return Waiting(Text(json, "problem"), UseOf(json)); // another program has made it start over

        if (Member(json, "identity") is JsonObject box)
        {
            var now = new BoxIdentity(Text(box, "model")!, Text(box, "firmware")!, Text(box, "serial")!, (Capabilities)Number(box, "capabilities"));
            if (now != identity) identity = now; // the same object as long as the box has not started again
        }
        else if (state == ConnectionState.Connected) throw new FormatException("no identity");

        var answers = (JsonObject)Member(json, "readings");
        var readings = new Dictionary<string, Reading>();
        var spoiled = new Dictionary<string, string>();
        repeated.Clear();
        foreach (Poll poll in polls)
        {
            Reply? reply;
            DateTimeOffset time;
            if (answers.Find(a => a.Key == poll.Command).Value is JsonObject answer)
            {
                repeated.Add(poll.Command);
                (reply, time) = (Reply.Parse(Text(answer, "answer")!), Time(answer));
            }
            else if (own.TryGetValue(poll.Command, out reply)) time = ownTimes[poll.Command];
            else continue;

            if (reply.Kind == ReplyKind.Error || (reply.IsAnswer && poll.Understands(reply.Text))) understood[poll.Command] = poll.Read(reply, time);
            else spoiled[poll.Command] = reply.Text;
            if (understood.TryGetValue(poll.Command, out Reading? last)) readings[poll.Command] = last;
        }

        return new(state, Text(json, "address"), identity, Text(json, "problem"), readings, spoiled) { Driver = UseOf(json) };
    }

    /// <summary>This session is one of the devices from its call of Connect on.</summary>
    private static DriverUse UseOf(JsonObject json) =>
        Understand(() => new DriverUse(Math.Max(0, (int)Number(json, "devices") - 1), Member(json, "setupOpen") is JsonToken { Text: "true" }));

    private static Traffic TrafficOf(object json)
    {
        string answer = Text(json, "answer")!;
        ReplyKind kind = Value<ReplyKind>(json, "kind");
        return new(Time(json), Value<TrafficSource>(json, "source"), Text(json, "command")!,
            kind == ReplyKind.Error ? Reply.Parse(answer) : new(kind, answer), (int)Number(json, "milliseconds"));
    }

    private static CommandResult ResultOf(object json) =>
        new(OutcomeOf(json), Text(json, "answer") ?? "", (int)Number(json, "errorCode"), Text(json, "message") ?? "");

    private static CommandOutcome OutcomeOf(object json) => Value<CommandOutcome>(json, "outcome");

    private static long? HaltsOf(object json) => ((JsonObject)json).Any(m => m.Key == "halts") ? Number(json, "halts") : null;

    private static object Member(object json, string name)
    {
        foreach (KeyValuePair<string, object> member in (JsonObject)json) if (member.Key == name) return member.Value;
        throw new KeyNotFoundException(name);
    }

    private static string? Text(object json, string name) => Member(json, name) is JsonToken { Text: "null" } ? null : (string)Member(json, name);

    private static long Number(object json, string name) => long.Parse(((JsonToken)Member(json, name)).Text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);

    private static T Value<T>(object json, string name)
        where T : struct
        => (T)Enum.Parse(typeof(T), (string)Member(json, name));

    private static DateTimeOffset Time(object json) => DateTimeOffset.Parse(Text(json, "time")!, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind);
}
