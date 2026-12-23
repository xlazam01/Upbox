// SPDX-License-Identifier: GPL-3.0-or-later
//
// Control App: standalone control, configuration, diagnostics and firmware update of an UpBox (#297).
// Avalonia UI for Windows and Linux. All traffic with the box goes through UpBox.Protocol.

using Avalonia;

namespace UpBox.ControlApp;

public static class Program
{
    [STAThread]
    public static void Main(string[] args) =>
        AppBuilder.Configure(() => new App(Options.Parse(args))).UsePlatformDetect().WithInterFont().StartWithClassicDesktopLifetime(args);
}
