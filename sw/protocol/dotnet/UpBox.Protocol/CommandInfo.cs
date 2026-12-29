// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

/// <summary>What a command can do that a user should confirm first (HS-12).</summary>
public enum CommandRisk
{
    None,

    /// <summary>The box restarts.</summary>
    Reboot,

    /// <summary>The box stops and waits for a firmware update.</summary>
    Bootloader,

    /// <summary>A Power Output goes off even if it is protected.</summary>
    ForcedOff,
}

/// <summary>One part of an answer for the user, for example <c>Voltage</c> and <c>13050 mV</c>.</summary>
public sealed record DecodedField(string Name, string Value);

/// <summary>
/// The commands of the protocol by name, and their answers in words, for people who talk to the box directly. A program
/// that works with the values uses the typed records, such as <see cref="BoxStatus"/>.
/// </summary>
/// <param name="Parameters">As in PROTOCOL, empty for none.</param>
public sealed record CommandInfo(int Number, string Name, string Parameters)
{
    /// <param name="Name">Null for a field that UpBox leaves empty.</param>
    private sealed record Field(string? Name, Func<string, string> Show, string Empty = "not available");

    /// <param name="Tag">Null for an answer that starts with its first field.</param>
    /// <param name="Repeated">The fields of each channel, as often as the first field says.</param>
    /// <param name="Appended">More fields of each channel, which follow the last channel because they were added later.</param>
    private sealed record Layout(string? Tag, Field[] Fields, string? Channel = null, Field[]? Repeated = null, Field[]? Appended = null);

    private const int GetSetting = 51;
    private const int KeyAtFault = 58;

    private static readonly string[] OutputStates =
        ["off", "on", "latched off by overcurrent", "latched off by the switch, a short circuit or too hot", "not available, no 12 V"];

    private static readonly Field StickyErrorField = new("Sticky error", v =>
        v == "0" ? "none" : Whole(v) is { } code ? code + ": " + BoxError.Describe(code) : Unknown(v));

