// SPDX-License-Identifier: MIT

using System.Globalization;
using System.Text;

namespace UpBox.Protocol;

/// <summary>A Rig Profile, or a file that should be one, is refused.</summary>
/// <param name="what">What is wrong, without the key or line.</param>
public sealed class RigProfileException(string what, string? key = null, int? line = null)
    : Exception((key != null ? key + ": " : line != null ? "Line " + line.Value.ToString(CultureInfo.InvariantCulture) + ": " : "") + what + ".")
{
    /// <summary>The setting or field at fault, null if the file cannot be read that far.</summary>
    public string? Key { get; } = key;

    /// <summary>The line at fault when the file is not JSON, counted from 1.</summary>
    public int? Line { get; } = line;
}

/// <summary>A setting that differs between two profiles. Null: the profile does not have it, and no default is known.</summary>
public sealed record RigProfileDifference(string Key, string? Before, string? After);

/// <summary>A setting that stops a profile from being loaded.</summary>
/// <param name="Message">The key and the reason, as a sentence for the user.</param>
public sealed record RigProfileProblem(string Key, string Message);

/// <summary>How a profile fits the firmware of a box.</summary>
/// <param name="Problems">Values out of range or of the wrong kind. None may be loaded, nothing is clamped.</param>
/// <param name="MissingKeys">Settings the profile leaves out. They get the default of the firmware.</param>
/// <param name="UnknownKeys">Settings the firmware does not have. The user decides whether to load without them.</param>
public sealed record RigProfileCheck(
    IReadOnlyList<RigProfileProblem> Problems, IReadOnlyList<string> MissingKeys, IReadOnlyList<string> UnknownKeys)
{
    public bool IsLoadable => Problems.Count == 0;
}

/// <summary>
/// The settings of one Rig, and the file that holds them (docs/PROFILES.md section 2). It never changes; the With
/// methods give a new one. Methods that need the list of settings take it from <see cref="BoxSettings.ListAsync"/>.
/// </summary>
/// <remarks>
/// The rules between settings, such as hold_ma ≤ run_ma, and the few values with gaps are left to the box, which checks
/// the whole profile before it takes it.
/// </remarks>
public sealed class RigProfile
{
    private const string Format = "upbox-profile", FormatVersion = "1";
    private const int MaxNameLength = 24;
    private static readonly string[] FieldNames = ["format", "format_version", "name", "revision", "notes", "settings", "host"];

    // A file must stay free of box data also when no box is there to tell the scope of a key.
    private static readonly string[] BoxKeys = ["box.", "cal.", "fan."];

    private static readonly UTF8Encoding Utf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    // A text is a string here, a number a JsonToken, as in the file. Sorted by byte values, whatever the culture.
    private readonly SortedDictionary<string, object> settings;
    private readonly JsonObject host;

    private RigProfile(string name, int revision, string notes, SortedDictionary<string, object> settings, JsonObject host)
    {
        if (name.Length is 0 or > MaxNameLength) throw new RigProfileException("must have 1 to 24 characters", "name");
        if (BoxSettings.WhyNotText(name) is { } why) throw new RigProfileException(why.TrimEnd('.'), "name");
        if (revision < 1) throw new RigProfileException("must be a whole number from 1", "revision");
        (Name, Revision, Notes, this.settings, this.host) = (name, revision, notes, settings, host);
        Settings = settings.ToDictionary(s => s.Key, s => TextOf(s.Value), StringComparer.Ordinal);
    }

    public string Name { get; }

    public int Revision { get; }

    public string Notes { get; }

    /// <summary>The values as the box writes them, also those this firmware does not know.</summary>
    public IReadOnlyDictionary<string, string> Settings { get; }

    /// <summary>A new profile.</summary>
    /// <param name="known">The settings of the box.</param>
    /// <param name="values">Their values. Box Settings among them are left out; no Rig Profile setting may be missing.</param>
    /// <param name="revision">More than 1 for a copy of the profile in the box, see <see cref="ActiveProfile"/>.</param>
    /// <exception cref="RigProfileException">The name or a value is not possible, or one is missing.</exception>
    public static RigProfile Create(string name, IReadOnlyList<SettingInfo> known, IReadOnlyDictionary<string, string> values, int revision = 1) =>
        new(name, revision, "", FromBox(known, values), []);

    /// <exception cref="RigProfileException">The name is not possible.</exception>
    public RigProfile WithName(string name) => new(name, Revision, Notes, settings, host);

    /// <exception cref="RigProfileException">The text holds half a character.</exception>
    public RigProfile WithNotes(string notes)
    {
        try
        {
            Utf8.GetByteCount(notes);
        }
        catch (EncoderFallbackException)
        {
            throw new RigProfileException("the text holds half a character", "notes");
        }

        return new(Name, Revision, notes, settings, host);
    }

