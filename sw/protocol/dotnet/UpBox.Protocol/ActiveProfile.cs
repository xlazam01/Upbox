// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>The answer to <c>:57#</c>: which Rig Profile was loaded last, and what became of it.</summary>
/// <param name="Name">Null if none was loaded.</param>
/// <param name="Revision">Null if none was loaded.</param>
/// <param name="Crc">Of the settings running now, as <see cref="RigProfile.Crc"/> computes it.</param>
/// <param name="IsModified">A setting was changed since the profile was loaded.</param>
/// <param name="IsSaved">The running settings of the Rig Profile are stored in the box.</param>
public sealed record ActiveProfile(string? Name, int? Revision, string Crc, bool IsModified, bool IsSaved)
{
    internal static ActiveProfile? Parse(string answer)
    {
        var f = new Fields(answer, "F", 5);
        string name = f.Text(1);
        var profile = new ActiveProfile(name == "" ? null : name, f.Number(2), f.Text(3), f.Required(4) != 0, f.Required(5) != 0);
        return f.IsValid && profile.Crc != "" ? profile : null;
    }
}