    private static readonly Dictionary<int, Layout> Layouts = new()
    {
        [32] = new("UPBOX",
        [
            Text("Model"), Text("Firmware"), Text("Protocol version"), Text("Serial number"),
            Bits("Supports", "power and dew", "Stepper Channels", "Flat Panel Port", "sensors", "Rig Profiles", "Extension Module"),
        ]),
        [33] = new("S",
        [
            Choice("State", "starting", "idle", "busy, something moves"), StickyErrorField,
            Hex("Flags", bits => BoxText.Describe((BoxFlags)bits)), Hex("Faults", bits => BoxText.Describe((BoxFaults)bits)),
        ]),
        [34] = new("E", [StickyErrorField]),
        [40] = new("H",
        [
            Tenths("MCU temperature", "°C"), Amount("MCU supply", "mV"), new(null, v => v), new(null, v => v), DriverClass("Hottest motor driver"),
            Hex("Warnings", bits => BoxText.Describe((HousekeepingWarnings)bits)),
            Tenths("Inside air temperature", "°C"), Tenths("Inside air humidity", "%"),
            DriverClass("Motor driver 1"), DriverClass("Motor driver 2"), DriverClass("Motor driver 3"),
        ]),
        [41] = new("G", [Amount("Threshold"), Amount("Last reading"), Amount("Lowest reading"), Amount("Highest reading")]),
        [46] = new("R",
        [
            Hex("Cause of the last start", bits => BoxText.Describe((ResetCauses)bits)),
            new("Firmware stopped in", v => Whole(v) is { } n ? BoxText.Describe((FirmwareStage)n) : Unknown(v)),
            YesNo("Safe mode"),
        ]),
        [50] = new("N", [Amount("Number of settings"), Amount("Schema")]),
        [53] = new(null,
        [
            Text("Key"), Letter("Belongs to", ("P", "Rig Profile"), ("B", "Box Settings")),
            Letter("Type", ("i", "whole number"), ("b", "0 or 1"), ("t", "text")),
            Amount("Minimum"), Amount("Maximum"), Text("Default") with { Empty = "none" },
        ]),
        [57] = new("F",
        [
            Text("Rig Profile") with { Empty = "none" }, Amount("Revision") with { Empty = "none" }, Text("CRC of the running settings"),
            YesNo("Changed since it was loaded"), YesNo("Saved in the box"),
        ]),
        [60] = new("P", [Amount("Number of Power Outputs")], "Power Output", [Choice("state", OutputStates), Amount("current", "mA")]),
        [63] = new("I",
        [
            Choice("State", "no 12 V", "on", "latched off by overcurrent", "held off by the voltage"), Amount("Voltage", "mV"), Amount("Current", "mA"),
            Amount("Current at the last overcurrent", "mA") with { Empty = "none" },
        ]),
        [65] = new("D", [Amount("Number of Dew Channels")], "Dew Channel",
        [
            Choice("state", OutputStates), Choice("mode", "off", "manual", "automatic"), Amount("duty", "%"), Amount("current", "mA"), Tenths("Dew Probe", "°C"),
        ], [Amount("manual level", "%")]),
        [70] = new("M",
        [
            Choice("State", "not available", "idle", "moving", "homing", "halting"), Amount("Position", "steps"),
            Amount("Target", "steps") with { Empty = "none" }, Bits("Flags", "position not trusted", "home switch active", "coils powered"),
        ]),
        [80] = new("C",
        [
            Choice("Cover", "not present", "closed", "moving", "open", "unknown", "error"), Amount("Servo angle"),
            Tenths("Light, set", "mA"), Tenths("Light, actual", "mA"),
            Choice("Light, state", "off", "at the set current", "dimmer than set", "off: short, no panel, or the panel needs too much voltage"),
            Amount("Servo current", "mA"), Tenths("Servo temperature", "°C"),
        ]),
        [87] = new("V",
        [
            Choice("Servo test", "none since the start", "running", "done, every ping answered", "ended, three packets in a row not answered", "broken off"),
            Amount("Packets sent"), Amount("Packets answered"),
            Bits("Error in the last answer", "voltage", "position sensor", "temperature", "current", "unknown bit 4", "overload") with { Empty = "no answer yet" },
        ]),
        [88] = new("A", [Choice("State", "not fitted", "idle", "running", "stalled", "failed"), Amount("Duty", "%"), Amount("Speed", "rpm")]),
        [90] = new("W", [Letter("Source", ("2", "external sensor")), Tenths("Temperature", "°C"), Tenths("Humidity", "%"), Tenths("Dew point", "°C")]),
    };

    /// <summary>Every command of PROTOCOL.</summary>
    public static IReadOnlyList<CommandInfo> All { get; } =
    [
        new(22, "Restart the box", ""),
        new(23, "Save the settings in the box", ""),
        new(24, "Reset the Rig Profile settings to their defaults", ""),
        new(25, "Ping", ""),
        new(30, "Halt everything that moves", ""),
        new(31, "Start the bootloader for a firmware update", ""),
        new(32, "Identify", ""),
        new(33, "Status", ""),
        new(34, "Read the sticky error, or clear it with 0", "[0]"),
        new(40, "Housekeeping", ""),
        new(41, "StallGuard readings of a Stepper Channel", "n"),
        new(46, "Reset information", ""),
        new(50, "Settings summary", ""),
        new(51, "Read a setting", "key"),
        new(52, "Change a setting", "key,value"),
        new(53, "Describe a setting", "i"),
        new(54, "Begin loading a Rig Profile", "name,revision"),
        new(55, "Check, save and apply the loaded Rig Profile", "crc"),
        new(56, "Drop the loaded Rig Profile", ""),
        new(57, "Active Rig Profile", ""),
        new(58, "Why the last :52 or :55 was refused", ""),
        new(60, "Power Outputs", ""),
        new(61, "Switch a Power Output", "n,0/1[,F]"),
        new(62, "Clear the fault of a Power Output", "n"),
        new(63, "Input", ""),
        new(64, "Release the input latch", ""),
        new(65, "Dew Channels", ""),
        new(66, "Set a Dew Channel", "n,mode[,duty]"),
        new(67, "Clear the fault of a Dew Channel", "n"),
        new(70, "Stepper Channel", "n"),
        new(71, "Move to a position", "n,position"),
        new(72, "Move by a number of steps", "n,±steps"),
        new(73, "Halt a Stepper Channel", "n"),
        new(74, "Set the position without moving", "n,position"),
        new(75, "Home", "n"),
        new(76, "Clear the faults of the motor supply and drivers", "1 Base Unit, 2 Extension Module"),
        new(80, "Flat Panel Port", ""),
        new(81, "Close or open the cover", "0/1"),
        new(82, "Halt the cover", ""),
        new(83, "Set the light, in 0.1 mA", "0 or more"),
        new(84, "Release or hold the servo", "0/1"),
        new(85, "Take the present angle as closed or open", "0/1"),
        new(86, "Clear a Flat Panel fault", ""),
        new(87, "Ping the servo without moving it, or read the result", "[1 to 1000]"),
        new(88, "Fan", ""),
        new(89, "Clear a fan fault", ""),
        new(90, "Ambient Sensor", ""),
    ];

