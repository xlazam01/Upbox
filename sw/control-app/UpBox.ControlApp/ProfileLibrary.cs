// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The library refuses something. The message is a sentence for the user.</summary>
/// <param name="isAboutName">Another name would help.</param>
public sealed class ProfileLibraryException(string message, bool isAboutName = false) : Exception(message)
{
    public bool IsAboutName { get; } = isAboutName;
}

/// <summary>A file of the library as it was when it was read.</summary>
/// <param name="Data">Null if the file could not be read at all.</param>
/// <param name="Profile">Null for a damaged file.</param>
/// <param name="Problem">What is wrong with a damaged file, otherwise empty.</param>
public sealed record ProfileFile(string Path, byte[]? Data, RigProfile? Profile, string Problem)
{
    public string FileName => System.IO.Path.GetFileName(Path);

    public bool HasContentOf(ProfileFile other) =>
        Path == other.Path && Problem == other.Problem && (Data == null ? other.Data == null : other.Data != null && Data.AsSpan().SequenceEqual(other.Data));
}

/// <summary>
/// The folder with one file per Rig (docs/PROFILES.md section 3). The files can change at any time, for example by git.
/// So a file is changed only while it still has the content that the user saw. All calls wait for the disk, which can
/// take long for a network folder: do not make them on the UI thread.
/// </summary>
/// <param name="isUsual">The folder that the app proposes. It is made when it is needed; one that the user chose must exist.</param>
public sealed class ProfileLibrary(string folder, bool isUsual)
{
    public const string Suffix = ".upbox.json";

    /// <summary>A profile has about 4 KB. Something much larger only has the name of one.</summary>
    private const long MaxBytes = 1024 * 1024;

    // Those that Windows refuses, on every system: the folder can be shared. The rules for a name exclude : and |.
    private static readonly char[] NotInFileNames = ['<', '>', '"', '/', '\\', '?', '*'];
    private static readonly string[] Devices =
        ["CON", "PRN", "AUX", "NUL", .. Enumerable.Range(1, 9).SelectMany(n => new[] { "COM" + n, "LPT" + n })];

    public string Folder { get; } = folder;

    /// <summary>All profiles, by name. A damaged file is in the list with its problem.</summary>
    public IReadOnlyList<ProfileFile> List()
    {
        if (isUsual && !Directory.Exists(Folder)) return [];
        return [.. Paths().Select(Read).OrderBy(f => f.Profile?.Name ?? f.FileName, StringComparer.OrdinalIgnoreCase).ThenBy(f => f.FileName, StringComparer.Ordinal)];
    }

    /// <summary>The name of the file for a Rig, for example <c>Esprit 100.upbox.json</c>.</summary>
    public static string FileNameOf(string name)
    {
        string plain = string.Concat(name.Select(c => NotInFileNames.Contains(c) ? '_' : c)).Trim();
        if (plain == "" || plain[0] == '.' || Devices.Contains(plain.Split('.')[0].TrimEnd(), StringComparer.OrdinalIgnoreCase)) plain = "_" + plain;
        return plain + Suffix;
    }

    /// <exception cref="ProfileLibraryException">Another profile has the file name.</exception>
    public void CheckIsFree(string name, ProfileFile? except = null)
    {
        string fileName = FileNameOf(name);
        if (Directory.Exists(Folder) && Paths().Any(p => p != except?.Path && Path.GetFileName(p).Equals(fileName, StringComparison.OrdinalIgnoreCase)))
            throw new ProfileLibraryException(ProfileTexts.NameTaken(fileName), isAboutName: true);
    }

    /// <summary>Writes a new file, never over another one.</summary>
    /// <returns>Its path.</returns>
    public string Add(RigProfile profile)
    {
        MakeFolder();
        CheckIsFree(profile.Name);
        string path = Path.Combine(Folder, FileNameOf(profile.Name));
        profile.Write(path);
        return path;
    }

    /// <summary>Writes the profile into its file, unless the file has it already.</summary>
    /// <param name="seen">The file as the user saw it.</param>
    public static void Update(ProfileFile seen, RigProfile profile)
    {
        CheckIsAsSeen(seen);
        profile.Write(seen.Path);
    }

    /// <summary>Changes the name in the file and the name of the file.</summary>
    /// <returns>The new path.</returns>
    public string Rename(ProfileFile seen, string name)
    {
        RigProfile renamed = seen.Profile!.WithName(name);
        CheckIsFree(name, except: seen);
        CheckIsAsSeen(seen);
        string path = Path.Combine(Folder, FileNameOf(name));
        if (path != seen.Path) File.Move(seen.Path, path);
        try
        {
            renamed.Write(path);
        }
        catch when (path != seen.Path)
        {
            File.Move(path, seen.Path); // all or nothing
            throw;
        }

        return path;
    }

    public void MakeFolder()
    {
        if (isUsual) Directory.CreateDirectory(Folder);
    }

    private static void CheckIsAsSeen(ProfileFile seen)
    {
        if (!Read(seen.Path).HasContentOf(seen)) throw new ProfileLibraryException(ProfileTexts.ChangedMeanwhile(seen.FileName));
    }

    private IEnumerable<string> Paths() =>
        Directory.EnumerateFiles(Folder).Where(p => p.EndsWith(Suffix, StringComparison.OrdinalIgnoreCase));

    private static ProfileFile Read(string path)
    {
        byte[]? data = null;
        try
        {
            if (new FileInfo(path).Length > MaxBytes) return new(path, null, null, ProfileTexts.TooLarge);
            data = File.ReadAllBytes(path);
            return new(path, data, RigProfile.Parse(data), "");
        }
        catch (Exception e) // whatever is wrong with one file, the others are shown
        {
            return new(path, data, null, e.Message);
        }
    }
}
