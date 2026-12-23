// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.InteropServices;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Headless.XUnit;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using Avalonia.VisualTree;

namespace UpBox.ControlApp.Tests;

public class ThemeTests
{
    [AvaloniaFact]
    public async Task The_theme_changes_at_once_and_is_remembered()
    {
        using var folder = new Folder();
        await using (var rig = new Rig(folder: folder.Path))
        {
            Assert.Equal(Theme.Dark, rig.Shell.Theme);
            ComboBox themes = rig.Window.GetVisualDescendants().OfType<ComboBox>().Single();
            Visual template = themes.GetVisualChildren().Single();
            foreach (Theme theme in new[] { Theme.Light, Theme.Dark, Theme.Red, Theme.Dark, Theme.Red })
            {
                rig.Click(themes);
                Assert.True(themes.IsDropDownOpen);
                rig.Click((Control)themes.ContainerFromItem(theme)!);
                Assert.False(themes.IsDropDownOpen);
                Assert.Equal(theme, rig.Shell.Theme);
                Assert.Equal(Themes.Colour(theme, "Page"), ((ISolidColorBrush)rig.Window.Background!).Color);

                // built again, the list could not be opened any more on Windows
                Assert.Same(template, themes.GetVisualChildren().Single());

                // a colour of the Fluent theme itself
                Color fluent = ((ISolidColorBrush)themes.Foreground!).Color;
                Assert.True((theme == Theme.Red) == (fluent.R > 100 && fluent.G < 0x60), theme + " " + fluent);
            }
        }

        await using (var rig = new Rig(folder: folder.Path)) Assert.Equal(Theme.Red, rig.Shell.Theme);
    }

    [Theory]
    [InlineData("not json")]
    [InlineData("""{"Theme":"Blue"}""")]
    [InlineData("""{"Theme":7,"BoxNames":null}""")]
    public void A_damaged_file_gives_the_defaults(string content)
    {
        using var folder = new Folder();
        File.WriteAllText(Path.Combine(folder.Path, "control-app.json"), content);
        Preferences preferences = Preferences.Load(folder.Path);
        Assert.Equal(Theme.Dark, preferences.Theme);
        Assert.Empty(preferences.BoxNames);
    }

    [Fact]
    public void Texts_can_be_read_in_every_theme()
    {
        foreach (Theme theme in Enum.GetValues<Theme>())
        {
            foreach ((string ink, string paper) in new[]
                     {
                         ("Ink", "Page"), ("Ink", "Panel"), ("Ink", "Selected"), ("Dim", "Panel"), ("Good", "Panel"), ("Warn", "Panel"),
                         ("Bad", "Panel"), ("Bad", "BadPanel"), ("OnBad", "Bad"),
                         ("Dim", "Page"), ("Warn", "Page"), ("Bad", "Page"), ("Warn", "Selected"), ("Bad", "Selected"),
                     })
            {
                double contrast = Contrast(Themes.Colour(theme, ink), Themes.Colour(theme, paper));
                // red on black cannot reach the 4.5 of WCAG for small text without becoming bright
                Assert.True(contrast >= (theme == Theme.Red ? 3 : 4.5), $"{theme}: {ink} on {paper} has a contrast of {contrast:F1}");
            }
        }
    }

    [DrawingFact]
    public async Task The_red_theme_draws_no_green_or_blue()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address)));
        rig.Shell.Theme = Theme.Red;
        await rig.UntilConnected();
        rig.Click(Texts.StopAll);
        await Rig.Until(() => rig.Shell.Notice != Texts.StopSending, "the result");
        ComboBox themes = rig.Window.GetVisualDescendants().OfType<ComboBox>().Single();
        themes.IsDropDownOpen = true;

        (byte red, byte other) = Brightest(rig.Window.CaptureRenderedFrame()!);
        Assert.InRange(red, 200, 255); // something was drawn
        Assert.InRange(other, 0, 0x60);
    }

    private static double Contrast(Color a, Color b)
    {
        double x = Luminance(a), y = Luminance(b);
        return (Math.Max(x, y) + 0.05) / (Math.Min(x, y) + 0.05);

        static double Luminance(Color c) => 0.2126 * Linear(c.R) + 0.7152 * Linear(c.G) + 0.0722 * Linear(c.B);
        static double Linear(byte v) => v / 255.0 <= 0.04045 ? v / 255.0 / 12.92 : Math.Pow((v / 255.0 + 0.055) / 1.055, 2.4);
    }

    internal static (byte Red, byte Other) Brightest(WriteableBitmap frame)
    {
        using ILockedFramebuffer pixels = frame.Lock();
        var bytes = new byte[pixels.RowBytes * pixels.Size.Height];
        Marshal.Copy(pixels.Address, bytes, 0, bytes.Length);
        bool bgra = pixels.Format == PixelFormat.Bgra8888;
        byte red = 0, other = 0;
        for (int i = 0; i < bytes.Length; i += 4)
        {
            red = Math.Max(red, bytes[bgra ? i + 2 : i]);
            other = Math.Max(other, Math.Max(bytes[i + 1], bytes[bgra ? i : i + 2]));
        }

        return (red, other);
    }
}
