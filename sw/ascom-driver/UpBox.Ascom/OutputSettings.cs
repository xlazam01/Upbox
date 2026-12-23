// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// Name and protection of the Power Outputs. They are polled like the states, so that a change by another program
/// shows up here too.
/// </summary>
internal static class OutputSettings
{
    private const int MaxOutputs = 4; // the settings are po.1 to po.4 (PROFILES)

    private static readonly Poll<string>[] Names = [.. Settings("name", text => text)];
    private static readonly Poll<string>[] Protections = [.. Settings("protect", text => text is "0" or "1" ? text : null)];

    public static IEnumerable<Poll> Polls => Names.Concat(Protections);

    public static bool AreRead(BoxSnapshot box) => Names.Concat(Protections).All(poll => box.Get(poll) != null);

    /// <param name="output">1 is the Host Output.</param>
    public static string Name(BoxSnapshot box, int output)
    {
        string? name = output <= MaxOutputs ? box.Get(Names[output - 1])?.Value : null;
        return !string.IsNullOrWhiteSpace(name) ? name! : output == 1 ? "Host Output" : "Power Output " + output;
    }

    /// <summary>An output counts as protected unless the box says that it is not.</summary>
    public static bool IsProtected(BoxSnapshot box, int output) =>
        output > MaxOutputs || box.Get(Protections[output - 1])?.Value != "0";

    private static IEnumerable<Poll<string>> Settings(string key, Func<string, string?> parse) =>
        Enumerable.Range(1, MaxOutputs).Select(n => new Poll<string>(":51,po." + n + "." + key + "#", parse));
}
