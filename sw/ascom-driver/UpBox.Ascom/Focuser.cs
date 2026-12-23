// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>Both focusers. They cannot be connected yet: moving them is #295.</summary>
[ComVisible(true)]
[ClassInterface(ClassInterfaceType.None)]
public abstract class FocuserBase : DeviceBase, IFocuserV4
{
    private protected FocuserBase(SharedBox box)
        : base(box)
    {
    }

    public override short InterfaceVersion => 4;

    public bool Link
    {
        get => Connected;
        set => Connected = value;
    }

    public bool Absolute => throw NotConnected();

    public bool IsMoving => throw NotConnected();

    public int MaxIncrement => throw NotConnected();

    public int MaxStep => throw NotConnected();

    public int Position => throw NotConnected();

    public double StepSize => throw NotConnected();

    public bool TempComp
    {
        get => throw NotConnected();
        set => throw NotConnected();
    }

    public bool TempCompAvailable => throw NotConnected();

    public double Temperature => throw NotConnected();

    public override IStateValueCollection DeviceState => throw NotConnected();

    public void Move(int position) => throw NotConnected();

    public void Halt() => throw NotConnected();
}

[ComVisible(true)]
[Guid(Devices.FocuserClsid)]
[ProgId(Devices.FocuserProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(IFocuserV4))]
public sealed class Focuser : FocuserBase
{
    internal Focuser(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Focuser 1";

    public override string Description => "Focuser on Stepper Channel 1 of the UpBox";

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        Fitted.WhyNoFocuser1(session) ?? NotBuilt("move a focuser");
}

[ComVisible(true)]
[Guid(Devices.Focuser2Clsid)]
[ProgId(Devices.Focuser2ProgId)]
[ClassInterface(ClassInterfaceType.None)]
[ComDefaultInterface(typeof(IFocuserV4))]
public sealed class Focuser2 : FocuserBase
{
    internal Focuser2(SharedBox box)
        : base(box)
    {
    }

    public override string Name => "UpBox Focuser 2";

    public override string Description => "Focuser on Stepper Channel 2 of the UpBox";

    private protected override string? WhyUnusable(BoxSession session, BoxSnapshot now) =>
        Fitted.WhyNoFocuser2(session) ?? NotBuilt("move a focuser");
}
