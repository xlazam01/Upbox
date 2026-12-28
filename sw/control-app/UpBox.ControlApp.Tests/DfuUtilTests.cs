// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Security.Cryptography;

namespace UpBox.ControlApp.Tests;

/// <summary>How dfu-util is started and understood, with a program that only prints the same (FakeDfuUtil).</summary>
public class DfuUtilTests
{
    private static readonly string Fake = Path.Combine(AppContext.BaseDirectory, OperatingSystem.IsWindows() ? "FakeDfuUtil.exe" : "FakeDfuUtil");

    private readonly Log log = new(null);

    private sealed class Percents : ConcurrentQueue<int>, IProgress<int>
    {
        public void Report(int value) => Enqueue(value);
    }

    private DfuUtil Tool(int silenceMs = 60000, string? folder = null, bool? isWindows = null, Func<IReadOnlyList<string>>? present = null) =>
        new(Fake, log, TimeSpan.FromMilliseconds(silenceMs), folder, isWindows, present ?? (() => ["51AB00000013", "51AB00000014"]));

    [Fact]
    public async Task Only_bootloaders_are_listed_each_once_and_as_they_spell_themselves() =>
        Assert.Equal(["51ab00000010", "51AB00000011"], (await Tool().ListAsync()).Serials);

    [Fact]
    public async Task Only_the_chosen_box_is_written_and_a_wrong_exit_code_does_not_matter()
    {
        var progress = new Percents();
        Assert.True(await Tool().WriteAsync("51ab00000010", new byte[1234], progress));
        Assert.Equal([0, 11, 23, 35, 47, 47, 58, 71, 82, 95, 95, 95, 96, 96, 97, 97, 98, 98, 99, 100], progress);
        Assert.Equal(2, log.Lines.Count(l => l.EndsWith("exit code 74")));
        Assert.Contains(log.Lines, l => l.EndsWith("dfu-util: File downloaded successfully"));
        Assert.DoesNotContain(log.Lines, l => l.Contains('%')); // no progress bars
    }

    [Fact]
    public async Task The_first_double_word_is_written_last_and_only_then_the_firmware_starts()
    {
        byte[] firmware = [.. Enumerable.Range(0, 5000).Select(i => (byte)(i * 7 / 3))];
        Assert.True(await Tool().WriteAsync("51ab00000010", firmware, new Percents()));

        string[] runs = [.. log.Lines.Where(l => l.Contains("fake: ")).Select(l => l.Split("fake: ")[1])];
        Assert.Equal(
        [
            "-d 0483:df11 -S 51ab00000010 -a 0 -s 0x08000008 -D rest.bin " + Convert.ToHexString(SHA256.HashData(firmware.AsSpan(8))),
            "-d 0483:df11 -S 51ab00000010 -a 0 -s 0x08000000:leave -D first-page.bin " + Convert.ToHexString(SHA256.HashData(firmware.AsSpan(0, 2048))),
        ], runs);
    }

    [Fact]
    public async Task A_write_that_breaks_off_has_failed()
    {
        var progress = new Percents();
        Assert.False(await Tool().WriteAsync("51AB00000011", new byte[10], progress));
        Assert.Equal(71, progress.Max());
        Assert.Single(log.Lines, l => l.Contains("fake: ")); // the first page stays erased
        Assert.Contains(log.Lines, l => l.Contains("LIBUSB_ERROR_NO_DEVICE"));
    }

    [Fact]
    public async Task A_program_that_hangs_is_stopped()
    {
        Assert.False(await Tool(silenceMs: 3000).WriteAsync("51AB00000012", new byte[10], new Percents()));
        Assert.Contains(log.Lines, l => l.Contains("printed nothing"));
    }

