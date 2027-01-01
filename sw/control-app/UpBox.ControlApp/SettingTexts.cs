// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using System.Text.RegularExpressions;

namespace UpBox.ControlApp;

/// <summary>What the app says about one setting. Which settings there are, and their limits, comes from the box.</summary>
/// <param name="Decimals">The box counts in this many decimals of <paramref name="Unit"/>: 30 with 1 decimal is 3.0.</param>
/// <param name="Choices">Names for the values from 0. Null for a plain number or text.</param>
/// <param name="Advanced">Shown only with <i>Advanced</i> (#317, Q67).</param>
public sealed record SettingText(string Name, string Explanation = "", string Unit = "", int Decimals = 0, string[]? Choices = null, bool Advanced = false);

/// <summary>
/// The texts of the settings that this version of the app knows, from docs/PROFILES.md section 4. A part of
/// <see cref="Texts"/> in a file of its own. A setting that is missing here is shown by its key.
/// </summary>
public static partial class SettingTexts
{
    private static readonly string[] NoYes = ["No", "Yes"];
    private static readonly string[] OffOn = ["Off", "On"];

    /// <summary>In the order of the page. <c>n</c> stands for the channel.</summary>
    private static readonly (string Key, SettingText Text)[] All =
    [
        ("po.n.name", new("Name", "What is connected to this output.")),
        ("po.n.boot", new("At power-up", "State of the output when the box gets power.", Choices: OffOn)),
        ("po.n.protect", new("Protected", "Refuses to switch the output off by accident.", Choices: NoYes)),
        ("po.n.retry", new("Retry after overcurrent", "Switches the output on again up to three times, 30 s apart. Then it stays off until the fault is cleared.", Choices: NoYes)),
        ("po.n.trip_ma", new("Overcurrent limit", "Rating used by the overcurrent trip. A lower value protects a smaller load.", "mA", Advanced: true)),
        ("po.n.inrush_ms", new("Inrush time", "Overcurrent is ignored for this long after switching on.", "ms", Advanced: true)),

        ("dew.n.name", new("Name", "What this Dew Channel heats.")),
        ("dew.n.boot", new("Mode at power-up", "Automatic follows the dew point.", Choices: ["Off", "Manual", "Automatic"])),
        ("dew.n.offset", new("Above the dew point", "Automatic mode keeps the optic this much warmer than the dew point.", "°C", 1)),
        ("dew.n.manual", new("Manual level at power-up", "Heating level in manual mode when the box gets power.", "%")),
        ("dew.n.fallback", new("Level without Ambient Sensor", "Heating level when automatic mode loses the Ambient Sensor.", "%")),
        ("dew.n.max", new("Highest level", "The heating never goes above this.", "%")),
        ("dew.n.trip_ma", new("Overcurrent limit", "Rating used by the overcurrent trip.", "mA", Advanced: true)),
        ("dew.pwm_hz", new("Switching frequency", "How often per second all Dew Channels are switched to set their level.", "Hz", Advanced: true)),

        ("mot.n.name", new("Name", "What this motor moves.")),
        ("mot.n.fitted", new("Motor connected", Choices: NoYes)),
        ("mot.n.role", new("Used as", "The Rotator is possible here only while no motor is connected to Stepper Channel 3.", Choices: ["Focuser 2", "Rotator"])),
        ("mot.n.run_ma", new("Running current", "Current while the motor moves.", "mA")),
        ("mot.n.hold_ma", new("Holding current", "Current at standstill. Not above the running current.", "mA")),
        ("mot.n.idle_off", new("Switch off after", "Coils without current this long after a move. 0 keeps holding.", "s")),
        ("mot.n.speed", new("Speed", Unit: "steps/s")),
        ("mot.n.reverse", new("Reverse direction", Choices: NoYes)),
        ("mot.n.max", new("Travel", "The motor moves between 0 and this position. A home switch ends the travel at its own position.", "steps")),
        ("mot.n.backlash", new("Backlash", "Play of the drive. 0 when the imaging program compensates it.", "steps")),
        ("mot.n.step_size", new("Step size", "Told to the imaging program. 0 means not known. For focusers only.", "µm", 2)),
        ("mot.n.steps_per_rev", new("Steps for the rotator angle", "This many steps turn the Rotator by the angle below.", "steps")),
        ("mot.n.cdeg_per_rev", new("Rotator angle", "How far the Rotator turns with the steps above.", "°", 2)),
        ("mot.n.home", new("Home switch", Choices: ["None", "Closes at home", "Opens at home"])),
        ("mot.n.home_dir", new("Direction towards home", Choices: ["Down", "Up"])),
        ("mot.n.home_pos", new("Position at home", "The position the motor gets at the home switch. Not above the travel.", "steps")),
        ("mot.n.accel", new("Acceleration", Unit: "steps/s²", Advanced: true)),
        ("mot.n.usteps", new("Microsteps", "Microsteps per full step.", Advanced: true)),
        ("mot.n.mode", new("Driver mode", Choices: ["StealthChop", "SpreadCycle"], Advanced: true)),
        ("mot.n.stall", new("StallGuard threshold", "0 switches the stall detection off.", Advanced: true)),

        ("fp.fitted", new("Flat Panel Cover connected", Choices: NoYes)),
        ("fp.closed", new("Closed position", "Servo angle with the cover closed, in units of the servo.")),
        ("fp.open", new("Open position", "Servo angle with the cover open. The same as closed means not taught.")),
        ("fp.speed", new("Cover speed", Unit: "°/s", Decimals: 1)),
        ("fp.light_max", new("Highest light current", Unit: "mA", Decimals: 1)),
        ("fp.servo_id", new("Servo ID", "The number of the servo on its bus.", Advanced: true)),

        ("in.warn_ma", new("Input warning", "The box warns above this input current and reduces the dew heating.", "mA")),
        ("in.trip_ma", new("Input overcurrent limit", "Above this input current the box switches its input off.", "mA", Advanced: true)),
        ("led.on", new("Status LEDs", "Off for a dark site. A fault still shows.", Choices: OffOn)),

        ("box.name", new("Box Name", "Tells several boxes apart in every program.")),
        ("box.warn_temp", new("Temperature warning", "The box warns when the air inside is warmer than this.", "°C", 1)),
        ("fan.fitted", new("Fan connected", Choices: NoYes)),
        ("fan.start", new("Fan starts at", "Temperature of the controller. Below the one for full speed.", "°C", 1)),
        ("fan.full", new("Full speed at", "Temperature of the controller.", "°C", 1)),
        ("fan.min", new("Lowest level", Unit: "%")),
        ("fan.rpm", new("Speed at full level", "From the data sheet of the fan, for the stall alarm.", "rpm")),
        ("cal.in.gain", new("Input current", "Factor for the reading.", "%", 2)),
        ("cal.in.temp", new("Input: temperature at calibration", "Temperature of the copper when the input current was calibrated.", "°C", 1)),
        ("cal.in.heat", new("Input: self-heating", "How much the current warms the copper that measures it.", "K/A²", 3)),
        ("cal.po.n", new("Power Output {0} current", "Factor for the reading.", "%", 1)),
        ("cal.dew.n", new("Dew Channel {0} current", "Factor for the reading.", "%", 1)),
        ("cal.light", new("Light Output current", "Factor for the reading.", "%", 1)),
    ];

