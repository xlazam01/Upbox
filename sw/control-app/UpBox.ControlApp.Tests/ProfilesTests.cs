// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Automation.Peers;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Input;
using Avalonia.Threading;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

public class ProfilesTests
{
    internal static readonly SettingInfo[] Known =
    [
        new("box.name", SettingScope.Box, SettingType.Text, 0, 15, ""),
        new("dew.1.boot", SettingScope.RigProfile, SettingType.Integer, 0, 2, "0"),
        new("dew.1.offset", SettingScope.RigProfile, SettingType.Integer, 0, 200, "30"),
        new("po.2.name", SettingScope.RigProfile, SettingType.Text, 0, 15, ""),
    ];

    private static int schema = 500000;

    /// <summary>Gives the box these running values, with the right CRC, and the name and revision of a profile.</summary>
    internal static void Script(ScriptedBox box, string camera, string offset = "30", string active = ",", string modified = "0")
    {
        Dictionary<string, string> values = new() { ["box.name"] = "Garden rig", ["dew.1.boot"] = "2", ["dew.1.offset"] = offset, ["po.2.name"] = camera };
        foreach ((string key, string value) in values) box.Answers[":51," + key + "#"] = value;
        for (int i = 0; i < Known.Length; i++)
        {
            SettingInfo s = Known[i];
            box.Answers[":53," + i + "#"] = string.Join(",", s.Key, s.Scope == SettingScope.Box ? "B" : "P", s.Type == SettingType.Text ? "t" : "i", s.Min, s.Max, s.Default);
        }

        box.Answers[":57#"] = "F," + active + "," + RigProfile.Create("x", Known, values).Crc(Known) + "," + modified + ",1";
        box.Answers.TryAdd(":50#", "N," + Known.Length + "," + Interlocked.Increment(ref schema)); // the library remembers a list per schema
    }

    internal static async Task<(Rig Rig, ProfilesViewModel Page)> Open(Folder folder, ScriptedBox? box, Func<BoxTarget, IBoxSession>? open = null)
    {
        var rig = new Rig(new(box == null ? null : BoxTarget.Simulator(box.Address)), folder.Path, open);
        Directory.CreateDirectory(rig.ProfileFolder);
        if (box != null) await rig.UntilConnected();
        return (rig, await Go(rig));
    }

    internal static async Task<ProfilesViewModel> Go(Rig rig)
    {
        var page = (ProfilesViewModel)rig.Shell.Pages.Single(p => p.Key == "profiles");
        rig.Shell.SelectedPage = page;
        await Idle(page);
        return page;
    }

    private static Task Idle(ProfilesViewModel page) => Rig.Until(() => page.ReadAgainCommand.CanExecute(null), "the end of the action");

    /// <summary>Clicks a button and waits until its work is done.</summary>
    internal static async Task Do(Rig rig, ProfilesViewModel page, string button)
    {
        await Idle(page);
        rig.Window.UpdateLayout();
        rig.Window.GetVisualDescendants().OfType<Button>().Single(b => b.IsEffectivelyVisible && b.Content as string == button).BringIntoView();
        Draw(rig);
        rig.Click(button);
        await Idle(page);
        Draw(rig);
    }

    private static void Draw(Rig rig)
    {
        rig.Window.UpdateLayout();
        Dispatcher.UIThread.RunJobs();
        AvaloniaHeadlessPlatform.ForceRenderTimerTick(); // the mouse hits what was drawn last
    }

    internal static T Named<T>(Rig rig, string name)
        where T : Control
    {
        rig.Window.UpdateLayout();
        return rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
    }

    internal static async Task Type(Rig rig, string box, string text)
    {
        var field = Named<TextBox>(rig, box);
        field.BringIntoView();
        Draw(rig);
        field.Focus();
        await Rig.Until(() => field.IsFocused, "the field");
        field.SelectAll();
        rig.Window.KeyTextInput(text);
    }

