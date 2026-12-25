// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>A fault that switches an output off is told to the user (#476). No test shows a real notification.</summary>
public sealed class NotificationTests : IDisposable
{
    private const string Overcurrent = "was switched off by too much current, an overload or a short circuit. ";
    private const string SwitchAgain = "Remove the cause, then switch it on again, which clears the fault.";

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private readonly FakeBox fake = new();
    private readonly FakeNotifier notifier = new();
    private readonly List<Switch> devices = [];
    private readonly SharedBox shared;
    private int probe = 20; // °C, see TellAndWait

    public NotificationTests()
    {
        fake.Answers[":60#"] = "P,3,1,,1,,1,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = n == 1 ? "1" : "0";
        }

        fake.Answers[":61,2,1#"] = fake.Answers[":62,2#"] = "OK";
        shared = Box(_ =>
        {
            var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 300, RetryMs: 50, PollMs: 50));
            session.Add(Polls.Status);
            session.Add(Polls.PowerOutputs);
            return session;
        });
    }

    public void Dispose()
    {
        foreach (Switch device in devices) device.Dispose();
    }

    private SharedBox Box(Func<string, BoxSession> open) => new(open, new FakeChosenBox(), notifier: notifier);

    private Switch Connected(SharedBox? box = null)
    {
        var device = new Switch(box ?? shared);
        devices.Add(device);
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 10000));

    /// <summary>Until the driver has read the outputs and has done with the answer, however long that takes on a busy PC.</summary>
    private void Polled(int times = 2, SharedBox? box = null)
    {
        box ??= shared;
        long before = box.Traffic.After(0).Select(t => t.Number).DefaultIfEmpty().Max(); // the log drops old ones, so they are not counted
        Eventually(() => box.Traffic.After(before).Count(t => t.Traffic.Command == ":60#") > times);
    }

    private void Outputs(string answer)
    {
        fake.Answers[":60#"] = answer;
        Polled();
    }

    // ---------------------------------------------------------------- in the driver

    [Fact]
    public void A_fault_that_nobody_clicked_for_is_told_once_with_the_output_and_the_reason()
    {
        Connected();
        Polled();
        Assert.Empty(notifier.Shown);

        Outputs("P,3,1,,2,0,1,");
        Polled(10);

        Assert.Equal(["UpBox: Power Output 2 " + Overcurrent + SwitchAgain], notifier.Shown);
    }

    [Fact]
    public void Two_programs_get_one_notification()
    {
        Connected();
        Connected();

        Outputs("P,3,1,,3,0,1,");

        Assert.Contains("a short circuit, or because its switch was too hot", Assert.Single(notifier.Shown));
    }

    [Fact]
    public void An_output_is_told_with_its_name_from_the_box()
    {
        fake.Answers[":51,po.2.name#"] = "Camera";
        Connected();

        Outputs("P,3,1,,2,0,1,");

        Assert.Equal(["UpBox: Power Output 2 (Camera) " + Overcurrent + SwitchAgain], notifier.Shown);
    }

    [Fact]
    public void Outputs_that_cannot_be_switched_here_are_told_with_another_way_to_clear_them()
    {
        fake.Answers[":60#"] = "P,4,1,,1,,1,,1,";
        Connected();

        Outputs("P,4,2,0,1,,1,,2,0"); // the protected Host Output, and one of the Extension Module

        Assert.Equal(
            [
                "UpBox: Power Output 1 (Host Output) " + Overcurrent + "Remove the cause, then clear the fault with :62,1# and switch it on with :61,1,1# in the console of the Control App.",
                "UpBox: Power Output 4 " + Overcurrent + "Remove the cause, then clear the fault with :62,4# and switch it on with :61,4,1# in the console of the Control App.",
            ],
            notifier.Shown);
    }

    /// <summary>Windows cuts a longer text.</summary>
    [Fact]
    public void The_longest_text_fits_into_a_notification()
    {
        fake.Answers[":60#"] = "P,4,1,,1,,1,,1,";
        for (int n = 1; n <= 4; n++) fake.Answers[$":51,po.{n}.name#"] = "Name of 15 char";
        Connected();

        Outputs("P,4,3,0,3,0,2,0,3,0"); // 1 is protected and 4 is not in the driver, which have the longer text

        Assert.Equal(4, notifier.Shown.Length);
        Assert.All(notifier.Shown, text => Assert.InRange(text.Length, 1, 255));
    }

    [Fact]
    public void Clicking_on_with_the_cause_still_there_tells_the_reason_again()
    {
        ISwitchV3 device = Connected();
        Latched(true);
        Polled();
        Assert.Single(notifier.Shown);

        for (int clicks = 1; clicks <= 3; clicks++)
        {
            Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true));
            Polled();
            Assert.Equal(1 + clicks, notifier.Shown.Length);
        }

        Assert.Single(notifier.Shown.Distinct());
    }

    [Fact]
    public void Clearing_a_fault_tells_nothing_and_the_next_fault_is_told()
    {
        ISwitchV3 device = Connected();
        Latched(false);
        Polled();
        device.SetSwitch(1, true);
        Polled();
        Assert.Single(notifier.Shown);

        Outputs("P,3,1,,3,0,1,");

        Assert.Equal(2, notifier.Shown.Length);
        Assert.Contains("too hot", notifier.Shown[1]);
    }

    /// <summary>Power Output 2 is latched. The box takes a clear and the next "on".</summary>
    private void Latched(bool causeStays)
    {
        fake.OnCommand = command =>
        {
            if (command == ":62,2#") (fake.Answers[":60#"], fake.Answers[":61,2,1#"]) = ("P,3,1,,0,,1,", "OK");
            else if (command == ":61,2,1#" && fake.Answers[command] == "OK")
            {
                if (causeStays) Trip(); // the answer to this command is still OK, because it is read before
                else fake.Answers[":60#"] = "P,3,1,,1,,1,";
            }
        };
        Trip();

        void Trip()
        {
            fake.Answers[":60#"] = "P,3,1,,2,0,1,";
            if (fake.Answers[":61,2,1#"] == "OK" && !causeStays) fake.Answers[":61,2,1#"] = "ERR,21";
        }
    }

    [Fact]
    public void A_fault_that_was_there_before_the_program_is_not_told()
    {
        fake.Answers[":60#"] = "P,3,1,,2,0,1,";
        Connected();
        Polled();

        Assert.Empty(notifier.Shown);
    }

    [Fact]
    public void A_fault_is_not_told_again_after_a_loss_of_the_box_but_one_that_came_meanwhile_is()
    {
        Switch device = Connected();
        Outputs("P,3,1,,2,0,1,");
        Assert.Single(notifier.Shown);

        fake.OnCommand = _ => { };
        fake.Unplug();
        Eventually(() => fake.Openings > 1 && device.Connected);
        Polled();
        Assert.Single(notifier.Shown);

        fake.Answers[":60#"] = "P,3,1,,2,0,2,0";
        fake.Unplug();
        Eventually(() => fake.Openings > 2 && device.Connected);
        Polled();
        Assert.Equal(2, notifier.Shown.Length);
        Assert.Contains("Power Output 3", notifier.Shown[1]);
    }

    [Fact]
    public void With_only_the_setup_dialog_open_nothing_is_told()
    {
        shared.Watch();
        try
        {
            Eventually(() => shared.Snapshot?.IsConnected == true);
            Outputs("P,3,1,,2,0,1,");
            Assert.Empty(notifier.Shown);
        }
        finally { shared.EndWatch(); }
    }

    [Fact]
    public void A_notifier_that_fails_changes_nothing_for_the_program()
    {
        notifier.FailsWith = "Power Output 2";
        ISwitchV3 device = Connected();

        Outputs("P,3,1,,2,0,1,");

        Assert.Equal(1, notifier.Failures);
        Assert.False(device.GetSwitch(1));
        Assert.True(device.GetSwitch(2));
        Assert.Contains("too much current", device.GetSwitchDescription(1));
    }

    [SimulatorFact]
    public void A_short_in_the_simulator_is_told_and_again_for_each_click()
    {
        using var simulator = new Simulator();
        SharedBox box = Box(_ => BoxSession.ForSimulator(simulator.Address));
        Switch device = Connected(box);
        device.SetSwitch(1, true);

        simulator.Tell("short 2");
        Eventually(() => notifier.Shown.Length == 1);
        Assert.Contains("Power Output 2 was switched off by a short circuit", notifier.Shown[0]);

        Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true));
        Eventually(() => notifier.Shown.Length == 2);

        TellAndWait(simulator, device, "load 2 800");
        device.SetSwitch(1, true);
        Polled(box: box);
        Assert.Equal(2, notifier.Shown.Length);
    }

    /// <summary>
    /// The first trip is told, and so is one after the user has switched the output on. The three retries of the box, 30 s
    /// apart, are on for about 0.1 s, so whether a poll sees one is chance. 50 times as fast, they take 2 s.
    /// </summary>
    [SimulatorFact]
    public void With_retries_in_the_simulator_the_first_trip_is_told_and_the_later_ones_may_be()
    {
        using var simulator = new Simulator("--port 0 --speed 50");
        SharedBox box = Box(_ => BoxSession.ForSimulator(simulator.Address));
        Switch device = Connected(box);
        Assert.Equal("OK", device.CommandString(":52,po.2.retry,1#", true));
        device.SetSwitch(1, true);
        Assert.Empty(notifier.Shown);

        simulator.Tell("load 2 15000");
        Eventually(() => notifier.Shown.Length > 0);
        Assert.Contains("Power Output 2 was switched off by too much current", notifier.Shown[0]);
        Polled(4, box); // about 4 s, after the last retry
        int before = notifier.Shown.Length;
        Assert.InRange(before, 1, 4);

        Assert.Throws<ASCOM.InvalidOperationException>(() => device.SetSwitch(1, true));
        Eventually(() => notifier.Shown.Length > before);
    }

    /// <summary>The lines act in their order, so the first one has acted when the second one shows in an answer.</summary>
    private void TellAndWait(Simulator simulator, Switch device, string line)
    {
        simulator.Tell(line);
        int temperature = ++probe;
        simulator.Tell("probe 1 " + temperature);
        Eventually(() => device.CommandString(":65#", true).Contains("," + temperature + "0,"));
    }

    /// <summary>What the notification tells the user to send, for the Host Output and another protected one.</summary>
    [SimulatorFact]
    public void The_commands_in_the_text_bring_a_protected_output_back_in_the_simulator()
    {
        using var simulator = new Simulator();
        Switch device = Connected(Box(_ => BoxSession.ForSimulator(simulator.Address)));
        device.SetSwitch(1, true);
        Assert.Equal("OK", device.CommandString(":52,po.2.protect,1#", true));
        Eventually(() => !device.CanWrite(1));

        for (int output = 1; output <= 2; output++)
        {
            short id = (short)(output - 1);
            Assert.False(device.CanWrite(id));
            simulator.Tell("short " + output);
            Eventually(() => notifier.Shown.Length == output);
            TellAndWait(simulator, device, "load " + output + " 800");

            string[] commands = [.. System.Text.RegularExpressions.Regex.Matches(notifier.Shown[output - 1], ":6[^ ]*#").Cast<System.Text.RegularExpressions.Match>().Select(m => m.Value)];
            Assert.Equal([$":62,{output}#", $":61,{output},1#"], commands);
            Assert.Equal("OK", device.CommandString(commands[0], true));
            Eventually(() => !device.GetSwitchDescription(id).Contains("switched off"));
            Assert.False(device.GetSwitch(id)); // the clear alone leaves it off
            Assert.Equal("OK", device.CommandString(commands[1], true));
            Eventually(() => device.GetSwitch(id));
        }

        Assert.Equal(2, notifier.Shown.Length);
    }

    // ---------------------------------------------------------------- which answers are a new fault

    /// <param name="exchanges">Commands with their answers. "!" is where Power Output 2 has to be told.</param>
    [Theory]
    [InlineData("12 V goes and comes, then it latches once", ":60=P,2,1,,1, :60=P,2,4,,4, :60=P,2,1,,1, :60=P,2,1,,2,0 ! :60=P,2,4,,4, :60=P,2,1,,2,0")]
    [InlineData("a retry of the box that a poll happens to see", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :60=P,2,1,,1,90 :60=P,2,1,,2,0 !")]
    [InlineData("cleared and tripped between two readings", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :62,2=OK :61,2,1=OK :60=P,2,1,,2,0 !")]
    [InlineData("latched before the first reading, then tried", ":60=P,2,1,,2,0 :61,2,1=ERR,21 :60=P,2,1,,2,0 :62,2=OK :61,2,1=OK :60=P,2,1,,2,0 !")]
    [InlineData("refused, and another output cleared", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :61,2,1=ERR,21 :62,2=ERR,19 :62,1=OK :61,1,1=OK :60=P,2,1,,2,0")]
    [InlineData("switched off, which clears nothing", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :61,2,0=OK :60=P,2,1,,2,0")]
    [InlineData("answers that are none", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :60=ERR,16 :60=P,2,1 :60=OK :60=P,2,1,,2,0")]
    [InlineData("other forms of the commands", ":60=P,2,1,,1, :60=P,2,1,,2,0 ! :62_2=OK :60=P,2,1,,2,0 ! :612,1=OK :60=P,2,1,,2,0 !")]
    public void One_fault_is_told_once(string what, string exchanges)
    {
        var told = new List<int>();
        var watch = new FaultWatch((output, _) => told.Add(output));
        int expected = 0;
        foreach (string step in exchanges.Split(' '))
        {
            if (step == "!") expected++;
            else
            {
                string[] parts = step.Split('=');
                watch.Add(new(DateTimeOffset.UtcNow, TrafficSource.Poll, parts[0].Replace('_', ' ') + "#", Reply.Parse(parts[1]), 1));
            }

            if (step != "!") continue;
            Assert.True(told.Count == expected, what + ": told " + told.Count + " times, not " + expected);
        }

        Assert.True(told.Count == expected, what + ": told " + told.Count + " times, not " + expected);
        Assert.All(told, output => Assert.Equal(2, output));
    }

    // ---------------------------------------------------------------- the thread of the notifications

    [Fact]
    public void The_thread_starts_with_the_first_message_and_the_caller_does_not_wait()
    {
        using var windowsIsSlow = new ManualResetEventSlim();
        int made = 0;
        using var thread = new NotifierThread(() =>
        {
            made++;
            windowsIsSlow.Wait();
            return notifier;
        });
        Assert.Equal(0, Volatile.Read(ref made));

        thread.Show("UpBox", "one"); // these would never return if they waited
        thread.Show("UpBox", "two");
        Assert.Empty(notifier.Shown);
        windowsIsSlow.Set();
        Eventually(() => notifier.Shown.Length == 2);
        thread.Show("UpBox", "three");
        Eventually(() => notifier.Shown.Length == 3);

        Assert.Equal(["UpBox: one", "UpBox: two", "UpBox: three"], notifier.Shown);
        Assert.Equal(1, made);
        Assert.Equal(ApartmentState.STA, notifier.Apartment);
        Assert.True(notifier.IsBackground); // it never keeps the process
    }

    [Fact]
    public void Disposing_takes_the_icon_away_and_later_messages_are_dropped()
    {
        var thread = new NotifierThread(() => notifier);
        thread.Show("UpBox", "one");
        Eventually(() => notifier.Shown.Length == 1);

        thread.Dispose();
        Eventually(() => notifier.IsDisposed);
        thread.Show("UpBox", "two");
        thread.Dispose();

        Assert.Single(notifier.Shown);
    }

    [Fact]
    public void Without_a_message_disposing_starts_nothing()
    {
        int made = 0;
        new NotifierThread(() =>
        {
            made++;
            return notifier;
        }).Dispose();

        Assert.Equal(0, made);
    }

    [Fact]
    public void After_an_error_of_Windows_the_next_message_is_tried_again()
    {
        int made = 0;
        using var thread = new NotifierThread(() => ++made == 1 ? throw new InvalidOperationException("no icon") : notifier);
        thread.Show("UpBox", "one");
        Eventually(() =>
        {
            thread.Show("UpBox", "two");
            return notifier.Shown.Length > 0;
        });

        notifier.FailsWith = "three";
        thread.Show("UpBox", "three");
        thread.Show("UpBox", "four");
        Eventually(() => notifier.Shown.Last() == "UpBox: four");

        Assert.Equal(1, notifier.Failures);
        Assert.DoesNotContain("UpBox: three", notifier.Shown);
        Assert.Equal(2, made);
    }

    private sealed class FakeNotifier : INotifier
    {
        private readonly List<string> shown = [];
        private volatile string? failsWith;
        private volatile bool isDisposed;
        private volatile int failures;

        public string[] Shown
        {
            get { lock (shown) return [.. shown]; }
        }

        /// <summary>Showing a text with this in it fails.</summary>
        public string? FailsWith { get => failsWith; set => failsWith = value; }

        public int Failures => failures;

        public bool IsDisposed => isDisposed;

        public ApartmentState Apartment { get; private set; }

        public bool IsBackground { get; private set; }

        public void Show(string title, string text)
        {
            if (failsWith is { } part && text.Contains(part))
            {
                failures++;
                throw new InvalidOperationException("no notification");
            }

            Apartment = Thread.CurrentThread.GetApartmentState();
            IsBackground = Thread.CurrentThread.IsBackground;
            lock (shown) shown.Add(title + ": " + text);
        }

        public void Dispose() => isDisposed = true;
    }
}
