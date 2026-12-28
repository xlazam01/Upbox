// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.IO.Ports;
using System.Runtime.InteropServices;

namespace UpBox.Protocol;

/// <summary>A serial port with its final settings, because the box locks when they change (PROTOCOL section 2).</summary>
internal sealed class SerialLink(string port) : ILink
{
    // .NET Framework gives a missing port no error number; every other failure to open has one.
    private const int PlainIoError = unchecked((int)0x80131620);

    private SerialPort? serial;

    public string Name => port;

    public void Open()
    {
        var s = new SerialPort(port, 115200, Parity.None, 8, StopBits.One)
        {
            DtrEnable = false,
            RtsEnable = false,
            ReadTimeout = 100,
            WriteTimeout = 500,
        };
        try
        {
            s.Open();
        }
        catch (Exception e)
        {
            s.Dispose();
            throw CannotOpen(e);
        }

        // On .NET Framework the finalizer of this stream throws, and ends the process, after an unplugging.
        GC.SuppressFinalize(s.BaseStream);
        serial = s;
    }

    public void Write(byte[] data)
    {
        SerialPort s = Opened();
        try { s.Write(data, 0, data.Length); }
        catch (Exception e) { throw Broken(e); }
    }

    public int Read(byte[] buffer, int timeoutMs)
    {
        SerialPort s = Opened();
        try { return PortWait.ForData(() => s.BytesToRead, timeoutMs) ? s.Read(buffer, 0, buffer.Length) : 0; }
        catch (Exception e)
        {
            throw Broken(e);
        }
    }

    public void Dispose()
    {
        serial?.Dispose();
        serial = null;
    }

    private SerialPort Opened() => serial ?? throw new LinkException(LinkFault.Broken, port + " is not open.");

    // No text of the system in the messages: .NET Framework has it in the language of Windows. It is in the inner exception.
    internal LinkException Broken(Exception e) =>
        new(LinkFault.Broken, "The connection on " + port + " is lost.", e);

    internal LinkException CannotOpen(Exception e)
    {
        bool windows = RuntimeInformation.IsOSPlatform(OSPlatform.Windows);
        return FaultOf(e, windows) switch
        {
            LinkFault.InUse => new(LinkFault.InUse, port + " is used by another program. Close it there first: " + (windows
                ? "the UpBox ASCOM Driver (NINA, Polaris), the UpBox Control App or a serial terminal."
                : "the UpBox INDI Driver (Ekos), the UpBox Control App or a serial terminal."), e),
            LinkFault.NoPermission => new(LinkFault.NoPermission, "No permission to open " + port +
                ". Add your user to the group that owns it, usually \"dialout\", and log in again.", e),
            LinkFault.NotFound => new(LinkFault.NotFound, port + " does not exist. Is the box plugged in?", e),
            _ => new(LinkFault.Broken, port + " cannot be opened (error 0x" + e.HResult.ToString("X8") + ").", e),
        };
    }

    /// <summary>
    /// Windows reports only "access denied" for a used port. On Linux .NET throws the same exception for every reason,
    /// with the error number of the system in the inner one.
    /// </summary>
    internal static LinkFault FaultOf(Exception e, bool windows) => e switch
    {
        UnauthorizedAccessException when windows => LinkFault.InUse,
        UnauthorizedAccessException { InnerException.HResult: var errno } => errno switch
        {
            1 or 13 => LinkFault.NoPermission,  // EPERM, EACCES
            2 or 6 or 19 => LinkFault.NotFound, // ENOENT, ENXIO, ENODEV
            16 => LinkFault.InUse,              // EBUSY
            _ => LinkFault.Broken,
        },
        FileNotFoundException => LinkFault.NotFound,
        IOException when windows && e.HResult == PlainIoError => LinkFault.NotFound,
        _ => LinkFault.Broken,
    };
}

/// <summary>How long to wait before the next look at a port.</summary>
internal static class PortWait
{
    /// <summary>
    /// Polls, because the events and blocking reads of SerialPort do not notice an unplugging on every system. The box
    /// answers most commands within 1 ms, but the shortest sleep of Windows is about 15 ms. So it looks without a sleep
    /// at first (#511: with it, every question took 18 ms), and then goes easy on the processor.
    /// </summary>
    internal static bool ForData(Func<int> available, int timeoutMs)
    {
        var waited = Stopwatch.StartNew();
        return ForData(available, timeoutMs, () => waited.ElapsedMilliseconds, () => Thread.Sleep(2));
    }

    internal static bool ForData(Func<int> available, int timeoutMs, Func<long> elapsedMs, Action sleep)
    {
        const int withoutSleepMs = 5;
        while (available() == 0)
        {
            long now = elapsedMs();
            if (now >= timeoutMs) return false;
            if (now >= withoutSleepMs) sleep();
            else if (!Thread.Yield()) Thread.SpinWait(20);
        }

        return true;
    }
}
