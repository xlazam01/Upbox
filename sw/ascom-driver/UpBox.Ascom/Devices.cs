// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.Ascom;

/// <summary>One ASCOM device of the driver, as programs and Windows know it.</summary>
/// <param name="Type">The device type of the ASCOM Profile.</param>
/// <param name="Name">What the user chooses in a program.</param>
internal sealed record Device(string ProgId, string Clsid, string Type, string Name, Func<SharedBox, DeviceBase> Create);

/// <summary>
/// All devices. Programs store the ProgID, and Windows finds the driver by the CLSID, so neither ever changes.
/// </summary>
internal static class Devices
{
    public const string SwitchProgId = "ASCOM.UpBox.Switch";
    public const string SwitchClsid = "b50afeb6-22f0-4f5d-a148-e8c30afaddc1";
    public const string ObservingConditionsProgId = "ASCOM.UpBox.ObservingConditions";
    public const string ObservingConditionsClsid = "3fe34c69-25d7-483f-9983-4c80cb294f32";
    public const string FocuserProgId = "ASCOM.UpBox.Focuser";
    public const string FocuserClsid = "c4966dc2-9878-485d-9c7c-5552b3c1cc5e";
    public const string Focuser2ProgId = "ASCOM.UpBox.Focuser2";
    public const string Focuser2Clsid = "af179f8a-3007-40dc-be7e-1edc2d52a640";
    public const string RotatorProgId = "ASCOM.UpBox.Rotator";
    public const string RotatorClsid = "8b911407-c1fa-4a93-88a0-646c81161773";
    public const string CoverCalibratorProgId = "ASCOM.UpBox.CoverCalibrator";
    public const string CoverCalibratorClsid = "cdf4110e-2f18-4364-bc49-b2a07d68b433";

    public static readonly IReadOnlyList<Device> All =
    [
        new(SwitchProgId, SwitchClsid, "Switch", "UpBox Switch", box => new Switch(box)),
        new(ObservingConditionsProgId, ObservingConditionsClsid, "ObservingConditions", "UpBox Ambient Sensor", box => new ObservingConditions(box)),
        new(FocuserProgId, FocuserClsid, "Focuser", "UpBox Focuser 1", box => new Focuser(box)),
        new(Focuser2ProgId, Focuser2Clsid, "Focuser", "UpBox Focuser 2", box => new Focuser2(box)),
        new(RotatorProgId, RotatorClsid, "Rotator", "UpBox Rotator", box => new Rotator(box)),
        new(CoverCalibratorProgId, CoverCalibratorClsid, "CoverCalibrator", "UpBox Flat Panel Cover", box => new CoverCalibrator(box)),
    ];
}
