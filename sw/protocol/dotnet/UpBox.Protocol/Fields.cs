// SPDX-License-Identifier: MIT

using System.Globalization;

namespace UpBox.Protocol;

/// <summary>
/// The fields of a tagged record such as <c>S,1,0,1,0</c>. Extra fields are ignored and an empty one is "no value"
/// (PROTOCOL section 2). After reading them, <see cref="IsValid"/> tells whether all had the right form.
/// </summary>
internal sealed class Fields
{
    private readonly string[] fields;

    /// <param name="count">How many fields protocol version 1 gives this record, without the tag.</param>
    public Fields(string answer, string tag, int count)
    {
        fields = answer.Split(',');
        IsValid = fields[0] == tag && fields.Length > count;
    }

    public bool IsValid { get; private set; }

    public string Text(int i) => IsValid ? fields[i] : "";

    public int? Number(int i)
    {
        if (!IsValid || fields[i] == "") return null;
        if (int.TryParse(fields[i], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n)) return n;
        IsValid = false;
        return null;
    }

    /// <summary>A number that is always there.</summary>
    public int Required(int i)
    {
        int? n = Number(i);
        if (n == null) IsValid = false;
        return n ?? 0;
    }

    public uint Hex(int i)
    {
        if (IsValid && uint.TryParse(fields[i], NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out uint n)) return n;
        IsValid = false;
        return 0;
    }

    /// <summary>A number in tenths.</summary>
    public double? Tenths(int i) => Number(i) / 10.0;
}
