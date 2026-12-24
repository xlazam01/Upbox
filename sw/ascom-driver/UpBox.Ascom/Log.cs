// SPDX-License-Identifier: GPL-3.0-or-later
//
// Adapted from the AstroUniBoard ASCOM driver (GPL-3.0), https://github.com/xlazam01/AstroUniBoard

using System.Diagnostics;

namespace UpBox.Ascom;

/// <summary>The log file, <c>%LOCALAPPDATA%\UpBox\ascom-driver.log</c>, and one older file of 1 MB (HS-14).</summary>
internal static class Log
{
    private const long MaxBytes = 1024 * 1024;
    private const int EndBytes = 32 * 1024;

    private static readonly object Gate = new();
    private static readonly int ProcessId = Process.GetCurrentProcess().Id;

    public static string Folder { get; } = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "UpBox");

    public static string FilePath { get; } = Path.Combine(Folder, "ascom-driver.log");

    /// <summary>For the tests, which write no file.</summary>
    internal static event Action<string>? Written;

    public static void Write(string message)
    {
        Written?.Invoke(message);
        if (!Server.IsRunning) return; // a unit test
        try
        {
            lock (Gate)
            {
                Directory.CreateDirectory(Folder);
                string file = FilePath;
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

    /// <summary>The last lines of a log file, or nothing if it cannot be read. Writing goes on meanwhile.</summary>
    public static string ReadEnd(string file)
    {
        try
        {
            using var stream = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            bool cut = stream.Length > EndBytes;
            if (cut) stream.Seek(-EndBytes, SeekOrigin.End);
            using var reader = new StreamReader(stream);
            if (cut) reader.ReadLine(); // the rest of a line
            return reader.ReadToEnd();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            return "";
        }
    }
}
