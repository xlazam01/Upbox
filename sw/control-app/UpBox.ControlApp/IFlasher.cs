// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.ControlApp;

/// <summary>Writes firmware to boxes that are in their USB bootloader.</summary>
public interface IFlasher
{
    /// <summary>The bootloaders on USB. It opens each of them for a moment.</summary>
    /// <exception cref="FlasherException">The program that does it cannot be used.</exception>
    Task<Bootloaders> ListAsync();

    /// <summary>Writes the firmware to this bootloader and no other, and starts it.</summary>
    /// <param name="serial">As <see cref="ListAsync"/> gave it.</param>
    /// <param name="progress">Percent. Raised on any thread.</param>
    /// <returns>Whether the firmware was written completely. That it runs is not known yet.</returns>
    /// <exception cref="FlasherException">The program that does it or the bootloader cannot be used. Nothing was written.</exception>
    Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress);

    /// <summary>Keeps every other window of the app from writing until it is disposed. Null while another one does.</summary>
    IDisposable? Reserve();
}

/// <param name="Serials">Of those that can be written to now.</param>
/// <param name="Problems">Why others cannot, each reason once, as sentences for the user. dfu-util does not say which device it means.</param>
/// <param name="Present">Those that were plugged in all the time, also if they cannot be written to. Null if the system did not tell.</param>
public sealed record Bootloaders(IReadOnlyList<string> Serials, IReadOnlyList<string> Problems, IReadOnlyList<string>? Present = null);

/// <param name="message">A sentence for the user.</param>
public sealed class FlasherException(string message, Exception? inner = null) : Exception(message, inner);
