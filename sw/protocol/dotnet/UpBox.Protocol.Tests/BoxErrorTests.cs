// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

public class BoxErrorTests
{
    [Fact]
    public void Every_error_code_of_the_protocol_has_a_text()
    {
        int[] documented = [.. Regex.Matches(ProtocolDocument.Section("8. Error codes"), @"^\| \**(\d+)\** \|", RegexOptions.Multiline)
            .Cast<Match>().Select(m => int.Parse(m.Groups[1].Value))];

        Assert.True(documented.Length >= 20);
        Assert.Equal(documented.OrderBy(c => c), BoxError.Codes.OrderBy(c => c));
        Assert.All(documented, c => Assert.EndsWith(".", BoxError.Describe(c)));
    }

    [Fact]
    public void An_unknown_code_is_shown_with_its_number() => Assert.Contains("99", BoxError.Describe(99));
}
