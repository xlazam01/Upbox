// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Platform.Storage;

namespace UpBox.ControlApp;

/// <summary>What the app asks of the desktop. Every call can throw anything, such as a COMException or a DBusException.</summary>
/// <param name="AskForFile">See <see cref="LogViewModel"/>.</param>
/// <param name="AskForFolder">Gets the folder to start in and gives the path of the chosen one, or null after a cancel.</param>
/// <param name="AskForFirmware">Gives the firmware file, or null after a cancel.</param>
/// <param name="ShowFolder">Opens the folder in the file manager. False if there is none.</param>
public sealed record Desktop(Func<string, Task<ChosenFile?>> AskForFile, Func<string, Task<string?>> AskForFolder, Func<string, Task<bool>> ShowFolder,
    Func<Task<SourceFile?>> AskForFirmware)
{
    /// <param name="window">Asked when it is needed, because the window is made later.</param>
    public static Desktop Of(Func<Window> window) => new(name => AskFile(window(), name), start => AskFolder(window(), start),
        folder => window().Launcher.LaunchDirectoryInfoAsync(new DirectoryInfo(folder)), () => AskFirmware(window()));

    private static async Task<ChosenFile?> AskFile(Window window, string name)
    {
        bool isTable = Path.GetExtension(name) == ".csv";
        IStorageFile? file = await window.StorageProvider.SaveFilePickerAsync(new()
        {
            Title = isTable ? ChartTexts.Save : ReportTexts.DialogTitle, SuggestedFileName = name, DefaultExtension = isTable ? "csv" : "txt",
            FileTypeChoices = [isTable ? new(ChartTexts.FileType) { Patterns = ["*.csv"], MimeTypes = ["text/csv"] } : FilePickerFileTypes.TextPlain],
        });
        if (file == null) return null;
        return file.TryGetLocalPath() is { } path
            ? new(path, () => Task.FromResult<Stream>(File.Create(path)))
            : new(file.Name, file.OpenWriteAsync);
    }

    private static async Task<SourceFile?> AskFirmware(Window window)
    {
        IReadOnlyList<IStorageFile> chosen = await window.StorageProvider.OpenFilePickerAsync(new()
        {
            Title = UpdateTexts.ChooseFile, FileTypeFilter = [new(UpdateTexts.FileType) { Patterns = ["*.bin"] }, FilePickerFileTypes.All],
        });
        return chosen.Count == 0 ? null : new(chosen[0].Name, chosen[0].OpenReadAsync);
    }

    private static async Task<string?> AskFolder(Window window, string start)
    {
        IReadOnlyList<IStorageFolder> chosen = await window.StorageProvider.OpenFolderPickerAsync(new()
        {
            Title = ProfileTexts.ChooseFolder, SuggestedStartLocation = await window.StorageProvider.TryGetFolderFromPathAsync(start),
        });
        if (chosen.Count == 0) return null;
        return chosen[0].TryGetLocalPath() ?? throw new ProfileLibraryException(ProfileTexts.FolderWithoutPath);
    }
}
