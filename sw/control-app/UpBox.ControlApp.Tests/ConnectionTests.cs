// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Headless.XUnit;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

public class ConnectionTests
{
    private static UsbPort Port(string name, string? serial) => new(name, UsbPort.UpBoxVendorId, UsbPort.UpBoxProductId, serial);

    [AvaloniaFact]
    public async Task Boxes_come_and_go_in_the_list_by_serial_number()
    {
        await using var rig = new Rig();
        BoxesViewModel boxes = rig.Shell.Boxes;
        Assert.True(boxes.IsEmpty);
        Assert.Equal(Texts.NoBoxChosen, rig.Shell.Connection);

        boxes.Appeared(Port("COM5", "206B35645830"));
        boxes.Appeared(Port("COM8", "206B35645831"));
        boxes.Appeared(Port("COM9", null)); // not an UpBox: it would have a serial number
        Assert.Equal(["206B35645830", "206B35645831"], boxes.Boxes.Select(b => b.Target.Key));
        Assert.Contains("COM5", boxes.Boxes[0].Detail);

        BoxEntry first = boxes.Boxes[0];
        boxes.Disappeared(Port("COM5", "206B35645830"));
        boxes.Appeared(Port("COM6", "206B35645830"));
        Assert.Contains("COM6", boxes.Boxes.Single(b => b.Target == first.Target).Detail);

        boxes.Disappeared(Port("COM6", "206B35645830"));
        boxes.Disappeared(Port("COM8", "206B35645831"));
        Assert.True(boxes.IsEmpty);
    }

    [AvaloniaFact]
    public async Task One_click_connects_and_the_name_is_remembered()
    {
        using var folder = new Folder();
        using var box = new ScriptedBox { Silent = true }; // otherwise it can be connected before the test looks
        await using (var rig = new Rig(folder: folder.Path, open: _ => BoxSession.ForSimulator(box.Address)))
        {
            rig.Shell.Boxes.Appeared(Port("COM5", "51AB00000002"));
            Assert.Equal(Texts.UnnamedBox, rig.Shell.Boxes.Boxes[0].Name);
            rig.Click(Texts.Connect);
            Assert.StartsWith(Texts.Connecting, rig.Shell.Connection);
            Assert.False(rig.Shell.IsConnected);

            box.Silent = false;
            await rig.UntilConnected();
            await Rig.Until(() => rig.Shell.BoxName == "Garden rig", "the name of the box");
            Assert.Equal(Texts.PowerOn, rig.Shell.Power);
            Assert.Contains("FW0.1.0", rig.Shell.Boxes.Boxes[0].Detail);

            rig.Click(Texts.Disconnect);
            Assert.False(rig.Shell.IsConnected);
            Assert.Equal((Texts.NoBoxChosen, ""), (rig.Shell.Connection, rig.Shell.Power));
        }

        await using (var rig = new Rig(folder: folder.Path))
        {
            rig.Shell.Boxes.Appeared(Port("COM7", "51AB00000002"));
            Assert.Equal("Garden rig", rig.Shell.Boxes.Boxes[0].Name);
        }

        string log = File.ReadAllText(Path.Combine(folder.Path, "control-app.log"));
        Assert.Contains("Connected", log);
        Assert.DoesNotContain(":33#", log); // no polling (HS-14)
    }

