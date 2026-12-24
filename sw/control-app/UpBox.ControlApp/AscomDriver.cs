// SPDX-License-Identifier: GPL-3.0-or-later

using System.Reflection;
using System.Runtime.InteropServices;
using System.Security;
using Microsoft.Win32;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// A device of the UpBox ASCOM Driver over COM. Windows starts the driver for the first one. It is the Switch, because
/// that one can always be connected.
/// </summary>
public sealed class AscomDriver : IDriverDevice
{
    private const string ProgId = "ASCOM.UpBox.Switch";

    private readonly object device;
    private int uses = 1; // running calls, and one until it is disposed

    public AscomDriver()
    {
        try
        {
            if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
            device = Activator.CreateInstance(Type.GetTypeFromProgID(ProgId, throwOnError: true)!)!;
        }
        catch (Exception e)
        {
            throw new DriverCallException(Texts.DriverDoesNotStart(e.HResult), DriverFailure.Lost, e);
        }
    }

    /// <summary>Null if the driver is not installed. Read from the ASCOM Profile, as the README of the driver describes it.</summary>
    public static DriverSetup? Setup
    {
        get
        {
            if (!OperatingSystem.IsWindows() || Type.GetTypeFromProgID(ProgId) == null) return null;
            try
            {
                using RegistryKey machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32);
                using RegistryKey? profile = machine.OpenSubKey(@"SOFTWARE\ASCOM\Switch Drivers\" + ProgId);
                return new((profile?.GetValue("BoxSerial") as string ?? "").Trim(), (profile?.GetValue("SimulatorAddress") as string ?? "").Trim());
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or SecurityException) { return new("", ""); }
        }
    }

    public bool Connecting => (bool)Call("Connecting", BindingFlags.GetProperty)!;

    public void Connect() => Call("Connect", BindingFlags.InvokeMethod);

    public void Disconnect() => Call("Disconnect", BindingFlags.InvokeMethod);

    public string Action(string name, string parameters) => (string)Call("Action", BindingFlags.InvokeMethod, name, parameters)!;

    /// <summary>The object may only go after its last call has returned.</summary>
    public void Dispose() => EndUse();

    private object? Call(string member, BindingFlags kind, params object[] arguments)
    {
        Interlocked.Increment(ref uses);
        try { return device.GetType().InvokeMember(member, kind, null, device, arguments); }
        catch (Exception e) { throw DriverCallException.Of(e is TargetInvocationException { InnerException: { } inner } ? inner : e); }
        finally { EndUse(); }
    }

    private void EndUse()
    {
        if (Interlocked.Decrement(ref uses) == 0 && OperatingSystem.IsWindows()) Marshal.FinalReleaseComObject(device);
    }
}
