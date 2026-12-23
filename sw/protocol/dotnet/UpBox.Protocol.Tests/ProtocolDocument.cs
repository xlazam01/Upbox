// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

/// <summary>docs/PROTOCOL.md, so that the tests notice when the library falls behind it.</summary>
internal static class ProtocolDocument
{
    /// <summary>The text from one heading to the next.</summary>
    public static string Section(string heading)
    {
        DirectoryInfo? dir = new(Path.GetDirectoryName(ThisFile())!);
        while (dir != null && !File.Exists(Path.Combine(dir.FullName, "docs", "PROTOCOL.md"))) dir = dir.Parent;
        string text = File.ReadAllText(Path.Combine(dir!.FullName, "docs", "PROTOCOL.md")).Replace("\r\n", "\n");
        Match m = Regex.Match(text, "^#+ " + Regex.Escape(heading) + "\n(.*?)(?=^#+ |\\z)", RegexOptions.Multiline | RegexOptions.Singleline);
        Assert.True(m.Success, "docs/PROTOCOL.md has no section \"" + heading + "\"");
        return m.Groups[1].Value;
    }

    private static string ThisFile([System.Runtime.CompilerServices.CallerFilePath] string path = "") => path;
}
