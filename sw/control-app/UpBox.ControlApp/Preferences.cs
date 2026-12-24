// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace UpBox.ControlApp;

/// <summary>What the app remembers on this computer. Nothing of it is a setting of the box.</summary>
public sealed class Preferences
{
    private static readonly JsonSerializerOptions Json = new() { WriteIndented = true, Converters = { new JsonStringEnumConverter() } };

    private string? file;

    public Theme Theme { get; set; } = Theme.Dark;

    /// <summary>Shows what most users never need.</summary>
    public bool Advanced { get; set; }

    /// <summary>The library of Rig Profiles. Null for the usual place.</summary>
    public string? ProfileFolder { get; set; }

    /// <summary>The last known Box Name by serial number, because an unopened port does not tell it.</summary>
    public Dictionary<string, string> BoxNames { get; set; } = [];

    /// <param name="folder">Null for preferences that are not kept.</param>
    public static Preferences Load(string? folder)
    {
        string? file = folder == null ? null : Path.Combine(folder, "control-app.json");
        Preferences? found = null;
        try
        {
            if (File.Exists(file)) found = JsonSerializer.Deserialize<Preferences>(File.ReadAllText(file), Json);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException)
        {
            Trace.TraceError("UpBox: " + e); // start with the defaults
        }

        found ??= new();
        found.BoxNames ??= [];
        if (!Enum.IsDefined(found.Theme)) found.Theme = Theme.Dark;
        found.file = file;
        return found;
    }

    public void Save()
    {
        if (file == null) return;
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file)!);
            File.WriteAllText(file + ".new", JsonSerializer.Serialize(this, Json));
            File.Move(file + ".new", file, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.TraceError("UpBox: " + e);
        }
    }
}
