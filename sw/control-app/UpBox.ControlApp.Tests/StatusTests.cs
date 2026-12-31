// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

public class StatusTests
{
    private const BoxFlags AllFlags = (BoxFlags)0x3FF;
    private const BoxFaults AllFaults = (BoxFaults)0x7FFFF;
    private const string Housekeeping = "H,412,3301,,,0,0,200,455,0,0,0";

    private static async Task<(Rig Rig, StatusViewModel Page)> Open(string address)
    {
        var rig = new Rig(new(BoxTarget.Simulator(address), "status"));
        await rig.UntilConnected();
        var page = Assert.IsType<StatusViewModel>(rig.Shell.SelectedPage);
        await Rig.Until(() => page.HasValues && (page.Reset.Count > 0 || page.ResetProblem is not ("" or StatusTexts.Waiting)), "the status and the reset information");
        return (rig, page);
    }

    /// <summary>What the user can read in the window.</summary>
    private static string[] Visible(Rig rig)
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible && !string.IsNullOrEmpty(t.Text)).Select(t => t.Text!)];
    }

    private static StatusRow Row(IEnumerable<StatusRow> rows, string name) => rows.Single(r => r.Name == name);

    private static StatusRow Row(IEnumerable<StatusRow> rows, BoxFlags flag) => Row(rows, BoxText.Describe(flag)[0]);

    private static StatusRow Row(IEnumerable<StatusRow> rows, BoxFaults fault) => Row(rows, BoxText.Describe(fault)[0]);

    // ---------------------------------------------------------------- flags, faults and the state

    [AvaloniaFact]
    public async Task Every_flag_and_every_fault_is_shown_in_words()
    {
        Assert.Equal(AllFlags, Enum.GetValues<BoxFlags>().Aggregate((a, b) => a | b)); // a new one needs a text here
        Assert.Equal(AllFaults, Enum.GetValues<BoxFaults>().Aggregate((a, b) => a | b));
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,2,13,3FF,7FFFF" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string[] visible = Visible(rig);
            foreach (string name in BoxText.Describe(AllFlags).Concat(BoxText.Describe(AllFaults & ~BoxFaults.MotorFedBack))) Assert.Contains(name, visible);
            Assert.Equal(10, page.Flags.Count);
            Assert.All(page.Flags, f => Assert.Equal(StatusTexts.Yes, f.Value));
            Assert.Equal(18, page.Faults.Count); // the reason of a motor supply fault has no row of its own
            Assert.All(page.Faults, f => Assert.True(f.IsBad && f.Explanation != "" && visible.Contains(f.Explanation), f.Name));
            Assert.All(page.Flags.Where(f => f.Level != StatusLevel.Normal), f => Assert.True(f.Explanation != "" && visible.Contains(f.Explanation), f.Name));

            Assert.Contains("busy, something moves", visible);
            Assert.Equal("13", Row(page.State, StatusTexts.StickyError).Value);
            Assert.Contains(BoxError.Describe(13) + " " + StatusTexts.ErrorStays, visible);
        }
    }

    [AvaloniaTheory]
    [InlineData("100", "The box switched the motor supply off. Possible causes: a short circuit in a motor or cable, a motor that fed current back, or a dip of the 12 V supply. " +
        "Check these, then clear the fault with :76,1# on the page Console.")]
    [InlineData("40100", "A motor most likely fed current back into its supply, so the box stopped it. Use mode 1 or a lower speed. " +
        "Clear the fault with :76,1# on the page Console, wait 3 seconds, then set the position again or home.")]
    public async Task A_motor_supply_fault_is_one_row_with_its_reason(string faults, string text)
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,1," + faults } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            StatusRow row = Assert.Single(page.Faults);
            Assert.Equal((BoxText.Describe(BoxFaults.MotorSupplyBase)[0], text), (row.Name, row.Explanation));
            Assert.Contains(text, Visible(rig));
        }
    }

    [AvaloniaFact]
    public async Task A_healthy_box_has_no_faults_and_its_conditions_are_still_listed()
    {
        using var box = new ScriptedBox();
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string[] visible = Visible(rig);
            Assert.Contains(StatusTexts.NoFaults, visible);
            Assert.DoesNotContain(StatusTexts.SafeModeTitle, visible);
            Assert.Equal((StatusTexts.Yes, StatusLevel.Normal), (Row(page.Flags, BoxFlags.PowerPresent).Value, Row(page.Flags, BoxFlags.PowerPresent).Level));
            Assert.All(page.Flags.Skip(1), f => Assert.Equal((StatusTexts.No, "", StatusLevel.Normal), (f.Value, f.Explanation, f.Level)));
            Assert.Equal(StatusTexts.None, Row(page.State, StatusTexts.StickyError).Value);
            Assert.Equal("51AB00000002", Row(page.State, StatusTexts.SerialNumber).Value);
        }
    }

    [AvaloniaFact]
    public async Task What_a_newer_firmware_reports_is_shown_by_its_number()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,7,99,400,80080000", [":46#"] = "R,1,12,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string[] visible = Visible(rig);
            Assert.All(new[] { "unknown (7)", "99", "Unknown flag 10", "Unknown fault 19", "Unknown fault 31", "unknown bit 0", "unknown (12)" }, t => Assert.Contains(t, visible));
            Assert.Equal((StatusTexts.No, true), (Row(page.Flags, BoxFlags.PowerPresent).Value, Row(page.Flags, BoxFlags.PowerPresent).IsWarning));
            Assert.Contains(StatusTexts.NoPower(false), visible);
        }
    }

    [AvaloniaFact]
    public async Task A_latched_Power_Output_tells_its_reason()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,1,7", [":60#"] = "P,3,1,1500,2,0,3," } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string other = Row(page.Faults, BoxFaults.PowerOutput1).Explanation, // its state does not say why
                overcurrent = Row(page.Faults, BoxFaults.PowerOutput2).Explanation, switched = Row(page.Faults, BoxFaults.PowerOutput3).Explanation;
            Assert.Contains("more current than its limit", overcurrent);
            Assert.Contains("\"" + SettingTexts.Find("po.2.retry")!.Name + "\"", overcurrent);
            Assert.Contains("short circuit", switched);
            Assert.Equal(3, new[] { other, overcurrent, switched }.Distinct().Count());
        }
    }

    /// <summary>The flag stays set while no channel can heat, and in safe mode nobody measures the current (#345).</summary>
    [AvaloniaTheory]
    [InlineData("5,0", "The box heats less to keep the input current below its warning level.")]
    [InlineData("4,0", StatusTexts.ReducedWithoutPower)]
    [InlineData("4,2000", StatusTexts.ReducedWithoutPower)] // the input is latched off
    [InlineData("24,0", "In safe mode the box does not measure the input current, so the heating stays reduced until the box is restarted.")]
    public async Task The_reduced_dew_heating_is_explained(string flagsAndFaults, string text)
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0," + flagsAndFaults } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            StatusRow row = Row(page.Flags, BoxFlags.DewReduced);
            Assert.Equal((StatusTexts.Yes, text, true), (row.Value, row.Explanation, row.IsWarning));
            Assert.Contains(text, Visible(rig));
        }
    }

    // ---------------------------------------------------------------- safe mode

    [AvaloniaFact]
    public async Task Safe_mode_is_explained()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,30,0", [":46#"] = "R,24,6,1" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string[] visible = Visible(rig);
            Assert.Contains(StatusTexts.SafeModeTitle, visible);
            Assert.Contains(StatusTexts.SafeMode, visible);

            // the box cannot know these two then, so they must not look like faults
            Assert.Equal(StatusTexts.NotKnown, Row(page.Flags, BoxFlags.PowerPresent).Value);
            Assert.Equal((StatusTexts.Explain(BoxFlags.EepromFault, true), false), (Row(page.Flags, BoxFlags.EepromFault).Explanation, Row(page.Flags, BoxFlags.EepromFault).IsBad));

            Assert.Equal(("reset pin; watchdog", StatusTexts.WatchdogStart), (Row(page.Reset, StatusTexts.Cause).Value, Row(page.Reset, StatusTexts.Cause).Explanation));
            Assert.Equal("loop: commands", Row(page.Reset, StatusTexts.StoppedIn).Value);
            Assert.Contains("loop: commands", visible);

            box.Answers[":33#"] = "S,1,0,1,0";
            await Rig.Until(() => !page.IsSafeMode, "the end of safe mode");
            Assert.DoesNotContain(StatusTexts.SafeModeTitle, Visible(rig));
        }
    }

    [AvaloniaFact]
    public async Task Settings_that_are_not_saved_cannot_be_saved_in_safe_mode()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,70,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            string inSafeMode = Row(page.Flags, BoxFlags.SettingsNotSaved).Explanation;
            Assert.Contains("nothing can be saved", inSafeMode);
            Assert.DoesNotContain("until you save", inSafeMode);
            Assert.Contains(inSafeMode, Visible(rig));

            box.Answers[":33#"] = "S,1,0,41,0";
            await Rig.Until(() => Row(page.Flags, BoxFlags.SettingsNotSaved).Explanation.Contains("until you save"), "the advice to save");
        }
    }

    // ---------------------------------------------------------------- housekeeping and reset information

    [AvaloniaFact]
    public async Task Housekeeping_is_shown_with_units_and_a_missing_value_says_so()
    {
        using var box = new ScriptedBox { Answers = { [":40#"] = "H,412,3301,,,120,12,-15,455,0,120,", [":46#"] = "R,C,0,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal(["-1.5 °C", "45.5 %", "41.2 °C", "3.30 V", "120 °C or more", "below 120 °C", "120 °C or more", StatusTexts.NotAvailable,
                "motor driver hot; inside air above its limit"], page.Housekeeping.Select(r => r.Value));
            Assert.True(page.Housekeeping[^1].IsWarning);
            Assert.Equal(["reset pin; power-on", "not known", StatusTexts.No], page.Reset.Select(r => r.Value));
            string[] visible = Visible(rig);
            Assert.All(page.Housekeeping.Concat(page.Reset), r => Assert.True(visible.Contains(r.Name) && visible.Contains(r.Value), r.Name));
        }
    }

    [AvaloniaFact]
    public async Task A_firmware_without_housekeeping_says_so()
    {
        using var box = new ScriptedBox();
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Empty(page.Housekeeping);
            Assert.Contains(StatusTexts.NoHousekeeping, Visible(rig));
            Assert.Equal(BoxError.Describe(BoxError.UnknownCommand), page.ResetProblem);
        }
    }

    /// <summary>All other answers stay the same, so nothing but the page itself can bring up the question again.</summary>
    [AvaloniaFact]
    public async Task Reset_information_that_got_lost_is_asked_for_again()
    {
        // no answer until the test has looked, however late that is (#494)
        bool hasLooked = false;
        int answered = 0;
        using var box = new ScriptedBox
        {
            Answers = { [":46#"] = "R,C,0,0" },
            Swallows = c =>
            {
                if (c != ":46#") return false;
                if (!Volatile.Read(ref hasLooked)) return true;
                Interlocked.Increment(ref answered);
                return false;
            },
        };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Empty(page.Reset);
            Assert.Contains(StatusTexts.AsksAgain, Visible(rig));
            Volatile.Write(ref hasLooked, true);
            await Rig.Until(() => page.Reset.Count > 0, "the answer");
            Assert.Equal((1, ""), (Volatile.Read(ref answered), page.ResetProblem));
            Assert.True(rig.Shell.IsConnected);
        }
    }

    [AvaloniaFact]
    public async Task Answers_that_cannot_be_read_are_named_until_a_good_one_comes()
    {
        using var box = new ScriptedBox { Answers = { [":40#"] = "H,abc", [":46#"] = "R,xyz" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => page.HousekeepingProblem.EndsWith(": H,abc.") && page.ResetProblem.EndsWith(": R,xyz"), "both answers are named");
            Assert.Contains(page.HousekeepingProblem, Visible(rig));

            box.Answers[":40#"] = "H,412,3301,,,0,0,200,455,0,0,0";
            box.Answers[":46#"] = "R,C,0,0";
            await Rig.Until(() => page.Housekeeping.Count > 0 && page.Reset.Count > 0, "the good answers");
            Assert.Equal(("", ""), (page.HousekeepingProblem, page.ResetProblem));

        }
    }

    [AvaloniaFact]
    public async Task Values_from_before_an_answer_that_cannot_be_read_stay_and_are_marked_as_old()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,1,2", [":60#"] = "P,3,1,1500,2,0,1,10", [":40#"] = Housekeeping, [":46#"] = "R,C,0,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.DoesNotContain(Visible(rig), t => t.Contains("last values"));
            box.Answers[":40#"] = "H,abc";
            await Rig.Until(() => Visible(rig).Any(t => t.Contains("H,abc") && t.Contains("These are the last values, from ")), "the old temperatures are marked");
            Assert.Contains("41.2 °C", Visible(rig));
            Assert.Equal("", page.Message); // the rest is current

            box.Answers[":33#"] = "S,abc";
            await Rig.Until(() => Visible(rig).Any(t => t.Contains("S,abc") && t.Contains("These are the last values, from ")), "the old status is marked");
            Assert.Single(page.Faults);

            // an old state of the output is no reason for a fault of now
            Assert.Equal(StatusTexts.Explain(BoxFaults.PowerOutput2, PowerOutputState.Overcurrent), page.Faults[0].Explanation);
            box.Answers[":60#"] = "P,abc";
            await Rig.Until(() => page.Faults[0].Explanation == StatusTexts.Explain(BoxFaults.PowerOutput2, null), "the general reason");

            (box.Answers[":33#"], box.Answers[":40#"]) = ("S,1,0,1,0", Housekeeping);
            await Rig.Until(() => page.Message == "" && page.HousekeepingProblem == "" && page.Faults.Count == 0, "current again");
        }
    }

    [AvaloniaFact]
    public async Task Values_that_the_box_no_longer_gives_are_marked_as_old()
    {
        bool silent = false;
        using var box = new ScriptedBox { Answers = { [":40#"] = Housekeeping, [":46#"] = "R,C,0,0" }, Swallows = c => c == ":40#" && Volatile.Read(ref silent) };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal("", page.HousekeepingProblem);
            Volatile.Write(ref silent, true);
            await Rig.Until(() => Visible(rig).Any(t => t.StartsWith(StatusTexts.NoLongerAnswered) && t.Contains("These are the last values, from ")), "the mark");
            Assert.True(rig.Shell.IsConnected);
            Assert.Contains("41.2 °C", Visible(rig));
            Volatile.Write(ref silent, false);
            await Rig.Until(() => page.HousekeepingProblem == "", "current again");
        }
    }

    /// <summary>The session has identified again then, but that changes nothing that it tells.</summary>
    [AvaloniaFact]
    public async Task Reset_information_is_asked_for_again_after_the_box_had_forgotten_us()
    {
        using var box = new ScriptedBox { Answers = { [":46#"] = "ERR,16" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => page.ResetProblem == StatusTexts.AsksAgain, "the text");
            box.Answers[":46#"] = "R,14,6,0";
            await Rig.Until(() => page.Reset.Count > 0, "the answer");
            Assert.Equal("", page.ResetProblem);
        }
    }

    /// <summary>A restart behind a USB hub: the port stays, and all other answers are the same.</summary>
    [AvaloniaFact]
    public async Task A_restart_that_keeps_the_connection_brings_new_reset_information()
    {
        int forgets = 0;
        using var box = new ScriptedBox { Answers = { [":46#"] = "R,C,0,0" } };
        box.Forgets = c => c == ":33#" && Interlocked.Exchange(ref forgets, 0) == 1;
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            box.Answers[":46#"] = "R,14,6,0";
            Interlocked.Exchange(ref forgets, 1);
            await Rig.Until(() => page.Reset.Count > 0 && Row(page.Reset, StatusTexts.Cause).Value == "reset pin; software", "the new start");
        }
    }

    [AvaloniaFact]
    public async Task A_page_opened_after_the_loss_says_what_was_not_read()
    {
        using var box = new ScriptedBox { Swallows = c => c == ":40#" };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        box.Silent = true;
        await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
        rig.Shell.SelectedPage = rig.Shell.Pages.Single(p => p.Key == "status");
        var page = (StatusViewModel)rig.Shell.SelectedPage;
        Assert.True(page.HasValues);
        Assert.Equal((StatusTexts.NotRead, StatusTexts.NotRead), (page.HousekeepingProblem, page.ResetProblem));
        Assert.Equal(2, Visible(rig).Count(t => t == StatusTexts.NotRead));

        box.Answers[":46#"] = "R,C,0,0";
        box.Silent = false;
        await Rig.Until(() => page.Reset.Count > 0 && page.ResetProblem == "", "read after the reconnect");
    }

    [AvaloniaFact]
    public async Task Reset_information_from_before_a_restart_is_not_among_the_last_values()
    {
        int forgets = 0;
        using var box = new ScriptedBox { Answers = { [":46#"] = "R,C,0,0" } };
        box.Forgets = c =>
        {
            if (c != ":33#" || Interlocked.Exchange(ref forgets, 0) == 0) return false;
            (box.Answers[":33#"], box.Answers[":46#"]) = ("S,1,0,30,0", "R,24,6,1"); // so whoever sees safe mode has identified the box again (#500)
            return true;
        };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.NotEmpty(page.Reset);
            rig.Shell.SelectedPage = rig.Shell.Boxes;
            Interlocked.Exchange(ref forgets, 1);
            await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SafeMode), "the restart into safe mode");
            box.Silent = true;
            await Rig.Until(() => !rig.Shell.IsConnected, "the loss");

            rig.Shell.SelectedPage = page;
            Assert.True(page.IsSafeMode);
            Assert.Empty(page.Reset);
            Assert.Contains(StatusTexts.NotRead, Visible(rig));

            box.Silent = false;
            await Rig.Until(() => page.Reset.Count > 0, "read after the reconnect");
            Assert.Equal("reset pin; watchdog", Row(page.Reset, StatusTexts.Cause).Value);
            box.Silent = true;
            await Rig.Until(() => !rig.Shell.IsConnected, "the second loss");
            rig.Shell.SelectedPage = rig.Shell.Boxes;
            rig.Shell.SelectedPage = page;
            Assert.Equal("reset pin; watchdog", Row(page.Reset, StatusTexts.Cause).Value); // these do belong to it
        }
    }

    [AvaloniaFact]
    public async Task A_box_that_was_lost_before_it_told_its_status_is_waited_for()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,abc" } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "status"));
        await rig.UntilConnected();
        box.Silent = true;
        await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
        await Rig.Until(() => Visible(rig).Contains(StatusTexts.Waiting), "not told to connect to a box that is chosen already");
    }

    [AvaloniaFact]
    public async Task A_status_that_cannot_be_read_is_named()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,abc" } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "status"));
        await rig.UntilConnected();
        await Rig.Until(() => Visible(rig).Any(t => t.EndsWith(": S,abc.")), "the answer");
    }

    // ---------------------------------------------------------------- the connection

    [AvaloniaFact]
    public async Task Without_a_box_the_page_says_where_to_connect()
    {
        await using var rig = new Rig(new(Page: "status"));
        Assert.Contains(StatusTexts.NeedsABox, Visible(rig));
        Assert.DoesNotContain(StatusTexts.Waiting, Visible(rig));
        Assert.DoesNotContain(StatusTexts.NoFaults, Visible(rig)); // nobody knows
    }

    [AvaloniaFact]
    public async Task After_a_loss_the_last_values_are_marked_as_old_and_another_box_starts_empty()
    {
        using var other = new ScriptedBox { Answers = { [":46#"] = "R,24,6,1" } };
        var box = new ScriptedBox { Answers = { [":33#"] = "S,1,0,1,2", [":46#"] = "R,C,0,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal("", page.Message);
            box.Silent = true;
            await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
            await Rig.Until(() => page.Message != "", "the message");
            Assert.StartsWith("Connection lost. These are the last values, from ", page.Message);
            Assert.Contains(page.Message, Visible(rig));
            Assert.Single(page.Faults);

            box.Silent = false;
            await Rig.Until(() => page.Message == "", "the values are new again");

            rig.Link.Connect(BoxTarget.Simulator(other.Address));
            Assert.False(page.HasValues);
            Assert.Empty(page.Reset);
            await Rig.Until(() => page.HasValues && page.Reset.Count > 0, "the other box");
            Assert.Empty(page.Faults);
            Assert.Equal("reset pin; watchdog", Row(page.Reset, StatusTexts.Cause).Value);
        }

        box.Dispose();
    }

    [AvaloniaFact]
    public async Task Values_that_did_not_change_are_not_drawn_again()
    {
        using var box = new ScriptedBox { Answers = { [":40#"] = "H,412,3301,,,0,0,200,455,0,0,0" } };
        (Rig rig, StatusViewModel page) = await Open(box.Address);
        await using (rig)
        {
            (IReadOnlyList<StatusRow> flags, IReadOnlyList<StatusRow> before) = (page.Flags, page.Housekeeping);
            box.Answers[":40#"] = "H,413,3301,,,0,0,200,455,0,0,0";
            await Rig.Until(() => page.Housekeeping != before, "the new temperature");
            Assert.Same(flags, page.Flags);
        }
    }

    [AvaloniaFact]
    public async Task The_page_asks_the_box_nothing_while_it_is_not_open()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        await rig.Link.ExecuteAsync(":25#");
        Assert.DoesNotContain(":46#", box.Received);
        rig.Shell.SelectedPage = rig.Shell.Pages.Single(p => p.Key == "status");
        await Rig.Until(() => box.Received.Contains(":46#"), "the question");
    }

    [DrawingFact]
    public async Task The_red_theme_draws_no_green_or_blue()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,2,13,3FF,7", [":40#"] = "H,412,3301,,,120,2,200,455,0,120,0", [":46#"] = "R,24,6,1" } };
        (Rig rig, _) = await Open(box.Address);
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

    // ---------------------------------------------------------------- the firmware in the simulator

    /// <summary>
    /// All flags and faults that the simulator can produce today, with the damaged memory below. It always has a crystal,
    /// never starts in safe mode, and its firmware does not have the other functions yet.
    /// </summary>
    [SimulatorWindowFact]
    public async Task Flags_and_faults_of_the_simulator_come_and_go()
    {
        using var simulator = new Protocol.Tests.Simulator();
        (Rig rig, StatusViewModel page) = await Open(simulator.Address);
        await using (rig)
        {
            Assert.Equal(StatusTexts.Yes, Row(page.Flags, BoxFlags.PowerPresent).Value);
            Assert.Empty(page.Faults);
            Assert.Equal("reset pin; power-on", Row(page.Reset, StatusTexts.Cause).Value);

            // only USB
            simulator.Tell("12v 0");
            await Rig.Until(() => Row(page.Flags, BoxFlags.PowerPresent).Value == StatusTexts.No, "no 12 V");
            Assert.Contains(StatusTexts.NoPower(false), Visible(rig));
            simulator.Tell("12v 12000");
            await Rig.Until(() => IsSet(BoxFlags.PowerPresent), "12 V again");

            // a load that is too high, and short circuits
            Assert.True((await rig.Link.ExecuteAsync(":61,2,1#")).IsDone);
            Assert.True((await rig.Link.ExecuteAsync(":61,3,1#")).IsDone);
            simulator.Tell("load 2 5000");
            simulator.Tell("short 1");
            simulator.Tell("short 3");
            await Rig.Until(() => page.Faults.Count == 3 && Reason(BoxFaults.PowerOutput2) == Expected(BoxFaults.PowerOutput2, PowerOutputState.Overcurrent) &&
                Reason(BoxFaults.PowerOutput1) == Expected(BoxFaults.PowerOutput1, PowerOutputState.SwitchFault) &&
                Reason(BoxFaults.PowerOutput3) == Expected(BoxFaults.PowerOutput3, PowerOutputState.SwitchFault), "three faults with their reasons");
            Assert.Contains(BoxText.Describe(BoxFaults.PowerOutput2)[0], Visible(rig));
            simulator.Tell("load 2 100");
            Assert.True((await rig.Link.ExecuteAsync(":62,2#")).IsDone);
            await Rig.Until(() => page.Faults.Count == 2, "a cleared fault");

            // a Rig Profile that is loaded and then changed
            string crc = (await rig.Link.ExecuteAsync(":57#")).Answer.Split(',')[3];
            Assert.True((await rig.Link.ExecuteAsync(":54,Rig,1#")).IsDone);
            Assert.True((await rig.Link.ExecuteAsync(":55," + crc + "#")).IsDone);
            Assert.True((await rig.Link.ExecuteAsync(":52,po.2.retry,1#")).IsDone);
            await Rig.Until(() => IsSet(BoxFlags.ProfileChanged) && IsSet(BoxFlags.SettingsNotSaved), "the changed profile");
            Assert.True((await rig.Link.ExecuteAsync(":23#")).IsDone);
            await Rig.Until(() => !IsSet(BoxFlags.SettingsNotSaved), "saved");

            // a restart
            Assert.True((await rig.Link.ExecuteAsync(":22#")).IsDone);
            await Rig.Until(() => page.Reset.Count > 0 && Row(page.Reset, StatusTexts.Cause).Value == "reset pin; software", "the new reset information");
            Assert.Equal("loop: commands", Row(page.Reset, StatusTexts.StoppedIn).Value);
        }

        bool IsSet(BoxFlags flag) => Row(page.Flags, flag).Value == StatusTexts.Yes;
        string? Reason(BoxFaults fault) => page.Faults.FirstOrDefault(f => f.Name == BoxText.Describe(fault)[0])?.Explanation;
        static string? Expected(BoxFaults fault, PowerOutputState state) => StatusTexts.Explain(fault, state);
    }

    [SimulatorWindowFact]
    public async Task A_damaged_settings_memory_of_the_simulator_is_shown()
    {
        using var folder = new Folder();
        string file = Path.Combine(folder.Path, "eeprom.bin");
        File.WriteAllBytes(file, new byte[32768]); // a blank one is full of FF
        using var simulator = new Protocol.Tests.Simulator("--port 0 --eeprom \"" + file + "\"");
        (Rig rig, StatusViewModel page) = await Open(simulator.Address);
        await using (rig)
        {
            Assert.Equal((StatusTexts.Yes, true), (Row(page.Flags, BoxFlags.EepromFault).Value, Row(page.Flags, BoxFlags.EepromFault).IsBad));
            Assert.Contains(StatusTexts.Explain(BoxFlags.EepromFault, false)!, Visible(rig));
        }
    }
}
