// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The ASCOM weather device: temperature, humidity and dew point from the Ambient Sensor. Without a valid reading they
/// have no value, and the device stays connected. The air inside the box is never shown here (PROTOCOL section 7).
/// </summary>
[ComVisible(true)]
[Guid(Devices.ObservingConditionsClsid)]
[ProgId(Devices.ObservingConditionsProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(IObservingConditionsV2))]
public sealed class ObservingConditions : DeviceBase, IObservingConditionsV2
{
    private static readonly string[] NotMeasured =
    [
        nameof(CloudCover), nameof(Pressure), nameof(RainRate), nameof(SkyBrightness), nameof(SkyQuality), nameof(SkyTemperature),
        nameof(StarFWHM), nameof(WindDirection), nameof(WindGust), nameof(WindSpeed),
    ];

    private readonly SharedBox shared;

    internal ObservingConditions(SharedBox box)
        : base(box) => shared = box;

    public override string Name => "UpBox Ambient Sensor";

    /// <summary>At most 64 characters, the limit of ASCOM.</summary>
    public override string Description => "Temperature, humidity and dew point outside the UpBox";

    public override short InterfaceVersion => 2;

    /// <summary>An answer that cannot be read is one too: there is then no value, as without a sensor.</summary>
    private protected override bool IsRead(BoxSnapshot now) => now.Get(Polls.AmbientAir) != null || now.NotUnderstood(Polls.AmbientAir) != null;

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        now.Get(Polls.AmbientAir)?.ErrorCode == BoxError.UnknownCommand ? "The firmware of the box does not know the Ambient Sensor. Update it in the Control App." : null;

    // ---------------------------------------------------------------- the three values

    public double Temperature => Read(AirValue.Temperature);

    public double Humidity => Read(AirValue.Humidity);

    public double DewPoint => Read(AirValue.DewPoint);

    /// <summary>Empty if there is no value at all: ASCOM wants no time then.</summary>
    public override IStateValueCollection DeviceState
    {
        get
        {
            BoxSnapshot now = ConnectedBox().Now;
            var values = new List<IStateValue>();
            foreach (AirValue value in AirValue.All)
            {
                if (Of(now, value) is { } known) values.Add(new StateValue(value.Property, known));
            }

            if (values.Count > 0) values.Add(TimeStamp(now.Get(Polls.AmbientAir)!.Time));
            return new StateValueCollection(values);
        }
    }

    /// <summary>Polls now. That there is no sensor is an answer too, and no error of this method.</summary>
    public void Refresh()
    {
        CommandResult result = ConnectedBox().Session.PollNowAsync(Polls.AmbientAir).GetAwaiter().GetResult();
        if (result.IsDone || result.ErrorCode == BoxError.NoSensor) return;
        throw Errors.Of(result, "The Ambient Sensor was not read: " +
            (result.Outcome == CommandOutcome.Unknown && !result.IsConnectionLost ? "the box gave no answer to " + Polls.AmbientAir.Command + " that this driver understands." : result.Message));
    }

    /// <summary>Also without a connection, so that a program can find out what there is.</summary>
    public string SensorDescription(string propertyName)
    {
        AirValue value = Find(nameof(SensorDescription), propertyName);
        return "Ambient Sensor of the UpBox: " + value.What + " in " + value.Unit;
    }

    public double TimeSinceLastUpdate(string propertyName)
    {
        ConnectedBox();
        return shared.Air.Age(string.IsNullOrEmpty(propertyName) ? null : Find(nameof(TimeSinceLastUpdate), propertyName));
    }

    /// <exception cref="ValueNotSetException">NINA then shows nothing. After any other error it would go on showing the last value.</exception>
    private double Read(AirValue value) =>
        Of(ConnectedBox().Now, value) ?? throw new ValueNotSetException("The box has no valid " + value.What + ". Check that the Ambient Sensor is plugged in.");

    /// <summary>From the last answer. If this driver cannot read that one, an older one may be wrong by now.</summary>
    private static double? Of(BoxSnapshot now, AirValue value) =>
        now.NotUnderstood(Polls.AmbientAir) == null && now.Get(Polls.AmbientAir)?.Value is { } air ? value.Of(air) : null;

    /// <exception cref="MethodNotImplementedException">A property of ASCOM that this device does not measure.</exception>
    /// <exception cref="InvalidValueException">No sensor property of ASCOM.</exception>
    private static AirValue Find(string method, string? property)
    {
        if (AirValue.All.FirstOrDefault(v => v.Property.Equals(property, StringComparison.OrdinalIgnoreCase)) is { } value) return value;
        if (NotMeasured.Contains(property, StringComparer.OrdinalIgnoreCase)) throw new MethodNotImplementedException(method + "(" + property + ")");
        throw new InvalidValueException(method, property ?? "", string.Join(", ", AirValue.All.Select(v => v.Property)));
    }

    // ---------------------------------------------------------------- the rest

    /// <summary>The values are those of the moment, without averaging.</summary>
    public double AveragePeriod
    {
        get
        {
            ConnectedBox();
            return 0;
        }

        set
        {
            ConnectedBox();
            if (value != 0) throw new InvalidValueException(nameof(AveragePeriod), value.ToString(), "0"); // also for NaN
        }
    }

    public double CloudCover => throw NotImplemented(nameof(CloudCover));

    public double Pressure => throw NotImplemented(nameof(Pressure));

    public double RainRate => throw NotImplemented(nameof(RainRate));

    public double SkyBrightness => throw NotImplemented(nameof(SkyBrightness));

    public double SkyQuality => throw NotImplemented(nameof(SkyQuality));

    public double SkyTemperature => throw NotImplemented(nameof(SkyTemperature));

    public double StarFWHM => throw NotImplemented(nameof(StarFWHM));

    public double WindDirection => throw NotImplemented(nameof(WindDirection));

    public double WindGust => throw NotImplemented(nameof(WindGust));

    public double WindSpeed => throw NotImplemented(nameof(WindSpeed));

    private static PropertyNotImplementedException NotImplemented(string property) => new(property, false);
}