    /// <summary>It starts, but it cannot write: a DLL is missing, or it is another program. The box must not go into its bootloader for it.</summary>
    [Theory]
    [InlineData("mute")]
    [InlineData("other")]
    [InlineData("hangs")]
    public async Task A_program_that_does_not_work_is_said_in_a_sentence(string fault)
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_UTIL", fault); // only the tests of this class start the program, one after the other
        try
        {
            DfuUtil tool = Tool(silenceMs: fault == "hangs" ? 3000 : 60000);
            Assert.Equal(UpdateTexts.NoDfuUtil, (await Assert.ThrowsAsync<FlasherException>(tool.ListAsync)).Message);
            Assert.Contains(log.Lines, l => l.Contains("does not work"));
        }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_UTIL", null); }
    }

    [Fact]
    public async Task An_error_because_there_is_no_bootloader_is_not_a_fault_of_the_program()
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_UTIL", "none");
        try { Assert.Equal((0, 0), await Tool().ListAsync() is var none ? (none.Serials.Count, none.Problems.Count) : default); }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_UTIL", null); }
    }

    /// <summary>What libusb gives when a bootloader cannot be opened. The program prints it and goes on, so it lists the others.</summary>
    [Theory]
    [InlineData("NOT_SUPPORTED", true, RecoveryTexts.NoDriver)]
    [InlineData("ACCESS", true, RecoveryTexts.InUse)]
    [InlineData("ACCESS", false, RecoveryTexts.NoPermission)]
    [InlineData("BUSY", false, RecoveryTexts.InUse)]
    [InlineData("NO_DEVICE", true, null)] // unplugged at this moment
    [InlineData("IO", true, "The bootloader could not be opened (LIBUSB_ERROR_IO). Disconnect the USB cable of the box and connect it again.")]
    public async Task Why_a_bootloader_cannot_be_opened_is_said_with_the_solution(string error, bool isWindows, string? text)
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", error);
        try
        {
            Bootloaders found = await Tool(isWindows: isWindows).ListAsync();
            Assert.Equal(text == null ? [] : [text], found.Problems);
            Assert.Equal(["51ab00000010", "51AB00000011"], found.Serials);
        }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", null); }
    }

    /// <summary>A bootloader that is taken away between the search and the first byte is still as it was.</summary>
    [Theory]
    [InlineData("51AB00000013", false, RecoveryTexts.InUse)] // Linux opens it, and then cannot claim it
    [InlineData("51AB00000014", true, RecoveryTexts.InUse)] // Windows does not open it
    public async Task A_write_that_cannot_begin_says_why_and_that_nothing_was_written(string serial, bool isWindows, string text)
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", "ACCESS");
        try { Assert.Equal(text, (await Assert.ThrowsAsync<FlasherException>(() => Tool(isWindows: isWindows).WriteAsync(serial, new byte[10], new Percents()))).Message); }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", null); }
    }

    /// <summary>dfu-util complains about every bootloader that it cannot open, also when the chosen one has just been unplugged.</summary>
    [Fact]
    public async Task A_write_that_does_not_find_its_box_does_not_blame_another_device()
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", "NOT_SUPPORTED");
        try { Assert.False(await Tool(isWindows: true, present: () => ["51AB00000099"]).WriteAsync("51AB00000014", new byte[10], new Percents())); }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", null); }
    }

    /// <summary>One that comes or goes meanwhile may not have been seen by dfu-util.</summary>
    [Fact]
    public async Task Only_those_that_were_there_before_and_after_count_as_present()
    {
        int looks = 0;
        Bootloaders found = await Tool(present: () => looks++ == 0 ? ["51AB00000010", "51AB00000012"] : ["51AB00000013", "51ab00000010"]).ListAsync();
        Assert.Equal(["51AB00000010"], found.Present);
        Assert.Null((await Tool(present: () => throw new IOException()).ListAsync()).Present);
    }

    [Fact]
    public async Task Different_reasons_are_all_told()
    {
        Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", "ACCESS,NOT_SUPPORTED,ACCESS");
        try { Assert.Equal([RecoveryTexts.InUse, RecoveryTexts.NoDriver], (await Tool(isWindows: true).ListAsync()).Problems); }
        finally { Environment.SetEnvironmentVariable("FAKE_DFU_ERROR", null); }
    }

    [Fact]
    public void Only_one_window_of_the_app_can_write_at_a_time()
    {
        string folder = Directory.CreateTempSubdirectory("upbox-test-").FullName;
        try
        {
            DfuUtil first = Tool(folder: folder), second = Tool(folder: folder);
            using (IDisposable? mine = first.Reserve())
            {
                Assert.NotNull(mine);
                Assert.Null(second.Reserve());
            }

            using IDisposable? then = second.Reserve();
            Assert.NotNull(then);
        }
        finally { Directory.Delete(folder, recursive: true); }
    }

    /// <summary>A folder that cannot be used must not make every update impossible.</summary>
    [Fact]
    public void Without_the_shared_folder_the_window_can_still_write()
    {
        string file = Path.GetTempFileName();
        try
        {
            using IDisposable? mine = Tool(folder: file).Reserve();
            Assert.NotNull(mine);
        }
        finally { File.Delete(file); }
    }

    [Fact]
    public async Task A_missing_program_is_said_in_a_sentence()
    {
        var tool = new DfuUtil(Path.Combine(AppContext.BaseDirectory, "not-there.exe"), log, TimeSpan.FromSeconds(1));
        Assert.Equal(UpdateTexts.NoDfuUtil, (await Assert.ThrowsAsync<FlasherException>(tool.ListAsync)).Message);
    }
}
