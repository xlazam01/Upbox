// SPDX-License-Identifier: GPL-3.0-or-later

using System.Net.NetworkInformation;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using UpBox.Protocol;
using static UpBox.ControlApp.Tests.ProfilesTests;

namespace UpBox.ControlApp.Tests;

/// <summary>A Rig Profile goes into the box (#384).</summary>
public class ProfileLoadTests
{
    private const string Begin = ":54,Esprit 100,3#", Offset = ":52,dew.1.offset,45#", Camera = ":52,po.2.name,Camera#";

    private static readonly SettingInfo[] MotorSettings =
    [
        .. new[] { "fitted", "max", "name", "run_ma" }.SelectMany(s => new[] { 1, 2, 3 }.Select(n =>
            new SettingInfo("mot." + n + "." + s, SettingScope.RigProfile, s == "name" ? SettingType.Text : SettingType.Integer, 0, 10000, s == "name" ? "" : "0"))),
    ];

    private static RigProfile File(string settings) => RigProfile.Parse(System.Text.Encoding.UTF8.GetBytes(ProfileLibraryTests.Text("Esprit 100", settings)));

    /// <summary>A box with other settings than the file "Esprit 100", which leaves out one setting and has one too many.</summary>
    private static async Task<(Rig Rig, ProfilesViewModel Page, string Commit)> OpenWithFile(Folder folder, ScriptedBox box, Func<BoxTarget, IBoxSession>? open = null)
    {
        Script(box, "Guider");
        const string settings = "\"dew.1.offset\": 45,\n    \"po.2.name\": \"Camera\",\n    \"zz.new\": 5";
        string commit = ":55," + File(settings).Crc(Known) + "#";
        foreach (string command in new[] { Begin, Offset, Camera, commit, ":56#" }) box.Answers[command] = "OK";
        (Rig rig, ProfilesViewModel page) = await Open(folder, box, open);
        Put(rig, "Esprit 100.upbox.json", ProfileLibraryTests.Text("Esprit 100", settings));
        await Do(rig, page, Texts.ReadAgain);
        return (rig, page, commit);
    }

    /// <summary>
    /// On a busy PC an answer can come later than the 1 s or 3 s of the protocol, and the load then ends in another way
    /// (#494). So only the answer to <c>:55</c> has a limit, and only where the box does not give it.
    /// </summary>
    private static Func<BoxTarget, IBoxSession> OnlyTheEndCanBeMissing(bool isUnplugged) =>
        target => isUnplugged ? Protocol.Tests.Waiting.Session(target.Key) : Protocol.Tests.Waiting.Session(target.Key, slowCommandMs: 3000);

    /// <summary>What was sent apart from questions. None of it may go to the box before a yes.</summary>
    private static string[] Changes(ScriptedBox box) => [.. box.Received.Where(c => !CommandInfo.IsQuestion(c))];

