// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Input;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

public class ConsoleTests
{
    private static async Task<(Rig Rig, ConsoleViewModel Page)> Open(string address, Func<BoxTarget, IBoxSession>? open = null)
    {
        var rig = new Rig(new(BoxTarget.Simulator(address)), open: open);
        await rig.UntilConnected();
        return (rig, Show(rig));
    }

    private static ConsoleViewModel Show(Rig rig)
    {
        rig.Shell.IsAdvanced = true;
        rig.Shell.SelectedPage = rig.Shell.Pages.Single(p => p.Key == "console");
        rig.Window.UpdateLayout();
        return (ConsoleViewModel)rig.Shell.SelectedPage;
    }

    private static T Named<T>(Rig rig, string name)
        where T : Control
    {
        rig.Window.UpdateLayout();
        return rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
    }

    private static void Press(Rig rig, PhysicalKey key) => rig.Window.KeyPressQwerty(key, RawInputModifiers.None);

    /// <summary>Types with the keyboard and presses Enter.</summary>
    private static void Enter(Rig rig, string text)
    {
        Named<TextBox>(rig, "InputBox").Focus();
        rig.Window.KeyTextInput(text);
        Press(rig, PhysicalKey.Enter);
    }

    private static async Task<string[]> Decoded(Rig rig, ConsoleViewModel page, string text)
    {
        string command = ConsoleViewModel.Complete(text);
        TrafficLine? before = page.Selected;
        Enter(rig, text);
        await Rig.Until(() => page.Selected != before && page.Selected?.Command == command, "the answer to " + command);
        return [.. page.Selected!.Fields.Select(f => f.Name + "=" + f.Value)];
    }

    // ---------------------------------------------------------------- the page

    [AvaloniaFact]
    public async Task Only_Advanced_shows_the_console_and_that_is_remembered()
    {
        using var folder = new Folder();
        await using (var rig = new Rig(new(Page: "console"), folder.Path))
        {
            Assert.DoesNotContain(rig.Shell.Pages, p => p.Key == "console");
            Assert.Equal((Texts.PageNeedsAdvanced(Texts.ConsolePage), true), (rig.Shell.Notice, rig.Shell.IsNoticeBad));
            rig.Click(Named<CheckBox>(rig, "AdvancedBox"));
            Show(rig);
            rig.Click(Named<CheckBox>(rig, "AdvancedBox"));
            Assert.Same(rig.Shell.Boxes, rig.Shell.SelectedPage);
            Assert.DoesNotContain(rig.Shell.Pages, p => p.Key == "console");
            rig.Click(Named<CheckBox>(rig, "AdvancedBox"));
        }

        await using (var rig = new Rig(new(Page: "console"), folder.Path)) Assert.Equal("console", rig.Shell.SelectedPage.Key);
    }

    [AvaloniaFact]
    public async Task A_click_on_Advanced_works_also_while_its_tooltip_is_open()
    {
        await using var rig = new Rig();
        CheckBox advanced = Named<CheckBox>(rig, "AdvancedBox"); // at the bottom edge: the tooltip has no room below the mouse
        rig.Window.MouseMove(advanced.TranslatePoint(new(advanced.Bounds.Width / 2, advanced.Bounds.Height / 2), rig.Window)!.Value);
        await Rig.Until(() => ToolTip.GetIsOpen(advanced), "the tooltip");
        rig.Click(advanced);
        Assert.True(rig.Shell.IsAdvanced);
    }

