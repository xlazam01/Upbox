// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;

namespace UpBox.ControlApp;

/// <summary>The log file <c>control-app.log</c>, and one older file of 1 MB (HS-14).</summary>
/// <param name="folder">Null for no log.</param>
public sealed class Log(string? folder)
{
    private const long MaxBytes = 1024 * 1024;

    private readonly object gate = new();

    public void Write(string message)
    {
        if (folder == null) return;
        try
        {
            lock (gate)
            {
                Directory.CreateDirectory(folder);
                string file = Path.Combine(folder, "control-app.log");
                if (File.Exists(file) && new FileInfo(file).Length > MaxBytes) File.Move(file, file + ".1", overwrite: true);
                File.AppendAllText(file, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff} {message.TrimEnd()}{Environment.NewLine}");
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.TraceError("UpBox: " + e); // a full disk must not stop the app
        }
    }
}
