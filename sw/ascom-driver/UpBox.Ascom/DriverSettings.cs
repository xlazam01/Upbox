// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;

namespace UpBox.Ascom;

/// <summary>Where the driver remembers its box between two runs.</summary>
internal interface IChosenBox
{
    /// <summary>The serial number, or empty before the first box.</summary>
    string Serial { get; set; }
}

/// <summary>The settings of the driver on this PC. All devices share them, so they are kept once, at the Switch.</summary>
internal sealed class DriverSettings : IChosenBox
{
    public string Serial
    {
        get => Read("BoxSerial").Trim();
        set
        {
            using var profile = new AscomProfile("Switch");
            profile.Store.WriteValue(Devices.SwitchProgId, "BoxSerial", value, "");
        }
    }

    /// <summary>
    /// For developers: <c>tcp://host:port</c> of a simulator to use in place of a box on USB (HS-15). Empty normally.
    /// </summary>
    public static string SimulatorAddress => Read("SimulatorAddress");

    private static string Read(string name)
    {
        using var profile = new AscomProfile("Switch");
        return profile.Store.GetValue(Devices.SwitchProgId, name, "", "");
    }
}

/// <summary>The ASCOM Profile store, used through COM so that building needs no ASCOM Platform.</summary>
internal sealed class AscomProfile : IDisposable
{
    public readonly dynamic Store;

    public AscomProfile(string deviceType)
    {
        Type type = Type.GetTypeFromProgID("ASCOM.Utilities.Profile") ??
            throw new InvalidOperationException("The ASCOM Platform 7 is not installed.");
        Store = Activator.CreateInstance(type);
        Store.DeviceType = deviceType;
    }

    public void Dispose() => Marshal.FinalReleaseComObject((object)Store); // through COM it has no Dispose
}
