// SPDX-License-Identifier: GPL-3.0-or-later

using System.Text;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The folder with the files, without the window.</summary>
public sealed class ProfileLibraryTests : IDisposable
{
    private readonly Folder folder = new();

    private ProfileLibrary Library => new(folder.Path, isUsual: false);

    public void Dispose() => folder.Dispose();

    /// <summary>A file as a person writes it, with one setting.</summary>
    internal static string Text(string name, string settings = "\"po.2.name\": \"Camera\"", int revision = 3) =>
        "{\n  \"format\": \"upbox-profile\",\n  \"format_version\": 1,\n  \"name\": \"" + name + "\",\n  \"revision\": " + revision
        + ",\n  \"notes\": \"\",\n  \"settings\": {\n    " + settings + "\n  },\n  \"host\": {\n    \"sky\": 1.50\n  }\n}\n";

    private string Put(string fileName, string text)
    {
        string path = Path.Combine(folder.Path, fileName);
        File.WriteAllText(path, text);
        return path;
    }

    private string[] Names() => [.. Directory.GetFiles(folder.Path).Select(p => Path.GetFileName(p)).Order(StringComparer.Ordinal)];

    [Fact]
    public void A_damaged_file_is_listed_with_its_problem_among_the_others()
    {
        Put("b.upbox.json", Text("Esprit 100"));
        Put("a.UPBOX.JSON", Text("RASA"));
        Put("cut.upbox.json", Text("Cut")[..60]);
        Put("empty.upbox.json", "");
        Put("binary.upbox.json", "\0\0\0");
        Put("future.upbox.json", Text("Future").Replace("_version\": 1", "_version\": 2"));
        Put("huge.upbox.json", new string(' ', 2_000_000));
        Put("notes.txt", "not a profile");
        Put("b.upbox.json.1234.tmp", "half of a file");
        Directory.CreateDirectory(Path.Combine(folder.Path, "folder.upbox.json"));
        using var locked = OperatingSystem.IsWindows()
            ? new FileStream(Put("locked.upbox.json", Text("Locked")), FileMode.Open, FileAccess.ReadWrite, FileShare.None) : null;

        IReadOnlyList<ProfileFile> files = Library.List();
        Assert.Equal(["Esprit 100", "RASA"], files.Where(f => f.Profile != null).Select(f => f.Profile!.Name));
        ProfileFile[] damaged = [.. files.Where(f => f.Profile == null)];
        Assert.Equal(locked == null ? 5 : 6, damaged.Length);
        Assert.All(damaged, f => Assert.NotEqual("", f.Problem));
        Assert.StartsWith("Line ", damaged.Single(f => f.FileName == "cut.upbox.json").Problem);
        Assert.StartsWith("format_version: ", damaged.Single(f => f.FileName == "future.upbox.json").Problem);
    }

    [Fact]
    public void Only_the_usual_folder_may_be_missing()
    {
        string missing = Path.Combine(folder.Path, "a", "b");
        Assert.Empty(new ProfileLibrary(missing, isUsual: true).List());
        Assert.False(Directory.Exists(missing)); // looking makes nothing
        Assert.ThrowsAny<IOException>(() => new ProfileLibrary(missing, isUsual: false).List());
        Assert.ThrowsAny<IOException>(() => new ProfileLibrary(missing, isUsual: false).Add(RigProfile.Parse(Encoding.UTF8.GetBytes(Text("A")))));
        Assert.True(File.Exists(new ProfileLibrary(missing, isUsual: true).Add(RigProfile.Parse(Encoding.UTF8.GetBytes(Text("A"))))));
    }

    [Theory]
    [InlineData("Esprit 100", "Esprit 100.upbox.json")]
    [InlineData("f/4 \"fast\" <new>?*\\", "f_4 _fast_ _new____.upbox.json")]
    [InlineData("..\\..\\x", "_.._.._x.upbox.json")]
    [InlineData("con", "_con.upbox.json")]
    [InlineData("COM1.x", "_COM1.x.upbox.json")]
    [InlineData("  ", "_.upbox.json")]
    public void The_file_is_named_after_the_rig_and_possible_everywhere(string name, string expected) => Assert.Equal(expected, ProfileLibrary.FileNameOf(name));

    [Fact]
    public void A_new_file_never_replaces_another_one()
    {
        string path = Put("ESPRIT 100.upbox.json", "damaged");
        var e = Assert.Throws<ProfileLibraryException>(() => Library.Add(RigProfile.Parse(Encoding.UTF8.GetBytes(Text("Esprit 100")))));
        Assert.True(e.IsAboutName);
        Assert.Equal("damaged", File.ReadAllText(path));
    }

    [Fact]
    public void Renaming_changes_name_and_file_and_nothing_else()
    {
        Put("old.upbox.json", Text("Esprit 100"));
        string path = Library.Rename(Library.List()[0], "Esprit 120");
        Assert.Equal(["Esprit 120.upbox.json"], Names());
        Assert.Equal(Text("Esprit 120"), File.ReadAllText(path));

        // only capitals: the same file for Windows
        Library.Rename(Library.List()[0], "ESPRIT 120");
        Assert.Equal(["ESPRIT 120.upbox.json"], Names());
        Assert.Equal("ESPRIT 120", Library.List()[0].Profile!.Name);
    }

    [Fact]
    public void Renaming_to_a_name_in_use_or_an_impossible_one_changes_nothing()
    {
        Put("A.upbox.json", Text("A"));
        Put("B.upbox.json", "damaged");
        ProfileFile a = Library.List().Single(f => f.Profile != null);
        Assert.True(Assert.Throws<ProfileLibraryException>(() => Library.Rename(a, "b")).IsAboutName);
        Assert.Equal("name", Assert.Throws<RigProfileException>(() => Library.Rename(a, "a,b")).Key);
        Assert.Equal(["A.upbox.json", "B.upbox.json"], Names());
        Assert.Equal((Text("A"), "damaged"), (File.ReadAllText(a.Path), File.ReadAllText(Path.Combine(folder.Path, "B.upbox.json"))));
    }

    [Fact]
    public void A_file_that_another_program_changed_is_left_alone()
    {
        string path = Put("A.upbox.json", Text("A"));
        ProfileFile seen = Library.List()[0];
        string pulled = Text("A", revision: 9);
        File.WriteAllText(path, pulled); // git pull
        Assert.Throws<ProfileLibraryException>(() => ProfileLibrary.Update(seen, seen.Profile!.WithNotes("mine")));
        Assert.Throws<ProfileLibraryException>(() => Library.Rename(seen, "B"));
        File.Delete(path);
        Assert.Throws<ProfileLibraryException>(() => ProfileLibrary.Update(seen, seen.Profile!.WithNotes("mine")));
        Assert.Empty(Names());
    }
}
