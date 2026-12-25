// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Headless.XUnit;

namespace UpBox.ControlApp.Tests;

public class OptionsTests
{
    [Fact]
    public void All_options_of_the_specification_are_understood()
    {
        Assert.Equal(new Options(), Options.Parse([]));
        Assert.Equal(new Options(BoxTarget.Usb("206B35645830"), "status"), Options.Parse(["--box", "206b35645830", "--page", "status"]));
        Assert.Equal(new Options(BoxTarget.Simulator("tcp://127.0.0.1:8732")), Options.Parse(["--address", "tcp://127.0.0.1:8732"]));
        Assert.Equal(new Options(DfuUtil: "tools/dfu-util.exe"), Options.Parse(["--dfu-util", "tools/dfu-util.exe"]));
    }

    [Theory]
    [InlineData("--port", "COM5")]
    [InlineData("--box")]
    [InlineData("--box", "--page", "boxes")]
    [InlineData("--address", "COM5")]
    [InlineData("--address", "tcp://127.0.0.1")]
    [InlineData("--address", "http://127.0.0.1:80")]
    [InlineData("--box", "206B35645830", "--address", "tcp://127.0.0.1:8732")]
    public void A_wrong_command_line_connects_to_nothing_and_says_why(params string[] args)
    {
        Options options = Options.Parse(args);
        Assert.NotNull(options.Problem);
        Assert.Null(options.Target);
    }

    [AvaloniaFact]
    public async Task The_window_shows_the_problem()
    {
        await using var rig = new Rig(Options.Parse(["--port", "COM5"]));
        Assert.Contains("--port", rig.Shell.Notice);
        Assert.True(rig.Shell.IsNoticeBad);
        rig.Click(Texts.Dismiss);
        Assert.Equal("", rig.Shell.Notice);
    }

    [AvaloniaFact]
    public async Task Page_opens_a_page_and_names_the_pages_there_are()
    {
        await using (var rig = new Rig(new(Page: "BOXES"))) Assert.Equal(("boxes", ""), (rig.Shell.SelectedPage.Key, rig.Shell.Notice));
        await using (var rig = new Rig(new(Page: "nonsense"))) Assert.Contains("boxes", rig.Shell.Notice);
    }
}
