// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from Server.cs of the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard

using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Win32;

namespace UpBox.Ascom;

/// <summary>What the driver writes to the registry: its COM class and its entry in the ASCOM Profile.</summary>
internal static class Registration
{
    private const string AppId = "{F3850973-AC82-4C10-8359-AE3D4E8AF8FA}"; // never changes
    private const string Classes = @"SOFTWARE\Classes";
    private const string DeviceType = "Switch";
    private const string DisplayName = "UpBox Switch";
    private const string SimulatorValue = "SimulatorAddress";

    private static readonly string Clsid = "{" + Switch.Clsid.ToUpperInvariant() + "}";
    private static readonly string AppIdOfFile = @"AppID\" + Path.GetFileName(Application.ExecutablePath);

    // 32-bit and 64-bit programs each look in their own view.
    private static readonly RegistryView[] Views = [RegistryView.Registry32, RegistryView.Registry64];

    /// <summary>
    /// For developers: <c>tcp://host:port</c> of a simulator to use in place of a box on USB (HS-15). Empty normally.
    /// </summary>
    public static string SimulatorAddress
    {
        get
        {
            using var profile = new Profile();
            return profile.Store.GetValue(Switch.ProgId, SimulatorValue, "", "");
        }
    }

    public static void Register()
    {
        foreach (RegistryView view in Views)
        {
            using RegistryKey machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
            using RegistryKey classes = machine.CreateSubKey(Classes);
            Set(classes, @"AppID\" + AppId, "", "UpBox ASCOM Driver");
            Set(classes, AppIdOfFile, "AppID", AppId);
            Set(classes, @"CLSID\" + Clsid, "", DisplayName);
            Set(classes, @"CLSID\" + Clsid, "AppID", AppId);
            Set(classes, @"CLSID\" + Clsid + @"\LocalServer32", "", "\"" + Application.ExecutablePath + "\"");
            Set(classes, @"CLSID\" + Clsid + @"\ProgId", "", Switch.ProgId);
            Set(classes, Switch.ProgId, "", DisplayName);
            Set(classes, Switch.ProgId + @"\CLSID", "", Clsid);
        }

        using var profile = new Profile();
        profile.Store.Register(Switch.ProgId, DisplayName);
    }

    public static void Unregister()
    {
        foreach (RegistryView view in Views)
        {
            using RegistryKey machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
            using RegistryKey classes = machine.CreateSubKey(Classes);
            foreach (string key in new[] { @"CLSID\" + Clsid, Switch.ProgId, @"AppID\" + AppId, AppIdOfFile })
                classes.DeleteSubKeyTree(key, throwOnMissingSubKey: false);
        }

        using var profile = new Profile();
        if (profile.Store.IsRegistered(Switch.ProgId)) profile.Store.Unregister(Switch.ProgId);
    }

    private static void Set(RegistryKey classes, string key, string name, string value)
    {
        using RegistryKey k = classes.CreateSubKey(key);
        k.SetValue(name, value);
    }

    /// <summary>The ASCOM Profile store, used through COM so that building needs no ASCOM Platform.</summary>
    private sealed class Profile : IDisposable
    {
        public readonly dynamic Store;

        public Profile()
        {
            Type type = Type.GetTypeFromProgID("ASCOM.Utilities.Profile") ??
                throw new InvalidOperationException("The ASCOM Platform 7 is not installed.");
            Store = Activator.CreateInstance(type);
            Store.DeviceType = DeviceType;
        }

        public void Dispose() => Marshal.FinalReleaseComObject((object)Store); // through COM it has no Dispose
    }
}
