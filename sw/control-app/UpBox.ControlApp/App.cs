// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Platform.Storage;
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
            var connection = new BoxConnection(target => target.Open(), log);
            var shell = new ShellViewModel(connection, log, Preferences.Load(folder), theme => Themes.Apply(this, theme), name => AskForFile(desktop.MainWindow!, name));

            var watcher = new BoxWatcher();
            watcher.Appeared += port => Dispatcher.UIThread.Post(() => shell.Boxes.Appeared(port));
            watcher.Disappeared += port => Dispatcher.UIThread.Post(() => shell.Boxes.Disappeared(port));
            watcher.Start();

            desktop.MainWindow = new MainWindow { DataContext = shell };
            desktop.Exit += (_, _) => connection.Disconnect().Wait(TimeSpan.FromSeconds(6)); // the window is gone already
            shell.Start(options);
        }

        base.OnFrameworkInitializationCompleted();
    }

    private static async Task<ChosenFile?> AskForFile(Window window, string name)
    {
        IStorageFile? file = await window.StorageProvider.SaveFilePickerAsync(new()
        {
            Title = ReportTexts.DialogTitle, SuggestedFileName = name, DefaultExtension = "txt", FileTypeChoices = [FilePickerFileTypes.TextPlain],
        });
        if (file == null) return null;
        return file.TryGetLocalPath() is { } path
            ? new(path, () => Task.FromResult<Stream>(File.Create(path)))
            : new(file.Name, file.OpenWriteAsync);
    }
}
