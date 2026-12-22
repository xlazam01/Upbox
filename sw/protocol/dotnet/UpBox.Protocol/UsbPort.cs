// SPDX-License-Identifier: MIT

using System.Globalization;
using System.Runtime.InteropServices;

namespace UpBox.Protocol;

/// <summary>A serial port of a USB device that is plugged in now. Listing ports never opens one.</summary>
/// <param name="Name">What to open: <c>COM5</c> or <c>/dev/ttyACM0</c>. It can change with every plugging.</param>
/// <param name="Serial">The serial number of the device, or null if it has none. An UpBox answers <c>:32#</c> with the same one.</param>
public sealed record UsbPort(string Name, int VendorId, int ProductId, string? Serial)
{
    /// <summary>pid.codes, and its test PID until UpBox has its own (PROTOCOL section 1).</summary>
    public const int UpBoxVendorId = 0x1209, UpBoxProductId = 0x0001;

    /// <summary>
    /// Only such a port may be opened (HS-01). OpenWheel and AstroUniBoard share the test PID, so identify decides.
    /// </summary>
    public bool MayBeUpBox => VendorId == UpBoxVendorId && ProductId == UpBoxProductId;

    /// <summary>All serial ports on USB, in no particular order. Needs no administrator rights.</summary>
    /// <exception cref="IOException">The system did not give the list. That does not mean there are no ports.</exception>
    public static IReadOnlyList<UsbPort> List() =>
        RuntimeInformation.IsOSPlatform(OSPlatform.Windows) ? WindowsUsb.List()
        : RuntimeInformation.IsOSPlatform(OSPlatform.Linux) ? LinuxUsb.List("/sys/bus/usb/devices")
        : throw new PlatformNotSupportedException("UpBox is supported on Windows and Linux.");

    internal static bool TryParseId(string text, out int id) =>
        int.TryParse(text, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out id);
}
