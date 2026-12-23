// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The Ambient Sensor. It cannot be connected yet: reading it is #294.</summary>
[ComVisible(true)]
[Guid(Devices.ObservingConditionsClsid)]
[ProgId(Devices.ObservingConditionsProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(IObservingConditionsV2))]
public sealed class ObservingConditions : DeviceBase, IObservingConditionsV2
{
    internal ObservingConditions(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Ambient Sensor";

    public override string Description => "Temperature, humidity and dew point from the Ambient Sensor of the UpBox";

    public override short InterfaceVersion => 2;

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) => NotBuilt("read the Ambient Sensor");

    public double AveragePeriod
    {
        get => throw NotConnected();
        set => throw NotConnected();
    }

    public double CloudCover => throw NotConnected();

    public double DewPoint => throw NotConnected();

    public double Humidity => throw NotConnected();

    public double Pressure => throw NotConnected();

    public double RainRate => throw NotConnected();

    public double SkyBrightness => throw NotConnected();

    public double SkyQuality => throw NotConnected();

    public double SkyTemperature => throw NotConnected();

    public double StarFWHM => throw NotConnected();

    public double Temperature => throw NotConnected();

    public double WindDirection => throw NotConnected();

    public double WindGust => throw NotConnected();

    public double WindSpeed => throw NotConnected();

    public override IStateValueCollection DeviceState => throw NotConnected();

    public void Refresh() => throw NotConnected();

    public string SensorDescription(string propertyName) => throw NotConnected();

    public double TimeSinceLastUpdate(string propertyName) => throw NotConnected();
}
