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
/// <param name="folder">The one that all windows of the app share. Null if there is only this one.</param>
/// <param name="isWindows">Null for the system it runs on.</param>
/// <param name="present">What the system lists. Null for <see cref="WaitingBootloader.List"/>.</param>
public sealed partial class DfuUtil(string program, Log log, TimeSpan silence, string? folder = null, bool? isWindows = null, Func<IReadOnlyList<string>>? present = null) : IFlasher
{
    private readonly bool isWindows = isWindows ?? OperatingSystem.IsWindows();

    /// <summary>A file that only one process can have open. The system closes it also when the app is killed.</summary>
    public IDisposable? Reserve()
    {
        if (folder == null) return new MemoryStream();
        string file = Path.Combine(folder, "update.lock");
        try
        {
            Directory.CreateDirectory(folder);
            return new FileStream(file, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
        }
        catch (IOException) when (File.Exists(file)) { return null; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            log.Write("Other windows of the app cannot be told about an update: " + e.Message);
            return new MemoryStream();
        }
    }

    /// <summary>The bootloader in the ROM of the STM32, and the start of its flash.</summary>
    private const string Bootloader = "0483:df11";

    /// <summary>Where the flash starts, and the same after its first double word.</summary>
    private const string Start = "0x08000000", AfterFirst = "0x08000008";

    /// <summary>What the chip programs at once, and what it erases at once.</summary>
    private const int DoubleWord = 8, FirstPage = 2048;

    /// <summary>Of the progress, for everything but the first page.</summary>
    private const int MostPercent = 95;

    /// <summary>The copy that comes with the app. Never one from the PATH, which could be any program.</summary>
    public static string Installed => OperatingSystem.IsWindows() ? Path.Combine(AppContext.BaseDirectory, "dfu-util", "dfu-util.exe") : "/usr/bin/dfu-util";

    public async Task<Bootloaders> ListAsync()
    {
        IReadOnlyList<string>? before = Present();
        (List<string> lines, int code, bool isStopped) = await RunAsync(["-l"], _ => { });
        if (isStopped || !lines.Any(l => l.StartsWith("dfu-util 0.", StringComparison.Ordinal))) // the exit code tells nothing: without a device it can be an error
        {
            foreach (string line in lines) log.Write("dfu-util: " + line);
            log.Write("dfu-util does not work: " + program + ", exit code " + code);
            throw new FlasherException(UpdateTexts.NoDfuUtil);
        }

        return new([.. lines.Select(l => Found().Match(l)).Where(m => m.Success).Select(m => m.Groups[1].Value).Distinct()], ProblemsIn(lines), StillThere(before)); // one line for each memory
    }

    /// <remarks>
    /// Without power the box forgets that it was in its bootloader. At power-on the chip starts the bootloader again only
    /// if the first double word of the flash was erased and not written since (RM0444 section 2.5.4). dfu-util erases
    /// everything first and then writes from the start, so after a power cut the chip would start half a firmware.
    /// Therefore the first run leaves out that double word, and the second one writes the first page again as a whole.
    /// Writing 0xFF there is not the same: the chip looks at the check bits (ECC) too.
    /// </remarks>
    public async Task<bool> WriteAsync(string serial, byte[] firmware, IProgress<int> progress)
    {
        DirectoryInfo? folder = null;
        try
        {
            string rest, first;
            try
            {
                folder = Directory.CreateTempSubdirectory("upbox-update-");
                (rest, first) = (Path.Combine(folder.FullName, "rest.bin"), Path.Combine(folder.FullName, "first-page.bin"));
                await File.WriteAllBytesAsync(rest, firmware[DoubleWord..]);
                await File.WriteAllBytesAsync(first, firmware[..Math.Min(FirstPage, firmware.Length)]);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new FlasherException(UpdateTexts.NoTemporaryFile, e); }

            if (!await WriteAsync(serial, WriteArguments(serial, AfterFirst, rest), p => progress.Report(p * MostPercent / 100))) return false;
            try { return await WriteAsync(serial, WriteArguments(serial, Start + ":leave", first), p => progress.Report(MostPercent + p * (100 - MostPercent) / 100)); }
            catch (FlasherException) { return false; } // dfu-util is gone since the first run, but the old firmware is gone too
        }
        finally
        {
            try { folder?.Delete(recursive: true); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Trace.TraceWarning("UpBox: " + e.Message); }
        }
    }

    /// <summary>Only this box is written, also when others wait in their bootloader.</summary>
    /// <param name="serial">As the bootloader spells it: dfu-util compares it exactly.</param>
    /// <param name="address">With ":leave" the box starts the firmware after the last byte.</param>
    public static string[] WriteArguments(string serial, string address, string file) => ["-d", Bootloader, "-S", serial, "-a", "0", "-s", address, "-D", file];

    private async Task<bool> WriteAsync(string serial, string[] arguments, Action<int> progress)
    {
        IReadOnlyList<string>? before = Present();
        (List<string> lines, int code, _) = await RunAsync(arguments, line =>
        {
            // it erases everything first, then it writes
            if (Bar().Match(line) is { Success: true } m)
                progress((int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) + (m.Groups[1].Value == "Download" ? 100 : 0)) / 2);
        });
        foreach (string line in lines) log.Write("dfu-util: " + line);
        log.Write("dfu-util ended with exit code " + code);
        if (NotBegun(lines, isThere: StillThere(before)?.Contains(serial, StringComparer.OrdinalIgnoreCase) == true) is { } problem) throw new FlasherException(problem);

        // The exit code does not count: at the end the box restarts before dfu-util has asked for the last state.
        return lines.Contains("File downloaded successfully");
    }

