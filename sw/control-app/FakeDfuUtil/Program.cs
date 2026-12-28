// SPDX-License-Identifier: GPL-3.0-or-later

using System.Security.Cryptography;

// Prints what dfu-util 0.11 prints. The last digit of the serial number chooses what happens.
if (args is ["-l"])
{
    string? fault = Environment.GetEnvironmentVariable("FAKE_DFU_UTIL");
    if (fault == "mute") return 0;
    if (fault == "other")
    {
        Console.Write("Some other program 0.11\n");
        return 0;
    }

    Console.Write("dfu-util 0.11\n\n");
    if (fault == "hangs") Thread.Sleep(Timeout.Infinite);
    if (fault == "none") return 74; // no device, and an error for it
    foreach (string error in (Environment.GetEnvironmentVariable("FAKE_DFU_ERROR") ?? "NOT_SUPPORTED").Split(','))
        Console.Error.Write("dfu-util: Cannot open DFU device 0483:df11 found on devnum 7 (LIBUSB_ERROR_" + error + ")\n");
    Console.Write("Found Runtime: [0a12:0001] ver=0100, devnum=2, cfg=1, intf=0, path=\"1-2\", alt=0, name=\"UNKNOWN\", serial=\"51AB00000019\"\n");
    foreach (string serial in new[] { "51ab00000010", "51AB00000011" })
    {
        for (int alt = 1; alt >= 0; alt--)
            Console.Write("Found DFU: [0483:df11] ver=0200, devnum=9, cfg=1, intf=0, path=\"1-3\", alt=" + alt + ", name=\"@Internal Flash   /0x08000000/128*02Kg\", serial=\"" + serial + "\"\n");
    }

    return 0;
}

string Value(string option) => args[Array.IndexOf(args, option) + 1];

string file = Value("-D");
Console.Write("fake: " + string.Join(' ', args[..^1]) + " " + Path.GetFileName(file) + " " + Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(file))) + "\n"); // for the test
char kind = Value("-S")[^1];
if (kind == '3') // another program has it, on Linux
{
    Console.Write("dfu-util 0.11\n\nOpening DFU capable USB device...\nDevice ID 0483:df11\nClaiming USB DFU Interface...\n");
    Console.Error.Write("dfu-util: Cannot claim interface - LIBUSB_ERROR_BUSY\n");
    return 74;
}

if (kind == '4') // the same on Windows
{
    Console.Write("dfu-util 0.11\n\n");
    Console.Error.Write("dfu-util: Cannot open DFU device 0483:df11 found on devnum 7 (LIBUSB_ERROR_" + Environment.GetEnvironmentVariable("FAKE_DFU_ERROR") + ")\n");
    Console.Error.Write("dfu-util: No DFU capable USB device available\n");
    return 74;
}

void Bar(string label, int percent) => Console.Write("\r" + label + "\t[" + new string('=', percent / 4).PadRight(25) + "] " + percent.ToString().PadLeft(3) + "%" + (percent * 100).ToString().PadLeft(13) + " bytes");

Console.Write("dfu-util 0.11\n\nDownloading element to address = 0x08000000, size = 10000\n");
foreach (string label in new[] { "Erase   ", "Download" })
{
    for (int percent = 0; percent <= 100; percent += 25)
    {
        Bar(label, percent);
        if (label == "Download" && percent == 50)
        {
            if (kind == '1') // the cable was pulled
            {
                Console.Error.Write("\ndfu-util: Error during download get_status (LIBUSB_ERROR_NO_DEVICE)\n");
                return 74;
            }

            if (kind == '2') Thread.Sleep(Timeout.Infinite);
        }
    }

    Console.Write("\n" + label.Trim() + "    done.\n");
}

Console.Write("File downloaded successfully\n");
if (!Value("-s").EndsWith(":leave")) return 74; // the real one gives 0 here, but the app must not look at it
Console.Write("Submitting leave request...\n");
Console.Error.Write("dfu-util: Error during download get_status\n"); // the chip has restarted
return 74;
