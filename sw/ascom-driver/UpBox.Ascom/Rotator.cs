// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The rotator. It cannot be connected yet: moving it is #372.</summary>
[ComVisible(true)]
[Guid(Devices.RotatorClsid)]
[ProgId(Devices.RotatorProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(IRotatorV4))]
public sealed class Rotator : DeviceBase, IRotatorV4
{
    internal Rotator(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Rotator";

    public override string Description => "Rotator on a Stepper Channel of the UpBox";

    public override short InterfaceVersion => 4;

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        Fitted.WhyNoRotator(session) ?? NotBuilt("move a rotator");

    public bool CanReverse => throw NotConnected();

    public bool IsMoving => throw NotConnected();

    public float MechanicalPosition => throw NotConnected();

    public float Position => throw NotConnected();

    public bool Reverse
    {
        get => throw NotConnected();
        set => throw NotConnected();
    }

    public float StepSize => throw NotConnected();

    public float TargetPosition => throw NotConnected();

    public override IStateValueCollection DeviceState => throw NotConnected();

    public void Halt() => throw NotConnected();

    public void Move(float position) => throw NotConnected();

    public void MoveAbsolute(float position) => throw NotConnected();

    public void MoveMechanical(float position) => throw NotConnected();

    public void Sync(float position) => throw NotConnected();
}
