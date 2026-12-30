// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The texts of the page with the 12 V input and the Power Outputs. A part of <see cref="Texts"/> in a file of its own.</summary>
public static class PowerTexts
{
    public const string Page = "Power";

    // input
    public const string InputSection = "12 V input";
    public const string State = "State";
    public const string Voltage = "Voltage";
    public const string Current = "Current";
    public const string Power = "Power";
    public const string InputOn = "on";
    public const string InputNoPower = "No 12 V. Check the supply and its cable. If the voltage is far too high, the box also disconnects itself and shows 0 V.";
    public const string InputHeld = "Switched off because of the voltage. It comes on again by itself, at the latest when the voltage has been between 10.8 and 14.0 V for 5 s.";
    public const string InputInSafeMode = "In safe mode the box does not measure its input.";
    public const string InputNotInFirmware = "This firmware does not report its input.";
    public const string Release = "Release";
    public const string ReleaseHint = "Remove the cause first. Release switches the input on again. Outputs and dew heaters return to how they were. " +
        "What you had switched off, or what you switch off here before, stays off. An output with a fault stays off too, unless its retry switches it on again. " +
        "If the current is still too high, the box switches off again after about 2 s.";
    public const string NotReleased = "Not released. The box needs a measured voltage between 10.0 and 15.5 V. Check the 12 V supply.";
    public const string NoReleaseInSafeMode = "In safe mode the input cannot be released. Restart the box first, then release it.";

    // Power Outputs
    public const string OutputsSection = "Power Outputs";
    public const string On = "On";
    public const string Off = "Off";
    public const string Protected = "Protected";
    public const string ClearFault = "Clear fault";
    public const string NoPower = "No 12 V.";
    public const string StaysOff = "It stays off when 12 V is back.";
    public const string HiddenFault = "Switched off by a fault. The box tells the reason only with 12 V.";
    public const string Retries = "The box can switch it on again by itself, 30 s after the fault and at most three times. Clear fault ends this, and the output stays off.";

    // the question before Off
    public const string SwitchOff = "Switch off";
    public const string HostOutput = "the Host Output";
    public const string Dropped = "Nothing was sent, because the box may have restarted. Choose again.";

    private const string HostQuestion = "The computer on it loses power at once, without shutting down. If that is the computer with this app, the app ends too. " +
        "To switch the output on again you then need another computer, or you disconnect 12 V and USB from the box and connect them again.";
    private const string IsProtected = "It is protected.";
    private const string ProtectionNotKnown = "In safe mode the box does not know which outputs you have protected.";
    private const string OtherQuestion = "What is connected to it loses power at once. If the USB hub between this computer and the box is powered by it, " +
        "the connection to the box is lost, and the app cannot switch it on again.";
    private const string QuestionWithoutPower = "It has no 12 V now. It then stays off when 12 V is back.";

    public static string Volts(int? millivolts) => millivolts is { } mv ? Hundredths(mv) + " V" : DewTexts.NotMeasured;

    public static string Amperes(int? milliamperes) => milliamperes is { } ma ? Hundredths(ma) + " A" : DewTexts.NotMeasured;

    public static string Watts(int? millivolts, int? milliamperes) =>
        millivolts is { } mv && milliamperes is { } ma ? (mv / 1000.0 * (ma / 1000.0)).ToString("0.0", CultureInfo.InvariantCulture) + " W" : DewTexts.NotMeasured;

    /// <param name="trip">mA, null if the box does not tell.</param>
    public static string Latched(int? trip) => "Switched off by too much current" + (trip == null ? "." : ", at " + Amperes(trip) + ".");

    public static string LastLatch(int trip) => "Last switched off by too much current at " + Amperes(trip) + ".";

    public static string Limits(int warning, int trip) => "Warning above " + Amperes(warning) + ". Off above " + Amperes(trip) + " for 2 s.";

    public static string AboveWarning(int warning, int trip) =>
        "Above the warning level of " + Amperes(warning) + ". Above " + Amperes(trip) + " for 2 s the box switches its input off.";

    /// <summary>What is printed at the output on the box. Null for one that has no printed name.</summary>
    public static string? CodeOf(int output) => output switch { 1 => "H", 2 => "O1", 3 => "O2", _ => null };

    /// <summary>Where the output is, without the name that the user gave it.</summary>
    public static string PlaceOf(int output)
    {
        string title = SettingTexts.Group("po." + output.ToString(CultureInfo.InvariantCulture) + ".name").Title;
        return CodeOf(output) is { } code ? code + " on the box, " + title : title;
    }

    /// <param name="why">From <see cref="BoxText.DescribeFault"/>.</param>
    public static string Fault(string why) => char.ToUpperInvariant(why[0]) + why[1..] + ". Remove the cause, then clear the fault. The output stays off after that.";

    /// <param name="name">From the user, null for none.</param>
    /// <param name="isShared">Another program uses the box too.</param>
    public static string Question(int output, string? name, bool hasPower, bool isSafeMode, bool isShared)
    {
        string number = "Power Output " + output.ToString(CultureInfo.InvariantCulture), code = CodeOf(output) ?? number;
        string what = output == 1 ? HostOutput : name == null && CodeOf(output) == null ? number : (name ?? number) + " (" + code + ")";
        string why = !hasPower ? QuestionWithoutPower
            : output == 1 ? HostQuestion
            : (isSafeMode ? ProtectionNotKnown : IsProtected) + " " + OtherQuestion;
        return "Switch off " + what + "? " + why + (hasPower && isShared ? " " + Texts.SharedBox : "");
    }

    private static string Hundredths(int thousandths) => (thousandths / 1000.0).ToString("0.00", CultureInfo.InvariantCulture);
}
