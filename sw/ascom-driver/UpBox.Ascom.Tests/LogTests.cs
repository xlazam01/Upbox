// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.Ascom.Tests;

/// <summary>The end of the log file, as the setup dialog shows it.</summary>
public sealed class LogTests : IDisposable
{
    private readonly string file = Path.GetTempFileName();

    public void Dispose() => File.Delete(file);

    [Fact]
    public void The_end_is_read_while_the_driver_writes()
    {
        File.WriteAllText(file, "one\r\ntwo\r\n");
        using var writing = new FileStream(file, FileMode.Append, FileAccess.Write, FileShare.Read);

        Assert.Equal("one\r\ntwo\r\n", Log.ReadEnd(file));
    }

    [Fact]
    public void A_long_log_starts_with_a_whole_line()
    {
        File.WriteAllLines(file, Enumerable.Range(0, 10000).Select(i => "line " + i));

        string end = Log.ReadEnd(file);

        Assert.StartsWith("line ", end);
        Assert.EndsWith("line 9999\r\n", end);
        Assert.InRange(end.Length, 1000, 40000);
    }

    [Fact]
    public void Without_a_file_it_is_empty()
    {
        Assert.Equal("", Log.ReadEnd(file + ".none"));
    }
}
