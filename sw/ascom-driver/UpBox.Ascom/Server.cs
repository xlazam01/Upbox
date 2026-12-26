// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from Server.cs of the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard,
// which follows the LocalServer template of the ASCOM Platform.

using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security;
using System.Windows.Forms;
using ASCOM.DeviceInterface;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The COM LocalServer. Windows starts it for the first program that wants the box, all programs share it, and it ends
/// by itself after the last one has left (ADR 0016).
/// </summary>
internal static class Server
{
    private const int LocalServerContext = 4, MultipleUse = 1, Suspended = 4;
    private const int IdleMs = 4000;

    private static int uses; // objects in the hands of clients, and server locks

    /// <summary>Whether this process is the server, not a unit test.</summary>
    public static bool IsRunning { get; private set; }

    public static void ObjectCreated() => Interlocked.Increment(ref uses);

    public static void ObjectGone() => Interlocked.Decrement(ref uses);

    [MTAThread]
    private static int Main(string[] args)
    {
        IsRunning = true;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string command = args.Length > 0 ? args[0].TrimStart('-', '/').ToLowerInvariant() : "";
        bool silent = args.Contains("/silent");
        try
        {
            switch (command)
            {
                case "embedding": return Serve();
                case "regserver": return AsAdministrator(args, silent, Registration.Register);
                case "unregserver": return AsAdministrator(args, silent, Registration.Unregister);
                default:
                    Show("Windows starts this program when an ASCOM program uses the UpBox.\n\n" +
                         "/regserver registers it, /unregserver removes it again. Add /silent for no messages.");
                    return 2;
            }
        }
        catch (Exception e)
        {
            Log.Write("Stopped by an error: " + e);
            if (command != "embedding" && !silent) Show("Error: " + e.Message);
            return 1;
        }
    }

    private static void Show(string text)
    {
        const MessageBoxOptions topmost = (MessageBoxOptions)0x40000; // or it can open behind another window
        MessageBox.Show(text, "UpBox ASCOM Driver", MessageBoxButtons.OK, MessageBoxIcon.Information, MessageBoxDefaultButton.Button1, topmost);
    }

    // ---------------------------------------------------------------- serving

    private static int Serve()
    {
        Log.Write("Started, version " + typeof(Server).Assembly.GetName().Version.ToString(3));
        using var notifier = new NotifierThread(() => new TrayIcon());
        var box = new SharedBox(OpenBox, new DriverSettings(), notifier: notifier);
        var cookies = new List<uint>();
        foreach (Device device in Devices.All)
        {
            Guid clsid = new(device.Clsid);
            Marshal.ThrowExceptionForHR(CoRegisterClassObject(ref clsid, new ClassFactory(() => device.Create(box)),
                LocalServerContext, MultipleUse | Suspended, out uint cookie));
            cookies.Add(cookie);
        }

        Marshal.ThrowExceptionForHR(CoResumeClassObjects());

        while (true)
        {
            WaitUntilIdle(IdleMs);

            // From here on Windows starts a new process for a new program, so none gets an object of this one as it ends.
            Marshal.ThrowExceptionForHR(CoSuspendClassObjects());
            if (Volatile.Read(ref uses) == 0) break;
            Marshal.ThrowExceptionForHR(CoResumeClassObjects()); // one came at the last moment
        }

        foreach (uint cookie in cookies) Marshal.ThrowExceptionForHR(CoRevokeClassObject(cookie));
        Log.Write("Stopped");
        return 0;
    }

    /// <summary>Objects that the clients have released count down when they are finalized.</summary>
    /// <param name="idleMs">How long there must be none.</param>
    internal static void WaitUntilIdle(int idleMs)
    {
        var idle = Stopwatch.StartNew();
        while (idle.ElapsedMilliseconds < idleMs)
        {
            Thread.Sleep(1000);
            GC.Collect();
            GC.WaitForPendingFinalizers();
            if (Volatile.Read(ref uses) > 0) idle.Restart();
        }
    }

    private static BoxSession OpenBox(string serial)
    {
        string simulator = DriverSettings.SimulatorAddress;
        BoxSession session = simulator != "" ? BoxSession.ForSimulator(simulator)
            : serial == "" ? BoxSession.ForAnyBox() : BoxSession.ForSerial(serial);
        string last = "";
        session.Changed += now =>
        {
            string state = now.Connection + (now.IsConnected ? " to " + now.Identity!.Serial + " on " + now.Address : "") +
                (now.Problem == null ? "" : ": " + now.Problem);
            if (state != last) Log.Write(last = state);
        };
        return session;
    }

    private sealed class ClassFactory(Func<object> create) : IClassFactory
    {
        private const int NoAggregation = unchecked((int)0x80040110);

        public int CreateInstance(IntPtr outer, ref Guid iid, out IntPtr result)
        {
            result = IntPtr.Zero;
            if (outer != IntPtr.Zero) return NoAggregation;
            IntPtr unknown = Marshal.GetIUnknownForObject(create());
            try { return Marshal.QueryInterface(unknown, ref iid, out result); }
            finally { Marshal.Release(unknown); }
        }

        public int LockServer(bool on)
        {
            if (on) ObjectCreated();
            else ObjectGone();
            return 0;
        }
    }

    [ComImport, Guid("00000001-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IClassFactory
    {
        [PreserveSig]
        int CreateInstance(IntPtr outer, ref Guid iid, out IntPtr result);

        [PreserveSig]
        int LockServer([MarshalAs(UnmanagedType.Bool)] bool on);
    }

    [DllImport("ole32.dll")]
    private static extern int CoRegisterClassObject(ref Guid clsid, [MarshalAs(UnmanagedType.Interface)] IClassFactory factory,
        int context, int flags, out uint cookie);

    [DllImport("ole32.dll")]
    private static extern int CoRevokeClassObject(uint cookie);

    [DllImport("ole32.dll")]
    private static extern int CoResumeClassObjects();

    [DllImport("ole32.dll")]
    private static extern int CoSuspendClassObjects();

    // ---------------------------------------------------------------- registering

    /// <summary>Does it, or starts this program once more with administrator rights, which asks the user.</summary>
    private static int AsAdministrator(string[] args, bool silent, Action action)
    {
        bool elevated = args.Contains("/elevated");
        try
        {
            action();
            if (!silent) Show("Done.");
            return 0;
        }
        catch (Exception e) when (!elevated && (e is UnauthorizedAccessException or SecurityException))
        {
            // Only trying tells: a process can be in the administrators role and still not be allowed to write.
        }

        var again = new ProcessStartInfo(Application.ExecutablePath, string.Join(" ", args) + " /elevated") { UseShellExecute = true, Verb = "runas" };
        using Process process = Process.Start(again);
        process.WaitForExit();
        return process.ExitCode;
    }
}
