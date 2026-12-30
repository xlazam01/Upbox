// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Media;
using Avalonia.VisualTree;

namespace UpBox.ControlApp;

/// <summary>Draws the lines of a <see cref="ChartGroup"/> over the last hour.</summary>
public sealed class TimeChart : Control
{
    public static readonly StyledProperty<ChartGroup?> GroupProperty = AvaloniaProperty.Register<TimeChart, ChartGroup?>(nameof(Group));

    private const double Left = 46, Right = 10, Top = 6, Bottom = 20, LabelSize = 12;
    private const long ShortestSpan = 300; // s, so that the first minutes are not a dot at the edge

    static TimeChart() => AffectsRender<TimeChart>(GroupProperty);

    public TimeChart() => ActualThemeVariantChanged += (_, _) => InvalidateVisual();

    public ChartGroup? Group
    {
        get => GetValue(GroupProperty);
        set => SetValue(GroupProperty, value);
    }

    private Rect Plot => new(Left, Top, Math.Max(1, Bounds.Width - Left - Right), Math.Max(1, Bounds.Height - Top - Bottom));

    /// <summary>The time at the left and right edge, in seconds since 1970.</summary>
    public static (long From, long To) Range(LastHour hour)
    {
        long to = hour.TimeOf(hour.Count - 1).ToUnixTimeSeconds();
        return (Math.Min(hour.TimeOf(0).ToUnixTimeSeconds(), to - ShortestSpan), to);
    }

    /// <summary>A scale of round numbers that has both values.</summary>
    public static (double Low, double High, double Step) Scale(double low, double high)
    {
        double raw = (high - low) / 5, power = Math.Pow(10, Math.Floor(Math.Log10(raw)));
        double step = power * (raw / power) switch { <= 1 => 1, <= 2 => 2, <= 5 => 5, _ => 10 };
        return (Math.Floor(low / step + 1e-6) * step, Math.Ceiling(high / step - 1e-6) * step, step);
    }

    protected override void OnPropertyChanged(AvaloniaPropertyChangedEventArgs change)
    {
        base.OnPropertyChanged(change);
        if (change.Property != GroupProperty || !this.IsAttachedToVisualTree()) return;
        if (change.OldValue is ChartGroup before) before.Changed -= InvalidateVisual;
        if (change.NewValue is ChartGroup now) now.Changed += InvalidateVisual;
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        if (Group != null) Group.Changed += InvalidateVisual;
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnDetachedFromVisualTree(e);
        if (Group != null) Group.Changed -= InvalidateVisual; // the page lives longer than its view
    }

    protected override void OnPointerMoved(PointerEventArgs e)
    {
        base.OnPointerMoved(e);
        if (Group is not { Hour.Count: > 0 } group) return;
        double part = (e.GetPosition(this).X - Plot.X) / Plot.Width;
        (long from, long to) = Range(group.Hour);
        group.Point(part is < 0 or > 1 ? null : DateTimeOffset.FromUnixTimeSeconds(from + (long)Math.Round(part * (to - from))));
    }

    protected override void OnPointerExited(PointerEventArgs e)
    {
        base.OnPointerExited(e);
        Group?.Point(null);
    }

    public override void Render(DrawingContext context)
    {
        context.FillRectangle(Brushes.Transparent, new(Bounds.Size)); // for the mouse
        if (Group is not { Hour.Count: > 0 } group || Bounds.Width < Left + Right + 20 || Bounds.Height < Top + Bottom + 20) return;
        Rect plot = Plot;
        context.FillRectangle(Brush("Panel"), plot);
        IBrush dim = Brush("Dim");
        var grid = new Pen(Brush("Line"));
        (long from, long to) = Range(group.Hour);
        (double low, double high, double step) = ScaleOf(group);

        string format = "F" + Math.Max(0, (int)-Math.Floor(Math.Log10(step) + 1e-6)).ToString(CultureInfo.InvariantCulture);
        for (int i = 0; low + i * step <= high + step / 2; i++)
        {
            double value = low + i * step, y = Y(value);
            context.DrawLine(grid, new(plot.Left, y), new(plot.Right, y));
            FormattedText label = Label((Math.Abs(value) < step / 2 ? 0 : value).ToString(format, CultureInfo.InvariantCulture), dim);
            context.DrawText(label, new(plot.Left - 6 - label.Width, y - label.Height / 2));
        }

        foreach (long time in TimesFor(from, to, plot.Width))
        {
            context.DrawLine(grid, new(X(time), plot.Top), new(X(time), plot.Bottom));
            FormattedText label = Label(DateTimeOffset.FromUnixTimeSeconds(time).ToLocalTime().ToString("HH:mm", CultureInfo.InvariantCulture), dim);
            context.DrawText(label, new(Math.Clamp(X(time) - label.Width / 2, 0, Bounds.Width - label.Width), plot.Bottom + 3));
        }

        using (context.PushClip(plot.Inflate(1)))
        {
            var mark = new Pen(dim, 1.5, new DashStyle([4, 3], 0));
            for (int row = 0; row < group.Hour.Count; row++)
            {
                if (group.Hour.NoteOf(row) != RowNote.ConnectedAgain) continue;
                double x = X(group.Hour.TimeOf(row).ToUnixTimeSeconds());
                context.DrawLine(mark, new(x, plot.Top), new(x, plot.Bottom));
            }

            foreach (ChartLine line in group.Lines)
            {
                if (line.IsShown) DrawLine(context, group.Hour, line, X, Y);
            }

            if (group.Pointed is { } pointed)
                context.DrawLine(new Pen(Brush("Ink")), new(X(pointed.ToUnixTimeSeconds()), plot.Top), new(X(pointed.ToUnixTimeSeconds()), plot.Bottom));
        }

        double X(long time) => plot.Left + (time - from) * plot.Width / (to - from);
        double Y(double value) => plot.Bottom - (value - low) * plot.Height / (high - low);
    }

