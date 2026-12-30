// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Threading;
using Avalonia.VisualTree;

namespace UpBox.ControlApp.Tests;

public class SettingsTests
{
    private const string ApplyOne = "Apply 1 change";

    private static int schema = 1000;

    /// <summary>Gives the box these settings: the answer to <c>:53</c> and the value.</summary>
    private static void Script(ScriptedBox box, params (string Line, string Value)[] settings)
    {
        // the library remembers a list per firmware and schema
        box.Answers[":50#"] = "N," + settings.Length + "," + Interlocked.Increment(ref schema);
        for (int i = 0; i < settings.Length; i++)
        {
            box.Answers[":53," + i + "#"] = settings[i].Line;
            box.Answers[":51," + settings[i].Line.Split(',')[0] + "#"] = settings[i].Value;
        }
    }

    /// <summary>All settings of the firmware in this repository, with their defaults.</summary>
    private static (string Line, string Value)[] Firmware()
    {
        DirectoryInfo dir = new(Path.GetDirectoryName(ThisFile())!);
        const string Table = "fw/lib/upbox_control/src/upbox/settings_table.inc";
        while (!File.Exists(Path.Combine(dir.FullName, Table))) dir = dir.Parent!;
        return [.. Regex.Matches(File.ReadAllText(Path.Combine(dir.FullName, Table)), @"^UPBOX_SETTING\(\w+, ""([^""]+)"", \d+, k(\w)\w+, k(\w)\w+, (-?\d+), (-?\d+), (-?\d+)\)", RegexOptions.Multiline)
            .Select(m => m.Groups).Select(g =>
            {
                string type = g[3].Value.ToLowerInvariant(), standard = type == "t" ? "" : g[6].Value;
                return (g[1].Value + "," + g[2].Value + "," + type + "," + g[4].Value + "," + g[5].Value + "," + standard, standard);
            })];
    }

    private static string ThisFile([CallerFilePath] string path = "") => path;

