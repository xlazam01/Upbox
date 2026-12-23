// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>Why the box started last. Several can be set, for example the reset pin with most others.</summary>
[Flags]
public enum ResetCauses : uint
{
    None = 0,
    OptionBytes = 1 << 1,
    ResetPin = 1 << 2,
    PowerOn = 1 << 3,
    Software = 1 << 4,
    Watchdog = 1 << 5,
    WindowWatchdog = 1 << 6,
    LowPower = 1 << 7,
}

/// <summary>Where the firmware was when it stopped.</summary>
public enum FirmwareStage
{
    None = 0,
    Start = 1,
    Clock = 2,
    SettingsAndI2c = 3,
    UsbStart = 4,
    LoopUsb = 5,
    LoopCommands = 6,
    LoopEnd = 7,
}

/// <summary>The answer to <c>:46#</c>.</summary>
/// <param name="SafeMode">On after a watchdog reset; <c>:22#</c> leaves it.</param>
public sealed record ResetInfo(ResetCauses Causes, FirmwareStage LastStage, bool SafeMode)
{
    internal static ResetInfo? Parse(string answer)
    {
        var f = new Fields(answer, "R", 3);
        var info = new ResetInfo((ResetCauses)f.Hex(1), (FirmwareStage)f.Required(2), f.Required(3) != 0);
        return f.IsValid ? info : null;
    }
}
