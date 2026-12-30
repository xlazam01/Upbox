// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Diagnostics;
using System.Windows.Input;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;
using Avalonia.VisualTree;
using UpBox.Protocol;
using Path = Avalonia.Controls.Shapes.Path;

namespace UpBox.ControlApp.Tests;

/// <summary>The page with the 12 V input and the Power Outputs (#378).</summary>
public class PowerTests
{
    private const string Shared = " Another program, for example NINA, is connected to the box too.";
    private const string HostQuestion = "Switch off the Host Output? The computer on it loses power at once, without shutting down. If that is the computer with this app, the app ends too. " +
        "To switch the output on again you then need another computer, or you disconnect 12 V and USB from the box and connect them again.";
    private const string ProtectedQuestion = "Switch off Camera (O1)? It is protected. What is connected to it loses power at once. " +
        "If the USB hub between this computer and the box is powered by it, the connection to the box is lost, and the app cannot switch it on again.";
    private const string ReleaseText = "Remove the cause first. Release switches the input on again. Outputs and dew heaters return to how they were. " +
        "What you had switched off, or what you switch off here before, stays off. An output with a fault stays off too, unless its retry switches it on again. " +
        "If the current is still too high, the box switches off again after about 2 s.";
    private const string NoPowerQuestion = "Switch off Camera (O1)? It has no 12 V now. It then stays off when 12 V is back.";
    private const string OvercurrentText = "Switched off by too much current, an overload or a short circuit. Remove the cause, then clear the fault. The output stays off after that.";
    private const string SwitchFaultText = "Switched off by a short circuit, or because its switch was too hot. Remove the cause, then clear the fault. The output stays off after that.";

    private static async Task<(Rig Rig, PowerViewModel Page)> Open(string address, Func<BoxTarget, IBoxSession>? open = null, int outputs = 3)
    {
        var rig = new Rig(new(BoxTarget.Simulator(address), "power"), open: open);
        await rig.UntilConnected();
        var page = Assert.IsType<PowerViewModel>(rig.Shell.SelectedPage);
        await Rig.Until(() => page.Outputs.Count == outputs && page.HasInput, "the values");
        page.Clock = () => rig.Link.Snapshot?.Get(Polls.PowerOutputs)?.Time ?? DateTimeOffset.UtcNow; // no reading gets old because this PC is busy
        return (rig, page);
    }

    /// <summary>With the settings, so that no button moves any more.</summary>
    private static async Task<(Rig Rig, PowerViewModel Page)> Open(PowerBox box, bool isThroughDriver = false) =>
        await Open(box, isThroughDriver ? new FakeDriver(box.Address) : null);

    private static async Task<(Rig Rig, PowerViewModel Page)> Open(PowerBox box, FakeDriver? driver)
    {
        (Rig rig, PowerViewModel page) = await Open(box.Address, driver == null ? null : driver.Open);
        await Rig.Until(() => new[] { "po.1", "po.2", "po.3" }.All(o => new[] { ".name", ".protect", ".retry" }.All(s => rig.Link.Settings.Last(o + s) != null)) &&
            rig.Link.Settings.Last("in.trip_ma") != null, "the settings");
        return (rig, page);
    }