    private static async Task<(Rig Rig, SettingsViewModel Page)> Open(string address, string page = "settings")
    {
        var rig = new Rig(new(BoxTarget.Simulator(address), page));
        var settings = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => settings.IsReady, "the settings");
        return (rig, settings);
    }

    private static SettingEntry Entry(SettingsViewModel page, string key) => page.Entries.Single(e => e.Key == key);

    /// <summary>Goes to the group of the setting and gives its field in the window.</summary>
    private static T Field<T>(Rig rig, SettingsViewModel page, string key)
        where T : Control
    {
        page.SelectedGroup = page.Groups.Single(g => g.Shown.Any(e => e.Key == key));
        rig.Window.UpdateLayout();
        T field = rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.IsEffectivelyVisible && c.DataContext is SettingEntry e && e.Key == key);
        field.BringIntoView();
        rig.Window.UpdateLayout();
        Dispatcher.UIThread.RunJobs();
        AvaloniaHeadlessPlatform.ForceRenderTimerTick(); // the mouse hits what was drawn last
        return field;
    }

    private static void Type(Rig rig, SettingsViewModel page, string key, string text)
    {
        TextBox field = Field<TextBox>(rig, page, key);
        rig.Click(field);
        Assert.True(field.IsFocused, "the click did not reach " + key);
        field.SelectAll();
        rig.Window.KeyTextInput(text);
    }

    private static string[] TextsAt(Rig rig, SettingsViewModel page, string key)
    {
        page.SelectedGroup = page.Groups.Single(g => g.Shown.Any(e => e.Key == key));
        rig.Window.UpdateLayout(); // the list is in the window only after the first layout with the settings
        ItemsControl list = rig.Window.GetVisualDescendants().OfType<ItemsControl>().Single(c => c.Name == "SettingList");
        return [.. list.ContainerFromItem(Entry(page, key))!.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible).Select(t => t.Text ?? "")];
    }

    private static bool IsVisible(Rig rig, string name)
    {
        rig.Window.UpdateLayout();
        return rig.Window.GetVisualDescendants().OfType<TextBlock>().Any(t => t.Name == name && t.IsEffectivelyVisible);
    }

    /// <summary>The user has written the applied value in another way than the box does. That is not a change.</summary>
    [AvaloniaTheory]
    [InlineData("5")]
    [InlineData("5,0")]
    [InlineData("5.0")]
    public async Task An_applied_value_follows_the_box_and_is_not_sent_again(string typed)
    {
        using var box = new ScriptedBox();
        Script(box, ("dew.1.offset,P,i,0,200,30", "30"), ("po.2.name,P,t,0,15,", "Camera"));
        (box.Answers[":52,dew.1.offset,50#"], box.Answers[":52,po.2.name,Guider#"]) = ("OK", "OK");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.IsReady, "the settings");
        SettingEntry offset = Entry(page, "dew.1.offset");
        offset.Text = typed;
        page.ApplyCommand.Execute(null);
        await Rig.Until(() => offset is { InBox: "5.0", IsChanged: false } && !page.ApplyCommand.IsRunning && !rig.Link.Settings.IsOutdated("dew.1.offset"), "the change");

        box.Answers[":51,dew.1.offset#"] = "70"; // another program or a profile
        rig.Link.Settings.ReadAgain();
        await Rig.Until(() => offset.InBox == "7.0", "the new value");
        Assert.Equal(("7.0", false, ""), (offset.Text, offset.IsChanged, page.Pending));
        Entry(page, "po.2.name").Text = "Guider";
        page.ApplyCommand.Execute(null);
        await Rig.Until(() => Entry(page, "po.2.name") is { InBox: "Guider", IsChanged: false } && !page.ApplyCommand.IsRunning, "the other change");
        Assert.Equal([":52,dew.1.offset,50#", ":52,po.2.name,Guider#"], box.Received.Where(c => c.StartsWith(":52")));
    }

    [AvaloniaFact]
    public async Task Only_the_settings_of_the_decision_need_Advanced()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        (string Line, string Value)[] all = Firmware();
        Assert.True(all.Length > 100);
        Script(box, all);
        string[] keys = [.. all.Select(s => s.Line.Split(',')[0])];

        // #317, Q67
        string[] advanced = [.. keys.Where(k => Regex.IsMatch(k, @"\.trip_ma$|\.inrush_ms$|^dew\.pwm_hz$|^mot\.\d\.(accel|mode|usteps|stall)$|^fp\.servo_id$")).Order()];
        Assert.Equal(1 + 4 + 4 + 4 + 1 + 12 + 1, advanced.Length);

        await using (var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), folder.Path))
        {
            var page = (SettingsViewModel)rig.Shell.SelectedPage;
            var boxPage = (SettingsViewModel)rig.Shell.Pages.Single(p => p.Key == "box-settings");
            await Rig.Until(() => page.IsReady, "the settings");
            rig.Shell.SelectedPage = boxPage;
            await Rig.Until(() => boxPage.IsReady, "the box settings");
            rig.Shell.SelectedPage = page;

            string[] Shown() => [.. page.Groups.Concat(boxPage.Groups).SelectMany(g => g.Shown).Select(e => e.Key).Order()];
            Assert.Equal(keys.Except(advanced).Order(), Shown());
            Assert.All(boxPage.Entries, e => Assert.Equal(Protocol.SettingScope.Box, e.Scope));

            rig.Click(rig.Window.GetVisualDescendants().OfType<CheckBox>().Single(c => c.Name == "AdvancedBox"));
            Assert.Equal(keys.Order(), Shown());

            // every setting of today's firmware has a name
            Assert.All(page.Entries.Concat(boxPage.Entries), e => Assert.NotEqual(e.Key, e.Name));
        }

        await using (var rig = new Rig(folder: folder.Path)) Assert.True(rig.Shell.IsAdvanced);
    }

    [AvaloniaFact]
    public async Task A_refused_value_is_marked_at_its_field()
    {
        using var box = new ScriptedBox();
        Script(box, ("po.2.name,P,t,0,15,", "Camera"), ("po.3.name,P,t,0,15,", "Mount"));
        box.Answers[":52,po.2.name,Guider#"] = "ERR,7";
        box.Answers[":52,po.3.name,Hub#"] = "OK";
        box.Answers[":58#"] = "po.2.name";
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Type(rig, page, "po.2.name", "Guider");
            Type(rig, page, "po.3.name", "Hub");
            rig.Click("Apply 2 changes");
            await Rig.Until(() => page.Result != "", "the result");

            Assert.True(page.IsResultBad);
            Assert.Contains(Protocol.BoxError.Describe(7), TextsAt(rig, page, "po.2.name"));
            Assert.Contains("wrong", Field<TextBox>(rig, page, "po.2.name").GetVisualAncestors().OfType<Border>().First(b => b.Classes.Contains("field")).Classes);
            Assert.Equal((Texts.NotAccepted, true), (page.Groups[0].Mark, page.Groups[0].IsBad));

            // the other one works, and the refused value is still there to correct
            Assert.Equal(("Hub", ""), (Entry(page, "po.3.name").InBox, Entry(page, "po.3.name").Error));
            Assert.Equal(("Camera", "Guider"), (Entry(page, "po.2.name").InBox, Entry(page, "po.2.name").Text));

            // also after a look at another page and after all values are read again
            rig.Shell.SelectedPage = rig.Shell.Boxes;
            rig.Shell.SelectedPage = page;
            await Rig.Until(() => page.ReadAgainCommand.CanExecute(null), "the end of the readout");
            int reads = box.Received.Count(c => c == ":51,po.3.name#");
            page.ReadAgainCommand.Execute(null);
            await Rig.Until(() => box.Received.Count(c => c == ":51,po.3.name#") > reads && page.ReadAgainCommand.CanExecute(null), "read again");
            Assert.Equal(("Guider", Protocol.BoxError.Describe(7)), (Entry(page, "po.2.name").Text, Entry(page, "po.2.name").Error));

            Type(rig, page, "po.2.name", "Camera");
            Assert.Equal(("", false), (Entry(page, "po.2.name").Error, Entry(page, "po.2.name").IsChanged));
        }
    }

    [AvaloniaFact]
    public async Task A_conflict_is_marked_at_both_settings()
    {
        using var box = new ScriptedBox();
        Script(box, ("in.trip_ma,P,i,1000,11500,11500", "5000"), ("in.warn_ma,P,i,1000,11000,11000", "4000"));
        box.Answers[":52,in.warn_ma,6000#"] = "ERR,22";
        box.Answers[":58#"] = "in.trip_ma";
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Type(rig, page, "in.warn_ma", "6000");
            rig.Click(ApplyOne);
            await Rig.Until(() => page.Result != "", "the result");
            string error = Entry(page, "in.warn_ma").Error;
            Assert.Contains("Input overcurrent limit", error);
            Assert.Contains("5000", error);
            Assert.Contains(Texts.Advanced, error); // the other one is hidden

            rig.Shell.IsAdvanced = true;
            Assert.Contains(Texts.InTheWayOf("Input warning"), TextsAt(rig, page, "in.trip_ma"));
            Assert.Single(box.Received, ":52,in.warn_ma,6000#"); // nothing else changed, so there was no reason to try again
        }
    }

    [AvaloniaTheory]
    [InlineData("0", "from 1.0 to 20.0")]
    [InlineData("20.1", "from 1.0 to 20.0")]
    [InlineData("3.05", "decimal")]
    [InlineData("warm", "number")]
    [InlineData("4,5", null)]
    [InlineData("4.5", null)]
    public async Task Values_are_checked_before_they_are_sent_and_have_the_unit_of_the_user(string typed, string? complaint)
    {
        using var box = new ScriptedBox();
        Script(box, ("dew.1.offset,P,i,10,200,30", "30"));
        box.Answers[":52,dew.1.offset,45#"] = "OK";
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            SettingEntry offset = Entry(page, "dew.1.offset");
            Assert.Equal(("3.0", "3.0", "°C, 1.0 to 20.0, default 3.0"), (offset.InBox, offset.Text, offset.Range));
            Type(rig, page, "dew.1.offset", typed);
            if (complaint == null) Assert.Equal("", offset.Error);
            else Assert.Contains(complaint, offset.Error);

            rig.Click(ApplyOne);
            await Rig.Until(() => page.Result != "", "the result");
            Assert.Equal(complaint == null ? 1 : 0, box.Received.Count(c => c.StartsWith(":52")));
            Assert.Equal(complaint == null ? "4.5" : "3.0", offset.InBox);
        }
    }

    [AvaloniaFact]
    public async Task A_setting_the_app_does_not_know_can_be_edited()
    {
        using var box = new ScriptedBox();
        Script(box, ("po.2.spare,P,i,0,5,1", "1"), ("warp.9.drive,X,q,,,engage", "engage"), ("warp.on,P,b,0,1,0", "0"));
        box.Answers[":52,warp.9.drive,full stop#"] = box.Answers[":52,po.2.spare,3#"] = box.Answers[":52,warp.on,1#"] = "OK";
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Contains("warp.9.drive", TextsAt(rig, page, "warp.9.drive")); // shown by its key
            Assert.Equal(["Power Output 2", "Other settings"], page.Groups.Select(g => g.Title));

            Type(rig, page, "po.2.spare", "3");
            Type(rig, page, "warp.9.drive", "full stop");
            ComboBox on = Field<ComboBox>(rig, page, "warp.on");
            rig.Click(on);
            rig.Click((Control)on.ContainerFromIndex(1)!);
            rig.Click("Apply 3 changes");
            await Rig.Until(() => page.Result != "", "the result");
            Assert.Equal(["3", "full stop", "1"], page.Entries.Select(e => e.InBox));
            Assert.False(page.IsResultBad);
        }
    }

    [AvaloniaFact]
    public async Task Newer_firmware_may_have_more_choices_or_another_type()
    {
        using var box = new ScriptedBox();
        Script(box, ("dew.1.boot,P,i,0,3,0", "3"), ("mot.1.home,P,t,0,15,", "left"), ("mot.1.usteps,P,i,1,256,16", "16"));
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal(["Off", "Manual", "Automatic", "3"], Entry(page, "dew.1.boot").Choices!.Select(c => c.Name));
            Assert.Equal("3", Entry(page, "dew.1.boot").Chosen!.Name);
            Assert.Null(Entry(page, "mot.1.home").Choices);
            Assert.Equal("left", Entry(page, "mot.1.home").Text);
            Assert.Null(Entry(page, "mot.1.usteps").Choices);
        }
    }

    [AvaloniaFact]
    public async Task What_is_not_applied_and_what_is_not_saved_is_visible()
    {
        using var box = new ScriptedBox();
        Script(box, ("po.2.boot,P,b,0,1,0", "0"), ("po.2.name,P,t,0,15,", "Camera"), ("po.2.trip_ma,P,i,200,3000,3000", "3000"));
        box.Answers[":52,po.2.name,Guider#"] = "OK";
        box.Answers[":23#"] = "OK";
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.False(page.ApplyCommand.CanExecute(null));
            Assert.False(page.SaveCommand.CanExecute(null));
            Assert.False(IsVisible(rig, "LostText") || IsVisible(rig, "PendingText") || IsVisible(rig, "UnsavedText"));

            // waits in its field
            Type(rig, page, "po.2.name", "Guider");
            Assert.True(IsVisible(rig, "PendingText"));
            Assert.Equal(Texts.Changed(1), page.Groups[0].Mark);
            Assert.DoesNotContain(box.Received, c => c.StartsWith(":52"));
            Assert.False(page.SaveCommand.CanExecute(null));

            // a change that Advanced hides again is still counted
            rig.Shell.IsAdvanced = true;
            Type(rig, page, "po.2.trip_ma", "1500");
            rig.Shell.IsAdvanced = false;
            Assert.Contains("only with Advanced", page.Pending);
            rig.Click(Texts.Discard);
            Assert.Equal(("", "Camera"), (page.Pending, Entry(page, "po.2.name").Text));

            // works, but is lost at power-off
            Type(rig, page, "po.2.name", "Guider");
            box.Answers[":33#"] = "S,1,0,41,0";
            rig.Click(ApplyOne);
            await Rig.Until(() => rig.Shell.IsUnsaved && page.Pending == "", "the mark in the head and the change"); // a status can come before the change
            Assert.True(IsVisible(rig, "LostText") && IsVisible(rig, "UnsavedText"));
            Assert.False(IsVisible(rig, "PendingText"));
            Assert.Contains(Texts.NotSaved, TextsAt(rig, page, "po.2.name"));
            Assert.DoesNotContain(Texts.NotSaved, TextsAt(rig, page, "po.2.boot"));
            Assert.DoesNotContain(":23#", box.Received); // HS-11

            box.Answers[":33#"] = "S,1,0,1,0";
            string applied = page.Result;
            rig.Click(Texts.SaveToBox);
            await Rig.Until(() => !rig.Shell.IsUnsaved && page.Result != applied, "no mark in the head, and the result"); // the same
            Assert.Equal(Texts.Saved, page.Result);
            Assert.False(IsVisible(rig, "LostText") || IsVisible(rig, "UnsavedText"));
            Assert.DoesNotContain(Texts.NotSaved, TextsAt(rig, page, "po.2.name"));
            Assert.Single(box.Received, ":23#");
        }
    }

    [AvaloniaFact]
    public async Task A_failed_save_says_so_and_can_be_repeated()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,41,0", [":23#"] = "ERR,4" } };
        Script(box, ("led.on,P,b,0,1,1", "1"));
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.True(page.IsUnsaved); // from before this app was connected
            rig.Click(Texts.SaveToBox);
            await Rig.Until(() => page.Result != "", "the result");
            Assert.Equal((Texts.SaveFailed(Protocol.BoxError.Describe(4)), true), (page.Result, page.IsResultBad));
            Assert.True(page.IsUnsaved);
            Assert.True(page.SaveCommand.CanExecute(null));
        }
    }

    [AvaloniaFact]
    public async Task A_lost_connection_keeps_what_was_typed()
    {
        using var box = new ScriptedBox();
        Script(box, ("po.2.name,P,t,0,15,", "Camera"), ("po.3.name,P,t,0,15,", "Mount"));
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Type(rig, page, "po.2.name", "Guider");
            Type(rig, page, "po.3.name", "Hub");
            box.Swallows = c => box.Silent |= c == ":52,po.2.name,Guider#"; // not before: the app could notice the loss first and send nothing (#500)
            rig.Click("Apply 2 changes");
            await Rig.Until(() => page.Result != "", "the result");
            Assert.True(page.IsResultBad);
            Assert.DoesNotContain(box.Received, c => c.StartsWith(":52,po.3.name")); // nothing more after a missing answer
            await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
            Assert.False(page.ApplyCommand.CanExecute(null));

            // it had arrived after all, which the app finds out by reading, not by sending it again (HS-07)
            box.Answers[":51,po.2.name#"] = "Guider";
            box.Silent = false;
            await Rig.Until(() => Entry(page, "po.2.name").InBox == "Guider", "the values read again");
            Assert.False(Entry(page, "po.2.name").IsChanged);
            Assert.Equal(("Mount", "Hub"), (Entry(page, "po.3.name").InBox, Entry(page, "po.3.name").Text));
            Assert.Single(box.Received, ":52,po.2.name,Guider#");
        }
    }

    [AvaloniaFact]
    public async Task A_box_that_does_not_give_its_settings_can_be_asked_again()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"));
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        Assert.False(page.IsReady);
        await Rig.Until(() => page.IsResultBad, "the reason");
        Assert.Contains(Protocol.BoxError.Describe(10), page.Waiting);

        Script(box, ("led.on,P,b,0,1,1", "1"));
        rig.Click(Texts.ReadAgain);
        await Rig.Until(() => page.IsReady, "the settings");
        Assert.Equal(("", false), (page.Result, page.IsResultBad));
    }

    [AvaloniaFact]
    public async Task A_new_Box_Name_is_shown_at_once()
    {
        using var box = new ScriptedBox();
        Script(box, ("box.name,B,t,0,15,", "Garden rig"));
        (Rig rig, SettingsViewModel page) = await Open(box.Address, "box-settings");
        await using (rig)
        {
            await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name");
            box.Answers[":52,box.name,Roof#"] = "OK";
            Type(rig, page, "box.name", "Roof");
            box.Answers[":51,box.name#"] = "Roof";
            rig.Click(ApplyOne);
            await Rig.Until(() => rig.Shell.BoxName == "Roof", "the new name");
        }
    }

    [DrawingFact]
    public async Task The_red_theme_draws_the_editor_without_green_or_blue()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,41,0" } };
        Script(box, ("po.2.boot,P,b,0,1,0", "0"), ("po.2.name,P,t,0,15,", "Camera"), ("po.2.trip_ma,P,i,200,3000,3000", "3000"));
        (Rig rig, SettingsViewModel page) = await Open(box.Address);
        await using (rig)
        {
            rig.Shell.Theme = Theme.Red;
            rig.Shell.IsAdvanced = true;
            Type(rig, page, "po.2.name", "Guider");
            Type(rig, page, "po.2.trip_ma", "9"); // wrong, and it has the focus
            rig.Click(Field<ComboBox>(rig, page, "po.2.boot"));
            (byte red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            Assert.InRange(red, 200, 255); // something was drawn
            Assert.InRange(other, 0, 0x60);
        }
    }

    [SimulatorWindowFact]
    public async Task Apply_works_at_once_and_only_a_saved_change_survives_the_power_off()
    {
        using var folder = new Folder();
        string eeprom = "--port 0 --eeprom \"" + Path.Combine(folder.Path, "box.bin") + "\"";
        using (var simulator = new Protocol.Tests.Simulator(eeprom))
        {
            (Rig rig, SettingsViewModel page) = await Open(simulator.Address);
            await using (rig)
            {
                // both go down: the box takes the running current only after the holding current
                Type(rig, page, "mot.1.run_ma", "200");
                Type(rig, page, "mot.1.hold_ma", "100");
                Type(rig, page, "po.2.name", "Camera");
                rig.Click("Apply 3 changes");
                await Rig.Until(() => page.Result != "", "the result");
                Assert.Equal((Texts.Applied(3, 0, ""), false), (page.Result, page.IsResultBad));
                Assert.Equal("200", (await rig.Link.ExecuteAsync(":51,mot.1.run_ma#")).Answer);
                await Rig.Until(() => rig.Shell.IsUnsaved, "the mark of the box");

                rig.Click(Texts.SaveToBox);
                await Rig.Until(() => !rig.Shell.IsUnsaved, "saved");
                Assert.Equal(Texts.Saved, page.Result);

                Type(rig, page, "po.2.name", "Lost");
                rig.Click(ApplyOne);
                await Rig.Until(() => Entry(page, "po.2.name").InBox == "Lost", "applied");

                // the box refuses these itself
                Type(rig, page, "mot.1.hold_ma", "300");
                rig.Shell.IsAdvanced = true;
                Type(rig, page, "mot.1.usteps", "3");
                rig.Click("Apply 2 changes");
                await Rig.Until(() => Entry(page, "mot.1.usteps").Error != "", "the refusal");
                await Rig.Until(() => page.IsResultBad, "the result");
                Assert.Contains("Running current", Entry(page, "mot.1.hold_ma").Error);
                Assert.Equal(Texts.InTheWayOf("Holding current"), Entry(page, "mot.1.run_ma").Error);
            }
        }

        using (var simulator = new Protocol.Tests.Simulator(eeprom))
        {
            (Rig rig, SettingsViewModel page) = await Open(simulator.Address);
            await using (rig)
            {
                Assert.Equal(("200", "100", "Camera"),
                    (Entry(page, "mot.1.run_ma").InBox, Entry(page, "mot.1.hold_ma").InBox, Entry(page, "po.2.name").InBox));
                Assert.False(page.IsUnsaved);
            }
        }
    }
}
