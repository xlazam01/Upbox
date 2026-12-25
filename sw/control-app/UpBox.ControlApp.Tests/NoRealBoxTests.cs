// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// No test of the solution may reach a box that is plugged into this PC (#494). A session with a made-up serial number
/// opens no port, because it opens only the port of the box with that number. So the tests use only made-up numbers,
/// and whatever can open a port without one is used only where this list says why that is safe.
/// </summary>
public partial class NoRealBoxTests
{
    private const string MadeUp = "51AB0000"; // the first half of the serial number of every box in the tests

    /// <summary>Of a box that is not used, only refused.</summary>
    private static readonly string[] AlsoMadeUp = ["1122334455FF", "FFFFFFFFFFFF"];

    private static readonly (string File, string Use)[] Safe =
    [
        ("LinkTests.cs", "Link.To(Path.DirectorySeparatorChar == '/' ? \"/dev/upbox-no-such-port\" : \"COM0\")"), // no computer has them
        ("LinkTests.cs", "Link.To(address)"), // tcp:// only
        ("LinkTests.cs", "Link.To(\"tcp://127.0.0.1:\""),
        ("LinkTests.cs", "new SerialLink(\"COM0\")"), // not opened
        ("LinkTests.cs", "SerialLink.FaultOf("), // no link
        ("SimulatorTests.cs", "Link.To(simulator.Address)"),
        ("Waiting.cs", "new BoxSession(simulator.Address, null, () => [], Link.To,"),
        ("RegisteredDriverTests.cs", "new AscomDriver()"), // after the check that the driver is set to a simulator
        ("RegisteredDriverTests.cs", "open: Route.Open)"),
    ];

    [GeneratedRegex("(?<![-0-9A-Fa-f])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")] // not the end of a GUID
    private static partial Regex SerialNumber();

    [GeneratedRegex(@"\b(ForAnyBox|SerialPort|SerialLink|Link\s*\.\s*To|Route\s*\.\s*Open|new\s+AscomDriver)\b")]
    private static partial Regex WayToAPort();

    [Fact]
    public void The_tests_use_only_made_up_serial_numbers()
    {
        string[] real = [.. Lines().Where(l => SerialNumber().Matches(l.Text).Select(m => m.Value.ToUpperInvariant())
            .Any(s => !s.StartsWith(MadeUp) && !AlsoMadeUp.Contains(s))).Select(l => l.ToString())];
        Assert.True(real.Length == 0, "begin a serial number with " + MadeUp + ", it could be the one of a real box:\n" + string.Join("\n", real));
    }

    [Fact]
    public void The_tests_open_no_real_port()
    {
        string[] unsafeUses = [.. Lines().Where(l => WayToAPort().Count(l.Text) > Safe.Count(s => s.File == l.File && l.Text.Contains(s.Use))).Select(l => l.ToString())];
        Assert.True(unsafeUses.Length == 0, "this can open the port of a real box:\n" + string.Join("\n", unsafeUses));
    }

    /// <summary>Also while the real box is plugged in: the rig refuses before there is a session.</summary>
    [Avalonia.Headless.XUnit.AvaloniaFact]
    public async Task The_rig_opens_no_box_on_USB_by_itself()
    {
        await using var rig = new Rig();
        Assert.Throws<InvalidOperationException>(() => rig.Link.Connect(BoxTarget.Usb(MadeUp + "0002")));
        Assert.Null(rig.Link.Session);
    }

    private sealed record Line(string File, int Number, string Text)
    {
        public override string ToString() => File + ":" + Number + ": " + Text.Trim();
    }

    /// <summary>All code of the test projects and of the programs that only tests run, without this file.</summary>
    private static List<Line> Lines([CallerFilePath] string thisFile = "")
    {
        string sw = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(thisFile)!, "..", ".."));
        string[] projects = [.. Directory.EnumerateFiles(sw, "*.csproj", SearchOption.AllDirectories).Select(p => Path.GetDirectoryName(p)!)
            .Where(d => Path.GetFileName(d).EndsWith(".Tests") || Path.GetFileName(d).StartsWith("Fake"))];
        Assert.Equal(["FakeDfuUtil", "UpBox.Ascom.Tests", "UpBox.ControlApp.Tests", "UpBox.Protocol.Tests"], projects.Select(Path.GetFileName).Order(StringComparer.Ordinal));
        return [.. projects.SelectMany(d => Directory.EnumerateFiles(d, "*.cs", SearchOption.AllDirectories)
                .Where(f => f != thisFile && !Path.GetRelativePath(d, f).Split('/', '\\')[..^1].Any(p => p is "bin" or "obj")))
            .SelectMany(f => File.ReadLines(f).Select((text, i) => new Line(Path.GetFileName(f), i + 1, text)))];
    }
}
