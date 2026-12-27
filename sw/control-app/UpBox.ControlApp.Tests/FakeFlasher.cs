// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;

namespace UpBox.ControlApp.Tests;

/// <summary>Bootloaders without USB. No test may reach a real one, so a <see cref="Rig"/> has this one, too, when a test does not ask.</summary>
public sealed class FakeFlasher : IFlasher
{
    /// <summary>The serial numbers of the boxes that wait in their bootloader.</summary>
    public volatile Func<string[]> Waiting = () => [];

    /// <summary>Why one more cannot be written to.</summary>
    public volatile string? Problem;

    /// <summary>What the system lists. Null if it does not tell.</summary>
    public volatile string[]? Present;

    /// <summary>Another window of the app writes.</summary>
    public volatile bool IsReservedElsewhere;

    private int reserved, looks;

    /// <summary>How often the app has opened the bootloaders to list them.</summary>
    public int Looks => Volatile.Read(ref looks);

    /// <summary>This window writes.</summary>
    public bool IsReserved => Volatile.Read(ref reserved) > 0;

    /// <summary>What happens while the firmware is written, and whether it is written completely.</summary>
    public Func<string, IProgress<int>, Task<bool>> Write { get; set; } = (_, _) => throw new InvalidOperationException("nothing may be written in this test");

    public ConcurrentQueue<(string Serial, byte[] Firmware)> Written { get; } = new();

    public Task<Bootloaders> ListAsync()
    {
        Interlocked.Increment(ref looks);
        return Task.FromResult(new Bootloaders(Waiting(), Problem == null ? [] : [Problem], Present));
    }

    public IDisposable? Reserve()
    {
        if (IsReservedElsewhere) return null;
        Assert.Equal(1, Interlocked.Increment(ref reserved));
        return new Reservation(this);
    }

    private sealed class Reservation(FakeFlasher of) : IDisposable
    {
        private int isDisposed;

        public void Dispose()
        {
            if (Interlocked.Exchange(ref isDisposed, 1) == 0) Interlocked.Decrement(ref of.reserved);
        }
    }

    public Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress)
    {
        Written.Enqueue((serial, firmware));
        return Write(serial, progress);
    }
}