    /// <summary>Null for a command that is not in PROTOCOL, or no command at all.</summary>
    public static CommandInfo? Find(string command) => NumberOf(command) is { } number ? All.FirstOrDefault(c => c.Number == number) : null;

    /// <summary>What the box takes as the parameters: the first may follow the number directly, or after a space or comma.</summary>
    public static string ParametersOf(string command)
    {
        if (NumberOf(command) == null) return "";
        string rest = command.Substring(3).TrimEnd('#');
        return rest != "" && rest[0] is ' ' or ',' ? rest.Substring(1) : rest;
    }

    /// <summary>Rather one question too many than one too few: a form that the box refuses today counts too.</summary>
    public static CommandRisk RiskOf(string command)
    {
        switch (NumberOf(command))
        {
            case 22: return CommandRisk.Reboot;
            case 31: return CommandRisk.Bootloader;
            case 61:
                string[] p = [.. ParametersOf(command).Split(',').Select(s => s.Trim())];
                return p.Length > 2 && p[1] != "1" && p[2].Equals("F", StringComparison.OrdinalIgnoreCase) ? CommandRisk.ForcedOff : CommandRisk.None;
            default: return CommandRisk.None;
        }
    }

    /// <summary>Whether a command only asks and changes nothing. False for one that this library does not know.</summary>
    public static bool IsQuestion(string command) => NumberOf(command) switch
    {
        25 or 32 or 33 or 40 or 41 or 46 or 50 or 51 or 53 or 57 or 58 or 60 or 63 or 65 or 70 or 80 or 88 or 90 => true,
        34 or 87 => ParametersOf(command) == "", // :34 with 0 clears, :87 with a number starts a test
        _ => false,
    };

    /// <summary>
    /// Whether a command can set something in motion: a motor or the cover. This is the one list for the rule that a halt
    /// wins over every move that was asked for before it (#514). A command that this library does not know counts too,
    /// because newer firmware may move something with it. An output, a heater and the light are no motion.
    /// </summary>
    public static bool CanMove(string command) => NumberOf(command) switch
    {
        null => false,
        71 or 72 or 75 or 81 => true,
        84 => ParametersOf(command) != "0", // a servo that holds again pulls to its angle; one that lets go does not
        { } number => All.All(c => c.Number != number),
    };

    /// <summary>Whether a command halts everything that moves.</summary>
    public static bool HaltsAll(string command) => NumberOf(command) == 30;

    /// <summary>
    /// Whether a command can change the settings that run in the box, for every program that uses it. A setting that is
    /// part of a load (<c>:54</c>) counts too, and so does an end of the cover that is taught (<c>:85</c>).
    /// </summary>
    public static bool ChangesSettings(string command) => NumberOf(command) is 24 or 52 or 54 or 55 or 85;

