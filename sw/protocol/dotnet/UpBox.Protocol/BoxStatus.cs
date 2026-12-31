// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum BoxState
{
    Starting = 0,
    Idle = 1,

    /// <summary>A motor or the cover moves.</summary>
    Busy = 2,
}

[Flags]
public enum BoxFlags : uint
{
    None = 0,
    PowerPresent = 1 << 0,
    InputWarning = 1 << 1,
    DewReduced = 1 << 2,
    ExtensionFitted = 1 << 3,
    EepromFault = 1 << 4,
    SafeMode = 1 << 5,
    SettingsNotSaved = 1 << 6,
    ProfileChanged = 1 << 7,
    TemperatureWarning = 1 << 8,
    CrystalStopped = 1 << 9,
}

[Flags]
public enum BoxFaults : uint
{
    None = 0,
    PowerOutput1 = 1 << 0,
    PowerOutput2 = 1 << 1,
    PowerOutput3 = 1 << 2,
    PowerOutput4 = 1 << 3,
    DewChannel1 = 1 << 4,
    DewChannel2 = 1 << 5,
    DewChannel3 = 1 << 6,
    DewChannel4 = 1 << 7,
    MotorSupplyBase = 1 << 8,
    MotorSupplyExtension = 1 << 9,
    FlatPanelSupply = 1 << 10,
    LightOutput = 1 << 11,
    Fan = 1 << 12,
    Input = 1 << 13,
    StepperDriver1 = 1 << 14,
    StepperDriver2 = 1 << 15,
    StepperDriver3 = 1 << 16,
    Servo = 1 << 17,

    /// <summary>Only together with <see cref="MotorSupplyBase"/>: current most likely flowed back from a moving motor.</summary>
    MotorFedBack = 1 << 18,
}

/// <summary>The answer to <c>:33#</c>. Bits that this library does not know are kept.</summary>
/// <param name="Error">The sticky error, 0 for none. <see cref="BoxError.Describe"/> has its text.</param>
public sealed record BoxStatus(BoxState State, int Error, BoxFlags Flags, BoxFaults Faults)
{
    /// <param name="output">A Power Output, 1 to 4.</param>
    internal static BoxFaults FaultOf(int output) => (BoxFaults)((uint)BoxFaults.PowerOutput1 << (output - 1));

    internal static BoxStatus? Parse(string answer)
    {
        var f = new Fields(answer, "S", 4);
        var status = new BoxStatus((BoxState)f.Required(1), f.Required(2), (BoxFlags)f.Hex(3), (BoxFaults)f.Hex(4));
        return f.IsValid ? status : null;
    }
}

/// <summary>What the box reports as bits or numbers, in words for the user. For bits there is one text per bit that is set.</summary>
public static class BoxText
{
    private static readonly Dictionary<uint, string> FlagNames = new()
    {
        [(uint)BoxFlags.PowerPresent] = "12 V present",
        [(uint)BoxFlags.InputWarning] = "Input current above the warning level",
        [(uint)BoxFlags.DewReduced] = "Dew heating reduced to protect the input",
        [(uint)BoxFlags.ExtensionFitted] = "Extension Module fitted",
        [(uint)BoxFlags.EepromFault] = "Settings memory fault, defaults in use",
        [(uint)BoxFlags.SafeMode] = "Safe mode",
        [(uint)BoxFlags.SettingsNotSaved] = "Settings changed but not saved",
        [(uint)BoxFlags.ProfileChanged] = "Rig Profile changed since it was loaded",
        [(uint)BoxFlags.TemperatureWarning] = "Temperature warning",
        [(uint)BoxFlags.CrystalStopped] = "Crystal not running",
    };

