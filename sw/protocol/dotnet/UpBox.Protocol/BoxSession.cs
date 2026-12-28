// SPDX-License-Identifier: MIT

using System.Diagnostics;

namespace UpBox.Protocol;

/// <summary>
/// The connection to one box. One thread of its own finds the box, owns the port, polls, and reconnects to the same
/// box after a loss. Nothing here waits for the port: <see cref="Snapshot"/> is a cached state, and a command is a
/// task. Connecting, disconnecting and disposing change nothing in the box (HS-09).
/// </summary>
public sealed class BoxSession : IBoxSession
{
    internal sealed record Timing(int CommandMs = 1000, int SlowCommandMs = 3000, int RetryMs = 1000, int MaxRetryMs = 15000,
        int PollMs = 1000, int MovingPollMs = 250, int QueueMs = 5000);

    /// <summary>The connection is gone; look for the same box again.</summary>
    private sealed class LostException(string message) : Exception(message);

    /// <summary>Another box or firmware answers; do not go on by ourselves.</summary>
    private sealed class EndedException(string message) : Exception(message);

    private sealed record Job(string Command, string? AskIfRefused, int? Identification, long QueuedAt)
    {
        public Poll? Poll { get; init; }

        /// <summary><see cref="BoxSession.Halts"/> when it was asked for.</summary>
        public int Halts { get; init; }

        public bool IsHalt { get; init; }

        /// <summary>A halt was asked for since this one went to the box last. Under the gate.</summary>
        public bool IsDue { get; set; }

        /// <summary>This halt has gone to the box at least once. Only the worker uses it.</summary>
        public bool WasSent { get; set; }

        public readonly TaskCompletionSource<CommandResult> Result = new(TaskCreationOptions.RunContinuationsAsynchronously);
    }

    private const int MaxFailures = 3;
    private const string HaltAll = ":30#";

    internal static readonly CommandResult Stopped = NotSent("Not sent, because all motion was stopped after this was asked for. Give the command again if you still want it.");
    internal static readonly CommandResult Outdated = NotSent("Not sent, because the connection to the box was lost after this was asked for. Give the command again if you still want it.");

    private readonly string? address;
    private volatile string? serial;
    private readonly Func<IReadOnlyList<UsbPort>> listPorts;
    private readonly Func<string, ILink> openLink;
    private readonly Timing timing;
    private readonly Func<long> clock;
    private readonly AutoResetEvent wake = new(false);
    private readonly Thread worker;

    private readonly object gate = new(); // jobs, halt, halts, whyNoMove, accepting, wanted, polls
    private readonly Queue<Job> jobs = new();
    private Job? halt; // waits to be sent, before all jobs
    private volatile int halts;
    private CommandResult whyNoMove = Stopped; // for a move from before the last change of halts
    private bool accepting;
    private bool wanted;
    private bool startOver;
    private volatile bool stop;
    private volatile int identification;
    private volatile Poll[] polls = [];

    private volatile BoxSnapshot snapshot = new(ConnectionState.Disconnected, null, null, null, BoxSnapshot.NoReadings);
    private BoxSnapshot told; // what Changed showed last
    private int changes;

    // Only the worker uses these.
    private readonly Dictionary<UsbPort, string> rejected = [];
    private readonly Dictionary<Poll, long> due = [];
    private readonly HashSet<Poll> unanswered = []; // the last time
    private Channel? channel;
    private string? boundSerial;
    private int failures;
    private bool lockedOut;
    private bool inFlight;
    private long nextAttempt;
    private int pause;

    /// <param name="clock">The time in ms by which commands wait and polls are due. Only a test gives one of its own.</param>
    internal BoxSession(string? address, string? serial, Func<IReadOnlyList<UsbPort>> listPorts, Func<string, ILink> openLink, Timing timing, Func<long>? clock = null)
    {
        var running = Stopwatch.StartNew();
        this.clock = clock ?? (() => running.ElapsedMilliseconds);
        this.address = address;
        this.serial = serial;
        this.listPorts = listPorts;
        this.openLink = openLink;
        this.timing = timing;
        Settings = new BoxSettings(this);
        told = snapshot;
        worker = new Thread(Work) { IsBackground = true, Name = "UpBox session" };
        worker.Start();
    }

