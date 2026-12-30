// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// Every text of the app, in one place (#314); those of the settings are in <see cref="SettingTexts"/>, those of the status page in <see cref="StatusTexts"/>, those of the log page and the report in <see cref="ReportTexts"/>, those of the Rig Profiles in <see cref="ProfileTexts"/>, those of the firmware update in <see cref="UpdateTexts"/>, those of the page Dew and sensors in <see cref="DewTexts"/>, those of the page Power in <see cref="PowerTexts"/>. Sentences about a connection or a refused command come from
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

    // settings pages
    public const string Advanced = "Advanced";
    public const string AdvancedTip = "Shows also the console, and settings that most users never need.";
    public const string SettingsPage = "Settings";
    public const string BoxSettingsPage = "Box Settings";
    public const string SettingsIntroduction = "These settings describe your rig. They belong to its Rig Profile.";
    public const string BoxSettingsIntroduction = "These settings describe this box. They stay with it when you load a Rig Profile.";
    public const string SettingsNeedABox = "The settings are in the box. Connect to it on the page Boxes.";
    public const string ReadingSettings = "Reading the settings.";
    public const string SettingsKeepChanging = "The box has restarted again and again, or its settings keep changing.";
    public const string GreyIsOld = "Values in grey are from before and may have changed.";
    public const string SettingsAreOld = "There is no connection to the box. These are the last values that were read.";
    public const string ReadAgain = "Read again";
    public const string SettingColumn = "Setting";
    public const string InBoxColumn = "In the box";
    public const string NewValueColumn = "New value";
    public const string RangeColumn = "Unit and range";
    public const string UnknownSetting = "This version of the app does not know this setting.";
    public const string Discard = "Discard";
    public const string SaveToBox = "Save to box";
    public const string Saved = "Saved in the box.";
    public const string NotSaved = "not saved";
    public const string NotAccepted = "not accepted";
    public const string SettingsNotSaved = "Settings not saved";
    public const string LostAtPowerOff = "The box has changed settings that are not saved. They work now, but they are lost at power-off until you save.";
    public const string NotANumber = "This is not a number.";

    // console page
    public const string ConsolePage = "Console";
    public const string ConsoleHint = "Type a command such as :33# or only 33. The arrow keys up and down bring back earlier ones.";
    public const string Command = "Command";
    public const string Send = "Send";
    public const string SendAnyway = "Send anyway";
    public const string Cancel = "Cancel";
    public const string ShowPolling = "Show polling";
    public const string ShowPollingTip = "Shows also what the app asks the box again and again.";
    public const string TrafficList = "Commands and answers";
    public const string NoTraffic = "Nothing was sent yet.";
    public const string NoLineSelected = "Select a line to see its answer in words.";
    public const string UnknownCommand = "Unknown command";
    public const string NoAnswer = "no answer";
    public const string NotUnderstood = "Not understood";

    // connection
    public const string NoBoxChosen = "Not connected";
    public const string Connecting = "Connecting.";
    public const string Lost = "Connection lost. Waiting for the box to come back.";
    public const string PowerOn = "12 V on";
    public const string PowerOff = "No 12 V";
    public const string PowerUnknown = "12 V not known (safe mode)";

    // other programs, through the ASCOM driver
    public const string SharedChange = "Another program, for example NINA, is connected to the box too. Changed settings work for it at once as well.";
    public const string ProtectionChange = "You change the protection of a Power Output. This moves the later switches in NINA's list, also the dew heaters. " +
        "A stored 'Dew 1 = 40' in a NINA sequence can then go to Dew Channel 2 or to another output. Check your sequences before you run them.";
    public const string SharedBox = "Another program, for example NINA, is connected to the box too.";
    public const string NoLoadByHand = "Not sent. A Rig Profile cannot be loaded command by command through the ASCOM driver, because settings of other programs would get lost in the load. Use Load into box on the page Rig Profiles.";
    public const string ApplyAnyway = "Apply anyway";
    public const string DisconnectOthers = "A firmware update needs the box for itself. Disconnect it in all other programs, for example in NINA, then try again.";
    public const string CloseSetup = "A firmware update needs the box for itself. Close the setup dialog of the UpBox ASCOM Driver, then try again.";

    /// <summary>
    /// What to know before settings go to the box. Empty for nothing. The protection of an output counts also while no
    /// other program is connected, because it decides which switches the ASCOM driver has.
    /// </summary>
    public static string BeforeChange(IEnumerable<string> keys, bool isShared) => string.Join(" ",
        new[] { keys.Any(k => k is "po.1.protect" or "po.2.protect" or "po.3.protect") ? ProtectionChange : "", isShared ? SharedChange : "" }.Where(s => s != ""));

    // Stop all motion
    public const string StopAll = "Stop all motion";
    public const string StopSending = "Stopping all motion.";
    public const string StopAccepted = "The box accepted the stop. Everything that moves comes to a halt.";
    public const string StopNotInFirmware = "Nothing was stopped. The firmware of this box does not have the stop command yet.";

    // command line
    public const string BoxAndAddress = "Use either --box or --address, not both.";
    private const string OptionList = "The options are --box <serial>, --address tcp://<host>:<port>, --page <name> and --dfu-util <path>.";

    public static string ConnectedOn(string? address, DriverUse? driver = null) => "Connected on " + address +
        (driver == null ? "" : " through the ASCOM driver" + (driver.OtherDevices > 0 ? ", which another program uses too" : ""));

    public static string DriverDoesNotStart(int error) =>
        "The UpBox ASCOM Driver does not start (" + error.ToString("X8", CultureInfo.InvariantCulture) + "). Repair its installation, or remove it to use the box over USB directly.";

    public static string NotDirectly(string why) => ("Nothing was sent, because the box could not be opened over USB. " + why).TrimEnd();

    public static string CommandHint(CommandInfo command) =>
        ":" + command.Number + "  " + command.Name + ". " + (command.Parameters == "" ? "No parameters." : "Parameters: " + command.Parameters);

    public static string AnsweredIn(int milliseconds, bool isAnswer) => (isAnswer ? "Answered in " : "Waited ") + milliseconds + " ms";

    public static string Risk(CommandRisk risk) => risk switch
    {
        CommandRisk.Reboot => "The box restarts and the connection is lost for a moment. Settings that are not saved are lost.",
        CommandRisk.Bootloader => "The box stops working and waits for a firmware update. The Host Output stays on, every other output goes off. " +
            "Settings that are not saved are lost.",
        _ => "This switches a Power Output off even if it is protected. It stays off through a restart, until it is switched on or the next power-on. " +
            "If this computer or its USB hub is powered by that output, the connection to the box is lost.",
    };

    public static string PageNeedsAdvanced(string page) => "The page " + page + " is shown only with " + Advanced + ".";

    public static string Serial(string serial) => "Serial number " + serial;

    public static string Firmware(BoxIdentity box) => "Firmware " + box.Firmware + ", model " + box.Model;

    public static string CannotRead(string why) => "The settings could not be read. " + why;

    public static string ReadingSettingsAt(int done, int count) => "Reading the settings: " + done + " of " + count;

    public static string Changed(int count) => count.ToString(CultureInfo.InvariantCulture) + " changed";

    public static string Apply(int count) => count switch { 0 => "Apply", 1 => "Apply 1 change", _ => "Apply " + count + " changes" };

    /// <param name="hidden">Those among them that only <see cref="Advanced"/> shows.</param>
    public static string Pending(int count, int hidden) => count == 0 ? "" :
        (count == 1 ? "1 change is not applied yet." : count + " changes are not applied yet.") +
        (hidden == 0 ? "" : " " + hidden + " of them can be seen only with " + Advanced + ".");

    public static string Applied(int applied, int refused, string problem) => string.Join(" ", new[]
    {
        applied switch { 0 => "", 1 => "1 change works now.", _ => applied + " changes work now." },
        problem != "" ? "The rest was not sent. " + problem
            : refused switch { 0 => "", 1 => "1 value was not accepted. The reason is at its field.", _ => refused + " values were not accepted. The reasons are at their fields." },
    }.Where(s => s != ""));

    public static string SaveFailed(string why) => "The settings are not saved. " + why;

    public static string SettingRange(string unit, string min, string max, bool isText, string standard, bool isChoice)
    {
        if (isText) return max == "" ? "" : "up to " + max + " characters";
        string range = isChoice || (min == "" && max == "") ? "" : min == "" ? "up to " + max : max == "" ? "from " + min : min + " to " + max;
        return string.Join(", ", new[] { unit, range, standard == "" ? "" : "default " + standard }.Where(s => s != ""));
    }

    public static string WrongLength(int? min, int? max) =>
        min is > 0 ? "Use " + min + " to " + max + " characters." : "Too long. Use at most " + max + " characters.";

    public static string OutOfRange(string min, string max) =>
        max == "" ? "The value must be at least " + min + "." : min == "" ? "The value must be at most " + max + "." : "The value must be from " + min + " to " + max + ".";

    public static string TooManyDecimals(int decimals) => decimals switch
    {
        0 => "Use a whole number.",
        1 => "Use at most 1 decimal.",
        _ => "Use at most " + decimals + " decimals.",
    };

    /// <param name="group">Where the other setting is, null if it is in the same place.</param>
    public static string ConflictWith(string other, string value, string? group, bool isHidden) =>
        "This does not fit \"" + other + "\"" + (group == null ? "" : " of " + group) + ", which is " + value + " in the box. Change that one first." +
        (isHidden ? " It can be seen only with " + Advanced + "." : "");

    public static string InTheWayOf(string other) => "This does not fit the new value of \"" + other + "\".";

    public static string StopFailed(string why) =>
        "The stop is not confirmed. " + why + " If something still moves, switch off the 12 V supply.";

    public static string UnknownOption(string option) => "Unknown option " + option + ". " + OptionList;

    public static string OptionWithoutValue(string option) => "The option " + option + " needs a value. " + OptionList;

    public static string BadAddress(string address) => address + " is not a simulator address. It looks like tcp://127.0.0.1:8732.";

    public static string UnknownPage(string page, IEnumerable<string> pages) =>
        "There is no page \"" + page + "\". The pages are: " + string.Join(", ", pages) + ".";
}
