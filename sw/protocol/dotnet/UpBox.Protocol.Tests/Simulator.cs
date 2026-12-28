// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

/// <summary>A test against the UpBox simulator (fw/sim). Skipped unless UPBOX_SIM holds the path of the program.</summary>
public sealed class SimulatorFactAttribute : FactAttribute
{
    public SimulatorFactAttribute()
    {
        if (string.IsNullOrEmpty(Simulator.Program)) Skip = "UPBOX_SIM is not set to the simulator program";
    }
}

/// <summary>As <see cref="SimulatorFactAttribute"/>, with parameters.</summary>
public sealed class SimulatorTheoryAttribute : TheoryAttribute
{
    public SimulatorTheoryAttribute()
    {
        if (string.IsNullOrEmpty(Simulator.Program)) Skip = "UPBOX_SIM is not set to the simulator program";
    }
}

/// <summary>A running simulator on a free port of this PC, killed at the end.</summary>
public sealed class Simulator : IDisposable
{
    private readonly Process process;

    public Simulator(string arguments = "--port 0")
    {
        process = Process.Start(new ProcessStartInfo(Program!, arguments) { UseShellExecute = false, RedirectStandardInput = true, RedirectStandardOutput = true })!;
        string greeting = process.StandardOutput.ReadLine() ?? "";
        Match m = Regex.Match(greeting, @"socket://(127\.0\.0\.1:\d+)");
        Assert.True(m.Success, "no address in: " + greeting);
        Address = "tcp://" + m.Groups[1].Value;
    }

    public static string? Program { get; } = Environment.GetEnvironmentVariable("UPBOX_SIM");

    public string Address { get; }

    /// <summary>A load or a fault, for example <c>short 2</c> (fw/sim/README.md).</summary>
    public void Tell(string line) => process.StandardInput.WriteLine(line);

    public void Dispose()
    {
        if (!process.HasExited) process.Kill();
        process.WaitForExit();
        process.Dispose();
    }
}