    internal static string Put(Rig rig, string fileName, string text)
    {
        string path = Path.Combine(rig.ProfileFolder, fileName);
        File.WriteAllText(path, text);
        return path;
    }

    private static string[] FilesOf(Rig rig) => [.. Directory.GetFiles(rig.ProfileFolder).Select(p => Path.GetFileName(p)).Order(StringComparer.Ordinal)];

    [AvaloniaFact]
    public async Task The_box_becomes_a_file_named_after_the_rig_and_the_box_is_not_changed()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), folder.Path);
        await rig.UntilConnected();
        ProfilesViewModel page = await Go(rig);
        Assert.Equal(ProfileTexts.Empty, Named<TextBlock>(rig, "EmptyText").Text);
        Assert.False(Directory.Exists(rig.ProfileFolder));
        await Rig.Until(() => page.ActiveText == ProfileTexts.NoneLoaded, "the profile of the box");

        await Do(rig, page, ProfileTexts.SaveNew);
        await Type(rig, "NameBox", "a,b");
        await Do(rig, page, ProfileTexts.Ok);
        Assert.Equal(ProfileTexts.BadName, page.NameProblem);
        Assert.False(Directory.Exists(rig.ProfileFolder));

        await Type(rig, "NameBox", "Esprit 100");
        rig.Window.KeyPressQwerty(PhysicalKey.Enter, RawInputModifiers.None);
        await Rig.Until(() => page.Result != "", "the result");
        await Idle(page);
        Assert.Equal((ProfileTexts.Saved("Esprit 100", 1, "Esprit 100.upbox.json"), false), (page.Result, page.IsResultBad));
        Assert.Equal(["Esprit 100.upbox.json"], FilesOf(rig));
        Assert.Equal(("Esprit 100", ""), (page.Selected!.Name, page.NameTitle));
        Assert.Equal(new Dictionary<string, string> { ["dew.1.boot"] = "2", ["dew.1.offset"] = "30", ["po.2.name"] = "Camera" }, page.Selected.Profile!.Settings);
        Assert.DoesNotContain(box.Received, c => c.StartsWith(":52") || c.StartsWith(":54") || c is ":23#" or ":24#");
        Assert.DoesNotContain(rig.Log.Lines, l => l.Contains(folder.Path) || l.Contains("Esprit"));

        // the same name again
        await Do(rig, page, ProfileTexts.SaveNew);
        await Type(rig, "NameBox", "esprit 100");
        await Do(rig, page, ProfileTexts.Ok);
        Assert.Equal(ProfileTexts.NameTaken("esprit 100.upbox.json"), page.NameProblem);
        Assert.Single(FilesOf(rig));
    }

    [AvaloniaTheory]
    [InlineData("0", 3)]
    [InlineData("1", 4)]
    public async Task A_copy_of_the_profile_in_the_box_keeps_its_revision(string modified, int revision)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera", active: "Esprit 100,3", modified: modified);
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            await Rig.Until(() => page.ActiveText.StartsWith("The box runs with Esprit 100, revision 3."), "the profile of the box");
            Assert.Equal(modified == "1", page.ActiveText.Contains("changed"));
            await Do(rig, page, ProfileTexts.SaveNew);
            Assert.Equal("Esprit 100", page.NewName);
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(revision, page.Selected!.Profile!.Revision);
        }
    }

    [AvaloniaFact]
    public async Task Saving_without_a_change_leaves_the_file_byte_for_byte()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            // as git may give it, with the line ends of Windows
            string text = ProfileLibraryTests.Text("Esprit 100", "\"dew.1.boot\": 2,\n    \"dew.1.offset\": 30,\n    \"po.2.name\": \"Camera\",\n    \"zz.new\": 5").Replace("\n", "\r\n");
            string path = Put(rig, "my rig.upbox.json", text);
            DateTime old = new(2020, 1, 1, 0, 0, 0, DateTimeKind.Utc);
            File.SetLastWriteTimeUtc(path, old);
            await Do(rig, page, Texts.ReadAgain);

            await Do(rig, page, ProfileTexts.SaveOver);
            Assert.Equal((ProfileTexts.AlreadySaved, false), (page.Result, page.IsResultBad));
            Assert.Null(page.Comparison);
            await Do(rig, page, ProfileTexts.Rename);
            await Do(rig, page, ProfileTexts.Ok); // the same name
            Assert.Equal(["my rig.upbox.json"], FilesOf(rig));
            Assert.Equal((text, old), (File.ReadAllText(path), File.GetLastWriteTimeUtc(path)));
        }
    }

    [AvaloniaFact]
    public async Task An_update_shows_the_changes_first_and_writes_only_after_a_yes()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Guider", "45");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            string text = ProfileLibraryTests.Text("Esprit 100", "\"dew.1.boot\": 0,\n    \"po.2.name\": \"Camera\",\n    \"zz.new\": 5");
            string path = Put(rig, "Esprit 100.upbox.json", text);
            await Do(rig, page, Texts.ReadAgain);

            await Do(rig, page, ProfileTexts.SaveOver);
            Assert.Equal(
            [
                new("po.2.name", "Power Output 2", "Name", "Camera", "Guider"),
                new("dew.1.boot", "Dew Channel 1", "Mode at power-up", "Off", "Automatic"),
                new("dew.1.offset", "Dew Channel 1", "Above the dew point", "3.0 °C (default, not in the file)", "4.5 °C"),
            ], page.Comparison!.Rows);
            Assert.Contains("1 setting that the file left out", page.Comparison.Summary);
            await Do(rig, page, Texts.Cancel);
            Assert.Null(page.Comparison);
            Assert.Equal(text, File.ReadAllText(path));

            await Do(rig, page, ProfileTexts.SaveOver);
            await Do(rig, page, ProfileTexts.SaveRevision(4));
            Assert.Equal(ProfileTexts.Saved("Esprit 100", 4, "Esprit 100.upbox.json"), page.Result);
            Assert.Equal(ProfileLibraryTests.Text("Esprit 100", "\"dew.1.boot\": 2,\n    \"dew.1.offset\": 45,\n    \"po.2.name\": \"Guider\",\n    \"zz.new\": 5", 4),
                File.ReadAllText(path)); // the unknown setting and the host entry are kept
        }
    }

    [AvaloniaFact]
    public async Task A_file_that_git_changed_meanwhile_is_not_overwritten()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Guider");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            string path = Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.SaveOver);
            string pulled = ProfileLibraryTests.Text("A", revision: 9);
            File.WriteAllText(path, pulled);
            await Do(rig, page, ProfileTexts.SaveRevision(4));
            Assert.True(page.IsResultBad);
            Assert.Contains(ProfileTexts.ChangedMeanwhile("A.upbox.json"), page.Result);
            Assert.Equal(pulled, File.ReadAllText(path));
            Assert.Equal((9, null), (page.Selected!.Profile!.Revision, page.Comparison));
        }
    }

    [AvaloniaFact]
    public async Task A_damaged_file_does_not_break_the_list()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            string half = ProfileLibraryTests.Text("Half")[..50];
            string path = Put(rig, "half.upbox.json", half);
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "Z.upbox.json", ProfileLibraryTests.Text("Z"));
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal(["A", "half.upbox.json", "Z"], page.Entries.Select(e => e.Name));
            Assert.Equal([ProfileTexts.TheBox, "Z"], page.Others.Select(o => o.Name));

            // what a screen reader says
            var list = Named<ListBox>(rig, "ProfileList");
            Assert.Equal(["A, Revision 3", "half.upbox.json, " + ProfileTexts.Damaged, "Z, Revision 3"],
                page.Entries.Select(e => ControlAutomationPeer.CreatePeerForElement(list.ContainerFromItem(e)!).GetName()));

            page.Selected = page.Entries[1];
            Assert.StartsWith("Line ", Named<SelectableTextBlock>(rig, "DamagedText").Text);
            Assert.True(Named<SelectableTextBlock>(rig, "DamagedText").IsEffectivelyVisible);
            Assert.False(page.RenameCommand.CanExecute(null) || page.DuplicateCommand.CanExecute(null) || page.UpdateCommand.CanExecute(null)
                || page.CompareCommand.CanExecute(null) || page.SaveNotesCommand.CanExecute(null));
            Assert.Equal(half, File.ReadAllText(path));

            File.WriteAllText(path, ProfileLibraryTests.Text("Half")); // corrected in an editor
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal(("Half", false), (page.Selected.Name, page.Selected.IsDamaged));
        }
    }

    [AvaloniaFact]
    public async Task Profiles_are_compared_without_a_box_and_with_it()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A", "\"dew.1.offset\": 45,\n    \"zz.new\": 5"));
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B", "\"dew.1.offset\": 30,\n    \"po.2.name\": \"\""));
            await Do(rig, page, Texts.ReadAgain);
            Assert.False(page.CompareCommand.CanExecute(null)); // no box
            page.Other = page.Others[1];
            await Do(rig, page, ProfileTexts.Compare);
            Assert.Equal(("A", "B"), (page.Comparison!.LeftTitle, page.Comparison.RightTitle));
            Assert.Equal(
            [
                ("po.2.name", ProfileTexts.NotThere, ProfileTexts.EmptyValue), ("dew.1.offset", "4.5 °C", "3.0 °C"), ("zz.new", "5", ProfileTexts.NotThere),
            ], page.Comparison.Rows.Select(r => (r.Key, r.Left, r.Right)));
            Assert.Equal(ProfileTexts.Differences(3), Named<TextBlock>(rig, "SummaryText").Text);

            using var box = new ScriptedBox();
            Script(box, "", "45");
            rig.Link.Connect(BoxTarget.Simulator(box.Address));
            Assert.Null(page.Comparison); // it could have been with the box before
            await rig.UntilConnected();
            page.Other = page.Others[0];
            await Do(rig, page, ProfileTexts.Compare);
            Assert.Equal([("dew.1.boot", "Off (default, not in the file)", "Automatic"), ("zz.new", "5", ProfileTexts.NotThere)],
                page.Comparison!.Rows.Select(r => (r.Key, r.Left, r.Right)));
            page.Selected = page.Entries[1];
            Assert.Null(page.Comparison);
        }
    }

    /// <summary>Without the list a setting that only one file has would be a difference, also at its default (#511).</summary>
    [AvaloniaFact]
    public async Task Two_files_compared_during_the_readout_wait_for_the_list()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera");
        using var isComparing = new ManualResetEventSlim();
        box.Swallows = c =>
        {
            if (c == ":53,3#") isComparing.Wait(500); // the last of the list; the app waits for 1 s
            return false;
        };
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B", "\"po.2.name\": \"Camera\", \"dew.1.offset\": 30"));
            await Do(rig, page, Texts.ReadAgain);
            page.Other = page.Others[1];
            page.ReadAgainCommand.CanExecuteChanged += (_, _) =>
            {
                if (!page.ReadAgainCommand.CanExecute(null)) isComparing.Set();
            };
            rig.Link.Connect(BoxTarget.Simulator(box.Address));
            await rig.UntilConnected();
            await Do(rig, page, ProfileTexts.Compare);
            Assert.NotNull(rig.Link.Settings.List);
            Assert.Empty(page.Comparison!.Rows);
        }
    }

    [AvaloniaFact]
    public async Task Rename_duplicate_and_notes_change_the_right_file()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B"));
            await Do(rig, page, Texts.ReadAgain);

            await Do(rig, page, ProfileTexts.Duplicate);
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(ProfileTexts.NameTaken("A.upbox.json"), page.NameProblem);
            await Type(rig, "NameBox", " C ");
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(["A.upbox.json", "B.upbox.json", "C.upbox.json"], FilesOf(rig));
            Assert.Equal(ProfileLibraryTests.Text("C"), File.ReadAllText(page.Selected!.File.Path));

            await Do(rig, page, ProfileTexts.Rename);
            await Type(rig, "NameBox", "D");
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(["A.upbox.json", "B.upbox.json", "D.upbox.json"], FilesOf(rig));
            Assert.Equal(("D", ProfileTexts.Renamed("D", "D.upbox.json")), (page.Selected!.Name, page.Result));

            // notes wait in their field until they are saved
            await Type(rig, "NotesBox", "Camera on output 2.");
            page.Selected = page.Entries[0];
            Draw(rig);
            Assert.False(page.SaveNotesCommand.CanExecute(null));
            Assert.Equal("", page.Selected.Notes);
            Put(rig, "D.upbox.json", ProfileLibraryTests.Text("D", revision: 8)); // changed elsewhere
            await Do(rig, page, Texts.ReadAgain);
            page.Selected = page.Entries.Single(e => e.Name == "D");
            page.Selected.Notes += "\r\nSecond line.";
            await Do(rig, page, ProfileTexts.SaveNotes);
            Assert.Equal(ProfileLibraryTests.Text("D", revision: 8).Replace("\"notes\": \"\"", "\"notes\": \"Camera on output 2.\\nSecond line.\""),
                File.ReadAllText(page.Selected.File.Path));
            Assert.False(page.SaveNotesCommand.CanExecute(null));
        }
    }

    [AvaloniaFact]
    public async Task Notes_that_are_not_saved_survive_a_rename()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "a_b.upbox.json", ProfileLibraryTests.Text("a/b"));
            await Do(rig, page, Texts.ReadAgain);
            await Type(rig, "NotesBox", "typed, not saved");
            foreach (string name in new[] { "a?b", "C" }) // the first one keeps the name of the file
            {
                await Do(rig, page, ProfileTexts.Rename);
                await Type(rig, "NameBox", name);
                await Do(rig, page, ProfileTexts.Ok);
                Assert.Equal((name, "typed, not saved"), (page.Selected!.Name, Named<TextBox>(rig, "NotesBox").Text));
                Assert.Equal("", page.Selected.Profile!.Notes);
                Assert.True(page.SaveNotesCommand.CanExecute(null));
            }

            // they went with the profile: another file with the old name does not get them
            Put(rig, "a_b.upbox.json", ProfileLibraryTests.Text("a/b"));
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal([("a/b", ""), ("C", "typed, not saved")], page.Entries.Select(e => (e.Name, e.Notes)));
        }
    }

    [AvaloniaFact]
    public async Task Notes_that_are_not_saved_survive_a_folder_or_file_that_cannot_be_read_and_another_folder()
    {
        using var folder = new Folder();
        string other = Directory.CreateDirectory(Path.Combine(folder.Path, "rigs")).FullName;
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            string stick = Directory.CreateDirectory(Path.Combine(folder.Path, "stick")).FullName, path = Path.Combine(stick, "A.upbox.json");
            File.WriteAllText(path, ProfileLibraryTests.Text("A"));
            rig.AskForFolder = _ => Task.FromResult<string?>(stick);
            await Do(rig, page, ProfileTexts.ChooseFolder);
            await Type(rig, "NotesBox", "typed, not saved");

            Directory.Move(stick, stick + "-out");
            await Do(rig, page, Texts.ReadAgain);
            Assert.True(page.IsFolderBad);
            await Do(rig, page, Texts.ReadAgain); // twice
            Directory.Move(stick + "-out", stick);
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal("typed, not saved", Named<TextBox>(rig, "NotesBox").Text);

            File.WriteAllText(path, "<<<<<<< HEAD"); // damaged for a while
            await Do(rig, page, Texts.ReadAgain);
            Assert.True(page.Selected!.IsDamaged);
            await Do(rig, page, Texts.ReadAgain);
            File.WriteAllText(path, ProfileLibraryTests.Text("A"));
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal("typed, not saved", page.Selected!.Notes);

            rig.AskForFolder = _ => Task.FromResult<string?>(other);
            await Do(rig, page, ProfileTexts.ChooseFolder);
            Assert.Empty(page.Entries);
            rig.AskForFolder = _ => Task.FromResult<string?>(stick);
            await Do(rig, page, ProfileTexts.ChooseFolder);
            Assert.Equal("typed, not saved", page.Selected!.Notes);
            await Do(rig, page, ProfileTexts.SaveNotes);
            Assert.Equal("typed, not saved", RigProfile.Read(path).Notes);

            // saved notes are not kept: the file counts again
            File.WriteAllText(path, ProfileLibraryTests.Text("A"));
            await Do(rig, page, Texts.ReadAgain);
            Assert.Equal("", page.Selected!.Notes);
        }
    }

    [AvaloniaFact]
    public async Task What_the_user_waits_for_stays_when_another_file_appears()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Guider");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "C.upbox.json", ProfileLibraryTests.Text("C", "\"po.2.name\": \"Mount\""));
            await Do(rig, page, Texts.ReadAgain);

            // git pull brings a file, and the user does not know it yet
            page.Other = page.Others[1];
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B"));
            await Do(rig, page, ProfileTexts.Compare);
            Assert.Equal(3, page.Entries.Count);
            Assert.Equal(("A", "C"), (page.Comparison?.LeftTitle, page.Comparison?.RightTitle));
            Assert.True(Named<Border>(rig, "ComparisonPanel").IsEffectivelyVisible);

            Put(rig, "D.upbox.json", ProfileLibraryTests.Text("D"));
            await Do(rig, page, ProfileTexts.SaveOver);
            Assert.True(page.Comparison is { IsUpdate: true });
            Assert.True(page.SaveUpdateCommand.CanExecute(null));

            await Do(rig, page, ProfileTexts.Rename);
            await Type(rig, "NameBox", "E");
            Put(rig, "E.upbox.json", ProfileLibraryTests.Text("E"));
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(ProfileTexts.NameTaken("E.upbox.json"), Named<TextBlock>(rig, "NameProblemText").Text);
            Assert.Equal((ProfileTexts.NameTitleRename, "E", "A"), (page.NameTitle, page.NewName, page.Selected!.Name));

            page.Selected = page.Entries[1]; // another choice still ends it
            Assert.Equal("", page.NameTitle);
        }
    }

    [AvaloniaTheory]
    [InlineData("A")]
    [InlineData("C")]
    public async Task A_comparison_with_a_file_that_changed_meanwhile_goes_with_a_reason(string changed)
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "C.upbox.json", ProfileLibraryTests.Text("C"));
            await Do(rig, page, Texts.ReadAgain);
            page.Other = page.Others[1];
            Put(rig, changed + ".upbox.json", ProfileLibraryTests.Text(changed, revision: 9));
            await Do(rig, page, ProfileTexts.Compare);
            Assert.Null(page.Comparison);
            Assert.Equal((ProfileTexts.ChangedMeanwhile(changed + ".upbox.json"), true), (page.Result, page.IsResultBad));
            await Do(rig, page, ProfileTexts.Compare);
            Assert.NotNull(page.Comparison);
        }
    }

    [AvaloniaFact]
    public async Task What_is_being_written_cannot_be_cancelled_any_more()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Guider");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.Duplicate);
            Assert.True(page.CancelNameCommand.CanExecute(null));
            page.NewName = "B";
            Task work = page.ConfirmNameCommand.ExecuteAsync(null);
            Assert.False(page.CancelNameCommand.CanExecute(null)); // the end of the work needs this thread, so it is not over yet
            await work;
            Assert.Equal((ProfileTexts.Saved("B", 3, "B.upbox.json"), ""), (page.Result, page.NameTitle));

            await Do(rig, page, ProfileTexts.SaveOver);
            Assert.True(page.CloseComparisonCommand.CanExecute(null));
            work = page.SaveUpdateCommand.ExecuteAsync(null);
            Assert.False(page.CloseComparisonCommand.CanExecute(null));
            await work;
            Assert.Null(page.Comparison);

            await Do(rig, page, ProfileTexts.Rename);
            await Do(rig, page, Texts.Cancel); // it works again
            Assert.Equal("", page.NameTitle);
        }
    }

    [AvaloniaFact]
    public async Task Another_folder_is_remembered_and_a_missing_one_is_named()
    {
        using var folder = new Folder();
        string other = Directory.CreateDirectory(Path.Combine(folder.Path, "rigs")).FullName;
        File.WriteAllText(Path.Combine(other, "R.upbox.json"), ProfileLibraryTests.Text("R"));
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.ChooseFolder); // cancelled
            Assert.Equal((rig.ProfileFolder, "A"), (page.Folder, page.Selected!.Name));
            rig.AskForFolder = start => Task.FromResult<string?>(start == rig.ProfileFolder ? other : null);
            await Do(rig, page, ProfileTexts.ChooseFolder);
            Assert.Equal((other, "R"), (page.Folder, page.Selected!.Name));
            string? shown = null;
            rig.ShowFolder = path => Task.FromResult((shown = path) != null);
            await Do(rig, page, ProfileTexts.ShowFolder);
            Assert.Equal((other, ""), (shown, page.Result));
        }

        await using (var again = new Rig(folder: folder.Path)) Assert.Equal("R", (await Go(again)).Selected!.Name);
        Directory.Delete(other, recursive: true);
        await using (var gone = new Rig(folder: folder.Path))
        {
            page = await Go(gone);
            Assert.True(page.IsFolderBad);
            Assert.StartsWith("The folder cannot be read.", Named<TextBlock>(gone, "EmptyText").Text);
            Assert.False(Directory.Exists(other)); // a stick that is not plugged in: nothing is made in its place
        }
    }

    [AvaloniaFact]
    public async Task A_dialog_that_fails_does_not_end_the_app_and_its_path_is_not_in_the_log()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            rig.AskForFolder = _ => throw new System.Runtime.InteropServices.COMException("secret path");
            await Do(rig, page, ProfileTexts.ChooseFolder);
            Assert.Equal((ProfileTexts.Failed(ProfileTexts.NoFolderDialog), true), (page.Result, page.IsResultBad));
            rig.ShowFolder = _ => Task.FromException<bool>(new TimeoutException("secret path"));
            await Do(rig, page, ProfileTexts.ShowFolder);
            Assert.Equal(ProfileTexts.Failed(ProfileTexts.CannotShowFolder), page.Result);
            rig.ShowFolder = _ => Task.FromResult(false);
            await Do(rig, page, ProfileTexts.ShowFolder);
            Assert.True(page.IsResultBad);
            Assert.Contains(rig.Log.Lines, l => l.EndsWith("show folder: TimeoutException"));
            Assert.DoesNotContain(rig.Log.Lines, l => l.Contains("secret"));
        }
    }

    [AvaloniaFact]
    public async Task Settings_that_do_not_belong_together_or_come_from_safe_mode_are_not_saved()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera", active: "Esprit 100,3");
        box.Answers[":57#"] = "F,Esprit 100,3,00000000,0,1"; // the CRC of other settings
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.SaveNew);
            await Type(rig, "NameBox", "New");
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(ProfileTexts.Failed(ProfileTexts.SettingsKeepChanging), page.Result);

            Script(box, "Camera");
            box.Answers[":33#"] = "S,1,0,21,0";
            await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SafeMode), "safe mode");
            await Do(rig, page, ProfileTexts.Ok);
            Assert.Equal(ProfileTexts.Failed(ProfileTexts.SafeMode), page.Result);
            Assert.Empty(FilesOf(rig));

            box.Answers[":33#"] = "S,1,0,1,0";
            await Rig.Until(() => !rig.Link.Snapshot!.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SafeMode), "normal again");
            Script(box, "Mount"); // changed by another program, so what the app knows is not enough
            box.Swallows = c => c == ":51,po.2.name#"; // lost in the middle
            await Do(rig, page, ProfileTexts.Ok);
            Assert.True(page.IsResultBad);
            Assert.Empty(FilesOf(rig));
        }
    }

    [DrawingFact]
    public async Task The_red_theme_draws_the_page_without_green_or_blue()
    {
        using var folder = new Folder();
        (Rig rig, ProfilesViewModel page) = await Open(folder, null);
        await using (rig)
        {
            rig.Shell.Theme = Theme.Red;
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B", "\"po.2.name\": \"Guider\""));
            Put(rig, "C.upbox.json", "damaged");
            await Do(rig, page, Texts.ReadAgain);
            page.Other = page.Others[1];
            await Do(rig, page, ProfileTexts.Compare);
            await Type(rig, "NotesBox", "Notes");
            (byte red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            Assert.InRange(red, 200, 255);
            Assert.InRange(other, 0, 0x60);
        }
    }

    [SimulatorWindowFact]
    public async Task The_settings_of_a_simulated_box_are_saved_compared_and_updated()
    {
        using var folder = new Folder();
        using var simulator = new Protocol.Tests.Simulator();
        await using var rig = new Rig(new(BoxTarget.Simulator(simulator.Address)), folder.Path);
        await rig.UntilConnected();
        Assert.True((await rig.Link.SetAsync("box.name", "Secret shed")).IsDone);
        Assert.True((await rig.Link.SetAsync("po.2.name", "Camera")).IsDone);
        ProfilesViewModel page = await Go(rig);
        await Rig.Until(() => page.ActiveText == ProfileTexts.NoneLoaded, "the profile of the box");

        await Do(rig, page, ProfileTexts.SaveNew);
        await Type(rig, "NameBox", "Esprit 100");
        await Do(rig, page, ProfileTexts.Ok);
        Assert.Equal((ProfileTexts.Saved("Esprit 100", 1, "Esprit 100.upbox.json"), false), (page.Result, page.IsResultBad));
        string path = page.Selected!.File.Path;
        byte[] saved = File.ReadAllBytes(path);
        Assert.DoesNotContain("Secret shed", File.ReadAllText(path));
        Assert.DoesNotContain(rig.Link.Snapshot!.Identity!.Serial, File.ReadAllText(path));
        IReadOnlyList<SettingInfo> known = (await rig.Link.Session!.Settings.ListAsync()).Value!;
        Assert.Equal((await rig.Link.Session.ReadActiveProfileAsync()).Value!.Crc, page.Selected.Profile!.Crc(known));

        await Do(rig, page, ProfileTexts.Compare);
        Assert.Equal((ProfileTexts.Same, false), (page.Comparison!.Summary, page.Comparison.HasRows));
        await Do(rig, page, ProfileTexts.SaveOver);
        Assert.Equal(ProfileTexts.AlreadySaved, page.Result);
        Assert.Equal(saved, File.ReadAllBytes(path));

        Assert.True((await rig.Link.SetAsync("dew.1.offset", "45")).IsDone);
        await Do(rig, page, ProfileTexts.SaveOver);
        Assert.Equal([("dew.1.offset", "3.0 °C", "4.5 °C")], page.Comparison!.Rows.Select(r => (r.Key, r.Left, r.Right)));
        await Do(rig, page, ProfileTexts.SaveRevision(2));
        Assert.Equal((2, "45"), (page.Selected!.Profile!.Revision, page.Selected.Profile.Settings["dew.1.offset"]));
        Assert.Equal((await rig.Link.Session.ReadActiveProfileAsync()).Value!.Crc, page.Selected.Profile.Crc(known));
    }
}