    /// <summary>The box with this serial number, on whatever port it is.</summary>
    public static BoxSession ForSerial(string serial) => Create(null, serial, UsbPort.List);

    /// <summary>The first box found. From then on the session stays with that one, until the next <see cref="Connect"/>.</summary>
    public static BoxSession ForAnyBox() => Create(null, null, UsbPort.List);

    /// <summary>A simulator at <c>tcp://host:port</c>, for developers (HS-15). Boxes on USB are never chosen by port (HS-03).</summary>
    /// <exception cref="ArgumentException">Not such an address.</exception>
    public static BoxSession ForSimulator(string address)
    {
        if (!Link.IsTcp(address)) throw new ArgumentException("A simulator address looks like tcp://127.0.0.1:8732.", nameof(address));
        Link.To(address).Dispose(); // refuses a malformed one now rather than on the worker
        return Create(address, null, () => []);
    }

    /// <summary>
    /// Something in <see cref="Snapshot"/> other than a time has changed. Raised on a pool thread, one call at a time;
    /// quick changes can come as one. An exception in a handler goes to the trace.
    /// </summary>
    public event Action<BoxSnapshot>? Changed;

    /// <summary>
    /// Every command that was sent, with its answer. Raised on the thread that talks to the box, so a handler must
    /// return at once. An exception in it goes to the trace.
    /// </summary>
    public event Action<Traffic>? Exchanged;

    /// <summary>Nobody else can reach the box while this session has its port.</summary>
    event Action? IBoxSession.SettingsChangedElsewhere { add { } remove { } }

    public BoxSettings Settings { get; }

    /// <summary>The state now. Reading it never waits.</summary>
    public BoxSnapshot Snapshot => snapshot;

    /// <summary>Repeats a query from now on. Its answers are in <see cref="BoxSnapshot.Get{T}"/>.</summary>
    public void Add(Poll poll)
    {
        lock (gate)
        {
            if (polls.All(p => p.Command != poll.Command)) polls = [.. polls, poll];
        }

        wake.Set();
    }

    /// <summary>
    /// Starts looking for the box and returns at once. It goes on until <see cref="Disconnect"/>. While it already looks,
    /// it starts over: at once instead of after the pause, and without the box that it has found before.
    /// </summary>
    public void Connect()
    {
        lock (gate) wanted = startOver = true;

        wake.Set();
    }

    /// <summary>
    /// Makes a session of <see cref="ForAnyBox"/> one of <see cref="ForSerial"/>, usually for the box it has found. From
    /// then on <see cref="Connect"/> looks for no other box.
    /// </summary>
    public void StayWith(string serial) => this.serial = serial;

    /// <summary>Lets go of the box and returns at once. Commands that still wait are not sent, except a halt.</summary>
    public void Disconnect()
    {
        lock (gate) wanted = false;
        wake.Set();
    }

    /// <summary>
    /// Sends one command, for example <c>:61,2,1#</c>, after those before it. The task always ends, within a few
    /// seconds, and never fails: the result says what happened. No command is ever sent twice, except a halt.
    /// <para>
    /// A halt (<c>:30#</c>) goes right after the command that is on its way. Moves that were asked for before this call
    /// (<see cref="CommandInfo.CanMove"/>) and are not on their way yet end with NotSent; all other commands stay. A move
    /// that is asked for after this call counts again. Halts that wait at the same time go as one.
    /// </para>
    /// </summary>
    public Task<CommandResult> ExecuteAsync(string command) => ExecuteAsync(command, null);

    Task<SettingResult> IBoxSession.SetSettingAsync(string key, string value) => BoxSettings.SetAsync(this, key, value);

