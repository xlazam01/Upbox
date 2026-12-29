// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Headless.XUnit;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.ControlApp.Tests;

/// <summary>*Stop all motion* wins over every move that waits in the app, directly and through the driver (#514).</summary>
public class HaltTests
{
    private const string Halt = ":30#", On = ":61,2,1#", Move = ":71,1,5000#", Jog = ":72,1,-100#";

    private static ScriptedBox NewBox() => new() { Answers = { [Halt] = "OK", [On] = "OK", [Move] = "OK", [Jog] = "OK" } };

    private static string[] Sent(ScriptedBox box) => [.. box.Received.Where(c => c is Halt or On or Move or Jog)];

    private static async Task<(Rig Rig, ConsoleViewModel Page)> Open(ScriptedBox box, bool isThroughDriver)
    {
        // these wait as long as a gate is closed, so that the time of the clicks does not matter
        var driver = new FakeDriver(box.Address) { OpenBox = address => Waiting.Session(address) };
        var rig = new Rig(new(BoxTarget.Simulator(box.Address)), open: isThroughDriver ? driver.Open : target => Waiting.Session(target.Key));
        await rig.UntilConnected();
        await Rig.Until(() => rig.Link.Settings is { IsComplete: true } or { IsReading: false }, "the readout");
        rig.Shell.IsAdvanced = true;
        rig.Shell.SelectedPage = rig.Shell.Pages.Single(p => p.Key == "console");
        return (rig, (ConsoleViewModel)rig.Shell.SelectedPage);
    }

    /// <summary>The box works on this command until the gate opens.</summary>
    private static ManualResetEventSlim HoldAt(ScriptedBox box, string command)
    {
        var gate = new ManualResetEventSlim();
        box.Swallows = c =>
        {
            if (c == command) gate.Wait(Waiting.LimitMs);
            return false;
        };
        return gate;
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_move_from_the_console_that_waits_is_not_sent_after_the_click(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        (Rig rig, ConsoleViewModel page) = await Open(box, isThroughDriver);
        await using (rig)
        {
            using ManualResetEventSlim gate = HoldAt(box, On);
            Task<CommandResult> on = rig.Link.ExecuteAsync(On);
            await Rig.Until(() => Sent(box).Length == 1, "the command before it"); // the halt could pass it on the way
            page.Input = "71,1,5000";
            Task move = page.SendCommand.ExecuteAsync(null);
            rig.Click(Texts.StopAll);
            Assert.Equal(Texts.StopSending, rig.Shell.Notice);
            Task<CommandResult> later = rig.Link.ExecuteAsync(Jog);
            await move;
            Assert.StartsWith(Move + ": Not sent, because all motion was stopped after this was asked for.", page.Problem);
            gate.Set();

            await on;
            Assert.True((await later).IsDone);
            await Rig.Until(() => rig.Shell.Notice == Texts.StopAccepted, "the result");
            Assert.Equal([On, Halt, Jog], Sent(box));
        }
    }

    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Stop_can_be_pressed_again_while_it_is_being_sent(bool isThroughDriver)
    {
        using ScriptedBox box = NewBox();
        (Rig rig, _) = await Open(box, isThroughDriver);
        await using (rig)
        {
            using ManualResetEventSlim gate = HoldAt(box, On);
            Task<CommandResult> on = rig.Link.ExecuteAsync(On);
            await Rig.Until(() => Sent(box).Length == 1, "the command before it"); // the halts could pass it on the way
            for (int i = 0; i < 20; i++) rig.Click(Texts.StopAll); // fails on a button that is not enabled
            Assert.Equal(Texts.StopSending, rig.Shell.Notice);
            gate.Set();
            await on;
            await Rig.Until(() => rig.Shell.Notice == Texts.StopAccepted, "the result");
            Assert.InRange(Sent(box).Count(c => c == Halt), 1, 2);

            int before = Sent(box).Length;
            rig.Click(Texts.StopAll);
            await Rig.Until(() => Sent(box).Length == before + 1, "one more");
        }
    }

    /// <summary>The first one is done, the second one fails: the user must not read that everything stopped.</summary>
    [AvaloniaFact]
    public async Task The_notice_is_about_the_last_press()
    {
        using ScriptedBox box = NewBox();
        (Rig rig, _) = await Open(box, isThroughDriver: false);
        await using (rig)
        {
            using var gate = new ManualResetEventSlim();
            int halts = 0;
            box.Swallows = c =>
            {
                if (c != Halt) return false;
                if (++halts == 1) gate.Wait(Waiting.LimitMs);
                else box.Answers[Halt] = "ERR,19";
                return false;
            };
            var notices = new List<string>();
            rig.Shell.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName == nameof(ShellViewModel.Notice)) notices.Add(rig.Shell.Notice);
            };
            rig.Click(Texts.StopAll);
            await Rig.Until(() => Sent(box).Length == 1, "the first halt");
            rig.Click(Texts.StopAll);
            gate.Set();
            await Rig.Until(() => rig.Shell.IsNoticeBad, "the result");
            Assert.StartsWith("The stop is not confirmed.", rig.Shell.Notice);
            Assert.DoesNotContain(Texts.StopAccepted, notices);
        }
    }
}
