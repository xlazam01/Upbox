// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;

namespace UpBox.ControlApp;

public partial class DewView : UserControl
{
    /// <summary>Two columns from here on: the longest value of a Dew Channel, "not measured", needs 133 pixels.</summary>
    private const double NarrowBelow = 860;

    public DewView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => Classes.Set("narrow", e.NewSize.Width < NarrowBelow);
    }
}