    [AvaloniaFact]
    public async Task The_chosen_box_stays_in_the_list_while_it_is_unplugged()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(open: _ => BoxSession.ForSimulator(box.Address));
        UsbPort port = Port("COM5", "51AB00000002");
        rig.Shell.Boxes.Appeared(port);
        rig.Click(Texts.Connect);
        rig.Shell.Boxes.Disappeared(port);
        Assert.Contains(Texts.NotPluggedIn, rig.Shell.Boxes.Boxes.Single().Detail);
        rig.Click(Texts.Disconnect);
        Assert.True(rig.Shell.Boxes.IsEmpty);
    }

    [AvaloniaTheory]
    [InlineData("S,1,0,1,0", Texts.PowerOn, false)]
    [InlineData("S,1,0,0,0", Texts.PowerOff, true)]
    [InlineData("S,1,0,20,0", Texts.PowerUnknown, true)]
    public async Task The_header_shows_the_12_V_supply(string status, string text, bool missing)
    {
        using var box = new ScriptedBox { Answers = { [":33#"] = status } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        Assert.Equal((text, missing), (rig.Shell.Power, rig.Shell.IsPowerMissing));
    }

    [AvaloniaFact]
    public async Task Another_device_is_refused_with_the_reason()
    {
        using var box = new ScriptedBox { Answers = { [":32#"] = "OPENWHEEL,OW1,1.0,1,51AB00000002,0" } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => rig.Shell.Connection.Contains("not an UpBox"), "the reason");
        Assert.True(rig.Shell.IsConnectionBad);
        Assert.False(rig.Shell.StopAllCommand.CanExecute(null));
        Assert.DoesNotContain(box.Received, c => c is not (":25#" or ":32#")); // HS-01
    }

    [AvaloniaFact]
    public async Task A_session_that_gave_up_can_be_started_again_with_one_click()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();

        // the box restarts, and another one answers in its place (HS-08)
        box.Answers[":32#"] = "UPBOX,BASE1,FW0.1.0,1,51AB00000003,0";
        box.Answers[":33#"] = "ERR,16";
        await Rig.Until(() => rig.Shell.Connection.StartsWith("Another UpBox answers"), "the reason");
        Assert.True(rig.Shell.IsConnectionBad);

        box.Answers[":33#"] = "S,1,0,1,0";
        rig.Click(Texts.Connect);
        await rig.UntilConnected();
    }

    [AvaloniaTheory]
    [InlineData("OK", Texts.StopAccepted, false)]
    [InlineData("ERR,10", Texts.StopNotInFirmware, true)]
    public async Task Stop_all_motion_says_what_the_box_did(string answer, string text, bool bad)
    {
        using var box = new ScriptedBox { Answers = { [":30#"] = answer } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        Assert.False(rig.Shell.StopAllCommand.CanExecute(null));
        await rig.UntilConnected();
        rig.Click(Texts.StopAll);
        await Rig.Until(() => rig.Shell.Notice != Texts.StopSending, "the result");
        Assert.Equal((text, bad), (rig.Shell.Notice, rig.Shell.IsNoticeBad));
        Assert.Single(box.Received, ":30#");
    }

    [SimulatorWindowFact]
    public async Task The_simulator_comes_back_on_the_same_page_after_it_was_gone()
    {
        BoxTarget target;
        Rig rig;
        string port;
        using (var simulator = new Protocol.Tests.Simulator())
        {
            target = BoxTarget.Simulator(simulator.Address);
            port = simulator.Address.Split(':')[^1];
            rig = new Rig(new(target, "boxes"));
            await rig.UntilConnected();
            Assert.Equal(Texts.PowerOn, rig.Shell.Power);

            // today's firmware has no :30#; when it gets one, this shows the other sentence
            string answer = (await rig.Link.ExecuteAsync(":30#")).Answer;
            rig.Click(Texts.StopAll);
            await Rig.Until(() => rig.Shell.Notice != Texts.StopSending, "the result");
            Assert.Equal(answer == "OK" ? Texts.StopAccepted : Texts.StopNotInFirmware, rig.Shell.Notice);
        }

        await using (rig)
        {
            await Rig.Until(() => rig.Shell.Connection.StartsWith(Texts.Lost), "the loss");
            Assert.False(rig.Shell.IsConnected);
            Page page = rig.Shell.SelectedPage;
            using var again = new Protocol.Tests.Simulator("--port " + port);
            await Rig.Until(() => rig.Shell.IsConnected, "connected again", 20000);
            Assert.Same(page, rig.Shell.SelectedPage);
            Assert.Equal(target, rig.Link.Target);
        }
    }

    [SimulatorWindowFact]
    public async Task Opening_and_closing_the_app_changes_no_output()
    {
        using var simulator = new Protocol.Tests.Simulator();
        async Task<string> Outputs(bool switchOne)
        {
            await using var rig = new Rig(new(BoxTarget.Simulator(simulator.Address)));
            await rig.UntilConnected();
            if (switchOne) Assert.True((await rig.Link.ExecuteAsync(":61,2,1#")).IsDone);
            return (await rig.Link.ExecuteAsync(":60#")).Answer;
        }

        string before = await Outputs(switchOne: true);
        Assert.StartsWith("P,", before);
        Assert.Equal(before, await Outputs(switchOne: false));
    }
}

/// <summary>An empty folder that is gone after the test.</summary>
public sealed class Folder : IDisposable
{
    public string Path { get; } = Directory.CreateTempSubdirectory("upbox").FullName;

    public void Dispose() => Directory.Delete(Path, recursive: true);
}
