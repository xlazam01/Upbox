// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Threading;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

public class LogTests
{
    private const string Serial = "51AB00000002";

    /// <summary>A box with three settings, one of them refused, and something to say on every part of the status page.</summary>
    private static ScriptedBox Box(string firmware) => new()
    {
        Answers =
        {
            [":32#"] = "UPBOX,BASE1," + firmware + ",1," + Serial + ",11", [":33#"] = "S,1,13,41,2", [":60#"] = "P,3,1,1500,2,0,1,10",
            [":40#"] = "H,412,3301,,,0,0,200,455,0,0,0", [":46#"] = "R,24,6,0",
            [":50#"] = "N,3,1", [":53,0#"] = "box.name,B,t,0,15,", [":53,1#"] = "po.2.name,P,t,0,15,", [":53,2#"] = "po.2.retry,P,b,0,1,0",
            [":51,po.2.name#"] = "Camera", [":51,po.2.retry#"] = "ERR,7",
        },
    };

    private static LogViewModel Show(Rig rig)
    {
        rig.Shell.SelectedPage = rig.Shell.Pages.Single(p => p.Key == "log");
        rig.Window.UpdateLayout();
        return (LogViewModel)rig.Shell.SelectedPage;
    }

    private static T Named<T>(Rig rig, string name)
        where T : Control
    {
        rig.Window.UpdateLayout();
        return rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
    }

    /// <summary>The button is enabled again only a moment after the result of the report before.</summary>
    private static async Task ClickSave(Rig rig, LogViewModel page)
    {
        await Rig.Until(() => page.SaveReportCommand.CanExecute(null), "the end of the report before");
        rig.Click(ReportTexts.Save);
    }

    /// <summary>Clicks <i>Save report</i> and returns the file.</summary>
    private static async Task<string> Save(Rig rig, LogViewModel page)
    {
        using var folder = new Folder();
        string file = Path.Combine(folder.Path, "report.txt");
        rig.AskForFile = _ => Chosen(file);
        await ClickSave(rig, page);
        await Rig.Until(() => page.Result == ReportTexts.SavedAs(file), "the report");
        Assert.False(page.IsResultBad);
        return File.ReadAllText(file);
    }

    private static Task<ChosenFile?> Chosen(string path) => Task.FromResult<ChosenFile?>(new(path, () => Task.FromResult<Stream>(File.Create(path))));

    /// <summary>The lines below one heading.</summary>
    private static string[] Section(string report, string title)
    {
        string[] lines = report.ReplaceLineEndings("\n").Split('\n');
        int start = Array.IndexOf(lines, "== " + title + " ==");
        Assert.True(start >= 0, "no section " + title);
        return [.. lines.Skip(start + 1).TakeWhile(l => !l.StartsWith("== "))];
    }

    // ---------------------------------------------------------------- the log