    Task<RigProfileLoad> IBoxSession.LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known) => RigProfileLoading.LoadProfileAsync(this, profile, known);

    /// <summary>
    /// Goes up each time the box is identified. The box needs that after a restart, which also ends what was begun
    /// before, such as the load of a Rig Profile.
    /// </summary>
    internal int Identification => identification;

    /// <summary>
    /// Goes up with each halt that is asked for and each time the connection is lost. No move that was asked for before
    /// that is sent any more.
    /// </summary>
    internal int Halts => halts;

    /// <param name="askIfRefused">A query to send right after a refusal. Its answer becomes the answer of the result.</param>
    /// <param name="identification">Sends the command only while <see cref="Identification"/> has still this value.</param>
    /// <param name="asked"><see cref="Halts"/> when a move was asked for, if that was before this call.</param>
    internal Task<CommandResult> ExecuteAsync(string command, string? askIfRefused, int? identification = null, int? asked = null)
    {
        if (Channel.WhyNotACommand(command) is { } why) return Task.FromResult(NotSent(why));
        lock (gate)
        {
            return CommandInfo.HaltsAll(command) ? Halt()
                : Enqueue(new(command, askIfRefused, identification, clock()) { Halts = asked ?? halts });
        }
    }

    private Task<CommandResult> Halt()
    {
        lock (gate)
        {
            NoMoreMoves(Stopped);
            Job[] waiting = [.. jobs];
            jobs.Clear();
            foreach (Job job in waiting)
            {
                if (IsTooOld(job)) job.Result.SetResult(Stopped);
                else jobs.Enqueue(job);
            }

            if (!accepting) return NotConnected();
            halt ??= new(HaltAll, null, null, clock()) { IsHalt = true };
            halt.IsDue = true;
            wake.Set();
            return halt.Result.Task;
        }
    }

    private void NoMoreMoves(CommandResult why) => (halts, whyNoMove) = (halts + 1, why);

    private bool IsTooOld(Job job) => job.Poll == null && job.Halts != halts && CommandInfo.CanMove(job.Command);

    /// <summary>
    /// Polls now instead of when it is due, after the commands that wait. The answer is in the result, and in
    /// <see cref="Snapshot"/> before the task ends. Traffic shows it as a poll.
    /// </summary>
    /// <param name="identification">Polls only while <see cref="Identification"/> has still this value.</param>
    internal Task<CommandResult> PollNowAsync(Poll poll, int? identification = null) =>
        Enqueue(new(poll.Command, null, identification, clock()) { Poll = poll });

    private Task<CommandResult> Enqueue(Job job)
    {
        lock (gate)
        {
            if (!accepting) return NotConnected();
            jobs.Enqueue(job);
            wake.Set();
            return job.Result.Task;
        }
    }

    private Task<CommandResult> NotConnected() => Task.FromResult(NotSent(snapshot.Problem ?? "The box is not connected.") with { IsConnectionLost = true });

    /// <summary>Lets go of the box and closes the port before it returns, unless the port is blocked.</summary>
    public void Dispose()
    {
        stop = true;
        wake.Set();
        worker.Join(timing.SlowCommandMs + 2000);
    }

    private static BoxSession Create(string? address, string? serial, Func<IReadOnlyList<UsbPort>> listPorts)
    {
        var session = new BoxSession(address, serial, listPorts, Link.To, new());
        session.Add(Polls.Status);
        session.Add(Polls.Housekeeping);
        session.Add(Polls.PowerOutputs);
        return session;
    }

    private static CommandResult NotSent(string why) => new(CommandOutcome.NotSent, "", 0, why);

    private void Work()
    {
        while (!stop)
        {
            bool connect;
            lock (gate)
            {
                connect = wanted;
                if (startOver && channel == null)
                {
                    boundSerial = serial;
                    nextAttempt = 0;
                    pause = timing.RetryMs;
                    rejected.Clear();
                }

                startOver = false; // a box that is still connected just stays
            }

            try
            {
                if (!connect) LetGo(null);
                else if (channel != null) Serve();
                else Seek();
            }
            catch (Exception e) when (e is LostException or LinkException)
            {
                Publish(ConnectionState.Reconnecting, e.Message); // before the waiting commands end, see RunJob
                Close(e.Message);
                nextAttempt = clock() + timing.RetryMs;
            }
            catch (Exception e) when (e is not EndedException)
            {
                // A mistake in this library or in a poll of the client. It must not end the program, and trying again
                // may help, but ever more rarely. The text of the exception can be in the language of Windows, so it only
                // goes to the trace.
                string problem = "Internal error, please report it: " + e.GetType().Name + ".";
                Trace.TraceError("UpBox: " + e);
                Close(problem);
                nextAttempt = clock() + pause;
                pause = Math.Min(pause * 2, timing.MaxRetryMs);
                Publish(snapshot.Connection == ConnectionState.Connecting ? ConnectionState.Connecting : ConnectionState.Reconnecting, problem);
            }
            catch (EndedException e)
            {
                lock (gate) wanted = false;
                LetGo(e.Message);
            }
        }

        LetGo(null);
    }

    /// <summary>Nothing to do until someone calls. The problem that ended the session stays visible.</summary>
    private void LetGo(string? problem)
    {
        if (snapshot.Connection != ConnectionState.Disconnected)
        {
            if (problem == null && channel != null)
            {
                // Nobody could stop a motor any more if the last halt of a program that ends got lost.
                try { RunHalt(); }
                catch (Exception e) when (e is LostException or LinkException or EndedException) { }
            }

            Close(problem ?? "The box was disconnected.");
            Publish(ConnectionState.Disconnected, problem);
        }

        if (!stop && problem == null) wake.WaitOne();
    }

    private void Close(string why)
    {
        Job[] waiting;
        Job? stopping;
        lock (gate)
        {
            accepting = false;
            waiting = [.. jobs];
            jobs.Clear();
            (stopping, halt) = (halt, null);
            NoMoreMoves(Outdated);
        }

        channel?.Dispose();
        channel = null;
        foreach (Job job in waiting) job.Result.SetResult(NotSent(why) with { IsConnectionLost = true });
        stopping?.Result.SetResult((stopping.WasSent ? Unanswered() : NotSent(why)) with { IsConnectionLost = true });
    }

    // ---------------------------------------------------------------- finding the box

    private void Seek()
    {
        ConnectionState state = snapshot.Connection == ConnectionState.Reconnecting ? ConnectionState.Reconnecting : ConnectionState.Connecting;
        if (snapshot.Connection != state) Publish(state, null);

        long wait = nextAttempt - clock();
        if (wait > 0)
        {
            wake.WaitOne((int)wait);
            return;
        }

        string problem = TryConnect(out bool tried);
        if (channel != null) return;

        // Only opening a port gets rarer. A box that is not there is noticed within a second of being plugged in.
        nextAttempt = clock() + (tried ? pause : timing.RetryMs);
        pause = tried ? Math.Min(pause * 2, timing.MaxRetryMs) : timing.RetryMs;
        Publish(state, problem);
    }

    private string TryConnect(out bool tried)
    {
        tried = false;
        if (address != null)
        {
            tried = true;
            return TryPort(address, null) ?? "";
        }

        List<UsbPort> ports;
        try { ports = listPorts().Where(p => p.MayBeUpBox).OrderBy(p => p.Name, StringComparer.OrdinalIgnoreCase).ToList(); }
        catch (IOException e) { return e.Message; }

        // A device that turned out not to be a usable UpBox is left alone until it is unplugged.
        foreach (UsbPort gone in rejected.Keys.Except(ports).ToList()) rejected.Remove(gone);

        if (boundSerial != null)
        {
            // Not opened, so it may also be another device with the test PID.
            string others = string.Join(", ", ports.Select(p => (p.Serial ?? "none") + " (" + p.Name + ")"));
            ports.RemoveAll(p => !SameSerial(p.Serial, boundSerial));
            if (ports.Count == 0)
                return "The UpBox with serial number " + boundSerial + " is not on USB." +
                       (others == "" ? "" : " Found with the same USB ID, but another serial number: " + others + ".");
        }

        if (ports.Count == 0) return "No UpBox found on USB.";

        var problems = new List<string>();
        foreach (UsbPort port in ports)
        {
            if (!rejected.TryGetValue(port, out string? problem))
            {
                tried = true;
                problem = TryPort(port.Name, port);
                if (problem == null) return "";
            }

            problems.Add(problem);
        }

        return string.Join(" ", problems);
    }

    /// <summary>Null if the box is connected, otherwise what is wrong.</summary>
    private string? TryPort(string name, UsbPort? port)
    {
        var c = new Channel(openLink(name));
        try
        {
            c.Open();

            // The port can be there before the firmware listens.
            int pings = 0;
            while (Exchange(c, ":25#", timing.CommandMs, TrafficSource.Connection).Kind != ReplyKind.Ok)
            {
                if (++pings == MaxFailures) return name + ": the device does not answer.";
            }

            Reply answer = Exchange(c, ":32#", timing.CommandMs, TrafficSource.Connection, text => text != "OK"); // late answers to the pings
            if (!answer.IsAnswer) return name + ": the device does not say what it is.";
            BoxIdentity? identity = BoxIdentity.Parse(answer.Text, out string problem);
            if (identity == null)
            {
                problem = name + ": " + problem;
                if (port != null) rejected[port] = problem;
                return problem;
            }

            RefuseAnotherBox(identity);
            boundSerial = identity.Serial;
            identification++;
            channel = c;
            failures = 0;
            lockedOut = false;

            // The first round comes before the news, so that a connected box always has its readings.
            due.Clear();
            unanswered.Clear();
            var first = new BoxSnapshot(ConnectionState.Connected, name, identity, null, BoxSnapshot.NoReadings);
            foreach (Poll poll in polls) first = RunPoll(poll, first);
            pause = timing.RetryMs;
            lock (gate) accepting = true;
            Publish(first);
            return null;
        }
        catch (Exception e) when (e is LinkException or LostException)
        {
            channel = null;
            return e.Message;
        }
        finally
        {
            if (channel != c) c.Dispose();
        }
    }

    private void RefuseAnotherBox(BoxIdentity identity)
    {
        if (boundSerial != null && !SameSerial(identity.Serial, boundSerial))
            throw new EndedException("Another UpBox answers (serial number " + identity.Serial + " instead of " + boundSerial + ")." +
                (serial == null ? " Connect again to use it." : ""));
    }

    private static bool SameSerial(string? a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    // ---------------------------------------------------------------- using the box

    private void Serve()
    {
        RunHalt();
        Job? job = null;
        lock (gate)
        {
            if (halt == null && jobs.Count > 0) job = jobs.Dequeue();
        }

        if (job != null) RunJob(job);
        RunHalt();

        // One poll after each command, so that neither holds up the other.
        long now = clock(), next = now + timing.PollMs;
        Poll? first = null;
        foreach (Poll poll in polls)
        {
            long at = due.TryGetValue(poll, out long d) ? d : 0;
            if (at < next) (next, first) = (at, poll);
        }

        if (first != null && next <= now) Publish(RunPoll(first, snapshot));
        else if (job == null) wake.WaitOne((int)(next - now));
    }

    /// <summary>Sends the halt that waits, if there is one. Called wherever another command would be next.</summary>
    private void RunHalt()
    {
        Job? waiting;
        lock (gate) (waiting, halt) = (halt, null);
        if (waiting == null) return;
        try { RunJob(waiting); }
        finally { inFlight = false; } // a job that this one has interrupted is not on its way
    }

    /// <summary>
    /// Sends a halt although the answer to an older command is missing. That one can still come and look like the answer
    /// to the halt, so this only stops what moves, and the halt is sent once more when the box was identified again.
    /// </summary>
    private void HaltOutOfStep(Job job)
    {
        job.WasSent = true;
        Reply reply = Exchange(channel!, HaltAll, timing.CommandMs, TrafficSource.Command);
        channel!.OutOfStep = true;
        if (!reply.IsAnswer) CountFailure();
    }

    private Reply AskToHalt(Job job)
    {
        job.WasSent = true;
        Reply reply = Ask(HaltAll);
        return reply.ErrorCode == BoxError.NotIdentified ? Ask(HaltAll) : reply; // the box had restarted, and Ask has identified it
    }

    private void RunJob(Job job)
    {
        if (!job.IsHalt && clock() - job.QueuedAt > timing.QueueMs)
        {
            job.Result.SetResult(NotSent("The box was busy for too long. Try again."));
            return;
        }

        CommandResult? result = null;
        inFlight = false;
        try
        {
            if (job.IsHalt && channel!.OutOfStep) HaltOutOfStep(job);
            while (channel!.OutOfStep) IdentifyAgain(); // Ask would do it, but then send the command
            if (job.Identification is { } wantedOne && identification != wantedOne)
            {
                result = NotSent("The box may have restarted, which ends what was begun before. Start again from the beginning.");
                return;
            }

            // The last moment: a halt from now on goes to the box after this command.
            lock (gate)
            {
                if (IsTooOld(job)) result = whyNoMove;
            }

            if (result != null) return;

            if (job.Poll is { } poll)
            {
                snapshot.Readings.TryGetValue(poll.Command, out Reading? before);
                Publish(RunPoll(poll, snapshot));
                snapshot.Readings.TryGetValue(poll.Command, out Reading? now);
                result = now == null || ReferenceEquals(now, before) ? Unanswered()
                    : now.ErrorCode != 0 ? new(CommandOutcome.Refused, now.Answer, now.ErrorCode, BoxError.Describe(now.ErrorCode))
                    : new(CommandOutcome.Done, now.Answer, 0, "");
                return;
            }

            Reply reply = job.IsHalt ? AskToHalt(job) : Ask(job.Command);
            result = reply.Kind switch
            {
                ReplyKind.Value or ReplyKind.Ok => new(CommandOutcome.Done, reply.Text, 0, ""),
                ReplyKind.Error => new(CommandOutcome.Refused, reply.Text, reply.ErrorCode, BoxError.Describe(reply.ErrorCode)),
                _ => Unanswered(),
            };
            if (reply.Kind is not (ReplyKind.Value or ReplyKind.Error)) PollSoon(); // see what it did

            if (reply.Kind == ReplyKind.Error && job.AskIfRefused != null)
            {
                result = result with { Answer = "" }; // if the link breaks now, the refusal is not taken for the answer to this question
                RunHalt();
                Reply more = Ask(job.AskIfRefused);
                result = result with { Answer = more.Kind == ReplyKind.Value ? more.Text : "" };
            }

            CommandRisk risk = reply.Kind == ReplyKind.Ok ? CommandInfo.RiskOf(job.Command) : CommandRisk.None;
            if (risk == CommandRisk.Reboot) throw new LostException("The box restarts.");
            if (risk == CommandRisk.Bootloader) throw new LostException("The box waits for a firmware update.");
        }
        catch (Exception e)
        {
            result ??= (inFlight || job.WasSent ? Unanswered() : NotSent(e.Message)) with { IsConnectionLost = true }; // each of them ends the connection

            // Whoever waits for the result looks at the snapshot next, and must not find a connected box there.
            if (e is LostException or LinkException) Publish(ConnectionState.Reconnecting, e.Message);
            throw;
        }
        finally
        {
            job.Result.SetResult(result!);
        }
    }

    private static CommandResult Unanswered() => new(CommandOutcome.Unknown, "", 0,
        "The box did not answer. The command may or may not have been carried out: check the state before you repeat it.");

    private BoxSnapshot RunPoll(Poll poll, BoxSnapshot before)
    {
        Reply reply = Ask(poll.Command, poll.Understands);
        long now = clock();
        due[poll] = now + timing.PollMs;
        if (reply.IsAnswer) unanswered.Remove(poll);
        else unanswered.Add(poll);
        BoxIdentity? identity = before.IsConnected && snapshot.IsConnected ? snapshot.Identity : before.Identity; // Ask may have identified the box again
        if (reply.Kind == ReplyKind.NoAnswer || reply.ErrorCode == BoxError.NotIdentified)
            return new(before.Connection, before.Address, identity, before.Problem, before.Readings, before.Spoiled);

        var spoiled = before.Spoiled.Where(s => s.Key != poll.Command).ToDictionary(s => s.Key, s => s.Value);
        if (!reply.IsAnswer)
        {
            spoiled[poll.Command] = reply.Text;
            return new(before.Connection, before.Address, identity, before.Problem, before.Readings, spoiled);
        }

        Reading reading = poll.Read(reply, DateTimeOffset.UtcNow);
        if (poll.IsMoving(reading)) due[poll] = now + timing.MovingPollMs;
        if (reply.ErrorCode == BoxError.UnknownCommand) due[poll] = long.MaxValue; // until the next connection

        var readings = before.Readings.ToDictionary(r => r.Key, r => r.Value);
        readings[poll.Command] = reading;
        return new(before.Connection, before.Address, identity, before.Problem, readings, spoiled);
    }

    /// <summary>The only way to the box, so that <see cref="Exchanged"/> misses nothing.</summary>
    private Reply Exchange(Channel to, string command, int timeoutMs, TrafficSource source, Func<string, bool>? expect = null)
    {
        DateTimeOffset time = DateTimeOffset.UtcNow;
        long start = clock();
        Reply reply = new(ReplyKind.NoAnswer, ""); // also when the link breaks
        try { return reply = to.Exchange(command, timeoutMs, expect); }
        finally { Handlers.Raise(Exchanged, new(time, source, command, reply, (int)(clock() - start))); }
    }

    /// <summary>
    /// Sends a command once. Counts failed answers (HS-06) and identifies again when the box has forgotten us
    /// (HS-08) or when an answer went missing and the next one could be taken for it.
    /// </summary>
    /// <param name="understands">For a poll. A command of the client takes any answer.</param>
    private Reply Ask(string command, Func<string, bool>? understands = null)
    {
        while (channel!.OutOfStep) IdentifyAgain();

        inFlight = true;
        Reply reply = Exchange(channel, command, command.StartsWith(":23", StringComparison.Ordinal) ||
            command.StartsWith(":55", StringComparison.Ordinal) ? timing.SlowCommandMs : timing.CommandMs,
            understands == null ? TrafficSource.Command : TrafficSource.Poll);
        if (understands != null && reply.Kind is ReplyKind.Value or ReplyKind.Ok && !understands(reply.Text))
        {
            channel.OutOfStep = true;
            reply = new(ReplyKind.Garbage, reply.Text);
        }

        if (!reply.IsAnswer)
        {
            CountFailure();
            return reply;
        }

        inFlight = false;
        failures = 0;
        if (reply.ErrorCode != BoxError.NotIdentified)
        {
            lockedOut = false;
            return reply;
        }

        if (lockedOut) throw new LostException("The box keeps restarting.");
        lockedOut = true;
        IdentifyAgain();
        return reply;
    }

    private static bool IsIdentity(string answer) => answer.StartsWith("UPBOX,", StringComparison.Ordinal);

    /// <summary>It also sends a halt that waits, so the channel can be out of step again afterwards.</summary>
    private void IdentifyAgain()
    {
        Reply answer;
        int missing = 0; // identities that can still come
        bool hasHalted = false;
        while (!(answer = Exchange(channel!, ":32#", timing.CommandMs, TrafficSource.Connection, IsIdentity)).IsAnswer)
        {
            missing++;
            CountFailure();
            Job? waiting;
            lock (gate)
            {
                waiting = halt is { IsDue: true } ? halt : null;
                if (waiting != null) waiting.IsDue = false;
            }

            if (waiting == null) continue;
            HaltOutOfStep(waiting);
            hasHalted = true;
        }

        // The identity can be a late one. Then the answer to the halt comes after it, and would be taken for that to the next command.
        while (hasHalted && missing-- > 0)
        {
            if (channel!.Read(timing.CommandMs, IsIdentity).IsAnswer) continue;
            channel.OutOfStep = false; // nothing comes any more
            break;
        }

        failures = 0;
        BoxIdentity identity = BoxIdentity.Parse(answer.Text, out string problem) ?? throw new EndedException(problem);
        RefuseAnotherBox(identity);
        identification++;
        PollSoon();
        if (snapshot.IsConnected) Publish(new(ConnectionState.Connected, snapshot.Address, identity, null, snapshot.Readings, snapshot.Spoiled));
        RunHalt();
    }

    /// <summary>
    /// All polls are due now, but not one without an answer: it leads to an identification, and would come again right
    /// after that, so that each command of the client had to wait for it.
    /// </summary>
    private void PollSoon()
    {
        foreach (Poll poll in due.Keys.Where(p => !unanswered.Contains(p)).ToList()) due.Remove(poll);
    }

    private void CountFailure()
    {
        if (++failures >= MaxFailures) throw new LostException("The box stopped answering.");
    }

    // ---------------------------------------------------------------- telling the client

    private void Publish(ConnectionState state, string? problem) =>
        Publish(new(state, null, state is ConnectionState.Reconnecting ? snapshot.Identity : null, problem,
            state is ConnectionState.Reconnecting ? snapshot.Readings : BoxSnapshot.NoReadings));

    private void Publish(BoxSnapshot now)
    {
        bool same = now.SameAs(snapshot);
        snapshot = now;
        if (!same && Interlocked.Increment(ref changes) == 1) ThreadPool.QueueUserWorkItem(_ => Tell());
    }

    private void Tell()
    {
        int seen;
        do
        {
            seen = Volatile.Read(ref changes);
            BoxSnapshot now = snapshot;
            if (now.SameAs(told)) continue; // two changes, but the first call already showed both
            told = now;
            Handlers.Raise(Changed, now);
        }
        while (Interlocked.Add(ref changes, -seen) != 0);
    }
}
