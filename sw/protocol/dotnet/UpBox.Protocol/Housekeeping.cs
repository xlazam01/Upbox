// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

[Flags]
public enum HousekeepingWarnings : uint
{
    None = 0,
    DriverHot = 1 << 1,
    DriverWasReset = 1 << 2,
    CrystalStopped = 1 << 3,
    InsideAirHot = 1 << 4,
}

/// <summary>The answer to <c>:40#</c>. A value the box does not have is null.</summary>
/// <param name="McuTemperature">°C</param>
/// <param name="McuSupply">mV</param>
/// <param name="DriverTemperature">
/// The hottest motor driver. Drivers know only steps: 0 below 120 °C, then 120, 143, 150 or 157.
/// </param>
/// <param name="InsideTemperature">°C, of the air in the box. Never use it as the ambient temperature.</param>
/// <param name="InsideHumidity">%</param>
/// <param name="Driver1">As <paramref name="DriverTemperature"/>, of Stepper Channel 1.</param>
public sealed record Housekeeping(double? McuTemperature, int? McuSupply, int? DriverTemperature, HousekeepingWarnings Warnings,
    double? InsideTemperature, double? InsideHumidity, int? Driver1, int? Driver2, int? Driver3)
{
    internal static Housekeeping? Parse(string answer)
    {
        var f = new Fields(answer, "H", 11); // 3 and 4 are the 5 V fields of the family, empty here
        var h = new Housekeeping(f.Tenths(1), f.Number(2), f.Number(5), (HousekeepingWarnings)f.Hex(6), f.Tenths(7), f.Tenths(8),
            f.Number(9), f.Number(10), f.Number(11));
        return f.IsValid ? h : null;
    }
}
