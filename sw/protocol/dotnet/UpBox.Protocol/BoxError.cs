// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>The error codes of the box (PROTOCOL section 8) as sentences that say what to do (HS-10).</summary>
public static class BoxError
{
    public const int NotAccepted = 7;
    public const int Busy = 8;
    public const int UnknownCommand = 10;
    public const int NoSensor = 14;
    public const int NotIdentified = 16;
    public const int Protected = 18;
    public const int NotAvailable = 19;
    public const int LatchedFault = 21;

    private static readonly Dictionary<int, string> Texts = new()
    {
        [1] = "Home switch not found. Check the switch and its cable, the homing direction and the travel.",
        [2] = "The movement did not finish in time. Check that nothing blocks it, and its speed.",
        [4] = "The memory of the box failed. If a save failed, save again. Otherwise restart the box before you save anything. After the next start, compare the motor positions with the motors. If the error comes back, the box needs repair.",
        [5] = "The motor driver does not answer, is too hot or has a short circuit. Check the motor and its cable, and let the box cool down.",
        [7] = "Value not accepted. Check that it is within its limits.",
        [8] = "The box is busy. Wait until the movement ends, or halt it.",
        [9] = "The cover is not set up. Teach its open and closed positions.",
        [10] = "This firmware does not know the command. Update the firmware.",
        [11] = "The box did not understand the command. Check its format and length.",
        [12] = "Not possible with this setup. Homing needs a home switch in the settings.",
        [13] = "The motor stalled. Remove what blocks it, then home it or set its position.",
        [14] = "No valid sensor reading. Check that the sensor is plugged in.",
        [16] = "The box has restarted and did not carry out the command. Try again.",
        [17] = "Position not trusted. Home the motor or set its position.",
        [18] = "This output is protected. Switch it off in the Control App.",
        [19] = "Not available now. Check the 12 V supply, the Extension Module, and whether the box is in safe mode.",
        [20] = "The box refused the profile. Correct the setting it names.",
        [21] = "Switched off by a fault. Remove the cause, then clear the fault.",
        [22] = "The value conflicts with another setting. Change that one first.",
        [23] = "The movement would heat the box too much. Make it shorter, or lower the motor current.",
    };

    public static IEnumerable<int> Codes => Texts.Keys;

    /// <summary>For an answer that this library cannot read.</summary>
    public static string NotUnderstood(string answer) => "The box gave an answer that this program does not understand: " + answer;

    public static string Describe(int code) =>
        Texts.TryGetValue(code, out string? text) ? text : "The box reports error " + code + ", which this program does not know. Update the program.";
}