    [AvaloniaFact]
    public async Task The_log_is_shown_as_it_grows_and_can_be_filtered()
    {
        using var box = new ScriptedBox { Answers = { [":61,2,1#"] = "OK" } };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "log"));
        await rig.UntilConnected();
        LogViewModel page = Show(rig);
        await Rig.Until(() => page.Lines.Any(l => l.Contains("Connected")), "the connection");
        await rig.Link.ExecuteAsync(":61,2,1#");
        await Rig.Until(() => page.Lines[^1].Contains(":61,2,1# Done OK"), "the command");

        Named<TextBox>(rig, "FilterBox").Focus();
        rig.Window.KeyTextInput("done ok"); // capitals do not matter
        Assert.Single(page.Lines);
        await rig.Link.ExecuteAsync(":25#");
        await rig.Link.ExecuteAsync(":99#");
        await rig.Link.ExecuteAsync(":61,2,1#");
        await Rig.Until(() => page.Lines.Count == 3, "the new lines that fit");
        Assert.DoesNotContain(page.Lines, l => l.Contains(":99#"));

        page.Filter = "nothing like this";
        Assert.Equal(ReportTexts.NothingFound, Named<TextBlock>(rig, "EmptyText").Text);
        Assert.True(Named<TextBlock>(rig, "EmptyText").IsEffectivelyVisible);
        page.Filter = "";
        Assert.Contains(page.Lines, l => l.Contains(":99#"));
    }

    [AvaloniaFact]
    public async Task Lines_from_before_the_start_of_the_app_are_still_there()
    {
        using var folder = new Folder();
        File.WriteAllLines(Path.Combine(folder.Path, "control-app.log.1"), ["2026-12-01 20:00:00.000 oldest"]);
        File.WriteAllLines(Path.Combine(folder.Path, "control-app.log"), ["2026-12-02 20:00:00.000 older"]);
        await using var rig = new Rig(folder: folder.Path);
        LogViewModel page = Show(rig);
        Assert.Equal(["oldest", "older"], page.Lines.Take(2).Select(l => l.Split(' ')[2]));

        rig.Log.Write("two\r\nlines");
        Assert.EndsWith(" two lines", File.ReadAllLines(Path.Combine(folder.Path, "control-app.log"))[^1]);
    }

    [AvaloniaFact]
    public async Task The_list_ends_somewhere_and_stays_at_its_newest_line()
    {
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        page.Filter = "line";
        for (int i = 1; i <= Log.MaxLines + 20; i++) rig.Log.Write((i % 2 == 0 ? "line " : "other ") + i);
        await Rig.Until(() => page.Lines.LastOrDefault()?.EndsWith("line 1020") == true, "the last line");
        Assert.Equal((Log.MaxLines / 2, true), (page.Lines.Count, page.Lines[0].EndsWith("line 22")));
        page.Filter = "";
        Assert.Equal(Log.MaxLines, page.Lines.Count);
        Assert.Equal(page.Lines, rig.Log.Lines);

        var list = Named<ListBox>(rig, "LogList");
        await AtEnd("at first");
        rig.Log.Write("one more, with a text that is so long that it does not fit into one line of the window, not even of a wide one, " + new string('x', 200));
        await Rig.Until(() => page.Lines[^1].EndsWith("xxx"), "the long line");
        await AtEnd("after one more line");
        (rig.Window.Width, rig.Window.Height) = (rig.Window.MinWidth, rig.Window.MinHeight);
        await AtEnd("in the smallest window");

        await Dispatcher.UIThread.InvokeAsync(() => { }, DispatcherPriority.Background); // the list has followed the last line by then
        list.GetVisualDescendants().OfType<ScrollViewer>().Single().Offset = new(0, 200); // the user reads further up
        rig.Window.UpdateLayout();
        rig.Log.Write("another");
        await Rig.Until(() => page.Lines[^1].EndsWith("another"), "another line");
        rig.Window.UpdateLayout();
        await Dispatcher.UIThread.InvokeAsync(() => { }, DispatcherPriority.Background);
        Assert.InRange(list.Scroll!.Offset.Y, 50, 350);

        Task AtEnd(string when) => Rig.Until(() =>
        {
            rig.Window.UpdateLayout();
            return list.ContainerFromIndex(page.Lines.Count - 1) is { } last && list.Scroll is { } s && s.Offset.Y + s.Viewport.Height >= s.Extent.Height - 2 &&
                last.TranslatePoint(new(0, last.Bounds.Height), list)!.Value.Y <= list.Bounds.Height + 2;
        }, "the newest line " + when);
    }

    // ---------------------------------------------------------------- the report

    [AvaloniaFact]
    public async Task The_report_has_identity_settings_status_reset_information_and_log()
    {
        using var box = Box("FW-REPORT1");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "log"));
        await rig.UntilConnected();
        LogViewModel page = Show(rig);
        await rig.Link.ExecuteAsync(":25#");
        page.Filter = "only the view"; // not the report
        string report = await Save(rig, page);

        string[] identity = Section(report, ReportTexts.IdentitySection);
        Assert.All(new[] { "Model: BASE1", "Firmware: FW-REPORT1", "Serial number: " + Serial, "Connection: " + Texts.ConnectedOn(box.Address) }, l => Assert.Contains(l, identity));
        Assert.Contains(identity, l => l.StartsWith("Capabilities: 11 ("));

        string[] status = Section(report, ReportTexts.StatusSection);
        Assert.Contains("State: idle", status);
        Assert.Contains("Last error: 13", status);
        Assert.Contains("    " + BoxError.Describe(13) + " " + StatusTexts.ErrorStays, status);
        Assert.Contains(BoxText.Describe(BoxFlags.SettingsNotSaved)[0] + ": yes", status);
        Assert.Contains(BoxText.Describe(BoxFlags.SafeMode)[0] + ": no", status);
        Assert.Contains(BoxText.Describe(BoxFaults.PowerOutput2)[0], status);
        Assert.Contains("    " + StatusTexts.Explain(BoxFaults.PowerOutput2, PowerOutputState.Overcurrent), status);
        Assert.Contains("Processor temperature: 41.2 °C", Section(report, StatusTexts.HousekeepingSection));
        Assert.Contains("Cause: reset pin; watchdog", Section(report, StatusTexts.ResetSection));

        string[] settings = Section(report, ReportTexts.SettingSection);
        Assert.All(new[] { "box.name = Garden rig", "po.2.name = Camera", "po.2.retry: " + BoxError.Describe(7) }, l => Assert.Contains(l, settings));

        string[] log = Section(report, ReportTexts.LogSection);
        Assert.Contains(log, l => l.Contains(": Connected " + box.Address));
        Assert.Contains(log, l => l.EndsWith(":25# Done OK"));

        Assert.DoesNotContain(box.Received, c => c.StartsWith(":52") || c.StartsWith(":23") || c.StartsWith(":34")); // it only asks
    }

    [AvaloniaFact]
    public async Task The_page_and_the_report_say_which_personal_data_it_has()
    {
        Assert.All(new[] { "serial number", "names you gave" }, t => Assert.Contains(t, ReportTexts.PersonalData));
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        TextBlock text = Named<TextBlock>(rig, "PersonalDataText");
        Assert.True(text.IsEffectivelyVisible && text.Text == ReportTexts.PersonalData); // before it is saved
        string report = await Save(rig, page);
        Assert.InRange(report.IndexOf(ReportTexts.PersonalData, StringComparison.Ordinal), 0, report.IndexOf("==", StringComparison.Ordinal)); // above everything else
    }

    [AvaloniaFact]
    public async Task Everything_that_the_statement_about_personal_data_names_is_in_the_report()
    {
        Assert.Contains("(to the box, its outputs, Dew Channels and motors, and to your rig), and when you used the app. The log can also name other boxes", ReportTexts.PersonalData);
        using var box = new ScriptedBox
        {
            Answers =
            {
                [":32#"] = "UPBOX,BASE1,FW-REPORT4,1," + Serial + ",11", [":50#"] = "N,4,1", [":57#"] = "F,Esprit 100,3,7C1E09A4,1,0",
                [":53,0#"] = "box.name,B,t,0,15,", [":53,1#"] = "po.2.name,P,t,0,15,", [":53,2#"] = "dew.1.name,P,t,0,15,", [":53,3#"] = "mot.1.name,P,t,0,15,",
                [":51,po.2.name#"] = "Camera", [":51,dew.1.name#"] = "Main lens", [":51,mot.1.name#"] = "Focuser X",
            },
        };
        await using var rig = new Rig(open: _ => BoxSession.ForSimulator(box.Address));
        rig.Link.Connect(BoxTarget.Usb("51AB00000003")); // another box, earlier
        rig.Link.Connect(BoxTarget.Usb(Serial));
        await rig.UntilConnected();
        string report = await Save(rig, Show(rig));
        Assert.Contains("Serial number: " + Serial, Section(report, ReportTexts.IdentitySection));
        string[] settings = Section(report, ReportTexts.SettingSection);
        Assert.All(new[] { "box.name = Garden rig", "po.2.name = Camera", "dew.1.name = Main lens", "mot.1.name = Focuser X" }, l => Assert.Contains(l, settings));
        Assert.Equal(["Rig Profile: Esprit 100", "Revision: 3", "CRC of the running settings: 7C1E09A4", "Changed since it was loaded: yes", "Saved in the box: no", ""],
            Section(report, "Active Rig Profile"));
        string[] log = Section(report, ReportTexts.LogSection);
        Assert.Contains(log, l => l.Contains("51AB00000003"));
        Assert.Contains(log, l => l.StartsWith(DateTime.Now.ToString("yyyy-", System.Globalization.CultureInfo.InvariantCulture))); // when
    }

    [AvaloniaTheory]
    [InlineData("F,,,7C1E09A4,1,0", "Rig Profile: none", "Revision: none")]
    [InlineData("ERR,10", "", "")] // firmware without profiles
    public async Task A_box_without_a_Rig_Profile_says_so(string answer, string first, string second)
    {
        using var box = Box("FW-REPORT5");
        box.Answers[":57#"] = answer;
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        string[] profile = Section(await Save(rig, Show(rig)), "Active Rig Profile");
        if (answer.StartsWith("ERR")) first = BoxError.Describe(BoxError.UnknownCommand);
        Assert.Equal([first, second], profile.Take(2));
    }

    [AvaloniaFact]
    public async Task A_box_that_is_lost_while_its_Rig_Profile_is_read_says_so()
    {
        using var box = Box("FW-REPORT6");
        box.Swallows = c =>
        {
            if (c == ":57#") box.Silent = true;
            return box.Silent;
        };
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        string report = await Save(rig, Show(rig));
        Assert.Equal([ReportTexts.NotAnswered, ""], Section(report, "Active Rig Profile"));
        Assert.Contains("Serial number: " + Serial, Section(report, ReportTexts.IdentitySection));
    }

    [AvaloniaFact]
    public async Task Without_a_box_the_report_still_has_the_log()
    {
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        rig.Log.Write("something odd");
        string report = await Save(rig, page);
        Assert.Contains(ReportTexts.NoBox, Section(report, ReportTexts.IdentitySection));
        Assert.Contains(Section(report, ReportTexts.LogSection), l => l.EndsWith("something odd"));
    }

    [AvaloniaFact]
    public async Task The_report_about_a_lost_box_marks_the_last_values_as_old()
    {
        using var box = Box("FW-REPORT2");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        LogViewModel page = Show(rig);
        box.Silent = true;
        await Rig.Until(() => !rig.Shell.IsConnected, "the loss");
        string report = await Save(rig, page);
        Assert.Contains("Serial number: " + Serial, Section(report, ReportTexts.IdentitySection));
        Assert.Contains(Section(report, ReportTexts.IdentitySection), l => l.StartsWith("Connection: Reconnecting. "));
        string[] status = Section(report, ReportTexts.StatusSection);
        Assert.StartsWith(StatusTexts.ConnectionLost + " These are the last values, from ", status[0]);
        Assert.Contains("Last error: 13", status);
        Assert.Contains("    " + StatusTexts.Explain(BoxFaults.PowerOutput2, PowerOutputState.Overcurrent), status);
        Assert.Contains(ReportTexts.NotConnected, Section(report, ReportTexts.SettingSection));
        Assert.Contains(ReportTexts.NotConnected, Section(report, StatusTexts.ResetSection));
        Assert.Contains(ReportTexts.NotConnected, Section(report, "Active Rig Profile"));
    }

    /// <summary>The news of a loss comes to the UI thread a moment later than the loss itself. Nothing gets there while this test holds it.</summary>
    [AvaloniaFact]
    public async Task The_log_in_the_report_has_a_loss_that_the_window_does_not_know_yet()
    {
        using var box = Box("FW-REPORT7");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await rig.UntilConnected();
        box.Silent = true;
        Assert.True(SpinWait.SpinUntil(() => !rig.Link.Snapshot!.IsConnected, Protocol.Tests.Waiting.LimitMs));
        Assert.True(rig.Shell.IsConnected);
        Task<string> report = Report.MakeAsync(rig.Link, rig.Log);
        Assert.True(report.IsCompleted); // so nothing else ran in between
        Assert.Contains(Section(await report, ReportTexts.LogSection), l => l.Contains(": Reconnecting"));

        await Rig.Until(() => !rig.Shell.IsConnected, "the news");
        string[] told = [.. rig.Log.Lines.Where(l => l.Contains(": Reconnecting")).Select(l => l[l.IndexOf(box.Address)..])];
        Assert.Equal(told.Distinct(), told); // not twice. After a while there is another reason, which is news (#500)
    }

    /// <summary>Of Windows, or a DBusException on Linux. Nothing that the desktop throws may end the app.</summary>
    [AvaloniaFact]
    public async Task An_error_of_the_desktop_is_told_and_does_not_end_the_app()
    {
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        rig.AskForFile = _ => throw new COMException();
        await ClickSave(rig, page);
        await Rig.Until(() => page.IsResultBad, "the reason");
        Assert.Equal(ReportTexts.NoDialog, page.Result);

        rig.AskForFile = _ => Task.FromResult<ChosenFile?>(new("report.txt", () => throw new COMException()));
        await ClickSave(rig, page);
        await Rig.Until(() => page.Result == ReportTexts.SaveFailed("report.txt"), "the other reason");
        Assert.Equal(2, rig.Log.Lines.Count(l => l.EndsWith("Report not saved: COMException")));
    }

    [AvaloniaFact]
    public async Task A_box_that_is_lost_while_its_settings_are_read_gives_the_rest_of_the_report()
    {
        using var box = Box("FW-REPORT3");
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        await Rig.Until(() => rig.Link.Settings is { List: not null, IsReading: false }, "the readout");
        box.Swallows = c =>
        {
            if (c == ":51,po.2.name#") box.Silent = true;
            return box.Silent;
        };
        LogViewModel page = Show(rig);
        string report = await Save(rig, page);
        string[] settings = Section(report, ReportTexts.SettingSection);
        Assert.Contains("box.name = Garden rig", settings);
        Assert.Contains(settings, l => l.StartsWith("The connection was lost. Not read: "));
        Assert.Contains(Section(report, ReportTexts.LogSection), l => l.Contains("Reconnecting"));
    }

    [AvaloniaFact]
    public async Task A_report_that_is_cancelled_or_cannot_be_written_says_so_and_can_be_tried_again()
    {
        using var folder = new Folder();
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        string? proposed = null;
        rig.AskForFile = name =>
        {
            proposed = name;
            return Task.FromResult<ChosenFile?>(null);
        };
        await ClickSave(rig, page);
        Assert.Matches(@"^UpBox-report-\d{8}-\d{6}\.txt$", proposed);
        Assert.Equal("", page.Result);

        string file = Path.Combine(folder.Path, "not there", "report.txt");
        rig.AskForFile = _ => Chosen(file);
        await ClickSave(rig, page);
        await Rig.Until(() => page.IsResultBad, "the reason");
        Assert.Equal(ReportTexts.SaveFailed(file), page.Result);
        Assert.Contains(rig.Log.Lines, l => l.Contains("Report not saved"));
        Assert.DoesNotContain(rig.Log.Lines, l => l.Contains(folder.Path)); // it would be in the next report

        rig.AskForFile = _ => throw new IOException();
        await ClickSave(rig, page);
        await Rig.Until(() => page.Result == ReportTexts.NoDialog, "the reason");
        await Save(rig, page);
    }

    /// <summary>Such as <c>smb://</c> on Linux. It must not look like a cancel.</summary>
    [AvaloniaFact]
    public async Task A_place_without_a_path_gets_the_report_or_says_that_it_failed()
    {
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        var written = new MemoryStream();
        rig.AskForFile = _ => Task.FromResult<ChosenFile?>(new("report.txt", () => Task.FromResult<Stream>(written)));
        await ClickSave(rig, page);
        await Rig.Until(() => page.Result == ReportTexts.SavedAs("report.txt"), "the report");
        Assert.StartsWith(ReportTexts.Title, System.Text.Encoding.UTF8.GetString(written.ToArray()));

        rig.AskForFile = _ => Task.FromResult<ChosenFile?>(new("report.txt", () => throw new NotSupportedException()));
        await ClickSave(rig, page);
        await Rig.Until(() => page.IsResultBad, "the reason");
        Assert.Equal(ReportTexts.SaveFailed("report.txt"), page.Result);
    }

    [DrawingFact]
    public async Task The_red_theme_draws_the_log_without_green_or_blue()
    {
        await using var rig = new Rig();
        LogViewModel page = Show(rig);
        rig.Shell.Theme = Theme.Red;
        rig.Log.Write("a line");
        rig.AskForFile = _ => throw new IOException(); // a red text
        await ClickSave(rig, page);
        await Rig.Until(() => page.IsResultBad, "the reason");
        await Rig.Until(() => page.Lines.Count > 0, "the line");
        Named<ListBox>(rig, "LogList").SelectedIndex = 0;
        byte red = 0;
        await Rig.Until(() => // the first frame can still be one from before the change
        {
            (red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            return other <= 0x60;
        }, "no green or blue");
        Assert.InRange(red, 200, 255); // something was drawn
    }

    // ---------------------------------------------------------------- the real firmware

    [SimulatorWindowFact]
    public async Task The_report_has_every_setting_of_the_firmware()
    {
        using var simulator = new Protocol.Tests.Simulator();
        await using var rig = new Rig(new(BoxTarget.Simulator(simulator.Address)));
        await rig.UntilConnected();
        LogViewModel page = Show(rig);
        string crc = (await rig.Link.ExecuteAsync(":57#")).Answer.Split(',')[3];
        Assert.True((await rig.Link.ExecuteAsync(":54,Esprit 100,3#")).IsDone);
        Assert.True((await rig.Link.ExecuteAsync(":55," + crc + "#")).IsDone);
        Assert.True((await rig.Link.SetAsync("po.2.name", "Camera")).IsDone);
        await Rig.Until(() => rig.Link.Snapshot!.Get(Polls.Status)!.Value!.Flags.HasFlag(BoxFlags.SettingsNotSaved), "the next status of the box");
        string report = await Save(rig, page);

        IReadOnlyList<SettingInfo> all = (await rig.Link.Session!.Settings.ListAsync()).Value!;
        string[] settings = Section(report, ReportTexts.SettingSection);
        Assert.True(all.Count > 50, all.Count + " settings");
        Assert.All(all, s => Assert.Single(settings, l => l.StartsWith(s.Key + " = ")));
        Assert.Contains("po.2.name = Camera", settings);
        Assert.Equal(["Rig Profile: Esprit 100", "Revision: 3"], Section(report, "Active Rig Profile").Take(2));
        Assert.Contains("Serial number: " + rig.Link.Snapshot!.Identity!.Serial, Section(report, ReportTexts.IdentitySection));
        Assert.Contains("Cause: reset pin; power-on", Section(report, StatusTexts.ResetSection));
        Assert.Contains(BoxText.Describe(BoxFlags.SettingsNotSaved)[0] + ": yes", Section(report, ReportTexts.StatusSection));
        Assert.Contains(Section(report, ReportTexts.LogSection), l => l.Contains(":52,po.2.name,Camera# Done"));
    }
}