    /// <summary>Null if the system does not tell.</summary>
    private IReadOnlyList<string>? Present()
    {
        try { return (present ?? WaitingBootloader.List)(); }
        catch (IOException e)
        {
            log.Write("The bootloaders on USB were not listed: " + e.Message);
            return null;
        }
    }

    /// <summary>Those that dfu-util must have seen, because they were there before it ran and are there after it.</summary>
    private IReadOnlyList<string>? StillThere(IReadOnlyList<string>? before) =>
        before != null && Present() is { } after ? [.. before.Intersect(after, StringComparer.OrdinalIgnoreCase)] : null;

    /// <summary>
    /// Why bootloaders could not be opened, which dfu-util prints with the error of libusb. On Windows libusb has no way
    /// to a device without WinUSB (NOT_SUPPORTED), and WinUSB lets in one program at a time (ACCESS). On Linux ACCESS is
    /// a missing right to the device file, and several programs can open it, but only one can claim it (BUSY).
    /// </summary>
    private IReadOnlyList<string> ProblemsIn(List<string> lines) =>
    [
        .. lines.Select(l => NotOpened().Match(l)).Where(m => m.Success).Select(m => m.Groups[1].Value).Where(e => e != "LIBUSB_ERROR_NO_DEVICE").Select(e => e switch // that one was unplugged
        {
            "LIBUSB_ERROR_NOT_SUPPORTED" when isWindows => RecoveryTexts.NoDriver,
            "LIBUSB_ERROR_ACCESS" when !isWindows => RecoveryTexts.NoPermission,
            "LIBUSB_ERROR_ACCESS" or "LIBUSB_ERROR_BUSY" => RecoveryTexts.InUse,
            string other => RecoveryTexts.Other(other),
        }).Distinct(),
    ];

    /// <summary>Null if it has begun to write, or if it does not say why not.</summary>
    /// <param name="isThere">Otherwise what it says about bootloaders that it cannot open is about other devices.</param>
    private string? NotBegun(List<string> lines, bool isThere) =>
        lines.Any(l => l.EndsWith("Cannot claim interface - LIBUSB_ERROR_BUSY", StringComparison.Ordinal)) ? RecoveryTexts.InUse
        : isThere && lines.Any(l => l.EndsWith("No DFU capable USB device available", StringComparison.Ordinal)) && ProblemsIn(lines) is { Count: > 0 } problems ? RecoveryTexts.OneOf(problems) : null;

    /// <summary>Gives the lines it printed without the progress bars, which go to <paramref name="printed"/> too.</summary>
    private async Task<(List<string> Lines, int ExitCode, bool IsStopped)> RunAsync(string[] arguments, Action<string> printed)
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
        return (lines, process.ExitCode, quiet.IsCancellationRequested);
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

    [GeneratedRegex(@"Cannot open DFU device 0483:df11 .*\((\w+)\)$")]
    private static partial Regex NotOpened();

    [GeneratedRegex(@"^(Erase|Download)\s*\[[= ]*\]\s*(\d+)%\s*\d+ bytes$")]
    private static partial Regex Bar();
}
