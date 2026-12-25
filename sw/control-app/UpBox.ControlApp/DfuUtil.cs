// SPDX-License-Identifier: GPL-3.0-or-later

using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace UpBox.ControlApp;

/// <summary>dfu-util 0.11, a separate program.</summary>
/// <param name="program">The full path.</param>
/// <param name="silence">How long it may print nothing before it is stopped.</param>
public sealed partial class DfuUtil(string program, Log log, TimeSpan silence) : IFlasher
{
    /// <summary>The bootloader in the ROM of the STM32, and the start of its flash.</summary>
    private const string Bootloader = "0483:df11", Flash = "0x08000000";

    /// <summary>The copy that comes with the app. Never one from the PATH, which could be any program.</summary>
    public static string Installed => OperatingSystem.IsWindows() ? Path.Combine(AppContext.BaseDirectory, "dfu-util", "dfu-util.exe") : "/usr/bin/dfu-util";

    public async Task<IReadOnlyList<string>> ListAsync()
    {
        (List<string> lines, _) = await RunAsync(["-l"], _ => { });
        return [.. lines.Select(l => Found().Match(l)).Where(m => m.Success).Select(m => m.Groups[1].Value).Distinct()]; // one line for each memory
    }

    public async Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress)
    {
        DirectoryInfo? folder = null;
        try
        {
            string file;
            try
            {
                folder = Directory.CreateTempSubdirectory("upbox-update-");
                file = Path.Combine(folder.FullName, "firmware.bin");
                await File.WriteAllBytesAsync(file, firmware);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new FlasherException(UpdateTexts.NoTemporaryFile, e); }

            // dfu-util compares the serial number exactly, so it must be spelt as the bootloader has it
            (List<string> lines, int code) = await RunAsync(WriteArguments(serial, file), line =>
            {
                // it erases everything first, then it writes
                if (Bar().Match(line) is { Success: true } m)
                    progress.Report((int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) + (m.Groups[1].Value == "Download" ? 100 : 0)) / 2);
            });
            foreach (string line in lines) log.Write("dfu-util: " + line);
            log.Write("dfu-util ended with exit code " + code);

            // The exit code does not count: the box restarts before dfu-util has asked for the last state.
            return lines.Contains("File downloaded successfully");
        }
        finally
        {
            try { folder?.Delete(recursive: true); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Trace.TraceWarning("UpBox: " + e.Message); }
        }
    }

    /// <summary>Only this box is written, also when others wait in their bootloader. After the last byte it starts the firmware.</summary>
    public static string[] WriteArguments(string serial, string file) => ["-d", Bootloader, "-S", serial, "-a", "0", "-s", Flash + ":leave", "-D", file];

    /// <summary>Gives the lines it printed without the progress bars, which go to <paramref name="printed"/> too.</summary>
    private async Task<(List<string> Lines, int ExitCode)> RunAsync(string[] arguments, Action<string> printed)
    {
        var start = new ProcessStartInfo(program) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (string argument in arguments) start.ArgumentList.Add(argument);
        using var process = new Process { StartInfo = start };
        try { process.Start(); }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException)
        {
            log.Write("dfu-util does not start: " + program + ": " + e.Message);
            throw new FlasherException(UpdateTexts.NoDfuUtil, e);
        }

        var lines = new List<string>();
        void Take(string line)
        {
            printed(line);
            if (line.Trim() == "" || Bar().IsMatch(line)) return;
            lock (lines) lines.Add(line.Trim());
        }

        using var quiet = new CancellationTokenSource(silence);
        using CancellationTokenRegistration stop = quiet.Token.Register(() =>
        {
            log.Write("dfu-util printed nothing for " + silence.TotalSeconds.ToString(CultureInfo.InvariantCulture) + " s and is stopped");
            try { process.Kill(entireProcessTree: true); }
            catch (Exception e) when (e is Win32Exception or InvalidOperationException) { } // it has just ended
        });
        await Task.WhenAll(ReadAsync(process.StandardOutput, Take, quiet), ReadAsync(process.StandardError, Take, quiet));
        await process.WaitForExitAsync();
        return (lines, process.ExitCode);
    }

    /// <summary>A progress bar ends with a carriage return in place of a new line, so it is a line here too.</summary>
    private async Task ReadAsync(StreamReader from, Action<string> take, CancellationTokenSource quiet)
    {
        var line = new StringBuilder();
        var buffer = new char[256];
        int count;
        while ((count = await from.ReadAsync(buffer).ConfigureAwait(false)) > 0)
        {
            if (!quiet.IsCancellationRequested) quiet.CancelAfter(silence);
            foreach (char c in buffer.AsSpan(0, count).ToArray())
            {
                if (c is not ('\r' or '\n')) line.Append(c);
                if (c is not ('\r' or '\n') && !Bar().IsMatch(line.ToString())) continue; // the bar is shown before its line has ended
                take(line.ToString());
                line.Clear();
            }
        }

        if (line.Length > 0) take(line.ToString());
    }

    [GeneratedRegex("""^Found DFU: \[0483:df11\].* serial="([^"]+)"$""", RegexOptions.IgnoreCase)]
    private static partial Regex Found();

    [GeneratedRegex(@"^(Erase|Download)\s*\[[= ]*\]\s*(\d+)%\s*\d+ bytes$")]
    private static partial Regex Bar();
}
