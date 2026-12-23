// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The Flat Panel Cover and its light. It cannot be connected yet: using it is #296.</summary>
[ComVisible(true)]
[Guid(Devices.CoverCalibratorClsid)]
[ProgId(Devices.CoverCalibratorProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(ICoverCalibratorV2))]
public sealed class CoverCalibrator : DeviceBase, ICoverCalibratorV2
{
    internal CoverCalibrator(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Flat Panel Cover";

    public override string Description => "Flat Panel Cover and its light on the UpBox";

    public override short InterfaceVersion => 2;

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        Fitted.WhyNoFlatPanel(session) ?? NotBuilt("use a Flat Panel Cover");

    public CoverStatus CoverState => throw NotConnected();

    public bool CoverMoving => throw NotConnected();

    public CalibratorStatus CalibratorState => throw NotConnected();

    public bool CalibratorChanging => throw NotConnected();

    public int Brightness => throw NotConnected();

    public int MaxBrightness => throw NotConnected();

    public override IStateValueCollection DeviceState => throw NotConnected();

    public void OpenCover() => throw NotConnected();

    public void CloseCover() => throw NotConnected();

    public void HaltCover() => throw NotConnected();

    public void CalibratorOn(int brightness) => throw NotConnected();

    public void CalibratorOff() => throw NotConnected();
}
