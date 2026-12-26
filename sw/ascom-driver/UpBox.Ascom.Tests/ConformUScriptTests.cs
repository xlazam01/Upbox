// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Text;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>
/// How tools/run-conformu.ps1 judges a run and registers the driver (#363), with batch files in place of ConformU and of
/// the driver. No COM, no ASCOM Platform and no registration.
/// </summary>
public sealed class ConformUScriptTests : IDisposable
{
    private const string Finished = "17:40:34.801 Conformance test has finished";
    private const string Clean = """{ "ErrorCount": 0, "IssueCount": 0, "ConfigurationAlertCount": 0, "TimingIssuesCount": 0 }""";

    // the space is on purpose: ConformU and the reports can be in such a folder
    private readonly string folder = Path.Combine(Path.GetTempPath(), "UpBox ConformU " + Guid.NewGuid().ToString("N"));

    public ConformUScriptTests() => Directory.CreateDirectory(folder);

    public void Dispose() => Directory.Delete(folder, recursive: true);

    [Fact]
    public void A_clean_run_passes_and_stores_its_report()
    {
        Assert.Equal("PASS", Run(Finished, Clean, 0));
        string report = File.ReadAllText(Path.Combine(folder, "report.txt"));
        Assert.StartsWith("ASCOM.UpBox.Switch against a test, ", report);
        Assert.Contains("Result: 0 errors, 0 issues, 0 configuration alerts, 0 slow members", report);
        Assert.Contains(Finished, report);
    }

    [Theory]
    [InlineData("ErrorCount")]
    [InlineData("IssueCount")]
    [InlineData("ConfigurationAlertCount")]
    public void Anything_ConformU_finds_fails_the_run(string count)
    {
        Assert.Equal("FAIL", Run(Finished, Clean.Replace($"\"{count}\": 0", $"\"{count}\": 1"), 1));
        Assert.Contains("Result: FAILED, ", File.ReadAllText(Path.Combine(folder, "report.txt")));
    }

    [Fact]
    public void A_slow_member_is_reported_and_does_not_fail()
    {
        Assert.Equal("PASS", Run(Finished, Clean.Replace("\"TimingIssuesCount\": 0", "\"TimingIssuesCount\": 2"), 0));
        Assert.Contains("2 slow members", File.ReadAllText(Path.Combine(folder, "report.txt")));
    }

    [Fact]
    public void A_run_that_did_not_get_to_its_end_fails()
    {
        Assert.Equal("FAIL", Run("17:39:00.824 CreateDevice", Clean, 0)); // stopped in the middle
        Assert.Equal("FAIL", Run(Finished, null, 0)); // no results
        Assert.Equal("FAIL", Run(null, null, 0)); // nothing at all
        Assert.Equal("FAIL", Run(Finished, Clean, 3)); // only the exit code tells
    }

    [Fact]
    public void A_hanging_ConformU_is_stopped()
    {
        File.WriteAllText(Path.Combine(folder, "fake.cmd"), ":again\r\n@goto again\r\n");
        var time = Stopwatch.StartNew();
        Assert.Equal("FAIL", Judge(limit: 1));
        Assert.True(time.Elapsed < TimeSpan.FromSeconds(30));
    }

    [Fact]
    public void Registering_runs_the_driver_silently_and_reports_a_failure()
    {
        string driver = Path.Combine(folder, "driver.cmd"), arguments = Path.Combine(folder, "arguments.txt");
        File.WriteAllText(driver, "@echo %*>\"%~dp0arguments.txt\"\r\n@exit /b 0\r\n");
        Assert.Equal("done", PowerShell($"Register-Driver '{driver}'; 'done'"));
        Assert.Equal("/regserver /silent", File.ReadAllText(arguments).Trim());

        File.WriteAllText(driver, "@exit /b 1\r\n"); // as when the user declines the administrator rights
        Assert.Equal("refused", PowerShell($"try {{ Register-Driver '{driver}' }} catch {{ 'refused' }}"));
    }

    [Fact]
    public void An_unknown_device_has_no_registered_driver() =>
        Assert.Equal("none", PowerShell("if ($null -eq (Get-RegisteredDriver 'ASCOM.UpBox.NoSuchDevice')) { 'none' }"));

    // The cases of a test share one PowerShell, because starting it takes a second or more.
    [Fact]
    public void Only_the_named_devices_are_tested_and_there_must_be_one()
    {
        const string none = "failed: -Devices names no device. There are: Switch, Focuser";
        Assert.Equal(
            ["Switch", "Switch,Focuser", none, none, none, "failed: Unknown device: Nope. There are: Switch, Focuser"],
            Lines(PowerShell("$all = @(@{ Name = 'Switch' }, @{ Name = 'Focuser' }); " +
                "foreach ($names in 'Switch', ' focuser , Switch,', '', ' ', ' , ', 'Switch,Nope') " +
                "{ try { @(Select-Device $all $names).Name -join ',' } catch { \"failed: $_\" } }")));
    }

    [Fact]
    public void The_script_does_not_run_without_a_device()
    {
        // It stops before it needs the simulator, the driver or the ASCOM Platform.
        string script = Path.Combine(Tools(), "run-conformu.ps1"), conformU = Path.Combine(folder, "fake.cmd");
        File.WriteAllText(conformU, "");
        const string none = "-Devices names no device. There are: ";
        Assert.Collection(
            Lines(PowerShell($"foreach ($names in '', ' ') {{ try {{ & '{script}' -Simulator '{folder}\\none.exe' " +
                $"-ConformU '{conformU}' -Reports '{folder}' -Devices $names }} catch {{ \"$_\" }} }}")),
            empty => Assert.StartsWith(none, empty), blank => Assert.StartsWith(none, blank));
    }