    [AvaloniaFact]
    public async Task A_command_is_sent_with_Enter_and_its_answer_is_decoded()
    {
        using var box = new ScriptedBox { Answers = { [":63#"] = "I,1,13050,4120,", [":61,2,1#"] = "ERR,19" } };
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Assert.Equal(["State=on", "Voltage=13050 mV", "Current=4120 mA", "Current at the last overcurrent=none"], await Decoded(rig, page, "63"));
            Assert.Equal((":63#", "I,1,13050,4120,#", "Input"), (page.Selected!.Command, page.Selected.Answer, page.Selected.Title));
            rig.Window.UpdateLayout();
            Assert.Contains(Named<ItemsControl>(rig, "FieldList").GetVisualDescendants().OfType<TextBlock>(), t => t.IsEffectivelyVisible && t.Text == "13050 mV");
            Assert.Equal("", page.Input);
            Assert.StartsWith(":63# I,1,13050,4120,# State: on", page.Selected.ToString()); // what a screen reader says

            Assert.Equal(["Error 19=" + BoxError.Describe(19)], await Decoded(rig, page, ":61,2,1#"));
            Assert.True(page.Selected.IsBad);
            Assert.Single(box.Received, ":61,2,1#");
        }
    }

    [AvaloniaFact]
    public async Task What_is_not_a_command_is_not_sent_and_stays_to_be_corrected()
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Enter(rig, "status");
            Assert.Equal(("status", Channel.WhyNotACommand("status")), (page.Input, page.Problem));
            page.Input = "   ";
            Press(rig, PhysicalKey.Enter);
            Assert.DoesNotContain(box.Received, c => c.Contains("status") || c == ":#");
        }
    }

    [AvaloniaFact]
    public async Task Without_a_box_the_console_says_so()
    {
        await using var rig = new Rig();
        ConsoleViewModel page = Show(rig);
        Enter(rig, "33");
        await Rig.Until(() => page.Problem != "", "the reason");
        Assert.Contains(Texts.NoBoxChosen, page.Problem);
        Enter(rig, "22"); // nothing to confirm
        await Rig.Until(() => page.Problem.StartsWith(":22#"), "the reason");
        Assert.Equal("", page.Question);
    }

    [AvaloniaFact]
    public async Task The_hint_names_the_command_that_is_typed()
    {
        await using var rig = new Rig();
        ConsoleViewModel page = Show(rig);
        Assert.Equal(Texts.ConsoleHint, page.Hint);
        page.Input = "61";
        Assert.Contains("Switch a Power Output", page.Hint);
        Assert.Contains("n,0/1[,F]", page.Hint);
        page.Input = ":61,2,1";
        Assert.Contains("Switch a Power Output", page.Hint);
        page.Input = "99";
        Assert.Equal(Texts.ConsoleHint, page.Hint);
    }

    [AvaloniaFact]
    public async Task The_arrow_keys_bring_back_earlier_commands()
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Decoded(rig, page, "33");
            await Decoded(rig, page, "33"); // twice the same is one entry
            await Decoded(rig, page, "25");
            Named<TextBox>(rig, "InputBox").Focus();
            rig.Window.KeyTextInput("6");
            string Up() { Press(rig, PhysicalKey.ArrowUp); return page.Input; }
            string Down() { Press(rig, PhysicalKey.ArrowDown); return page.Input; }
            Assert.Equal([":25#", ":33#", ":33#", ":25#", "6", "6"], [Up(), Up(), Up(), Down(), Down(), Down()]);
            Assert.Equal(":25#", Up());
            Assert.Equal(4, Named<TextBox>(rig, "InputBox").CaretIndex);
        }
    }

    // ---------------------------------------------------------------- traffic

    [AvaloniaFact]
    public async Task All_traffic_is_there_and_polling_only_when_asked_for()
    {
        using var box = new ScriptedBox { Answers = { [":30#"] = "OK" } };
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            rig.Click(Texts.StopAll); // another part of the app
            await Rig.Until(() => page.Lines.Any(l => l.Command == ":30#"), "the stop");
            Assert.Contains(page.Lines, l => l.Command == ":32#"); // before the page was opened
            Assert.DoesNotContain(page.Lines, l => l.Command == ":33#");
            Assert.All(page.Lines, l => Assert.True(TimeOnly.TryParseExact(l.Time, "HH:mm:ss.fff", out _), l.Time));

            page.Selected = page.Lines.Single(l => l.Command == ":30#");
            rig.Click(Named<CheckBox>(rig, "PollingBox"));
            Assert.Contains(page.Lines, l => l.Command == ":33#");
            Assert.Equal(":30#", page.Selected?.Command);
            int polls = page.Lines.Count(l => l.IsPolling);
            await Rig.Until(() => page.Lines.Count(l => l.IsPolling) > polls, "more polling");

            rig.Click(Named<CheckBox>(rig, "PollingBox"));
            Assert.DoesNotContain(page.Lines, l => l.Command == ":33#");
            await Decoded(rig, page, "33"); // the same command, but from the user
            Assert.Contains(page.Lines, l => l.Command == ":33#");
        }
    }

    [AvaloniaFact]
    public async Task The_list_ends_somewhere_and_stays_at_its_newest_line()
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            for (int i = 0; i < ConsoleViewModel.MaxLines + 20; i++) await rig.Link.ExecuteAsync(":25#");
            await rig.Link.ExecuteAsync(":57#");
            await Rig.Until(() => page.Lines.LastOrDefault()?.Command == ":57#", "the last line");
            Assert.Equal(ConsoleViewModel.MaxLines, page.Lines.Count);

            var list = Named<ListBox>(rig, "TrafficList");
            await Rig.Until(() => list.ContainerFromIndex(page.Lines.Count - 1) is { } last && last.IsEffectivelyVisible, "the last line in the window");

            var scroll = list.GetVisualDescendants().OfType<ScrollViewer>().Single();
            scroll.Offset = new(0, 200); // the user reads further up
            rig.Window.UpdateLayout();
            await rig.Link.ExecuteAsync(":57#");
            await Rig.Until(() => page.Lines.Count(l => l.Command == ":57#") == 2, "one more line");
            rig.Window.UpdateLayout();
            Assert.InRange(scroll.Offset.Y, 100, 300);

            rig.Shell.SelectedPage = rig.Shell.Boxes;
            Show(rig);
            var again = Named<ListBox>(rig, "TrafficList");
            await Rig.Until(() => again.ContainerFromIndex(page.Lines.Count - 1) is { } last && last.IsEffectivelyVisible, "the last line after coming back");
        }
    }

    [AvaloniaFact]
    public async Task A_command_without_an_answer_is_marked()
    {
        // everything else is answered: if a poll found the box silent first, the command would not even be sent (#494)
        using var box = new ScriptedBox { Swallows = c => c == ":61,2,1#" };
        // the usual 1 s for an answer can be too short for the others on a busy PC
        (Rig rig, ConsoleViewModel page) = await Open(box.Address, target => Protocol.Tests.Waiting.Session(target.Key, commandMs: 5000));
        await using (rig)
        {
            Enter(rig, "61,2,1");
            await Rig.Until(() => page.Problem != "", "the reason");
            Assert.Contains("may or may not", page.Problem);
            Assert.Equal((":61,2,1#", Texts.NoAnswer, true), (page.Selected?.Command, page.Selected?.Answer, page.Selected?.IsBad));
            Assert.True(box.Received.Count(c => c == ":61,2,1#") == 1, "sent again (HS-07)");
        }
    }

    // ---------------------------------------------------------------- risky commands

    [AvaloniaTheory]
    [InlineData("22", ":22#", CommandRisk.Reboot)]
    [InlineData("31", ":31#", CommandRisk.Bootloader)]
    [InlineData(":61,1,0,F#", ":61,1,0,F#", CommandRisk.ForcedOff)]
    public async Task Risky_commands_ask_first(string text, string command, CommandRisk risk)
    {
        using var box = new ScriptedBox { Answers = { [command] = "OK" } };
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Enter(rig, text);
            Assert.Equal((command, Texts.Risk(risk)), (page.Pending, page.Question));
            rig.Window.UpdateLayout();
            Press(rig, PhysicalKey.Enter); // once too often: that is Cancel
            Assert.Equal("", page.Question);

            Enter(rig, text);
            Press(rig, PhysicalKey.Escape);
            Assert.Equal("", page.Question);

            Enter(rig, text);
            rig.Shell.SelectedPage = rig.Shell.Boxes;
            Assert.Equal("", page.Question);
            Show(rig);
            await rig.Link.ExecuteAsync(":57#"); // by now a command sent before would have arrived
            Assert.DoesNotContain(command, box.Received);

            Enter(rig, text);
            rig.Click(Texts.SendAnyway);
            await Rig.Until(() => page.Selected?.Command == command, "the answer");
            Assert.Single(box.Received, command);
            Assert.Equal("", page.Question);
        }
    }

    [AvaloniaFact]
    public async Task A_question_can_be_read_in_the_smallest_window_and_the_list_stays_at_its_end()
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            for (int i = 0; i < 60; i++) await rig.Link.ExecuteAsync(":25#");
            await Decoded(rig, page, "57");
            var list = Named<ListBox>(rig, "TrafficList");
            Task AtEnd(string when) => Rig.Until(() =>
            {
                rig.Window.UpdateLayout();
                return list.Scroll is { } s && s.Offset.Y + s.Viewport.Height >= s.Extent.Height - 2 && s.Offset.Y > 0;
            }, "the end of the list " + when);
            await AtEnd("at first");

            (rig.Window.Width, rig.Window.Height) = (rig.Window.MinWidth, rig.Window.MinHeight);
            await AtEnd("in a small window");
            Enter(rig, ":61,1,0,F#");
            rig.Window.UpdateLayout();
            var question = Named<Border>(rig, "QuestionPanel");
            double top = question.TranslatePoint(new(0, 0), rig.Window)!.Value.Y;
            foreach (Border other in rig.Window.GetVisualDescendants().OfType<Border>().Where(b => b.Classes.Contains("detail") && b.IsEffectivelyVisible))
                Assert.True(other.TranslatePoint(new(0, other.Bounds.Height), rig.Window)!.Value.Y <= top, "the answer covers the question");
            Assert.True(list.TranslatePoint(new(0, list.Bounds.Height), rig.Window)!.Value.Y <= top, "the list covers the question");
            Assert.True(question.TranslatePoint(new(0, question.Bounds.Height), rig.Window)!.Value.Y <= rig.Window.Height, "the question is cut off");
            await AtEnd("above the question");
        }
    }

    [AvaloniaTheory]
    [InlineData(PhysicalKey.Escape)]
    [InlineData(PhysicalKey.Enter)] // on Cancel
    public async Task After_a_question_the_user_can_type_on(PhysicalKey key)
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Enter(rig, "22");
            rig.Window.UpdateLayout();
            Press(rig, key);
            Assert.Equal("", page.Question);
            await Rig.Until(() => Named<TextBox>(rig, "InputBox").IsFocused, "the focus in the field");
            rig.Window.KeyTextInput("57"); // without a click
            Press(rig, PhysicalKey.Enter);
            await Rig.Until(() => page.Selected?.Command == ":57#", "the answer");
        }
    }

    [AvaloniaFact]
    public async Task A_message_about_a_missing_box_goes_when_the_box_is_back()
    {
        using var box = new ScriptedBox { Silent = true };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        ConsoleViewModel page = Show(rig);
        Enter(rig, "33");
        await Rig.Until(() => page.Problem != "", "the reason");
        box.Silent = false;
        await rig.UntilConnected();
        await Rig.Until(() => page.Problem == "", "no old message");
    }

    [AvaloniaFact]
    public async Task A_question_does_not_outlive_its_box()
    {
        using var box = new ScriptedBox();
        using var other = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            Enter(rig, "22");
            Assert.NotEqual("", page.Question);
            rig.Link.Connect(BoxTarget.Simulator(other.Address));
            Assert.Equal("", page.Question);
        }
    }

    [AvaloniaFact]
    public async Task A_new_box_name_from_the_console_is_shown()
    {
        using var box = new ScriptedBox { Answers = { [":52,box.name,Roof#"] = "OK" } };
        (Rig rig, _) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name");
            box.Answers[":51,box.name#"] = "Roof";
            Enter(rig, "52,box.name,Roof");
            await Rig.Until(() => rig.Shell.BoxName == "Roof", "the new name");
        }
    }

    [DrawingFact]
    public async Task The_red_theme_draws_the_console_without_green_or_blue()
    {
        using var box = new ScriptedBox();
        (Rig rig, ConsoleViewModel page) = await Open(box.Address);
        await using (rig)
        {
            rig.Shell.Theme = Theme.Red;
            page.ShowPolling = true;
            await Decoded(rig, page, "33");
            Enter(rig, "22");
            (byte red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            Assert.InRange(red, 200, 255); // something was drawn
            Assert.InRange(other, 0, 0x60);
        }
    }

    // ---------------------------------------------------------------- the real firmware

    /// <summary>All commands of the protocol, in the simulator. Those the firmware does not have yet are refused with a text.</summary>
    [SimulatorWindowFact]
    public async Task Every_command_can_be_sent_to_the_firmware()
    {
        using var simulator = new Protocol.Tests.Simulator();
        (Rig rig, ConsoleViewModel page) = await Open(simulator.Address);
        await using (rig)
        {
            foreach (CommandInfo command in CommandInfo.All.Where(c => c.Number is not (22 or 31)))
            {
                string text = ":" + command.Number + command.Number switch
                {
                    41 or 62 or 67 or 70 or 73 or 75 or 76 => ",1",
                    51 => ",po.2.name",
                    52 => ",po.2.name,Camera",
                    53 => ",0",
                    54 => ",Test rig,1",
                    55 => ",00000000",
                    61 or 71 or 72 or 74 => ",2,1",
                    66 => ",1,1,20",
                    81 or 83 or 84 or 85 => ",0",
                    _ => "",
                } + "#";
                string[] fields = await Decoded(rig, page, text);
                Assert.NotEmpty(fields);
                Assert.DoesNotContain(fields, f => f.Contains("unknown (") || f.StartsWith("Answer=") && !f.StartsWith("Answer=accepted") || f.StartsWith("Field "));
                bool has = page.Selected!.Answer != "ERR,10#";
                Assert.True(has || command.Number is not (30 or 32 or 33 or 46 or 50 or 51 or 53 or 57 or 60 or 61 or 70 or 71 or 72 or 73 or 74), text + " is refused");
            }

            // the box is away for a moment only, so look for what stays: it was identified again (#500)
            BoxIdentity before = rig.Link.Snapshot!.Identity!;
            Enter(rig, "22");
            rig.Click(Texts.SendAnyway);
            await Rig.Until(() => rig.Link.Snapshot is { IsConnected: true, Identity: { } now } && !ReferenceEquals(now, before), "the box after the restart");
        }
    }
}
