// SPDX-License-Identifier: GPL-3.0-or-later

using System.Reflection;
using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.Threading;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The one readout of the settings for all pages (#511).</summary>
public class ReadoutTests
{
    private const int Count = 24;

    /// <summary>For a question whose answer always comes, but after the app has stopped waiting for it.</summary>
    private const string Late = "late";

    private static int schema = 50000;

    /// <summary>po.1.name and so on, half of them Box Settings with a name the app does not know, and a firmware that no other test has.</summary>
    private static ScriptedBox NewBox(string firmware = "FW0.1.0")
    {
        var box = new ScriptedBox { Answers = { [":32#"] = "UPBOX,BASE1," + firmware + ",1,51AB00000002,0" } };
        Describe(box, Count);
        return box;
    }

    private static void Describe(ScriptedBox box, int count)
    {
        box.Answers[":50#"] = "N," + count + "," + Interlocked.Increment(ref schema);
        for (int i = 0; i < count; i++)
        {
            string key = KeyOf(i);
            box.Answers[":53," + i + "#"] = key + (i % 2 == 0 ? ",P,i,0,1000,0" : ",B,i,0,1000,0");
            box.Answers[":51," + key + "#"] = (100 + i).ToString();
            for (int value = 700; value < 710; value++) box.Answers[":52," + key + "," + value + "#"] = "OK";
        }
    }

    private static string KeyOf(int i) => "new." + i.ToString("00") + ".x";

    private static int Asked(ScriptedBox box, string command) => box.Received.Count(c => c == command);

    private static SettingsViewModel PageOf(Rig rig, string key) => (SettingsViewModel)rig.Shell.Pages.Single(p => p.Key == key);

    private static SettingEntry Entry(SettingsViewModel page, string key) => page.Entries.Single(e => e.Key == key);

    private static string[] Visible(Rig rig)
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible && !string.IsNullOrEmpty(t.Text)).Select(t => t.Text!)];
    }

    /// <summary>The box answers this command when the gate opens, and is not lost meanwhile.</summary>
    private static ManualResetEventSlim HoldAt(ScriptedBox box, string command)
    {
        var gate = new ManualResetEventSlim();
        Func<string, bool> before = box.Swallows;
        box.Swallows = c =>
        {
            if (c == command) gate.Wait(800); // the app waits for 1 s
            return before(c);
        };
        return gate;
    }

    /// <summary>Each answer takes this long, as through a driver that was installed before.</summary>
    private static void Slow(ScriptedBox box, int milliseconds)
    {
        Func<string, bool> before = box.Swallows;
        box.Swallows = c =>
        {
            Thread.Sleep(milliseconds);
            return before(c);
        };
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_the_readout_the_pages_open_with_all_values_and_nothing_is_asked_twice(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        var progress = new List<string>();
        rig.Link.Settings.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName == nameof(SettingsReadout.Progress)) progress.Add(rig.Link.Settings.Progress);
        };
        await Rig.Until(() => rig.Link.Settings.IsComplete, "the readout");
        await Rig.Until(() => !rig.Shell.Settings.IsReading, "its end");
        foreach (string key in new[] { "settings", "box-settings", "settings" })
        {
            SettingsViewModel page = PageOf(rig, key);
            rig.Shell.SelectedPage = page;
            Assert.Equal((true, "", "", ""), (page.IsReady, page.Waiting, page.Old, page.Result));
            Assert.Equal(Count / 2, page.Entries.Count());
            Assert.All(page.Entries, e => Assert.Equal((100 + int.Parse(e.Key[4..6])).ToString(), e.InBox));
            Assert.Contains(page.Entries.First().InBox, Visible(rig));
        }

        await Task.Delay(300);
        Assert.All(Enumerable.Range(0, Count), i => Assert.Equal((1, 1), (Asked(box, ":53," + i + "#"), Asked(box, ":51," + KeyOf(i) + "#"))));
        Assert.Equal(1, Asked(box, ":51,box.name#"));

        // real counts, each a step further
        Assert.Equal(Enumerable.Range(1, Count - 1).Select(n => Texts.ReadingSettingsAt(n, Count)), progress.Where(p => p != "" && p != Texts.ReadingSettings).Distinct().Where(p => p != Texts.ReadingSettingsAt(0, Count) && p != Texts.ReadingSettingsAt(Count, Count)));
        Assert.Equal("", progress[^1]);
    }

    [AvaloniaTheory]
    [InlineData("settings")]
    [InlineData("box-settings")]
    public async Task A_page_opened_during_the_readout_shows_how_far_it_is(string key)
    {
        using ScriptedBox box = NewBox();
        Slow(box, 20);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        SettingsViewModel page = PageOf(rig, key);
        var shown = new List<(string Page, string Panel)>();
        rig.Shell.SelectedPage = page;
        page.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName == nameof(page.Waiting) && page.Waiting != "") shown.Add((page.Waiting, string.Join("\n", Visible(rig))));
        };
        await Rig.Until(() => page.IsReady, "the settings");
        Assert.Contains(shown, s => s.Page == Texts.ReadingSettingsAt(Count / 2, Count));
        Assert.All(shown, s => Assert.Contains(s.Page, s.Panel)); // it is never empty while it waits
        Assert.Equal("", page.Waiting);
        await Rig.Until(() => !rig.Shell.Settings.IsReading, "the end");
        Assert.DoesNotContain(Visible(rig), t => t.StartsWith(Texts.ReadingSettings.TrimEnd('.')));
    }

    [AvaloniaFact]
    public async Task The_notice_about_an_interrupted_update_and_the_readout_leave_each_other_alone()
    {
        using ScriptedBox box = NewBox();
        ManualResetEventSlim gate = HoldAt(box, ":51," + KeyOf(5) + "#");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => Asked(box, ":51," + KeyOf(5) + "#") == 1, "the middle of the readout");
        rig.Shell.Update.ShowWaiting(["51AB00000003"]); // another box
        string[] during = Visible(rig);
        gate.Set();
        Assert.Contains(RecoveryTexts.Notice, during);
        Assert.Contains(during, t => t.StartsWith(Texts.ReadingSettings.TrimEnd('.')));

        await Rig.Until(() => rig.Link.Settings.IsComplete && !rig.Shell.Settings.IsReading, "the readout");
        Assert.Contains(RecoveryTexts.Notice, Visible(rig));
        rig.Shell.SelectedPage = PageOf(rig, "settings");
        Assert.True(PageOf(rig, "settings").IsReady);
        rig.Shell.Update.ShowWaiting([]);
        Assert.Equal("", rig.Shell.Notice);
        Assert.True(PageOf(rig, "settings").IsReady);
    }

    /// <summary>With a box that is as slow as it can be, the command is the next one that the box gets.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_command_and_Stop_wait_behind_one_question_of_the_readout(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":30#"] = "OK";
        box.Answers[":61,2,1#"] = "OK";
        ManualResetEventSlim stop = HoldAt(box, ":51," + KeyOf(5) + "#"), command = HoldAt(box, ":51," + KeyOf(12) + "#");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await Rig.Until(() => Asked(box, ":51," + KeyOf(5) + "#") == 1, "the middle of the readout");
        Task<CommandResult> halt = rig.Link.ExecuteAsync(":30#");
        await Task.Delay(100);
        stop.Set();
        await Rig.Until(() => Asked(box, ":51," + KeyOf(12) + "#") == 1, "further on");
        Task<CommandResult> on = rig.Link.ExecuteAsync(":61,2,1#");
        await Task.Delay(100);
        command.Set();
        Assert.True((await halt).IsDone);
        Assert.True((await on).IsDone);
        await Rig.Until(() => rig.Link.Settings.IsComplete, "the readout goes on");

        string[] received = box.Received;
        Assert.InRange(Between(":51," + KeyOf(5) + "#", ":30#"), 0, 1);
        Assert.InRange(Between(":51," + KeyOf(12) + "#", ":61,2,1#"), 0, 1);

        // the questions of the readout in between
        int Between(string held, string sent) => received.Skip(Array.IndexOf(received, held) + 1).TakeWhile(c => c != sent).Count(c => c.StartsWith(":51") || c.StartsWith(":53"));
    }

    [AvaloniaFact]
    public async Task The_status_is_asked_for_during_the_readout()
    {
        using ScriptedBox box = NewBox();
        var sent = new System.Collections.Concurrent.ConcurrentQueue<(string Command, long At)>();
        box.Swallows = c =>
        {
            sent.Enqueue((c, Environment.TickCount64));
            return false;
        };
        Slow(box, 60);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => rig.Link.Settings.IsComplete, "the readout");
        (string Command, long At)[] received = [.. sent];
        int first = Array.FindIndex(received, s => s.Command == ":53,0#"), last = Array.FindIndex(received, s => s.Command == ":51," + KeyOf(Count - 1) + "#");
        int seconds = (int)((received[last].At - received[first].At) / 1000); // about 3 for 48 questions of 60 ms, more on a busy computer
        Assert.InRange(received[first..last].Count(s => s.Command == ":33#"), 1, seconds + 2); // one status in a second
    }

    [AvaloniaFact]
    public async Task What_is_typed_stays_while_all_values_are_read_again()
    {
        using ScriptedBox box = NewBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && !page.Readout.IsReading, "the settings");
        SettingEntry typed = Entry(page, KeyOf(2)), other = Entry(page, KeyOf(4));
        typed.Text = "70";
        (box.Answers[":51," + KeyOf(2) + "#"], box.Answers[":51," + KeyOf(4) + "#"]) = ("555", "444");
        var ready = new List<bool>();
        page.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName is nameof(page.IsReady) or nameof(page.Waiting)) ready.Add(page.IsReady && page.Waiting == "");
        };
        Slow(box, 10);
        page.ReadAgainCommand.Execute(null);
        Assert.True(typed.IsOld);
        Assert.Equal(Texts.GreyIsOld, page.Old);
        Assert.Contains(Texts.GreyIsOld, Visible(rig));
        Assert.False(page.ReadAgainCommand.CanExecute(null));
        await Rig.Until(() => !page.Readout.IsReading, "read again");
        Assert.Equal(("70", "555", true, "444", "444"), (typed.Text, typed.InBox, typed.IsChanged, other.Text, other.InBox));
        Assert.Equal((false, ""), (typed.IsOld, page.Old));
        Assert.DoesNotContain(false, ready);
    }

    /// <summary>The pages show changes that they did not make.</summary>
    [AvaloniaFact]
    public async Task A_change_in_the_console_shows_and_only_that_setting_is_read_again()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":24#"] = "OK";
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && !page.Readout.IsReading, "the settings");
        await rig.Link.ExecuteAsync(":52," + KeyOf(2) + ",700#");
        await Rig.Until(() => Entry(page, KeyOf(2)).InBox == "700", "the change");
        Assert.Equal(1, Asked(box, ":51," + KeyOf(4) + "#"));

        box.Answers[":51," + KeyOf(4) + "#"] = "0"; // the defaults
        await rig.Link.ExecuteAsync(":24#");
        await Rig.Until(() => Entry(page, KeyOf(4)).InBox == "0", "all are read again");
    }

    /// <summary>The app hears of it through the driver, also while it still reads.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Another_program_works_beside_the_readout_and_its_change_shows(bool isDuring)
    {
        using ScriptedBox box = NewBox();
        Slow(box, 15);
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: driver.Open);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => isDuring ? Asked(box, ":51," + KeyOf(6) + "#") > 0 : rig.Link.Settings.IsComplete, "the readout");
        string answer = await Task.Run(() => nina.Action("UpBox:SetSetting", KeyOf(2) + ",701"));
        Assert.Contains("Done", answer);
        await Rig.Until(() => page.IsReady && Entry(page, KeyOf(2)).InBox == "701" && rig.Link.Settings.IsComplete, "the change of the other program");
        Assert.Equal(700, (await rig.Link.SetAsync(KeyOf(4), "700")).IsDone ? 700 : 0);
    }

    /// <summary>During the readout and after it. The values stay on the page, but not as if they were of now.</summary>
    [AvaloniaTheory]
    [InlineData(6)]
    [InlineData(Count)]
    public async Task After_a_loss_everything_is_read_anew(int read)
    {
        using ScriptedBox box = NewBox();
        if (read < Count)
        {
            box.Swallows = c =>
            {
                if (c == ":51," + KeyOf(read) + "#") box.Silent = true;
                return box.Silent;
            };
        }

        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        SettingsViewModel page = PageOf(rig, "settings");
        if (read == Count)
        {
            await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
            box.Silent = true;
        }

        await Rig.Until(() => box.Silent && !rig.Shell.IsConnected, "the loss");
        Assert.False(rig.Link.Settings.IsReading);
        Assert.Equal(read == Count ? (true, "", Texts.SettingsAreOld) : (false, Texts.SettingsNeedABox, ""), (page.IsReady, page.Waiting, page.Old));
        Assert.All(page.Entries, e => Assert.True(e.IsOld));
        if (read == Count) Assert.Contains(Texts.SettingsAreOld, Visible(rig));

        for (int i = 0; i < Count; i++) box.Answers[":51," + KeyOf(i) + "#"] = "9";
        box.Swallows = _ => false;
        box.Silent = false;
        await Rig.Until(() => page.IsReady && rig.Link.Settings is { IsComplete: true, IsReading: false }, "read again");
        Assert.All(page.Entries, e => Assert.Equal(("9", false), (e.InBox, e.IsOld)));
        Assert.Equal("", page.Old);
    }

    /// <summary>The app was not told, only the identification shows it.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_restart_everything_is_read_anew(bool isThroughDriver)
    {
        int forgets = 0;
        using ScriptedBox box = NewBox();
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref forgets, 0) == 1;
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
        box.Answers[":51," + KeyOf(2) + "#"] = "3"; // was not saved before the restart
        Interlocked.Exchange(ref forgets, 1);
        await Rig.Until(() => Entry(page, KeyOf(2)) is { InBox: "3", IsOld: false }, "the value after the restart");
    }

    [AvaloniaFact]
    public async Task Another_box_and_another_firmware_leave_no_old_values()
    {
        using ScriptedBox box = NewBox(), other = NewBox();
        for (int i = 0; i < Count; i++) other.Answers[":51," + KeyOf(i) + "#"] = "8";
        other.Answers[":51," + KeyOf(4) + "#"] = "ERR,7"; // it has no value for this one
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");

        // the same box with an update that has fewer settings
        box.Silent = true;
        await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
        box.Answers[":32#"] = "UPBOX,BASE1,FW0.2.0,1,51AB00000002,0";
        Describe(box, 6);
        for (int i = 0; i < 6; i++) box.Answers[":51," + KeyOf(i) + "#"] = "6";
        box.Silent = false;
        await Rig.Until(() => rig.Shell.IsConnected && page.IsReady && rig.Link.Settings.IsComplete, "the new firmware");
        Assert.Equal([KeyOf(0), KeyOf(2), KeyOf(4)], page.Entries.Select(e => e.Key));
        Assert.All(page.Entries, e => Assert.Equal("6", e.InBox));
        Assert.Null(rig.Link.Settings.Last(KeyOf(10)));

        rig.Link.Connect(BoxTarget.Simulator(other.Address));
        Assert.Equal((false, 0), (page.IsReady, page.Entries.Count()));
        Assert.Null(rig.Link.Settings.Last(KeyOf(0)));
        await Rig.Until(() => rig.Link.Settings.Problem != "", "the refusal");
        await Rig.Until(() => page.Entries.Any() && page.Entries.All(e => e.InBox == (e.Key == KeyOf(4) ? "" : "8")), "the values of the other box");
    }

    /// <summary>One missed answer must not leave the pages without values until the user does something.</summary>
    [AvaloniaFact]
    public async Task A_missed_answer_is_asked_for_again()
    {
        int swallows = 1;
        using ScriptedBox box = NewBox();
        box.Swallows = c => c == ":51," + KeyOf(6) + "#" && Interlocked.Exchange(ref swallows, 0) == 1;
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "all values");
        Assert.Equal(("", "", false), (page.Waiting, page.Result, page.IsResultBad));
    }

    /// <summary>How often the box was asked about settings.</summary>
    private static int Questions(ScriptedBox box) => box.Received.Count(c => c.StartsWith(":51") || c.StartsWith(":53") || c.StartsWith(":50"));

    /// <summary>Gives the box a CRC for its values, so that a profile can be made of them.</summary>
    private static void Sign(ScriptedBox box)
    {
        SettingInfo[] known = [.. Enumerable.Range(0, Count).Select(i => new SettingInfo(KeyOf(i), i % 2 == 0 ? SettingScope.RigProfile : SettingScope.Box, SettingType.Integer, 0, 1000, "0"))];
        Dictionary<string, string> values = known.ToDictionary(s => s.Key, s => box.Answers[":51," + s.Key + "#"]);
        box.Answers[":57#"] = "F,,," + RigProfile.Create("x", known, values).Crc(known) + ",0,1";
    }

    private static async Task<string> ReportOf(Rig rig)
    {
        Task<string> report = Report.MakeAsync(rig.Link, rig.Log);
        Assert.True(await Task.WhenAny(report, Task.Delay(Protocol.Tests.Waiting.LimitMs)) == report, "the report does not end"); // with a box that does not answer it takes a few seconds, on a busy computer half a minute
        return await report;
    }

    /// <summary>
    /// One question is never answered, or never so that it can be understood, or always too late. After each the box is identified again, but
    /// it has not restarted. The readout ends, all other settings are there, and nothing is asked without a pause.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(":51,new.12.x#", null, false)]
    [InlineData(":51,new.12.x#", null, true)]
    [InlineData(":51,new.12.x#", "ERR,x", false)]
    [InlineData(":51,new.12.x#", "ERR,x", true)]
    [InlineData(":53,12#", null, false)]
    [InlineData(":53,12#", null, true)]
    [InlineData(":53,12#", "WHAT", false)]
    [InlineData(":53,12#", "WHAT", true)]
    [InlineData(":88#", null, false)]
    [InlineData(":88#", null, true)]
    [InlineData(":88#", "WHAT,1,2", false)]
    [InlineData(":88#", "WHAT,1,2", true)]
    [InlineData(":33#", null, false)]
    [InlineData(":33#", null, true)]
    [InlineData(":33#", "WHAT,1,2", false)]
    [InlineData(":33#", "WHAT,1,2", true)]
    [InlineData(":51,new.12.x#", Late, false)]
    [InlineData(":51,new.12.x#", Late, true)]
    [InlineData(":53,12#", Late, false)]
    [InlineData(":53,12#", Late, true)]
    [InlineData(":88#", Late, false)]
    [InlineData(":88#", Late, true)]
    [InlineData(":33#", Late, false)]
    [InlineData(":33#", Late, true)]
    public async Task A_question_that_never_gets_an_answer_does_not_hold_up_the_others(string question, string? answer, bool isThroughDriver)
    {
        using var folder = new Folder();
        using ScriptedBox box = NewBox();
        Sign(box);
        var times = new System.Collections.Concurrent.ConcurrentQueue<DateTimeOffset>();
        box.Swallows = c =>
        {
            if (c == question) times.Enqueue(DateTimeOffset.UtcNow);
            return c == question && answer == null;
        };
        if (answer == Late) box.Delays = c => c == question ? 1500 : 0;
        else if (answer != null) box.Answers[question] = answer;
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), folder.Path, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        bool isPoll = question is ":88#" or ":33#";
        string why = question.StartsWith(":51") ? KeyOf(12) + ": " : "";
        if (isPoll) await Rig.Until(() => page.IsReady && rig.Link.Settings is { IsComplete: true, IsReading: false }, "all settings");
        else await Rig.Until(() => page.IsResultBad && page.Waiting == page.Result, "the reason");

        // the page
        Assert.Equal((isPoll, isPoll), (page.IsReady, page.Result == ""));
        if (!isPoll) Assert.StartsWith(Texts.CannotRead(why), page.Result);
        Assert.True(isPoll || Visible(rig).Contains(page.Result));
        Assert.All(Enumerable.Range(0, Count).Where(i => isPoll || i != 12), i => Assert.Equal("" + (100 + i), rig.Link.Settings.Last(KeyOf(i))));
        Assert.All(Enumerable.Range(0, Count).Where(i => isPoll || i != 12), i => Assert.InRange(Asked(box, ":51," + KeyOf(i) + "#"), 1, 1));
        if (!isPoll)
        {
            await Rig.Until(() => times.Count >= 3, "asked again");
            DateTimeOffset[] asked = [.. times];
            Assert.InRange(asked[1] - asked[0], TimeSpan.FromSeconds(0.9), TimeSpan.FromMinutes(2)); // after 1 s, then after 2 s
            Assert.InRange(asked[2] - asked[1], TimeSpan.FromSeconds(1.9), TimeSpan.FromMinutes(2));
        }

        // the report
        int before = Questions(box);
        string[] report = (await ReportOf(rig)).ReplaceLineEndings("\n").Split('\n');
        Assert.All(Enumerable.Range(0, Count), i => Assert.Equal(isPoll || i != 12, report.Contains(KeyOf(i) + " = " + (100 + i))));
        Assert.Equal(isPoll ? 0 : 1, report.Count(l => l.StartsWith(Texts.CannotRead(why))));

        // the Rig Profiles
        ProfilesViewModel profiles = await ProfilesTests.Go(rig);
        Directory.CreateDirectory(rig.ProfileFolder);
        ProfilesTests.Put(rig, "A.upbox.json", ProfileLibraryTests.Text("A", "\"new.00.x\": 5"));
        await ProfilesTests.Do(rig, profiles, Texts.ReadAgain);
        foreach (string button in new[] { ProfileTexts.Compare, ProfileTexts.Load })
        {
            await ProfilesTests.Do(rig, profiles, button);
            Assert.Equal((isPoll, !isPoll), (profiles.Comparison != null, profiles.IsResultBad));
            if (!isPoll) Assert.StartsWith(ProfileTexts.Failed(Texts.CannotRead(why)), profiles.Result);
        }

        await ProfilesTests.Do(rig, profiles, ProfileTexts.SaveNew);
        await ProfilesTests.Type(rig, "NameBox", "New");
        await ProfilesTests.Do(rig, profiles, ProfileTexts.Ok);
        Assert.Equal(isPoll, File.Exists(Path.Combine(rig.ProfileFolder, "New.upbox.json")));
        Assert.Equal(!isPoll, profiles.IsResultBad);
        Assert.InRange(Questions(box) - before, 1, 2 * Count + 60);

        // and then it is quiet
        before = Questions(box);
        await Task.Delay(3000);
        Assert.InRange(Questions(box) - before, 0, 4);
        Assert.True(rig.Shell.IsConnected);
    }

    /// <summary>
    /// The answer goes missing because the box restarts, so it never says that it has forgotten the app. A setting that was
    /// not saved is another one then, and so are all in safe mode.
    /// </summary>
    [AvaloniaTheory]
    [InlineData("41", "1", false)]
    [InlineData("41", "1", true)]
    [InlineData("1", "21", false)]
    [InlineData("1", "21", true)]
    [InlineData("11", "11", false)] // a failed write sets the flag too: before the restart the box had its stored settings, after it the defaults
    [InlineData("11", "11", true)]
    public async Task A_restart_behind_a_missed_answer_leaves_no_old_value(string flagsBefore, string flagsAfter, bool isThroughDriver)
    {
        int restarts = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":33#"] = "S,1,0," + flagsBefore + ",0";
        box.Swallows = c =>
        {
            if (c != ":33#" || Interlocked.Exchange(ref restarts, 0) == 0) return false;
            box.Answers[":33#"] = "S,1,0," + flagsAfter + ",0";
            for (int i = 0; i < Count; i++) box.Answers[":51," + KeyOf(i) + "#"] = "3";
            return true;
        };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
        Interlocked.Exchange(ref restarts, 1);
        await Rig.Until(() => page.Entries.All(e => e is { InBox: "3", IsOld: false }), "the values after the restart");
        Assert.Equal(2, Asked(box, ":51," + KeyOf(1) + "#"));
    }

    /// <summary>
    /// One answer comes when the app no longer waits for it: before the box is identified again, only after the first
    /// question for that (2.5 s), or when the connection is given up, which takes 3 s (4.5 s). It is taken for no other answer.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(":33#", 1500, false)]
    [InlineData(":33#", 1500, true)]
    [InlineData(":33#", 2500, false)]
    [InlineData(":33#", 2500, true)]
    [InlineData(":33#", 4500, false)]
    [InlineData(":33#", 4500, true)]
    [InlineData(":88#", 1500, false)]
    [InlineData(":88#", 2500, true)]
    [InlineData(":50#", 1500, false)]
    [InlineData(":50#", 1500, true)]
    [InlineData(":50#", 2500, false)]
    [InlineData(":50#", 2500, true)]
    [InlineData(":53,5#", 1500, false)]
    [InlineData(":53,5#", 1500, true)]
    [InlineData(":53,5#", 2500, false)]
    [InlineData(":53,5#", 2500, true)]
    [InlineData(":51,new.05.x#", 1500, false)]
    [InlineData(":51,new.05.x#", 1500, true)]
    [InlineData(":51,new.05.x#", 2500, false)]
    [InlineData(":51,new.05.x#", 2500, true)]
    [InlineData(":51,new.05.x#", 4500, false)]
    [InlineData(":51,new.05.x#", 4500, true)]
    [InlineData(":32#", 1500, false)] // after another question without an answer
    [InlineData(":32#", 1500, true)]
    public async Task A_late_answer_is_not_taken_for_another_one(string question, int milliseconds, bool isThroughDriver)
    {
        bool isAgain = question.StartsWith(":51"); // then the values follow each other, without the list between them
        int isRead = 0, isReading = 0, swallows = 1, delays = 1;
        long answeredAt = long.MaxValue; // the late answer
        using ScriptedBox box = NewBox();
        box.Answers[":88#"] = "A,0,0,0"; // otherwise it is asked only once
        box.Swallows = c =>
        {
            if (c == ":51,box.name#" && (!isAgain || Volatile.Read(ref isRead) == 1)) Volatile.Write(ref isReading, 1);
            return question == ":32#" && c == ":51," + KeyOf(5) + "#" && Interlocked.Exchange(ref swallows, 0) == 1;
        };
        box.Delays = c =>
        {
            if (c != question || Volatile.Read(ref isReading) == 0 || Interlocked.Exchange(ref delays, 0) == 0) return 0;
            Volatile.Write(ref answeredAt, DateTimeOffset.UtcNow.AddMilliseconds(milliseconds).UtcTicks);
            return milliseconds;
        };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsReadout readout = rig.Link.Settings;
        var wrong = new List<string>();
        void Look()
        {
            for (int i = 0; i < Count; i++)
            {
                if (readout.Last(KeyOf(i)) is { } value && value != "" + (100 + i)) wrong.Add(KeyOf(i) + " = " + value);
            }

            if (readout.Last(SettingsReadout.BoxNameKey) is { } name && name != "Garden rig") wrong.Add(name);
        }

        readout.Answered += _ => Look();
        readout.Changed += Look;
        bool isLost = false;
        rig.Link.Changed += () => isLost |= Volatile.Read(ref delays) == 0 && !rig.Shell.IsConnected;
        SettingsViewModel page = PageOf(rig, "settings");
        if (isAgain)
        {
            await Rig.Until(() => readout is { IsComplete: true, IsReading: false }, "the first readout");
            Volatile.Write(ref isRead, 1);
            readout.ReadAgain();
        }

        // All values can be there before the late answer, and the connection can still be given up then.
        await Rig.Until(() => rig.Shell.IsConnected && rig.Link.Snapshot?.Get(Polls.Status) is { } status && status.Time.UtcTicks > Volatile.Read(ref answeredAt) &&
            page.IsReady && readout is { IsComplete: true, IsReading: false }, "all values, and a status after the late answer");
        if (milliseconds == 4500) Assert.True(isLost, "the connection was not given up");
        int asked = Questions(box);
        await Task.Delay(2500); // what is still on its way
        Look();
        Assert.Empty(wrong);
        Assert.Equal((true, true, false, ""), (rig.Shell.IsConnected, readout.IsComplete, readout.IsInDoubt, page.Old));
        Assert.All(page.Entries, e => Assert.Equal(("" + (100 + int.Parse(e.Key[4..6])), false), (e.InBox, e.IsOld)));
        Assert.Equal(asked, Questions(box));
    }

    /// <summary>
    /// The status from before the restart comes when the app no longer waits for it. Taken for the one after the restart it
    /// would say that nothing has changed.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(1500, false)]
    [InlineData(1500, true)]
    [InlineData(2500, false)]
    [InlineData(2500, true)]
    public async Task A_late_status_from_before_a_restart_does_not_hide_it(int milliseconds, bool isThroughDriver)
    {
        int restarts = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":33#"] = "S,1,0,41,0";
        box.Delays = c =>
        {
            if (c != ":33#" || Interlocked.Exchange(ref restarts, 0) == 0) return 0;
            box.Answers[":33#"] = "S,1,0,1,0";
            for (int i = 0; i < Count; i++) box.Answers[":51," + KeyOf(i) + "#"] = "3";
            return milliseconds;
        };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
        Interlocked.Exchange(ref restarts, 1);
        await Rig.Until(() => page.Entries.All(e => e is { InBox: "3", IsOld: false }), "the values after the restart");
        Assert.Equal(2, Asked(box, ":51," + KeyOf(1) + "#"));
    }

    /// <summary>
    /// With an EEPROM fault the status never tells whether the box has restarted, so all is read again after each missed
    /// answer. That ends too, also with a question that never gets an answer.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(":51,new.12.x#", false)]
    [InlineData(":51,new.12.x#", true)]
    [InlineData(":88#", false)]
    [InlineData(":88#", true)]
    public async Task With_an_EEPROM_fault_a_silent_question_does_not_hold_up_the_others(string question, bool isThroughDriver)
    {
        // The app asks :88# once a second. A busy computer needs longer than that for the others, which then begin again each time.
        if (await OthersAreReadAsync(question, isThroughDriver, 1000, 30_000)) return;
        if (await OthersAreReadAsync(question, isThroughDriver, 5000, 60_000)) return;
        Assert.True(await OthersAreReadAsync(question, isThroughDriver, 20_000, 2 * Protocol.Tests.Waiting.LimitMs), "the others are never all read");
    }

    /// <summary>False if they are not all read four times within the limit, and only because this computer is too slow for these polls.</summary>
    private static async Task<bool> OthersAreReadAsync(string question, bool isThroughDriver, int pollMs, int limitMs)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":33#"] = "S,1,0,11,0";
        var settings = new System.Collections.Concurrent.ConcurrentQueue<long>(); // when the box was asked for one
        box.Swallows = c =>
        {
            if (c.StartsWith(":51,new.")) settings.Enqueue(Environment.TickCount64);
            return c == question;
        };
        var driver = new FakeDriver(box.Address) { OpenBox = Open, LookMs = pollMs / 2 };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? driver.Open : target => Open(target.Key));
        await rig.UntilConnected();
        SettingsReadout readout = rig.Link.Settings;
        int[] others = [.. Enumerable.Range(0, Count).Where(i => question == ":88#" || i != 12)];
        long start = Environment.TickCount64;
        for (int time = 0; time < 4; time++)
        {
            int asked = Asked(box, ":51," + KeyOf(0) + "#");
            bool AreRead() => Asked(box, ":51," + KeyOf(0) + "#") > asked && others.All(i => !readout.IsOutdated(KeyOf(i)));
            await Rig.Until(() => AreRead() || Environment.TickCount64 - start > limitMs, "all others again");
            if (AreRead()) continue;
            long[] times = [.. settings];
            long[] gaps = [.. times.Zip(times.Skip(1), (a, b) => b - a).Order()];
            Assert.True(gaps[gaps.Length / 2] * Count > pollMs / 2, "not all others again, although one takes only " + gaps[gaps.Length / 2] + " ms");
            return false;
        }

        string report = await ReportOf(rig);
        Assert.All(others, i => Assert.Contains(KeyOf(i) + " = " + (100 + i), report));
        int before = Questions(box);
        await Task.Delay(5000);
        Assert.InRange(Questions(box) - before, 0, 8 * Count);
        Assert.True(rig.Shell.IsConnected);
        return true;

        BoxSession Open(string address)
        {
            var session = new BoxSession(address, null, () => [], a => new BoundedLink(new TcpLink(a)), new(PollMs: pollMs));
            foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) session.Add(poll);
            return session;
        }
    }

    /// <summary>
    /// Only the setting without an answer waits for its pause, not all the others. The driver also tells of the restart by
    /// <see cref="IBoxSession.SettingsChangedElsewhere"/>, which does not end the pause either. The pause before the restart
    /// goes on, so what is left of it after the others can be short.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_restart_the_others_do_not_wait_for_a_setting_without_an_answer(bool isThroughDriver)
    {
        // On a busy computer the pause can be over before the app notices the restart. That tells nothing.
        for (int time = 0; time < 5; time++)
        {
            if (await PauseOverRestartAsync(isThroughDriver) is not { } pause) continue;
            Assert.InRange(pause, 1000 + 4000 - Early, 120_000);
            return;
        }

        Assert.Fail("the pause was always over before the app had noticed the restart");
    }

    /// <summary>
    /// The milliseconds from the last question before the restart to the next one, for the setting without an answer. Null
    /// if its pause was over before the app had noticed the restart.
    /// </summary>
    private static async Task<long?> PauseOverRestartAsync(bool isThroughDriver)
    {
        int questions = 0, statuses = 0;
        bool isRestarted = false;
        long noticedAt = 0;
        using ScriptedBox box = NewBox();
        var sent = new System.Collections.Concurrent.ConcurrentQueue<(string Command, long At)>();
        string silent = ":51," + KeyOf(12) + "#";
        box.Swallows = c =>
        {
            sent.Enqueue((c, Environment.TickCount64));
            if (c == silent) questions++;
            return c == silent;
        };
        box.Forgets = c =>
        {
            // In the pause of 4 s after the third question. Not at the first status, which follows the missed answer: the
            // driver tells of a restart only if it has seen the box since.
            if (c != ":33#" || questions < 3 || ++statuses != 2) return false;
            for (int i = 0; i < Count; i++) box.Answers[":51," + KeyOf(i) + "#"] = "3";
            Volatile.Write(ref isRestarted, true);
            return true;
        };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsReadout readout = rig.Link.Settings;
        readout.Changed += () =>
        {
            if (noticedAt == 0 && Volatile.Read(ref isRestarted) && readout.IsOutdated(KeyOf(0))) noticedAt = Environment.TickCount64;
        };
        await Rig.Until(() => Enumerable.Range(0, Count).All(i => i == 12 || readout.Get(KeyOf(i)) == "3"), "the values after the restart");
        Assert.NotEqual(0, noticedAt);
        int asked = sent.Count(s => s.Command == silent && s.At <= noticedAt);
        await Rig.Until(() => Asked(box, silent) > asked, "the silent one again");
        (string Command, long At)[] all = [.. sent];
        int again = Array.FindIndex(all, s => s.Command == silent && s.At > noticedAt);
        long before = all[..again].Last(s => s.Command == silent).At;
        return asked == 3 && noticedAt - before < 4000 ? all[again].At - before : null; // the pause begins 1 s after the question
    }

    /// <summary>What a question can come to the box too late, so that the next one seems to come too early.</summary>
    private const int Early = 500;

    /// <summary>What can happen during a pause.</summary>
    public enum Event
    {
        ChangeInDriver, ChangeInApp, Restart, RestartBehindDriver, Loss,
    }

    /// <summary>The box does not answer this question the first times. The queue gets the time of each.</summary>
    private static System.Collections.Concurrent.ConcurrentQueue<long> Silence(ScriptedBox box, string question, int times)
    {
        var asked = new System.Collections.Concurrent.ConcurrentQueue<long>();
        box.Swallows = c =>
        {
            if (c != question) return false;
            asked.Enqueue(Environment.TickCount64);
            return asked.Count <= times;
        };
        return asked;
    }

    /// <summary>
    /// Another program or the app changes a setting again and again, more often than the pause of a silent one. That one is
    /// asked all the same, never before its pause is over, and its value appears while the changes go on. On a busy computer
    /// a change waits until the others are read: if they never are, the silent one has no turn.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(":51,new.12.x#", Event.ChangeInDriver, 3)]
    [InlineData(":51,new.12.x#", Event.ChangeInDriver, 5)]
    [InlineData(":51,new.12.x#", Event.ChangeInApp, 3)]
    [InlineData(":51,new.12.x#", Event.ChangeInApp, 5)]
    [InlineData(":53,12#", Event.ChangeInDriver, 3)] // then the list waits
    public async Task Changes_do_not_keep_a_silent_setting_from_being_asked(string question, Event change, int seconds)
    {
        using ScriptedBox box = NewBox();
        var asked = Silence(box, question, 4); // pauses of 1, 2, 4 and 8 s
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device? nina = change == Event.ChangeInDriver ? driver.Connect() : null;
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: nina != null ? driver.Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => !asked.IsEmpty, "the silent question");
        using var end = new CancellationTokenSource();
        Task changes = ChangeAsync();
        await Rig.Until(() => page.IsReady && rig.Link.Settings.Last(KeyOf(12)) == "112", "the value of the silent one");
        Assert.False(changes.IsCompleted);
        await end.CancelAsync();
        await changes;

        // A change just before the missed answer can hide a restart. The list is then read again at once, as after each restart.
        if (question.StartsWith(":53")) return;
        long[] times = [.. asked];
        for (int i = 0; i < 4; i++) Assert.InRange(times[i + 1] - times[i], 1000 + (1000 << i) - Early, 120_000);

        async Task ChangeAsync()
        {
            for (int value = 700; !end.IsCancellationRequested; value = value == 709 ? 700 : value + 1)
            {
                string to = value.ToString();
                if (nina != null) await Task.Run(() => nina.Action("UpBox:SetSetting", KeyOf(4) + "," + to));
                else await rig.Link.SetAsync(KeyOf(4), to);
                await Task.WhenAny(Task.Delay(seconds * 1000, end.Token));
                await Rig.Until(() => end.IsCancellationRequested || Enumerable.Range(0, Count).All(i => i == 12 || !rig.Link.Settings.IsOutdated(KeyOf(i))), "the others");
            }
        }
    }

    /// <summary>
    /// Something happens once, at different moments of a pause of 4 s. The question comes when it would have come anyway,
    /// and the next pause is the usual one of 8 s: what happened is not a missed answer.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(Event.ChangeInDriver)]
    [InlineData(Event.ChangeInApp)]
    [InlineData(Event.Restart)]
    [InlineData(Event.RestartBehindDriver)]
    [InlineData(Event.Loss)]
    public async Task Whenever_something_happens_in_a_pause_it_stays_as_long_as_it_is(Event what)
    {
        const int TooLate = 1500;
        int[] moments = what == Event.Loss ? [1100, 1600, 2100] : [1300, 2300, 3300, 4300]; // after the question, so 1 s less after the start of the pause
        for (int time = 0; ; time++)
        {
            // On a busy computer everything can be late, but nothing early. The others come first, so what counts is how long
            // the box was asked for no setting although the pause was over.
            long[][] pauses = await Task.WhenAll(moments.Select(m => PausesAsync(what, m)));
            Assert.All(pauses, p => Assert.True(p[0] >= 5000 - Early && p[1] >= 9000 - Early, "too early: " + Tell()));
            if (pauses.All(p => p[2] <= TooLate && p[3] <= TooLate)) return;
            if (time == 3) Assert.Fail("always too late: " + Tell());

            string Tell() => string.Join("; ", pauses.Select(p => string.Join(", ", p)));
        }
    }

    /// <summary>From the third question to the fourth, in which it happens, and on to the fifth. Then how much too late each was.</summary>
    private static async Task<long[]> PausesAsync(Event what, int moment)
    {
        using ScriptedBox box = NewBox();
        var asked = Silence(box, ":51," + KeyOf(12) + "#", int.MaxValue);
        var answered = new System.Collections.Concurrent.ConcurrentQueue<long>(); // when the others were asked for
        box.Delays = c =>
        {
            if (c.StartsWith(":5")) answered.Enqueue(Environment.TickCount64);
            return 0;
        };
        int restarts = 0;
        Func<string, bool> happens = c => c == ":33#" && Interlocked.Exchange(ref restarts, 0) == 1;
        if (what == Event.Loss) box.HangsUp = happens;
        else box.Forgets = happens;
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: what is Event.ChangeInDriver or Event.RestartBehindDriver ? driver.Open : null);
        await rig.UntilConnected();
        using FakeDriver.Device? nina = what == Event.ChangeInDriver ? driver.Connect() : null;
        await Rig.Until(() => asked.Count == 3, "the third question");
        int others = Asked(box, ":51," + KeyOf(4) + "#");
        await Task.Delay(moment);
        if (nina != null) await Task.Run(() => nina.Action("UpBox:SetSetting", KeyOf(4) + ",700"));
        else if (what == Event.ChangeInApp) await rig.Link.SetAsync(KeyOf(4), "700");
        else Interlocked.Exchange(ref restarts, 1);
        await Rig.Until(() => asked.Count == 5, "the fifth question");
        Assert.True(Asked(box, ":51," + KeyOf(4) + "#") > others, "the app did not notice");
        long[] times = [.. asked];
        return [times[3] - times[2], times[4] - times[3], LateBy(3, times[2] + 5000), LateBy(4, RoundEnd() + 8000)];

        long LateBy(int i, long due) => times[i] - Math.Max(due, answered.Where(t => t <= times[i]).Max());

        // If the app notices it only while the fourth question waits for its answer, it reads the others in the same round,
        // and the next pause begins after them. A busy computer needs seconds for that.
        long RoundEnd() => answered.Where(t => t > times[3]).Aggregate(times[3] + 1000, (end, t) => t < end + 1000 ? Math.Max(end, t) : end);
    }

    /// <summary>
    /// While only the silent setting is left, nothing is being read: the page names it, and the user can end the pause.
    /// Both with a page that never had all values, and with one that had them.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(Event.ChangeInDriver, false)]
    [InlineData(Event.ChangeInDriver, true)]
    [InlineData(Event.ChangeInApp, true)]
    [InlineData(Event.Restart, false)]
    [InlineData(Event.Restart, true)]
    [InlineData(Event.RestartBehindDriver, true)]
    public async Task In_the_pause_the_page_names_the_silent_setting_and_can_read_again(Event what, bool wasRead)
    {
        string silent = ":51," + KeyOf(12) + "#";
        int restarts = 0;
        using ScriptedBox box = NewBox();
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref restarts, 0) == 1;
        System.Collections.Concurrent.ConcurrentQueue<long> asked = wasRead ? [] : Silence(box, silent, 5);
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: what is Event.ChangeInDriver or Event.RestartBehindDriver ? driver.Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        if (wasRead) await Rig.Until(() => page.IsReady && page.Readout is { IsComplete: true, IsReading: false }, "the readout");
        else await rig.UntilConnected();
        using FakeDriver.Device? nina = what == Event.ChangeInDriver ? driver.Connect() : null;
        if (wasRead)
        {
            asked = Silence(box, silent, 5);
            page.ReadAgainCommand.Execute(null);
        }

        await Rig.Until(() => asked.Count == 5 && !page.Readout.IsOutdated(KeyOf(4)), "the fifth question");
        await Task.Delay(1500); // into the pause of 15 s, in which a busy computer reads the others twice
        int others = Asked(box, ":51," + KeyOf(4) + "#");
        if (nina != null) await Task.Run(() => nina.Action("UpBox:SetSetting", KeyOf(4) + ",700"));
        else if (what == Event.ChangeInApp) await rig.Link.SetAsync(KeyOf(4), "700");
        else Interlocked.Exchange(ref restarts, 1);
        await Rig.Until(() => Asked(box, ":51," + KeyOf(4) + "#") > others && Enumerable.Range(0, Count).All(i => page.Readout.IsOutdated(KeyOf(i)) == (i == 12)) && !page.Readout.IsReading, "the others");

        Assert.Equal(5, asked.Count);
        Assert.StartsWith(Texts.CannotRead(KeyOf(12) + ": "), page.Result);
        Assert.Equal((wasRead, wasRead ? "" : page.Result, true), (page.IsReady, page.Waiting, page.IsResultBad));
        Assert.Contains(page.Result, Visible(rig));
        Assert.DoesNotContain(Visible(rig), t => t.StartsWith(Texts.ReadingSettings.TrimEnd('.')));
        Assert.True(page.ReadAgainCommand.CanExecute(null));

        long clickedAt = Environment.TickCount64;
        page.ReadAgainCommand.Execute(null);
        await Rig.Until(() => page.IsReady && page.Readout is { IsComplete: true, IsReading: false }, "all values");
        long[] times = [.. asked];
        Assert.True(times[5] - times[4] < 1000 + 15000 - Early, $"at the end of the pause: {times[5] - times[4]}, clicked at {clickedAt - times[4]}");
        Assert.Equal(("", ""), (page.Result, page.Old));
    }

    /// <summary>The status says "not saved" before and after the restart, because a program has changed a setting right after it.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_change_right_after_a_hidden_restart_does_not_hide_it(bool isThroughDriver)
    {
        int restarts = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":33#"] = "S,1,0,41,0";
        Task<CommandResult>? change = null;
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? driver.Open : null);
        IBoxSession session = rig.Link.Session!;
        box.Swallows = c =>
        {
            if (c != ":33#" || Interlocked.Exchange(ref restarts, 0) == 0) return false;
            for (int i = 0; i < Count; i++) box.Answers[":51," + KeyOf(i) + "#"] = "3";
            change = session.ExecuteAsync(":52," + KeyOf(4) + ",700#"); // the page does not hear of it from the app
            return true;
        };
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
        Interlocked.Exchange(ref restarts, 1);
        await Rig.Until(() => change is { IsCompleted: true } && page.Entries.All(e => !e.IsOld && e.InBox == (e.Key == KeyOf(4) ? "700" : "3")), "the values after the restart");
    }

    /// <summary>Nothing says whether the box has restarted, so the page does not show the values as those of now.</summary>
    [AvaloniaTheory]
    [InlineData(false, false)]
    [InlineData(true, false)]
    [InlineData(false, true)]
    [InlineData(true, true)]
    public async Task Without_a_status_the_values_are_grey(bool isThroughDriver, bool isLate)
    {
        using ScriptedBox box = NewBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "the readout");
        if (isLate) box.Delays = c => c == ":33#" ? 1500 : 0;
        else box.Swallows = c => c == ":33#";
        await Rig.Until(() => page.Old == Texts.GreyIsOld, "the doubt");
        Assert.All(page.Entries, e => Assert.True(e.IsOld));
        int asked = Questions(box);
        await Task.Delay(3000);
        Assert.Equal((asked, Texts.GreyIsOld), (Questions(box), page.Old));
        box.Swallows = _ => false;
        box.Delays = _ => 0;
        await Rig.Until(() => page.Old == "", "the status");
        Assert.All(page.Entries, e => Assert.False(e.IsOld));
        Assert.Equal(asked, Questions(box));
    }

    /// <summary>A box that restarts all the time, or says so, is not asked without a pause, and nobody waits for ever.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_box_that_keeps_restarting_ends_the_readout_with_a_reason(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        Slow(box, 5);
        box.Forgets = c => c == ":88#";
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await rig.UntilConnected();
        string report = await ReportOf(rig);
        Assert.Contains("== " + ReportTexts.SettingSection + " ==", report);
        await Task.Delay(8000);
        int before = Questions(box);
        await Task.Delay(5000);
        Assert.InRange(Questions(box) - before, 0, 8 * Count);
    }

    /// <summary>
    /// An answer can come after the window is closed. Between two tests Avalonia has no UI thread, and whoever asks for it on
    /// another thread then gets a new one that cannot run: the next test failed with PlatformNotSupportedException.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_late_answer_of_the_list_does_not_make_a_UI_thread(bool isThroughDriver)
    {
        FieldInfo uiThread = typeof(Dispatcher).GetField("s_uiThread", BindingFlags.Static | BindingFlags.NonPublic)!;
        using ScriptedBox box = NewBox();
        using ManualResetEventSlim gate = HoldAt(box, ":53,0#"), isAnswered = new();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        rig.Link.Exchanged += t =>
        {
            if (t.Command.StartsWith(":53,", StringComparison.Ordinal) && t.Reply.Kind == ReplyKind.Value) isAnswered.Set();
        };
        await Rig.Until(() => Asked(box, ":53,0#") > 0, "the list");
        object ui = uiThread.GetValue(null)!;
        object? made;
        try
        {
            // no await in here: this thread stands still, as if there was no app
            uiThread.SetValue(null, null);
            gate.Set();
            Assert.True(isAnswered.Wait(Protocol.Tests.Waiting.LimitMs));
            Thread.Sleep(300);
            made = uiThread.GetValue(null);
        }
        finally { uiThread.SetValue(null, ui); }

        Assert.Null(made);
        await Rig.Until(() => rig.Link.Settings.IsComplete, "all values");
    }

    /// <summary>Nothing of the readout is left behind when the app closes in the middle of it.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task The_readout_ends_with_the_connection(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        Slow(box, 20);
        var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await Rig.Until(() => Asked(box, ":53,3#") > 0, "a part of the list");
        await rig.DisposeAsync();
        await Task.Delay(500); // for a question that was on its way
        int asked = box.Received.Length;
        Assert.False(await rig.Link.Settings.FinishAsync());
        await Task.Delay(1500); // longer than the first pause
        Assert.Equal(asked, box.Received.Length);
    }

    /// <summary>With every answer of 18 ms, as the driver of version 0.1 gives them on USB.</summary>
    [AvaloniaFact]
    public async Task An_older_driver_is_only_slower()
    {
        using ScriptedBox box = NewBox();
        Slow(box, 18);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: new FakeDriver(box.Address).Open);
        SettingsViewModel page = PageOf(rig, "settings");
        await Rig.Until(() => rig.Shell.Settings.Part is > 0 and < 1, "a part of it");
        Assert.Contains(Visible(rig), t => t == rig.Shell.Settings.Progress);
        await Rig.Until(() => page.IsReady && rig.Link.Settings.IsComplete, "all values");
    }
}
