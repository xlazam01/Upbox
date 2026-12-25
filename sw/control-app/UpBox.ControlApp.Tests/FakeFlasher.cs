// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;

namespace UpBox.ControlApp.Tests;

/// <summary>Bootloaders without USB. No test may reach a real one, so a <see cref="Rig"/> has this one, too, when a test does not ask.</summary>
public sealed class FakeFlasher : IFlasher
{
    /// <summary>The serial numbers of the boxes that wait in their bootloader.</summary>
    public volatile Func<string[]> Waiting = () => [];

    /// <summary>What happens while the firmware is written, and whether it is written completely.</summary>
    public Func<string, IProgress<int>, Task<bool>> Write { get; set; } = (_, _) => throw new InvalidOperationException("nothing may be written in this test");

    public ConcurrentQueue<(string Serial, byte[] Firmware)> Written { get; } = new();

    public Task<IReadOnlyList<string>> ListAsync() => Task.FromResult<IReadOnlyList<string>>(Waiting());

    public Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress)
    {
        Written.Enqueue((serial, firmware));
        return Write(serial, progress);
    }
}
