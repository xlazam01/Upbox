// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>The answer to <c>:90#</c>. Without an Ambient Sensor the box refuses the question with <see cref="BoxError.NoSensor"/>.</summary>
/// <param name="Temperature">°C</param>
/// <param name="Humidity">%</param>
/// <param name="DewPoint">°C</param>
public sealed record AmbientAir(double? Temperature, double? Humidity, double? DewPoint)
{
    internal static AmbientAir? Parse(string answer)
    {
        var f = new Fields(answer, "W", 4); // 1 is the source
        var air = new AmbientAir(f.Tenths(2), f.Tenths(3), f.Tenths(4));
        return f.IsValid ? air : null;
    }
}

public static partial class Polls
{
    public static readonly Poll<AmbientAir> AmbientAir = new(":90#", Protocol.AmbientAir.Parse);
}
