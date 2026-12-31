// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;

namespace UpBox.ControlApp;

public partial class ChartView : UserControl
{
    public ChartView()
    {
        InitializeComponent();
        // the charts share the height of the window, and a low one is scrolled
        Scroller.SizeChanged += (_, e) => Charts.MinHeight = e.NewSize.Height;
    }
}
