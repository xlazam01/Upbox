// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.IO.Ports;
using System.Runtime.InteropServices;

namespace UpBox.Protocol;

/// <summary>A serial port with its final settings, because the box locks when they change (PROTOCOL section 2).</summary>
internal sealed class SerialLink(string port) : ILink
{
    private const int LinuxBusy = 16; // EBUSY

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
        var waited = Stopwatch.StartNew();
        try
        {
            // Polling: the events and blocking reads of SerialPort do not notice an unplugging on every system.
            while (s.BytesToRead == 0)
            {
                if (waited.ElapsedMilliseconds >= timeoutMs) return 0;
                Thread.Sleep(2);
            }

            return s.Read(buffer, 0, buffer.Length);
        }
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

    private LinkException Broken(Exception e) =>
        new(LinkFault.Broken, "The connection on " + port + " is lost: " + e.Message, e);

    private LinkException CannotOpen(Exception e)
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
            _ => new(LinkFault.Broken, port + " cannot be opened: " + e.Message, e),
        };
    }

    /// <summary>Windows reports only "access denied". Linux wraps the reason in the same exception type.</summary>
    internal static LinkFault FaultOf(Exception e, bool windows) => e switch
    {
        UnauthorizedAccessException when windows => LinkFault.InUse,
        UnauthorizedAccessException { InnerException: UnauthorizedAccessException } => LinkFault.NoPermission,
        UnauthorizedAccessException { InnerException: { } inner } => FaultOf(inner, windows),
        FileNotFoundException or DirectoryNotFoundException => LinkFault.NotFound,
        IOException when windows && e.HResult == PlainIoError => LinkFault.NotFound,
        IOException when !windows && e.HResult == LinuxBusy => LinkFault.InUse,
        _ => LinkFault.Broken,
    };
}
