// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// One read-only switch: a value of the box with its unit. ASCOM has no "no value" for a switch, so an unknown one reads
/// the minimum of its range. An error would leave the last value standing in NINA.
/// </summary>
/// <param name="name">Can follow a name in the Rig Profile.</param>
/// <param name="description">Its unit and what the minimum means. NINA reads it only when it connects, and shows no unit.</param>
/// <param name="value">The value, or null if the box does not know it.</param>
internal sealed class SwitchReading(Func<BoxSnapshot, string> name, string description, double min, double max, double step,
    Func<BoxSnapshot, decimal?> value)
{
    private const double UnknownValue = -1, UnknownTemperature = -100;

    /// <summary>
    /// The switches after the Power Outputs and the Dew Channels, the first being number 7 (#293). Programs store the numbers, so none may ever
    /// get another meaning. ASCOM allows no gap. The Extension Module gets 30 to 39.
    /// </summary>
    public static readonly SwitchReading[] All =
    [
        Amount("Input voltage", "Voltage at the input in V", 50, 0.01, box => Last(box, Polls.Input)?.Voltage / 1000m), // 7
        Amount("Input current", "Current of the whole box at the input in A", 40, 0.01, box => Last(box, Polls.Input)?.Current / 1000m),
        Amount("Input power", "Power of the whole box at the input in W", 2000, 0.1, Power),
        OutputCurrent(1), OutputCurrent(2), OutputCurrent(3), // 10
        DewCurrent(1), DewCurrent(2), // 13
        Probe(1), Probe(2), // 15
        Temperature("Inside temperature", "Air inside the box", box => Last(box, Polls.Housekeeping)?.InsideTemperature), // 17
        Amount("Latched faults", "Number of faults that the box reports. The Control App names them", 32, 1, box => Count(Last(box, Polls.Status)?.Faults)),
        Amount("Dew heating reduced", "1 while the box heats less than wanted to protect its input, otherwise 0. In manual mode the level of a Dew Channel stays as it was set", 1, 1,
            box => Last(box, Polls.Status)?.Flags is { } flags ? (flags.HasFlag(BoxFlags.DewReduced) ? 1 : 0) : null), // 19
        Temperature("Air temperature", "Ambient Sensor", box => Last(box, Polls.AmbientAir)?.Temperature), // 20
        Amount("Humidity", "Ambient Sensor, relative humidity in %", 100, 0.1, box => (decimal?)Last(box, Polls.AmbientAir)?.Humidity),
        Temperature("Dew point", "Ambient Sensor", box => Last(box, Polls.AmbientAir)?.DewPoint),
    ];

    /// <summary>What a session has to ask for the readings, besides what every session asks.</summary>
    public static IEnumerable<Poll> Queries => [Polls.Input, Polls.DewChannels, Polls.AmbientAir];

    public string Description => description;

    public double Min => min;

    public double Max => max;

    public double Step => step;

    public string Name(BoxSnapshot box) => name(box);

    /// <summary>The value in steps, or the minimum if it is not known.</summary>
    public double Value(BoxSnapshot box) =>
        value(box) is { } known ? (double)(Math.Round(known / (decimal)step, MidpointRounding.AwayFromZero) * (decimal)step) : min;

    /// <summary>What <c>GetSwitch</c> tells of a value: above 0, or for a temperature that it is known.</summary>
    public bool IsOn(double value) => min == UnknownTemperature ? value > min : value > 0;

    private static SwitchReading Amount(string name, string what, double max, double step, Func<BoxSnapshot, decimal?> value) =>
        Amount(_ => name, what, max, step, value);

    private static SwitchReading Amount(Func<BoxSnapshot, string> name, string what, double max, double step, Func<BoxSnapshot, decimal?> value) =>
        new(name, what + ". -1: not known", UnknownValue, max, step, value);

    private static SwitchReading Temperature(string name, string what, Func<BoxSnapshot, double?> value) =>
        new(_ => name, what + ", in °C. -100: no sensor or no valid reading", UnknownTemperature, 150, 0.1, box => (decimal?)value(box));

    // 40 A is more than the box can report: 23.7 A, where it takes the signal of an output for a fault, with the highest
    // gain setting. The input can report 37.2 A.
    private static SwitchReading OutputCurrent(int output) =>
        Amount(box => OutputSettings.Name(box, output) + " current", "Current of Power Output " + output + " in A", 40, 0.01, box =>
        {
            IReadOnlyList<PowerOutput>? outputs = Last(box, Polls.PowerOutputs)?.Outputs;
            return output <= outputs?.Count ? Current(outputs[output - 1].State, outputs[output - 1].Current) : null;
        });

    private static SwitchReading DewCurrent(int channel) =>
        Amount(box => DewSettings.Name(box, channel) + " current", "Current of Dew Channel " + channel + " in A, while it heats", 40, 0.01,
            box => Dew(box, channel) is { } dew ? Current(dew.State, dew.Current) : null);

    private static SwitchReading Probe(int channel) =>
        Temperature("Dew Probe " + channel, "Dew Probe of Dew Channel " + channel, box => Dew(box, channel)?.Probe);

    private static DewChannel? Dew(BoxSnapshot box, int channel)
    {
        IReadOnlyList<DewChannel>? channels = Last(box, Polls.DewChannels)?.Channels;
        return channel <= channels?.Count ? channels[channel - 1] : null;
    }

    /// <summary>The box sends no current without 12 V, but it is known then.</summary>
    private static decimal? Current(PowerOutputState state, int? milliamps) =>
        state == PowerOutputState.NotAvailable ? 0
        : milliamps != null ? milliamps / 1000m
        : state is PowerOutputState.Off or PowerOutputState.Overcurrent or PowerOutputState.SwitchFault ? 0 : null;

    private static decimal? Power(BoxSnapshot box) =>
        Last(box, Polls.Input) is { Voltage: { } millivolts, Current: { } milliamps } ? (decimal)millivolts * milliamps / 1000000 : null;

    private static decimal? Count(BoxFaults? faults)
    {
        if (faults is not { } reported) return null;
        // Current from a motor comes as the supply's fault and this bit at the same moment: one event (#560).
        if (reported.HasFlag(BoxFaults.MotorSupplyBase)) reported &= ~BoxFaults.MotorFedBack;
        int count = 0;
        for (uint bits = (uint)reported; bits != 0; bits &= bits - 1) count++;
        return count;
    }

    /// <summary>The last answer, or null if the box gave no value or this driver cannot read it: an older one may be wrong by now.</summary>
    private static T? Last<T>(BoxSnapshot box, Poll<T> poll)
        where T : class
        => box.NotUnderstood(poll) == null ? box.Get(poll)?.Value : null;
}
