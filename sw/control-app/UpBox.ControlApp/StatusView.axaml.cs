// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;

namespace UpBox.ControlApp;

public partial class StatusView : UserControl
{
    private const double NarrowBelow = 760;

    public StatusView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => Classes.Set("narrow", e.NewSize.Width < NarrowBelow);
    }
}
