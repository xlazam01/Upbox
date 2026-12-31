// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;

namespace UpBox.ControlApp;

public enum Theme
{
    Light,
    Dark,

    /// <summary>For the telescope at night: no colour has a noticeable green or blue part.</summary>
    Red,
}

/// <summary>
/// The colours of the three themes, from the mock-up of #373. Views use them as <c>{DynamicResource Ink}</c> and so on.
/// The standard controls get theirs from the palette of the Fluent theme.
/// </summary>
public static class Themes
{
    private static readonly Dictionary<Theme, (string Name, string Colour)[]> Colours = new()
    {
        [Theme.Light] =
        [
            ("Page", "#eceeea"), ("Panel", "#ffffff"), ("Ink", "#17201c"), ("Dim", "#5b6761"), ("Line", "#cdd3ce"), ("Selected", "#dfe8e2"),
            ("Good", "#0b7a4b"), ("Warn", "#915500"), ("Bad", "#b3201c"), ("BadPanel", "#fbe3e0"), ("OnBad", "#ffffff"),
        ],
        [Theme.Dark] =
        [
            ("Page", "#141817"), ("Panel", "#1e2422"), ("Ink", "#e6ece8"), ("Dim", "#9aa7a0"), ("Line", "#36403b"), ("Selected", "#2a3430"),
            ("Good", "#2fa873"), ("Warn", "#e5a63c"), ("Bad", "#ff7b70"), ("BadPanel", "#43201d"), ("OnBad", "#1e2422"),
        ],
        [Theme.Red] =
        [
            ("Page", "#080000"), ("Panel", "#140202"), ("Ink", "#e0362c"), ("Dim", "#b32b22"), ("Line", "#481009"), ("Selected", "#2a0503"),
            ("Good", "#e0362c"), ("Warn", "#f0473b"), ("Bad", "#ff5a4d"), ("BadPanel", "#3a0704"), ("OnBad", "#140202"),
        ],
    };

    /// <summary>
    /// For the lines of a chart, in a fixed order: neighbours can be told apart with each kind of colour blindness. In the
    /// red theme all are red, so they differ by dashes and brightness.
    /// </summary>
    public static readonly IReadOnlyDictionary<Theme, IReadOnlyList<(string Colour, double[]? Dashes)>> LineLooks = new Dictionary<Theme, IReadOnlyList<(string, double[]?)>>
    {
        [Theme.Light] = [("#257de0", null), ("#f47230", null), ("#00b894", null), ("#f2a600", null), ("#ee7fac", null), ("#008a17", null), ("#6a4ce2", null), ("#ec4647", null)],
        [Theme.Dark] = [("#338ced", null), ("#e76624", null), ("#00a888", null), ("#d28e05", null), ("#e24d8b", null), ("#0aac23", null), ("#9887ef", null), ("#eb6263", null)],
        [Theme.Red] =
        [
            ("#ff5a4d", null), ("#ff5a4d", [4, 2]), ("#c0271e", null), ("#c0271e", [4, 2]), ("#ff5a4d", [1, 1.5]), ("#c0271e", [1, 1.5]),
            ("#ff5a4d", [6, 1.5, 1, 1.5]), ("#c0271e", [6, 1.5, 1, 1.5]),
        ],
    };

    /// <param name="variant">The one that a control has now.</param>
    public static (string Colour, double[]? Dashes) LineLook(ThemeVariant variant, int look) =>
        LineLooks[variant == RedVariant ? Theme.Red : variant == ThemeVariant.Dark ? Theme.Dark : Theme.Light][look];

    public static Color Colour(Theme theme, string name) => Color.Parse(Colours[theme].First(c => c.Name == name).Colour);

    /// <summary>Red is a dark theme with other colours, also for the title bar of the window.</summary>
    private static readonly ThemeVariant RedVariant = new("Red", ThemeVariant.Dark);

    /// <summary>Once, at the start of the app.</summary>
    public static void Install(Application app)
    {
        var fluent = new FluentTheme();
        fluent.Palettes[ThemeVariant.Light] = Palette(Theme.Light);
        fluent.Palettes[ThemeVariant.Dark] = Palette(Theme.Dark);
        app.Styles.Add(fluent);
        foreach (Theme theme in Enum.GetValues<Theme>())
        {
            var own = new ResourceDictionary();
            foreach ((string name, string colour) in Colours[theme]) own[name] = new SolidColorBrush(Color.Parse(colour));
            if (theme == Theme.Red) own.MergedDictionaries.Add(new RedFluentColours());
            app.Resources.ThemeDictionaries[Variant(theme)] = own;
        }
    }

    public static void Apply(Application app, Theme theme) => app.RequestedThemeVariant = Variant(theme);

    private static ThemeVariant Variant(Theme theme) => theme switch
    {
        Theme.Light => ThemeVariant.Light,
        Theme.Dark => ThemeVariant.Dark,
        _ => RedVariant,
    };

    private static ColorPaletteResources Palette(Theme theme) =>
        new() { Accent = Colour(theme, "Good"), RegionColor = Colour(theme, "Page"), ErrorText = Colour(theme, "Bad") };

    private static ColorPaletteResources RedPalette()
    {
        Color ink = Colour(Theme.Red, "Ink"), dim = Colour(Theme.Red, "Dim"), line = Colour(Theme.Red, "Line"),
            selected = Colour(Theme.Red, "Selected"), panel = Colour(Theme.Red, "Panel"), page = Colour(Theme.Red, "Page");
        return new()
        {
            Accent = Color.Parse("#a81c13"), RegionColor = page, ErrorText = Colour(Theme.Red, "Bad"),
            BaseHigh = ink, BaseMediumHigh = ink, BaseMedium = dim, BaseMediumLow = dim, BaseLow = line,
            AltHigh = page, AltMediumHigh = page, AltMedium = page, AltMediumLow = page, AltLow = page,
            ListLow = selected, ListMedium = line,
            ChromeWhite = ink, ChromeHigh = line, ChromeMedium = panel, ChromeMediumLow = panel, ChromeLow = panel, ChromeAltLow = ink,
            ChromeGray = dim, ChromeDisabledHigh = line, ChromeDisabledLow = dim,
            ChromeBlackHigh = page, ChromeBlackMedium = page, ChromeBlackMediumLow = page, ChromeBlackLow = page,
        };
    }

    /// <summary>
    /// The colours of the standard controls for the red theme. Fluent takes a palette for light and dark only, so these
    /// come from a second Fluent theme whose dark palette is red. Only colours: a changed control template would build
    /// the controls again, and a drop-down list that was open before cannot be opened after that.
    /// </summary>
    private sealed class RedFluentColours : ResourceProvider
    {
        private readonly StyledElement red = new();

        public RedFluentColours()
        {
            var fluent = new FluentTheme();
            fluent.Palettes[ThemeVariant.Dark] = RedPalette();
            red.Styles.Add(fluent);
        }

        public override bool HasResources => true;

        public override bool TryGetResource(object key, ThemeVariant? theme, out object? value)
        {
            if (red.TryGetResource(key, ThemeVariant.Dark, out value) && value is IBrush or Color) return true;
            value = null;
            return false;
        }
    }
}
