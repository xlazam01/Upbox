// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;

namespace UpBox.ControlApp.Tests;

/// <summary>How the app sees that a bootloader is plugged in, without opening it.</summary>
public class WaitingBootloaderTests
{
    [Fact]
    public void Windows_names_them_with_their_serial_numbers() =>
        Assert.Equal(["51AB00000010", "51ab00000011"], WaitingBootloader.Parse(
        [
            @"USB\VID_0483&PID_DF11\51AB00000010", @"usb\vid_0483&pid_df11\51ab00000011", @"USB\VID_0483&PID_DF11\51ab00000010",
            @"USB\VID_0483&PID_DF11\6&1a2b3c4d&0&2", // without a serial number: Windows made this one up
            @"USB\VID_1209&PID_0001\51AB00000012", @"USB\VID_0483&PID_DF11",
        ]));

    [Fact]
    public void Linux_has_a_folder_for_each_device()
    {
        string folder = Directory.CreateTempSubdirectory("upbox-test-").FullName;
        void Device(string name, string vendor, string product, string? serial)
        {
            string device = Directory.CreateDirectory(Path.Combine(folder, name)).FullName;
            File.WriteAllText(Path.Combine(device, "idVendor"), vendor + "\n");
            File.WriteAllText(Path.Combine(device, "idProduct"), product + "\n");
            if (serial != null) File.WriteAllText(Path.Combine(device, "serial"), serial + "\n");
        }

        try
        {
            Device("1-1", "0483", "df11", "51AB00000010");
            Device("1-2", "0483", "df11", null);
            Device("1-3", "1209", "0001", "51AB00000011");
            Directory.CreateDirectory(Path.Combine(folder, "usb1"));
            Assert.Equal(["51AB00000010"], WaitingBootloader.ListIn(folder));
        }
        finally { Directory.Delete(folder, recursive: true); }

        Assert.Throws<DirectoryNotFoundException>(() => WaitingBootloader.ListIn(folder));
    }

    /// <summary>Only looks, so a real one may be there.</summary>
    [Fact]
    public void This_computer_tells_which_are_there()
    {
        if (OperatingSystem.IsWindows() || Directory.Exists("/sys/bus/usb/devices")) Assert.NotNull(WaitingBootloader.List());
    }

    [Fact]
    public async Task A_list_that_fails_is_not_an_empty_one_and_the_next_one_counts_again()
    {
        var log = new Log(null);
        var told = new ConcurrentQueue<IReadOnlyList<string>>();
        int looks = 0;
        using var stop = new CancellationTokenSource();
        Task watch = WaitingBootloader.WatchAsync(told.Enqueue, log, () => ++looks is 2 or 3 ? throw new IOException("busy") : ["51AB00000010"], TimeSpan.FromMilliseconds(1), stop.Token);
        await Rig.Until(() => told.Count >= 3, "three lists");
        stop.Cancel();
        await watch;
        Assert.All(told, list => Assert.Equal(["51AB00000010"], list));
        Assert.Single(log.Lines, l => l.Contains("not listed")); // once for both
    }
}
