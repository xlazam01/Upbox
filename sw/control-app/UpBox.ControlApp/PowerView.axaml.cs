// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;

namespace UpBox.ControlApp;

public partial class PowerView : UserControl
{
    public static readonly StyledProperty<int> OutputColumnsProperty = AvaloniaProperty.Register<PowerView, int>(nameof(OutputColumns), 1);

    /// <summary>Side by side from here on: narrower cards would have too few words in a line.</summary>
    private const double NarrowBelow = 860;

    public PowerView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => OutputColumns = e.NewSize.Width < NarrowBelow ? 1 : 3;
        KeyDown += (_, e) => // not IsCancel at the buttons: the first of them would take the key, also one that is not visible
        {
            if (e.Key == Key.Escape) (DataContext as PowerViewModel)?.CancelQuestions();
        };
    }

    /// <summary>How many Power Outputs are side by side.</summary>
    public int OutputColumns
    {
        get => GetValue(OutputColumnsProperty);
        set => SetValue(OutputColumnsProperty, value);
    }
}
