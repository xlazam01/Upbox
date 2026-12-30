// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>A change of the protection of a Power Output moves the switches of the ASCOM driver, so the app warns first (#378).</summary>
public class ProtectionTests
{
    private const string Warning = "You change the protection of a Power Output. This moves the later switches in NINA's list, also the dew heaters. " +
        "A stored 'Dew 1 = 40' in a NINA sequence can then go to Dew Channel 2 or to another output. Check your sequences before you run them.";

    private static readonly string[] Keys = ["po.1.protect", "po.2.protect", "po.3.protect", "po.4.protect", "po.2.retry"];

    private static ScriptedBox NewBox()
    {
        var box = new ScriptedBox { Answers = { [":50#"] = "N," + Keys.Length + ",378001" } };
        for (int i = 0; i < Keys.Length; i++)
        {
            box.Answers[$":53,{i}#"] = Keys[i] + ",P,b,0,1,0";
            box.Answers[$":51,{Keys[i]}#"] = "0";
            box.Answers[$":52,{Keys[i]},1#"] = "OK";
        }

        return box;
    }

    private static async Task<(Rig Rig, SettingsViewModel Page)> Open(ScriptedBox box, FakeDriver? driver = null)
    {
        var rig = new Rig(new(BoxTarget.Simulator(box.Address), "settings"), open: driver == null ? null : driver.Open);
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.IsReady && page.ReadAgainCommand.CanExecute(null), "the settings");
        return (rig, page);
    }

    private static SettingEntry Entry(SettingsViewModel page, string key) => page.Entries.Single(e => e.Key == key);

    /// <summary>The value as the box writes it.</summary>
    private static void Set(SettingsViewModel page, string key, string value)
    {
        SettingEntry entry = Entry(page, key);
        entry.Chosen = entry.Choices!.Single(c => c.Value == value);
        Assert.Equal(value, entry.Value);
    }

    private static string[] Changes(ScriptedBox box) => [.. box.Received.Where(c => !CommandInfo.IsQuestion(c))];

    [AvaloniaTheory]
    [InlineData("po.1.protect", true)]
    [InlineData("po.2.protect", true)]
    [InlineData("po.3.protect", true)]
    [InlineData("po.4.protect", false)] // no switch of the driver
    [InlineData("po.2.retry", false)]
    public async Task Apply_asks_before_a_change_of_the_protection_also_without_another_program(string key, bool asks)
    {
        using ScriptedBox box = NewBox();
        (Rig rig, SettingsViewModel page) = await Open(box);
        await using (rig)
        {
            Set(page, key, "1");
            rig.Click(page.ApplyText);
            Assert.Equal(asks ? Warning : "", page.Question);
            if (asks)
            {
                Assert.True(rig.Window.GetVisualDescendants().OfType<TextBlock>().Single(t => t.Text == Warning).IsEffectivelyVisible);
                for (int n = 0; n < 2; n++) // the polls go on, and the question stays
                {
                    DateTimeOffset? last = rig.Link.Snapshot?.Get(Polls.Status)?.Time;
                    await Rig.Until(() => rig.Link.Snapshot?.Get(Polls.Status)?.Time is { } time && time != last, "the next status");
                }

                Assert.Equal(Warning, page.Question);
                rig.Click(Texts.Cancel);
                Assert.Equal("", page.Question);
                Assert.Empty(Changes(box));
                Assert.True(Entry(page, key).IsChanged);
                rig.Click(page.ApplyText);
                rig.Click(Texts.ApplyAnyway);
            }

            await Rig.Until(() => page.Result == Texts.Applied(1, 0, ""), "applied");
            Assert.Equal([":52," + key + ",1#"], Changes(box));
            Assert.Equal("", page.Question);
        }
    }

    [AvaloniaFact]
    public async Task The_question_says_what_is_true_now()
    {
        using ScriptedBox box = NewBox();
        var driver = new FakeDriver(box.Address);
        FakeDriver.Device nina = driver.Connect();
        (Rig rig, SettingsViewModel page) = await Open(box, driver);
        await using (rig)
        {
            Set(page, "po.2.retry", "1");
            rig.Click(page.ApplyText);
            Assert.Equal(Texts.SharedChange, page.Question);
            Set(page, "po.2.protect", "1"); // while it is open
            Assert.Equal(Warning + " " + Texts.SharedChange, page.Question);
            nina.Dispose();
            await Rig.Until(() => page.Question == Warning, "the other program has gone");
            Set(page, "po.2.protect", "0");
            Assert.Equal("", page.Question);
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaTheory]
    [InlineData("po.2.protect", true)]
    [InlineData("po.4.protect", false)]
    [InlineData("po.2.retry", false)]
    public async Task A_load_of_a_Rig_Profile_that_changes_the_protection_warns(string key, bool warns)
    {
        using var folder = new Folder();
        using ScriptedBox box = NewBox();
        SettingInfo[] known = [.. Keys.Select(k => new SettingInfo(k, SettingScope.RigProfile, SettingType.Switch, 0, 1, "0"))];
        Dictionary<string, string> values = Keys.ToDictionary(k => k, _ => "0");
        RigProfile running = RigProfile.Create("x", known, values);
        values[key] = "1";
        RigProfile file = RigProfile.Create("Esprit 100", known, values);
        box.Answers[":57#"] = "F,,," + running.Crc(known) + ",0,1";
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), folder.Path, driver.Open);
        Directory.CreateDirectory(rig.ProfileFolder);
        File.WriteAllBytes(Path.Combine(rig.ProfileFolder, "Esprit 100.upbox.json"), file.ToBytes());
        await rig.UntilConnected();
        var page = (ProfilesViewModel)rig.Shell.Pages.Single(p => p.Key == "profiles");
        rig.Shell.SelectedPage = page;
        await Rig.Until(() => page.LoadCommand.CanExecute(null), "the file");
        await page.LoadCommand.ExecuteAsync(null);
        Assert.True(page.Comparison is { IsLoad: true, Rows.Count: 1 }, page.Result);
        Assert.Equal(warns ? Warning : "", page.LoadWarning);
        rig.Window.UpdateLayout();
        TextBlock warning = rig.Window.GetVisualDescendants().OfType<TextBlock>().Single(t => t.Name == "LoadWarningText");
        Assert.Equal(warns, warning.IsEffectivelyVisible);
        using FakeDriver.Device nina = driver.Connect();
        await Rig.Until(() => page.LoadWarning == (warns ? Warning + " " : "") + Texts.SharedChange, "both");
        Assert.Empty(Changes(box));
    }
}
