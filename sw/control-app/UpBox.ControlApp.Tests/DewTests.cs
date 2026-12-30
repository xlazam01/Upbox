// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Input;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The page with the Dew Channels, the sensors and the fan (#379).</summary>
public class DewTests
{
    private const string Housekeeping = "H,412,3301,,,0,0,312,405,0,0,0";

    /// <summary>Channel 1 is automatic with a probe, channel 2 is off without one.</summary>
    private static ScriptedBox NewBox() => new()
    {
        Answers =
        {
            [":65#"] = "D,2,1,2,46,580,64,0,0,0,0,", [":90#"] = "W,2,48,871,28", [":40#"] = Housekeeping, [":88#"] = "A,0,0,0",
            [":51,dew.1.name#"] = "Esprit dew", [":51,dew.1.offset#"] = "30", [":51,dew.1.fallback#"] = "30", [":51,dew.1.max#"] = "100",
            [":51,dew.2.name#"] = "", [":51,dew.2.offset#"] = "45", [":51,dew.2.fallback#"] = "80", [":51,dew.2.max#"] = "60",
        },
    };

    private static async Task<(Rig Rig, DewViewModel Page)> Open(string address, Func<BoxTarget, IBoxSession>? open = null)
    {
        var rig = new Rig(new(BoxTarget.Simulator(address), "dew"), open: open);
        await rig.UntilConnected();
        var page = Assert.IsType<DewViewModel>(rig.Shell.SelectedPage);
        await Rig.Until(() => page.Channels.Count > 0 && page.Air.Count > 0 && page.Inside.Count > 0 && page.FanRows.Count > 0, "the values");
        return (rig, page);
    }

    /// <summary>The settings are read, so no button moves any more: a name adds a line above the buttons.</summary>
    private static async Task<(Rig Rig, DewViewModel Page)> OpenWithSettings(ScriptedBox box)
    {
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await Rig.Until(() => page.Channels[0].Name == "Esprit dew" && (page.Channels.Count < 2 || page.Channels[1].HighestLevel == 60), "the settings");
        return (rig, page);
    }

