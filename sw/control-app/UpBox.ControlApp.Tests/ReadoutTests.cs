// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The one readout of the settings for all pages (#511).</summary>
public class ReadoutTests
{
    private const int Count = 24;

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
        Slow(box, 60);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => rig.Link.Settings.IsComplete, "the readout");
        string[] received = box.Received;
        int first = Array.IndexOf(received, ":53,0#"), last = Array.IndexOf(received, ":51," + KeyOf(Count - 1) + "#");
        Assert.InRange(received[first..last].Count(c => c == ":33#"), 1, 10); // 48 questions of 60 ms, and one status in a second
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
