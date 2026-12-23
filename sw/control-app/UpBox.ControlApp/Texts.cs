// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// Every text of the app, in one place (#314). Sentences about a connection or a refused command come from
/// UpBox.Protocol, so that all Host programs say the same.
/// </summary>
public static class Texts
{
    public const string AppName = "UpBox Control App";
    public const string UnnamedBox = "UpBox";
    public const string Simulator = "Simulator";
    public const string Theme = "Theme";
    public const string Dismiss = "Dismiss";

    // boxes page
    public const string BoxesPage = "Boxes";
    public const string NoBoxes = "No UpBox found. Connect it to this computer with its USB cable. It appears here by itself.";
    public const string Connect = "Connect";
    public const string Disconnect = "Disconnect";
    public const string NotPluggedIn = "not plugged in";

    // connection
    public const string NoBoxChosen = "Not connected";
    public const string Connecting = "Connecting.";
    public const string Lost = "Connection lost. Waiting for the box to come back.";
    public const string PowerOn = "12 V on";
    public const string PowerOff = "No 12 V";
    public const string PowerUnknown = "12 V not known (safe mode)";

    // Stop all motion
    public const string StopAll = "Stop all motion";
    public const string StopSending = "Stopping all motion.";
    public const string StopAccepted = "The box accepted the stop. Everything that moves comes to a halt.";
    public const string StopNotInFirmware = "Nothing was stopped. The firmware of this box does not have the stop command yet.";

    // command line
    public const string BoxAndAddress = "Use either --box or --address, not both.";
    private const string OptionList = "The options are --box <serial>, --address tcp://<host>:<port> and --page <name>.";

    public static string ConnectedOn(string? address) => "Connected on " + address;

    public static string Serial(string serial) => "Serial number " + serial;

    public static string Firmware(BoxIdentity box) => "Firmware " + box.Firmware + ", model " + box.Model;

    public static string StopFailed(string why) =>
        "The stop is not confirmed. " + why + " If something still moves, switch off the 12 V supply.";

    public static string UnknownOption(string option) => "Unknown option " + option + ". " + OptionList;

    public static string OptionWithoutValue(string option) => "The option " + option + " needs a value. " + OptionList;

    public static string BadAddress(string address) => address + " is not a simulator address. It looks like tcp://127.0.0.1:8732.";

    public static string UnknownPage(string page, IEnumerable<string> pages) =>
        "There is no page \"" + page + "\". The pages are: " + string.Join(", ", pages) + ".";
}