    /// <summary>What run-conformu.ps1 does at its end, with a script object in place of the driver. Channel 1 refuses the first writes.</summary>
    [Theory]
    [InlineData(0, "done", "3 4")]
    [InlineData(2, "done", "3 3 3 4")]
    [InlineData(99, "Dew Channel 1: no answer|done", "3 3 3 4")]
    public void Each_Dew_Channel_is_switched_off_also_if_the_other_one_fails(int failures, string output, string writes) => Assert.Equal(
        [.. output.Split('|'), writes],
        Lines(PowerShell($"$levels = @{{ 3 = 100; 4 = 100 }}; $failures = {failures}; $writes = @(); $switch = New-Object psobject; " +
            "$switch | Add-Member ScriptMethod SetSwitchValue { param($id, $value) $script:writes += $id; " +
            "if ($id -eq 3 -and $script:failures-- -gt 0) { throw 'no answer' }; $script:levels[$id] = $value }; " +
            "$switch | Add-Member ScriptMethod GetSwitchValue { param($id) if ($id -lt 5) { $script:levels[$id] } else { 0 } }; " +
            "(Stop-DewChannel $switch (3, 4) 3 1) -replace '(: ).*(no answer).*', '$1$2'; 'done'; $writes -join ' '")));

    [Fact]
    public void A_Dew_Channel_that_stays_on_is_named() => Assert.Equal(
        ["Dew Channel 1: it is still on", "Dew Channel 2: it is still on"],
        Lines(PowerShell("$switch = New-Object psobject; $switch | Add-Member ScriptMethod SetSwitchValue { }; " +
            "$switch | Add-Member ScriptMethod GetSwitchValue { param($id) if ($id -in 3, 6) { 1 } else { 0 } }; Stop-DewChannel $switch (3, 4) 2 1")));

    [SimulatorFact]
    public void A_fault_that_the_simulator_does_not_take_fails_the_run() => Assert.Equal(
        ["taken", "taken", "refused 'shrt 2'", "refused 'short 9'", "refused ' '"],
        Lines(PowerShell($"$sim, $port = Open-Simulator '{Simulator.Program}' -ReadErrors; " +
            "try { foreach ($fault in 'short 2', '12v 0', 'shrt 2', 'short 9', ' ') { try { Send-Fault $sim $fault; 'taken' } " +
            "catch { \"$_\" -replace '^The simulator does not understand the fault', 'refused' } } } finally { $sim.Kill() }")));

    /// <summary>What ConformU needs for the weather device: the simulator starts without a sensor, and shows a new one after 5 s at most.</summary>
    [SimulatorFact]
    public void The_simulator_is_ready_when_it_gives_the_wanted_answer() => Assert.Equal(
        ["False", "True"],
        Lines(PowerShell($"$sim, $port = Open-Simulator '{Simulator.Program}' -ReadErrors; " +
            "try { Wait-Box $port ':90#' 'W,*' 1; Send-Fault $sim 'ambient 8 93'; Wait-Box $port ':90#' 'W,2,80,930,*' } finally { $sim.Kill() }")));

    /// <summary>The simulator takes one program at a time, and drops or refuses another one.</summary>
    [SimulatorFact]
    public void Another_program_that_has_the_simulator_is_waited_for() => Assert.Equal(
        ["False", "True"],
        Lines(PowerShell($"$sim, $port = Open-Simulator '{Simulator.Program}' -ReadErrors; try {{ " +
            "$other = [Net.Sockets.TcpClient]::new('127.0.0.1', $port); Wait-Box $port ':25#' 'OK' 2; $other.Close(); Wait-Box $port ':25#' 'OK' } finally { $sim.Kill() }")));

    private static string[] Lines(string output) => output.Split(["\r\n"], StringSplitOptions.None);

    /// <summary>A ConformU that leaves this log, these results and this exit code.</summary>
    private string Run(string? log, string? results, int exitCode)
    {
        var fake = new StringBuilder("@echo off\r\n");
        // conformance <ProgID> --logfilename <4> --resultsfile <6> --settingsfile <8>
        foreach ((string? text, string name, int argument) in new[] { (log, "log", 4), (results, "results", 6) })
        {
            if (text == null) continue;
            File.WriteAllText(Path.Combine(folder, name), text);
            fake.Append($"copy /y \"%~dp0{name}\" \"%~{argument}\" >nul\r\n");
        }

        fake.Append($"if not exist \"%~8\" exit /b 99\r\nexit /b {exitCode}\r\n");
        File.WriteAllText(Path.Combine(folder, "fake.cmd"), fake.ToString());
        return Judge(limit: 30);
    }

    private string Judge(int limit) => PowerShell(
        $"$r = Invoke-ConformU '{folder}\\fake.cmd' 'ASCOM.UpBox.Switch' 'a test' '{folder}\\report.txt' @{{}} {limit}; " +
        "if ($r.Passed) { 'PASS' } else { 'FAIL' }");

    private static string PowerShell(string command)
    {
        string all = $". '{Tools()}\\common.ps1'; . '{Tools()}\\conformu.ps1'; {command}";
        var start = new ProcessStartInfo("powershell.exe",
            "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand " + Convert.ToBase64String(Encoding.Unicode.GetBytes(all)))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
        };
        using Process process = Process.Start(start);
        string output = process.StandardOutput.ReadToEnd().Trim();
        process.WaitForExit();
        return output;
    }

    private static string Tools()
    {
        for (var d = new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory); d != null; d = d.Parent)
        {
            string tools = Path.Combine(d.FullName, "tools");
            if (File.Exists(Path.Combine(tools, "common.ps1"))) return tools;
        }

        throw new DirectoryNotFoundException("sw/ascom-driver/tools");
    }
}
