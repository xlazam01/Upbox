// SPDX-License-Identifier: GPL-3.0-or-later
//
// Control App: standalone control, configuration, diagnostics and firmware update of an
// UpBox, opening the serial port itself (ADR 0002). Avalonia UI for Windows and Linux.

using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Themes.Fluent;

namespace UpBox.ControlApp;

public static class Program
{
    [STAThread]
    public static void Main(string[] args) =>
        AppBuilder.Configure<App>().UsePlatformDetect().StartWithClassicDesktopLifetime(args);
}

public class App : Application
{
    public override void Initialize() => Styles.Add(new FluentTheme());

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            desktop.MainWindow = new Window { Title = "UpBox Control App", Width = 640, Height = 400 };
        }

        base.OnFrameworkInitializationCompleted();
    }
}
