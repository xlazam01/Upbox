// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from Server.cs of the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard

using System.Windows.Forms;
using Microsoft.Win32;

namespace UpBox.Ascom;

/// <summary>What the driver writes to the registry: the COM classes and the ASCOM Profile entries of all devices.</summary>
internal static class Registration
{
    private const string AppId = "{F3850973-AC82-4C10-8359-AE3D4E8AF8FA}"; // never changes
    private const string Classes = @"SOFTWARE\Classes";

    private static readonly string AppIdOfFile = @"AppID\" + Path.GetFileName(Application.ExecutablePath);

    // 32-bit and 64-bit programs each look in their own view.
    private static readonly RegistryView[] Views = [RegistryView.Registry32, RegistryView.Registry64];

    public static void Register()
    {
        foreach (RegistryView view in Views)
        {
            using RegistryKey machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
            using RegistryKey classes = machine.CreateSubKey(Classes);
            Set(classes, @"AppID\" + AppId, "", "UpBox ASCOM Driver");
            Set(classes, AppIdOfFile, "AppID", AppId);
            foreach (Device device in Devices.All)
            {
                string key = ClassKey(device);
                Set(classes, key, "", device.Name);
                Set(classes, key, "AppID", AppId);
                Set(classes, key + @"\LocalServer32", "", "\"" + Application.ExecutablePath + "\"");
                Set(classes, key + @"\ProgId", "", device.ProgId);
                Set(classes, device.ProgId, "", device.Name);
                Set(classes, device.ProgId + @"\CLSID", "", Braced(device));
            }
        }

        foreach (Device device in Devices.All)
        {
            using var profile = new AscomProfile(device.Type);
            profile.Store.Register(device.ProgId, device.Name);
        }
    }

    public static void Unregister()
    {
        string[] keys = [.. Devices.All.SelectMany(d => new[] { ClassKey(d), d.ProgId }), @"AppID\" + AppId, AppIdOfFile];
        foreach (RegistryView view in Views)
        {
            using RegistryKey machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
            using RegistryKey classes = machine.CreateSubKey(Classes);
            foreach (string key in keys) classes.DeleteSubKeyTree(key, throwOnMissingSubKey: false);
        }

        foreach (Device device in Devices.All)
        {
            using var profile = new AscomProfile(device.Type);
            if (profile.Store.IsRegistered(device.ProgId)) profile.Store.Unregister(device.ProgId);
        }
    }

    private static string Braced(Device device) => "{" + device.Clsid.ToUpperInvariant() + "}";

    private static string ClassKey(Device device) => @"CLSID\" + Braced(device);

    private static void Set(RegistryKey classes, string key, string name, string value)
    {
        using RegistryKey k = classes.CreateSubKey(key);
        k.SetValue(name, value);
    }
}
