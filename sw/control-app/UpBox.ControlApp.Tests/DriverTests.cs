// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The app works through the ASCOM driver, beside NINA (#418).</summary>
public class DriverTests
{
    private const string Serial = "51AB00000010", Other = "51AB00000011";

    private static UsbPort Port(string name, string? serial) => new(name, UsbPort.UpBoxVendorId, UsbPort.UpBoxProductId, serial);

    private static async Task<Rig> Open(FakeDriver driver, ScriptedBox box, string page = "boxes", string? folder = null)
    {
        var rig = new Rig(new(BoxTarget.Simulator(box.Address), page), folder, driver.Open);
        await rig.UntilConnected();
        return rig;
    }

    private static T Named<T>(Rig rig, string name)
        where T : Control
    {
        rig.Window.UpdateLayout();
        return rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
    }

    private static string[] Changes(ScriptedBox box) => [.. box.Received.Where(c => !CommandInfo.IsQuestion(c))];

    // ---------------------------------------------------------------- which way

    [Theory]
    [InlineData(Serial, "", Serial, true)] // the box of the driver
    [InlineData("51ab00000010", "", Serial, true)]
    [InlineData(Other, "", Serial, false)] // the driver has one box per computer
    [InlineData("", "", Serial, true)] // it will take the only one
    [InlineData("", "", Serial + "," + Other, false)] // it could take the other one, and keep it
    [InlineData("", "", "", false)]
    [InlineData(Serial, "tcp://127.0.0.1:8732", Serial, false)] // it does not use USB
    public void A_box_on_USB_goes_through_the_driver_that_uses_it(string chosen, string simulator, string onUsb, bool expected)
    {
        UsbPort[] ports = [.. onUsb.Split(',', StringSplitOptions.RemoveEmptyEntries).Select((s, i) => Port("COM" + (5 + i), s))];
        Assert.Equal(expected, Route.IsThroughDriver(BoxTarget.Usb(Serial), new(chosen, simulator), () => ports));
    }

    [Theory]
    [InlineData("tcp://127.0.0.1:8732", true)]
    [InlineData("tcp://127.0.0.1:8733", false)]
    [InlineData("", false)]
    public void A_simulator_goes_through_the_driver_that_uses_it(string simulator, bool expected) =>
        Assert.Equal(expected, Route.IsThroughDriver(BoxTarget.Simulator("tcp://127.0.0.1:8732"), new(Serial, simulator), () => []));

    [Fact]
    public void Without_the_driver_the_app_opens_the_port_itself()
    {
        Assert.False(Route.IsThroughDriver(BoxTarget.Usb(Serial), null, () => [Port("COM5", Serial)]));
        Assert.False(Route.IsThroughDriver(BoxTarget.Simulator("tcp://127.0.0.1:8732"), null, () => []));
        if (!OperatingSystem.IsWindows()) Assert.Null(AscomDriver.Setup);
        using IBoxSession session = BoxTarget.Usb(Serial).Open(); // not connected, and no box has this serial number
        Assert.IsType<BoxSession>(session);
    }

    // ---------------------------------------------------------------- beside another program

