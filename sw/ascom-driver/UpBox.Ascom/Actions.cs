// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using ASCOM;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The actions of all devices, and the way of raw commands to the box. The README describes them as a contract: the
/// Control App and the box can be of another version, so change nothing in it, only add.
/// </summary>
internal static class Actions
{
    private const string Snapshot = "UpBox:Snapshot", Traffic = "UpBox:Log", HaltAll = "UpBox:HaltAll", ClearFaults = "UpBox:ClearFaults",
        SetSetting = "UpBox:SetSetting", RawCommand = "UpBox:Raw", RawSequence = "UpBox:RawSequence", ForceOutputOff = "UpBox:ForceOutputOff";

    private const int MaxOutputs = 4;

    private const int BeginLoad = 54, CommitLoad = 55, DropLoad = 56;

    private static readonly JsonToken Null = new("null");

    public static readonly string[] Names = [Snapshot, Traffic, HaltAll, ClearFaults, SetSetting, RawCommand, RawSequence, ForceOutputOff];

    /// <param name="connected">The session of the device, or its NotConnectedException.</param>
    public static string Run(SharedBox box, Func<BoxSession> connected, string driverVersion, string name, string parameters)
    {
        string? action = Names.FirstOrDefault(n => n.Equals(name, StringComparison.OrdinalIgnoreCase));
        return Json.Write(action switch
        {
            Snapshot => Describe(box, driverVersion),
            Traffic => Describe(box.Traffic.After(LastSeen(parameters))),
            HaltAll => HaltAndCount(connected()),
            ClearFaults => Describe(Logged("Clear faults", connected().ClearFaultsAsync())),
            SetSetting => Set(box, connected(), parameters),
            RawCommand => Describe(RawAction(box, connected(), parameters)),
            RawSequence => Sequence(box, connected(), parameters),
            ForceOutputOff => ForceOff(box, connected(), parameters),
            _ => throw new UnknownActionException(name ?? ""),
        });
    }

    // ---------------------------------------------------------------- raw commands

    /// <summary>What is wrong with a text that is not one command, or null. It goes to the log file too.</summary>
    public static string? WhyNotACommand(string command) => LoggedRefusal(command, Channel.WhyNotACommand(command));

    /// <summary>Why the driver does not send a command that the box would take, or null. It goes to the log file too.</summary>
    public static string? WhyRefused(string command) => LoggedRefusal(command, CommandInfo.RiskOf(command) switch
    {
        CommandRisk.Bootloader => "The driver does not start a firmware update. Disconnect all programs and update in the Control App.",
        CommandRisk.ForcedOff => "The driver does not force an output off with a raw command, because it can be protected. " +
            "Switch a protected output off in the Control App, and another one without F.",
        _ => null,
    });

    /// <summary>
    /// As <see cref="WhyRefused"/>, for a command that is not in a sequence. Nobody would close the load that it begins,
    /// and the box would put the settings of all other programs into it, answer OK and lose them.
    /// </summary>
    public static string? WhyRefusedAlone(string command) => WhyRefused(command) ?? LoggedRefusal(command,
        CommandInfo.Find(command)?.Number != BeginLoad ? null
            : "The driver does not begin to load a Rig Profile with a single command, because settings of other programs would get lost in the load. " +
              "Send all commands of the load, from :54 to :55, with one " + RawSequence + ".");

    private static string? LoggedRefusal(string command, string? why)
    {
        if (why != null) Log.Write("Raw command " + command + " not sent: " + why);
        return why;
    }

    /// <summary>A second line is the <c>halts</c> that the program knew when its user asked for the move.</summary>
    private static CommandResult RawAction(SharedBox box, BoxSession session, string parameters)
    {
        int end = parameters.IndexOf('\n');
        return end > 0 && int.TryParse(parameters.Substring(end + 1), NumberStyles.None, CultureInfo.InvariantCulture, out int halts)
            ? Raw(box, session, parameters.Substring(0, end), halts) : Raw(box, session, parameters);
    }

    /// <summary>Sends one command if it is allowed, when no sequence of another program is on its way. A halt never waits.</summary>
    /// <param name="halts"><see cref="BoxSession.Halts"/> when the program asked for it, if that was before this call.</param>
    public static CommandResult Raw(SharedBox box, BoxSession session, string command, int? halts = null)
    {
        if ((WhyNotACommand(command) ?? WhyRefusedAlone(command)) is { } why) return new(CommandOutcome.NotSent, "", 0, why);
        if (CommandInfo.HaltsAll(command)) return Halt(session);
        int asked = halts ?? session.Halts; // before it waits
        return InTurn(box, () => Send(box, session, command, asked));
    }

    /// <summary>
    /// Goes to the box at once. The session then sends no move any more that was asked for before, also not one that
    /// waits for its turn here (#514).
    /// </summary>
    private static CommandResult Halt(BoxSession session) => Logged("Halt all", session.HaltAllAsync());

