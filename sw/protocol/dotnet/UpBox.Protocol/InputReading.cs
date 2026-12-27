// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum InputState
{
    /// <summary>No 12 V.</summary>
    NoPower = 0,
    On = 1,

    /// <summary>Latched off by overcurrent.</summary>
    Overcurrent = 2,

    /// <summary>Held off, because the voltage is outside its window.</summary>
    VoltageOutside = 3,
}

/// <summary>The answer to <c>:63#</c>.</summary>
/// <param name="State">Null in safe mode, unless the input was latched before. One that this library does not know keeps its number.</param>
/// <param name="Voltage">mV, null while the box does not measure it.</param>
/// <param name="Current">mA of the whole box, null while the box does not measure it.</param>
/// <param name="LastTrip">mA at the last overcurrent latch, null if there was none.</param>
public sealed record InputReading(InputState? State, int? Voltage, int? Current, int? LastTrip)
{
    internal static InputReading? Parse(string answer)
    {
        var f = new Fields(answer, "I", 4);
        var input = new InputReading((InputState?)f.Number(1), f.Number(2), f.Number(3), f.Number(4));
        return f.IsValid ? input : null;
    }
}

public static partial class Polls
{
    public static readonly Poll<InputReading> Input = new(":63#", InputReading.Parse);
}