    [AvaloniaFact]
    public async Task With_another_program_the_app_shows_live_values_and_clears_a_fault()
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = "S,1,8,1,2", [":60#"] = "P,3,1,,3,,0,", [":46#"] = "R,1,0,0", [":62,2#"] = "OK" } };
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        await using Rig rig = await Open(driver, box, "status");
        await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name");
        Assert.Contains("through the ASCOM driver, which another program uses too", rig.Shell.Connection);
        var status = (StatusViewModel)rig.Shell.SelectedPage;
        Assert.Contains("Power Output 2", Assert.Single(status.Faults).Name);
        await Rig.Until(() => status.Reset.Count > 0, "the reset information");

        Assert.True((await rig.Link.ExecuteAsync(":62,2#")).IsDone);
        box.Answers[":33#"] = "S,1,0,0,0";
        await Rig.Until(() => !status.HasFaults && rig.Shell.Power == Texts.PowerOff, "the new values");
        Assert.Equal(1, box.Received.Count(c => c == ":46#")); // asked once per start of the box, not with every look at the driver
        Assert.False(nina.Connecting); // it was not disturbed
    }

    [AvaloniaFact]
    public async Task Closing_the_app_leaves_the_box_to_the_other_program()
    {
        using var box = new ScriptedBox();
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        await using (await Open(driver, box)) Assert.Equal(2, driver.Devices);
        Assert.Equal((1, false), (driver.Devices, nina.Connecting));
        Assert.Empty(Changes(box));
    }

    // ---------------------------------------------------------------- the warning

    private static void ScriptName(ScriptedBox box, int schema)
    {
        box.Answers[":50#"] = "N,1," + schema;
        box.Answers[":53,0#"] = "po.2.name,P,t,0,15,";
        box.Answers[":51,po.2.name#"] = "Camera";
        box.Answers[":52,po.2.name,Mount#"] = "OK";
    }

    [AvaloniaTheory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task Changed_settings_ask_first_while_another_program_is_connected(bool isShared)
    {
        using var box = new ScriptedBox();
        ScriptName(box, isShared ? 418001 : 418002);
        var driver = new FakeDriver(box.Address);
        FakeDriver.Device? nina = isShared ? driver.Connect() : null;
        await using Rig rig = await Open(driver, box, "settings");
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.IsReady && page.ReadAgainCommand.CanExecute(null), "the settings");
        page.Entries.Single().Text = "Mount";
        rig.Click(page.ApplyText);
        if (isShared)
        {
            Assert.Equal(Texts.SharedChange, Named<TextBlock>(rig, "QuestionText").Text);
            Assert.True(Named<Border>(rig, "QuestionPanel").IsVisible);
            rig.Click(Texts.Cancel);
            Assert.False(Named<Border>(rig, "QuestionPanel").IsVisible);
            await Task.Delay(200);
            Assert.Empty(Changes(box));
            Assert.Equal("Mount", page.Entries.Single().Text);

            rig.Click(page.ApplyText);
            rig.Click(Texts.ApplyAnyway);
        }

        await Rig.Until(() => page.Result == Texts.Applied(1, 0, ""), "applied");
        Assert.Equal([":52,po.2.name,Mount#"], Changes(box));
        Assert.Equal("", page.Question);
        nina?.Dispose();
    }

    [AvaloniaFact]
    public async Task The_question_goes_when_the_other_program_goes()
    {
        using var box = new ScriptedBox();
        ScriptName(box, 418003);
        var driver = new FakeDriver(box.Address);
        FakeDriver.Device nina = driver.Connect();
        await using Rig rig = await Open(driver, box, "settings");
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.IsReady && page.ReadAgainCommand.CanExecute(null), "the settings");
        page.Entries.Single().Text = "Mount";
        rig.Click(page.ApplyText);
        Assert.NotEqual("", page.Question);
        nina.Dispose();
        await Rig.Until(() => page.Question == "", "no question");
        Assert.False(rig.Link.IsShared);
    }

    [AvaloniaTheory]
    [InlineData(":52,po.2.name,Mount#", true)]
    [InlineData(":24#", true)]
    [InlineData(":62,2#", false)]
    public async Task The_console_asks_before_a_command_that_changes_settings(string command, bool asks)
    {
        using var box = new ScriptedBox { Answers = { [command] = "OK" } };
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        await using Rig rig = await Open(driver, box);
        rig.Shell.IsAdvanced = true;
        var page = (ConsoleViewModel)rig.Shell.Pages.Single(p => p.Key == "console");
        rig.Shell.SelectedPage = page;
        page.Input = command;
        await page.SendCommand.ExecuteAsync(null);
        if (asks)
        {
            Assert.Equal((Texts.SharedChange, command), (page.Question, page.Pending));
            Assert.Empty(Changes(box));
            await page.ConfirmCommand.ExecuteAsync(null);
        }

        Assert.Equal([command], Changes(box));
        Assert.Equal((command, ""), (page.Selected?.Command, page.Problem));
    }

    [AvaloniaTheory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task The_console_says_at_once_that_a_load_cannot_begin_through_the_driver(bool isShared)
    {
        using var box = new ScriptedBox();
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device? nina = isShared ? driver.Connect() : null;
        await using Rig rig = await Open(driver, box);
        rig.Shell.IsAdvanced = true;
        var page = (ConsoleViewModel)rig.Shell.Pages.Single(p => p.Key == "console");
        page.Input = ":54,Esprit 100,3#";
        await page.SendCommand.ExecuteAsync(null);
        Assert.Equal(("", Texts.NoLoadByHand), (page.Question, page.Problem));
        Assert.Contains(ProfileTexts.Load, page.Problem);
        Assert.Empty(Changes(box));
    }

    [AvaloniaFact]
    public async Task A_load_of_a_Rig_Profile_warns_before_the_yes()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox();
        ScriptName(box, 418004);
        SettingInfo[] known = [new("po.2.name", SettingScope.RigProfile, SettingType.Text, 0, 15, "")];
        RigProfile running = RigProfile.Create("x", known, new Dictionary<string, string> { ["po.2.name"] = "Camera" });
        RigProfile file = RigProfile.Create("Esprit 100", known, new Dictionary<string, string> { ["po.2.name"] = "Mount" });
        string commit = ":55," + file.Crc(known) + "#";
        box.Answers[":57#"] = "F,,," + running.Crc(known) + ",0,1";
        box.Answers[":54,Esprit 100,1#"] = box.Answers[commit] = "OK";

        var driver = new FakeDriver(box.Address);
        FakeDriver.Device nina = driver.Connect();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)), folder.Path, driver.Open);
        Directory.CreateDirectory(rig.ProfileFolder);
        File.WriteAllBytes(Path.Combine(rig.ProfileFolder, "Esprit 100.upbox.json"), file.ToBytes());
        await rig.UntilConnected();
        var page = (ProfilesViewModel)rig.Shell.Pages.Single(p => p.Key == "profiles");
        rig.Shell.SelectedPage = page;
        await Rig.Until(() => page.LoadCommand.CanExecute(null), "the file");
        await page.LoadCommand.ExecuteAsync(null);
        TextBlock warning = Named<TextBlock>(rig, "LoadWarningText");
        Assert.Equal((Texts.SharedChange, true), (warning.Text, warning.IsEffectivelyVisible));
        nina.Dispose();
        await Rig.Until(() => page.LoadWarning == "", "no warning without the other program");
        using FakeDriver.Device again = driver.Connect();
        await Rig.Until(() => page.LoadWarning != "", "the warning");
        Assert.Empty(Changes(box));

        await page.ConfirmLoadCommand.ExecuteAsync(null);
        Assert.Equal(ProfileTexts.Loaded("Esprit 100", 1), page.Result);
        Assert.Equal([":54,Esprit 100,1#", ":52,po.2.name,Mount#", commit], Changes(box));
    }

    [AvaloniaFact]
    public async Task A_setting_that_another_program_changes_shows_up_on_the_page()
    {
        using var box = new ScriptedBox();
        ScriptName(box, 418005);
        var driver = new FakeDriver(box.Address);
        using FakeDriver.Device nina = driver.Connect();
        await using Rig rig = await Open(driver, box, "settings");
        var page = (SettingsViewModel)rig.Shell.SelectedPage;
        await Rig.Until(() => page.IsReady, "the settings");
        box.Answers[":51,po.2.name#"] = "Mount";
        await Task.Run(() => nina.Action("UpBox:SetSetting", "po.2.name,Mount"));
        await Rig.Until(() => page.Entries.Single().InBox == "Mount", "the new value");
    }

    // ---------------------------------------------------------------- firmware update

    [AvaloniaTheory]
    [InlineData(true, false)]
    [InlineData(false, true)]
    public async Task An_update_waits_until_the_others_have_left_and_then_opens_the_port_itself(bool isNina, bool isSetup)
    {
        using var box = new ScriptedBox { Answers = { [":31#"] = "OK" } };
        var driver = new FakeDriver(box.Address) { IsSetupOpen = isSetup };
        FakeDriver.Device? nina = isNina ? driver.Connect() : null;
        await using Rig rig = await Open(driver, box);
        rig.Shell.IsAdvanced = true;
        var page = (ConsoleViewModel)rig.Shell.Pages.Single(p => p.Key == "console");
        page.Input = ":31#";
        await page.SendCommand.ExecuteAsync(null);
        Assert.Equal(isNina, page.Question.Contains(Texts.DisconnectOthers)); // asked at once, before anything is sent
        await page.ConfirmCommand.ExecuteAsync(null);
        Assert.Contains(isNina ? Texts.DisconnectOthers : Texts.CloseSetup, page.Problem);
        Assert.NotNull(rig.Link.Snapshot!.Driver);
        Assert.Empty(Changes(box));

        nina?.Dispose();
        driver.IsSetupOpen = false;
        await Rig.Until(() => rig.Link.Snapshot!.Driver == new DriverUse(0, false), "nobody else");
        BoxTarget? target = rig.Link.Target;
        CommandResult result = await rig.Link.ExecuteAsync(":31#");
        Assert.True(result.IsDone, result.Message);
        Assert.Equal([":31#"], Changes(box));
        Assert.Equal((0, target), (driver.Devices, rig.Link.Target)); // the driver has let go
        await rig.UntilConnected();
        Assert.Equal((null, Texts.ConnectedOn(box.Address)), (rig.Link.Snapshot!.Driver, rig.Shell.Connection));

        rig.Link.Connect(target!); // a click on Connect goes back to the others
        await rig.UntilConnected();
        await Rig.Until(() => rig.Link.Snapshot!.Driver != null && driver.Devices == 1, "the driver");
    }

    [AvaloniaFact]
    public async Task An_update_that_the_box_refuses_goes_back_to_the_driver()
    {
        using var box = new ScriptedBox { Answers = { [":31#"] = "ERR,9" } }; // something moves
        var driver = new FakeDriver(box.Address);
        await using Rig rig = await Open(driver, box);
        Assert.Equal(CommandOutcome.Refused, (await rig.Link.ExecuteAsync(":31#")).Outcome);
        await Rig.Until(() => rig.Link.Snapshot is { IsConnected: true, Driver: not null }, "the driver");
    }
}
