// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum FanState
{
    /// <summary>Also in safe mode, where the box does not know whether a fan is fitted.</summary>
    NotFitted = 0,
    Idle = 1,
    Running = 2,

    /// <summary>It stood still, or its supply had a fault. The box tries again by itself.</summary>
    Stalled = 3,

    /// <summary>The box has given up, until <see cref="FanCommands.Clear"/>.</summary>
    Failed = 4,
}

/// <summary>The answer to <c>:88#</c>.</summary>
/// <param name="State">A state that this library does not know keeps its number.</param>
/// <param name="Duty">% that is applied now.</param>
/// <param name="Speed">rpm, null in the first second after a start.</param>
public sealed record Fan(FanState State, int Duty, int? Speed)
{
    internal static Fan? Parse(string answer)
    {
        var f = new Fields(answer, "A", 3);
        var fan = new Fan((FanState)f.Required(1), f.Required(2), f.Number(3));
        return f.IsValid ? fan : null;
    }
}

public static class FanCommands
{
    /// <summary>Clears the fault. The fan starts again by itself if the box is warm.</summary>
    public const string Clear = ":89#";
}

public static partial class Polls
{
    public static readonly Poll<Fan> Fan = new(":88#", Protocol.Fan.Parse);
}
