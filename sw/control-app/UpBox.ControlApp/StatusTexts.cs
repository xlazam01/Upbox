// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The texts of the status page: what a flag or a fault means for the user and what to do. Their names come from
/// <see cref="BoxText"/>, so that all Host programs use the same.
/// </summary>
public static class StatusTexts
{
    public const string Page = "Status";
    public const string NeedsABox = "The status comes from the box. Connect to it on the page Boxes.";
    public const string Waiting = "Waiting for the status of the box.";

    public const string AsksAgain = "The box has not answered this question yet. The app asks again.";

    public const string ConnectionLost = "Connection lost.";
    public const string NoLongerAnswered = "The box no longer answers this question.";
    public const string NotRead = "This was not read before the connection was lost.";

    public const string StateSection = "Box";
    public const string FaultSection = "Faults";
    public const string FlagSection = "Conditions";
    public const string HousekeepingSection = "Temperatures and supply";
    public const string ResetSection = "Last start";

    public const string NoFaults = "No faults.";
    public const string State = "State";
    public const string StickyError = "Last error";
    public const string ErrorStays = "It stays here until it is cleared.";
    public const string Firmware = "Firmware";
    public const string Model = "Model";
    public const string SerialNumber = "Serial number";
    public const string None = "none";
    public const string Yes = "yes";
    public const string No = "no";
    public const string NotKnown = "not known";
    public const string NotAvailable = "not available";

    public const string InsideTemperature = "Air inside the box";
    public const string InsideHumidity = "Humidity inside the box";
    public const string McuTemperature = "Processor temperature";
    public const string McuSupply = "Processor supply";
    public const string HottestDriver = "Hottest motor driver";
    public const string Warnings = "Warnings";
    public const string NoHousekeeping = "This firmware does not report these values yet.";

    public const string Cause = "Cause";
    public const string StoppedIn = "Firmware stopped in";
    public const string WatchdogStart = "The firmware had stopped responding, so the watchdog restarted the box.";

    public const string SafeModeTitle = "The box is in safe mode";

    public const string SafeMode =
        "The firmware had stopped responding, and the watchdog restarted the box. It now runs only what it needs, so that the same failure does not come back at once.\n" +
        "• Power Outputs and Dew Channels can still be switched. Motors, the cover and the light cannot be used.\n" +
        "• The stored settings are not read, so the box runs on defaults. They are not lost, but nothing can be saved and no Rig Profile can be loaded.\n" +
        "• The box cannot check for 12 V.\n" +
        "To leave safe mode, restart the box: turn on Advanced and send :22# on the page Console. " +
        "If it comes back to safe mode, note the values under \"" + ResetSection + "\" for a bug report.";

    private const string StaysOff = "It stays off until the fault is cleared.";
    private const string OutputFault = "It drew too much current, has a short circuit, or its switch was too hot. Remove the cause. " + StaysOff;
    private const string DriverFault = "The driver does not answer, is too hot or has a short circuit. Check the motor and its cable, and let the box cool down.";
    private const string MotorSupplyFault = "The box switched the motor supply off. Possible causes: a short circuit in a motor or cable, a motor that fed current back, or a dip of the 12 V supply. " +
        "Check these, then clear the fault with ";

    private const string MotorFedBack = "A motor most likely fed current back into its supply, so the box stopped it. Use mode 1 or a lower speed. " +
        "Clear the fault with :76,1# on the page Console, wait 3 seconds, then set the position again or home.";

    private const string Overcurrent = "It drew more current than its limit. Remove the cause. It stays off until the fault is cleared. " +
        "Only with the setting \"Retry after overcurrent\" it comes on again by itself, 30 s after the fault and at most three times.";

    private const string SwitchFault = "Its switch found a short circuit or was too hot. Remove the cause. " + StaysOff;