    [AvaloniaFact]
    public async Task The_changes_are_shown_first_and_cancelling_sends_nothing()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, _) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.Load);
            Assert.Equal(
            [
                new("po.2.name", "Power Output 2", "Name", "Guider", "Camera"),
                new("dew.1.boot", "Dew Channel 1", "Mode at power-up", "Automatic", "Off (default, not in the file)"),
                new("dew.1.offset", "Dew Channel 1", "Above the dew point", "3.0 °C", "4.5 °C"),
            ], page.Comparison!.Rows);
            Assert.Equal((ProfileTexts.InBox, ProfileTexts.InFile), (page.Comparison.LeftTitle, page.Comparison.RightTitle));
            Assert.EndsWith("\nDew Channel 1: Mode at power-up", Named<SelectableTextBlock>(rig, "MissingText").Text);
            Assert.Contains("this setting of the file: zz.new.", Named<SelectableTextBlock>(rig, "UnknownText").Text);
            Assert.Equal("Load revision 3 without the unknown settings", page.Comparison.LoadText); // the user decides about the unknown one

            await Do(rig, page, Texts.Cancel);
            Assert.Null(page.Comparison);
            await Task.Delay(100);
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task A_yes_loads_what_the_table_shows()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.Load);
            await Do(rig, page, page.Comparison!.LoadText);
            Assert.Equal([Begin, Offset, Camera, commit], Changes(box));
            Assert.Equal((ProfileTexts.Loaded("Esprit 100", 3), false, null), (page.Result, page.IsResultBad, page.Comparison));
            Assert.False(Named<Border>(rig, "MotorsPanel").IsVisible); // this box has no motors
            Assert.Contains(rig.Log.Lines, l => l.Contains("Load a Rig Profile, revision 3: Done"));
            Assert.DoesNotContain(rig.Log.Lines, l => l.Contains("Esprit"));
        }
    }

    [AvaloniaFact]
    public async Task A_profile_that_the_box_has_already_is_not_loaded_again()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera", active: "A,3");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A", "\"dew.1.boot\": 2,\n    \"dew.1.offset\": 30,\n    \"po.2.name\": \"Camera\""));
            Put(rig, "B.upbox.json", ProfileLibraryTests.Text("B", "\"dew.1.boot\": 2,\n    \"dew.1.offset\": 30,\n    \"po.2.name\": \"Camera\""));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.Load);
            Assert.Equal((ProfileTexts.AlreadyLoaded, null), (page.Result, page.Comparison));

            page.Selected = page.Entries[1]; // the same settings under another name can be loaded
            await Do(rig, page, ProfileTexts.Load);
            Assert.StartsWith(ProfileTexts.Same, page.Comparison!.Summary);
            Assert.Equal("Load revision 3", page.Comparison.LoadText);
        }
    }

    [AvaloniaFact]
    public async Task A_value_out_of_range_is_refused_with_the_key_and_the_reason()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        Script(box, "Camera");
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A", "\"dew.1.offset\": 9999,\n    \"po.2.name\": \"far too long a name\""));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.Load);
            Assert.Equal((null, true), (page.Comparison, page.IsResultBad));
            Assert.Contains("\ndew.1.offset: 9999 is not possible, only 0 to 200.\npo.2.name: ", Named<SelectableTextBlock>(rig, "ResultText").Text);
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task A_refusal_of_the_box_is_told_with_the_key()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            (box.Answers[commit], box.Answers[":58#"]) = ("ERR,20", "dew.1.offset");
            await Do(rig, page, ProfileTexts.Load);
            await Do(rig, page, page.Comparison!.LoadText);
            Assert.True(page.IsResultBad);
            Assert.StartsWith(ProfileTexts.NotLoaded("dew.1.offset: "), page.Result);
            Assert.Equal(":56#", Changes(box).Last());
        }
    }

    [AvaloniaFact]
    public async Task A_box_that_changed_since_the_table_is_not_loaded()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, _) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.Load);
            Script(box, "Mount");
            await Do(rig, page, page.Comparison!.LoadText);
            Assert.Equal((ProfileTexts.Failed(ProfileTexts.BoxChangedMeanwhile), true), (page.Result, page.IsResultBad));
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task Unplugging_during_a_load_says_that_the_old_profile_stays()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            box.HangsUp = c => c == Camera;
            await Do(rig, page, ProfileTexts.Load);
            await Do(rig, page, page.Comparison!.LoadText);
            Assert.StartsWith("Not loaded. The box keeps the Rig Profile it had.", Named<SelectableTextBlock>(rig, "ResultText").Text);
            Assert.True(page.IsResultBad);
            string said = page.Result;
            await rig.UntilConnected(); // it comes back, and nothing is loaded by itself
            await Task.Delay(200);
            Assert.Equal(said, page.Result);
            Assert.DoesNotContain(commit, box.Received);
            Assert.Equal(1, box.Received.Count(c => c == Begin));
        }
    }

    [AvaloniaTheory]
    [InlineData(true, true)]
    [InlineData(true, false)]
    [InlineData(false, true)] // the cable is fine, only the answer is missing
    public async Task Unplugging_at_the_end_of_a_load_is_settled_when_the_box_is_back(bool isUnplugged, bool isStored)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box, OnlyTheEndCanBeMissing(isUnplugged));
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.Load);
            Func<string, bool> last = c =>
            {
                if (c != commit) return false;
                if (isStored) box.Answers[":57#"] = "F,Esprit 100,3," + commit[4..12] + ",0,1";
                return true;
            };
            if (isUnplugged) box.HangsUp = last;
            else box.Swallows = last;

            // the page shows the doubt only until the box is back, and a busy PC can look too late (#494)
            List<(string, bool)> shown = [];
            page.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName is nameof(page.Result) or nameof(page.IsResultBad)) shown.Add((page.Result, page.IsResultBad));
            };
            Task load = page.ConfirmLoadCommand.ExecuteAsync(null);
            if (isUnplugged) await Rig.Until(() => shown.Contains((ProfileTexts.LoadUnsure, true)), "the doubt");
            rig.Shell.SelectedPage = rig.Shell.Pages[0]; // the user does not have to wait on this page
            string expected = isStored ? ProfileTexts.Loaded("Esprit 100", 3) : ProfileTexts.NotLoaded("");
            await Rig.Until(() => page.Result == expected, "the answer");
            await load;
            Assert.Equal((expected, !isStored), (page.Result, page.IsResultBad));
            Assert.Equal(1, box.Received.Count(c => c == commit));
        }
    }

    [AvaloniaFact]
    public async Task A_setting_that_is_changed_during_a_load_waits_for_its_end()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            box.Answers[":52,po.2.name,Mount#"] = "OK";
            await Do(rig, page, ProfileTexts.Load);
            Task load = page.ConfirmLoadCommand.ExecuteAsync(null);
            await Rig.Until(() => box.Received.Contains(Begin), "the load");
            Task<SettingResult> set = rig.Link.SetAsync("po.2.name", "Mount");
            Task<CommandResult> typed = rig.Link.ExecuteAsync(":52,po.2.name,Mount#"); // in the console
            await Task.WhenAll(load, set, typed);
            Assert.True((await set).IsDone && (await typed).IsDone);
            Assert.Equal([Begin, Offset, Camera, commit, ":52,po.2.name,Mount#", ":52,po.2.name,Mount#"], Changes(box));
        }
    }

    /// <summary>The :57# names the profile; whether a setting was changed since is another matter (PROTOCOL section 4).</summary>
    [AvaloniaTheory]
    [InlineData(false, "Guider rig,1")]
    [InlineData(true, "Guider rig,1")] // the cable is pulled, and another program changes the setting
    [InlineData(false, ",")] // none was loaded before
    public async Task A_stored_load_without_an_answer_is_told_also_when_a_setting_was_changed_since(bool isUnplugged, string before)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box, OnlyTheEndCanBeMissing(isUnplugged));
        await using (rig)
        {
            Script(box, "Guider", active: before);
            box.Answers[":52,po.2.name,Mount#"] = "OK";
            await Do(rig, page, ProfileTexts.Load);
            bool stored = false;
            Func<string, bool> last = c =>
            {
                if (stored && c == ":52,po.2.name,Mount#") box.Answers[":57#"] = "F,Esprit 100,3,DEADBEEF,1,0";
                if (c != commit) return false;
                box.Answers[":57#"] = isUnplugged ? "F,Esprit 100,3,DEADBEEF,1,0" : "F,Esprit 100,3," + commit[4..12] + ",0,1";
                return stored = true;
            };
            if (isUnplugged) box.HangsUp = last;
            else box.Swallows = last;
            Task load = page.ConfirmLoadCommand.ExecuteAsync(null);
            await Rig.Until(() => box.Received.Contains(Begin), "the load");
            Task<SettingResult>? set = isUnplugged ? null : rig.Link.SetAsync("po.2.name", "Mount"); // waits for the end of the load
            await load;
            if (set != null) Assert.True((await set).IsDone);
            await Rig.Until(() => page.Result != ProfileTexts.LoadUnsure, "the answer");
            Assert.StartsWith(ProfileTexts.Loaded("Esprit 100", 3), page.Result);
            Assert.False(page.IsResultBad);
            if (isUnplugged) Assert.EndsWith(ProfileTexts.ChangedSince, page.Result);
        }
    }

    /// <summary>The page asks again while the box stays connected (#477).</summary>
    [AvaloniaTheory]
    [InlineData(0)]
    [InlineData(2)] // the line of the active profile, and the question about the load
    [InlineData(3)]
    public async Task The_motors_to_home_are_told_also_after_a_load_without_an_answer(int lost)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        SettingInfo motor = new("mot.1.fitted", SettingScope.RigProfile, SettingType.Switch, 0, 1, "0");
        SettingInfo[] known = [motor];
        RigProfile file = File("\"mot.1.fitted\": 1"), before = RigProfile.Create("x", known, new Dictionary<string, string> { [motor.Key] = "0" });
        string commit = ":55," + file.Crc(known) + "#";
        box.Answers[":50#"] = "N,1,384001";
        box.Answers[":53,0#"] = "mot.1.fitted,P,b,0,1,0";
        box.Answers[":51,mot.1.fitted#"] = "0";
        box.Answers[":57#"] = "F,,," + before.Crc(known) + ",0,1";
        foreach (string command in new[] { Begin, ":52,mot.1.fitted,1#", ":56#" }) box.Answers[command] = "OK";
        bool stored = false;
        box.Swallows = c =>
        {
            if (c == ":57#" && stored && lost > 0) return lost-- > 0;
            if (c != commit) return false;
            box.Answers[":57#"] = "F,Esprit 100,3,DEADBEEF,1,0"; // stored, and changed since
            return stored = true;
        };
        (Rig rig, ProfilesViewModel page) = await Open(folder, box);
        await using (rig)
        {
            Put(rig, "Esprit 100.upbox.json", ProfileLibraryTests.Text("Esprit 100", "\"mot.1.fitted\": 1"));
            await Do(rig, page, Texts.ReadAgain);
            await Do(rig, page, ProfileTexts.Load);
            bool wasLost = false;
            rig.Link.Changed += () => wasLost |= rig.Link.Snapshot is not { IsConnected: true };
            bool isAskedAgain = lost > 0;
            await page.ConfirmLoadCommand.ExecuteAsync(null);
            if (isAskedAgain) Assert.Equal((ProfileTexts.LoadNotTold, true), (page.Result, page.IsResultBad));
            string expected = ProfileTexts.Loaded("Esprit 100", 3) + ProfileTexts.ChangedSince;
            await Rig.Until(() => page.Result == expected, "the answer");
            Assert.False(page.IsResultBad);
            Assert.Equal(["Stepper Channel 1 (Focuser 1)"], page.Motors);
            await Rig.Until(() => page.ActiveText.StartsWith("The box runs with Esprit 100, revision 3"), "the profile of the box");
            Assert.False(wasLost);
        }
    }

    [AvaloniaTheory]
    [InlineData("ERR,8", 1, 3)] // the box may tell later
    [InlineData("ERR,10", 0, 0)] // its firmware never will
    public async Task The_question_about_a_load_without_an_answer_has_a_limited_rate(string answer, int least, int most)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await Do(rig, page, ProfileTexts.Load);
            box.Swallows = c =>
            {
                if (c == commit) box.Answers[":57#"] = answer;
                return c == commit;
            };
            await page.ConfirmLoadCommand.ExecuteAsync(null);
            Assert.Equal(answer == "ERR,10" ? ProfileTexts.CannotAskActive(BoxError.Describe(10)) : ProfileTexts.LoadNotTold, page.Result);
            int before = Questions(), polls = box.Received.Count(c => c == ":33#");
            await Task.Delay(7000);
            Assert.InRange(Questions() - before, least, most);
            Assert.InRange(box.Received.Count(c => c == ":33#") - polls, 5, 100); // the page heard from the box more often

            int Questions() => box.Received.Count(c => c == ":57#");
        }
    }

    /// <summary>The next question is due while a slow folder is read.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)] // the page is opened again, instead of the button
    public async Task A_slow_folder_does_not_end_the_question_about_a_load_without_an_answer(bool isOpenedAgain)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await LoadWithoutAnAnswer(rig, page, box, commit);
            var folderAnswers = new TaskCompletionSource();
            page.ListFolder = async library =>
            {
                await folderAnswers.Task;
                return library.List();
            };
            if (isOpenedAgain)
            {
                rig.Shell.SelectedPage = rig.Shell.Pages[0];
                rig.Shell.SelectedPage = page;
            }
            else _ = page.ReadAgainCommand.ExecuteAsync(null);
            await Task.Delay(4000); // longer than the wait for the next question
            box.Answers[":57#"] = "F,Esprit 100,3," + commit[4..12] + ",0,1";
            folderAnswers.SetResult();
            await Rig.Until(() => page.Result == ProfileTexts.Loaded("Esprit 100", 3), "the answer");
        }
    }

    [AvaloniaFact]
    public async Task A_late_answer_about_a_load_does_not_show_the_profile_of_a_box_that_is_not_chosen_any_more()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await LoadWithoutAnAnswer(rig, page, box, commit);
            box.Answers[":57#"] = "F,Esprit 100,3," + commit[4..12] + ",0,1";
            using var gone = new ManualResetEventSlim();
            box.Swallows = c =>
            {
                if (c == ":57#") gone.Wait(Protocol.Tests.Waiting.LimitMs); // the answer comes after the user has disconnected
                return false;
            };
            int before = box.Received.Count(c => c == ":57#");
            await Rig.Until(() => box.Received.Count(c => c == ":57#") > before, "the next question");
            Task closed = rig.Link.Disconnect();
            gone.Set();
            await closed;
            await Task.Delay(300); // what the answer brings to the UI thread
            Assert.Equal(ProfileTexts.NeedsBox, page.ActiveText);
        }
    }

    /// <summary>"Read again" clears the text, but the doubt is still there (review of #480).</summary>
    [AvaloniaFact]
    public async Task The_doubt_about_a_load_comes_back_after_Read_again()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await LoadWithoutAnAnswer(rig, page, box, commit);
            await page.ReadAgainCommand.ExecuteAsync(null);
            Assert.Equal((ProfileTexts.LoadNotTold, true), (page.Result, page.IsResultBad));
        }
    }

    /// <summary>The answer comes after the user has let go of the box. It is asked again when the box is back.</summary>
    [AvaloniaFact]
    public async Task A_load_is_not_confirmed_for_a_box_that_is_not_chosen_any_more()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            BoxTarget target = rig.Link.Target!;
            await LoadWithoutAnAnswer(rig, page, box, commit);
            box.Answers[":57#"] = "F,Esprit 100,3," + commit[4..12] + ",0,1";
            List<BoxTarget?> stored = [];
            rig.Link.ProfileStored += () => stored.Add(rig.Link.Target);
            using var gone = new ManualResetEventSlim();
            box.Swallows = c =>
            {
                if (c == ":57#") gone.Wait(Protocol.Tests.Waiting.LimitMs);
                return false;
            };
            int before = box.Received.Count(c => c == ":57#");
            await Rig.Until(() => box.Received.Count(c => c == ":57#") > before, "the next question");
            Task closed = rig.Link.Disconnect();
            gone.Set();
            await closed;
            await Task.Delay(300); // what the answer brings to the UI thread
            Assert.Empty(stored);
            Assert.Equal(ProfileTexts.LoadNotTold, page.Result);

            rig.Link.Connect(target);
            await Rig.Until(() => page.Result == ProfileTexts.Loaded("Esprit 100", 3), "the answer");
            Assert.Equal([target], stored);
        }
    }

    /// <summary>The page has asked once which profile the box has, and the box did not tell.</summary>
    private static async Task LoadWithoutAnAnswer(Rig rig, ProfilesViewModel page, ScriptedBox box, string commit)
    {
        await Do(rig, page, ProfileTexts.Load);
        box.Swallows = c =>
        {
            if (c == commit) box.Answers[":57#"] = "ERR,8";
            return c == commit;
        };
        await page.ConfirmLoadCommand.ExecuteAsync(null);
        Assert.Equal(ProfileTexts.LoadNotTold, page.Result);
    }

    /// <summary>What the user does meanwhile keeps its own result until the box has told.</summary>
    [AvaloniaFact]
    public async Task A_question_that_fails_again_does_not_replace_the_result_of_another_action()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            await LoadWithoutAnAnswer(rig, page, box, commit);
            page.Selected!.Notes = "new";
            await page.SaveNotesCommand.ExecuteAsync(null);
            string said = page.Result;
            Assert.Equal(ProfileTexts.NotesSaved("Esprit 100"), said);
            int before = box.Received.Count(c => c == ":57#");
            await Rig.Until(() => box.Received.Count(c => c == ":57#") > before, "the next question");
            await Task.Delay(200);
            Assert.Equal(said, page.Result);

            box.Answers[":57#"] = "F,Esprit 100,3," + commit[4..12] + ",0,1";
            await Rig.Until(() => page.Result == ProfileTexts.Loaded("Esprit 100", 3), "the answer");
        }
    }

    /// <summary>The box had another state of the same revision, so its name does not tell.</summary>
    [AvaloniaTheory]
    [InlineData("new", "0", "1", "loaded")]
    [InlineData("old", "1", "1", "kept")]
    [InlineData("DEADBEEF", "1", "0", "unknown")]
    public async Task A_load_of_the_same_revision_is_settled_by_the_settings(string crc, string modified, string saved, string expected)
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, string commit) = await OpenWithFile(folder, box);
        await using (rig)
        {
            Script(box, "Guider", active: "Esprit 100,3", modified: "1");
            string old = box.Answers[":57#"].Split(',')[3];
            await Do(rig, page, ProfileTexts.Load);
            box.Swallows = c =>
            {
                if (c != commit) return false;
                box.Answers[":57#"] = "F,Esprit 100,3," + (crc == "new" ? commit[4..12] : crc == "old" ? old : crc) + "," + modified + "," + saved;
                return true;
            };
            await page.ConfirmLoadCommand.ExecuteAsync(null);
            Assert.Equal(expected switch { "loaded" => ProfileTexts.Loaded("Esprit 100", 3), "kept" => ProfileTexts.NotLoaded(""), _ => ProfileTexts.CannotTell }, page.Result);
            Assert.Equal(expected != "loaded", page.IsResultBad);
        }
    }

    [SimulatorWindowFact]
    public async Task A_load_ends_the_mark_not_saved_of_the_rig_profile_but_not_of_the_box_settings()
    {
        using var folder = new Folder();
        using var simulator = new Protocol.Tests.Simulator();
        await using var rig = new Rig(new(BoxTarget.Simulator(simulator.Address)), folder.Path);
        await rig.UntilConnected();
        Directory.CreateDirectory(rig.ProfileFolder);
        Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A"));
        SettingEntry offset = await Change("settings", "dew.1.offset", "6.0"), name = await Change("box-settings", "box.name", "Garden");
        ProfilesViewModel page = await Go(rig);
        await Do(rig, page, ProfileTexts.Load);
        await Do(rig, page, page.Comparison!.LoadText);
        Assert.Equal((false, true), (offset.IsUnsaved, name.IsUnsaved));

        // a setting that is changed after the load has its mark again
        offset = await Change("settings", "dew.1.offset", "7.0");
        await Task.Delay(1500); // a round of polls
        Assert.True(offset.IsUnsaved);

        async Task<SettingEntry> Change(string pageKey, string key, string text)
        {
            var editor = (SettingsViewModel)rig.Shell.Pages.Single(p => p.Key == pageKey);
            rig.Shell.SelectedPage = editor;
            await Rig.Until(() => editor.IsReady && editor.ReadAgainCommand.CanExecute(null), "the settings");
            SettingEntry entry = editor.Entries.Single(e => e.Key == key);
            entry.Text = text;
            await editor.ApplyCommand.ExecuteAsync(null);
            Assert.True(entry.IsUnsaved);
            return entry;
        }
    }

    [Fact]
    public void The_motors_to_home_are_the_connected_ones_that_are_new_or_move_in_another_way()
    {
        // 1 only gets another current, 2 another travel, 3 is new
        SettingInfo[] all = MotorSettings;
        RigProfile before = RigProfile.Create("x", all, all.ToDictionary(s => s.Key, s => s.Key is "mot.1.fitted" or "mot.2.fitted" ? "1" : s.Default));
        RigProfile file = File("\"mot.1.fitted\": 1, \"mot.1.run_ma\": 500, \"mot.2.fitted\": 1, \"mot.2.max\": 7, \"mot.3.fitted\": 1, \"mot.3.name\": \"Rotator\"");
        IReadOnlyList<string> motors = ProfileLoadPlan.MotorsToHome(before, file, all);
        Assert.Equal(["mot.2.", "mot.3."], motors);
        Assert.Equal(["Stepper Channel 2", "Stepper Channel 3 (Extension Module): Rotator"], new ProfileLoadPlan(file, all, null, motors).NamesOf(motors));

        Assert.Equal([], ProfileLoadPlan.MotorsToHome(before, before, all));

        // a motor that the file leaves out is not connected any more, whatever changes
        Assert.Equal([], ProfileLoadPlan.MotorsToHome(before, File("\"mot.1.max\": 5"), all));
    }

    [DrawingFact]
    public async Task The_red_theme_draws_a_load_without_green_or_blue()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (Rig rig, ProfilesViewModel page, _) = await OpenWithFile(folder, box);
        await using (rig)
        {
            rig.Shell.Theme = Theme.Red;
            await Do(rig, page, ProfileTexts.Load);
            (byte red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            Assert.InRange(red, 200, 255);
            Assert.InRange(other, 0, 0x60);
        }
    }

    [SimulatorWindowFact]
    public async Task A_profile_of_one_box_gives_another_one_the_same_settings_also_after_an_unplugged_load()
    {
        using var folder = new Folder();
        using var old = new Protocol.Tests.Simulator();
        await using var rig = new Rig(new(BoxTarget.Simulator(old.Address)), folder.Path);
        await rig.UntilConnected();
        foreach ((string key, string value) in new[] { ("po.2.name", "Camera"), ("mot.1.fitted", "1"), ("mot.1.name", "Esprit focuser"), ("mot.1.max", "60000"), ("dew.1.offset", "45") })
            Assert.True((await rig.Link.SetAsync(key, value)).IsDone);
        ProfilesViewModel page = await Go(rig);
        await Do(rig, page, ProfileTexts.SaveNew);
        await Type(rig, "NameBox", "Esprit 100");
        await Do(rig, page, ProfileTexts.Ok);
        string crc = (await rig.Link.Session!.ReadActiveProfileAsync()).Value!.Crc;

        using var other = new Protocol.Tests.Simulator();
        rig.Link.Connect(BoxTarget.Simulator(other.Address));
        await rig.UntilConnected();
        ActiveProfile before = (await rig.Link.Session!.ReadActiveProfileAsync()).Value!;
        Assert.NotEqual(crc, before.Crc);
        await Do(rig, page, ProfileTexts.Load);
        Assert.Equal(["dew.1.offset", "mot.1.fitted", "mot.1.max", "mot.1.name", "po.2.name"], page.Comparison!.Rows.Select(r => r.Key).Order(StringComparer.Ordinal));
        Assert.Equal(("", ""), (page.Comparison.Missing, page.Comparison.Unknown));

        // the cable is pulled in the middle. The load waits until it is out, or it could be over before (#500)
        int settings = 0;
        rig.Link.Exchanged += t =>
        {
            if (!t.Command.StartsWith(":52") || ++settings != 20) return;
            other.Tell("unplug");
            Protocol.Tests.Waiting.Until(() => !IsPluggedIn(other));
        };
        await Do(rig, page, page.Comparison.LoadText);
        Assert.StartsWith("Not loaded. The box keeps the Rig Profile it had.", page.Result);
        await Rig.Until(() => !rig.Shell.IsConnected, "the loss"); // before "replug", which ends it (#500)
        other.Tell("replug");
        await Rig.Until(() => rig.Shell.IsConnected, "the box again");
        Assert.Equal(before, (await rig.Link.Session!.ReadActiveProfileAsync()).Value);

        await Do(rig, page, ProfileTexts.Load);
        await Do(rig, page, page.Comparison!.LoadText);
        Assert.Equal((ProfileTexts.Loaded("Esprit 100", 1), false), (page.Result, page.IsResultBad));
        Assert.Equal(["Stepper Channel 1 (Focuser 1): Esprit focuser"], page.Motors);
        Assert.True(Named<Border>(rig, "MotorsPanel").IsEffectivelyVisible);
        Assert.Equal(new ActiveProfile("Esprit 100", 1, crc, IsModified: false, IsSaved: true), (await rig.Link.Session!.ReadActiveProfileAsync()).Value);
        await Rig.Until(() => page.ActiveText.StartsWith("The box runs with Esprit 100, revision 1."), "the profile of the box");
        await Do(rig, page, ProfileTexts.Load);
        Assert.Equal(ProfileTexts.AlreadyLoaded, page.Result);

        // another load that does not touch the motor: it still waits to be homed
        Assert.True((await rig.Link.SetAsync("dew.1.offset", "60")).IsDone);
        await Do(rig, page, ProfileTexts.Load);
        Assert.Single(page.Comparison!.Rows);
        Task load = page.ConfirmLoadCommand.ExecuteAsync(null);
        var editor = (SettingsViewModel)rig.Shell.Pages.Single(p => p.Key == "settings");
        rig.Shell.SelectedPage = editor; // it reads while the old values still run, and again after the load
        await load;
        await Rig.Until(() => editor.Entries.SingleOrDefault(e => e.Key == "dew.1.offset")?.InBox.StartsWith("4.5") == true, "the loaded value on the page of the settings");
        await Go(rig);
        Assert.Single(page.Motors);
        await Do(rig, page, Texts.Dismiss);
        Assert.Empty(page.Motors);
    }

    /// <summary>The simulator closes the connection when its cable is pulled.</summary>
    private static bool IsPluggedIn(Protocol.Tests.Simulator simulator) => IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpConnections()
        .Any(c => c.RemoteEndPoint.Port == new Uri(simulator.Address).Port && c.State == TcpState.Established);
}