    private static readonly Dictionary<string, (int Order, SettingText Text)> ByKey =
        All.Select((s, i) => (s.Key, Order: i, s.Text)).ToDictionary(s => s.Key, s => (s.Order, s.Text));

    /// <summary>Null for a setting this version of the app does not know.</summary>
    public static SettingText? Find(string key) => Entry(key) is { } e ? e.Text with { Name = string.Format(e.Text.Name, Channel(key)) } : null;

    public static decimal Scale(int decimals) => (decimal)Math.Pow(10, decimals);

    /// <summary>A value of the box as the user knows it, without the unit: 30 with 1 decimal is 3.0.</summary>
    public static string WithDecimals(string value, int decimals) =>
        decimals > 0 && int.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n)
            ? (n / Scale(decimals)).ToString("F" + decimals, CultureInfo.InvariantCulture)
            : value;

    /// <summary>A value in full, with its unit or name, to read and not to edit.</summary>
    public static string Show(string key, string value)
    {
        if (value == "") return ProfileTexts.EmptyValue;
        if (Find(key) is not { } text) return value;
        if (text.Choices is { } names)
            return int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n < names.Length ? names[n] : value;
        return (WithDecimals(value, text.Decimals) + " " + text.Unit).TrimEnd();
    }

    /// <summary>The place on the page. Unknown settings come last.</summary>
    public static int Order(string key) => Entry(key)?.Order ?? int.MaxValue;

    /// <summary>The part of the box that a setting belongs to, in the order of the page.</summary>
    public static (int Order, string Title) Group(string key)
    {
        string kind = key.Split('.')[0];
        int channel = Channel(key);
        return kind switch
        {
            "po" when channel == 1 => (101, "Power Output 1 (Host Output)"),
            "po" when channel > 0 => (100 + channel, "Power Output " + channel + Extension(channel == 4)),
            "dew" when channel > 0 => (200 + channel, "Dew Channel " + channel + Extension(channel is 3 or 4)),
            "dew" => (299, "All Dew Channels"),
            "mot" when channel == 1 => (301, "Stepper Channel 1 (Focuser 1)"),
            "mot" when channel > 0 => (300 + channel, "Stepper Channel " + channel + Extension(channel == 3)),
            "fp" => (400, "Flat Panel Port"),
            "in" or "led" => (500, "Input and LEDs"),
            "box" => (600, "Box"),
            "fan" => (700, "Fan"),
            "cal" => (800, "Calibration"),
            _ => (900, "Other settings"),
        };

        static string Extension(bool on) => on ? " (Extension Module)" : "";
    }

    /// <summary>The names of settings, one line for each part of the box, in the order of the page.</summary>
    public static IEnumerable<string> ByGroup(IEnumerable<string> keys) =>
        keys.GroupBy(Group).OrderBy(g => g.Key.Order)
            .Select(g => g.Key.Title + ": " + string.Join(", ", g.OrderBy(Order).ThenBy(k => k, StringComparer.Ordinal).Select(k => Find(k)?.Name ?? k)));

    private static (int Order, SettingText Text)? Entry(string key) =>
        ByKey.TryGetValue(ChannelNumber().Replace(key, "n"), out (int, SettingText) found) ? found : null;

    /// <summary>0 if the key has none.</summary>
    private static int Channel(string key) => ChannelNumber().Match(key) is { Success: true } m && int.TryParse(m.Value, out int n) ? n : 0;

    [GeneratedRegex(@"(?<=^(po|dew|mot|cal\.po|cal\.dew)\.)[1-9]\d{0,3}(?=\.|$)")]
    private static partial Regex ChannelNumber();
}
