// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard

using System.Diagnostics;

namespace UpBox.Ascom;

/// <summary>The log file, <c>%LOCALAPPDATA%\UpBox\ascom-driver.log</c>, and one older file of 1 MB (HS-14).</summary>
internal static class Log
{
    private const long MaxBytes = 1024 * 1024;

    private static readonly object Gate = new();
    private static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "UpBox");
    private static readonly int ProcessId = Process.GetCurrentProcess().Id;

    public static void Write(string message)
    {
        if (!Server.IsRunning) return; // a unit test
        try
        {
            lock (Gate)
            {
                Directory.CreateDirectory(Folder);
                string file = Path.Combine(Folder, "ascom-driver.log");
                if (File.Exists(file) && new FileInfo(file).Length > MaxBytes)
                {
                    File.Delete(file + ".1");
                    File.Move(file, file + ".1");
                }

                File.AppendAllText(file, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff} [{ProcessId}] {message}{Environment.NewLine}");
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.TraceError("UpBox: " + e); // a full disk must not stop the outputs from being switched
        }
    }
}