    /// <summary>
    /// The same profile with new values, as for <see cref="Create"/>. The revision goes up by 1 if a setting changed; a
    /// setting that was missing counts as its default. Settings that the firmware does not know are kept.
    /// </summary>
    /// <exception cref="RigProfileException">A value is not possible or missing.</exception>
    public RigProfile WithSettings(IReadOnlyList<SettingInfo> known, IReadOnlyDictionary<string, string> values)
    {
        SortedDictionary<string, object> updated = FromBox(known, values);
        foreach (KeyValuePair<string, object> s in settings) if (!updated.ContainsKey(s.Key)) updated.Add(s.Key, s.Value);
        var result = new RigProfile(Name, Revision, Notes, updated, host);
        return DifferencesTo(result, known).Count == 0 ? result : new(Name, checked(Revision + 1), Notes, updated, host);
    }

    /// <summary>
    /// The CRC-32 that identifies the content, eight hex digits as in <c>:57#</c>: all Rig Profile settings of the
    /// firmware, missing ones with their default. Settings that the firmware does not know are not part of it.
    /// </summary>
    public string Crc(IReadOnlyList<SettingInfo> known)
    {
        uint crc = uint.MaxValue;
        foreach (SettingInfo s in ProfileSettings(known).OrderBy(s => s.Key, StringComparer.Ordinal))
        {
            foreach (byte b in Utf8.GetBytes(s.Key + "=" + (Settings.TryGetValue(s.Key, out string? v) ? v : s.Default) + "\n"))
            {
                crc ^= b;
                for (int bit = 0; bit < 8; bit++) crc = (crc >> 1) ^ ((crc & 1) != 0 ? 0xEDB88320 : 0);
            }
        }

        return (~crc).ToString("X8", CultureInfo.InvariantCulture);
    }

    /// <summary>Checks every setting against the limits of the box.</summary>
    public RigProfileCheck Check(IReadOnlyList<SettingInfo> known)
    {
        Dictionary<string, SettingInfo> infos = known.ToDictionary(s => s.Key, StringComparer.Ordinal);
        var problems = new List<RigProfileProblem>();
        var unknown = new List<string>();
        foreach (KeyValuePair<string, object> s in settings)
        {
            if (!infos.TryGetValue(s.Key, out SettingInfo? info) || info.Scope == SettingScope.Unknown) unknown.Add(s.Key);
            else if (WhyNot(info, s.Value) is { } why) problems.Add(new(s.Key, s.Key + ": " + why + "."));
        }

        return new(problems, ProfileSettings(known).Select(s => s.Key).Where(k => !settings.ContainsKey(k)).ToList(), unknown);
    }

    /// <summary>
    /// The settings that differ, in ascending order. Name, revision, notes and host are not compared. For the running
    /// values of a box, make a profile of them with <see cref="Create"/>.
    /// </summary>
    /// <param name="known">The settings of the box, so that a missing one counts as its default.</param>
    public IReadOnlyList<RigProfileDifference> DifferencesTo(RigProfile after, IReadOnlyList<SettingInfo>? known = null)
    {
        Dictionary<string, string> defaults = ProfileSettings(known ?? []).ToDictionary(s => s.Key, s => s.Default, StringComparer.Ordinal);
        return Settings.Keys.Union(after.Settings.Keys, StringComparer.Ordinal).OrderBy(k => k, StringComparer.Ordinal)
            .Select(k => new RigProfileDifference(k, Value(this, k), Value(after, k)))
            .Where(d => d.Before != d.After).ToList();

        string? Value(RigProfile p, string key) =>
            p.Settings.TryGetValue(key, out string? v) || defaults.TryGetValue(key, out v) ? v : null;
    }

    /// <exception cref="RigProfileException">Not a complete Rig Profile of a known version. Names the line or key.</exception>
    public static RigProfile Parse(byte[] file)
    {
        string text;
        try
        {
            text = Utf8.GetString(file);
        }
        catch (DecoderFallbackException e)
        {
            int line = 1 + file.Take(Math.Max(0, e.Index)).Count(b => b == '\n');
            throw new RigProfileException("the file is not UTF-8 text", null, line);
        }

        // Windows editors put a byte order mark in front
        if (Json.Parse(text.TrimStart('\uFEFF')) is not JsonObject top) throw new RigProfileException("this is not a Rig Profile", null, 1);
        Dictionary<string, object> fields = top.ToDictionary(f => f.Key, f => f.Value, StringComparer.Ordinal);

        // the version first: the rules below are those of version 1
        if (Field("format") is not Format) throw new RigProfileException("this is not a Rig Profile", "format");
        if (Field("format_version") is not JsonToken { Text: FormatVersion })
            throw new RigProfileException("this program knows only version 1. Update the program", "format_version");
        foreach (string name in fields.Keys)
            if (!FieldNames.Contains(name)) throw new RigProfileException("a Rig Profile has no such field", name);

        if (Field("name") is not string profileName) throw new RigProfileException("must be a text", "name");
        if (Field("revision") is not JsonToken token || Number(token) is not { } revision)
            throw new RigProfileException("must be a whole number from 1", "revision");
        if (Field("notes") is not string notes) throw new RigProfileException("must be a text", "notes");
        if (Field("settings") is not JsonObject entries) throw new RigProfileException("must be an object", "settings");
        if (Field("host") is not JsonObject host) throw new RigProfileException("must be an object", "host");

        var settings = new SortedDictionary<string, object>(StringComparer.Ordinal);
        foreach (KeyValuePair<string, object> s in entries) Add(settings, s.Key, s.Value);
        return new(profileName, revision, notes, settings, host);

        object Field(string name) => fields.TryGetValue(name, out object? value) ? value : throw new RigProfileException("is missing", name);
    }