    /// <summary>With the count that this halt has made at least, so that the program can ask for later moves.</summary>
    private static JsonObject HaltAndCount(BoxSession session)
    {
        int before = session.Halts;
        JsonObject result = Describe(Halt(session));
        result.Add(new("halts", Number(before + 1)));
        return result;
    }

    /// <param name="command">One that the driver does not refuse.</param>
    /// <param name="asked"><see cref="BoxSession.Halts"/> when the program asked for it.</param>
    /// <param name="identification">See <see cref="BoxSession.Identification"/>.</param>
    private static CommandResult Send(SharedBox box, BoxSession session, string command, int asked, int? identification = null)
    {
        Task<CommandResult> sending = session.ExecuteAsync(command, null, identification, asked);
        if (!CommandInfo.IsQuestion(command)) return Logged("Raw command " + command, sending);

        // A program can ask the same every second, so only news goes to the log file.
        CommandResult result = sending.GetAwaiter().GetResult();
        if (result.IsDone) box.FailedQuestions.TryRemove(command, out _);
        else if (!box.FailedQuestions.TryGetValue(command, out string before) || before != result.Message)
        {
            box.FailedQuestions[command] = result.Message;
            Log.Write("Raw command " + command + ": " + result.Message);
        }

        return result;
    }

    /// <summary>
    /// One command per line. If one of them is refused by the driver, none is sent. It leaves no load of a Rig Profile
    /// open: the box would put the next setting of another program into it, answer OK and lose it.
    /// </summary>
    private static List<object> Sequence(SharedBox box, BoxSession session, string lines)
    {
        string[] commands = [.. lines.Split('\n').Select(l => l.Trim()).Where(l => l != "")];
        if (commands.Length == 0) throw new InvalidValueException(RawSequence + " needs commands, one per line.");
        foreach (string command in commands)
        {
            if ((WhyNotACommand(command) ?? WhyRefused(command)) is { } why)
                return [Describe(new CommandResult(CommandOutcome.NotSent, "", 0, command + " " + why + " Nothing was sent."))];
        }

        int asked = session.Halts; // before it waits
        return InTurn(box, () =>
        {
            var results = new List<CommandResult>();
            bool loadOpen = false;
            int? loadedInto = null; // after a restart the settings would go to the running ones instead of the load
            foreach (string command in commands)
            {
                int? number = CommandInfo.Find(command)?.Number;
                if (number != BeginLoad && !loadOpen) loadedInto = null;
                CommandResult result = number == BeginLoad ? Begin(session, command, out loadedInto) : Send(box, session, command, asked, loadedInto);
                if (CommandInfo.HaltsAll(command)) asked++; // its own one does not count for the moves after it
                results.Add(result);
                loadOpen = number switch
                {
                    BeginLoad when result.Outcome != CommandOutcome.NotSent => result.Outcome != CommandOutcome.Refused, // which drops the load before it
                    CommitLoad or DropLoad => loadOpen && !result.IsDone,
                    _ => loadOpen,
                };
                if (!result.IsDone) break;
            }

            if (loadOpen) CloseLoad(session, results);
            return results.Select(Describe).ToList<object>();
        });
    }

    /// <summary>
    /// Begins a load. If the box is identified again just before, the command was not sent and is tried again: it needs
    /// nothing from before.
    /// </summary>
    /// <param name="loadedInto">The identification that the load belongs to. Read before, or a restart right after the
    /// command could be missed.</param>
    private static CommandResult Begin(BoxSession session, string command, out int? loadedInto)
    {
        Task<CommandResult> sending;
        do
        {
            loadedInto = session.Identification;
            sending = session.ExecuteAsync(command, null, loadedInto);
        }
        while (sending.GetAwaiter().GetResult().Outcome == CommandOutcome.NotSent && session.Identification != loadedInto);

        return Logged("Raw command " + command, sending);
    }

    /// <summary>What went wrong before stays the result. A lost connection has closed the load already.</summary>
    private static void CloseLoad(BoxSession session, List<CommandResult> results)
    {
        CommandResult closed = Logged("Drop the unfinished Rig Profile load", session.DropProfileLoadAsync());
        if (closed.IsDone || !session.Snapshot.IsConnected) return;

        CommandResult last = results[results.Count - 1];
        if (last.IsDone) results.Add(closed);
        else results[results.Count - 1] = last with { Message = last.Message + " The load of the Rig Profile may still be open: send :56#." };
    }

    private static T InTurn<T>(SharedBox box, Func<T> act)
    {
        box.Turn.Wait();
        try { return act(); }
        finally { box.Turn.Release(); }
    }