    private static string[] Visible(Rig rig)
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible && !string.IsNullOrEmpty(t.Text)).Select(t => t.Text!)];
    }

    private static string[] Changes(ScriptedBox box) => [.. box.Received.Where(c => !CommandInfo.IsQuestion(c))];

    private static T[] In<T>(Rig rig, object content)
        where T : Control
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<T>().Where(c => c.IsEffectivelyVisible && c.DataContext == content)];
    }

    private static Button ButtonOf(Rig rig, DewChannelViewModel channel, string text) => In<Button>(rig, channel).Single(b => b.Content as string == text);

    private static void Click(Rig rig, DewChannelViewModel channel, string text)
    {
        Button button = ButtonOf(rig, channel, text);
        Assert.True(button.IsEffectivelyEnabled, text + " is disabled");
        rig.Click(button);
    }

    /// <summary>The box takes a command and shows it from then on.</summary>
    private static void Accept(ScriptedBox box, string command, string dew)
    {
        box.Answers[command] = "OK";
        Func<string, bool> before = box.Swallows;
        box.Swallows = c =>
        {
            if (c == command) box.Answers[":65#"] = dew;
            return before(c);
        };
    }

    private static DateTimeOffset TimeOf(Rig rig) => rig.Link.Snapshot!.Get(Polls.DewChannels)!.Time;

    private static async Task NextReadings(Rig rig, int count)
    {
        for (int n = 0; n < count; n++)
        {
            DateTimeOffset last = TimeOf(rig);
            await Rig.Until(() => TimeOf(rig) != last, "the next reading");
        }
    }

    /// <summary>One step up on the slider with the keyboard.</summary>
    private static void StepUp(Rig rig, DewChannelViewModel channel)
    {
        Assert.Single(In<Slider>(rig, channel)).Focus();
        rig.Window.KeyPressQwerty(PhysicalKey.ArrowRight, RawInputModifiers.None);
    }

    // ---------------------------------------------------------------- what the page shows

    [AvaloniaFact]
    public async Task All_values_are_shown_with_their_units()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":88#"] = "A,2,35,1230";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel first = page.Channels[0], second = page.Channels[1];
            Assert.Equal(("Esprit dew", "Dew Channel 1", true, true), (first.Name, first.Title, first.IsNamed, first.IsAutomatic));
            Assert.Equal(("46 %", "0.58 A", "6.4 °C"), (first.Applied, first.Current, first.Probe));
            Assert.Equal(("Target 5.8 °C, 3.0 °C above the dew point.", false), (first.Note, first.IsNoteWarning));
            Assert.Equal(("Dew Channel 2", false, true, ""), (second.Name, second.IsNamed, second.IsOff, second.Note));
            Assert.Equal(["4.8 °C", "87.1 %", "2.8 °C"], page.Air.Select(r => r.Value));
            Assert.Equal(["31.2 °C", "40.5 %", "41.2 °C"], page.Inside.Select(r => r.Value));
            Assert.Equal(["running", "35 %", "1230 rpm"], page.FanRows.Select(r => r.Value));
            Assert.Equal(("", "", "", "", ""), (page.Message, page.DewProblem, page.AirProblem, page.InsideProblem, page.FanProblem));

            string[] visible = Visible(rig);
            Assert.All(new[] { first.Name, first.Title, first.Applied, first.Current, first.Probe, first.Note }, t => Assert.Contains(t, visible));
            Assert.All(page.Air.Concat(page.Inside).Concat(page.FanRows), r => Assert.True(visible.Contains(r.Name) && visible.Contains(r.Value), r.Name));
            Assert.Empty(In<Slider>(rig, first));
            Assert.DoesNotContain(DewTexts.ClearFault, In<Button>(rig, first).Select(b => b.Content as string));
        }
    }

    [AvaloniaFact]
    public async Task A_missing_sensor_is_shown_as_missing_and_never_as_an_old_value_or_0()
    {
        using ScriptedBox box = NewBox();
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Assert.Equal((DewTexts.Missing, true), (page.Channels[1].Probe, page.Channels[1].IsProbeMissing)); // from the start
            Assert.Equal(1, Visible(rig).Count(t => t == DewTexts.Missing));

            (box.Answers[":90#"], box.Answers[":65#"], box.Answers[":40#"]) = ("ERR,14", "D,2,1,2,30,580,,0,0,0,0,", "H,412,3301,,,0,0,,,0,0,0");
            await Rig.Until(() => page.Air[0].Value == DewTexts.Missing && page.Channels[0].Probe == DewTexts.Missing && page.Inside[0].Value == DewTexts.Missing, "all sensors are gone");
            Assert.Equal(BoxError.Describe(BoxError.NoSensor), page.AirProblem);
            Assert.All(page.Air, r => Assert.Equal((DewTexts.Missing, true), (r.Value, r.IsWarning)));
            Assert.Equal([DewTexts.Missing, DewTexts.Missing, "41.2 °C"], page.Inside.Select(r => r.Value));

            string[] visible = Visible(rig);
            Assert.Equal(7, visible.Count(t => t == DewTexts.Missing));
            Assert.All(new[] { "4.8 °C", "87.1 %", "2.8 °C", "6.4 °C", "31.2 °C", "40.5 %", "0.0 °C", "0.0 %" }, t => Assert.DoesNotContain(t, visible));
            Assert.DoesNotContain(visible, t => t.StartsWith("Target"));

            box.Answers[":90#"] = "W,2,0,871,-18"; // 0 °C is a temperature
            await Rig.Until(() => page.Air[0].Value == "0.0 °C", "the sensor is back");
            Assert.Equal("", page.AirProblem);
        }
    }

    [AvaloniaTheory]
    [InlineData("D,1,1,2,30,580,64", "ERR,14", "S,1,0,1,0", 30, 100, "The Ambient Sensor is missing. The box heats with 30 %, at the latest 60 s after the last reading.", true)]
    [InlineData("D,1,1,2,60,580,", "ERR,14", "S,1,0,1,0", 80, 60, "The Ambient Sensor is missing. The box heats with 60 %, at the latest 60 s after the last reading.", true)]
    [InlineData("D,1,1,2,60,580,", "W,2,48,871,28", "S,1,0,1,0", 30, 100, DewTexts.NoProbe, true)]
    [InlineData("D,1,1,2,0,0,64", "W,2,48,871,28", "S,1,0,1,0", 30, 100, "Target 5.8 °C, 3.0 °C above the dew point.", false)]
    [InlineData("D,1,1,2,30,580,64", "W,2,48,871,28", "S,1,0,30,0", 30, 100, DewTexts.SafeModeAutomatic, true)]
    [InlineData("D,1,1,1,30,580,64", "W,2,48,871,28", "S,1,0,30,0", 30, 60, DewTexts.SafeModeManual, true)]
    [InlineData("D,1,1,1,30,580,64", "W,2,48,871,28", "S,1,0,1,0", 30, 60, "The highest level in the settings is 60 %.", false)]
    [InlineData("D,1,4,2,0,,64", "W,2,48,871,28", "S,1,0,0,0", 30, 100, DewTexts.WaitsForPower, true)]
    [InlineData("D,1,4,0,0,,64", "W,2,48,871,28", "S,1,0,0,0", 30, 100, DewTexts.NoPower, true)]
    public async Task Each_mode_says_what_it_does_now(string dew, string air, string status, int fallback, int max, string note, bool isWarning)
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":90#"], box.Answers[":33#"]) = (dew, air, status);
        (box.Answers[":51,dew.1.fallback#"], box.Answers[":51,dew.1.max#"]) = (fallback.ToString(), max.ToString());
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Note == note, note);
            Assert.Equal(isWarning, page.Channels[0].IsNoteWarning);
            Assert.Contains(note, Visible(rig));
        }
    }

    [AvaloniaFact]
    public async Task What_a_newer_firmware_reports_is_shown_by_its_number()
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":88#"]) = ("D,1,1,7,10,20,30,40,new", "A,9,10,20,new");
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal("unknown (7)", page.Channels[0].Note);
            Assert.False(page.Channels[0].IsOff || page.Channels[0].IsManual || page.Channels[0].IsAutomatic);
            Assert.Equal("unknown (9)", page.FanRows[0].Value);
        }
    }

    [AvaloniaFact]
    public async Task A_firmware_without_these_functions_says_so()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "dew"));
        await rig.UntilConnected();
        var page = (DewViewModel)rig.Shell.SelectedPage;
        string text = BoxError.Describe(BoxError.UnknownCommand);
        await Rig.Until(() => (page.DewProblem, page.AirProblem, page.FanProblem, page.InsideProblem) == (text, text, text, StatusTexts.NoHousekeeping), "the texts");
        Assert.Empty(page.Channels);
        Assert.DoesNotContain(DewTexts.Missing, Visible(rig)); // nobody knows
    }

    // ---------------------------------------------------------------- switching

    [AvaloniaTheory]
    [InlineData(DewTexts.Off, ":66,1,0#", "D,2,0,0,0,0,64,0,0,0,0,")]
    [InlineData(DewTexts.Manual, ":66,1,1#", "D,2,1,1,25,580,64,0,0,0,0,")]
    public async Task A_click_sets_the_mode(string button, string command, string dew)
    {
        using ScriptedBox box = NewBox();
        Accept(box, command, dew);
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Click(rig, page.Channels[0], button);
            await Rig.Until(() => page.Channels[0].Applied != "46 %", "the new state");
            Assert.Equal([command], Changes(box));
            Assert.Contains("chosen", ButtonOf(rig, page.Channels[0], button).Classes);
            Assert.DoesNotContain("chosen", ButtonOf(rig, page.Channels[0], DewTexts.Automatic).Classes);
            Assert.True(page.Channels[1].IsOff);
            if (button == DewTexts.Manual) await Rig.Until(() => page.Channels[0].Level == 25, "the level that the box had kept");
        }
    }

    [AvaloniaFact]
    public async Task The_slider_sends_the_level_at_which_it_rests()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,20,580,64";
        for (int level = 0; level <= 100; level++) Accept(box, DewCommands.Set(1, DewMode.Manual, level), "D,1,1,1," + level + ",580,64");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel.Level == 20, "the level of the box");
            Slider slider = Assert.Single(In<Slider>(rig, channel));
            Point At(double part) => slider.TranslatePoint(new(slider.Bounds.Width * part, slider.Bounds.Height / 2), rig.Window)!.Value;
            rig.Window.MouseDown(At(0.2), MouseButton.Left);
            for (double part = 0.2; part <= 0.8; part += 0.02) rig.Window.MouseMove(At(part), RawInputModifiers.LeftMouseButton);
            rig.Window.MouseUp(At(0.8), MouseButton.Left);
            double set = channel.Level;
            Assert.InRange(set, 70, 90);
            Assert.Equal(set + " %", channel.LevelText);
            await Rig.Until(() => channel.Applied == set + " %", "the box has it");
            Assert.Equal(DewCommands.Set(1, DewMode.Manual, (int)set), Changes(box).Last());
            Assert.Equal(set, channel.Level);
        }
    }

    /// <summary>The duty is 0 while the box waits for steady 12 V, but it returns to the manual level.</summary>
    [AvaloniaFact]
    public async Task In_a_pause_the_slider_keeps_the_manual_level()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        Accept(box, ":66,1,1,46#", "D,1,1,1,0,0,64"); // taken, but still in the pause
        Accept(box, ":66,1,1,0#", "D,1,1,1,0,0,64");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel.Level == 45, "the level");
            box.Answers[":65#"] = "D,1,1,1,0,0,64";
            await Rig.Until(() => channel.Note == DewTexts.LastLevel, "the pause");
            Assert.Equal(("0 %", 45, false), (channel.Applied, channel.Level, channel.IsNoteWarning));

            StepUp(rig, channel);
            await Rig.Until(() => Changes(box).Length == 1 && channel.Note == DewTexts.LastLevel, "one step up from the level, and not from 0");
            Assert.Equal((":66,1,1,46#", 46), (Changes(box)[0], channel.Level));

            channel.Level = 0; // now 0 % is what the user wants
            await Rig.Until(() => Changes(box).Length == 2 && channel.Note == "", "no pause any more");
            Assert.Equal(0, channel.Level);
            box.Answers[":65#"] = "D,1,1,1,30,580,64";
            await Rig.Until(() => channel.Level == 30, "another program");
        }
    }

    [AvaloniaFact]
    public async Task A_manual_level_that_was_never_seen_is_said_to_be_unknown()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,0,0,64";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Note == DewTexts.LevelNotKnown, "the note");
            box.Answers[":65#"] = "D,1,1,1,45,580,64";
            await Rig.Until(() => page.Channels[0] is { Level: 45, Note: "" }, "the level");
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task At_0_for_longer_than_a_pause_the_level_is_0()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        box.Answers[":66,1,1,1#"] = "OK";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel.Level == 45, "the level");
            DateTimeOffset since = DateTimeOffset.UtcNow; // before the first 0 %: a busy computer shows it later than the app counts from
            box.Answers[":65#"] = "D,1,1,1,0,0,64"; // another program
            await Rig.Until(() => channel.Applied == "0 %", "0 %");
            await Rig.Until(() => channel.Level == 0, "the slider goes to 0");
            Assert.Equal("", channel.Note);
            Assert.InRange(TimeOf(rig) - since, ManualLevel.LongerThanAPause, TimeSpan.FromSeconds(60));
            Assert.Empty(Changes(box));
            StepUp(rig, channel);
            await Rig.Until(() => Changes(box).Length == 1, "one step up from 0");
            Assert.Equal(":66,1,1,1#", Changes(box)[0]);
        }
    }

    /// <summary>The box comes back off, and its manual level is 0 again.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_restart_the_level_is_not_known(bool isThroughDriver)
    {
        int forgets = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref forgets, 0) == 1;
        Accept(box, ":66,1,1#", "D,1,1,1,0,0,64");
        box.Answers[":66,1,1,1#"] = "OK";
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel.Level == 45 && channel.Name == "Esprit dew", "the level and the settings");
            box.Answers[":65#"] = "D,1,0,0,0,0,64";
            Interlocked.Exchange(ref forgets, 1);
            await Rig.Until(() => channel is { IsOff: true, Level: 0 }, "off, and the level is forgotten");
            Click(rig, channel, DewTexts.Manual);
            Assert.Equal(0, channel.Level);
            await Rig.Until(() => channel is { Note: DewTexts.LevelNotKnown }, "manual at 0 %");
            Assert.Equal((0, DewTexts.NotKnown), (channel.Level, channel.LevelText));
            StepUp(rig, channel);
            Assert.Equal("1 %", channel.LevelText);
            await Rig.Until(() => Changes(box).Length == 2, "one step up from 0");
            Assert.Equal([":66,1,1#", ":66,1,1,1#"], Changes(box));
        }
    }

    /// <summary>
    /// The user is faster than the page, which had the slider at 45 % (#511). An arrow key starts from 0, and a level
    /// chosen on the old slider is not sent, whenever it was: before the box has restarted, before the page knows it,
    /// and before the card shows <i>Off</i>.
    /// </summary>
    [AvaloniaTheory]
    [InlineData("direct", 0)]
    [InlineData("direct", 1)]
    [InlineData("direct", 2)]
    [InlineData("driver", 0)]
    [InlineData("driver", 1)]
    [InlineData("driver", 2)]
    [InlineData("slow driver", 0)]
    [InlineData("slow driver", 1)]
    [InlineData("slow driver", 2)]
    [InlineData("driver that shows the restart before it answers", 1)]
    public async Task After_a_restart_no_level_from_before_is_shown_or_sent(string way, int movedAt)
    {
        int forgets = 0, holds = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        box.Forgets = c => Volatile.Read(ref forgets) == 1 && c is not ":25#" and not ":32#";
        Accept(box, ":66,1,1#", "D,1,1,1,0,0,64");
        for (int level = 1; level <= 100; level++) box.Answers[":66,1,1," + level + "#"] = "OK";
        Func<string, bool> before = box.Swallows;
        box.Swallows = c =>
        {
            if (c == ":32#" && Volatile.Read(ref forgets) == 1)
            {
                box.Answers[":65#"] = "D,1,0,0,0,0,64";
                Interlocked.Exchange(ref forgets, 0); // identified: from now on the box would take a level
                Interlocked.Exchange(ref holds, 1);
            }

            if (way.StartsWith("driver that") && c == ":65#" && Interlocked.Exchange(ref holds, 0) == 1) Thread.Sleep(1500);
            if (way == "slow driver") Thread.Sleep(18);
            return before(c);
        };
        (Rig rig, DewViewModel page) = await Open(box.Address, way == "direct" ? null : new FakeDriver(box.Address).Open);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, Name: "Esprit dew" }, "the level and the settings");
            BoxIdentity old = rig.Link.Snapshot!.Identity!;
            if (movedAt == 1) channel.Level = 46;
            Interlocked.Exchange(ref forgets, 1);
            if (movedAt == 0) channel.Level = 46;
            if (movedAt == 2)
            {
                // without await, so that the page cannot know it yet
                Assert.True(SpinWait.SpinUntil(() => !ReferenceEquals(rig.Link.Snapshot!.Identity, old), Protocol.Tests.Waiting.LimitMs), "no restart");
                channel.Level = 46;
            }

            await Rig.Until(() => channel.Level == 0, "the slider goes back");
            Assert.Equal(DewTexts.LevelDropped, channel.Problem); // at once
            await Rig.Until(() => channel.IsOff, "off");
            Assert.Equal((0, DewTexts.LevelDropped), (channel.Level, channel.Problem));
            Assert.Empty(Changes(box));
            Click(rig, channel, DewTexts.Manual);
            StepUp(rig, channel);
            Assert.Equal((1, "1 %"), (channel.Level, channel.LevelText));
            await Rig.Until(() => Changes(box).Length == 2, "one step up from 0");
            Assert.Equal([":66,1,1#", ":66,1,1,1#"], Changes(box));
        }
    }

    /// <summary>
    /// The box restarts at each step between the click and the answer to the level. When the page has said that the level
    /// was not set, the box does not get it. The last two steps come after the page has decided to send it.
    /// </summary>
    [AvaloniaTheory]
    [InlineData("direct", "before the question, and the page learns it after that", "dropped")]
    [InlineData("direct", "at the question", "dropped")]
    [InlineData("direct", "after the answer to the question", "dropped")]
    [InlineData("direct", "before the level", "set")]
    [InlineData("direct", "at the level", "refused")]
    [InlineData("direct", "after the level", "unknown")]
    [InlineData("driver", "before the question, and the page learns it after that", "dropped")]
    [InlineData("driver", "at the question", "dropped")]
    [InlineData("driver", "after the answer to the question", "dropped")]
    [InlineData("driver", "before the level", "set")]
    [InlineData("driver", "at the level", "refused")]
    [InlineData("driver", "after the level", "unknown")]
    [InlineData("slow driver", "before the question, and the page learns it after that", "dropped")]
    [InlineData("slow driver", "at the question", "dropped")]
    [InlineData("slow driver", "after the answer to the question", "dropped")]
    [InlineData("slow driver", "before the level", "set")]
    [InlineData("slow driver", "at the level", "refused")]
    [InlineData("slow driver", "after the level", "unknown")]
    public async Task A_level_that_the_page_calls_not_set_does_not_go_out(string way, string restartAt, string end)
    {
        const string question = ":65#", set = ":66,1,1,46#";
        int forgets = 0;
        using ScriptedBox box = NewBox();
        box.Answers[question] = "D,1,1,1,45,580,64";
        Accept(box, set, "D,1,1,1,46,580,64");
        Func<string, bool> before = box.Swallows;
        box.Forgets = c => Volatile.Read(ref forgets) == 1 && c is not ":25#" and not ":32#";
        box.Swallows = c =>
        {
            if (way == "slow driver") Thread.Sleep(18);
            if (c == set && restartAt == "at the level") Interlocked.Exchange(ref forgets, 1);
            if (Volatile.Read(ref forgets) == 1)
            {
                if (c != ":32#") return false;
                box.Answers[question] = "D,1,0,0,0,0,64";
                Interlocked.Exchange(ref forgets, 0); // identified: from now on the box would take a level
            }

            bool isMute = before(c);
            if (c != set || restartAt != "after the level") return isMute;
            Interlocked.Exchange(ref forgets, 1);
            return true;
        };
        PausedSession? session = null;
        IBoxSession OpenPaused(BoxTarget target) => session = new(way == "direct" ? target.Open() : new FakeDriver(box.Address).Open(target));
        (Rig rig, DewViewModel page) = await Open(box.Address, OpenPaused);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, Name: "Esprit dew" } && rig.Link.Settings is { IsReading: false, IsComplete: false }, "the level and the settings");
            BoxIdentity old = session!.Snapshot.Identity!;
            var problems = new ConcurrentQueue<string>();
            channel.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName == nameof(DewChannelViewModel.Problem)) problems.Enqueue(channel.Problem);
            };
            async Task Restart()
            {
                Interlocked.Exchange(ref forgets, 1);
                await Rig.Until(() => !ReferenceEquals(session.Snapshot.Identity, old), "identified again").ConfigureAwait(false);
            }

            if (restartAt.StartsWith("before the question"))
            {
                var isAsked = new TaskCompletionSource();
                var isShown = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
                session.After = async c =>
                {
                    if (c != question) return;
                    isAsked.TrySetResult();
                    await isShown.Task.ConfigureAwait(false);
                };
                page.Closed(); // so it learns nothing until the user is back
                await Restart();
                channel.Level = 46;
                await isAsked.Task;
                page.Opened();
                Assert.Equal((0, DewTexts.LevelDropped), (channel.Level, channel.Problem)); // it says so while the question is on its way
                isShown.SetResult();
            }
            else
            {
                session.Before = async c =>
                {
                    if (c == question && restartAt == "at the question") Interlocked.Exchange(ref forgets, 1);
                    if (c == set && restartAt == "before the level") await Restart().ConfigureAwait(false);
                };
                session.After = c => c == question && restartAt == "after the answer to the question" ? Restart() : Task.CompletedTask;
                channel.Level = 46;
            }

            string expected = end switch
            {
                "dropped" => DewTexts.LevelDropped,
                "refused" => BoxError.Describe(BoxError.NotIdentified),
                "unknown" => "may or may not have been carried out",
                _ => "",
            };
            bool IsEnd() => end == "set" ? channel is { Level: 46, HasLevel: true, Applied: "46 %" } : channel.Problem.Contains(expected) && channel is { IsOff: true, Level: 0 };
            await Rig.Until(() => IsEnd() || (end == "dropped" && Changes(box).Length > 0), "the end");
            await NextReadings(rig, 3);
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            if (end == "set") Assert.Equal("", channel.Problem);
            else Assert.Contains(expected, channel.Problem);
            Assert.Equal(end == "dropped" ? [] : [set], Changes(box));
            Assert.Equal(end == "dropped", problems.Contains(DewTexts.LevelDropped));
        }
    }

    /// <summary>
    /// The readings get old while a level still waits for the answer before it. The page says that the next one was not
    /// set, and nobody could tell that it does not mean the first one. So that one does not go out either.
    /// </summary>
    [AvaloniaFact]
    public async Task When_the_readings_are_old_the_level_that_still_asks_does_not_go_out_either()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        for (int level = 46; level <= 48; level++) box.Answers[DewCommands.Set(1, DewMode.Manual, level)] = "OK";
        PausedSession? session = null;
        (Rig rig, DewViewModel page) = await Open(box.Address, target => session = new(target.Open()));
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true }, "the level");
            var isAsked = new TaskCompletionSource();
            var isAnswered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            session!.After = async _ =>
            {
                isAsked.TrySetResult();
                await isAnswered.Task.ConfigureAwait(false);
            };
            channel.Level = 46;
            await isAsked.Task;
            session.Old = session.Snapshot;
            for (int i = 0; channel.CanHeat; i++) // the hand does not rest until then
            {
                Assert.True(i < Protocol.Tests.Waiting.LimitMs / 20, "the readings stay current");
                channel.Level = 47 + i % 2;
                await Task.Delay(20);
            }

            await Rig.Until(() => channel.Problem == DewTexts.LevelDropped, "the reason");
            session.Old = null;
            isAnswered.SetResult();
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, CanHeat: true }, "the level of the box");
            await NextReadings(rig, 3);
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.Equal((45, DewTexts.LevelDropped), (channel.Level, channel.Problem));
            Assert.Empty(Changes(box));
        }
    }

    /// <summary>A real session in which the commands of the page wait where the test says so. The polls go on.</summary>
    private sealed class PausedSession(IBoxSession inner) : IBoxSession
    {
        /// <summary>A command goes out when this has ended.</summary>
        public volatile Func<string, Task> Before = _ => Task.CompletedTask;

        /// <summary>The page gets the result when this has ended.</summary>
        public volatile Func<string, Task> After = _ => Task.CompletedTask;

        /// <summary>If it is not null, the page sees this one, which gets older.</summary>
        public volatile BoxSnapshot? Old;

        public event Action<BoxSnapshot>? Changed { add => inner.Changed += value; remove => inner.Changed -= value; }

        public event Action<Traffic>? Exchanged { add => inner.Exchanged += value; remove => inner.Exchanged -= value; }

        public event Action? SettingsChangedElsewhere { add => inner.SettingsChangedElsewhere += value; remove => inner.SettingsChangedElsewhere -= value; }

        public BoxSettings Settings => inner.Settings;

        public BoxSnapshot Snapshot => Old ?? inner.Snapshot;

        public void Add(Poll poll) => inner.Add(poll);

        public void Connect() => inner.Connect();

        public void Disconnect() => inner.Disconnect();

        public void Dispose() => inner.Dispose();

        public async Task<CommandResult> ExecuteAsync(string command)
        {
            await Before(command).ConfigureAwait(false);
            CommandResult result = await inner.ExecuteAsync(command).ConfigureAwait(false);
            await After(command).ConfigureAwait(false);
            return result;
        }

        public Task<SettingResult> SetSettingAsync(string key, string value) => inner.SetSettingAsync(key, value);

        public Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known) => inner.LoadProfileAsync(profile, known);
    }

    /// <summary>
    /// The first level is handed over and still goes out. The next one is dropped, because the box is identified again or
    /// the readings are old. The OK to the first one does not take back what the page has said about the next one.
    /// </summary>
    [AvaloniaTheory]
    [InlineData("direct", true)]
    [InlineData("direct", false)]
    [InlineData("driver", true)]
    [InlineData("driver", false)]
    public async Task The_result_of_a_level_does_not_clear_that_the_next_one_was_dropped(string way, bool isRestart)
    {
        const string set = ":66,1,1,46#";
        int forgets = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        Accept(box, set, "D,1,1,1,46,580,64");
        Func<string, bool> before = box.Swallows;
        box.Forgets = c => Volatile.Read(ref forgets) == 1 && c is not ":25#" and not ":32#";
        box.Swallows = c =>
        {
            if (c == ":32#" && Interlocked.Exchange(ref forgets, 0) == 1) box.Answers[":65#"] = "D,1,0,0,0,0,64";
            return before(c);
        };
        PausedSession? session = null;
        IBoxSession OpenPaused(BoxTarget target) => session = new(way == "direct" ? target.Open() : new FakeDriver(box.Address).Open(target));
        (Rig rig, DewViewModel page) = await Open(box.Address, OpenPaused);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, Name: "Esprit dew" } && rig.Link.Settings is { IsReading: false, IsComplete: false }, "the level and the settings");
            var isHandedOver = new TaskCompletionSource();
            var goesOut = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            session!.Before = async c =>
            {
                if (c != set) return;
                isHandedOver.TrySetResult();
                await goesOut.Task.ConfigureAwait(false);
            };
            channel.Level = 46;
            await isHandedOver.Task;
            if (isRestart) Interlocked.Exchange(ref forgets, 1);
            else session.Old = session.Snapshot;
            for (int i = 0; channel.Problem == "" && channel.CanHeat; i++) // the hand does not rest until then
            {
                Assert.True(i < Protocol.Tests.Waiting.LimitMs / 20, "nothing happens");
                channel.Level = 47 + i % 2;
                await Task.Delay(20);
            }

            await Rig.Until(() => channel.Problem == DewTexts.LevelDropped, "the reason");
            session.Old = null;
            goesOut.SetResult();
            await Rig.Until(() => channel is { Level: 46, HasLevel: true, Applied: "46 %", CanHeat: true }, "the first level");
            await NextReadings(rig, 3);
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.Equal((46, DewTexts.LevelDropped), (channel.Level, channel.Problem));
            Assert.Equal([set], Changes(box));
            Accept(box, ":66,1,0#", "D,1,0,0,0,0,64");
            Click(rig, channel, DewTexts.Off);
            await Rig.Until(() => channel is { IsOff: true, Applied: "0 %" }, "off");
            Assert.Equal("", channel.Problem); // the next command does
        }
    }

    [AvaloniaFact]
    public async Task While_the_level_is_not_known_exactly_the_chosen_one_is_sent()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,0,0,64"; // a pause, or 0 %
        for (int level = 0; level <= 100; level++) Accept(box, DewCommands.Set(1, DewMode.Manual, level), "D,1,1,1," + level + ",580,64");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel.Note == DewTexts.LevelNotKnown, "the note");
            Slider slider = Assert.Single(In<Slider>(rig, channel));
            Assert.Equal((0, "\u2013", true), (channel.Level, channel.LevelText, slider.IsEffectivelyEnabled));
            Point At(double part) => slider.TranslatePoint(new(slider.Bounds.Width * part, slider.Bounds.Height / 2), rig.Window)!.Value;
            rig.Window.MouseDown(At(0.02), MouseButton.Left);
            rig.Window.MouseMove(At(0.3), RawInputModifiers.LeftMouseButton);
            box.Answers[":65#"] = "D,1,1,1,45,580,64"; // the pause ends, and the level is known now
            DateTimeOffset last = TimeOf(rig);
            for (int i = 0; TimeOf(rig) == last || i < 5; i++) // the hand goes on until then
            {
                rig.Window.MouseMove(At(i % 2 == 0 ? 0.6 : 0.62), RawInputModifiers.LeftMouseButton);
                await Task.Delay(50);
            }

            Assert.InRange(channel.Level, 50, 70);
            rig.Window.MouseUp(At(0.6), MouseButton.Left);
            double set = channel.Level;
            await Rig.Until(() => channel.Applied == set + " %" && channel.Level == set, "the box has it");
            Assert.All(Changes(box), c => Assert.InRange(int.Parse(c.TrimEnd('#').Split(',')[3]), 50, 70));
        }
    }

    /// <summary>The app asks the box before it sends a level. Without an answer the box can be another one by then.</summary>
    [AvaloniaTheory]
    [InlineData(false, false)]
    [InlineData(true, false)]
    [InlineData(false, true)]
    [InlineData(true, true)]
    public async Task Without_an_answer_no_level_is_sent_and_the_card_says_why(bool isThroughDriver, bool isLate)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true }, "the level");
            if (isLate) box.Delays = c => c == ":65#" ? 1500 : 0;
            else box.Swallows = c => c == ":65#";
            channel.Level = 46;
            await Rig.Until(() => channel.Problem != "", "the reason");
            Assert.Equal(DewTexts.LevelDropped, channel.Problem);
            box.Swallows = _ => false;
            box.Delays = _ => 0;
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, CanHeat: true }, "the level of the box");
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.Equal(DewTexts.LevelDropped, channel.Problem); // it stays until the next command
            Assert.Empty(Changes(box));
        }
    }

    /// <summary>
    /// The box takes the level, but its OK comes when the app no longer waits for it. The card says that it does not know,
    /// and shows what the box reports. The OK is not taken for the one to the next command, and an Off chosen meanwhile is
    /// the last word.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(1500, false, false)]
    [InlineData(1500, false, true)]
    [InlineData(1500, true, false)]
    [InlineData(1500, true, true)]
    [InlineData(2500, false, false)]
    [InlineData(2500, false, true)]
    [InlineData(2500, true, false)]
    [InlineData(2500, true, true)]
    public async Task A_level_whose_answer_comes_late_shows_as_the_box_has_it(int milliseconds, bool isThroughDriver, bool isOffMeanwhile)
    {
        const string set = ":66,1,1,46#", off = ":66,1,0#", refused = ":66,1,2#";
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        Accept(box, set, "D,1,1,1,46,580,64");
        Accept(box, off, "D,1,0,0,0,0,64");
        box.Answers[refused] = "ERR,7";
        box.Delays = c => c == set ? milliseconds : 0;
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true, Name: "Esprit dew" } && rig.Link.Settings is { IsReading: false, IsComplete: false }, "the level and the settings");
            channel.Level = 46;
            await Rig.Until(() => Changes(box).Length == 1, "the level on its way");
            if (isOffMeanwhile)
            {
                Click(rig, channel, DewTexts.Off);
                await Rig.Until(() => channel is { IsOff: true, Applied: "0 %" }, "off");
                await NextReadings(rig, 3);
                Assert.Equal((true, "0 %"), (channel.IsOff, channel.Applied));
                Assert.Equal([set, off], Changes(box));
                return;
            }

            await Rig.Until(() => channel.Problem != "", "the reason");
            Assert.Contains("may or may not have been carried out", channel.Problem);
            await Rig.Until(() => channel is { Level: 46, HasLevel: true, Applied: "46 %", CanHeat: true }, "the level that the box has");
            Assert.Contains("may or may not have been carried out", channel.Problem);
            Assert.Equal([set], Changes(box));
            Click(rig, channel, DewTexts.Automatic); // refused: with the late OK it would look as if it was done
            await Rig.Until(() => channel.Problem == BoxError.Describe(7), "its own answer");
            await Rig.Until(() => channel is { IsManual: true, Level: 46 }, "the state of the box");
            Assert.Equal([set, refused], Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task A_level_chosen_just_before_the_box_falls_silent_is_not_dropped_without_a_word()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true }, "the level");
            box.Swallows = _ => true;
            for (int i = 0; channel.CanHeat; i++) // the hand does not rest until then
            {
                Assert.True(i < Protocol.Tests.Waiting.LimitMs / 20, "the readings stay current");
                channel.Level = 46 + i % 2;
                await Task.Delay(20);
            }

            await Rig.Until(() => channel.Problem == DewTexts.LevelDropped, "the reason");
            Assert.Empty(Changes(box));
        }
    }

    /// <summary>A hand that rests now and then, while the box or the driver is slower than that.</summary>
    [AvaloniaTheory]
    [InlineData(18)]
    [InlineData(300)]
    public async Task Levels_do_not_pile_up_through_a_slow_driver(int answerMs)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,20,580,64";
        for (int level = 0; level <= 100; level++) Accept(box, DewCommands.Set(1, DewMode.Manual, level), "D,1,1,1," + level + ",580,64");
        (Rig rig, DewViewModel page) = await Open(box.Address, new FakeDriver(box.Address).Open);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 20, HasLevel: true, Name: "Esprit dew" } && rig.Link.Settings is { IsReading: false, IsComplete: false }, "the level");
            int before39 = 0;
            Func<string, bool> before = box.Swallows;
            box.Swallows = c =>
            {
                Thread.Sleep(answerMs);
                return before(c);
            };
            for (int level = 30; level < 40; level++)
            {
                before39 = Changes(box).Length;
                channel.Level = level;
                Assert.Equal((level, level + " %"), (channel.Level, channel.LevelText)); // the slider itself waits for nothing
                await Task.Delay(DewChannelViewModel.RestsAfter + TimeSpan.FromMilliseconds(60));
            }

            await Rig.Until(() => channel is { Level: 39, Applied: "39 %" }, "the last one");
            string[] sent = Changes(box);
            Assert.InRange(sent.Length, 1, 10);
            Assert.Equal(DewCommands.Set(1, DewMode.Manual, 39), sent[^1]);
            Assert.Equal(sent.Distinct(), sent);
            Assert.InRange(sent.Length - before39, 1, 2); // the one on its way and the last one
            Assert.Equal("", channel.Problem);
        }
    }

    /// <summary>
    /// The box is identified again then too, and nothing tells that it was no restart until the next reading. The slider
    /// is at 0 so long. A step up in that time was meant from 45, so it is not sent.
    /// </summary>
    [AvaloniaTheory]
    [InlineData(false, false)]
    [InlineData(true, false)]
    [InlineData(false, true)]
    [InlineData(true, true)]
    public async Task After_a_missed_answer_the_slider_is_back_with_the_next_reading(bool isThroughDriver, bool isMoved)
    {
        int swallows = 0;
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,45,580,64";
        box.Swallows = c => c == ":33#" && Interlocked.Exchange(ref swallows, 0) == 1;
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 45, HasLevel: true }, "the level");
            var shown = new List<double>();
            channel.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName != nameof(DewChannelViewModel.Level)) return;
                shown.Add(channel.Level);
                if (isMoved && shown.Count == 1) Avalonia.Threading.Dispatcher.UIThread.Post(() => channel.Level = 1, Avalonia.Threading.DispatcherPriority.Send);
            };
            BoxIdentity before = rig.Link.Snapshot!.Identity!;
            Interlocked.Exchange(ref swallows, 1);
            await Rig.Until(() => !ReferenceEquals(before, rig.Link.Snapshot!.Identity), "identified again");
            await NextReadings(rig, 3);
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.True(rig.Shell.IsConnected);
            Assert.Equal((45, "45 %", ""), (channel.Level, channel.LevelText, channel.Note));
            Assert.Equal(isMoved ? [0, 1, 45] : [0, 45], shown);
            Assert.Equal(isMoved ? DewTexts.LevelDropped : "", channel.Problem);
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task What_the_box_reports_sends_nothing_back()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,2,1,1,20,580,64,1,1,60,580,";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[1].Level == 60, "the level");
            box.Answers[":65#"] = "D,2,1,1,80,580,64,1,1,10,580,"; // another program
            await Rig.Until(() => page.Channels[0].Level == 80 && page.Channels[1].Level == 10, "the new levels");
            box.Answers[":51,dew.1.max#"] = "50";
            box.Answers[":65#"] = "D,2,1,1,50,580,64,1,1,10,580,";
            rig.Link.Settings.ReadAgain();
            await Rig.Until(() => page.Channels[0] is { HighestLevel: 50, Level: 50 }, "the lower limit");
            rig.Window.UpdateLayout();
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.Empty(Changes(box));
        }

        Assert.Empty(Changes(box));
    }

    // ---------------------------------------------------------------- reduced to protect the input (#345)

    /// <summary>The app connects in the middle of a reduction. The arrow key goes from the set level, never from the reduced one.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task While_the_heating_is_reduced_the_slider_shows_the_set_level(bool isThroughDriver)
    {
        const string text = "Reduced to 30 % to protect the input. The slider shows the set level.";
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":33#"]) = ("D,1,1,1,30,580,64,80", "S,1,0,5,0");
        for (int level = 0; level <= 100; level++) Accept(box, DewCommands.Set(1, DewMode.Manual, level), "D,1,1,1,30,580,64," + level);
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Name: "Esprit dew", Level: 80 } && channel.Reduction == text, "the set level and the reduced one");
            Assert.Equal(("30 %", "80 %", ""), (channel.Applied, channel.LevelText, channel.Note));
            Assert.Contains(text, Visible(rig));

            StepUp(rig, channel);
            await Rig.Until(() => Changes(box).Length == 1, "one step up from the set level");
            await NextReadings(rig, 3);
            Assert.Equal((":66,1,1,81#", 81, "30 %", text, ""), (Assert.Single(Changes(box)), channel.Level, channel.Applied, channel.Reduction, channel.Problem));

            (box.Answers[":65#"], box.Answers[":33#"]) = ("D,1,1,1,81,580,64,81", "S,1,0,1,0");
            await Rig.Until(() => channel is { Applied: "81 %", Reduction: "" }, "the set level again");
            Assert.Equal(81, channel.Level);
            Assert.Single(Changes(box));
        }
    }

    /// <summary>No text may say more than the box does. In automatic mode and in safe mode the page cannot tell for the one channel.</summary>
    [AvaloniaTheory]
    [InlineData("1,1,30,580,64,80", "5", 100, "", "Reduced to 30 % to protect the input. The slider shows the set level.")]
    [InlineData("1,1,30,580,64,80", "5", 50, "The highest level in the settings is 50 %.", "Reduced to 30 % to protect the input.")] // the slider cannot show 80
    [InlineData("1,1,30,580,64,50", "5", 50, "The highest level in the settings is 50 %.", "Reduced to 30 % to protect the input. The slider shows the set level.")]
    [InlineData("1,1,50,580,64,80", "5", 50, "The highest level in the settings is 50 %.", "")] // only the other channel is reduced
    [InlineData("1,1,1,580,64,1", "5", 100, "", "")] // it cannot get less
    [InlineData("1,1,30,580,64,80", "1", 100, "", "")] // for a moment, while one of the two answers is older
    [InlineData("1,2,30,580,64,80", "5", 100, "Target 5.8 °C, 3.0 °C above the dew point.", DewTexts.ReducedNow)]
    [InlineData("1,2,0,0,64,80", "5", 100, "Target 5.8 °C, 3.0 °C above the dew point.", "")] // nothing to heat
    [InlineData("1,1,30,580,64,80", "34", 100, DewTexts.SafeModeManual, DewTexts.ReducedNow)]
    [InlineData("1,2,30,580,64,80", "34", 100, DewTexts.SafeModeAutomatic, DewTexts.ReducedNow)]
    [InlineData("1,1,0,0,64,80", "5", 100, DewTexts.LastLevel, "")] // a pause
    [InlineData("1,1,0,0,64,80", "1", 0, "The highest level in the settings is 0 %.", "")]
    [InlineData("4,1,0,,64,80", "4", 100, DewTexts.WaitsForPower, "")] // no 12 V, or the input is latched off
    [InlineData("2,0,0,0,64,80", "5", 100, "", "")]
    [InlineData("0,0,0,0,64,80", "5", 100, "", "")]
    [InlineData("1,1,30,580,64", "5", 100, "", "")] // the box does not tell its set level
    public async Task What_a_card_says_about_a_reduction_is_true(string channel, string flags, int max, string note, string reduction)
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":33#"], box.Answers[":51,dew.1.max#"]) = ("D,1," + channel, "S,1,0," + flags + ",0", max.ToString());
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            DewChannelViewModel card = page.Channels[0];
            await Rig.Until(() => card.Name == "Esprit dew" && card.HighestLevel == (flags == "34" ? 100 : max) && (card.Note, card.Reduction) == (note, reduction), note + " " + reduction);
            await NextReadings(rig, 2);
            Assert.Equal((note, reduction), (card.Note, card.Reduction));
            if (reduction != "") Assert.Contains(reduction, Visible(rig));
            if (channel.EndsWith(",80")) Assert.Equal(Math.Min(80, max), card.Level); // in each mode: a click on Manual shows it at once
            Assert.Empty(Changes(box));
        }
    }

    /// <summary>The highest level is not read, so the page does not know whether that is the reason.</summary>
    [AvaloniaFact]
    public async Task Without_the_settings_the_card_does_not_say_that_this_channel_is_reduced()
    {
        using ScriptedBox box = NewBox();
        box.Answers.TryRemove(":51,dew.1.max#", out _);
        (box.Answers[":65#"], box.Answers[":33#"]) = ("D,1,1,1,60,580,64,80", "S,1,0,5,0");
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig) await Rig.Until(() => page.Channels[0] is { Level: 80, Reduction: DewTexts.ReducedNow }, "the text");
    }

    /// <summary>The box tells the level at once, so there is nothing to wait for or to remember.</summary>
    [AvaloniaFact]
    public async Task The_level_that_the_box_tells_is_known_in_every_state()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,0,0,0,0,64,45";
        Accept(box, ":66,1,1#", "D,1,1,1,0,0,64,45"); // in the pause
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { IsOff: true, Level: 45, HasLevel: true }, "the level while off");
            Click(rig, channel, DewTexts.Manual);
            await Rig.Until(() => channel is { Applied: "0 %", Note: DewTexts.LastLevel }, "the pause");
            DateTimeOffset since = TimeOf(rig);
            while (TimeOf(rig) - since < ManualLevel.LongerThanAPause + TimeSpan.FromSeconds(1)) await NextReadings(rig, 1);
            Assert.Equal((45, DewTexts.LastLevel), (channel.Level, channel.Note)); // however long it lasts

            box.Answers[":65#"] = "D,1,1,1,0,0,64,0"; // another program
            await Rig.Until(() => channel is { Level: 0, Note: "" }, "0 % at once");
            Assert.Equal([":66,1,1#"], Changes(box));
        }
    }

    /// <summary>After a restart in the reduction, no level from before is sent, and the slider is back with the next reading.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_restart_in_a_reduction_the_slider_shows_the_set_level_again(bool isThroughDriver)
    {
        int forgets = 0;
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":33#"]) = ("D,1,1,1,30,580,64,80", "S,1,0,5,0");
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref forgets, 0) == 1;
        (Rig rig, DewViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            await Rig.Until(() => channel is { Level: 80, HasLevel: true } && channel.Reduction != "", "the level");
            var shown = new List<(double, string)>();
            channel.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName is nameof(channel.Level) or nameof(channel.Reduction)) shown.Add((channel.Level, channel.Reduction));
            };
            BoxIdentity before = rig.Link.Snapshot!.Identity!;
            Interlocked.Exchange(ref forgets, 1);
            await Rig.Until(() => !ReferenceEquals(before, rig.Link.Snapshot!.Identity), "identified again");
            await NextReadings(rig, 3);
            Assert.Equal((80, "30 %", true), (channel.Level, channel.Applied, channel.Reduction.StartsWith("Reduced to 30 %")));
            Assert.All(shown, s => Assert.True(s.Item1 is 0 or 80, "the slider at " + s.Item1)); // never the reduced one
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task Off_right_after_the_slider_stays_off()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,20,580,64";
        Accept(box, ":66,1,0#", "D,1,0,0,0,0,64");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Level == 20, "the level");
            page.Channels[0].Level = 70;
            Click(rig, page.Channels[0], DewTexts.Off);
            await Rig.Until(() => page.Channels[0].Applied == "0 %", "off");
            await Task.Delay(2 * DewChannelViewModel.RestsAfter);
            Assert.Equal(":66,1,0#", Changes(box).Last()); // on a slow PC the level can go out before the click
        }
    }

    [AvaloniaFact]
    public async Task A_refused_command_shows_the_reason_and_the_state_of_the_box()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":66,1,1#"] = "ERR,7";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Click(rig, page.Channels[0], DewTexts.Manual);
            await Rig.Until(() => page.Channels[0].Problem != "", "the reason");
            Assert.Equal((BoxError.Describe(7), true, ""), (page.Channels[0].Problem, page.Channels[0].IsAutomatic, page.Channels[1].Problem));
            Assert.Contains(BoxError.Describe(7), Visible(rig));
        }
    }

    [AvaloniaTheory]
    [InlineData("ERR,19", "D,1,4,2,0,,64", "D,1,1,2,46,580,64")]
    [InlineData("ERR,21", "D,1,2,0,0,0,64", "D,1,0,0,0,0,64")]
    public async Task The_reason_goes_when_its_cause_is_gone(string refusal, string cause, string gone)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,2,46,580,64";
        Accept(box, ":66,1,1#", cause); // the box sees the cause before the page does
        box.Answers[":66,1,1#"] = refusal;
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            Click(rig, channel, DewTexts.Manual);
            await Rig.Until(() => channel.Problem != "", "the reason");
            await NextReadings(rig, 2);
            Assert.False(channel.CanHeat);
            Assert.Equal(BoxError.Describe(int.Parse(refusal[4..])), channel.Problem);
            box.Answers[":65#"] = gone;
            await Rig.Until(() => channel is { CanHeat: true, Problem: "" }, "no reason any more");
        }
    }

    /// <summary>It never reached the box, so nothing about it is left to know once the box is there again (#511).</summary>
    [AvaloniaFact]
    public async Task The_reason_of_a_command_that_was_not_sent_goes_with_the_new_connection()
    {
        using ScriptedBox box = NewBox();
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            box.Silent = true;
            await Rig.Until(() => !rig.Link.Snapshot!.IsConnected, "the loss");
            await channel.SwitchOffCommand.ExecuteAsync(null); // a click that came before the page knew of the loss
            string problem = channel.Problem;
            Assert.NotEqual("", problem);
            await Task.Delay(1500); // the clock of the page
            Assert.Equal(problem, channel.Problem);
            box.Silent = false;
            await Rig.Until(() => rig.Shell.IsConnected && channel.Problem == "", "no reason any more");
            Assert.True(channel.IsAutomatic);
            Assert.Empty(Changes(box));
        }
    }

    [AvaloniaFact]
    public async Task A_command_without_an_answer_is_not_repeated()
    {
        using ScriptedBox box = NewBox();
        box.Swallows = c => c == ":66,1,1#";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Click(rig, page.Channels[0], DewTexts.Manual);
            Assert.True(page.Channels[0].IsManual); // what the user has chosen, while the box is asked
            await Rig.Until(() => page.Channels[0].Problem != "", "the reason");
            await Rig.Until(() => page.Channels[0].IsAutomatic, "the state of the box");
            await NextReadings(rig, 2);
            Assert.Contains("did not answer", page.Channels[0].Problem); // still true
            Assert.Equal([":66,1,1#"], Changes(box));
        }
    }

    [AvaloniaTheory]
    [InlineData(2, "too much current")]
    [InlineData(3, "short circuit")]
    public async Task A_latched_channel_tells_why_and_can_be_cleared(int state, string reason)
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1," + state + ",0,0,0,64";
        Accept(box, ":67,1#", "D,1,0,0,0,0,64");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Assert.Contains(reason, page.Channels[0].Fault);
            Assert.Contains(page.Channels[0].Fault, Visible(rig));
            Assert.False(ButtonOf(rig, page.Channels[0], DewTexts.Automatic).IsEffectivelyEnabled);
            Click(rig, page.Channels[0], DewTexts.ClearFault);
            await Rig.Until(() => !page.Channels[0].IsLatched, "cleared");
            Assert.Equal([":67,1#"], Changes(box));
            Assert.True(ButtonOf(rig, page.Channels[0], DewTexts.Automatic).IsEffectivelyEnabled);
        }
    }

    [AvaloniaFact]
    public async Task Without_12_V_a_channel_can_only_be_switched_off()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":65#"] = "D,1,1,1,20,580,64";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Level == 20, "the level");
            box.Answers[":65#"] = "D,1,4,1,0,,64";
            await Rig.Until(() => page.Channels[0].Applied == "0 %", "no 12 V");
            Assert.Equal((20, DewTexts.NotMeasured), (page.Channels[0].Level, page.Channels[0].Current)); // the box returns to it
            Assert.False(Assert.Single(In<Slider>(rig, page.Channels[0])).IsEffectivelyEnabled);
            Assert.False(ButtonOf(rig, page.Channels[0], DewTexts.Automatic).IsEffectivelyEnabled);
            Assert.True(ButtonOf(rig, page.Channels[0], DewTexts.Off).IsEffectivelyEnabled);
        }
    }

    // ---------------------------------------------------------------- the fan

    [AvaloniaTheory]
    [InlineData("A,0,0,0", "S,1,0,1,0", "not connected")]
    [InlineData("A,0,0,0", "S,1,0,30,0", "off in safe mode")]
    [InlineData("A,1,0,0", "S,1,0,1,0", "off|0 %|0 rpm")]
    [InlineData("A,2,100,", "S,1,0,1,0", "running|100 %|not measured")]
    [InlineData("A,3,0,0", "S,1,0,1,1000", "standing still|0 %|0 rpm")]
    [InlineData("A,4,20,0", "S,1,0,1,1000", "failed|20 %|0 rpm")]
    public async Task The_fan_is_shown_in_words(string fan, string status, string expected)
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":88#"], box.Answers[":33#"]) = (fan, status);
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal(expected, string.Join("|", page.FanRows.Select(r => r.Value)));
            Assert.Equal(status.EndsWith(",1000"), page.FanRows[0].IsBad);
            Assert.Equal(fan.StartsWith("A,4"), page.HasFanFailed);
        }
    }

    [AvaloniaFact]
    public async Task A_failed_fan_is_cleared()
    {
        using ScriptedBox box = NewBox();
        box.Answers[":88#"] = "A,4,0,0";
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            rig.Click(DewTexts.ClearFault);
            await Rig.Until(() => page.FanResult == BoxError.Describe(BoxError.UnknownCommand), "refused");
            box.Answers[":89#"] = "OK";
            box.Swallows = c =>
            {
                if (c == ":89#") box.Answers[":88#"] = "A,2,100,";
                return false;
            };
            rig.Click(DewTexts.ClearFault);
            await Rig.Until(() => !page.HasFanFailed, "it starts again");
            Assert.Equal((":89#,:89#", ""), (string.Join(",", Changes(box)), page.FanResult));
        }
    }

    // ---------------------------------------------------------------- the connection

    [AvaloniaFact]
    public async Task Without_a_box_the_page_says_where_to_connect()
    {
        await using var rig = new Rig(new(Page: "dew"));
        Assert.Contains(DewTexts.NeedsABox, Visible(rig));
        Assert.DoesNotContain(DewTexts.AirSection, Visible(rig));
    }

    [AvaloniaFact]
    public async Task After_a_loss_the_values_are_marked_as_old_and_nothing_can_be_switched()
    {
        using ScriptedBox other = NewBox();
        (other.Answers[":65#"], other.Answers[":90#"], other.Answers[":51,dew.1.name#"]) = ("D,1,0,0,0,0,", "ERR,14", "Guide dew");
        using ScriptedBox box = NewBox();
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            box.Silent = true;
            await Rig.Until(() => !rig.Shell.IsConnected && page.Message != "", "the loss");
            Assert.StartsWith("Connection lost. These are the last values, from ", page.Message);
            Assert.Contains(page.Message, Visible(rig));
            Assert.All(In<Button>(rig, page.Channels[0]), b => Assert.False(b.IsEffectivelyEnabled));

            rig.Link.Connect(BoxTarget.Simulator(other.Address));
            Assert.Empty(page.Channels);
            await Rig.Until(() => page.Channels.Count == 1 && page.Channels[0].Name == "Guide dew" && page.Air.Count == 3, "the other box");
            Assert.All(page.Air, r => Assert.Equal(DewTexts.Missing, r.Value));
            Assert.Equal("", page.Message);
        }
    }

    [AvaloniaFact]
    public async Task Values_that_the_box_no_longer_gives_are_marked_as_old()
    {
        bool silent = false;
        using ScriptedBox box = NewBox();
        box.Swallows = c => c == ":90#" && Volatile.Read(ref silent);
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            Volatile.Write(ref silent, true);
            await Rig.Until(() => page.AirProblem.StartsWith(StatusTexts.NoLongerAnswered) && page.AirProblem.Contains("These are the last values, from "), "the mark");
            Assert.True(rig.Shell.IsConnected);
            Assert.Equal("", page.Channels[0].Note); // no target from an old dew point
            Assert.Contains(page.AirProblem, Visible(rig));
            Volatile.Write(ref silent, false);
            await Rig.Until(() => page.AirProblem == "", "current again");
        }
    }

    [AvaloniaFact]
    public async Task Changed_settings_are_read_again()
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":52,dew.1.name,Main#"], box.Answers[":52,dew.1.offset,50#"]) = ("OK", "OK");
        (Rig rig, DewViewModel page) = await OpenWithSettings(box);
        await using (rig)
        {
            await rig.Link.SetAsync("dew.1.name", "Main");
            await rig.Link.ExecuteAsync(":52,dew.1.offset,50#"); // in the console
            await Rig.Until(() => page.Channels[0] is { Name: "Main", Note: "Target 7.8 °C, 5.0 °C above the dew point." }, "the new settings");
        }
    }

    [AvaloniaFact]
    public async Task A_setting_that_got_lost_is_asked_for_again()
    {
        bool isLost = true;
        using ScriptedBox box = NewBox();
        box.Swallows = c => c == ":51,dew.1.offset#" && Volatile.Read(ref isLost);
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => box.Received.Contains(":51,dew.1.offset#"), "the question");
            Volatile.Write(ref isLost, false);
            await Rig.Until(() => page.Channels[0].Note.StartsWith("Target"), "the answer");
        }
    }

    // ---------------------------------------------------------------- through the ASCOM driver

    [AvaloniaFact]
    public async Task Beside_another_program_the_page_shows_live_values_and_switches()
    {
        using ScriptedBox box = NewBox();
        Accept(box, ":66,2,2#", "D,2,1,2,46,580,64,1,2,12,300,");
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        (Rig rig, DewViewModel page) = await Open(box.Address, driver.Open);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Name == "Esprit dew", "the settings");
            Assert.Contains("through the ASCOM driver", rig.Shell.Connection);
            box.Answers[":90#"] = "ERR,14";
            await Rig.Until(() => page.Air[0].Value == DewTexts.Missing, "the sensor is gone");
            Click(rig, page.Channels[1], DewTexts.Automatic);
            await Rig.Until(() => page.Channels[1].Applied == "12 %", "the new state");
            Assert.Equal([":66,2,2#"], Changes(box));
            Assert.Equal(("", "", ""), (page.DewProblem, page.FanProblem, page.Message));
        }
    }

    /// <summary>The driver does not ask for these values, so the app does, but that is no command of the user.</summary>
    [AvaloniaFact]
    public async Task What_the_app_asks_through_the_driver_counts_as_polling()
    {
        using ScriptedBox box = NewBox();
        box.Answers.TryRemove(":88#", out _); // older firmware
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "dew"), open: driver.Open);
        var traffic = new ConcurrentQueue<Traffic>();
        rig.Link.Exchanged += traffic.Enqueue;
        await rig.UntilConnected();
        await Rig.Until(() => traffic.Count(t => t.Command == ":65#") >= 3, "three polls");
        Assert.All(traffic.Where(t => t.Command is ":65#" or ":90#" or ":88#"), t => Assert.Equal(TrafficSource.Poll, t.Source));
        Assert.Single(traffic, t => t.Command == ":88#"); // it does not know that one
        Assert.True((await rig.Link.ExecuteAsync(":65#")).IsDone);
        Assert.Single(traffic, t => t is { Command: ":65#", Source: TrafficSource.Command });
    }

    [AvaloniaFact]
    public async Task What_a_newer_driver_asks_by_itself_the_app_does_not_ask_again()
    {
        using ScriptedBox box = NewBox();
        var driver = new FakeDriver(box.Address) { AlsoRepeats = [Polls.DewChannels, Polls.AmbientAir, Polls.Fan] };
        var traffic = new ConcurrentQueue<Traffic>();
        await using var rig = new Rig(new(Page: "dew"), open: driver.Open);
        rig.Link.Exchanged += traffic.Enqueue;
        rig.Link.Connect(BoxTarget.Simulator(box.Address));
        var page = (DewViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.Air.Count == 3 && page.FanRows.Count > 0 && traffic.Count(t => t.Command == ":65#") >= 3, "three polls of the driver");
        DateTimeOffset[] times = [.. traffic.Where(t => t.Command == ":65#").Select(t => t.Time)];
        Assert.All(times.Zip(times.Skip(1)), p => Assert.True(p.Second - p.First > TimeSpan.FromMilliseconds(500), "asked twice in a second"));
        Assert.Equal("", page.AirProblem);
    }

    /// <summary>First the app asks, then the driver does: one value after the other, and never two questions for one.</summary>
    [AvaloniaFact]
    public async Task When_the_driver_begins_to_ask_the_app_stops()
    {
        using ScriptedBox box = NewBox();
        var driver = new FakeDriver(box.Address);
        (Rig rig, DewViewModel page) = await Open(box.Address, driver.Open);
        await using (rig)
        {
            Assert.Contains(":65#", driver.Raw);
            driver.Repeat(Polls.DewChannels);
            await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.DewChannels) != null && Settled(), "the app has seen it");
            int asked = Asked(":65#"), fan = Asked(":88#");
            box.Answers[":65#"] = "D,2,1,2,77,580,64,0,0,0,0,";
            await Rig.Until(() => page.Channels[0].Applied == "77 %" && Asked(":88#") >= fan + 3, "the value of the driver, and the app still asks for the fan");
            Assert.Equal(asked, Asked(":65#"));
        }

        int Asked(string command) => driver.Raw.Count(c => c == command);

        // the fan was asked for twice since the last question about the Dew Channels
        bool Settled() => driver.Raw.Reverse().TakeWhile(c => c != ":65#").Count(c => c == ":88#") >= 2;
    }

    [AvaloniaFact]
    public async Task Through_the_driver_each_value_is_asked_for_about_once_a_second()
    {
        using ScriptedBox box = NewBox();
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "dew"), open: driver.Open);
        var waited = System.Diagnostics.Stopwatch.StartNew(); // from before the first one, so a busy PC only makes it longer
        await Rig.Until(() => driver.Raw.Count(c => c == ":65#") >= 6, "six questions");
        Assert.True(waited.ElapsedMilliseconds > 4000, "six in " + waited.ElapsedMilliseconds + " ms");
    }

    [AvaloniaFact]
    public async Task A_late_answer_through_the_driver_is_an_old_value_and_no_lost_box()
    {
        bool silent = false;
        using ScriptedBox box = NewBox();
        box.Swallows = c => c == ":90#" && Volatile.Read(ref silent);
        var driver = new FakeDriver(box.Address);
        (Rig rig, DewViewModel page) = await Open(box.Address, driver.Open);
        await using (rig)
        {
            DewChannelViewModel channel = page.Channels[0];
            var snapshots = new ConcurrentQueue<BoxSnapshot?>();
            rig.Link.Changed += () => snapshots.Enqueue(rig.Link.Snapshot);
            Volatile.Write(ref silent, true);
            await Rig.Until(() => page.AirProblem.Contains("These are the last values, from "), "the mark");
            Assert.Equal("", page.Channels[0].Note);
            box.Answers[":65#"] = "D,2,1,2,77,580,64,0,0,0,0,";
            await Rig.Until(() => page.Channels[0].Applied == "77 %", "the other values go on");
            Volatile.Write(ref silent, false);
            await Rig.Until(() => page.AirProblem == "", "current again");
            Assert.All(snapshots, s => Assert.True(s is { IsConnected: true } && s.Get(Polls.DewChannels) != null && s.Get(Polls.Fan) != null));
            Assert.Same(channel, page.Channels[0]); // the page was not built anew
        }
    }

    /// <summary>The last answers from before the restart stay until the next ones, and those come by themselves.</summary>
    [AvaloniaFact]
    public async Task After_a_restart_behind_the_driver_the_values_are_asked_for_anew()
    {
        int forgets = 0;
        using ScriptedBox box = NewBox();
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref forgets, 0) == 1;
        var driver = new FakeDriver(box.Address);
        (Rig rig, DewViewModel page) = await Open(box.Address, driver.Open);
        await using (rig)
        {
            box.Answers[":65#"] = "D,2,0,0,0,0,64,0,0,0,0,";
            Interlocked.Exchange(ref forgets, 1);
            await Rig.Until(() => page.Channels.Count == 2 && page.Channels[0].IsOff, "the new state");
            Assert.True(rig.Shell.IsConnected);
        }
    }

    // ---------------------------------------------------------------- drawing

    [DrawingFact]
    public async Task The_red_theme_draws_no_green_or_blue()
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":90#"], box.Answers[":88#"]) = ("D,2,1,1,46,580,,2,0,0,0,", "ERR,14", "A,4,0,0");
        (Rig rig, _) = await OpenWithSettings(box);
        await using (rig)
        {
            rig.Shell.Theme = Theme.Red;
            byte red = 0;
            await Rig.Until(() => // the first frame can still be one from before the change
            {
                (red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
                return other <= 0x60;
            }, "no green or blue");
            Assert.InRange(red, 200, 255); // something was drawn
        }
    }

    /// <summary>
    /// With the longest texts of all values, at the widths where the columns are narrowest. Only where the tests draw with
    /// the font of the app: without it every letter is equally wide.
    /// </summary>
    [DrawingFact]
    public async Task No_text_is_cut_off_at_any_width()
    {
        await NoTextIsCutOff("D,2,1,1,100,1500,-100,2,0,0,,", "W,2,-100,1000,-100", "H,412,3301,,,0,0,-100,1000,0,0,0", "A,3,100,", "S,1,0,1,0");
        await NoTextIsCutOff("D,2,4,1,0,,,4,2,0,,-100", "ERR,14", "H,412,3301,,,0,0,,,0,0,0", "A,4,100,10000", "S,1,0,0,0");
        await NoTextIsCutOff("D,2,1,1,30,1500,-100,1,2,30,1500,-100,100,100", "ERR,14", "H,412,3301,,,0,0,,,0,0,0", "A,0,0,0", "S,1,0,5,0");
        await NoTextIsCutOff("D,2,1,1,0,,,1,2,100,,", "ERR,14", "H,412,3301,,,0,0,,,0,0,0", "A,0,0,0", "S,1,0,30,0");
    }

    private static async Task NoTextIsCutOff(string dew, string air, string housekeeping, string fan, string status)
    {
        using ScriptedBox box = NewBox();
        (box.Answers[":65#"], box.Answers[":90#"], box.Answers[":40#"], box.Answers[":88#"], box.Answers[":33#"]) = (dew, air, housekeeping, fan, status);
        (Rig rig, DewViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => page.Channels[0].Name == "Esprit dew", "the settings");
            foreach (double width in new double[] { 640, 800, 928, 960, 1000, 1027, 1028, 1040, 1100, 1180, 1366 })
            {
                (rig.Window.Width, rig.Window.Height) = (width, 680);
                await Rig.Until(() => rig.Window.ClientSize.Width == width, "the size");
                rig.Window.UpdateLayout();
                DewView view = rig.Window.GetVisualDescendants().OfType<DewView>().Single();
                TextBlock[] texts = [.. view.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible && !string.IsNullOrEmpty(t.Text))];
                Assert.True(texts.Length > 30, texts.Length + " texts");

                // what a text needs against what its own column gives it
                foreach (TextBlock t in texts)
                {
                    double needs = t.TextLayout.TextLines.Max(l => l.Width); // without the space at the end of a line
                    Assert.True(needs <= t.Bounds.Width + 0.5, $"{t.Text} at {width}: needs {needs}, has {t.Bounds.Width}");
                    for (Visual? v = t; v != null && v != view; v = v.GetVisualParent())
                    {
                        if (v.GetVisualParent() is not { } parent || v.TranslatePoint(new(v.Bounds.Width, 0), parent) is not { } end) continue;
                        Assert.True(end.X <= parent.Bounds.Width + 0.5, $"{t.Text} at {width}: outside its {parent.GetType().Name}");
                    }
                }

                foreach (Control c in page.Channels.SelectMany(channel => In<Control>(rig, channel)).Where(c => c is Button or Slider))
                    Assert.True(c.TranslatePoint(new(c.Bounds.Width, 0), rig.Window)!.Value.X <= width - 16, c + " at " + width);
                ListBox pages = rig.Window.GetVisualDescendants().OfType<ListBox>().Single(l => l.Classes.Contains("pages"));
                foreach (TextBlock title in pages.GetVisualDescendants().OfType<TextBlock>())
                    Assert.True(title.TranslatePoint(new(title.Bounds.Width, 0), pages)!.Value.X <= pages.Bounds.Width - 8, title.Text);
            }
        }
    }

    // ---------------------------------------------------------------- the firmware in the simulator

    [SimulatorWindowFact]
    public async Task All_modes_are_set_in_the_simulator_and_lost_sensors_are_missing()
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0 --speed 20"); // unplugging the Ambient Sensor shows after 15 s
        simulator.Tell("ambient 8 93");
        simulator.Tell("probe 1 6.5");
        (Rig rig, DewViewModel page) = await Open(simulator.Address);
        await using (rig)
        {
            DewChannelViewModel first = page.Channels[0];
            Assert.Equal((2, true, DewTexts.Missing), (page.Channels.Count, first.IsOff, page.Channels[1].Probe));
            await Rig.Until(() => page.Air[0].Value == "8.0 °C" && first.Probe == "6.5 °C", "the sensors");

            Click(rig, first, DewTexts.Manual);
            await Rig.Until(() => first is { IsManual: true, CanHeat: true }, "manual");
            first.Level = 45;
            await Rig.Until(() => first is { Applied: "45 %", Current: "1.20 A", Level: 45 }, "the level");
            Click(rig, first, DewTexts.Automatic);
            await Rig.Until(() => first.IsAutomatic && first.Applied != "45 %" && first.Note.StartsWith("Target "), "automatic");

            simulator.Tell("ambient none");
            simulator.Tell("probe 1 none");
            await Rig.Until(() => page.Air.All(r => r.Value == DewTexts.Missing) && first.Probe == DewTexts.Missing, "both sensors are missing");
            await Rig.Until(() => first is { Applied: "30 %", Note: "The Ambient Sensor is missing. The box heats with 30 %, at the latest 60 s after the last reading." }, "the fallback");

            Click(rig, first, DewTexts.Manual);
            await Rig.Until(() => first is { Applied: "45 %", IsManual: true, Level: 45 }, "the manual level is still there");
            simulator.Tell("dewshort 1");
            await Rig.Until(() => first.IsLatched && first.IsOff, "the short circuit");
            simulator.Tell("dewload 1 1200");
            Click(rig, first, DewTexts.ClearFault);
            await Rig.Until(() => !first.IsLatched && first.CanHeat, "cleared");
            Click(rig, first, DewTexts.Automatic);
            await Rig.Until(() => first is { IsAutomatic: true, Applied: "30 %" }, "on again");
            Click(rig, first, DewTexts.Off);
            await Rig.Until(() => first is { IsOff: true, Applied: "0 %" }, "off");
            Assert.Equal("", first.Problem);
        }
    }

    /// <summary>The time of the box stands still in the pause after a loss of 12 V.</summary>
    [SimulatorWindowFact]
    public Task In_the_pause_of_the_simulator_the_slider_keeps_its_level() => PauseInTheSimulator(false);

    [SimulatorWindowFact]
    public Task In_the_pause_of_the_simulator_the_slider_keeps_its_level_through_the_driver() => PauseInTheSimulator(true);

    private static async Task PauseInTheSimulator(bool isThroughDriver)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0");
        (Rig rig, DewViewModel page) = await Open(simulator.Address, isThroughDriver ? new FakeDriver(simulator.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel first = page.Channels[0];
            await Rig.Until(() => first.CanHeat, "12 V");
            Click(rig, first, DewTexts.Manual);
            await Rig.Until(() => first is { IsManual: true, CanHeat: true }, "manual");
            first.Level = 45;
            await Rig.Until(() => first.Applied == "45 %", "the level");
            simulator.Tell("hold");
            for (int i = 0; i < 20 && !IsPause(); i++)
            {
                // The channel does not see every short loss: not in its off-time, 55 of each 100 ms, and not while the box measures.
                // If it measures the input in just that loss, it reports no 12 V until it measures again: that is not the pause yet, and the time stands still.
                foreach (string line in new[] { "wait 33", "12v 0", "12v 12000" }) simulator.Tell(line);
                for (int n = 0; n < 2 && !IsPause(); n++) await NextReadings(rig, 1);
            }

            await Rig.Until(() => first is { Applied: "0 %", CanHeat: true, Note: DewTexts.LastLevel }, "the pause");
            var moved = new List<double>();
            first.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName == nameof(first.Level)) moved.Add(first.Level);
            };
            DateTimeOffset since = TimeOf(rig);
            while (TimeOf(rig) - since < TimeSpan.FromSeconds(3)) await NextReadings(rig, 1); // longer than any pause
            if (TimeOf(rig) - since < TimeSpan.FromSeconds(3.9)) Assert.Empty(moved); // on a PC that is too busy it took long enough for a level of 0 %
            simulator.Tell("hold off");
            await Rig.Until(() => first is { Applied: "45 %", Note: "" }, "heating again");
            Assert.Equal(45, first.Level);

            bool IsPause() => first is { Applied: "0 %", CanHeat: true };
        }
    }

    [SimulatorWindowFact]
    public Task The_level_after_restarts_of_the_simulator() => RestartsOfTheSimulator(false);

    [SimulatorWindowFact]
    public Task The_level_after_restarts_of_the_simulator_through_the_driver() => RestartsOfTheSimulator(true);

    /// <summary>A reboot keeps the level, a power cut does not, and another program can set it to 0 %.</summary>
    private static async Task RestartsOfTheSimulator(bool isThroughDriver)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0");
        (Rig rig, DewViewModel page) = await Open(simulator.Address, isThroughDriver ? new FakeDriver(simulator.Address).Open : null);
        var none = new DewChannelViewModel(rig.Link, 1, () => { });
        await using (rig)
        {
            await Rig.Until(() => First().CanHeat, "12 V");
            Click(rig, First(), DewTexts.Manual);
            await Rig.Until(() => First() is { IsManual: true, CanHeat: true }, "manual");
            First().Level = 45;
            await Rig.Until(() => First().Applied == "45 %", "the level");

            BoxIdentity before = rig.Link.Snapshot!.Identity!;
            await rig.Link.ExecuteAsync(":22#");
            await Rig.Until(() => rig.Shell.IsConnected && !ReferenceEquals(before, rig.Link.Snapshot!.Identity), "back after the reboot");
            await NextReadings(rig, 3); // the first one can be from before it, for all the page knows
            await Rig.Until(() => First() is { IsManual: true, Applied: "45 %", Level: 45, Note: "", CanHeat: true }, "the level is still there");

            await rig.Link.ExecuteAsync(":66,1,1,0#"); // not on the card, so as from another program
            await Rig.Until(() => First() is { Applied: "0 %", Level: 0, Note: "" }, "0 %");
            First().Level = 45;
            await Rig.Until(() => First() is { Applied: "45 %", Level: 45 }, "the level again");

            simulator.Tell("powercut");
            await Rig.Until(() => First() is { IsOff: true, Level: 0, CanHeat: true }, "off after the power cut");
            Click(rig, First(), DewTexts.Manual);
            await Rig.Until(() => First() is { IsManual: true, Applied: "0 %", Level: 0, LevelText: "0 %", Note: "" }, "manual, with the level from the settings");
        }

        DewChannelViewModel First() => page.Channels.FirstOrDefault() ?? none; // a new connection builds the cards anew
    }

    [SimulatorWindowFact]
    public Task The_simulator_reduces_the_heating_and_the_slider_keeps_the_set_level() => ReductionInTheSimulator(false);

    [SimulatorWindowFact]
    public Task The_simulator_reduces_the_heating_and_the_slider_keeps_the_set_level_through_the_driver() => ReductionInTheSimulator(true);

    /// <summary>A strap of 1.2 A beside a load of 0.8 A, with the warning at 1 A: nearly nothing is left for the strap.</summary>
    private static async Task ReductionInTheSimulator(bool isThroughDriver)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0 --speed 20"); // the heat comes back by 1 % per second
        (Rig rig, DewViewModel page) = await Open(simulator.Address, isThroughDriver ? new FakeDriver(simulator.Address).Open : null);
        await using (rig)
        {
            foreach (string command in new[] { ":52,in.warn_ma,1000#", ":66,1,1,60#", ":61,2,1#" }) Assert.True((await rig.Link.ExecuteAsync(command)).IsDone, command);
            DewChannelViewModel first = page.Channels[0];
            await Rig.Until(() => first.Level == 60 && first.Reduction.StartsWith("Reduced to "), "the reduction");
            Assert.NotEqual("60 %", first.Applied);
            StepUp(rig, first);
            await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.DewChannels)!.Value!.Channels[0].Manual == 61, "one step up from the set level");
            Click(rig, first, DewTexts.Automatic);
            await Rig.Until(() => first is { IsAutomatic: true, Reduction: DewTexts.ReducedNow }, "automatic");
            Click(rig, first, DewTexts.Manual);
            await Rig.Until(() => first is { IsManual: true, Level: 61 } && first.Reduction.StartsWith("Reduced to "), "manual again");
            Assert.True((await rig.Link.ExecuteAsync(":61,2,0#")).IsDone);
            Assert.True((await rig.Link.ExecuteAsync(":52,in.warn_ma,5000#")).IsDone);
            await Rig.Until(() => first is { Applied: "61 %", Level: 61, Reduction: "" }, "the set level again");
        }
    }

    [SimulatorWindowFact]
    public Task In_safe_mode_of_the_simulator_a_lowered_level_can_be_raised_again() => SafeModeInTheSimulator(false);

    [SimulatorWindowFact]
    public Task In_safe_mode_of_the_simulator_a_reduced_level_can_be_lowered_and_raised_again() => SafeModeInTheSimulator(true);

    /// <summary>Up to a limit that the box does not tell.</summary>
    private static async Task SafeModeInTheSimulator(bool isReduced)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0");
        (Rig rig, DewViewModel page) = await Open(simulator.Address);
        var none = new DewChannelViewModel(rig.Link, 1, () => { });
        await using (rig)
        {
            // beside the Host Output with 1.5 A, a load of 0.8 A and a strap of 1.2 A
            string[] commands = [":52,in.warn_ma," + (isReduced ? 3000 : 11000) + "#", ":66,1,1,80#", ":61,2,1#"];
            foreach (string command in commands) Assert.True((await rig.Link.ExecuteAsync(command)).IsDone, command);
            await Rig.Until(() => First().Level == 80 && (isReduced ? First().Reduction != "" : First().Applied == "80 %"), "the heating");
            simulator.Tell("watchdog");
            await Rig.Until(() => First() is { Note: DewTexts.SafeModeManual, IsNoteWarning: true, Level: 80, CanHeat: true } && First().Applied != "0 %", "safe mode");
            await NextReadings(rig, 3);
            string limit = First().Applied, reduction = isReduced ? DewTexts.ReducedNow : "";
            Assert.Equal((isReduced, reduction), (limit != "80 %", First().Reduction));

            First().Level = 10;
            await Rig.Until(() => First() is { Applied: "10 %", Level: 10, Reduction: "" }, "lower");
            foreach (int level in new[] { 80, 100 })
            {
                First().Level = level;
                await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.DewChannels)!.Value!.Channels[0].Manual == level, "the box has it");
                await Rig.Until(() => First().Applied == limit && First().Level == level && (!isReduced || First().Reduction == reduction), "up to the limit");
                Assert.Equal((DewTexts.SafeModeManual, ""), (First().Note, First().Problem));
            }
        }

        DewChannelViewModel First() => page.Channels.FirstOrDefault() ?? none; // a new connection builds the cards anew
    }

    [SimulatorWindowFact]
    public Task A_refusal_without_12_V_goes_with_12_V_in_the_simulator() => RefusalInTheSimulator(false);

    [SimulatorWindowFact]
    public Task A_refusal_without_12_V_goes_with_12_V_in_the_simulator_through_the_driver() => RefusalInTheSimulator(true);

    private static async Task RefusalInTheSimulator(bool isThroughDriver)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0");
        (Rig rig, DewViewModel page) = await Open(simulator.Address, isThroughDriver ? new FakeDriver(simulator.Address).Open : null);
        await using (rig)
        {
            DewChannelViewModel first = page.Channels[0];
            for (int i = 0; i < 20 && first.Problem == ""; i++)
            {
                simulator.Tell("12v 12000");
                await Rig.Until(() => first.CanHeat, "12 V");
                simulator.Tell("12v 0");
                await Task.Delay(100); // the box knows it, and the page mostly not yet
                if (!first.CanHeat) continue;
                Click(rig, first, DewTexts.Manual);
                await Rig.Until(() => first.Problem != "" || first.IsOff, "the answer");
            }

            Assert.Equal(BoxError.Describe(19), first.Problem);
            await NextReadings(rig, 2);
            Assert.Equal((BoxError.Describe(19), false), (first.Problem, first.CanHeat));
            simulator.Tell("12v 12000");
            await Rig.Until(() => first is { CanHeat: true, Problem: "" }, "the reason goes with its cause");
        }
    }

    [SimulatorWindowFact]
    public async Task The_fan_of_the_simulator_runs_fails_and_starts_again()
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0 --speed 20");
        (Rig rig, DewViewModel page) = await Open(simulator.Address);
        await using (rig)
        {
            Assert.Equal(DewTexts.FanNotFitted, page.FanRows[0].Value);
            await rig.Link.SetAsync("fan.fitted", "1");
            simulator.Tell("mcu 60");
            await Rig.Until(() => page.FanRows is [{ Value: "running" }, { Value: "100 %" }, { Value: not ("0 rpm" or DewTexts.NotMeasured) }], "running");
            simulator.Tell("fan blocked");
            await Rig.Until(() => page.HasFanFailed, "given up");
            simulator.Tell("fan ok");
            rig.Click(DewTexts.ClearFault);
            await Rig.Until(() => !page.HasFanFailed && page.FanRows[0].Value == "running" && page.FanRows[2].Value is not ("0 rpm" or DewTexts.NotMeasured), "running again");
        }
    }
}
