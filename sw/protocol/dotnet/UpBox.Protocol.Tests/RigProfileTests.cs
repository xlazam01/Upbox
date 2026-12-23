// SPDX-License-Identifier: MIT

using System.Globalization;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

/// <summary>
/// Rig Profile files (docs/PROFILES.md section 2) against files made by Python, see RigProfiles/make_profiles.py.
/// fw/sim/tests/test_profile_files.py compares those of upbox.py with the same files.
/// </summary>
public sealed class RigProfileTests : IDisposable
{
    private static readonly SettingInfo[] Known = TestFile("settings.txt").Split(['\n'], StringSplitOptions.RemoveEmptyEntries)
        .Select(line => SettingInfo.Parse(line)!).ToArray();

    private static readonly byte[] Example = File.ReadAllBytes(TestPath("example.upbox.json"));

    private readonly string folder = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "upbox-" + Guid.NewGuid().ToString("N"))).FullName;

    private string FilePath => Path.Combine(folder, "Esprit 100.upbox.json");

    public void Dispose() => Directory.Delete(folder, recursive: true);

    private static string TestPath(string name, [CallerFilePath] string here = "") => Path.Combine(Path.GetDirectoryName(here)!, "RigProfiles", name);

    private static string TestFile(string name) => File.ReadAllText(TestPath(name));

    private static string VectorCrc(string name) => Regex.Match(TestFile("crc.txt"), "^" + name + " ([0-9A-F]{8})$", RegexOptions.Multiline).Groups[1].Value;

    /// <summary>What a box answers for every setting, its Box Settings too.</summary>
    private static Dictionary<string, string> BoxValues(params (string Key, string Value)[] changes)
    {
        Dictionary<string, string> values = Known.ToDictionary(s => s.Key, s => s.Default);
        values["box.name"] = "Secret shed";
        values["cal.in.gain"] = "10123";
        values["fan.rpm"] = "4321";
        foreach ((string key, string value) in changes) values[key] = value;
        return values;
    }

    private static Dictionary<string, string> ExampleValues() => BoxValues(
        ("dew.1.name", "Main scope"), ("dew.1.offset", "30"), ("mot.1.max", "60000"), ("mot.1.name", "Esprit focuser"),
        ("mot.1.run_ma", "800"), ("po.2.boot", "1"), ("po.2.name", "Camera"), ("po.2.protect", "1"));

    private static string Text(byte[] file) => Encoding.UTF8.GetString(file);

    private static RigProfile Parse(string file) => RigProfile.Parse(Encoding.UTF8.GetBytes(file));

    private static string Small(string settings = "", string host = "", string revision = "3") =>
        "{\n\"format\": \"upbox-profile\",\n\"format_version\": 1,\n\"name\": \"A\",\n\"revision\": " + revision
        + ",\n\"notes\": \"\",\n\"settings\": {" + settings + "},\n\"host\": {" + host + "}\n}\n";

    private static void InCulture(string name, Action test)
    {
        CultureInfo before = CultureInfo.CurrentCulture;
        CultureInfo culture = new(name);
        if (name == "cs-CZ") Assert.Equal(",", culture.NumberFormat.NumberDecimalSeparator);
        culture.NumberFormat.NegativeSign = "~"; // some cultures do not write a plain "-"
        CultureInfo.CurrentCulture = culture;
        try
        {
            test();
        }
        finally
        {
            CultureInfo.CurrentCulture = before;
        }
    }

    [Theory]
    [InlineData("en-US")]
    [InlineData("cs-CZ")]
    public void Files_are_byte_for_byte_those_of_Python(string culture) => InCulture(culture, () =>
    {
        Assert.Equal(Example, RigProfile.Parse(Example).ToBytes());
        foreach (string name in new[] { "texts", "numbers" })
        {
            byte[] file = File.ReadAllBytes(TestPath(name + ".upbox.json"));
            Assert.Equal(file, RigProfile.Parse(file).ToBytes());
        }

        RigProfile made = RigProfile.Create("Esprit 100", Known, BoxValues()).WithSettings(Known, BoxValues(("po.2.boot", "1")))
            .WithSettings(Known, ExampleValues()).WithNotes("Camera on output 2, mount on output 3.");
        Assert.Equal(3, made.Revision);
        made.Write(FilePath);
        Assert.Equal(Example, File.ReadAllBytes(FilePath));
        Assert.DoesNotContain((byte)'\r', Example); // git has not changed the file on checkout
    });

    [Fact]
    public void The_example_of_the_document_is_a_profile()
    {
        Match m = Regex.Match(ProfilesDocument(), "```json\n(.*?)```", RegexOptions.Singleline);
        Assert.Equal(m.Groups[1].Value, Text(Parse(m.Groups[1].Value).ToBytes()));
    }

    [Theory]
    [InlineData("en-US")]
    [InlineData("cs-CZ")]
    public void The_crc_matches_the_test_vector(string culture) => InCulture(culture, () =>
    {
        Assert.Equal("5B372822", VectorCrc("example"));
        Assert.Equal("5B372822", RigProfile.Parse(Example).Crc(Known));
        Assert.Equal("4CFA4671", VectorCrc("defaults"));
        Assert.Equal("4CFA4671", RigProfile.Create("A", Known, BoxValues()).Crc(Known));
    });

    [Fact]
    public void The_crc_counts_missing_settings_as_defaults_and_leaves_out_the_rest()
    {
        RigProfile partial = Parse(Small("\"po.2.protect\": 1, \"po.2.name\": \"Camera\", \"po.2.boot\": 1, \"mot.1.name\": \"Esprit focuser\","
            + " \"mot.1.max\": 60000, \"dew.1.name\": \"Main scope\", \"zz.new\": 5"));
        Assert.Equal(VectorCrc("example"), partial.Crc(Known));
        Assert.Equal(VectorCrc("example"), partial.WithName("Other").WithNotes("other").Crc(Known.Reverse().ToArray()));
    }

    [Fact]
    public void Unknown_host_entries_are_kept_as_they_are()
    {
        const string host = "\n    \"b\": 1.50,\n    \"a\": [\n      1E+3,\n      {\n        \"é\": null\n      }\n    ]\n  ";
        RigProfile profile = Parse(Small(host: host)).WithName("B").WithNotes("n").WithSettings(Known, ExampleValues());
        Assert.EndsWith("  \"host\": {" + host + "}\n}\n", Text(profile.ToBytes()));
    }

    [Fact]
    public void A_file_never_contains_box_data()
    {
        string file = Text(RigProfile.Create("A", Known, BoxValues()).ToBytes());
        Assert.All(Known, s => Assert.Equal(s.Scope == SettingScope.RigProfile, file.Contains("\"" + s.Key + "\"")));
        Assert.DoesNotContain("Secret shed", file);
        Assert.DoesNotContain("10123", file);
        Assert.DoesNotContain("4321", file);
    }

    [Fact]
    public void Every_box_setting_is_refused_in_a_file_without_a_box_at_hand()
    {
        Assert.Contains(Known, s => s.Scope == SettingScope.Box);
        foreach (SettingInfo s in Known.Where(s => s.Scope == SettingScope.Box))
            Assert.Equal(s.Key, Assert.Throws<RigProfileException>(() => Parse(Small("\"" + s.Key + "\": 1"))).Key);

        // the document may name a new kind of Box Setting before the snapshot in settings.txt has it
        string table = ProfilesDocument().Split(["### Box Settings"], StringSplitOptions.None)[1];
        string[] keys = Regex.Matches(table, "^\\| `([a-z.]+)", RegexOptions.Multiline).Cast<Match>().Select(m => m.Groups[1].Value).ToArray();
        Assert.True(keys.Length > 8);
        Assert.All(keys, k => Assert.Contains("belongs to the box", Assert.Throws<RigProfileException>(() => Parse(Small("\"" + k + "\": 1"))).Message));
    }

    [Fact]
    public void A_newer_box_setting_is_not_saved_and_not_loaded()
    {
        SettingInfo[] newer = [.. Known, new("lamp.gain", SettingScope.Box, SettingType.Integer, 0, 9, "1")];
        Dictionary<string, string> values = BoxValues(("lamp.gain", "7"));
        Assert.DoesNotContain("lamp.gain", RigProfile.Create("A", newer, values).Settings.Keys);
        Assert.Equal("lamp.gain", Assert.Single(Parse(Small("\"lamp.gain\": 7")).Check(newer).Problems).Key);
    }

    [Fact]
    public void The_revision_goes_up_only_when_a_setting_changed()
    {
        RigProfile saved = RigProfile.Parse(Example);
        Assert.Equal(3, saved.WithSettings(Known, ExampleValues()).Revision);
        Assert.Equal(3, saved.WithName("Other").WithNotes("other").Revision);
        Assert.Equal(4, saved.WithSettings(Known, BoxValues()).Revision);

        RigProfile partial = Parse(Small("\"po.2.boot\": 1"));
        RigProfile filled = partial.WithSettings(Known, BoxValues(("po.2.boot", "1")));
        Assert.Equal((3, 117), (filled.Revision, filled.Settings.Count)); // the missing ones had the same values as defaults
    }

    [Fact]
    public void Settings_of_newer_firmware_are_listed_and_kept()
    {
        RigProfile profile = Parse(Small("\"zz.new\": 5, \"po.2.boot\": 1"));
        RigProfileCheck check = profile.Check(Known);
        Assert.True(check.IsLoadable);
        Assert.Equal(["zz.new"], check.UnknownKeys);
        Assert.Equal(Known.Where(s => s.Scope == SettingScope.RigProfile && s.Key != "po.2.boot").Select(s => s.Key), check.MissingKeys);
        Assert.Equal("5", profile.WithSettings(Known, BoxValues()).Settings["zz.new"]);
    }

    [Theory]
    [InlineData("\"mot.1.run_ma\": 1101", "mot.1.run_ma", "1101 is not possible, only 50 to 1100")]
    [InlineData("\"mot.1.run_ma\": -1", "mot.1.run_ma", "50 to 1100")]
    [InlineData("\"mot.1.run_ma\": \"800\"", "mot.1.run_ma", "whole number")]
    [InlineData("\"po.2.boot\": 2", "po.2.boot", "0 to 1")]
    [InlineData("\"po.2.name\": 5", "po.2.name", "text")]
    [InlineData("\"po.2.name\": \"sixteen letters!\"", "po.2.name", "0 to 15 characters")]
    public void A_value_the_box_would_refuse_is_a_problem_with_its_key(string setting, string key, string reason)
    {
        RigProfileCheck check = Parse(Small(setting)).Check(Known);
        Assert.False(check.IsLoadable);
        RigProfileProblem problem = Assert.Single(check.Problems);
        Assert.Equal(key, problem.Key);
        Assert.StartsWith(key + ": ", problem.Message);
        Assert.Contains(reason, problem.Message);
    }

    [Theory]
    [InlineData("mot.1.run_ma", "")]
    [InlineData("mot.1.run_ma", "1101")]
    [InlineData("mot.1.run_ma", "0800")]
    [InlineData("po.2.name", "a,b")]
    [InlineData("po.2.name", null)]
    public void A_wrong_answer_of_a_box_is_not_saved(string key, string? value)
    {
        Dictionary<string, string> values = BoxValues();
        if (value == null) values.Remove(key);
        else values[key] = value;
        Assert.Equal(key, Assert.Throws<RigProfileException>(() => RigProfile.Create("A", Known, values)).Key);
    }

    [Fact]
    public void Profiles_are_compared_setting_by_setting()
    {
        RigProfile before = Parse(Small("\"po.2.boot\": 1, \"led.on\": 1, \"zz.new\": 5"));
        RigProfile after = Parse(Small("\"po.2.boot\": 0, \"dew.1.max\": 50"));
        Assert.Equal([new("dew.1.max", "100", "50"), new("po.2.boot", "1", "0"), new("zz.new", "5", null)], before.DifferencesTo(after, Known));
        Assert.Equal([new("dew.1.max", null, "50"), new("led.on", "1", null), new("po.2.boot", "1", "0"), new("zz.new", "5", null)], before.DifferencesTo(after));
        Assert.Empty(RigProfile.Parse(Example).DifferencesTo(RigProfile.Create("B", Known, ExampleValues()), Known));
    }

    [Fact]
    public void A_file_that_was_cut_short_is_refused_wherever_it_ends()
    {
        for (int length = 0; length < Example.Length - 2; length++) // without its last line end it is still complete
        {
            var e = Assert.Throws<RigProfileException>(() => RigProfile.Parse(Example.Take(length).ToArray()));
            Assert.Equal(1 + Example.Take(length).Count(b => b == '\n'), e.Line);
            Assert.StartsWith("Line " + e.Line + ": ", e.Message);
        }
    }

    [Theory]
    [InlineData("\"revision\": 3,", "\"revision\": 3", 6)] // a comma is missing, seen on the next line
    [InlineData("\"name\": \"Esprit 100\",", "<<<<<<< HEAD", 4)] // left by a git conflict
    [InlineData("\"revision\": 3,", "\"revision\": 03,", 5)]
    [InlineData("\"revision\": 3,", "\"revision\": NaN,", 5)]
    [InlineData("\"Esprit 100\"", "\"Esprit\n100\"", 4)]
    [InlineData("\"Esprit 100\"", "\"Esprit\\x100\"", 4)]
    [InlineData("\"Esprit 100\"", "\"\\ud83d\"", 4)]
    [InlineData("\"Esprit 100\"", "\"\0\0\0\"", 4)]
    [InlineData("\"dew.1.fallback\": 30", "\"dew.1.boot\": 30", 9)] // twice
    [InlineData("\"host\": {}\n}", "\"host\": {}\n}\n}", 128)]
    public void A_damaged_file_is_refused_with_the_line(string good, string bad, int line)
    {
        string file = Text(Example);
        Assert.Contains(good, file);
        var e = Assert.Throws<RigProfileException>(() => Parse(file.Replace(good, bad)));
        Assert.Equal((line, (string?)null), (e.Line, e.Key));
        Assert.StartsWith("Line " + line + ": ", e.Message);
    }

    [Fact]
    public void A_file_that_is_not_utf_8_is_refused_with_the_line()
    {
        byte[] file = Example.ToArray();
        file[Array.IndexOf(file, (byte)'E')] = 0xE9; // é in the Windows code page
        Assert.Equal(4, Assert.Throws<RigProfileException>(() => RigProfile.Parse(file)).Line);
    }

    [Fact]
    public void A_file_with_endless_levels_is_refused() =>
        Assert.Equal(1, Assert.Throws<RigProfileException>(() => Parse(new string('[', 100000))).Line);

    [Theory]
    [InlineData("format")]
    [InlineData("format_version")]
    [InlineData("name")]
    [InlineData("revision")]
    [InlineData("notes")]
    [InlineData("settings")]
    [InlineData("host")]
    public void A_missing_field_is_named(string field)
    {
        var e = Assert.Throws<RigProfileException>(() => Parse(Small().Replace("\"" + field + "\":", "\"x\":")));
        // another name in its place: the unknown one is reported, except for the two that are looked at first
        Assert.Equal(field.StartsWith("format") ? field : "x", e.Key);

        string without = string.Join(",\n", Regex.Split(Small().Substring(1, Small().Length - 3).Trim(), ",\n").Where(l => !l.StartsWith("\"" + field + "\"")));
        e = Assert.Throws<RigProfileException>(() => Parse("{" + without + "}"));
        Assert.Equal((field, field + ": is missing."), (e.Key, e.Message));
    }

    [Theory]
    [InlineData("\"upbox-profile\"", "\"other\"", "format")]
    [InlineData("\"format_version\": 1", "\"format_version\": 2", "format_version")]
    [InlineData("\"format_version\": 1", "\"format_version\": \"1\"", "format_version")]
    [InlineData("\"A\"", "\"\"", "name")]
    [InlineData("\"A\"", "\"Refraktor č. 1\"", "name")]
    [InlineData("\"A\"", "\"twenty-five characters ..\"", "name")]
    [InlineData("\"A\"", "5", "name")]
    [InlineData("\"revision\": 3", "\"revision\": 0", "revision")]
    [InlineData("\"revision\": 3", "\"revision\": 1.5", "revision")]
    [InlineData("\"revision\": 3", "\"revision\": 1.0", "revision")]
    [InlineData("\"notes\": \"\"", "\"notes\": null", "notes")]
    [InlineData("\"settings\": {}", "\"settings\": []", "settings")]
    [InlineData("\"host\": {}", "\"host\": 1", "host")]
    [InlineData("\"host\": {}", "\"host\": {}, \"serial\": \"51AB00000001\"", "serial")]
    [InlineData("\"settings\": {}", "\"settings\": {\"po.2.boot\": true}", "po.2.boot")]
    [InlineData("\"settings\": {}", "\"settings\": {\"dew.1.max\": 50.0}", "dew.1.max")]
    [InlineData("\"settings\": {}", "\"settings\": {\"dew.1.max\": 99999999999}", "dew.1.max")]
    [InlineData("\"settings\": {}", "\"settings\": {\"fp.open\": -0}", "fp.open")]
    [InlineData("\"settings\": {}", "\"settings\": {\"po.2.name\": \"1#:61,1,0,F\"}", "po.2.name")]
    [InlineData("\"settings\": {}", "\"settings\": {\"a=b\": 1}", "\"a=b\"")]
    public void A_wrong_field_is_refused_with_its_key(string good, string bad, string key)
    {
        Assert.Contains(good, Small());
        var e = Assert.Throws<RigProfileException>(() => Parse(Small().Replace(good, bad)));
        Assert.Contains(key.Trim('"'), e.Key);
        Assert.StartsWith(key + ": ", e.Message);
    }

    [Fact]
    public void A_file_edited_on_Windows_is_read()
    {
        byte[] edited = [0xEF, 0xBB, 0xBF, .. Encoding.UTF8.GetBytes(Text(Example).Replace("\n", "\r\n"))];
        Assert.Equal(Example, RigProfile.Parse(edited).ToBytes());
    }

    [Fact]
    public void Writing_replaces_the_file_and_leaves_nothing_else()
    {
        File.WriteAllText(FilePath, "damaged");
        RigProfile.Parse(Example).Write(FilePath);
        Assert.Equal(Example, File.ReadAllBytes(FilePath));
        Assert.Equal([FilePath], Directory.GetFiles(folder));
        Assert.Equal("Esprit 100", RigProfile.Read(FilePath).Name);
    }

    [Fact]
    public void Writing_an_unchanged_profile_leaves_the_file_as_it_was()
    {
        byte[] checkedOut = Encoding.UTF8.GetBytes(Text(Example).Replace("\n", "\r\n")); // git with core.autocrlf
        File.WriteAllBytes(FilePath, checkedOut);
        RigProfile.Read(FilePath).WithSettings(Known, ExampleValues()).Write(FilePath);
        Assert.Equal(checkedOut, File.ReadAllBytes(FilePath));
    }

    [Fact]
    public void A_write_that_fails_leaves_the_old_file()
    {
        File.WriteAllBytes(FilePath, Example);
        RigProfile changed = RigProfile.Parse(Example).WithNotes("changed");
        if (Path.DirectorySeparatorChar == '\\') // elsewhere an open file can be replaced
        {
            using (new FileStream(FilePath, FileMode.Open, FileAccess.Read, FileShare.Read))
                Assert.ThrowsAny<IOException>(() => changed.Write(FilePath));
        }

        Assert.ThrowsAny<IOException>(() => changed.Write(Path.Combine(folder, "missing", "A.upbox.json")));
        Assert.Equal(Example, File.ReadAllBytes(FilePath));
        Assert.Equal([FilePath], Directory.GetFiles(folder));
    }

    [Fact]
    public void A_name_or_note_that_does_not_fit_a_file_is_refused()
    {
        RigProfile profile = RigProfile.Parse(Example);
        Assert.Equal("name", Assert.Throws<RigProfileException>(() => profile.WithName("")).Key);
        Assert.Equal("notes", Assert.Throws<RigProfileException>(() => profile.WithNotes("\ud83d")).Key);
    }

    [SimulatorFact]
    public async Task The_settings_of_a_box_become_a_file()
    {
        using var simulator = new Simulator();
        using BoxSession session = BoxSession.ForSimulator(simulator.Address);
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000), session.Snapshot.Problem);
        Assert.True((await session.Settings.SetAsync("box.name", "Secret shed")).IsDone);
        Assert.True((await session.Settings.SetAsync("po.2.name", "Camera")).IsDone);

        IReadOnlyList<SettingInfo> known = (await session.Settings.ListAsync()).Value!;
        var values = new Dictionary<string, string>();
        foreach (SettingInfo s in known) values[s.Key] = (await session.Settings.GetAsync(s.Key)).Value!;
        RigProfile.Create("Simulated rig", known, values).Write(FilePath);

        RigProfile read = RigProfile.Read(FilePath);
        RigProfileCheck check = read.Check(known);
        Assert.Empty(check.Problems);
        Assert.Empty(check.MissingKeys);
        Assert.Empty(check.UnknownKeys);
        Assert.Equal([new("po.2.name", "", "Camera")], Parse(Small()).DifferencesTo(read, known));
        Assert.DoesNotContain("Secret shed", File.ReadAllText(FilePath));
        Assert.DoesNotContain(session.Snapshot.Identity!.Serial, File.ReadAllText(FilePath));
        session.Disconnect();
    }

    private static string ProfilesDocument([CallerFilePath] string here = "")
    {
        DirectoryInfo? dir = new(Path.GetDirectoryName(here)!);
        while (dir != null && !File.Exists(Path.Combine(dir.FullName, "docs", "PROFILES.md"))) dir = dir.Parent;
        return File.ReadAllText(Path.Combine(dir!.FullName, "docs", "PROFILES.md")).Replace("\r\n", "\n");
    }
}
