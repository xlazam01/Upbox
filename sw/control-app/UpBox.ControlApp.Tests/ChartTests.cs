// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The page with the chart, and its file (#380). What it has collected is tested in <see cref="HourTests"/>.</summary>
public class ChartTests
{
    private static readonly DateTimeOffset Start = new(2026, 12, 30, 20, 0, 0, TimeSpan.Zero);

    // ---------------------------------------------------------------- the file

    [Theory]
    [InlineData("cs-CZ", ";", ",")]
    [InlineData("de-DE", ";", ",")]
    [InlineData("en-US", ",", ".")]
    [InlineData("en-GB", ",", ".")]
    public void The_file_has_the_separators_of_the_computer(string culture, string separator, string point)
    {
        string[] rows = Table(CultureInfo.GetCultureInfo(culture));
        Assert.Equal(string.Join(separator, "Time", "Input [A]", "Air [°C]", "Dew Channel 1 [%]", "Note"), rows[0]);
        Assert.Equal(string.Join(separator, Local(0), "3" + point + "422", "-1" + point + "5", "45", ""), rows[1]);
        Assert.Equal(string.Join(separator, Local(1), "", "", "", "not connected"), rows[2]);
        string note = "connected again, the box may have restarted";
        Assert.Equal(string.Join(separator, Local(60), "0" + point + "000", "", "0", separator == "," ? "\"" + note + "\"" : note), rows[3]);
        Assert.Equal(("", 5), (rows[4], rows.Length));
    }

    [Fact]
    public void A_spreadsheet_can_read_the_file_with_any_regional_settings()
    {
        foreach (CultureInfo culture in CultureInfo.GetCultures(CultureTypes.AllCultures))
        {
            string point = culture.NumberFormat.NumberDecimalSeparator, header = Table(culture)[0], first = Table(culture)[1];
            string separator = header["Time".Length..header.IndexOf("Input", StringComparison.Ordinal)];
            Assert.True(separator != point && separator != "", culture.Name);
            Assert.Equal(["3" + point + "422", "-1" + point + "5"], first.Split(separator)[1..3]);
        }

        // the user can choose the same sign for both in Windows
        var same = (CultureInfo)CultureInfo.GetCultureInfo("cs-CZ").Clone();
        same.TextInfo.ListSeparator = ",";
        Assert.StartsWith("Time;", Table(same)[0]);
    }

    [Fact]
    public void A_name_with_the_separator_or_a_quote_stays_in_its_cell()
    {
        var hour = new LastHour(1);
        hour.Add(Start, [1]);
        var group = new ChartGroup("Current", "A", "0.00", "0.000", hour);
        string table = HourTable.Write(hour, [new(group, 0, 0, ChartTexts.Named("po.2.name", "Cam; \"big\""), "O1")], CultureInfo.GetCultureInfo("cs-CZ"));
        Assert.StartsWith("Time;\"Power Output 2 (Cam; \"\"big\"\") [A]\";Note\r\n", table);
    }

    private static string[] Table(CultureInfo culture)
    {
        var hour = new LastHour(3);
        hour.Add(Start, [3.422f, -1.5f, 45]);
        hour.Break(RowNote.NotConnected);
        hour.Add(Start.AddSeconds(60), [0, float.NaN, 0], RowNote.ConnectedAgain);
        ChartGroup current = new("Current", "A", "0.00", "0.000", hour), temperature = new("Temperature", "°C", "0.0", "0.0", hour), level = new("Level", "%", "0", "0", hour);
        return HourTable.Write(hour, [new(current, 0, 0, "Input"), new(temperature, 1, 0, "Air"), new(level, 2, 0, "Dew Channel 1")], culture).Split("\r\n");
    }

