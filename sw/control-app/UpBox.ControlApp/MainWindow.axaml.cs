// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;

namespace UpBox.ControlApp;

public partial class MainWindow : Window
{
    public MainWindow() => InitializeComponent();

    protected override void OnClosing(WindowClosingEventArgs e)
    {
        if (e.CloseReason != WindowCloseReason.OSShutdown && DataContext is ShellViewModel shell && !shell.MayClose()) e.Cancel = true;
        base.OnClosing(e);
    }
}
