// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;

namespace UpBox.ControlApp;

/// <summary>The log file <c>control-app.log</c>, and one older file of 1 MB (HS-14). Its last lines are also in memory.</summary>
public sealed class Log
{
    /// <summary>In memory.</summary>
    public const int MaxLines = 1000;

    private const long MaxBytes = 1024 * 1024;

    private readonly object gate = new();
    private readonly string? folder;
    private readonly Queue<string> last;

    /// <param name="folder">Null for a log that is not kept.</param>
    public Log(string? folder)
    {
        this.folder = folder;
        last = new(folder == null ? [] : Read(FilePath + ".1").Concat(Read(FilePath)).TakeLast(MaxLines)); // what went wrong before the app was started again
    }

    /// <summary>A new line. Raised on the thread that wrote it.</summary>
    public event Action<string>? Written;

    /// <summary>The last ones, the newest at the end. Also those from before the start of the app.</summary>
    public IReadOnlyList<string> Lines
    {
        get
        {
            lock (gate) return [.. last];
        }
    }

    private string FilePath => Path.Combine(folder!, "control-app.log");

    public void Write(string message)
    {
        string line = $"{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff} {message.TrimEnd().ReplaceLineEndings(" ")}";
        lock (gate)
        {
            last.Enqueue(line);
            if (last.Count > MaxLines) last.Dequeue();
            if (folder != null) Append(line);
        }

        Written?.Invoke(line);
    }

    private void Append(string line)
    {
        try
        {
            Directory.CreateDirectory(folder!);
            if (File.Exists(FilePath) && new FileInfo(FilePath).Length > MaxBytes) File.Move(FilePath, FilePath + ".1", overwrite: true);
            File.AppendAllText(FilePath, line + Environment.NewLine);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.TraceError("UpBox: " + e); // a full disk must not stop the app
        }
    }

    private static List<string> Read(string file)
    {
        var lines = new List<string>();
        try
        {
            if (!File.Exists(file)) return lines;
            using var reader = new StreamReader(new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)); // a second app may write
            while (reader.ReadLine() is { } line) lines.Add(line);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.TraceError("UpBox: " + e);
        }

        return lines;
    }
}