    private static readonly Dictionary<BoxFlags, string> Flags = new()
    {
        [BoxFlags.PowerPresent] = "",
        [BoxFlags.InputWarning] = "The box draws more than the warning level in its settings. If the current goes on rising, the box switches its input off.",
        [BoxFlags.DewReduced] = "The box heats less to keep the input current below its warning level.",
        [BoxFlags.ExtensionFitted] = "",
        [BoxFlags.EepromFault] = "The box could not read or write its stored settings. What it could not read has its default value. Restart the box, then check the settings before you save. " +
            "If this stays, the box needs repair.",
        [BoxFlags.SafeMode] = "It is explained at the top of this page.",
        [BoxFlags.SettingsNotSaved] = "They work now, but they are lost at power-off until you save them.",
        [BoxFlags.ProfileChanged] = "The settings in use differ from the Rig Profile as it was loaded.",
        [BoxFlags.TemperatureWarning] = "The air in the box or a motor driver is too hot. The values are under \"" + HousekeepingSection + "\".",
        [BoxFlags.CrystalStopped] = "The box runs from its internal clock, which is less exact. If this stays after a restart, the box needs repair.",
    };

    private static readonly Dictionary<BoxFaults, string> Faults = new()
    {
        [BoxFaults.PowerOutput1] = OutputFault,
        [BoxFaults.PowerOutput2] = OutputFault,
        [BoxFaults.PowerOutput3] = OutputFault,
        [BoxFaults.PowerOutput4] = OutputFault,
        [BoxFaults.DewChannel1] = OutputFault,
        [BoxFaults.DewChannel2] = OutputFault,
        [BoxFaults.DewChannel3] = OutputFault,
        [BoxFaults.DewChannel4] = OutputFault,
        [BoxFaults.MotorSupplyBase] = MotorSupplyFault + ":76,1# on the page Console.",
        [BoxFaults.MotorSupplyExtension] = MotorSupplyFault + ":76,2# on the page Console.",
        [BoxFaults.FlatPanelSupply] = "The Flat Panel Port has no supply. Check the panel, the servo and their cables for a short circuit.",
        [BoxFaults.LightOutput] = "The light is off. Check the panel and its cable.",
        [BoxFaults.Fan] = "The fan is blocked or broken. Check that it can turn, and its cable.",
        [BoxFaults.Input] = "The box switched its 12 V input off, so nothing that needs 12 V works. Remove the cause of the high current, then release the input on the page Power.",
        [BoxFaults.StepperDriver1] = DriverFault,
        [BoxFaults.StepperDriver2] = DriverFault,
        [BoxFaults.StepperDriver3] = DriverFault,
        [BoxFaults.MotorFedBack] = MotorFedBack,
        [BoxFaults.Servo] = "Check the servo and its cable, and that nothing blocks the cover.",
    };

    /// <param name="why">A sentence.</param>
    public static string LastValues(string why, string time) => why + " These are the last values, from " + time + ".";

    public static string Driver(int channel) => "Motor driver " + channel;

    public static string OfState(BoxState state) => state switch
    {
        BoxState.Starting => "starting",
        BoxState.Idle => "idle",
        BoxState.Busy => "busy, something moves",
        _ => "unknown (" + (int)state + ")",
    };

    /// <summary>For a flag that is set. Null for one that this app does not know, empty if its name says it all.</summary>
    public static string? Explain(BoxFlags flag, bool safeMode) =>
        flag == BoxFlags.EepromFault && safeMode ? "In safe mode the stored settings are not read. This does not mean that the memory is broken."
        : flag == BoxFlags.SettingsNotSaved && safeMode ? "They work now, but they are lost when the box restarts or loses power. In safe mode nothing can be saved."
        : flag == BoxFlags.DewReduced && safeMode ? "In safe mode the box does not measure the input current, so the heating stays reduced until the box is restarted."
        : Flags.GetValueOrDefault(flag);

    public const string ReducedWithoutPower = "The heaters are off without 12 V. When it is back, they go on with the reduced level at first.";

    public static string NoPower(bool safeMode) => safeMode
        ? "In safe mode the box cannot check for 12 V."
        : "Check the 12 V supply and its cable. The box answers over USB, but its outputs and motors are off.";

    /// <param name="output">The state of the Power Output that the fault belongs to, if it is one. It tells the reason.</param>
    /// <returns>Null for a fault that this app does not know.</returns>
    public static string? Explain(BoxFaults fault, PowerOutputState? output) => output switch
    {
        PowerOutputState.Overcurrent => Overcurrent,
        PowerOutputState.SwitchFault => SwitchFault,
        _ => Faults.GetValueOrDefault(fault),
    };
}
