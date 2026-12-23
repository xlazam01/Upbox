// SPDX-License-Identifier: MIT

using System.Runtime.InteropServices;
using System.Text;

namespace UpBox.Protocol;

/// <summary>
/// Asks the Windows configuration manager for the USB devices that are present. The registry alone also has the
/// ones unplugged long ago, whose port names Windows gives to other devices.
/// </summary>
internal static class WindowsUsb
{
    private const uint Success = 0, BufferTooSmall = 26;
    private const uint OfEnumerator = 0x1, Present = 0x100;
    private const uint QueryValue = 0x1, OpenExisting = 1, HardwareKey = 0;

    public static IReadOnlyList<UsbPort> List()
    {
        var ports = new List<UsbPort>();
        foreach (string id in PresentDevices())
        {
            if (TryParse(id, out int vendor, out int product, out string? serial) && PortName(id) is { } name)
                ports.Add(new(name, vendor, product, serial));
        }

        return ports;
    }

    /// <summary>
    /// Splits <c>USB\VID_1209&amp;PID_0001\206B35645830</c>. Windows makes up the last part, with an <c>&amp;</c> in it,
    /// for a device without a serial number and for one function of a composite device.
    /// </summary>
    internal static bool TryParse(string id, out int vendor, out int product, out string? serial)
    {
        vendor = product = 0;
        serial = null;
        string[] parts = id.Split('\\');
        if (parts.Length != 3) return false;
        string[] keys = parts[1].Split('&');
        if (keys.Length < 2 || !keys[0].StartsWith("VID_", StringComparison.OrdinalIgnoreCase) ||
            !keys[1].StartsWith("PID_", StringComparison.OrdinalIgnoreCase) ||
            !UsbPort.TryParseId(keys[0].Substring(4), out vendor) || !UsbPort.TryParseId(keys[1].Substring(4), out product)) return false;
        serial = parts[2].Contains("&") ? null : parts[2];
        return true;
    }

    private static string[] PresentDevices()
    {
        uint result;
        do // again if a device was plugged in between the two calls
        {
            result = CM_Get_Device_ID_List_SizeW(out uint length, "USB", OfEnumerator | Present);
            if (result != Success) break;
            var ids = new char[length];
            result = CM_Get_Device_ID_ListW("USB", ids, length, OfEnumerator | Present);
            if (result == Success) return new string(ids).Split(new[] { '\0' }, StringSplitOptions.RemoveEmptyEntries);
        }
        while (result == BufferTooSmall);

        throw new IOException("Windows did not list the USB devices (configuration manager error " + result + ").");
    }

    private static string? PortName(string id)
    {
        if (CM_Locate_DevNodeW(out uint device, id, 0) != Success ||
            CM_Open_DevNode_Key(device, QueryValue, 0, OpenExisting, out IntPtr key, HardwareKey) != Success) return null;
        try
        {
            var name = new byte[64];
            uint size = (uint)name.Length;
            if (RegQueryValueExW(key, "PortName", IntPtr.Zero, out _, name, ref size) != 0) return null;
            string text = Encoding.Unicode.GetString(name, 0, (int)size).TrimEnd('\0');
            return text == "" ? null : text;
        }
        finally
        {
            RegCloseKey(key);
        }
    }

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint CM_Get_Device_ID_List_SizeW(out uint length, string filter, uint flags);

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint CM_Get_Device_ID_ListW(string filter, [Out] char[] buffer, uint length, uint flags);

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint CM_Locate_DevNodeW(out uint device, string id, uint flags);

    [DllImport("cfgmgr32.dll", ExactSpelling = true)]
    private static extern uint CM_Open_DevNode_Key(uint device, uint access, uint profile, uint disposition, out IntPtr key, uint flags);

    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int RegQueryValueExW(IntPtr key, string name, IntPtr reserved, out uint type, [Out] byte[] data, ref uint size);

    [DllImport("advapi32.dll", ExactSpelling = true)]
    private static extern int RegCloseKey(IntPtr key);
}