    private static string Local(int second) => Start.AddSeconds(second).ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture);

    // ---------------------------------------------------------------- the page

    [AvaloniaFact]
    public async Task The_page_has_a_chart_for_each_unit_with_the_values_of_the_box()
    {
        using var box = new PowerBox();
        await using Rig rig = await Open(box);
        ChartViewModel page = PageOf(rig);
        Assert.Equal(["boxes", "power", "dew", "chart"], rig.Shell.Pages.Take(4).Select(p => p.Key));
        await Rig.Until(() => Lines(page).Any(l => l.Title == "O1, Power Output 2 (Camera)"), "the name");
        Assert.Contains(Lines(page), l => l.Name == "Power Output 2 (Camera)"); // in the file
        Assert.Equal(["Current, A", "Temperature, °C", "Level, %"], page.Groups.Select(g => g.Title));
        Assert.Equal(["Input", "H, Power Output 1 (Host Output)", "O1, Power Output 2 (Camera)", "O2, Power Output 3"], page.Groups[0].Lines.Select(l => l.Title));
        Assert.Equal(["Air", "Dew point", "Dew Probe 1", "Dew Probe 2", "Inside the box", "Processor"], page.Groups[1].Lines.Select(l => l.Title));
        Assert.Equal(["Dew Channel 1", "Dew Channel 2"], page.Groups[2].Lines.Select(l => l.Title)); // no fan is fitted
        Assert.Equal(["Inside the box", "Processor"], Lines(page).Where(l => !l.IsShown).Select(l => l.Title));
        Assert.Equal(["2.50 A", "1.25 A", "1.25 A", "0.00 A"], page.Groups[0].Lines.Select(l => l.Value));
        Assert.Equal(["4.8 °C", "2.8 °C", "6.4 °C", DewTexts.NotKnown, "31.2 °C", "41.2 °C"], page.Groups[1].Lines.Select(l => l.Value));

        rig.Window.UpdateLayout();
        Assert.Equal(3, rig.Window.GetVisualDescendants().OfType<TimeChart>().Count());
        CheckBox input = rig.Window.GetVisualDescendants().OfType<CheckBox>().First(c => c.DataContext == page.Groups[0].Lines[0]);
        rig.Click(input);
        Assert.False(page.Groups[0].Lines[0].IsShown);
    }

    [AvaloniaFact]
    public async Task It_collects_while_another_page_is_open_and_asks_the_box_nothing_more()
    {
        using var box = new PowerBox();
        await using Rig rig = await Open(box, "boxes");
        ChartViewModel page = PageOf(rig);
        await Rig.Until(() => page.Recorder.Hour.Count >= 3, "three seconds");
        Assert.DoesNotContain(box.Box.Received.Where(c => !c.StartsWith(":5", StringComparison.Ordinal)).Distinct(),
            c => c is not (":25#" or ":32#" or ":33#" or ":40#" or ":60#" or ":63#" or ":65#" or ":88#" or ":90#"));
        rig.Shell.SelectedPage = page;
        Assert.True(page.HasValues);
    }

    [AvaloniaFact]
    public async Task The_legend_shows_the_values_under_the_mouse()
    {
        using var box = new PowerBox();
        await using Rig rig = await Open(box);
        ChartViewModel page = PageOf(rig);
        Fill(page.Recorder, 3600, s => s < 1800 ? 1 : 2);
        rig.Window.UpdateLayout();
        TimeChart chart = rig.Window.GetVisualDescendants().OfType<TimeChart>().First();
        ChartLine input = page.Groups[0].Lines[0];
        rig.Window.MouseMove(chart.TranslatePoint(new(chart.Bounds.Width * 0.25, 40), rig.Window)!.Value);
        Assert.Equal("1.00 A", input.Value);
        Assert.Matches(@"^At [0-9]{2}:[0-9]{2}:[0-9]{2}$", page.Time);
        rig.Window.MouseMove(chart.TranslatePoint(new(chart.Bounds.Width * 0.75, 40), rig.Window)!.Value);
        Assert.Equal("2.00 A", input.Value);

        // the chart goes on under the mouse, which stays where it is
        DateTimeOffset pointed = page.Groups[0].Pointed!.Value;
        page.Recorder.Clock = () => DateTimeOffset.UtcNow.AddSeconds(60);
        page.Recorder.Record();
        Assert.InRange((page.Groups[0].Pointed!.Value - pointed).TotalSeconds, 55, 75);
        rig.Window.MouseMove(new(5, 5));
        Assert.Equal("", page.Time);
    }

    [AvaloniaFact]
    public async Task After_a_loss_the_chart_stays_and_says_so()
    {
        using var box = new PowerBox();
        await using Rig rig = await Open(box);
        ChartViewModel page = PageOf(rig);
        await Rig.Until(() => page.Groups[0].Lines.Count > 0 && page.Groups[0].Lines[0].Value == "2.50 A", "a value");
        box.Box.HangsUp = _ => true;
        await Rig.Until(() => page.Message.StartsWith(StatusTexts.ConnectionLost, StringComparison.Ordinal), "the loss");
        Assert.True(page.HasValues);
        Assert.Equal("2.50 A", page.Groups[0].Lines[0].Value);
        box.Box.HangsUp = _ => false;
        await Rig.Until(() => page.HasMark, "the box again");
        Assert.Equal("", page.Message);

        await rig.Link.Disconnect();
        Assert.StartsWith(ChartTexts.NotConnected, page.Message);
        Assert.Equal("2.50 A", page.Groups[0].Lines[0].Value);
        Assert.True(page.SaveCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task Without_a_box_there_is_nothing_to_save()
    {
        await using var rig = new Rig(new(Page: "chart"));
        ChartViewModel page = PageOf(rig);
        Assert.Equal(DewTexts.NeedsABox, page.Message);
        Assert.False(page.SaveCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task The_file_has_all_lines_and_a_failure_is_told()
    {
        using var folder = new Folder();
        using var box = new PowerBox();
        await using Rig rig = await Open(box);
        ChartViewModel page = PageOf(rig);
        await Rig.Until(() => Lines(page).Any(l => l.Title == "O1, Power Output 2 (Camera)"), "the name");
        page.Groups[0].Lines[0].IsShown = false;
        string? proposed = null;
        string file = Path.Combine(folder.Path, "table.csv");
        rig.AskForFile = name =>
        {
            proposed = name;
            return Task.FromResult<ChosenFile?>(new(file, () => Task.FromResult<Stream>(File.Create(file))));
        };
        rig.Click(ChartTexts.Save);
        await Rig.Until(() => page.Result == ReportTexts.SavedAs(file), "the file");
        Assert.Matches(@"^UpBox-chart-\d{8}-\d{6}\.csv$", proposed);
        Assert.Equal([0xEF, 0xBB, 0xBF], File.ReadAllBytes(file)[..3]);
        string header = File.ReadLines(file).First();
        Assert.All(Lines(page), l => Assert.Contains(l.Name + " [" + l.Group.Unit + "]", header));

        rig.AskForFile = _ => Task.FromResult<ChosenFile?>(new(file, () => throw new IOException()));
        rig.Click(ChartTexts.Save);
        await Rig.Until(() => page.IsResultBad, "the reason");
        Assert.Equal(ChartTexts.SaveFailed(file), page.Result);
        Assert.DoesNotContain(rig.Log.Lines, l => l.Contains(folder.Path));

        rig.AskForFile = _ => throw new IOException();
        rig.Click(ChartTexts.Save);
        await Rig.Until(() => page.Result == ReportTexts.NoDialog, "the reason");
        rig.AskForFile = _ => Task.FromResult<ChosenFile?>(null);
        rig.Click(ChartTexts.Save);
        Assert.Equal("", page.Result);
    }

    // ---------------------------------------------------------------- other ways to the box

    [AvaloniaFact]
    public async Task Through_the_driver_it_is_the_same()
    {
        using var box = new PowerBox();
        var driver = new FakeDriver(box.Address);
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "chart"), open: driver.Open);
        ChartViewModel page = PageOf(rig);
        await Rig.Until(() => page.Groups[0].Lines.Select(l => l.Value).SequenceEqual(["2.50 A", "1.25 A", "1.25 A", "0.00 A"]), "the currents");
        await Rig.Until(() => page.Groups[1].Lines[0].Value == "4.8 °C" && page.Groups[2].Lines.Count == 2, "what the driver does not ask by itself");
        Assert.False(page.HasMark);
        box.Restart();
        await Rig.Until(() => page.HasMark, "the restart");
    }

    [SimulatorWindowFact]
    public async Task The_firmware_gives_a_value_for_each_line_that_it_measures()
    {
        using var simulator = new Protocol.Tests.Simulator();
        await using var rig = new Rig(new(BoxTarget.Simulator(simulator.Address), "chart"));
        ChartViewModel page = PageOf(rig);
        await Rig.Until(() => page.Groups[0].Lines.Count == 4 && page.Groups[0].Lines.All(l => l.Value.EndsWith(" A", StringComparison.Ordinal)), "the currents");
        Assert.Equal([DewTexts.NotKnown, DewTexts.NotKnown], page.Groups[1].Lines.Take(2).Select(l => l.Value)); // no Ambient Sensor
        Assert.Equal(["25.0 °C", "35.0 °C"], page.Groups[1].Lines.TakeLast(2).Select(l => l.Value));
        Assert.Equal(["0 %", "0 %"], page.Groups[2].Lines.Select(l => l.Value));
    }

    // ---------------------------------------------------------------- drawing

    [Theory]
    [InlineData(0, 0.5, 0, 0.5, 0.1)]
    [InlineData(0, 5.3, 0, 6, 2)]
    [InlineData(0, 100, 0, 100, 20)]
    [InlineData(-3.2, 8.1, -5, 10, 5)]
    [InlineData(5.5, 10.5, 5, 11, 1)]
    public void A_scale_has_round_numbers(double low, double high, double bottom, double top, double step)
    {
        (double Low, double High, double Step) scale = TimeChart.Scale(low, high);
        Assert.Equal((bottom, top, step), (Math.Round(scale.Low, 6), Math.Round(scale.High, 6), Math.Round(scale.Step, 6)));
    }

    [DrawingFact]
    public async Task The_red_theme_draws_the_chart_without_green_or_blue()
    {
        using var box = new PowerBox();
        await using Rig rig = await Open(box);
        ChartViewModel page = PageOf(rig);
        Fill(page.Recorder, 3600, s => s % 100 / 10f);
        rig.Shell.Theme = Theme.Red;
        foreach (ChartLine line in Lines(page)) line.IsShown = true;
        byte red = 0;
        await Rig.Until(() => // the first frame can still be one from before the change
        {
            (red, byte other) = ThemeTests.Brightest(rig.Window.CaptureRenderedFrame()!);
            return other <= 0x60;
        }, "no green or blue");
        Assert.InRange(red, 200, 255);
    }

    [Fact]
    public void The_lines_can_be_seen_and_told_apart_in_every_theme()
    {
        foreach (Theme theme in Enum.GetValues<Theme>())
        {
            Assert.Equal(8, Themes.LineLooks[theme].Select(l => l.Colour + string.Join(",", l.Dashes ?? [])).Distinct().Count());
        }
    }

    private static async Task<Rig> Open(PowerBox box, string page = "chart")
    {
        var rig = new Rig(new(BoxTarget.Simulator(box.Address), page));
        await rig.UntilConnected();
        await Rig.Until(() => PageOf(rig).Recorder.Hour.Count > 0, "the first row");
        return rig;
    }

    private static ChartViewModel PageOf(Rig rig) => rig.Shell.Pages.OfType<ChartViewModel>().Single();

    private static IEnumerable<ChartLine> Lines(ChartViewModel page) => page.Groups.SelectMany(g => g.Lines);

    /// <summary>So many seconds that end now, with the same value in all columns.</summary>
    private static void Fill(HourRecorder recorder, int seconds, Func<int, float> value)
    {
        recorder.Hour.Clear();
        DateTimeOffset now = DateTimeOffset.UtcNow;
        var row = new float[HourRecorder.Columns];
        for (int s = 0; s < seconds; s++)
        {
            Array.Fill(row, value(s));
            recorder.Hour.Add(now.AddSeconds(s - seconds), row);
        }

        recorder.Record();
    }
}
