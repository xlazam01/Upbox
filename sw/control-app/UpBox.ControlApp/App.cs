// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Threading;
using UpBox.Protocol;

namespace UpBox.ControlApp;

public class App(Options options) : Application
{
    public App()
        : this(new Options())
    {
    }

    public override void Initialize() => Themes.Install(this);

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData, Environment.SpecialFolderOption.Create), "UpBox");
            var log = new Log(folder);
            var connection = new BoxConnection(Route.Open, log);
            var shell = new ShellViewModel(connection, log, Preferences.Load(folder), theme => Themes.Apply(this, theme), Desktop.Of(() => desktop.MainWindow!),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments, Environment.SpecialFolderOption.DoNotVerify), "UpBox", "profiles"),
                new DfuUtil(options.DfuUtil ?? DfuUtil.Installed, log, TimeSpan.FromSeconds(30), folder));

            var watcher = new BoxWatcher();
            watcher.Appeared += port => Dispatcher.UIThread.Post(() => shell.Boxes.Appeared(port));
            watcher.Disappeared += port => Dispatcher.UIThread.Post(() => shell.Boxes.Disappeared(port));
            watcher.Start();
            _ = WaitingBootloader.WatchAsync(serials => Dispatcher.UIThread.Post(() => shell.Update.ShowWaiting(serials)), log, WaitingBootloader.List, TimeSpan.FromSeconds(1));

            desktop.MainWindow = new MainWindow { DataContext = shell };
            desktop.Exit += (_, _) => connection.Disconnect().Wait(TimeSpan.FromSeconds(6)); // the window is gone already
            shell.Start(options);
        }

        base.OnFrameworkInitializationCompleted();
    }
}
