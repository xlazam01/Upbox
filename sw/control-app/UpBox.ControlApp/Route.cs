// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>What the UpBox ASCOM Driver on this computer is set to.</summary>
/// <param name="Serial">The only box that it uses. Empty until a program has connected to one.</param>
/// <param name="Simulator">The address of the simulator that it uses in place of a box, normally empty.</param>
public sealed record DriverSetup(string Serial, string Simulator);

/// <summary>
/// The way to a box: through the UpBox ASCOM Driver when it is installed, so that NINA and others can use the box at the
/// same time, otherwise directly (ADR 0016). The driver has one box per computer, so another one is reached directly.
/// </summary>
public static class Route
{
    public static IBoxSession Open(BoxTarget target) =>
        IsThroughDriver(target, AscomDriver.Setup, UsbPort.List)
            ? new DriverSession(() => new AscomDriver(), target.IsSimulator ? null : target.Key) : target.Open();

    /// <param name="driver">Null if it is not installed.</param>
    public static bool IsThroughDriver(BoxTarget target, DriverSetup? driver, Func<IReadOnlyList<UsbPort>> ports)
    {
        if (driver == null) return false;
        if (target.IsSimulator) return IsSame(target.Key.TrimEnd('/'), driver.Simulator.TrimEnd('/'));
        if (driver.Simulator != "") return false;
        if (driver.Serial != "") return IsSame(target.Key, driver.Serial);

        // The driver takes the first box that it finds and keeps it, so it must not find another one.
        try { return ports().Where(p => p.MayBeUpBox).Select(p => p.Serial).ToList() is [{ } only] && IsSame(only, target.Key); }
        catch (IOException) { return false; }
    }

    private static bool IsSame(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
}
