// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Threading;

namespace UpBox.ControlApp;

public partial class ProfilesView : UserControl
{
    private const double NarrowBelow = 760;

    public ProfilesView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => Classes.Set("narrow", e.NewSize.Width < NarrowBelow);
        NamePanel.PropertyChanged += (_, e) =>
        {
            if (e.Property != IsVisibleProperty || !NamePanel.IsVisible) return;
            Dispatcher.UIThread.Post(() => // it can get the focus only after the layout
            {
                NameBox.Focus();
                NameBox.SelectAll();
            }, DispatcherPriority.Background);
        };
    }
}
