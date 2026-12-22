// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>
/// Reads sysfs. A device directory holds <c>idVendor</c>, <c>idProduct</c> and <c>serial</c>, and one directory per
/// interface. The port is <c>tty/ttyACM0</c> in that of a CDC device and <c>ttyUSB0</c> in that of an adapter chip.
/// </summary>
internal static class LinuxUsb
{
    public static IReadOnlyList<UsbPort> List(string root)
    {
        var ports = new List<UsbPort>();
        if (!Directory.Exists(root)) return ports; // a system without USB
        foreach (string device in Directory.GetDirectories(root))
        {
            try
            {
                if (!UsbPort.TryParseId(Read(device, "idVendor"), out int vendor) ||
                    !UsbPort.TryParseId(Read(device, "idProduct"), out int product)) continue;
                string serial = Read(device, "serial");
                foreach (string part in Directory.GetDirectories(device))
                {
                    string tty = Path.Combine(part, "tty");
                    IEnumerable<string> found = Directory.GetDirectories(part, "ttyUSB*");
                    if (Directory.Exists(tty)) found = found.Concat(Directory.GetDirectories(tty));
                    ports.AddRange(found.Select(p => new UsbPort("/dev/" + Path.GetFileName(p), vendor, product, serial == "" ? null : serial)));
                }
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                // unplugged while we looked at it
            }
        }

        return ports;
    }

    private static string Read(string device, string name)
    {
        string file = Path.Combine(device, name);
        return File.Exists(file) ? File.ReadAllText(file).Trim() : "";
    }
}