    private static string[] Visible(Rig rig)
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<TextBlock>().Where(t => t.IsEffectivelyVisible && !string.IsNullOrEmpty(t.Text)).Select(t => t.Text!)];
    }

    private static Button[] ButtonsOf(Rig rig, PowerOutputViewModel output)
    {
        rig.Window.UpdateLayout();
        return [.. rig.Window.GetVisualDescendants().OfType<Button>().Where(b => b.IsEffectivelyVisible && b.DataContext == output)];
    }

    private static Button ButtonOf(Rig rig, PowerOutputViewModel output, string text) => ButtonsOf(rig, output).Single(b => b.Content as string == text);

    private static void Click(Rig rig, PowerOutputViewModel output, string text)
    {
        Button button = ButtonOf(rig, output, text);
        Assert.True(button.IsEffectivelyEnabled, text + " is disabled");
        button.BringIntoView();
        DrawUntil(() => IsHit(rig, button));
        Assert.True(IsHit(rig, button), text + " is behind something");
        int clicks = 0;
        void Count(object? s, RoutedEventArgs e) => clicks++;
        button.Click += Count;
        rig.Click(button);
        button.Click -= Count;
        Assert.True(clicks == 1, text + " did not get the click");
    }

    /// <summary>The mouse finds what was drawn last.</summary>
    private static void DrawUntil(Func<bool> condition)
    {
        for (int n = 0; n < 50 && !condition(); n++)
        {
            Dispatcher.UIThread.RunJobs();
            AvaloniaHeadlessPlatform.ForceRenderTimerTick();
        }
    }

    /// <summary>Whether the command was not possible at some moment of the action: the answer can be there before the action ends.</summary>
    private static bool IsPausedBy(ICommand command, Action action)
    {
        bool isPaused = false;
        void Look(object? s, EventArgs e) => isPaused |= !command.CanExecute(null);
        command.CanExecuteChanged += Look;
        action();
        command.CanExecuteChanged -= Look;
        return isPaused;
    }

    private static bool IsHit(Rig rig, Button button)
    {
        rig.Window.UpdateLayout();
        return button.TranslatePoint(new(button.Bounds.Width / 2, button.Bounds.Height / 2), rig.Window) is { } middle &&
            rig.Window.InputHitTest(middle) is Visual hit && (hit == button || button.IsVisualAncestorOf(hit));
    }

    private static DateTimeOffset TimeOf(Rig rig) => rig.Link.Snapshot!.Get(Polls.PowerOutputs)!.Time;

    private static async Task NextReadings(Rig rig, int count)
    {
        for (int n = 0; n < count; n++)
        {
            DateTimeOffset last = TimeOf(rig);
            await Rig.Until(() => TimeOf(rig) != last, "the next reading");
        }
    }

    // ---------------------------------------------------------------- what the page shows

    [AvaloniaFact]
    public async Task All_values_are_shown_with_their_names_and_units()
    {
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            Assert.Equal(["boxes", "power", "dew"], rig.Shell.Pages.Take(3).Select(p => p.Key));
            Assert.Equal(("on", "12.08 V", "2.50 A", "30.2 W"), (page.InputState, page.Voltage, page.Current, page.Power));
            Assert.Equal("Warning above 11.00 A. Off above 11.50 A for 2 s.", page.Limits);
            Assert.Equal(("", "", "", "", "", ""), (page.Message, page.InputProblem, page.OutputsProblem, page.LastLatch, page.ReleaseHint, page.ReleaseProblem));
            Assert.Equal(["H on the box, Power Output 1 (Host Output)", "Camera", "O2 on the box, Power Output 3"], page.Outputs.Select(o => o.Name));
            Assert.Equal(["H on the box, Power Output 1 (Host Output)", "O1 on the box, Power Output 2", "O2 on the box, Power Output 3"], page.Outputs.Select(o => o.Place));
            Assert.Equal([false, true, false], page.Outputs.Select(o => o.IsNamed));
            Assert.Equal([true, true, false], page.Outputs.Select(o => o.IsOn));
            Assert.Equal([false, false, true], page.Outputs.Select(o => o.IsOff));
            Assert.Equal([true, false, false], page.Outputs.Select(o => o.IsProtected));
            Assert.Equal(["1.25 A", "1.25 A", "0.00 A"], page.Outputs.Select(o => o.Current));
            Assert.All(page.Outputs, o => Assert.Equal(("", "", "", "", ""), (o.Note, o.Fault, o.Retry, o.Question, o.Problem)));

            string[] visible = Visible(rig);
            Assert.All(new[] { page.InputState, page.Voltage, page.Current, page.Power, page.Limits, "Camera", "O1 on the box, Power Output 2" }, t => Assert.Contains(t, visible));
            Assert.Single(visible, t => t == "O2 on the box, Power Output 3"); // without a name of the user it is there once
            Assert.Single(visible, t => t == PowerTexts.Protected);
            Assert.Single(rig.Window.GetVisualDescendants().OfType<Path>(), p => p.IsEffectivelyVisible && p.DataContext == page.Outputs[0]);
            Assert.All(page.Outputs, o => Assert.Equal([PowerTexts.On, PowerTexts.Off], ButtonsOf(rig, o).Select(b => b.Content)));
            Assert.Contains("chosen", ButtonOf(rig, page.Outputs[1], PowerTexts.On).Classes);
            Assert.DoesNotContain("chosen", ButtonOf(rig, page.Outputs[1], PowerTexts.Off).Classes);
        }
    }

    [AvaloniaTheory]
    [InlineData("I,1,12080,2500,", "S,1,0,1,0", "on", "12.08 V", "2.50 A", "30.2 W", "", "")]
    [InlineData("I,1,12080,2500,11620", "S,1,0,1,0", "on", "12.08 V", "2.50 A", "30.2 W", "", "Last switched off by too much current at 11.62 A.")]
    [InlineData("I,0,0,0,", "S,1,0,0,0", "No 12 V. Check the supply and its cable. If the voltage is far too high, the box also disconnects itself and shows 0 V.",
        "0.00 V", "0.00 A", "0.0 W", "", "")]
    [InlineData("I,2,12100,0,11620", "S,1,0,0,2000", "Switched off by too much current, at 11.62 A.", "12.10 V", "0.00 A", "0.0 W", ReleaseText, "")]
    [InlineData("I,2,12100,,", "S,1,0,0,2000", "Switched off by too much current.", "12.10 V", "not measured", "not measured", ReleaseText, "")]
    [InlineData("I,3,9500,0,", "S,1,0,0,0",
        "Switched off because of the voltage. It comes on again by itself, at the latest when the voltage has been between 10.8 and 14.0 V for 5 s.", "9.50 V", "0.00 A", "0.0 W", "", "")]
    [InlineData("I,,,,", "S,1,0,30,0", "In safe mode the box does not measure its input.", "not measured", "not measured", "not measured", "", "")]
    [InlineData("I,2,,,11620", "S,1,0,30,2000", "Switched off by too much current, at 11.62 A.", "not measured", "not measured", "not measured",
        "In safe mode the input cannot be released. Restart the box first, then release it.", "")]
    [InlineData("I,7,12000,1000,,new", "S,1,0,1,0", "unknown (7)", "12.00 V", "1.00 A", "12.0 W", "", "")]
    public async Task Each_state_of_the_input_is_told(string input, string status, string state, string voltage, string current, string power, string release, string last)
    {
        using var box = new PowerBox();
        (box.Answers[":63#"], box.Answers[":33#"]) = (input, status);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => (page.InputState, page.ReleaseHint) == (state, release), state);
            Assert.Equal((voltage, current, power, last), (page.Voltage, page.Current, page.Power, page.LastLatch));
            string[] visible = Visible(rig);
            Assert.All(new[] { state, voltage, current, power, release, last }.Where(t => t != ""), t => Assert.Contains(t, visible));
            Assert.Equal(release == ReleaseText, page.ReleaseCommand.CanExecute(null));
            Assert.Equal(release == ReleaseText, rig.Window.GetVisualDescendants().OfType<Button>().Single(b => b.Name == "ReleaseButton").IsEffectivelyVisible);
            Assert.Equal(status == "S,1,0,30,0" || status == "S,1,0,30,2000", page.Limits == ""); // no limit without a measurement
        }
    }

    /// <summary>The limits are settings: they can be unread, and can change while the page is open.</summary>
    [AvaloniaFact]
    public async Task The_limits_follow_the_settings_and_the_warning_of_the_box()
    {
        using var box = new PowerBox();
        box.Answers.TryRemove(":51,in.trip_ma#", out _);
        (Rig rig, PowerViewModel page) = await Open(box.Address);
        await using (rig)
        {
            await Rig.Until(() => rig.Link.Settings.Refusal("in.trip_ma") != null, "no such setting");
            Assert.Equal("", page.Limits);
            box.Answers[":51,in.trip_ma#"] = "11500";
            rig.Link.Settings.ReadAgain();
            await Rig.Until(() => page.Limits == "Warning above 11.00 A. Off above 11.50 A for 2 s.", "the limits");
            box.Warn(true);
            await Rig.Until(() => page.IsAboveWarning, "the warning");
            Assert.Equal("Above the warning level of 11.00 A. Above 11.50 A for 2 s the box switches its input off.", page.Limits);
            box.Answers[":51,in.warn_ma#"] = "9000";
            rig.Link.Settings.ReadAgain();
            await Rig.Until(() => page.Limits == "Above the warning level of 9.00 A. Above 11.50 A for 2 s the box switches its input off.", "the new limit");
            box.Latch(11620);
            await Rig.Until(() => page.ReleaseHint != "", "the latch");
            Assert.Equal((false, "Warning above 9.00 A. Off above 11.50 A for 2 s."), (page.IsAboveWarning, page.Limits));
        }
    }

    [AvaloniaTheory]
    [InlineData("P,3,1,500,2,0,0,0", "S,1,0,1,2", "1", OvercurrentText, PowerTexts.Retries, "")]
    [InlineData("P,3,1,500,2,0,0,0", "S,1,0,1,2", "0", OvercurrentText, "", "")]
    [InlineData("P,3,1,500,3,0,0,0", "S,1,0,1,2", "1", SwitchFaultText, "", "")] // never tried again
    [InlineData("P,3,1,500,2,0,0,0", "S,1,0,30,2", "1", OvercurrentText, "", "")] // safe mode ends the retries
    [InlineData("P,3,4,,4,,4,", "S,1,0,0,2", "1", "Switched off by a fault. The box tells the reason only with 12 V.", "", "No 12 V.")]
    [InlineData("P,3,4,,4,,4,", "S,1,0,0,0", "1", "", "", "No 12 V.")]
    [InlineData("P,3,1,500,1,0,0,0", "S,1,0,1,2", "1", "", "", "")] // two answers of different age: with 12 V the state counts
    [InlineData("P,3,1,500,7,0,0,0", "S,1,0,1,0", "1", "", "", "unknown (7)")]
    public async Task Each_state_of_an_output_is_told(string outputs, string status, string retry, string fault, string retries, string note)
    {
        using var box = new PowerBox();
        (box.Answers[":60#"], box.Answers[":33#"], box.Answers[":51,po.2.retry#"]) = (outputs, status, retry);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => (camera.Fault, camera.Retry, camera.Note) == (fault, retries, note), "the texts");
            string[] visible = Visible(rig);
            Assert.All(new[] { fault, retries, note }.Where(t => t != ""), t => Assert.Contains(t, visible));
            Assert.Equal(fault != "", camera.ClearCommand.CanExecute(null));
            Assert.Equal(fault != "", ButtonsOf(rig, camera).Any(b => b.Content as string == PowerTexts.ClearFault));
            Assert.Equal(fault == "" && note != "No 12 V.", camera.SwitchOnCommand.CanExecute(null));
            Assert.Equal(fault == "", camera.SwitchOffCommand.CanExecute(null));
            if (note != "") Assert.False(camera.IsOn || camera.IsOff); // the box does not tell
        }
    }

    /// <summary>In safe mode the box still shows its Host Output as on while the latched input has cut it off.</summary>
    [AvaloniaFact]
    public async Task With_a_latched_input_in_safe_mode_the_Host_Output_has_no_12_V()
    {
        using var box = new PowerBox();
        (box.Answers[":60#"], box.Answers[":33#"], box.Answers[":63#"]) = ("P,3,1,0,4,,4,", "S,1,0,30,2000", "I,2,,,11620");
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => page.Outputs.All(o => o is { Note: "No 12 V.", IsOn: false, IsOff: false }), "no 12 V");
            Assert.All(page.Outputs, o => Assert.False(o.SwitchOnCommand.CanExecute(null)));
        }
    }

    [AvaloniaFact]
    public async Task A_firmware_without_these_functions_says_so()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "power"));
        await rig.UntilConnected();
        var page = (PowerViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => (page.InputProblem, page.OutputsProblem) == ("This firmware does not report its input.", BoxError.Describe(BoxError.UnknownCommand)), "the texts");
        Assert.Empty(page.Outputs);
        Assert.False(page.HasInput);
        box.Answers[":60#"] = "P,3,1,500,1,500,0,0";
    }

    [AvaloniaFact]
    public async Task The_outputs_work_with_a_firmware_that_does_not_report_its_input()
    {
        using var box = new PowerBox();
        box.Box.Forgets = _ => false;
        box.Answers.TryRemove(":63#", out _);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "power"));
        await rig.UntilConnected();
        var page = (PowerViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.Outputs.Count == 3 && page.Outputs[1].IsNamed && page.InputProblem == PowerTexts.InputNotInFirmware, "the page");
        Assert.True(page.Outputs[1].SwitchOffCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task An_output_of_the_Extension_Module_has_no_printed_name()
    {
        using var box = new PowerBox();
        box.Answers[":60#"] = "P,4,1,500,1,500,0,0,1,700";
        (box.Answers[":51,po.4.name#"], box.Answers[":51,po.4.protect#"], box.Answers[":51,po.4.retry#"]) = ("", "1", "0");
        (Rig rig, PowerViewModel page) = await Open(box.Address, outputs: 4);
        await using (rig)
        {
            PowerOutputViewModel output = page.Outputs[3];
            await Rig.Until(() => output.IsProtected && page.Limits != "", "the settings");
            Assert.Equal(("Power Output 4 (Extension Module)", false, "0.70 A"), (output.Name, output.IsNamed, output.Current));
            Click(rig, output, PowerTexts.Off);
            Assert.StartsWith("Switch off Power Output 4? It is protected. ", output.Question);
            box.Answers[":51,po.4.name#"] = "Mount";
            rig.Link.Settings.ReadAgain();
            await Rig.Until(() => output.Question.StartsWith("Switch off Mount (Power Output 4)? "), "its name");
        }
    }

    [AvaloniaFact]
    public async Task Without_a_box_the_page_says_where_to_connect()
    {
        await using var rig = new Rig(new(Page: "power"));
        var page = (PowerViewModel)rig.Shell.SelectedPage;
        Assert.Equal(("The values come from the box. Connect to it on the page Boxes.", false), (page.Message, page.HasValues));
        Assert.Contains(page.Message, Visible(rig));
        Assert.DoesNotContain(PowerTexts.InputSection, Visible(rig));
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task When_the_box_is_gone_the_last_values_stay_with_their_time_and_nothing_can_be_switched(bool isThroughDriver)
    {
        using var box = new PowerBox();
        box.Trip(2, PowerOutputState.SwitchFault);
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            await Rig.Until(() => page.Outputs[1].IsLatched, "the fault");
            box.Box.Silent = true;
            await Rig.Until(() => page.Message != "", "the loss");
            Assert.Matches(@" These are the last values, from [0-9]{2}:[0-9]{2}:[0-9]{2}\.$", page.Message);
            Assert.Equal(("on", "12.08 V", SwitchFaultText, true), (page.InputState, page.Voltage, page.Outputs[1].Fault, page.Outputs[0].IsOn));
            Assert.All(page.Outputs, o => Assert.False(o.SwitchOnCommand.CanExecute(null) || o.SwitchOffCommand.CanExecute(null) || o.ClearCommand.CanExecute(null)));
        }
    }

    // ---------------------------------------------------------------- switching

    [AvaloniaTheory]
    [InlineData(false, false)]
    [InlineData(true, false)]
    [InlineData(true, true)] // also beside another program: at once
    public async Task On_and_Off_work_at_once(bool isThroughDriver, bool isShared)
    {
        using var box = new PowerBox();
        FakeDriver? driver = isThroughDriver ? new(box.Address) : null;
        using FakeDriver.Device? nina = isShared ? driver!.Connect() : null;
        (Rig rig, PowerViewModel page) = await Open(box, driver);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1], other = page.Outputs[2];
            Click(rig, camera, PowerTexts.Off);
            Assert.Equal(("", true), (camera.Question, camera.IsOff));
            Click(rig, other, PowerTexts.On);
            Assert.Equal(("", true), (other.Question, other.IsOn));
            await Rig.Until(() => camera.Current == "0.00 A" && other.Current == "1.25 A", "the box reports it");
            Assert.True(camera.IsOff && other.IsOn && page.Outputs[0].IsOn);
            Assert.Equal([":61,2,0#", ":61,3,1#"], box.Changes);
            Click(rig, camera, PowerTexts.On);
            await Rig.Until(() => camera.Current == "1.25 A", "on again");
            Assert.Equal([":61,2,0#", ":61,3,1#", ":61,2,1#"], box.Changes);
        }
    }

    /// <summary>The limits come between press and release and move all buttons. The user has pressed this one, and nothing else tells that a click was lost.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_button_that_moves_while_it_is_pressed_does_not_lose_the_click(bool isLetGoElsewhere)
    {
        using var box = new PowerBox();
        box.Answers.TryRemove(":51,in.trip_ma#", out _);
        (Rig rig, PowerViewModel page) = await Open(box.Address);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.Name == "Camera" && rig.Link.Settings.Refusal("in.trip_ma") != null, "the settings");
            Button button = ButtonOf(rig, camera, PowerTexts.Off);
            DrawUntil(() => IsHit(rig, button));
            Assert.True(IsHit(rig, button), "Off is behind something");
            Point Middle() => button.TranslatePoint(new(button.Bounds.Width / 2, button.Bounds.Height / 2), rig.Window)!.Value;
            Point pressed = Middle();
            rig.Window.MouseDown(pressed, MouseButton.Left);
            Assert.True(button.IsPressed);
            box.Answers[":51,in.trip_ma#"] = "11500";
            rig.Link.Settings.ReadAgain();
            await Rig.Until(() => page.Limits != "", "the limits");
            rig.Window.UpdateLayout();
            Assert.True(Middle().Y - pressed.Y > button.Bounds.Height / 2, "the mouse is still over the button");
            DrawUntil(() => IsHit(rig, button)); // at its new place
            Assert.True(IsHit(rig, button), "Off was not drawn at its new place");
            Point end = isLetGoElsewhere ? pressed + new Vector(0, -60) : pressed;
            rig.Window.MouseMove(end);
            rig.Window.MouseUp(end, MouseButton.Left);
            if (!isLetGoElsewhere) await Rig.Until(() => camera is { IsOff: true, Current: "0.00 A" }, "off");
            await NextReadings(rig, 2);
            Assert.Equal(isLetGoElsewhere ? [] : new[] { ":61,2,0#" }, box.Changes);
        }
    }

    /// <summary>Nothing is sent then, and the page shows why in the same moment.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task If_the_reading_has_become_old_Off_does_nothing_and_the_reason_is_there(bool isAsking)
    {
        using var box = new PowerBox();
        box.Protect(2, isAsking);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            if (isAsking) Click(rig, camera, PowerTexts.Off);
            Assert.Equal((isAsking, ""), (camera.IsAsking, page.OutputsProblem));
            string text = isAsking ? PowerTexts.SwitchOff : PowerTexts.Off;
            ButtonOf(rig, camera, text).Click += (_, _) => page.Clock = () => DateTimeOffset.UtcNow.AddSeconds(60); // the page finds out with the command, not before
            Click(rig, camera, text);
            Assert.StartsWith(StatusTexts.NoLongerAnswered, page.OutputsProblem);
            Assert.Contains(page.OutputsProblem, Visible(rig));
            Assert.Equal((false, true, false), (camera.IsAsking, camera.IsOn, camera.SwitchOffCommand.CanExecute(null)));
            await NextReadings(rig, 2);
            Assert.Empty(box.Changes);
        }
    }

    [AvaloniaTheory]
    [InlineData("host", false, HostQuestion)]
    [InlineData("host", true, HostQuestion + Shared)]
    [InlineData("host without protection", false, HostQuestion)]
    [InlineData("camera", false, ProtectedQuestion)]
    [InlineData("camera", true, ProtectedQuestion + Shared)]
    [InlineData("camera in safe mode", false, "Switch off Camera (O1)? In safe mode the box does not know which outputs you have protected. What is connected to it loses power at once. " +
        "If the USB hub between this computer and the box is powered by it, the connection to the box is lost, and the app cannot switch it on again.")]
    [InlineData("host in safe mode", false, HostQuestion)]
    [InlineData("camera without 12 V", true, NoPowerQuestion)]
    [InlineData("host without 12 V", true, "Switch off the Host Output? It has no 12 V now. It then stays off when 12 V is back.")]
    [InlineData("without a name", false, "Switch off Power Output 3 (O2)? It is protected. What is connected to it loses power at once. " +
        "If the USB hub between this computer and the box is powered by it, the connection to the box is lost, and the app cannot switch it on again.")]
    public async Task A_protected_output_asks_first(string which, bool isShared, string question)
    {
        using var box = new PowerBox();
        int number = which.StartsWith("host") ? 1 : which.StartsWith("camera") ? 2 : 3;
        box.Switch(3, true);
        box.Protect(number, !which.EndsWith("without protection"));
        if (which.EndsWith("safe mode")) box.Restart(intoSafeMode: true);
        if (which.EndsWith("without 12 V")) box.SetPower(false);
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device? nina = isShared ? driver.Connect() : null;
        (Rig rig, PowerViewModel page) = await Open(box, isShared ? driver : null);
        await using (rig)
        {
            PowerOutputViewModel output = page.Outputs[number - 1];
            await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.Status) != null && output.SwitchOffCommand.CanExecute(null), "the state");
            Click(rig, output, PowerTexts.Off);
            Assert.Equal(question, output.Question);
            Assert.Contains(question, Visible(rig));
            Assert.All(page.Outputs, o => Assert.Equal(o == output, o.IsAsking));
            Click(rig, output, Texts.Cancel);
            Assert.False(output.IsAsking);
            await NextReadings(rig, 2);
            Assert.Empty(box.Changes);

            Click(rig, output, PowerTexts.Off);
            Click(rig, output, PowerTexts.Off); // asks only once, and does not answer itself
            Assert.Equal(question, output.Question);
            Click(rig, output, PowerTexts.SwitchOff);
            Assert.False(output.IsAsking);
            await Rig.Until(() => !box.IsOn(number), "off");
            await NextReadings(rig, 3);
            Assert.Equal([":61," + number + ",0,F#"], box.Changes);
            Assert.Equal("", output.Problem);
        }
    }

    [AvaloniaFact]
    public async Task Escape_answers_the_question_with_Cancel()
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            Click(rig, page.Outputs[1], PowerTexts.Off);
            Assert.True(page.Outputs[1].IsAsking);
            rig.Window.KeyPressQwerty(PhysicalKey.Escape, RawInputModifiers.None);
            Assert.False(page.Outputs[1].IsAsking);
            await NextReadings(rig, 2);
            Assert.Empty(box.Changes);
        }
    }

    [AvaloniaFact]
    public async Task A_protected_output_that_is_off_is_not_asked_about()
    {
        using var box = new PowerBox();
        box.Protect(3, true);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            Click(rig, page.Outputs[2], PowerTexts.Off);
            Assert.False(page.Outputs[2].IsAsking);
            Click(rig, page.Outputs[2], PowerTexts.On); // no question for this
            await Rig.Until(() => page.Outputs[2].Current == "1.25 A", "on");
            Assert.Equal([":61,3,1#"], box.Changes);
        }
    }

    /// <summary>Not read yet, or protected by another program since.</summary>
    [AvaloniaTheory]
    [InlineData(false, false)]
    [InlineData(false, true)]
    [InlineData(true, false)]
    [InlineData(true, true)]
    public async Task If_the_box_says_that_the_output_is_protected_the_question_comes_then(bool isThroughDriver, bool isUnread)
    {
        using var box = new PowerBox();
        if (isUnread)
        {
            box.Protect(2, true);
            box.Answers.TryRemove(":51,po.2.protect#", out _); // refused, not silent: after a missed answer the question would end
        }

        (Rig rig, PowerViewModel page) = await Open(box.Address, isThroughDriver ? new FakeDriver(box.Address).Open : null);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.Name == "Camera" && page.Limits != "" && camera.SwitchOffCommand.CanExecute(null) &&
                (isUnread ? rig.Link.Settings.Refusal("po.2.protect") != null : rig.Link.Settings.Last("po.2.protect") == "0"), "the settings");
            if (!isUnread) box.Protect(2, true);
            Assert.False(camera.IsProtected);
            Click(rig, camera, PowerTexts.Off);
            await Rig.Until(() => camera.IsAsking || camera.Problem != "", "the refusal");
            Assert.Equal((ProtectedQuestion, "", true), (camera.Question, camera.Problem, camera.IsOn));
            Assert.Equal([":61,2,0#"], box.Changes);
            if (!isUnread) await NextReadings(rig, 2); // the old setting does not end it
            Assert.True(camera.IsAsking);
            Click(rig, camera, PowerTexts.SwitchOff);
            await Rig.Until(() => camera is { IsOff: true, Current: "0.00 A" }, "off");
            Assert.Equal([":61,2,0#", ":61,2,0,F#"], box.Changes);
        }
    }

    [AvaloniaFact]
    public async Task Without_12_V_Off_is_kept_by_the_box_and_the_card_says_so()
    {
        using var box = new PowerBox();
        box.SetPower(false);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.Note == "No 12 V.", "no 12 V");
            Assert.False(camera.IsOn || camera.IsOff || camera.SwitchOnCommand.CanExecute(null));
            Click(rig, camera, PowerTexts.Off); // not protected
            await Rig.Until(() => camera.Note == "No 12 V. It stays off when 12 V is back.", "the note");
            await NextReadings(rig, 2);
            Assert.False(camera.IsOn || camera.IsOff);
            Assert.Equal("No 12 V.", page.Outputs[2].Note);
            box.SetPower(true);
            await Rig.Until(() => camera is { Note: "", IsOff: true }, "12 V is back");
            box.SetPower(false);
            await Rig.Until(() => camera.Note != "", "no 12 V");
            Assert.Equal("No 12 V.", camera.Note);
        }
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task After_a_restart_nobody_knows_whether_it_stays_off(bool isThroughDriver)
    {
        using var box = new PowerBox();
        box.SetPower(false);
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            Click(rig, page.Outputs[1], PowerTexts.Off);
            await Rig.Until(() => page.Outputs[1].Note.Contains("stays off"), "the note");
            box.Restart();
            await Rig.Until(() => page.Outputs[1].Note == "No 12 V.", "the restart");
        }
    }

    [AvaloniaTheory]
    [InlineData(2)]
    [InlineData(3)]
    public async Task A_fault_is_cleared_without_a_question_and_the_output_stays_off(int state)
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        box.Trip(2, (PowerOutputState)state);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.IsLatched, "the fault");
            Assert.True(IsPausedBy(camera.ClearCommand, () => Click(rig, camera, PowerTexts.ClearFault))); // while it is on its way
            await Rig.Until(() => !camera.IsLatched, "cleared");
            Assert.True(camera.IsOff && camera.SwitchOnCommand.CanExecute(null) && !box.IsOn(2));
            Assert.Equal([":62,2#"], box.Changes);
        }
    }

    [AvaloniaFact]
    public async Task A_fault_can_be_cleared_without_12_V()
    {
        using var box = new PowerBox();
        box.Trip(2, PowerOutputState.Overcurrent);
        box.SetPower(false);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.Fault == PowerTexts.HiddenFault, "the fault");
            Click(rig, camera, PowerTexts.ClearFault);
            await Rig.Until(() => !camera.IsLatched, "cleared");
            Assert.Equal([":62,2#"], box.Changes);
        }
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Release_switches_the_input_on_again(bool isThroughDriver)
    {
        using var box = new PowerBox();
        box.Latch(11620);
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            await Rig.Until(() => page.ReleaseCommand.CanExecute(null), "the latch");
            Assert.All(page.Outputs, o => Assert.Equal("No 12 V.", o.Note));
            Assert.True(IsPausedBy(page.ReleaseCommand, () => rig.Click(PowerTexts.Release))); // while it is on its way
            await Rig.Until(() => page.InputState == "on", "on");
            await Rig.Until(() => page.Outputs[1].IsOn, "the outputs are back");
            Assert.Equal((PowerTexts.LastLatch(11620), "", ""), (page.LastLatch, page.ReleaseHint, page.ReleaseProblem));
            Assert.Equal([":64#"], box.Changes);
        }
    }

    [AvaloniaTheory]
    [InlineData("ERR,7", "Not released. The box needs a measured voltage between 10.0 and 15.5 V. Check the 12 V supply.")]
    [InlineData("ERR,19", "Not available now. Check the 12 V supply, the Extension Module, and whether the box is in safe mode.")]
    [InlineData("", "may or may not have been carried out")]
    public async Task A_release_that_failed_says_why_until_the_latch_is_over(string answer, string problem)
    {
        using var box = new PowerBox();
        box.Latch(11620);
        Func<string, bool> before = box.Box.Swallows;
        box.Box.Swallows = c => c == ":64#" ? answer == "" : before(c);
        box.Answers[":64#"] = answer;
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => page.ReleaseCommand.CanExecute(null), "the latch");
            rig.Click(PowerTexts.Release);
            await Rig.Until(() => page.ReleaseProblem != "", "the reason");
            Assert.Contains(problem, page.ReleaseProblem);
            await Rig.Until(() => page.ReleaseCommand.CanExecute(null), "it can be tried again");
            Assert.Equal([":64#"], box.Changes); // not repeated
            box.SetPower(false);
            box.SetPower(true);
            await Rig.Until(() => page.InputState == "on", "no latch");
            Assert.Equal("", page.ReleaseProblem);
        }
    }

    [AvaloniaFact]
    public async Task An_On_that_is_refused_says_why_until_it_is_no_longer_so()
    {
        using var box = new PowerBox();
        Func<string, bool> before = box.Box.Swallows;
        box.Box.Swallows = c =>
        {
            if (c == ":61,3,1#") box.SetPower(false); // the page cannot know it yet
            return before(c);
        };
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel output = page.Outputs[2];
            Click(rig, output, PowerTexts.On);
            await Rig.Until(() => output is { Note: "No 12 V." } && output.Problem == BoxError.Describe(BoxError.NotAvailable), "the reason");
            Assert.False(output.IsOn);
            box.SetPower(true);
            await Rig.Until(() => output is { Problem: "", IsOff: true }, "12 V is back");
            Assert.False(box.IsOn(3)); // and not repeated
        }
    }

    // ---------------------------------------------------------------- a fault is there within 2 s

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_short_shows_its_cause_within_two_seconds(bool isThroughDriver)
    {
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            var times = new List<long>();
            for (int n = 0; n < 5; n++)
            {
                await Task.Delay(n * 170); // at another moment of the second
                var waited = Stopwatch.StartNew();
                box.Trip(2, PowerOutputState.SwitchFault);
                await Rig.Until(() => camera.Fault == SwitchFaultText, "the cause");
                times.Add(waited.ElapsedMilliseconds);
                Click(rig, camera, PowerTexts.ClearFault);
                await Rig.Until(() => !camera.IsLatched, "cleared");
                Click(rig, camera, PowerTexts.On);
                await Rig.Until(() => camera.Current == "1.25 A", "on");
            }

            Assert.True(times.Order().ElementAt(2) < 2000, string.Join(", ", times) + " ms"); // not the longest one: this PC can be busy
        }
    }

    // ---------------------------------------------------------------- what happens while a question is open

    [AvaloniaTheory]
    [InlineData("power", false, "")]
    [InlineData("power", true, "")]
    [InlineData("fault", false, "")]
    [InlineData("fault", true, "")]
    [InlineData("off by another program", false, "")]
    [InlineData("off by another program", true, "")]
    [InlineData("latch", false, "")]
    [InlineData("latch", true, "")]
    [InlineData("restart", false, PowerTexts.Dropped)]
    [InlineData("restart", true, PowerTexts.Dropped)]
    [InlineData("restart into safe mode", false, PowerTexts.Dropped)]
    [InlineData("missed answer", false, PowerTexts.Dropped)]
    [InlineData("unplugged", false, "")]
    [InlineData("unplugged", true, "")]
    [InlineData("disconnected", false, "")]
    [InlineData("another page", false, "")]
    [InlineData("no longer protected", false, "")]
    public async Task The_question_ends_when_it_is_no_longer_true(string what, bool isThroughDriver, string problem)
    {
        bool isMissed = false;
        using var box = new PowerBox();
        box.Protect(2, true);
        box.IsMute = c => c == ":60#" && Interlocked.Exchange(ref isMissed, false);
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            Click(rig, camera, PowerTexts.Off);
            await NextReadings(rig, 2);
            Assert.Equal(ProtectedQuestion, camera.Question); // nothing happened: it stays
            switch (what)
            {
                case "power": box.SetPower(false); break;
                case "fault": box.Trip(2, PowerOutputState.Overcurrent); break;
                case "off by another program": box.Switch(2, false); break;
                case "latch": box.Latch(11620); break;
                case "restart": box.Restart(); break;
                case "restart into safe mode": box.Restart(intoSafeMode: true); break;
                case "missed answer": Volatile.Write(ref isMissed, true); break;
                case "unplugged": box.Box.Silent = true; break;
                case "disconnected": _ = rig.Link.Disconnect(); break;
                case "another page": rig.Shell.SelectedPage = rig.Shell.Pages[0]; break;
                case "no longer protected":
                    box.Protect(2, false);
                    rig.Link.Settings.ReadAgain();
                    break;
            }

            await Rig.Until(() => !camera.IsAsking, "no question");
            Assert.Equal(problem, camera.Problem);
            Assert.Empty(box.Changes);
            if (what == "another page")
            {
                rig.Shell.SelectedPage = page;
                await NextReadings(rig, 1);
                Assert.False(camera.IsAsking);
            }
        }
    }

    [AvaloniaFact]
    public async Task Another_program_that_connects_or_goes_changes_the_question_and_does_not_end_it()
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        var driver = new FakeDriver(box.Address);
        (Rig rig, PowerViewModel page) = await Open(box, driver);
        await using (rig)
        {
            Click(rig, page.Outputs[1], PowerTexts.Off);
            Assert.Equal(ProtectedQuestion, page.Outputs[1].Question);
            using (driver.Connect()) await Rig.Until(() => page.Outputs[1].Question == ProtectedQuestion + Shared, "the sentence");
            await Rig.Until(() => page.Outputs[1].Question == ProtectedQuestion, "without it");
        }
    }

    // ---------------------------------------------------------------- late answers, and what happens meanwhile

    [AvaloniaTheory]
    [InlineData(0, false)]
    [InlineData(100, false)]
    [InlineData(400, false)]
    [InlineData(0, true)]
    [InlineData(100, true)]
    [InlineData(400, true)]
    public async Task The_last_click_wins_and_its_button_stays_marked(int delay, bool isThroughDriver)
    {
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            box.Box.Delays = _ => delay;
            foreach (bool[] clicks in new bool[][] { [false], [true], [false, true, false], [true, false, true] })
            {
                int before = box.Changes.Length;
                foreach (bool on in clicks) Click(rig, camera, on ? PowerTexts.On : PowerTexts.Off);
                var marks = new ConcurrentQueue<bool>();
                void Mark(object? s, System.ComponentModel.PropertyChangedEventArgs e) => marks.Enqueue(camera.IsOn);
                camera.PropertyChanged += Mark;
                bool last = clicks[^1];
                await Rig.Until(() => camera.Current == (last ? "1.25 A" : "0.00 A") && box.Changes.Length == before + clicks.Length, "the box reports it");
                await NextReadings(rig, 3);
                camera.PropertyChanged -= Mark;
                Assert.All(marks, m => Assert.Equal(last, m)); // it never jumped back
                Assert.Equal((last, !last, "", last), (camera.IsOn, camera.IsOff, camera.Problem, box.IsOn(2)));
                Assert.Equal(clicks.Select(on => PowerCommands.Switch(2, on)), box.Changes.Skip(before));
            }
        }
    }

    /// <summary>
    /// With slow answers a reading gets old while the box is there. That is no news about the output. The box and the
    /// readings are only told here: from a real one a newer reading can come at any time, and that one does count.
    /// </summary>
    [AvaloniaFact]
    public async Task An_old_reading_does_not_take_the_click_back()
    {
        using var session = new HeldSession();
        var connection = new BoxConnection(_ => session, new Log(null));
        connection.Connect(BoxTarget.Simulator("tcp://127.0.0.1:1"));
        var camera = new PowerOutputViewModel(connection, 2, () => { });
        DateTimeOffset before = DateTimeOffset.UtcNow.AddSeconds(-6);
        void Show(PowerOutputState state, DateTimeOffset time, bool isConnected, bool isCurrent) => camera.Show(new(state, 0), time, new("Camera", false, false),
            new(isConnected, isCurrent, false, false, false, time, false, null));
        void IsStillOff()
        {
            Show(PowerOutputState.On, before, isConnected: true, isCurrent: false);
            Assert.True(camera.IsOff);
            Assert.False(camera.SwitchOnCommand.CanExecute(null));
            Show(PowerOutputState.On, before, isConnected: true, isCurrent: true); // and it does not jump back when the values are current again
            Assert.True(camera.IsOff);
        }

        Show(PowerOutputState.On, before, isConnected: true, isCurrent: true);
        Assert.True(camera.IsOn);
        Task command = camera.SwitchOffCommand.ExecuteAsync(null);
        Assert.Equal([":61,2,0#"], session.Commands);
        IsStillOff(); // on its way
        session.Answer.SetResult(new(CommandOutcome.Done, "OK", 0, ""));
        await command;
        IsStillOff(); // carried out, and no reading since then
        Show(PowerOutputState.On, before, isConnected: false, isCurrent: false);
        Assert.True(camera.IsOn); // the last values, with their time
        Show(PowerOutputState.Off, DateTimeOffset.UtcNow.AddMinutes(1), isConnected: true, isCurrent: true);
        Assert.True(camera.IsOff);
        Assert.Equal([":61,2,0#"], session.Commands);
    }

    /// <summary>A box that answers when the test says so.</summary>
    private sealed class HeldSession : IBoxSession
    {
        public TaskCompletionSource<CommandResult> Answer { get; } = new();

        public List<string> Commands { get; } = [];

        public event Action<BoxSnapshot>? Changed { add { } remove { } }

        public event Action<Traffic>? Exchanged { add { } remove { } }

        public event Action? SettingsChangedElsewhere { add { } remove { } }

        public BoxSettings Settings => throw new NotSupportedException();

        public BoxSnapshot Snapshot { get; } = new(ConnectionState.Disconnected, null, null, null, BoxSnapshot.NoReadings);

        public void Add(Poll poll)
        {
        }

        public void Connect()
        {
        }

        public void Disconnect()
        {
        }

        public void Dispose()
        {
        }

        public Task<CommandResult> ExecuteAsync(string command)
        {
            Commands.Add(command);
            return Answer.Task;
        }

        public Task<SettingResult> SetSettingAsync(string key, string value) => throw new NotSupportedException();

        public Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known) => throw new NotSupportedException();
    }

    /// <summary>The event comes with the command, before the box takes it.</summary>
    [AvaloniaTheory]
    [InlineData("power", false)]
    [InlineData("power", true)]
    [InlineData("fault", false)]
    [InlineData("fault", true)]
    [InlineData("latch", false)]
    [InlineData("restart", false)]
    [InlineData("restart", true)]
    [InlineData("protected", false)]
    [InlineData("protected", true)]
    [InlineData("unplugged", false)]
    [InlineData("unplugged", true)]
    [InlineData("no answer", false)]
    [InlineData("on by another program", true)]
    public async Task What_happens_while_Off_is_on_its_way_is_shown_in_the_end(string what, bool isThroughDriver)
    {
        using var box = new PowerBox();
        int comes = 1;
        Func<string, bool> before = box.Box.Swallows;
        box.Box.HangsUp = c => c == ":61,2,0#" && what == "unplugged" && Interlocked.Exchange(ref comes, 0) == 1;
        box.Box.Swallows = c =>
        {
            if (c != ":61,2,0#" || what == "unplugged" || Interlocked.Exchange(ref comes, 0) == 0) return before(c);
            if (what == "power") box.SetPower(false);
            if (what == "fault") box.Trip(2, PowerOutputState.Overcurrent);
            if (what == "latch") box.Latch(11620);
            if (what == "protected") box.Protect(2, true);
            if (what == "restart") box.Restart();
            bool isMute = before(c);
            if (what == "on by another program") box.Switch(2, true);
            return isMute || what == "no answer";
        };
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            await Rig.Until(() => camera.SwitchOffCommand.CanExecute(null), "the state");
            Click(rig, camera, PowerTexts.Off);
            await Rig.Until(() => Volatile.Read(ref comes) == 0, "the event");
            switch (what)
            {
                case "power" or "latch":
                    await Rig.Until(() => camera.Note.StartsWith("No 12 V.") && !camera.IsOff, "no 12 V");
                    break;
                case "fault":
                    await Rig.Until(() => camera.IsLatched, "the fault");
                    Assert.False(camera.IsAsking);
                    break;
                case "protected":
                    await Rig.Until(() => camera.IsAsking && camera.IsOn, "the question");
                    break;
                case "restart":
                    await Rig.Until(() => camera is { IsOn: true, IsOff: false } && camera.Problem == BoxError.Describe(BoxError.NotIdentified), "not carried out");
                    break;
                case "unplugged":
                    await Rig.Until(() => camera.Problem.Contains("may or may not have been carried out"), "nobody knows");
                    await Rig.Until(() => camera.IsOn && camera.SwitchOffCommand.CanExecute(null), "the truth");
                    break;
                case "no answer":
                    await Rig.Until(() => camera.Problem.Contains("may or may not have been carried out") && camera is { IsOff: true, Current: "0.00 A" }, "the truth");
                    break;
                default:
                    await Rig.Until(() => camera.IsOn, "the truth");
                    break;
            }

            await NextReadings(rig, 3);
            Assert.Equal([":61,2,0#"], box.Changes); // never repeated
            Assert.Equal(what is not ("power" or "latch" or "fault" or "no answer"), box.IsOn(2));
        }
    }

    /// <summary>The event comes with the answer to the question, before the box takes it: the page cannot know of it yet.</summary>
    [AvaloniaTheory]
    [InlineData("power")]
    [InlineData("fault")]
    [InlineData("on its way")]
    public async Task An_answer_that_is_late_does_what_it_says(string what)
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        Func<string, bool> before = box.Box.Swallows;
        box.Box.Swallows = c =>
        {
            if (c == ":61,2,0,F#" && what == "power") box.SetPower(false);
            if (c == ":61,2,0,F#" && what == "fault") box.Trip(2, PowerOutputState.Overcurrent);
            return before(c);
        };
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            PowerOutputViewModel camera = page.Outputs[1];
            Click(rig, camera, PowerTexts.Off);
            if (what == "on its way") box.Box.Delays = _ => 400;
            Click(rig, camera, PowerTexts.SwitchOff);
            await Rig.Until(() => box.Changes.Length == 1, "the command");
            await NextReadings(rig, 2);
            Assert.Equal([":61,2,0,F#"], box.Changes);
            Assert.False(camera.IsAsking || camera.IsOn || box.IsOn(2));
            Assert.Equal(what == "fault", camera.IsLatched);
            Assert.Equal(what == "power" ? "No 12 V." : "", camera.Note); // whether it had 12 V when the box took it is not known
        }
    }

    [AvaloniaFact]
    public async Task A_refusal_that_comes_after_the_page_was_left_asks_nothing_later()
    {
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            box.Protect(2, true);
            box.Box.Delays = c => c == ":61,2,0#" ? 400 : 0;
            Click(rig, page.Outputs[1], PowerTexts.Off);
            rig.Shell.SelectedPage = rig.Shell.Pages[0];
            await NextReadings(rig, 2);
            rig.Shell.SelectedPage = page;
            await NextReadings(rig, 1);
            Assert.False(page.Outputs[1].IsAsking);
            Assert.True(page.Outputs[1].IsOn);
        }
    }

    // ---------------------------------------------------------------- everything in random order

    public static IEnumerable<object[]> Orders() =>
        from seed in Enumerable.Range(1, 4)
        from way in new[] { false, true }
        select new object[] { seed, way };

    /// <summary>
    /// Clicks, events in the box and another program in random order, with late answers. The rule: a command leaves only
    /// for a click, once; where a question is due the click sends nothing, and only its answer forces an output off.
    /// </summary>
    [AvaloniaTheory]
    [MemberData(nameof(Orders))]
    public async Task In_any_order_nothing_is_switched_without_a_click_or_a_question(int seed, bool isThroughDriver)
    {
        var random = new Random(seed);
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            var wanted = new List<string>(); // what the clicks may send, in order
            var steps = new List<string>();
            string wrong = "";
            void Check()
            {
                if (wrong != "" || page.Outputs.Count != 3) return;
                BoxSnapshot now;
                do
                {
                    now = rig.Link.Snapshot!;
                    page.Opened(); // shows the snapshot, which the thread of the session can have changed since
                }
                while (now != rig.Link.Snapshot);
                if (now.Get(Polls.PowerOutputs)?.Value == null || page.Outputs.Count != 3) return;
                foreach ((PowerOutputViewModel o, int i) in page.Outputs.Select((o, i) => (o, i)))
                {
                    PowerOutputState state = now.Get(Polls.PowerOutputs)!.Value!.Outputs[i].State;
                    if (o.IsAsking && !now.IsConnected) wrong = "a question without a connection";
                    if (o.IsAsking && o.IsLatched) wrong = "a question about an output with a fault";
                    if (o.Question.Contains("no 12 V") && state != PowerOutputState.NotAvailable) wrong = "no 12 V in state " + state;
                    if (o.Question.Contains("loses power at once") && state == PowerOutputState.NotAvailable) wrong = "loses power in state " + state;
                    if (o.Question.Contains("safe mode") != (o.IsAsking && i > 0 && state != PowerOutputState.NotAvailable &&
                        now.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SafeMode))) wrong = "safe mode in " + o.Question;
                    if (o.IsLatched && !o.Fault.StartsWith("Switched off by a fault.") && BoxText.DescribeFault(state) == null) wrong = "a fault in state " + state;
                    if (wrong != "") wrong += " at output " + (i + 1);
                }
            }

            rig.Link.Changed += Check;
            for (int step = 0; step < 100; step++)
            {
                int n = random.Next(1, 4);
                PowerOutputViewModel output = page.Outputs[n - 1];
                string did = "";
                switch (random.Next(18))
                {
                    case 0 or 1 or 2 when output.SwitchOnCommand.CanExecute(null):
                        did = "on " + n;
                        wanted.Add(PowerCommands.Switch(n, true));
                        output.SwitchOnCommand.Execute(null);
                        break;
                    case 3 or 4 or 5 or 6 when output.SwitchOffCommand.CanExecute(null):
                        did = "off " + n;
                        string key = "po." + n + ".protect";
                        SettingsReadout settings = rig.Link.Settings; // a value from before a restart does not count if the box does not give the new one
                        bool IsDue() => n == 1 || (settings.Problem == "" ? settings.Last(key) : settings.Get(key)) == "1" ||
                            rig.Link.Snapshot!.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SafeMode);
                        bool isDue = IsDue(), wasAsking = output.IsAsking;
                        output.SwitchOffCommand.Execute(null);
                        isDue = isDue && IsDue(); // the thread of the session can have changed it meanwhile
                        if (!isDue && !wasAsking) wanted.Add(PowerCommands.Switch(n, false));
                        if (isDue && output.SwitchOffCommand.CanExecute(null))
                            Assert.True(output.IsAsking || output.IsOff || output.Note.Contains("stays off"), "no question: " + string.Join(", ", steps));
                        break;
                    case 7 or 8 or 9 when page.Outputs.FirstOrDefault(o => o.IsAsking) is { } asking:
                        output = asking;
                        n = page.Outputs.ToList().IndexOf(asking) + 1;
                        did = "switch off " + n;
                        wanted.Add(PowerCommands.ForceOff(n));
                        output.ConfirmCommand.Execute(null);
                        break;
                    case 10 when output.IsAsking:
                        did = "cancel " + n;
                        output.CancelQuestionCommand.Execute(null);
                        break;
                    case 11 when output.ClearCommand.CanExecute(null):
                        did = "clear " + n;
                        wanted.Add(PowerCommands.Clear(n));
                        output.ClearCommand.Execute(null);
                        break;
                    case 11 when page.ReleaseCommand.CanExecute(null):
                        did = "release";
                        wanted.Add(PowerCommands.Release);
                        page.ReleaseCommand.Execute(null);
                        break;
                    case 12:
                        did = "power " + !box.HasPower;
                        box.SetPower(!box.HasPower);
                        break;
                    case 13:
                        did = "trip " + n;
                        box.Trip(n, (PowerOutputState)random.Next(2, 4));
                        break;
                    case 14:
                        did = "retry " + n;
                        box.Retry(n);
                        break;
                    case 15:
                        did = "restart";
                        box.Restart(intoSafeMode: random.Next(3) == 0);
                        break;
                    case 16:
                        did = "protect " + n;
                        box.Protect(n, random.Next(2) == 0);
                        if (random.Next(2) == 0) rig.Link.Settings.ReadAgain();
                        break;
                    case 17:
                        did = random.Next(2) == 0 ? "latch" : "other program " + n;
                        if (did == "latch") box.Latch(11620);
                        else box.Switch(n, random.Next(2) == 0);
                        break;
                }

                if (did == "") continue;
                steps.Add(did);
                int delay = random.Next(3) switch { 0 => 0, 1 => 100, _ => 400 };
                box.Box.Delays = c => CommandInfo.IsQuestion(c) ? 0 : delay;
                await Task.Delay(random.Next(4) switch { 0 => 0, 1 => 50, 2 => 300, _ => 1200 });
                Assert.True(wrong == "", wrong + ": " + string.Join(", ", steps));
            }

            box.Box.Delays = _ => 0;
            box.Restart(); // out of safe mode
            box.SetPower(false); // ends a latch
            box.SetPower(true);
            string order = string.Join(", ", steps);
            await Rig.Until(() => rig.Shell.IsConnected && page.Outputs.Count == 3 && Enumerable.Range(1, 3).All(n =>
                page.Outputs[n - 1].IsOn == box.IsOn(n) && page.Outputs[n - 1].IsOff == !box.IsOn(n) && page.Outputs[n - 1].IsLatched == box.HasFault(n)), "the page shows the box: " + order);
            Assert.True(wrong == "", wrong + ": " + order);

            // nothing that no click has asked for, none twice, and in their order; one can be lost with the connection
            var left = new Queue<string>(wanted);
            foreach (string came in box.Changes)
            {
                while (left.Count > 0 && left.Peek() != came) left.Dequeue();
                Assert.True(left.Count > 0, came + " without a click. Clicks: " + string.Join(" ", wanted) + ". Came: " + string.Join(" ", box.Changes) + ". " + order);
                left.Dequeue();
            }
        }
    }

    // ---------------------------------------------------------------- for a screen reader, small windows and drawing

    [AvaloniaFact]
    public async Task Each_button_is_spoken_with_its_output()
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        box.Trip(3, PowerOutputState.SwitchFault);
        box.Switch(3, true);
        box.Trip(3, PowerOutputState.SwitchFault);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => page.Outputs[2].IsLatched, "the fault");
            Click(rig, page.Outputs[1], PowerTexts.Off);
            string[] Names(int n) => [.. ButtonsOf(rig, page.Outputs[n]).Select(b => AutomationProperties.GetName(b)!)];
            Assert.Equal(["On, Camera", "Off, Camera", "Cancel, Camera", "Switch off, Camera"], Names(1));
            Assert.Equal(["On, O2 on the box, Power Output 3", "Off, O2 on the box, Power Output 3", "Clear fault, O2 on the box, Power Output 3"], Names(2));
            Assert.Equal("selected", AutomationProperties.GetItemStatus(ButtonOf(rig, page.Outputs[1], PowerTexts.On)));
            Assert.Null(AutomationProperties.GetItemStatus(ButtonOf(rig, page.Outputs[1], PowerTexts.Off)));
            Assert.Equal("Power Outputs", AutomationProperties.GetName(rig.Window.GetVisualDescendants().OfType<ItemsControl>().Single(c => c.Name == "OutputList")));
            TextBlock question = rig.Window.GetVisualDescendants().OfType<TextBlock>().Single(t => t.Text == ProtectedQuestion);
            Assert.Equal(AutomationLiveSetting.Assertive, AutomationProperties.GetLiveSetting(question));
        }
    }

    [AvaloniaTheory]
    [InlineData(640, false)]
    [InlineData(1180, true)]
    public async Task The_outputs_are_side_by_side_only_where_there_is_room(double width, bool isSideBySide)
    {
        using var box = new PowerBox();
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            rig.Window.Width = width;
            await Rig.Until(() => rig.Window.ClientSize.Width == width, "the size");
            Point[] places = [.. page.Outputs.Select(o => ButtonOf(rig, o, PowerTexts.On).TranslatePoint(default, rig.Window)!.Value)];
            double height = places.Max(p => p.Y) - places.Min(p => p.Y);
            Assert.True(isSideBySide ? height < 5 : height > 200, height + " pixels");
            Assert.Equal(isSideBySide ? 3 : 1, places.Select(p => p.X).Distinct().Count());
            double input = rig.Window.GetVisualDescendants().OfType<TextBlock>().Single(t => t.Name == "InputStateText").TranslatePoint(default, rig.Window)!.Value.Y;
            Assert.All(places, p => Assert.True(p.Y > input));
            Click(rig, page.Outputs[2], PowerTexts.On); // it can be scrolled to
            await Rig.Until(() => box.IsOn(3), "on");
        }
    }

    [DrawingFact]
    public async Task The_red_theme_draws_no_green_or_blue()
    {
        using var box = new PowerBox();
        box.Protect(2, true);
        box.Switch(3, true);
        box.Trip(3, PowerOutputState.Overcurrent);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => page.Outputs[2].IsLatched, "the fault");
            Click(rig, page.Outputs[1], PowerTexts.Off);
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

    /// <summary>With the longest texts. Only where the tests draw with the font of the app: without it every letter is equally wide.</summary>
    [DrawingFact]
    public async Task No_text_is_cut_off_at_any_width()
    {
        using var box = new PowerBox();
        for (int n = 1; n <= 3; n++) box.Answers[$":51,po.{n}.name#"] = "WWWWWWWWWWWWWWW"; // 15 characters are the most
        box.Protect(2, true);
        box.Switch(3, true);
        box.Answers[":51,po.3.retry#"] = "1";
        box.Trip(3, PowerOutputState.Overcurrent);
        (Rig rig, PowerViewModel page) = await Open(box);
        await using (rig)
        {
            await Rig.Until(() => page.Outputs[2].Retry != "", "the fault");
            Click(rig, page.Outputs[0], PowerTexts.Off);
            Click(rig, page.Outputs[1], PowerTexts.Off);
            await NothingIsCutOff(rig, 25);
            box.Latch(11620);
            await Rig.Until(() => page.ReleaseHint != "" && page.Outputs.All(o => o.Note != ""), "the latch");
            await NothingIsCutOff(rig, 22);
        }
    }

    private static async Task NothingIsCutOff(Rig rig, int count)
    {
        foreach (double width in new double[] { 640, 800, 960, 1027, 1028, 1040, 1100, 1180, 1366 })
        {
            (rig.Window.Width, rig.Window.Height) = (width, 680);
            await Rig.Until(() => rig.Window.ClientSize.Width == width, "the size");
            rig.Window.UpdateLayout();
            PowerView view = rig.Window.GetVisualDescendants().OfType<PowerView>().Single();
            Control[] all = [.. view.GetVisualDescendants().OfType<Control>().Where(c => c.IsEffectivelyVisible && (c is Button || (c is TextBlock t && !string.IsNullOrEmpty(t.Text))))];
            Assert.True(all.Length > count, all.Length + " texts and buttons");
            foreach (Control c in all)
            {
                string what = (c as TextBlock)?.Text ?? c.ToString()!;
                if (c is TextBlock t)
                {
                    double needs = t.TextLayout.TextLines.Max(l => l.Width); // without the space at the end of a line
                    Assert.True(needs <= t.Bounds.Width + 0.5, $"{what} at {width}: needs {needs}, has {t.Bounds.Width}");
                }

                for (Visual? v = c; v != null && v != view; v = v.GetVisualParent())
                {
                    if (v.GetVisualParent() is not { } parent || v.TranslatePoint(new(v.Bounds.Width, 0), parent) is not { } end) continue;
                    Assert.True(end.X <= parent.Bounds.Width + 1.5, $"{what} at {width}: outside its {parent.GetType().Name}: {end.X} of {parent.Bounds.Width}");
                }
            }
        }
    }

    // ---------------------------------------------------------------- the firmware in the simulator

    [SimulatorWindowFact]
    public Task The_firmware_in_the_simulator_does_what_the_page_says() => InTheSimulator(false);

    [SimulatorWindowFact]
    public Task The_firmware_in_the_simulator_does_what_the_page_says_through_the_driver() => InTheSimulator(true);

    private static async Task InTheSimulator(bool isThroughDriver)
    {
        using var simulator = new Protocol.Tests.Simulator("--port 0");
        (Rig rig, PowerViewModel page) = await Open(simulator.Address, isThroughDriver ? new FakeDriver(simulator.Address).Open : null);
        await using (rig)
        {
            PowerOutputViewModel host = page.Outputs[0], output = page.Outputs[1];
            await Rig.Until(() => host is { IsOn: true, IsProtected: true } && page.InputState == "on" && page.Limits != "" && output.SwitchOnCommand.CanExecute(null), "the state");
            foreach (string line in new[] { "load 1 1000", "load 2 800" }) simulator.Tell(line);
            Click(rig, output, PowerTexts.On);
            await Rig.Until(() => output is { IsOn: true, Current: "0.80 A" }, "on");

            simulator.Tell("short 2");
            await Rig.Until(() => output.Fault == SwitchFaultText, "the short");
            simulator.Tell("load 2 800");
            Click(rig, output, PowerTexts.ClearFault);
            await Rig.Until(() => output is { IsLatched: false, IsOff: true }, "cleared, and off");
            Click(rig, output, PowerTexts.On);
            await Rig.Until(() => output is { IsOn: true, Current: "0.80 A" }, "on again");

            // the input latches, one output is switched off meanwhile, and only the others come back
            Assert.True((await rig.Link.SetAsync("in.warn_ma", "5000")).IsDone && (await rig.Link.SetAsync("in.trip_ma", "5000")).IsDone);
            await Rig.Until(() => page.Limits == "Warning above 5.00 A. Off above 5.00 A for 2 s.", "the limits");
            simulator.Tell("load 1 5400");
            await Rig.Until(() => page.ReleaseCommand.CanExecute(null) && output.Note == "No 12 V.", "the latch");
            Assert.StartsWith("Switched off by too much current, at ", page.InputState);
            Click(rig, output, PowerTexts.Off);
            await Rig.Until(() => output.Note == "No 12 V. It stays off when 12 V is back.", "it stays off");
            simulator.Tell("load 1 1000");
            await Rig.Until(() => page.ReleaseCommand.CanExecute(null), "the button");
            rig.Click(PowerTexts.Release);
            await Rig.Until(() => page.InputState == "on" && host.IsOn && output.IsOff, "released");
            Assert.StartsWith("Last switched off by too much current at ", page.LastLatch);

            Click(rig, host, PowerTexts.Off);
            Assert.Equal(HostQuestion, host.Question);
            Click(rig, host, PowerTexts.SwitchOff);
            await Rig.Until(() => host is { IsOff: true, Current: "0.00 A" }, "off");
            Assert.All(page.Outputs, o => Assert.Equal("", o.Problem));
        }
    }
}