    /// <summary>
    /// For what must win over everything that still waits (decision 12 in #367), except a halt, see <see cref="Halt"/>. It
    /// goes to the box at once, and if the turn was not free, once more after all that came earlier. What comes later goes
    /// to the box after both.
    /// </summary>
    /// <returns>The second result, if there is one: only that command has the last word.</returns>
    private static CommandResult AtOnceAndLast(SharedBox box, string what, Func<Task<CommandResult>> send)
    {
        Task place = box.Turn.WaitAsync();
        bool isLast = place.IsCompleted; // all that came earlier has ended
        try
        {
            CommandResult first = Logged(what, send());
            if (isLast) return first;

            place.GetAwaiter().GetResult();
            CommandResult last = Logged(what + ", again after what was waiting", send());
            if (last.IsDone || !first.IsDone) return last.Outcome == CommandOutcome.NotSent ? first : last;

            // NotSent would say that nothing went to the box.
            return last with
            {
                Outcome = last.Outcome == CommandOutcome.NotSent ? CommandOutcome.Unknown : last.Outcome,
                Message = "It was done at once, but not again after the commands that were waiting, which can have undone it. " + last.Message,
            };
        }
        finally
        {
            place.GetAwaiter().GetResult();
            box.Turn.Release();
        }
    }

    private static CommandResult Logged(string what, Task<CommandResult> sending)
    {
        CommandResult result = sending.GetAwaiter().GetResult();
        Log.Write(what + ": " + (result.IsDone ? "OK" : result.Message));
        return result;
    }

    // ---------------------------------------------------------------- the others

    private static JsonObject Set(SharedBox box, BoxSession session, string parameters)
    {
        int comma = parameters.IndexOf(',');
        if (comma < 1) throw new InvalidValueException(SetSetting + " needs key,value.");
        string key = parameters.Substring(0, comma), value = parameters.Substring(comma + 1);
        SettingResult result = InTurn(box, () => session.Settings.SetAsync(key, value).GetAwaiter().GetResult());
        Log.Write("Setting " + key + " = " + value + ": " + (result.IsDone ? "OK" : result.Message));
        return new()
        {
            new("outcome", result.Outcome.ToString()),
            new("errorCode", Number(result.ErrorCode)),
            new("keyAtFault", Text(result.KeyAtFault)),
            new("message", result.Message),
        };
    }

    private static JsonObject ForceOff(SharedBox box, BoxSession session, string output)
    {
        if (output.Length != 1 || output[0] < '1' || output[0] > '0' + MaxOutputs)
            throw new InvalidValueException(ForceOutputOff, output, "1 to " + MaxOutputs);
        int n = output[0] - '0';
        return Describe(AtOnceAndLast(box, "Power Output " + n + " forced off", () => session.ForceProtectedPowerOutputOffAsync(n)));
    }

    private static long LastSeen(string number) => number == "" ? 0
        : long.TryParse(number, NumberStyles.None, CultureInfo.InvariantCulture, out long n) ? n
        : throw new InvalidValueException(Traffic, number, "the last seq, or nothing");

    // ---------------------------------------------------------------- JSON

    private static JsonObject Describe(CommandResult result) => new()
    {
        new("outcome", result.Outcome.ToString()),
        new("answer", result.Answer),
        new("errorCode", Number(result.ErrorCode)),
        new("message", result.Message),
    };

    private static JsonObject Describe(SharedBox box, string driverVersion)
    {
        BoxSnapshot? now = box.Snapshot;
        var readings = new JsonObject();
        foreach (KeyValuePair<string, Reading> r in now?.Readings ?? BoxSnapshot.NoReadings)
            readings.Add(new(r.Key, new JsonObject { new("answer", r.Value.Answer), new("time", Time(r.Value.Time)) }));
        return new()
        {
            new("connection", (now?.Connection ?? ConnectionState.Disconnected).ToString()),
            new("address", Text(now?.Address)),
            new("problem", Text(now?.Problem)),
            new("identity", now?.Identity is not { } identity ? Null : new JsonObject
            {
                new("model", identity.Model),
                new("firmware", identity.Firmware),
                new("serial", identity.Serial),
                new("capabilities", Number((uint)identity.Capabilities)),
            }),
            new("readings", readings),
            new("halts", Number(box.Halts)),
            new("devices", Number(box.Users)),
            new("setupOpen", new JsonToken(box.IsWatched ? "true" : "false")),
            new("driverVersion", driverVersion),
        };
    }

    private static List<object> Describe(IReadOnlyList<(long Number, Traffic Traffic)> log) =>
    [
        .. log.Select(e => new JsonObject
        {
            new("seq", Number(e.Number)),
            new("time", Time(e.Traffic.Time)),
            new("source", e.Traffic.Source.ToString()),
            new("command", e.Traffic.Command),
            new("kind", e.Traffic.Reply.Kind.ToString()),
            new("answer", e.Traffic.Reply.Text),
            new("milliseconds", Number(e.Traffic.Milliseconds)),
        }),
    ];

    private static object Text(string? text) => text ?? (object)Null;

    private static JsonToken Number(long number) => new(number.ToString(CultureInfo.InvariantCulture));

    private static string Time(DateTimeOffset time) => time.UtcDateTime.ToString("o", CultureInfo.InvariantCulture);
}
