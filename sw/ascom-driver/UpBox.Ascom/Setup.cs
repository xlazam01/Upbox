// SPDX-License-Identifier: GPL-3.0-or-later

using System.ComponentModel;
using System.Diagnostics;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>One entry of the list of boxes. The serial number is empty for "the first one found".</summary>
internal sealed record BoxChoice(string Serial, string Text);

/// <summary>The box at one moment, as texts for the user.</summary>
internal sealed record SetupState(bool IsConnected, string Connection, string State, string Faults, string Firmware);

/// <summary>
/// What the setup dialog shows and does, without its window. While it is open it uses the shared connection, so it
/// shows the box also when no program is connected, and it never counts as a program.
/// </summary>
/// <param name="ports">The ports on USB now. It must not wait.</param>
/// <param name="simulator">The address of the simulator that the driver uses, or empty.</param>
internal sealed class Setup : IDisposable
{
    public const string ControlAppFile = "UpBox.ControlApp.exe";

    public const string NoFaults = "None";

    private const string NotKnown = "Not known";

    private readonly SharedBox box;
    private readonly Func<IReadOnlyList<UsbPort>> ports;
    private readonly string simulator;
    private readonly string problem = "";
    private bool watching;

    public Setup(SharedBox box, Func<IReadOnlyList<UsbPort>> ports, string simulator)
    {
        this.box = box;
        this.ports = ports;
        this.simulator = simulator;
        try
        {
            box.Watch();
            watching = true;
        }
        catch (Exception e)
        {
            problem = "Cannot look for the UpBox: " + e.Message; // the dialog is the place to find out why
            Log.Write(problem);
        }
    }

    public void Dispose()
    {
        if (!watching) return;
        watching = false;
        box.EndWatch();
    }

    public SetupState Now
    {
        get
        {
            if (box.Snapshot is not { } now) return new(false, problem, NotKnown, NotKnown, NotKnown);

            string connection = now.Connection switch
            {
                ConnectionState.Connected => "Connected to the UpBox " + now.Identity!.Serial + " on " + now.Address,
                ConnectionState.Reconnecting => "The connection is lost. " + now.Problem,
                ConnectionState.Connecting => "Looking for the UpBox. " + now.Problem,
                _ => now.Problem ?? "Not connected.",
            };
            string firmware = now.Identity is { } identity ? identity.Firmware + ", model " + identity.Model : NotKnown;

            // After a loss the last status is an old one.
            BoxStatus? status = now.IsConnected ? now.Get(Polls.Status)?.Value : null;
            return status == null ? new(now.IsConnected, connection.TrimEnd(), NotKnown, NotKnown, firmware)
                : new(true, connection, StateOf(status), FaultsOf(status), firmware);
        }
    }

    private static string StateOf(BoxStatus status)
    {
        string state = status.State switch
        {
            BoxState.Starting => "Starting",
            BoxState.Idle => "Idle",
            BoxState.Busy => "Busy",
            _ => "State " + (int)status.State,
        };
        string power = status.Flags.HasFlag(BoxFlags.PowerPresent) ? "12 V present"
            : status.Flags.HasFlag(BoxFlags.SafeMode) ? "12 V not known" : "no 12 V"; // it cannot check in safe mode
        return string.Join(", ", new[] { state, power }.Concat(BoxText.Describe(status.Flags & ~BoxFlags.PowerPresent)));
    }

    private static string FaultsOf(BoxStatus status)
    {
        List<string> faults = [.. BoxText.Describe(status.Faults)];
        if (status.Error != 0) faults.Add("Last error: " + BoxError.Describe(status.Error));
        return faults.Count == 0 ? NoFaults : string.Join(Environment.NewLine, faults);
    }

    // ---------------------------------------------------------------- choice of the box

    /// <summary>The serial number of the remembered box, or empty. It is read from the ASCOM Profile, which can fail.</summary>
    public string ChosenSerial => box.ChosenSerial;

    /// <summary>Which box the driver uses.</summary>
    public static string Rule(string chosen) => chosen == "" ? "The driver uses the first UpBox that a program connects to, and from then on only that one."
        : "The driver uses only the UpBox " + chosen + ", on any USB port.";

    /// <summary>Why the box cannot be changed now, or null.</summary>
    public string? WhyFixed => simulator != "" ? "The driver uses the simulator at " + simulator + "."
        : box.IsUsed ? "A program uses the box. Disconnect all UpBox devices in all programs to choose another one." : null;

    /// <summary>
    /// The boxes on USB, and the remembered one also while it is away. OpenWheel and AstroUniBoard share the USB ID and
    /// can be among them; connecting then says so (HS-01).
    /// </summary>
    /// <param name="chosen">The remembered one, from <see cref="ChosenSerial"/>.</param>
    public IReadOnlyList<BoxChoice> Choices(string chosen)
    {
        List<BoxChoice> choices = [new("", "The first UpBox found on USB")];
        choices.AddRange(ports().Where(p => p.MayBeUpBox && !string.IsNullOrEmpty(p.Serial))
            .OrderBy(p => p.Serial, StringComparer.OrdinalIgnoreCase)
            .Select(p => new BoxChoice(p.Serial!, p.Serial + " (" + p.Name + ")")));
        if (choices.All(c => !IsSame(c.Serial, chosen))) choices.Add(new(chosen, chosen + " (not plugged in)"));
        return choices;
    }

    /// <summary>Remembers another box and connects to it. Null, or why nothing was changed.</summary>
    public string? Choose(string serial)
    {
        if (WhyFixed is { } why) return why;
        return box.Choose(serial) ? null : WhyFixed ?? "A program has just used the box. Try again.";
    }

    public static bool IsSame(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    // ---------------------------------------------------------------- the Control App

    /// <summary>The options that make the Control App show the same box.</summary>
    public string ControlAppArguments
    {
        get
        {
            if (simulator != "") return "--address " + simulator;
            string serial = box.Snapshot?.Identity?.Serial ?? ChosenSerial;
            return serial == "" ? "" : "--box " + serial;
        }
    }

    /// <summary>Starts the Control App. Null, or why it did not start.</summary>
    /// <param name="folder">Where it is: next to the driver.</param>
    public string? OpenControlApp(string folder)
    {
        string file = Path.Combine(folder, ControlAppFile);
        if (!File.Exists(file)) return "The Control App is not installed next to the driver. It should be here:\n" + file;
        try
        {
            string arguments = ControlAppArguments;
            using Process? started = Process.Start(new ProcessStartInfo(file, arguments) { UseShellExecute = false, WorkingDirectory = folder });
            Log.Write("Setup: started the Control App " + arguments);
            return null;
        }
        catch (Win32Exception e)
        {
            return "The Control App does not start: " + e.Message;
        }
    }
}
