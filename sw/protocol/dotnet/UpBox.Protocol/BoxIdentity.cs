// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

/// <summary>What this firmware build supports (PROTOCOL section 3, identify). Unknown bits are kept.</summary>
[Flags]
public enum Capabilities : uint
{
    None = 0,
    PowerAndDew = 1 << 0,
    StepperChannels = 1 << 1,
    FlatPanelPort = 1 << 2,
    Sensors = 1 << 3,
    Profiles = 1 << 4,
    ExtensionModule = 1 << 5,
}

/// <summary>The answer to <c>:32#</c> of a box this library can work with (HS-02).</summary>
/// <param name="Serial">Twelve hex digits. The only thing to remember a box by (HS-03).</param>
public sealed record BoxIdentity(string Model, string Firmware, string Serial, Capabilities Capabilities)
{
    /// <summary>The protocol version this library speaks. A box with another one is refused.</summary>
    public const int Protocol = 1;

    private const string BringUpModel = "BRINGUP";

    /// <summary>Null if the box cannot be used; <paramref name="problem"/> then says why.</summary>
    internal static BoxIdentity? Parse(string answer, out string problem)
    {
        problem = "";
        string[] f = answer.Split(',');
        if (f[0] != "UPBOX") problem = "This is not an UpBox.";
        else if (f.Length < 6 || f[4] == "" || !int.TryParse(f[3], NumberStyles.None, CultureInfo.InvariantCulture, out int protocol))
            problem = "The box identifies itself in a way this program does not understand.";
        else if (f[1] == BringUpModel) problem = "The box runs the bring-up firmware. Install the UpBox firmware.";
        else if (protocol != Protocol)
            problem = "The box speaks protocol version " + protocol + ", this program version " + Protocol + ". Update the " +
                      (protocol > Protocol ? "program." : "firmware.");
        else if (!uint.TryParse(f[5], NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out uint caps))
            problem = "The box identifies itself in a way this program does not understand.";
        else return new(f[1], f[2], f[4], (Capabilities)caps);
        return null;
    }
}
