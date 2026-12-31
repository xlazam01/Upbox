// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using CommunityToolkit.Mvvm.ComponentModel;

namespace UpBox.ControlApp;

/// <summary>One line of a chart, with its entry in the legend and its column in the file.</summary>
/// <param name="column">In <see cref="HourRecorder.Hour"/>.</param>
/// <param name="look">Which colour, and in the red theme which dashes: see <see cref="Themes.LineLooks"/>. It stays with the line.</param>
/// <param name="code">What is printed on the box at the output, null for none.</param>
public sealed partial class ChartLine(ChartGroup group, int column, int look, string name, string? code = null) : ObservableObject
{
    public ChartGroup Group { get; } = group;

    public int Column { get; } = column;

    public int Look { get; } = look;

    /// <summary>Without what is printed on the box: "Power Output 2 (Camera)".</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(Title))]
    public partial string Name { get; internal set; } = name;

    /// <summary>In the legend and the file: "O1, Power Output 2 (Camera)".</summary>
    public string Title => code is null ? Name : code + ", " + Name;

    /// <summary>The user can hide it.</summary>
    [ObservableProperty]
    public partial bool IsShown { get; set; } = true;

    /// <summary>At the time under the mouse, otherwise the latest one.</summary>
    [ObservableProperty]
    public partial string Value { get; private set; } = DewTexts.NotKnown;

    internal void Show(float value) =>
        Value = float.IsNaN(value) ? DewTexts.NotKnown : value.ToString(Group.LegendFormat, CultureInfo.InvariantCulture) + " " + Group.Unit;

    partial void OnIsShownChanged(bool value) => Group.Redraw();
}

/// <summary>The lines with the same unit, which share one chart.</summary>
public sealed partial class ChartGroup(string name, string unit, string legendFormat, string fileFormat, LastHour hour) : ObservableObject
{
    public string Title { get; } = name + ", " + unit;

    public string Unit { get; } = unit;

    public string LegendFormat { get; } = legendFormat;

    /// <summary>As precise as the box tells it.</summary>
    public string FileFormat { get; } = fileFormat;

    public LastHour Hour { get; } = hour;

    /// <summary>Those that this box has, also hidden ones.</summary>
    [ObservableProperty]
    public partial IReadOnlyList<ChartLine> Lines { get; internal set; } = [];

    /// <summary>The scale has at least these two values, unless a <see cref="LeastSpan"/> is given.</summary>
    public (double Low, double High) Least { get; init; }

    /// <summary>For a scale that need not have 0: at least so much from its bottom to its top.</summary>
    public double? LeastSpan { get; init; }

    /// <summary>The time under the mouse, in any of the charts. Null for none.</summary>
    public DateTimeOffset? Pointed { get; private set; }

    /// <summary>The mouse is so far from the left (0) to the right edge (1) of the chart, or outside.</summary>
    public event Action<double?>? Pointing;

    /// <summary>The chart has to be drawn again.</summary>
    public event Action? Changed;

    public void Point(double? part) => Pointing?.Invoke(part);

    internal void Show(DateTimeOffset? pointed)
    {
        Pointed = pointed;
        Redraw();
    }

    internal void Redraw() => Changed?.Invoke();
}