    private static (double Low, double High, double Step) ScaleOf(ChartGroup group)
    {
        double low = double.PositiveInfinity, high = double.NegativeInfinity;
        foreach (ChartLine line in group.Lines)
        {
            if (!line.IsShown) continue;
            for (int row = 0; row < group.Hour.Count; row++)
            {
                float value = group.Hour.Get(row, line.Column);
                if (float.IsNaN(value)) continue;
                low = Math.Min(low, value);
                high = Math.Max(high, value);
            }
        }

        if (group.LeastSpan is not { } span) return Scale(Math.Min(low, group.Least.Low), Math.Max(high, group.Least.High));
        if (low > high) (low, high) = (0, 0);
        double more = Math.Max(0, span - (high - low)) / 2;
        return Scale(low - more, high + more);
    }

    /// <summary>Round local times, as many as there is room for.</summary>
    private static IEnumerable<long> TimesFor(long from, long to, double width)
    {
        long step = new long[] { 60, 120, 300, 600, 1200, 1800 }.FirstOrDefault(s => s * width / (to - from) >= 55, 3600);
        long offset = (long)DateTimeOffset.FromUnixTimeSeconds(to).ToLocalTime().Offset.TotalSeconds;
        for (long time = (from + offset + step - 1) / step * step - offset; time <= to; time += step) yield return time;
    }

    /// <summary>
    /// There are more rows than pixels. Of the rows in one pixel it draws the first, the lowest, the highest and the last
    /// value, so that no peak is lost.
    /// </summary>
    private void DrawLine(DrawingContext context, LastHour hour, ChartLine line, Func<long, double> xOf, Func<double, double> yOf)
    {
        (string colour, double[]? dashes) = Themes.LineLook(ActualThemeVariant, line.Look);
        var brush = new SolidColorBrush(Color.Parse(colour));
        var geometry = new StreamGeometry();
        using (StreamGeometryContext path = geometry.Open())
        {
            bool isDrawing = false;
            int points = 0;
            Point last = default;
            double pixel = double.NaN;
            float lowest = 0, highest = 0, latest = 0;
            for (int row = 0; row < hour.Count; row++)
            {
                float value = hour.Get(row, line.Column);
                if (float.IsNaN(value))
                {
                    End();
                    continue;
                }

                double x = Math.Round(xOf(hour.TimeOf(row).ToUnixTimeSeconds()));
                if (isDrawing && x == pixel)
                {
                    (lowest, highest, latest) = (Math.Min(lowest, value), Math.Max(highest, value), value);
                    continue;
                }

                Leave();
                (pixel, lowest, highest, latest) = (x, value, value, value);
                Go(new(x, yOf(value)));
            }

            End();

            void Go(Point to)
            {
                if (isDrawing && to == last) return;
                if (isDrawing) path.LineTo(to);
                else path.BeginFigure(to, false);
                (isDrawing, last) = (true, to);
                points++;
            }

            void Leave() // the pixel
            {
                if (!isDrawing) return;
                if (lowest != highest)
                {
                    Go(new(pixel, yOf(lowest)));
                    Go(new(pixel, yOf(highest)));
                }

                Go(new(pixel, yOf(latest)));
            }

            void End()
            {
                Leave();
                if (!isDrawing) return;
                path.EndFigure(false);
                if (points == 1) context.DrawEllipse(brush, null, last, 1.5, 1.5); // between two gaps
                (isDrawing, points) = (false, 0);
            }
        }

        context.DrawGeometry(null, new Pen(brush, 2, dashes == null ? null : new DashStyle(dashes, 0), PenLineCap.Flat, PenLineJoin.Round), geometry);
    }

    private IBrush Brush(string name) => this.TryFindResource(name, ActualThemeVariant, out object? brush) ? (IBrush)brush! : Brushes.Gray;

    private static FormattedText Label(string text, IBrush brush) =>
        new(text, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, Typeface.Default, LabelSize, brush);
}

/// <summary>A piece of a line, for the legend.</summary>
public sealed class LineSample : Control
{
    public static readonly StyledProperty<int> LookProperty = AvaloniaProperty.Register<LineSample, int>(nameof(Look));

    static LineSample() => AffectsRender<LineSample>(LookProperty);

    public LineSample() => ActualThemeVariantChanged += (_, _) => InvalidateVisual();

    public int Look
    {
        get => GetValue(LookProperty);
        set => SetValue(LookProperty, value);
    }

    public override void Render(DrawingContext context)
    {
        (string colour, double[]? dashes) = Themes.LineLook(ActualThemeVariant, Look);
        double y = Bounds.Height / 2;
        context.DrawLine(new Pen(new SolidColorBrush(Color.Parse(colour)), 3, dashes == null ? null : new DashStyle(dashes, 0)), new(0, y), new(Bounds.Width, y));
    }
}