    /// <summary>The file, byte for byte.</summary>
    public byte[] ToBytes()
    {
        var entries = new JsonObject();
        entries.AddRange(settings);
        return Utf8.GetBytes(Json.Write(new JsonObject
        {
            new("format", Format),
            new("format_version", new JsonToken(FormatVersion)),
            new("name", Name),
            new("revision", new JsonToken(Revision.ToString(CultureInfo.InvariantCulture))),
            new("notes", Notes),
            new("settings", entries),
            new("host", host),
        }));
    }

    /// <exception cref="RigProfileException">Not a complete Rig Profile of a known version. Names the line or key.</exception>
    /// <exception cref="IOException">The file cannot be read.</exception>
    public static RigProfile Read(string path) => Parse(File.ReadAllBytes(path));

    /// <summary>
    /// Writes the file under a temporary name and puts it in place when it is complete, so nobody ever sees half a file.
    /// A file that already holds this profile is left alone, also if it only has other line ends, which git may give it.
    /// </summary>
    /// <exception cref="IOException">Not written; the old file is as it was. Also UnauthorizedAccessException.</exception>
    public void Write(string path)
    {
        byte[] data = ToBytes();
        bool exists = File.Exists(path);
        if (exists && Holds(path, data)) return;

        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write))
            {
                file.Write(data, 0, data.Length);
                file.Flush(flushToDisk: true);
            }

            if (exists) File.Replace(temporary, path, null);
            else File.Move(temporary, path);
        }
        finally
        {
            File.Delete(temporary); // nothing is there after a success
        }
    }

    private static bool Holds(string path, byte[] data)
    {
        try
        {
            return Read(path).ToBytes().SequenceEqual(data);
        }
        catch (RigProfileException)
        {
            return false;
        }
    }

    private static IEnumerable<SettingInfo> ProfileSettings(IReadOnlyList<SettingInfo> known) => known.Where(s => s.Scope == SettingScope.RigProfile);

    private static SortedDictionary<string, object> FromBox(IReadOnlyList<SettingInfo> known, IReadOnlyDictionary<string, string> values)
    {
        var settings = new SortedDictionary<string, object>(StringComparer.Ordinal);
        foreach (SettingInfo s in ProfileSettings(known))
        {
            if (!values.TryGetValue(s.Key, out string? text)) throw new RigProfileException("the value is missing", s.Key);
            object value = s.Type is SettingType.Integer or SettingType.Switch ? new JsonToken(text) : text;
            if (WhyNot(s, value) is { } why) throw new RigProfileException(why, s.Key);
            Add(settings, s.Key, value);
        }

        return settings;
    }

    private static void Add(SortedDictionary<string, object> settings, string key, object value)
    {
        if (BoxKeys.Any(b => key.StartsWith(b, StringComparison.Ordinal))) throw new RigProfileException("belongs to the box, not to a Rig Profile", key);
        if (key == "" || key.Contains('=') || BoxSettings.WhyNotText(key) != null) throw new RigProfileException("is not a possible key", "\"" + key + "\"");
        if (value is string text)
        {
            if (BoxSettings.WhyNotText(text) is { } why) throw new RigProfileException(why.TrimEnd('.'), key);
        }
        else if (Number(value) == null) throw new RigProfileException("must be a whole number or a text", key);

        settings.Add(key, value);
    }

    /// <summary>What is wrong with the value, null if the box takes it.</summary>
    private static string? WhyNot(SettingInfo info, object value)
    {
        if (info.Scope == SettingScope.Box) return "belongs to the box, not to a Rig Profile";
        int size;
        string unit = "";
        switch (info.Type)
        {
            case SettingType.Integer or SettingType.Switch:
                if (Number(value) is not { } number) return "must be a whole number";
                size = number;
                break;
            case SettingType.Text:
                if (value is not string text) return "must be a text";
                (size, unit) = (text.Length, " characters");
                break;
            default: return null; // a kind of newer firmware, which checks it itself
        }

        if (!(size < info.Min) && !(size > info.Max)) return null;
        string limits = info.Min?.ToString(CultureInfo.InvariantCulture) + " to " + info.Max?.ToString(CultureInfo.InvariantCulture);
        return TextOf(value) + " is not possible, only " + limits + unit;
    }

    /// <summary>A whole number in its only spelling: the CRC is made of the text.</summary>
    private static int? Number(object value) =>
        value is JsonToken t && int.TryParse(t.Text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n)
        && n.ToString(CultureInfo.InvariantCulture) == t.Text ? n : null;

    private static string TextOf(object value) => value as string ?? ((JsonToken)value).Text;
}
