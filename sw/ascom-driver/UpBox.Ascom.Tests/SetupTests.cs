// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.ExceptionServices;
using System.Windows.Forms;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>What the setup dialog shows and does (#364), without its window.</summary>
public sealed class SetupTests : IDisposable
{
    private const string OtherSerial = "51AB00000002";

    private readonly FakeBox fake = new();
    private readonly FakeChosenBox chosen = new();
    private readonly SharedBox shared;
    private readonly List<IDisposable> used = [];
    private UsbPort[] ports = [Port("COM5", FakeBox.Serial)];
    private volatile FakeLink? link;
    private BoxSession.Timing timing = new(CommandMs: 300, RetryMs: 50, PollMs: 50);

    public SetupTests()
    {
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = "0";
        }

        shared = new SharedBox(serial =>
        {
            var session = new BoxSession(null, serial == "" ? null : serial, () => Volatile.Read(ref ports), port =>
            {
                // Each port answers with the serial number that it has on USB.
                fake.Identity = "UPBOX,BASE1,FW0.1.0,1," + ports.Single(p => p.Name == port).Serial + ",1F";
                ILink opened = fake.Open(port);
                link = (FakeLink)opened;
                return opened;
            }, timing);
            session.Add(Polls.Status);
            session.Add(Polls.PowerOutputs);
            return session;
        }, chosen, connectTimeoutMs: 2000);
    }

    public void Dispose()
    {
        foreach (IDisposable one in used) one.Dispose();
    }

    private static UsbPort Port(string name, string serial) => new(name, 0x1209, 0x0001, serial);

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 5000));

    private Setup Open(string simulator = "")
    {
        var setup = new Setup(shared, () => Volatile.Read(ref ports), simulator);
        used.Add(setup);
        return setup;
    }

    private Setup OpenConnected()
    {
        Setup setup = Open();
        Eventually(() => setup.Now.IsConnected);
        return setup;
    }

    private Switch Program()
    {
        var device = new Switch(shared);
        used.Add(device);
        device.Connected = true;
        return device;
    }

    // ---------------------------------------------------------------- state, faults, firmware

    [Fact]
    public void It_shows_the_box_its_state_and_its_firmware_without_any_program_connected()
    {
        Setup setup = OpenConnected();

        Assert.Equal("Connected to the UpBox " + FakeBox.Serial + " on COM5", setup.Now.Connection);
        Assert.Equal("FW0.1.0, model BASE1", setup.Now.Firmware);
        Assert.Equal("Idle, 12 V present", setup.Now.State);
        Assert.Equal("None", setup.Now.Faults);
    }

    [Fact]
    public void It_shows_every_fault_and_the_sticky_error()
    {
        fake.Answers[":33#"] = "S,2,14,41,3002";

        string faults = OpenConnected().Now.Faults;

        Assert.Contains("Power Output 2 switched off by a fault", faults);
        Assert.Contains("Fan fault", faults);
        Assert.Contains("Input switched off by a fault", faults);
        Assert.Contains(BoxError.Describe(14), faults);
    }

    [Theory]
    [InlineData("S,1,0,0,0", "Idle, no 12 V")]
    [InlineData("S,2,0,41,0", "Busy, 12 V present, Settings changed but not saved")]
    [InlineData("S,1,0,20,0", "Idle, 12 V not known, Safe mode")] // the box cannot check for 12 V then
    public void It_says_whether_12_V_is_there(string status, string shown)
    {
        fake.Answers[":33#"] = status;
        Assert.Equal(shown, OpenConnected().Now.State);
    }

    [Fact]
    public void After_a_loss_it_says_so_and_shows_no_old_state()
    {
        Setup setup = OpenConnected();
        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        fake.Unplug();
        Eventually(() => !setup.Now.IsConnected);

        Assert.Contains("lost", setup.Now.Connection);
        Assert.Equal(("Not known", "Not known"), (setup.Now.State, setup.Now.Faults));

        fake.OpenError = null;
        Eventually(() => setup.Now.IsConnected);
    }

    [Fact]
    public void It_only_asks_and_changes_nothing_in_the_box()
    {
        OpenConnected().Dispose();

        Assert.All(fake.Sent, c => Assert.Matches("^:(25|32|33|60|63|65|90|51,[a-z0-9_.]+)#$", c));
        Assert.Equal("", chosen.Serial); // looking is not choosing
    }

    // ---------------------------------------------------------------- other programs

    [Fact]
    public void It_uses_the_connection_of_the_programs_and_leaves_it_to_them()
    {
        Switch program = Program();

        Setup setup = Open();
        Assert.True(setup.Now.IsConnected);
        setup.Dispose();
        setup.Dispose();

        Assert.True(program.Connected);
        Assert.True(link!.IsOpen);
        Assert.Equal(1, fake.Openings);
    }

    [Fact]
    public void A_program_can_connect_and_disconnect_while_it_is_open()
    {
        Setup setup = OpenConnected();

        Switch program = Program();
        Assert.True(program.Connected);
        Assert.Equal(1, fake.Openings);

        program.Connected = false;
        Assert.True(setup.Now.IsConnected);
    }

    [Fact]
    public void A_program_does_not_wait_for_the_next_attempt_of_the_dialog()
    {
        timing = timing with { RetryMs = 10000 }; // longer than the program waits
        fake.OpenError = new LinkException(LinkFault.InUse, "COM5 is in use.");
        Setup setup = Open();
        Eventually(() => setup.Now.Connection.Contains("in use"));

        fake.OpenError = null;

        Assert.True(Program().Connected);
        Assert.True(setup.Now.IsConnected);
    }

    [Fact]
    public void Looking_at_one_box_does_not_keep_a_program_from_another_one()
    {
        Setup setup = OpenConnected();
        ports = [Port("COM7", OtherSerial)];
        fake.Unplug();
        Eventually(() => !setup.Now.IsConnected);

        Assert.True(Program().Connected);

        Assert.Equal(OtherSerial, chosen.Serial);
        Assert.Contains(OtherSerial, setup.Now.Connection);
    }

    [Fact]
    public void The_port_is_free_after_it_closes()
    {
        Setup setup = OpenConnected();
        Assert.True(link!.IsOpen);

        setup.Dispose();

        Assert.False(link.IsOpen);
    }

    // ---------------------------------------------------------------- choice of the box

    [Fact]
    public void It_lists_the_boxes_on_usb_and_the_remembered_one_also_while_it_is_away()
    {
        chosen.Serial = "51AB00000009";
        ports = [Port("COM7", OtherSerial), Port("COM5", FakeBox.Serial), new("COM1", 0x1209, 0x0001, null), new("COM2", 0x0483, 0x5740, "1")];

        Assert.Equal(
            [
                new("", "The first UpBox found on USB"),
                new(FakeBox.Serial, FakeBox.Serial + " (COM5)"),
                new(OtherSerial, OtherSerial + " (COM7)"),
                new("51AB00000009", "51AB00000009 (not plugged in)"),
            ],
            Open().Choices(chosen.Serial));
    }

    [Fact]
    public void Another_box_is_connected_at_once_and_remembered()
    {
        ports = [Port("COM5", FakeBox.Serial), Port("COM7", OtherSerial)];
        chosen.Serial = FakeBox.Serial;
        Setup setup = OpenConnected();

        Assert.Null(setup.WhyFixed);
        Assert.Null(setup.Choose(OtherSerial));

        Assert.Contains(OtherSerial, Setup.Rule(setup.ChosenSerial));
        Assert.Equal(OtherSerial, chosen.Serial);
        Eventually(() => setup.Now.Connection == "Connected to the UpBox " + OtherSerial + " on COM7");
        Assert.True(Program().Connected);
        Assert.Equal(OtherSerial, chosen.Serial);
    }

    [Fact]
    public void The_box_cannot_be_changed_while_a_program_uses_it()
    {
        ports = [Port("COM5", FakeBox.Serial), Port("COM7", OtherSerial)];
        chosen.Serial = FakeBox.Serial;
        Switch program = Program();
        Setup setup = Open();

        Assert.Contains("Disconnect", setup.WhyFixed);
        Assert.Equal(setup.WhyFixed, setup.Choose(OtherSerial));
        Assert.Equal(FakeBox.Serial, chosen.Serial);
        Assert.True(program.Connected);

        program.Connected = false;
        Assert.Null(setup.WhyFixed);
        Assert.Null(setup.Choose(OtherSerial));
    }

    [Fact]
    public void Two_open_dialogs_do_not_block_each_other()
    {
        ports = [Port("COM5", FakeBox.Serial), Port("COM7", OtherSerial)];
        Setup first = OpenConnected(), second = OpenConnected();

        Assert.Null(first.Choose(OtherSerial));

        Eventually(() => second.Now.Connection.Contains(OtherSerial));
        first.Dispose();
        Assert.True(second.Now.IsConnected);
    }

    [Fact]
    public void With_a_simulator_there_is_nothing_to_choose()
    {
        Assert.Contains("tcp://127.0.0.1:8732", Open("tcp://127.0.0.1:8732").WhyFixed);
    }

    [Fact]
    public void A_driver_that_cannot_look_for_a_box_still_shows_why()
    {
        var broken = new SharedBox(_ => throw new ArgumentException("bad address"), chosen);
        using var setup = new Setup(broken, () => [], "");

        Assert.False(setup.Now.IsConnected);
        Assert.Contains("bad address", setup.Now.Connection);
    }

    // ---------------------------------------------------------------- the window

    /// <summary>Runs with a window that is never shown, on a thread as Windows Forms needs it.</summary>
    private static void WithWindow(Setup setup, Action<SetupForm, ComboBox, Button, Func<string>> test)
    {
        Exception? error = null;
        var thread = new Thread(() => error = Record.Exception(() =>
        {
            using var form = new SetupForm(setup, "test");
            Control table = form.Controls[0];
            test(form, table.Controls.OfType<ComboBox>().Single(), table.Controls.OfType<Button>().Single(),
                () => string.Join("\n", table.Controls.OfType<Label>().Select(l => l.Text)));
        }));
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (error != null) ExceptionDispatchInfo.Capture(error).Throw();
    }

    [Fact]
    public void An_error_while_it_looks_is_shown_and_ends_nothing()
    {
        ports = [Port("COM5", FakeBox.Serial), Port("COM7", OtherSerial)];
        WithWindow(OpenConnected(), (form, boxes, use, texts) =>
        {
            chosen.Error = new InvalidOperationException("no ASCOM Profile");
            form.Tick();
            Assert.Contains("no ASCOM Profile", texts());

            boxes.SelectedIndex = 2;
            Assert.False(use.Enabled);

            chosen.Error = null;
            form.Tick();
            Assert.DoesNotContain("no ASCOM Profile", texts());
            Assert.True(use.Enabled);
        });
    }

    [Fact]
    public void The_locked_list_shows_the_box_in_use()
    {
        ports = [Port("COM5", FakeBox.Serial), Port("COM7", OtherSerial)];
        WithWindow(OpenConnected(), (form, boxes, use, _) =>
        {
            string Selected() => ((BoxChoice)boxes.SelectedItem).Serial;

            Assert.Equal("", Selected());
            boxes.SelectedIndex = 2;
            form.Tick();
            Assert.Equal(OtherSerial, Selected()); // the user's selection stays
            Assert.True(use.Enabled);

            Switch program = Program();
            form.Tick();
            Assert.Equal(FakeBox.Serial, Selected());
            Assert.False(boxes.Enabled);
            Assert.False(use.Enabled);

            program.Connected = false;
            form.Tick();
            Assert.Equal(FakeBox.Serial, Selected());
            Assert.True(boxes.Enabled);
        });
    }

    // ---------------------------------------------------------------- the Control App

    [Fact]
    public void The_control_app_opens_with_the_same_box()
    {
        Setup setup = OpenConnected();
        Assert.Equal("--box " + FakeBox.Serial, setup.ControlAppArguments); // connected, though not remembered

        setup.Dispose();
        chosen.Serial = OtherSerial;
        ports = [];
        Assert.Equal("--box " + OtherSerial, Open().ControlAppArguments);
        chosen.Serial = "";
        Assert.Equal("--address tcp://127.0.0.1:8732", Open("tcp://127.0.0.1:8732").ControlAppArguments);
    }

    [Fact]
    public void Without_a_box_the_control_app_opens_with_its_list()
    {
        ports = [];
        Assert.Equal("", Open().ControlAppArguments);
    }

    [Fact]
    public void A_missing_control_app_is_said_with_the_place_where_it_should_be()
    {
        Assert.Contains(@"C:\nowhere\UpBox.ControlApp.exe", Open().OpenControlApp(@"C:\nowhere"));
    }

    [SimulatorFact]
    public void It_works_with_the_simulator()
    {
        using var simulator = new Simulator();
        using var setup = new Setup(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), chosen), () => [], simulator.Address);

        Eventually(() => setup.Now.IsConnected);

        Assert.NotEqual("Not known", setup.Now.State);
        Assert.Equal("None", setup.Now.Faults);
        Assert.Equal("", chosen.Serial);
    }
}
