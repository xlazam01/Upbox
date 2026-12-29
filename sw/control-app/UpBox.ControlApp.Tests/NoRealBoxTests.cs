// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// No test of the solution may reach a box that is plugged into this PC (#494). A session with a made-up serial number
/// opens no port, because it opens only the port of the box with that number. So the tests use only made-up numbers,
/// and whatever can open a port without one is used only where this list says why that is safe.
/// <para>
/// The two checks read the text of the code, line by line, to catch a mistake. They do not see: a way to a port that
/// <see cref="WayToAPort"/> does not name, one behind an alias, reflection, <c>using static</c> or a line break in the
/// middle of the name, a serial number that is put together or comes from outside the code (a file, a variable of the
/// environment), and what a program or script does that a test starts. An allowed use is not looked at further: whoever
/// changes what goes into it has to see to it that it stays safe.
/// </para>
/// </summary>
public partial class NoRealBoxTests
{
    private const string MadeUp = "51AB0000"; // the first half of the serial number of every box in the tests

    /// <summary>Of a box that is not used, only refused.</summary>
    private static readonly string[] AlsoMadeUp = ["1122334455FF", "FFFFFFFFFFFF"];

    /// <summary>Each entry allows one use. A second one needs its own, and one that is not used any more has to go.</summary>
    private static readonly (string File, string Use)[] Safe =
    [
        ("LinkTests.cs", "Link.To(Path.DirectorySeparatorChar == '/' ? \"/dev/upbox-no-such-port\" : \"COM0\")"), // no computer has them
        ("LinkTests.cs", "Assert.Throws<ArgumentException>(() => Link.To(address))"), // refused
        ("LinkTests.cs", "new Channel(Link.To(address))"), // tcp:// only
        ("LinkTests.cs", "Link.To(\"tcp://127.0.0.1:\""),
        ("LinkTests.cs", "new SerialLink(\"COM0\")"), // not opened
        ("LinkTests.cs", "SerialLink.FaultOf("), // no link
        ("LinkTests.cs", "SerialLink.FaultOf("),
        ("UsbPortTests.cs", "foreach (UsbPort port in UsbPort.List()) output.WriteLine("), // only looks
        ("SimulatorTests.cs", "Link.To(simulator.Address)"),
        ("HaltSimulatorTests.cs", "Link.To(simulator.Address)"),
        ("RegisteredDriverTests.cs", "var nina = new AscomDriver()"), // after the check that the driver is set to a simulator
        ("RegisteredDriverTests.cs", "open: Route.Open)"),
    ];

    [GeneratedRegex("(?<![0-9A-Fa-f]|[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-)[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")] // not the end of a GUID
    private static partial Regex SerialNumber();

    /// <summary>The library, the ways of the app, and COM, which starts the registered driver. That one uses the box it is set to.</summary>
    [GeneratedRegex(@"\b(ForAnyBox|SerialPort|SerialLink|Link\s*\.\s*To|UsbPort\s*\.\s*List|new\s+BoxWatcher\s*\(\s*\)|BoxWatcher\s+\w+\s*=\s*new\s*\(\s*\)" +
        @"|Route\s*\.\s*Open|AscomDriver(?!\s*\.\s*Setup\b)|GetTypeFromProgID|GetTypeFromCLSID|BindToMoniker|CreateObject|ComObject|DriverAccess)(?!\w)", RegexOptions.IgnoreCase)]
    private static partial Regex WayToAPort();

    [Fact]
    public void The_tests_use_only_made_up_serial_numbers()
    {
        string[] real = [.. Lines().Where(l => SerialNumber().Matches(l.Text).Select(m => m.Value.ToUpperInvariant())
            .Any(s => !s.StartsWith(MadeUp) && !AlsoMadeUp.Contains(s))).Select(l => l.ToString())];
        Assert.True(real.Length == 0, "begin a serial number with " + MadeUp + ", it could be the one of a real box:\n" + string.Join("\n", real));
    }

    [Theory]
    [InlineData("\"0123456789AB\"", true)]
    [InlineData("\"UpBox-0123456789ab\"", true)]
    [InlineData("1209-0001-0123456789AB", true)]
    [InlineData("{6F9619FF-8B86-D011-B42D-0123456789AB}", false)] // a GUID
    [InlineData("0123456789ABCDEF", false)]
    public void A_serial_number_is_found_also_after_a_hyphen(string text, bool isFound) => Assert.Equal(isFound, SerialNumber().IsMatch(text));

    [Fact]
    public void The_tests_open_no_real_port()
    {
        List<(string File, string Use)> left = [.. Safe];
        var unsafeUses = new List<string>();
        foreach (Line line in Lines())
        {
            for (int uses = WayToAPort().Count(line.Text); uses > 0; uses--)
            {
                int entry = left.FindIndex(s => s.File == line.File && line.Text.Contains(s.Use));
                if (entry >= 0) left.RemoveAt(entry);
                else unsafeUses.Add(line.ToString());
            }
        }

        Assert.True(unsafeUses.Count == 0, "this can open the port of a real box:\n" + string.Join("\n", unsafeUses));
        Assert.True(left.Count == 0, "allowed, but not there any more:\n" + string.Join("\n", left));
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
