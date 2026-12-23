// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace UpBox.Ascom;

/// <summary>
/// The end of a program that uses a device. COM releases the objects of a program that crashed only after many minutes,
/// and until then it would keep the port.
/// </summary>
internal static class ClientProcess
{
    private const int Synchronize = 0x100000;

    /// <summary>The process whose COM call this thread carries out, or 0.</summary>
    public static int OfThisCall() => I_RpcBindingInqLocalClientPID(IntPtr.Zero, out int id) == 0 ? id : 0;

    /// <summary>Calls back once, on a pool thread, when the process has ended. Dispose it to stop that.</summary>
    /// <returns>Null if the process cannot be watched. Then only COM notices its end.</returns>
    public static IDisposable? WhenEnded(int id, Action ended)
    {
        SafeWaitHandle process = OpenProcess(Synchronize, false, id);
        if (!process.IsInvalid) return new Watch(process, ended);
        process.Dispose();
        return null;
    }

    private sealed class Watch : IDisposable
    {
        private readonly ManualResetEvent process = new(false);
        private readonly RegisteredWaitHandle wait;

        public Watch(SafeWaitHandle handle, Action ended)
        {
            process.SafeWaitHandle.Dispose();
            process.SafeWaitHandle = handle;
            wait = ThreadPool.RegisterWaitForSingleObject(process, (_, _) => ended(), null, Timeout.Infinite, executeOnlyOnce: true);
        }

        public void Dispose()
        {
            wait.Unregister(null);
            process.Dispose();
        }
    }

    [DllImport("rpcrt4.dll")]
    private static extern int I_RpcBindingInqLocalClientPID(IntPtr binding, out int id);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern SafeWaitHandle OpenProcess(int access, [MarshalAs(UnmanagedType.Bool)] bool inherit, int id);
}
