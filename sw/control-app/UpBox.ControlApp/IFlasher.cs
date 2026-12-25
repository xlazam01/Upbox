// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.ControlApp;

/// <summary>Writes firmware to boxes that are in their USB bootloader.</summary>
public interface IFlasher
{
    /// <summary>The serial numbers of the bootloaders that can be written to now.</summary>
    /// <exception cref="FlasherException">The program that does it cannot be used.</exception>
    Task<IReadOnlyList<string>> ListAsync();

    /// <summary>Writes the firmware to this bootloader and no other, and starts it.</summary>
    /// <param name="serial">As <see cref="ListAsync"/> gave it.</param>
    /// <param name="progress">Percent. Raised on any thread.</param>
    /// <returns>Whether the firmware was written completely. That it runs is not known yet.</returns>
    /// <exception cref="FlasherException">The program that does it cannot be used. Nothing was written.</exception>
    Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress);
}

/// <param name="message">A sentence for the user.</param>
public sealed class FlasherException(string message, Exception? inner = null) : Exception(message, inner);