    private static readonly Dictionary<uint, string> FaultNames = new()
    {
        [(uint)BoxFaults.PowerOutput1] = "Power Output 1 (Host Output) switched off by a fault",
        [(uint)BoxFaults.PowerOutput2] = "Power Output 2 switched off by a fault",
        [(uint)BoxFaults.PowerOutput3] = "Power Output 3 switched off by a fault",
        [(uint)BoxFaults.PowerOutput4] = "Power Output 4 switched off by a fault",
        [(uint)BoxFaults.DewChannel1] = "Dew Channel 1 switched off by a fault",
        [(uint)BoxFaults.DewChannel2] = "Dew Channel 2 switched off by a fault",
        [(uint)BoxFaults.DewChannel3] = "Dew Channel 3 switched off by a fault",
        [(uint)BoxFaults.DewChannel4] = "Dew Channel 4 switched off by a fault",
        [(uint)BoxFaults.MotorSupplyBase] = "Motor supply fault, Base Unit",
        [(uint)BoxFaults.MotorSupplyExtension] = "Motor supply fault, Extension Module",
        [(uint)BoxFaults.FlatPanelSupply] = "Flat Panel supply fault",
        [(uint)BoxFaults.LightOutput] = "Light Output off: short, no panel, or the panel needs too much voltage",
        [(uint)BoxFaults.Fan] = "Fan fault",
        [(uint)BoxFaults.Input] = "Input switched off by a fault",
        [(uint)BoxFaults.StepperDriver1] = "Driver fault, Stepper Channel 1",
        [(uint)BoxFaults.StepperDriver2] = "Driver fault, Stepper Channel 2",
        [(uint)BoxFaults.StepperDriver3] = "Driver fault, Stepper Channel 3",
        [(uint)BoxFaults.Servo] = "Servo not answering or in error",
        [(uint)BoxFaults.MotorFedBack] = "Current most likely flowed back from a moving motor",
    };

    private static readonly Dictionary<uint, string> WarningNames = new()
    {
        [(uint)HousekeepingWarnings.DriverHot] = "motor driver hot",
        [(uint)HousekeepingWarnings.DriverWasReset] = "motor driver was reset and set up again",
        [(uint)HousekeepingWarnings.CrystalStopped] = "crystal not running",
        [(uint)HousekeepingWarnings.InsideAirHot] = "inside air above its limit",
    };

    private static readonly Dictionary<uint, string> CauseNames = new()
    {
        [(uint)ResetCauses.OptionBytes] = "option bytes",
        [(uint)ResetCauses.ResetPin] = "reset pin",
        [(uint)ResetCauses.PowerOn] = "power-on",
        [(uint)ResetCauses.Software] = "software",
        [(uint)ResetCauses.Watchdog] = "watchdog",
        [(uint)ResetCauses.WindowWatchdog] = "window watchdog",
        [(uint)ResetCauses.LowPower] = "low power",
    };

    private static readonly string[] StageNames =
        ["not known", "start", "clock", "settings and I2C", "USB start", "loop: USB", "loop: commands", "loop: end"];

    public static IReadOnlyList<string> Describe(BoxFlags flags) => Describe((uint)flags, FlagNames, "Unknown flag");

    public static IReadOnlyList<string> Describe(BoxFaults faults) => Describe((uint)faults, FaultNames, "Unknown fault");

    public static IReadOnlyList<string> Describe(HousekeepingWarnings warnings) => Describe((uint)warnings, WarningNames, "unknown bit");

    public static IReadOnlyList<string> Describe(ResetCauses causes) => Describe((uint)causes, CauseNames, "unknown bit");

    public static string Describe(FirmwareStage stage) =>
        stage >= 0 && (int)stage < StageNames.Length ? StageNames[(int)stage] : "unknown (" + (int)stage + ")";

    /// <summary>A temperature of <see cref="Housekeeping"/> that a motor driver gives. The drivers know only steps.</summary>
    public static string DescribeDriver(int temperature) => temperature == 0 ? "below 120 °C" : temperature + " °C or more";

    /// <summary>Why a Power Output is latched off, to follow its name. Null if it is not latched.</summary>
    public static string? DescribeFault(PowerOutputState state) => state switch
    {
        PowerOutputState.Overcurrent => "switched off by too much current, an overload or a short circuit",
        PowerOutputState.SwitchFault => "switched off by a short circuit, or because its switch was too hot",
        _ => null,
    };

    private static List<string> Describe(uint bits, Dictionary<uint, string> names, string unknown)
    {
        var result = new List<string>();
        for (int bit = 0; bit < 32; bit++)
        {
            uint mask = 1u << bit;
            if ((bits & mask) != 0) result.Add(names.TryGetValue(mask, out string? name) ? name : unknown + " " + bit);
        }

        return result;
    }
}
