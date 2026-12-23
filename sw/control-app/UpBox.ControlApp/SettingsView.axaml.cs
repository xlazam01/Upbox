// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;

namespace UpBox.ControlApp;

public partial class SettingsView : UserControl
{
    private const double NarrowBelow = 760;

    public SettingsView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => Classes.Set("narrow", e.NewSize.Width < NarrowBelow);
    }
}
