// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;

namespace UpBox.ControlApp;

/// <summary>
/// Which STM32 bootloaders are plugged in, as the system knows them. It opens none, unlike dfu-util, so it can look again
/// and again without getting in the way of a program that uses one.
/// </summary>
public static class WaitingBootloader
{
    private const int Vendor = 0x0483, Product = 0xdf11;

    /// <summary>Their serial numbers. Also of those that this computer has no driver for, or that this user may not open.</summary>
    /// <exception cref="IOException">The system did not tell. That does not mean there are none.</exception>
    public static IReadOnlyList<string> List() => OperatingSystem.IsWindows() ? Parse(PresentDevices()) : ListIn("/sys/bus/usb/devices");

    /// <param name="ids">Such as <c>USB\VID_0483&amp;PID_DF11\206B35645830</c>.</param>
    public static IReadOnlyList<string> Parse(IEnumerable<string> ids) =>
    [
        .. ids.Select(id => id.Split('\\'))
            .Where(p => p.Length == 3 && p[1].Equals($"VID_{Vendor:X4}&PID_{Product:X4}", StringComparison.OrdinalIgnoreCase))
            .Select(p => p[2]).Where(serial => !serial.Contains('&')) // Windows made it up, because the device has none
            .Distinct(StringComparer.OrdinalIgnoreCase),
    ];

    /// <param name="folder">With a folder for each device, as Linux has it.</param>
    public static IReadOnlyList<string> ListIn(string folder)
    {
        string? Read(string device, string name)
        {
            try { return File.ReadAllText(Path.Combine(device, name)).Trim(); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; } // not a device, or it has just gone
        }

        try
        {
            return [.. Directory.EnumerateDirectories(folder)
                .Where(d => Read(d, "idVendor") == Vendor.ToString("x4") && Read(d, "idProduct") == Product.ToString("x4"))
                .Select(d => Read(d, "serial")).OfType<string>().Where(s => s != "").Distinct(StringComparer.OrdinalIgnoreCase)];
        }
        catch (UnauthorizedAccessException e) { throw new IOException(e.Message, e); }
    }

    /// <summary>Tells again and again, also when nothing has changed: whether one may be offered can depend on more than that.</summary>
    /// <param name="tell">Called on any thread.</param>
    public static async Task WatchAsync(Action<IReadOnlyList<string>> tell, Log log, Func<IReadOnlyList<string>> list, TimeSpan pause, CancellationToken stop = default)
    {
        bool isFailing = false;
        while (!stop.IsCancellationRequested)
        {
            try
            {
                tell(await Task.Run(list, stop));
                isFailing = false;
            }
            catch (Exception e) when (e is not OperationCanceledException) // no list is not an empty list
            {
                if (!isFailing) log.Write("The bootloaders on USB were not listed: " + e.Message);
                isFailing = true;
            }

            await Task.Delay(pause, stop).ContinueWith(_ => { }, TaskScheduler.Default);
        }
    }

    private static string[] PresentDevices()
    {
        const int byEnumerator = 0x1, present = 0x100, tooSmall = 0x1A, noSuchDevice = 0x0D, noSuchValue = 0x25;
        string filter = $@"USB\VID_{Vendor:X4}&PID_{Product:X4}";
        while (true)
        {
            int error = CM_Get_Device_ID_List_SizeW(out int length, filter, byEnumerator | present);
            if (error is noSuchDevice or noSuchValue) return [];
            if (error != 0) throw new IOException("CM_Get_Device_ID_List_Size: " + error);
            var ids = new char[Math.Max(length, 1)];
            error = CM_Get_Device_ID_ListW(filter, ids, ids.Length, byEnumerator | present);
            if (error == tooSmall) continue; // one more was plugged in meanwhile
            if (error is noSuchDevice or noSuchValue) return [];
            if (error != 0) throw new IOException("CM_Get_Device_ID_List: " + error);
            return new string(ids).Split('\0', StringSplitOptions.RemoveEmptyEntries);
        }
    }

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int CM_Get_Device_ID_List_SizeW(out int length, string filter, int flags);

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int CM_Get_Device_ID_ListW(string filter, [Out] char[] ids, int length, int flags);
}
