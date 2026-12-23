// SPDX-License-Identifier: MIT

using System.Text;

namespace UpBox.Protocol;

/// <summary>Whether a firmware file may be written to a box.</summary>
/// <param name="Problem">Why the file is refused, as a sentence for the user. Null if it fits.</param>
/// <param name="Model">The model the file is made for, null if the check did not get that far.</param>
public sealed record FirmwareCheck(string? Problem, string? Model)
{
    public bool Fits => Problem == null;
}

/// <summary>The check of a firmware <c>.bin</c> before the box is touched (PROTOCOL section 10).</summary>
/// <remarks>
/// The marker names the model only: not the version, and not whether the file is for the STM32G0B1 or the STM32G0B0.
/// </remarks>
public static class FirmwareFile
{
    /// <summary>The flash of the box. A longer file needs no check, so it need not be read either.</summary>
    public const int MaxSize = 256 * 1024;

    private const uint FlashStart = 0x08000000;
    private const uint RamStart = 0x20000000, RamEnd = RamStart + 144 * 1024;

    // The start-up code is 56 bytes, then come its addresses.
    private const int StartUpSize = 128;

    private static readonly byte[] MarkerPrefix = Encoding.ASCII.GetBytes("UPBOX-IMG:");

    /// <param name="file">The content of the file.</param>
    /// <param name="boxModel">
    /// <see cref="BoxIdentity.Model"/> of the box. Null if the box is already in its bootloader and cannot be asked:
    /// tell the user then that only <see cref="FirmwareCheck.Model"/> says what the file is for.
    /// </param>
    public static FirmwareCheck Check(byte[] file, string? boxModel)
    {
        const string cut = "The firmware file is not complete. Download it again.";
        const string foreign = "This is not a firmware file for an UpBox.";

        if (file.Length == 0) return new("The firmware file is empty. Download it again.", null);
        if (file.Length > MaxSize) return new("The file is too big for an UpBox: firmware has at most 256 KB.", null);
        if (file.Length < 8) return new(foreign, null);

        // The first two words: where the stack starts (it grows down) and where the program starts (odd: Thumb code).
        uint stack = Word(file, 0), reset = Word(file, 4);
        if (stack <= RamStart || stack > RamEnd || stack % 8 != 0) return new(foreign, null);
        if (reset % 2 == 0 || reset < FlashStart + 8 || reset >= FlashStart + MaxSize) return new(foreign, null);

        int start = (int)(reset - 1 - FlashStart);
        if (start + StartUpSize > file.Length) return new(cut, null);
        int? end = End(file, start);
        if (end > file.Length) return new(cut, null);

        string? model = Model(file);
        if (model == null) return new(foreign, null);
        if (boxModel != null && model != boxModel)
            return new("This firmware is for the model " + model + ", but the box is a " + boxModel + ".", model);
        if (end == null) return new("This program cannot tell whether the firmware file is complete. Update the program.", model);
        return new(null, model);
    }

    /// <summary>
    /// Where the image ends. The marker is not near the end, so it does not show that the last part is missing. But the
    /// start-up code (Reset_Handler of ST) copies the initial values of the variables from the end of the image to RAM,
    /// and keeps three addresses for that in a row: RAM from, RAM to, flash from.
    /// </summary>
    private static int? End(byte[] file, int start)
    {
        for (int i = (start + 3) & ~3; i + 12 <= start + StartUpSize; i += 4)
        {
            uint from = Word(file, i), to = Word(file, i + 4), values = Word(file, i + 8);
            if (from >= RamStart && from <= to && to <= RamEnd && values >= FlashStart && values < FlashStart + MaxSize)
                return (int)(values - FlashStart + (to - from));
        }

        return null;
    }

    /// <summary>The model in the first complete <c>UPBOX-IMG:&lt;model&gt;;</c>, null if there is none.</summary>
    private static string? Model(byte[] file)
    {
        for (int at = 0; (at = Array.IndexOf(file, MarkerPrefix[0], at)) >= 0; at++)
        {
            int k = 0;
            while (k < MarkerPrefix.Length && at + k < file.Length && file[at + k] == MarkerPrefix[k]) k++;
            if (k < MarkerPrefix.Length) continue;

            int from = at + k, to = from;
            while (to < file.Length && file[to] is >= (byte)'A' and <= (byte)'Z' or >= (byte)'a' and <= (byte)'z' or >= (byte)'0' and <= (byte)'9' or (byte)'-' or (byte)'_') to++;
            if (to > from && to < file.Length && file[to] == ';') return Encoding.ASCII.GetString(file, from, to - from);
        }

        return null;
    }

    private static uint Word(byte[] file, int at) => (uint)(file[at] | file[at + 1] << 8 | file[at + 2] << 16 | file[at + 3] << 24);
}