    /// <summary>
    /// The answer to a command in words. What this library does not know is shown as it came, because a newer firmware
    /// may append fields.
    /// </summary>
    /// <param name="answer">Without its <c>#</c>.</param>
    public static IReadOnlyList<DecodedField> Decode(string command, string answer)
    {
        int? number = NumberOf(command);
        Reply reply = Reply.Parse(answer);
        if (reply.Kind == ReplyKind.Error) return [new("Error " + reply.ErrorCode, BoxError.Describe(reply.ErrorCode))];
        if (number == GetSetting) return [new(ParametersOf(command), answer == "" ? "empty" : answer)];
        if (number == KeyAtFault) return [new("Setting at fault", answer == "" ? "none" : answer)];
        if (reply.Kind == ReplyKind.Ok)
            return [new("Answer", number is 71 or 72 or 75 or 81 ? "accepted, the movement has started but not finished" : "accepted")];

        string[] values = answer.Split(',');
        if (number == null || !Layouts.TryGetValue(number.Value, out Layout? layout) || (layout.Tag != null && layout.Tag != values[0]))
            return [new("Answer", answer)];

        var result = new List<DecodedField>();
        int next = layout.Tag == null ? 0 : 1, tag = next;
        void Take(Field field, string prefix)
        {
            string value = values[next++];
            if (field.Name != null) result.Add(new(prefix + field.Name, value == "" ? field.Empty : field.Show(value)));
            else if (value != "") result.Add(new("Field " + (next - tag), value));
        }

        foreach (Field field in layout.Fields)
        {
            if (next < values.Length) Take(field, "");
        }

        if (layout.Repeated != null && values.Length > tag && Whole(values[tag]) is { } count)
        {
            foreach (Field[] fields in new[] { layout.Repeated, layout.Appended ?? [] })
            {
                for (int channel = 1; channel <= count && next < values.Length && fields.Length > 0; channel++)
                {
                    foreach (Field field in fields)
                    {
                        if (next < values.Length) Take(field, layout.Channel + " " + channel + ", ");
                    }
                }
            }
        }

        while (next < values.Length) Take(new(null, v => v), "");
        return result;
    }

    internal static int? NumberOf(string command) => Channel.WhyNotACommand(command) == null ? (command[1] - '0') * 10 + (command[2] - '0') : null;

    private static string Unknown(string value) => "unknown (" + value + ")";

    private static int? Whole(string value) =>
        int.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n) ? n : null;

    private static Field Text(string name) => new(name, v => v);

    private static Field Amount(string name, string unit = "") => new(name, v => Whole(v) is { } n ? With(n.ToString(CultureInfo.InvariantCulture), unit) : Unknown(v));

    private static Field Tenths(string name, string unit) =>
        new(name, v => Whole(v) is { } n ? With((n / 10.0).ToString("0.0", CultureInfo.InvariantCulture), unit) : Unknown(v));

    private static string With(string number, string unit) => unit == "" ? number : number + " " + unit;

    private static Field Choice(string name, params string[] texts) =>
        new(name, v => Whole(v) is { } n && n >= 0 && n < texts.Length ? texts[n] : Unknown(v));

    private static Field YesNo(string name) => Choice(name, "no", "yes");

    private static Field Letter(string name, params (string Letter, string Text)[] texts) =>
        new(name, v => texts.Where(t => t.Letter == v).Select(t => t.Text).FirstOrDefault() ?? Unknown(v));

    private static Field DriverClass(string name) => new(name, v => Whole(v) is { } n ? BoxText.DescribeDriver(n) : Unknown(v));

    private static Field Hex(string name, Func<uint, IReadOnlyList<string>> describe) =>
        new(name, v => !uint.TryParse(v, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out uint bits) ? Unknown(v)
            : bits == 0 ? "none" : string.Join("; ", describe(bits)));

    /// <param name="texts">From bit 0 on.</param>
    private static Field Bits(string name, params string[] texts) => Hex(name, bits =>
        [.. Enumerable.Range(0, 32).Where(bit => (bits & (1u << bit)) != 0).Select(bit => bit < texts.Length ? texts[bit] : "unknown bit " + bit)]);
}
